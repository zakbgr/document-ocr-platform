# Kubernetes Deployment, Monitoring, and Recovery Guide

This directory contains the Kubernetes manifests for the **Document Processing and OCR Platform**, running inside the `document-ocr` namespace.

---

## 1. Manifests Overview

| File | Resource(s) | Purpose |
|---|---|---|
| `namespace.yaml` | `Namespace` (`document-ocr`) | Isolates all platform resources |
| `configmap.yaml` | `ConfigMap` (`ocr-config`) | Non-sensitive configuration (`MINIO_ENDPOINT`, `REDIS_HOST`, `OCR_LANGUAGE`, `PGDATA`, etc.) |
| `postgres-init-configmap.yaml` | `ConfigMap` (`postgres-init-sql`) | Mounts `init.sql` into PostgreSQL `/docker-entrypoint-initdb.d/` |
| `secret.yaml` | `Secret` (`postgres-secret`, `minio-secret`) | Database and MinIO credentials (**placeholder values — replace before production**) |
| `storage.yaml` | `PersistentVolumeClaim` (`postgres-pvc`, `minio-pvc`) | Persistent `ReadWriteOnce` storage (`1Gi` for Postgres, `5Gi` for MinIO) |
| `postgres-deployment.yaml` | `Deployment` (`postgres`) | `postgres:16` (1 replica, `Recreate` strategy, `pg_isready` probes) |
| `postgres-service.yaml` | `Service` (`postgres`) | `ClusterIP` on port `5432` |
| `minio-deployment.yaml` | `Deployment` (`minio`) | `pgsty/silo:RELEASE.2026-09-16T00-00-00Z` (1 replica, `Recreate` strategy, TCP probe on `9000`) |
| `minio-service.yaml` | `Service` (`minio`) | `ClusterIP` on ports `9000` (S3 API) and `9001` (Console) |
| `redis-deployment.yaml` | `Deployment` (`redis`) | `redis:7` with AOF enabled (`redis-cli ping` probes) |
| `redis-service.yaml` | `Service` (`redis`) | `ClusterIP` on port `6379` |
| `api-deployment.yaml` | `Deployment` (`api`) | `document-ocr-api:latest` (2 replicas, `/health` HTTP probes, Prometheus annotations) |
| `api-service.yaml` | `Service` (`api`) | `NodePort` on port `8000` -> `8000` |
| `worker-deployment.yaml` | `Deployment` (`worker`) | `document-ocr-worker:latest` (2 replicas, dependency initContainer, Redis & process probes) |
| `worker-service.yaml` | `Service` (`worker`) | Headless `ClusterIP: None` service for worker Pod DNS discovery |

---

## 2. Prerequisites

### 2.1 Build and Load Custom Images (Minikube)

From the repository root, build the two application images using the existing Dockerfiles and load them into Minikube (`imagePullPolicy: IfNotPresent` is configured on both deployments):

```bash
docker build -f docker/api/Dockerfile --build-arg APP_VERSION=dev -t document-ocr-api:latest api/
docker build -f docker/worker/Dockerfile -t document-ocr-worker:latest worker/

minikube image load document-ocr-api:latest
minikube image load document-ocr-worker:latest
```

*(If using a container registry such as Docker Hub, push the images and update the `image:` fields or use `kubectl set image`.)*

### 2.2 Update Placeholder Secrets

`kubernetes/secret.yaml` contains `change_me_*` placeholders so no real credentials are committed to Git. Before deploying to a shared cluster, edit the secret values locally (or create the secrets imperatively):

- Use **letters, digits, or underscores only** in passwords (avoid `@`, `:`, `/` so `DATABASE_URL` parses cleanly).
- Keep `MINIO_ROOT_PASSWORD` / `MINIO_SECRET_KEY` at least **8 characters** long.
- Ensure `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` match the embedded `DATABASE_URL`.

---

## 3. Deployment Commands

### Option A: Apply in dependency order

```bash
# 1. Namespace, ConfigMaps, Secrets, and PVCs
kubectl apply -f kubernetes/namespace.yaml
kubectl apply -f kubernetes/configmap.yaml
kubectl apply -f kubernetes/postgres-init-configmap.yaml
kubectl apply -f kubernetes/secret.yaml
kubectl apply -f kubernetes/storage.yaml

# 2. Backing services
kubectl apply -f kubernetes/postgres-deployment.yaml
kubectl apply -f kubernetes/postgres-service.yaml
kubectl apply -f kubernetes/minio-deployment.yaml
kubectl apply -f kubernetes/minio-service.yaml
kubectl apply -f kubernetes/redis-deployment.yaml
kubectl apply -f kubernetes/redis-service.yaml

# 3. Application services
kubectl apply -f kubernetes/api-deployment.yaml
kubectl apply -f kubernetes/api-service.yaml
kubectl apply -f kubernetes/worker-deployment.yaml
kubectl apply -f kubernetes/worker-service.yaml
```

### Option B: Apply the entire directory

```bash
kubectl apply -f kubernetes/namespace.yaml
kubectl apply -f kubernetes/
```

### Wait for all Pods and PVCs

```bash
kubectl get pvc -n document-ocr
kubectl rollout status deployment/postgres -n document-ocr
kubectl rollout status deployment/minio -n document-ocr
kubectl rollout status deployment/redis -n document-ocr
kubectl rollout status deployment/api -n document-ocr
kubectl rollout status deployment/worker -n document-ocr
kubectl get all -n document-ocr
```

Expected state:
- `postgres-pvc` and `minio-pvc`: `Bound`
- `api`: `2/2` Ready
- `worker`: `2/2` Ready
- `postgres`, `minio`, `redis`: `1/1` Ready

---

## 4. Accessing the Application

### Document API & Web UI

On Minikube:

```bash
minikube service api -n document-ocr --url
```

Or via port-forwarding:

```bash
kubectl port-forward -n document-ocr svc/api 8000:8000
```

Then open:
- Web UI: `http://localhost:8000/`
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`
- Prometheus metrics: `http://localhost:8000/metrics`

### MinIO Console (optional)

```bash
kubectl port-forward -n document-ocr svc/minio 9001:9001
```

Open `http://localhost:9001` and sign in with `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` from `minio-secret`.

---

## 5. Scaling

Scale API or OCR Worker replicas independently:

```bash
kubectl scale deployment/worker -n document-ocr --replicas=3
kubectl scale deployment/api -n document-ocr --replicas=2
kubectl get pods -n document-ocr -w
```

Because the worker claims rows atomically (`UPDATE ... WHERE status = 'QUEUED'`), multiple worker replicas never process the same document twice.

---

## 6. Monitoring

### 6.1 Prometheus Metrics Endpoint

`api-deployment.yaml` and `api-service.yaml` include `prometheus.io/scrape: "true"` annotations targeting `/metrics` on port `8000`. Inspect the live metrics directly:

```bash
kubectl port-forward -n document-ocr svc/api 8000:8000
curl -s http://localhost:8000/metrics
```

Exposed gauges:
- `ocr_documents_pending` — count of `UPLOADED` + `QUEUED` documents
- `ocr_documents{status="..."}` — document counts per status (`UPLOADED`, `QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED`)
- `ocr_processing_seconds_avg` — average OCR duration over the latest 200 completed documents
- `ocr_processing_seconds_max` — maximum OCR duration over the latest 200 completed documents
- `ocr_oldest_pending_age_seconds` — age in seconds of the oldest waiting document

### 6.2 Structured JSON Logs

Both `api` and `worker` emit single-line JSON logs to `stdout`:

```bash
kubectl logs -n document-ocr -l app=api --tail=50
kubectl logs -n document-ocr -l app=worker --tail=50 -f
```

### 6.3 Database Monitoring Queries

```bash
kubectl exec -n document-ocr deployment/postgres -- \
  sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT status, count(*) FROM documents GROUP BY status;"'

kubectl exec -n document-ocr deployment/postgres -- \
  sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT id, filename, error_message FROM documents WHERE status = '\''FAILED'\'';"'
```

### 6.4 Cluster Resource & Event Checks

```bash
kubectl get events -n document-ocr --sort-by=.lastTimestamp
kubectl top pods -n document-ocr   # requires metrics-server (minikube addons enable metrics-server)
```

---

## 7. Recovery Tests

Run these tests against a healthy deployment to verify high availability, self-healing, and persistent storage.

### Test 1: API Pod Failure (2 Replicas)

1. Verify `2/2` API pods are running:
   ```bash
   kubectl get pods -n document-ocr -l app=api
   ```
2. Delete one API pod while polling `/health`:
   ```bash
   API_POD=$(kubectl get pods -n document-ocr -l app=api -o jsonpath='{.items[0].metadata.name}')
   kubectl delete pod -n document-ocr "$API_POD"
   kubectl exec -n document-ocr deployment/api -- python -c "import urllib.request; print(urllib.request.urlopen('http://api:8000/health').read().decode())"
   ```
3. **Expected result**: Service stays reachable through the remaining replica, and Kubernetes automatically schedules a replacement pod back to `2/2` Ready.

### Test 2: OCR Worker Pod Failure & Self-Healing

1. Upload a PDF via the Web UI (`/`), Swagger (`/docs`), or `curl`:
   ```bash
   curl -F "file=@sample.pdf" http://localhost:8000/documents
   ```
2. Delete one worker pod:
   ```bash
   WORKER_POD=$(kubectl get pods -n document-ocr -l app=worker -o jsonpath='{.items[0].metadata.name}')
   kubectl delete pod -n document-ocr "$WORKER_POD"
   kubectl get pods -n document-ocr -l app=worker -w
   ```
3. **Expected result**:
   - Kubernetes recreates the deleted worker pod to restore `2/2` Ready.
   - The surviving worker replica continues consuming jobs from Redis.
   - If a worker died mid-OCR (`PROCESSING`), the surviving worker's `recovery_loop` reclaims it back to `QUEUED` once `STALE_PROCESSING_SECONDS` (`900s`) elapses and re-enqueues it.

### Test 3: Redis Pod Restart & Queue Recovery

1. Delete the Redis pod:
   ```bash
   kubectl delete pod -n document-ocr -l app=redis
   kubectl rollout status deployment/redis -n document-ocr
   ```
2. **Expected result**:
   - Worker readiness probe detects the brief outage and recovers once Redis passes `redis-cli ping`.
   - Any document still marked `QUEUED` in PostgreSQL is automatically re-enqueued by the worker's `recovery_loop` after `REQUEUE_AFTER_SECONDS` (`600s`).

### Test 4: PostgreSQL & MinIO PVC Persistence

1. Upload a PDF and verify it reaches `COMPLETED` and returns extracted text via `GET /documents/{id}/text`.
2. Restart both stateful pods:
   ```bash
   kubectl delete pod -n document-ocr -l app=postgres
   kubectl delete pod -n document-ocr -l app=minio
   kubectl rollout status deployment/postgres -n document-ocr
   kubectl rollout status deployment/minio -n document-ocr
   ```
3. **Expected result**:
   - Query `GET /documents` and `GET /documents/{id}/text`: metadata, status, and extracted text remain intact (`postgres-pvc`).
   - Verify the PDF object still exists in MinIO (`minio-pvc`).

---

## 8. Cleanup (Destructive)

Deleting the namespace removes all deployments, services, secrets, configmaps, and PVCs (all stored documents and database rows will be lost):

```bash
kubectl delete namespace document-ocr
```
