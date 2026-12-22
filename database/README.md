# Base de données et stockage

Responsable : Hakim — branche `feature/database-storage`

PostgreSQL stocke les métadonnées et les résultats. MinIO stocke les octets des PDF. Redis ne transporte que l'id du document.

## 1. Fichiers

| Fichier | Rôle |
| --- | --- |
| `database/init.sql` | Source de vérité du schéma (table `documents`, 10 colonnes, 2 index) |
| `docker-compose.yml` | Services `postgres`, `minio`, `redis` avec volumes persistants |
| `.env.example` | Placeholders `change_me` uniquement. Le vrai `.env` est ignoré par Git |

`init.sql` n'est exécuté qu'au premier démarrage, quand le volume PostgreSQL est vide. Après modification : `docker compose down -v` puis `docker compose up -d`.

## 2. PostgreSQL

| Élément | Valeur |
| --- | --- |
| Image | `postgres:16` |
| Port interne | 5432 (publié en 5433 en local pour éviter un conflit) |
| Données | `/var/lib/postgresql/data` |
| Script d'init | `init.sql` monté dans `/docker-entrypoint-initdb.d/` |
| Santé | `pg_isready -U $POSTGRES_USER -d $POSTGRES_DB` |

### Pour Kubernetes (Abdou)

- **PVC `postgres-pvc`** : `ReadWriteOnce`, taille de départ suggérée 1 Gi (à ajuster), montée sur `/var/lib/postgresql/data`.
- Sur un volume Kubernetes, définir `PGDATA=/var/lib/postgresql/data/pgdata` (sous-dossier) pour éviter l'erreur due au dossier `lost+found`.
- **init.sql** : le monter depuis une ConfigMap dans `/docker-entrypoint-initdb.d/`.
- **Secret** `postgres-secret`, clés : `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`.
- `DATABASE_URL` garde la forme `postgresql://USER:PASSWORD@postgres:5432/DB_NAME`. Le service doit s'appeler `postgres`.

## 3. MinIO

| Élément | Valeur |
| --- | --- |
| Image | `pgsty/silo:RELEASE.2026-09-16T00-00-00Z` (fork communautaire de MinIO, tag fixé) |
| Ports | 9000 (API S3) et 9001 (console) |
| Données | `/data` |
| Bucket | `documents`, privé, créé par l'API si absent |
| Clé d'objet | `{document_id}/original.pdf`, type `application/pdf` |
| Limite | 20 Mo par fichier, vérifiée par l'API |

Remarque : `minio/minio` n'est plus accessible sur Docker Hub et `bitnamilegacy/minio` est gelée (plus de mises à jour, suppression possible). L'équipe utilise `pgsty/silo` avec un tag fixe, jamais `latest`. Une copie de l'image est conservée avec `docker save`. Compose, Kubernetes et les README doivent citer la même image et le même chemin.

### Pour Kubernetes (Abdou)

- **PVC `minio-pvc`** : `ReadWriteOnce`, taille de départ suggérée 5 Gi (à ajuster), montée sur `/data`.
- **Secret** `minio-secret`, clés : `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`.
- Variables non sensibles : `MINIO_ENDPOINT=minio:9000`, `MINIO_BUCKET=documents`.
- Le service doit s'appeler `minio`. Commande : `server /data --console-address ":9001"`.
- Tester les permissions d'écriture du volume sur Kubernetes (utilisateur du conteneur, `fsGroup` si besoin).
- L'API crée le bucket si besoin, donc pas de Job d'init obligatoire.

## 4. Requêtes de monitoring

Exécution :

```bash
docker compose exec postgres psql -U ocr -d ocr_db -c "<requête>"
```

Documents en attente de traitement :

```sql
SELECT count(*) FROM documents WHERE status IN ('UPLOADED', 'QUEUED');
```

Temps moyen d'OCR en secondes :

```sql
SELECT avg(extract(epoch FROM processing_finished_at - processing_started_at))
FROM documents WHERE status = 'COMPLETED';
```

Nombre de documents par statut :

```sql
SELECT status, count(*) FROM documents GROUP BY status;
```

Compléments utiles :

```sql
-- documents en échec avec la cause
SELECT id, filename, error_message FROM documents WHERE status = 'FAILED';

-- temps d'OCR min / moyen / max
SELECT min(extract(epoch FROM processing_finished_at - processing_started_at)) AS min_s,
       avg(extract(epoch FROM processing_finished_at - processing_started_at)) AS avg_s,
       max(extract(epoch FROM processing_finished_at - processing_started_at)) AS max_s
FROM documents WHERE status = 'COMPLETED';

-- document en attente depuis le plus longtemps
SELECT id, filename, status, now() - created_at AS attente
FROM documents WHERE status IN ('UPLOADED', 'QUEUED')
ORDER BY created_at LIMIT 1;

-- documents bloqués en PROCESSING depuis plus de 10 minutes
SELECT id, filename, now() - processing_started_at AS duree
FROM documents
WHERE status = 'PROCESSING' AND processing_started_at < now() - interval '10 minutes';
```

## 5. Tests réalisés

- `\d documents` : 10 colonnes, clé primaire, contrainte CHECK sur le statut, 2 index.
- API avec `DB_AUTO_CREATE=false` : 3 PDF envoyés, 3 lignes en base, 3 jobs dans Redis.
- Persistance : après `docker compose down` (sans `-v`) puis `up`, les 3 lignes et les 3 fichiers MinIO sont conservés.
