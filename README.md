# document-ocr-platform

Develop a distributed application that allows users to upload PDF documents, process them using an OCR service, and retrieve the extracted text.

Final project of the DevOps & Cloud Computing course: design, containerization and automated deployment of a cloud-native application (Docker Compose, Jenkins, container registry, Kubernetes).

## Team and roles

| Member | Role | Branch | Main folders |
|---|---|---|---|
| Islam | Application/API and worker developer | `feature/api-worker` | `api/`, `worker/`, `tests/` |
| Hakim | Database and storage engineer | `feature/database-storage` | `database/` |
| Imad | Containerization engineer | `feature/docker-compose` | `docker/` |
| Zaki | CI/CD engineer | `feature/jenkins-cicd` | `Jenkinsfile`, `docs/cicd.md` |
| Abdou | Kubernetes and monitoring engineer | `feature/kubernetes` | `kubernetes/` |

Git rules: nobody works directly on `main` or `dev`; every member works on a feature branch and opens a Pull Request into `dev`, which is reviewed before merging. No password, key or `.env` file is ever committed.

## Technologies

Python 3.13 and FastAPI, SQLAlchemy, PostgreSQL, MinIO (S3 object storage), Redis with RQ (job queue), Tesseract OCR with pdf2image (from Day 4), pytest, Docker, Docker Compose, Jenkins, Kubernetes (Minikube or k3s).

## Architecture

```mermaid
flowchart LR
    client([Client / Swagger]) -->|POST /documents| api[Document API<br/>FastAPI]
    api -->|store PDF| minio[(MinIO)]
    api -->|insert row| pg[(PostgreSQL)]
    api -->|enqueue document id| redis[(Redis queue)]
    redis -->|take job| worker[OCR worker]
    worker -->|download PDF| minio
    worker -->|save text and status| pg
```

Redis only carries the document id. MinIO stores the file bytes. PostgreSQL stores the metadata, the status and the extracted text. The API and the worker are two independent services (two images). Inside Docker Compose and Kubernetes they reach the other components by service name: `postgres`, `minio`, `redis`.

---

## API and OCR worker (Islam)

### Responsibilities

Develop the Document API and the OCR worker, and the communication between them: upload and validation, file storage in MinIO, the job queue, the status lifecycle, and the background processing.

### What is implemented

| Day | Result |
|---|---|
| Day 1 | FastAPI skeleton, `/health` with the application version, PostgreSQL connection and `Document` model, upload with validation, list and get endpoints, automated tests |
| Day 2 | The uploaded PDF is stored in MinIO under `documents/{document_id}/original.pdf` and linked to its row through `object_key`; cleanup and error handling |
| Day 3 | Redis queue (RQ), asynchronous worker service, atomic claim of a document, status changes `QUEUED`, `PROCESSING`, `COMPLETED` or `FAILED`. The OCR text is still a placeholder |
| Day 4 (next) | Real OCR with Tesseract and the `GET /documents/{id}/text` endpoint |

### Request flow

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant M as MinIO
    participant P as PostgreSQL
    participant R as Redis
    participant W as Worker
    C->>A: POST /documents with a PDF
    A->>A: validate the file
    A->>M: store id/original.pdf
    A->>P: insert row with status UPLOADED
    A->>P: set status QUEUED
    A->>R: enqueue the document id
    A-->>C: 201 with status QUEUED
    W->>R: take the job
    W->>P: claim the row, QUEUED becomes PROCESSING
    W->>W: run OCR
    W->>P: save the text, status COMPLETED
    C->>A: GET /documents/id
    A-->>C: current status
```

### Status lifecycle

The same five words are used by the API, the worker and the database.

| Status | Meaning | Set by |
|---|---|---|
| `UPLOADED` | File stored in MinIO and row created. Stays `UPLOADED` if Redis is down | API |
| `QUEUED` | The job is waiting in Redis | API |
| `PROCESSING` | A worker is running OCR | Worker |
| `COMPLETED` | The text is saved | Worker |
| `FAILED` | Processing failed, `error_message` explains why | Worker |

Allowed path: `UPLOADED` to `QUEUED` to `PROCESSING` to `COMPLETED` or `FAILED`. One exceptional step goes backwards (`QUEUED` to `UPLOADED`) when the job cannot be put in Redis.

### API endpoints

| Method | Path | Description | Responses |
|---|---|---|---|
| GET | `/health` | Liveness check, returns the application version | 200 |
| POST | `/documents` | Upload a PDF (form field `file`), store it and queue it | 201, 400 empty file, 413 too large, 415 not a PDF, 503 storage or queue unavailable |
| GET | `/documents` | List documents, newest first (`limit`, `offset`) | 200 |
| GET | `/documents/{id}` | Status of one document | 200, 404 |
| GET | `/documents/{id}/text` | Extracted text (planned for Day 4) | 200, 409 until `COMPLETED` |

Swagger UI: `http://localhost:8000/docs`.

### Code layout

```text
api/
  app/
    main.py                      application, routes, /health
    config.py                    settings read from environment variables
    db.py                        database engine and session
    models.py                    Document table and status values
    routes/documents.py          HTTP endpoints
    schemas/document.py          JSON returned by the API
    repositories/document_repository.py   database queries
    services/document_service.py          upload validation, object key
    services/storage_service.py           MinIO access
    services/queue_service.py             Redis queue access
worker/
  run_worker.py                  entry point, waits for jobs
  ocr_worker/
    config.py  db.py  models.py  settings, connection and table mapping of the worker
    tasks.py                     claim, process and finish a document
tests/
  api/                           API tests (fake storage and fake queue)
  worker/                        worker tests
pytest.ini
```

### Configuration (environment variables)

Real values live in a local `.env` file that Git ignores. Only the `.env.example` files are committed.

| Variable | Used by | Meaning |
|---|---|---|
| `DATABASE_URL` | API, worker | PostgreSQL connection string |
| `MINIO_ENDPOINT` | API | MinIO host and port, for example `minio:9000` |
| `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY` | API | MinIO credentials |
| `MINIO_BUCKET` | API | Bucket name, `documents` |
| `REDIS_HOST`, `REDIS_PORT` | API, worker | Redis location |
| `QUEUE_NAME` | API, worker | Queue name, `ocr` |
| `MAX_UPLOAD_MB` | API | Upload size limit, 20 by default |
| `APP_VERSION` | API | Version shown by `/health` (set by Jenkins in the pipeline) |
| `DB_AUTO_CREATE` | API | `true` only on a developer laptop; the tables come from `database/init.sql` otherwise |
| `FAKE_OCR_SECONDS` | Worker | Day 3 only, delay of the placeholder OCR |

### Run locally for development

1. Start the three supporting services (replace the values in angle brackets; the same values go in your local `.env` files):

```powershell
docker run -d --name ocr-postgres -e POSTGRES_USER=ocr -e POSTGRES_PASSWORD=<password> -e POSTGRES_DB=ocr -p 5433:5432 postgres:16-alpine
docker run -d --name ocr-minio -p 9000:9000 -p 9001:9001 -e MINIO_ROOT_USER=<user> -e MINIO_ROOT_PASSWORD=<password> -v ocr-minio-data:/data docker.io/pgsty/silo:RELEASE.2026-09-16T00-00-00Z server /data --console-address ":9001"
docker run -d --name ocr-redis -p 6379:6379 redis:7-alpine
```

The official `minio/minio` image was removed from Docker Hub, so the project uses `pgsty/silo`, a compatible community fork (same variables, ports and command). PostgreSQL is published on port 5433 to avoid a clash with a PostgreSQL installed on the laptop.

2. Create the virtual environment and install the dependencies:

```powershell
python -m venv api\.venv
api\.venv\Scripts\Activate.ps1
pip install -r api/requirements.txt -r worker/requirements.txt
```

3. Copy `api/.env.example` to `api/.env` and `worker/.env.example` to `worker/.env`, and fill in the values (use `127.0.0.1` for the hosts, port `5433` for PostgreSQL, and `DB_AUTO_CREATE=true` in `api/.env` only).

4. Start the API (terminal 1) and the worker (terminal 2):

```powershell
cd api
uvicorn app.main:app --reload
```

```powershell
cd worker
python run_worker.py
```

5. Open `http://localhost:8000/docs`, upload a PDF and watch the status change from `QUEUED` to `COMPLETED`.

### Automated tests

```powershell
pip install -r api/requirements.txt -r worker/requirements.txt
pytest
```

19 tests (13 API, 6 worker). They need no PostgreSQL, MinIO or Redis: the database is an in-memory SQLite database, and the storage and the queue are replaced by fakes. The Jenkins Test stage runs the same command.

### Design decisions

- **Two independent services.** The API never imports the worker code: it sends the task path as text (`ocr_worker.tasks.process_document`). Each service has its own configuration, model and dependencies, so each can be built as its own image and scaled alone.
- **Redis carries only the document id.** The PDF bytes stay in MinIO, the results in PostgreSQL.
- **Status before queue.** The API sets `QUEUED` before putting the job in Redis, so a fast worker always finds the row in `QUEUED`. If Redis fails, the row goes back to `UPLOADED` and the API never reports `QUEUED` without a job.
- **Atomic claim.** The worker moves a document from `QUEUED` to `PROCESSING` with one `UPDATE ... WHERE status = 'QUEUED'`. Only one worker can win, so two worker replicas never process the same document and a duplicate job is skipped (idempotency).
- **Configuration from the environment.** No credentials in the code; the same images run in Docker Compose and Kubernetes.

### Failure handling

| Situation | Behavior |
|---|---|
| Invalid upload (not a PDF, empty, too large) | 415, 400 or 413, nothing is stored |
| MinIO unavailable | 503, no row is created |
| Database error after the upload | The stored file is deleted again |
| Redis unavailable | 503, the file is kept, the row stays `UPLOADED` |
| Duplicate or unknown job | The worker skips it |
| Error during processing | The row becomes `FAILED` with an `error_message` |

### Known limits and next steps

- Day 4: real OCR (Tesseract, pdf2image) and the `/text` endpoint.
- Day 5: retries, recovery of documents left in `PROCESSING` after a worker crash, re-queueing of documents left in `QUEUED`, and the `/metrics` endpoint.
- Day 6 and 7: simple web page, integration with Docker Compose, service contract and sequence diagram in `docs/`.
- On Windows the worker runs jobs inside its own process (development only); Linux containers use the normal forking RQ worker.

### My commits and Pull Requests

_Add the links to the merged Pull Requests here._

---

## Database and storage (Hakim)

_To complete: schema (`database/init.sql`), PostgreSQL and MinIO persistence (volumes, PersistentVolumeClaims), backup and restore, monitoring queries, tests and screenshots._

---

## Docker and Docker Compose (Imad)

### Responsibilities

Containerize the two custom services (API and OCR worker), and write the Docker Compose file that runs the complete application locally: the two services and the three supporting services (PostgreSQL, MinIO, Redis), with persistent volumes and networking by service name.

### What is implemented

| Item | Description |
|---|---|
| `docker/api/Dockerfile` | Image of the Document API. Base `python:3.13-slim`, dependencies installed before the code (Docker layer cache), non-root user, `APP_VERSION` build argument shown by `/health`, `HEALTHCHECK` on `/health`, starts `uvicorn` on `0.0.0.0:8000`. Build context: `api/`. |
| `docker/worker/Dockerfile` | Image of the OCR worker. Same base, plus Tesseract OCR and Poppler installed with `apt-get`, non-root user, starts `python run_worker.py`. No port and no healthcheck: the worker only reads the Redis queue. Build context: `worker/`. |
| `docker/*/Dockerfile.dockerignore` | Keeps `__pycache__`, virtual environments and `.env` files out of the images. |
| `docker-compose.yml` (repository root) | Runs the five services: `postgres`, `minio`, `redis`, `api` and `worker`. |
| `.env.example` | Template of the variables read by Compose. The real `.env` is ignored by Git. |

The Dockerfiles live in `docker/` while their build contexts are `api/` and `worker/`, so the application folders are not modified.

### Services

| Service | Image | Published port | Data volume | Role |
|---|---|---|---|---|
| `postgres` | `postgres:16` | `5433` (container `5432`) | `pgdata` | Metadata, status and extracted text. `database/init.sql` creates the tables on the first start. Healthcheck with `pg_isready`. |
| `minio` | `pgsty/silo` (MinIO-compatible) | `9000` (S3 API), `9001` (console) | `silodata` | Stores the original PDF files. |
| `redis` | `redis:7` | `6379` | `redisdata` | Job queue, with AOF persistence. |
| `api` | built from `docker/api/Dockerfile` | `8000` | none | Document API, Swagger and the upload web page. |
| `worker` | built from `docker/worker/Dockerfile` | none | none | Runs the OCR jobs. Can be started in several replicas. |

The official `minio/minio` image was removed from Docker Hub, so the project uses `pgsty/silo`, a compatible community fork (same variables, ports and command).

### Networking

Compose creates one network for the project. Every service reaches the others by its service name, never by `localhost`:

| From | To | Address |
|---|---|---|
| `api`, `worker` | PostgreSQL | `postgres:5432` |
| `api`, `worker` | MinIO | `minio:9000` |
| `api`, `worker` | Redis | `redis:6379` |

The port `5433` of PostgreSQL is only the port published on the host (to avoid a clash with a local PostgreSQL). Inside the network the port is `5432`.

`api` and `worker` wait for PostgreSQL to be healthy (`depends_on` with `condition: service_healthy`) and restart automatically if they stop (`restart: unless-stopped`).

### Configuration

No password is written in a Dockerfile or in the Compose file. Compose reads the values from a local `.env` file (ignored by Git) and injects them into the containers as environment variables.

| Variable | Used for |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | PostgreSQL account, also used to build `DATABASE_URL` of the API and the worker |
| `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD` | MinIO account, also used by the API and the worker as `MINIO_ACCESS_KEY` and `MINIO_SECRET_KEY` |
| `APP_VERSION` (optional) | Version shown by `/health`, `dev` by default. Jenkins sets it to the Git commit ID. |

Use letters and digits only in the passwords: characters such as `@`, `:` or `/` would break the PostgreSQL connection URL.

### Run the application with Docker Compose

Prerequisites: Docker Desktop (or Docker Engine with the Compose plugin) running.

1. Create the `.env` file from the template and fill in the values:

```bash
cp .env.example .env        # Windows: copy .env.example .env
```

2. Build the images and start the five services:

```bash
docker compose up -d --build
docker compose ps
```

All services must be `running`, and `postgres` and `api` `healthy`. The first build is longer because Tesseract and the dependencies are downloaded.

3. Use the application:

| What | Address |
|---|---|
| Web page (upload a PDF, follow its status, read the text) | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |
| Health check | http://localhost:8000/health |
| Metrics | http://localhost:8000/metrics |
| MinIO console (login with `MINIO_ROOT_USER` and `MINIO_ROOT_PASSWORD`) | http://localhost:9001 |

Upload a PDF: its status goes from `QUEUED` to `PROCESSING` and `COMPLETED`, then `GET /documents/{id}/text` returns the extracted text. The `documents` bucket is created in MinIO by the API at the first upload.

### Useful commands

```bash
docker compose logs -f worker      # follow the logs of a service
docker compose up -d --scale worker=2   # run two OCR workers
docker compose restart worker      # restart a service
docker compose exec postgres psql -U <POSTGRES_USER> -d <POSTGRES_DB> -c "SELECT id, status, filename FROM documents;"
docker compose exec redis redis-cli ping
docker compose down                # stop and remove the containers, keep the data
docker compose down -v             # also delete the volumes (all data is lost)
```

With two workers, an atomic claim in the database guarantees that a document is processed by only one of them.

### Build the images alone (used by Jenkins)

```bash
docker build -f docker/api/Dockerfile --build-arg APP_VERSION=<tag> -t <registry>/document-ocr-api:<tag> api
docker build -f docker/worker/Dockerfile -t <registry>/document-ocr-worker:<tag> worker
```

### Design decisions

- **Two independent images.** The API and the worker have their own Dockerfile, dependencies and configuration, so they are built, versioned and scaled separately.
- **Layer cache.** `requirements.txt` is copied and installed before the source code, so a code change does not reinstall the dependencies.
- **Lightweight and safer images.** `slim` base image, no pip cache, and a non-root user in both images.
- **Configuration from the environment.** The images contain no credential, so the same images run in Docker Compose and in Kubernetes (ConfigMap and Secret).
- **Persistent data.** PostgreSQL, MinIO and Redis use named volumes, so the data survives `docker compose down` and a container restart.
- **Start order and recovery.** The services wait for a healthy database, and `restart: unless-stopped` brings back a stopped container.

### Troubleshooting

| Problem | Cause and fix |
|---|---|
| `failed to connect to the docker API` | Docker Desktop is not running. Start it and wait for "Engine running". |
| `variable is not set` warnings, PostgreSQL exits at startup | The `.env` file is missing or incomplete. Create it from `.env.example`, then `docker compose down -v` and `docker compose up -d`. |
| `relation "documents" does not exist` | `init.sql` runs only when the `pgdata` volume is created. Run `docker compose down -v`, then `docker compose up -d`. |
| `port is already allocated` | Another program or container uses the port (`8000`, `5433`, `6379`, `9000`, `9001`). Stop it or change the published port. |

## Jenkins pipeline and container registry (Zaki)

_To complete: Jenkinsfile stages (checkout, build, test, build images, tag images, push images, deploy), image tagging with the commit id, registry link, failing-test demonstration._

---

## Kubernetes and monitoring (Abdou)

_To complete: manifests, deployment instructions for Minikube or k3s, scaling to two replicas, pod recovery, monitoring (logs, optional Prometheus and Grafana)._
