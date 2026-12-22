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

Python 3.13 and FastAPI, SQLAlchemy, PostgreSQL, MinIO (S3 object storage), Redis with RQ (job queue), Tesseract OCR with pdf2image, pytest, Docker, Docker Compose, Jenkins, Kubernetes (Minikube or k3s).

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

Develop the Document API and the OCR worker, and the communication between them: upload and validation, file storage in MinIO, the job queue, the status lifecycle, the background OCR, the reliability features (retries and recovery), monitoring, and the web page.

### What is implemented

| Step | Result |
|---|---|
| Day 1 | FastAPI application, `/health` with the version, PostgreSQL connection and `Document` model, upload with validation, list and get endpoints, tests |
| Day 2 | The uploaded PDF is stored in MinIO (`documents/{document_id}/original.pdf`) and linked to its row (`object_key`); cleanup on failure |
| Day 3 | Redis queue (RQ), independent worker service, atomic claim of a document, status changes |
| Day 4 | Real OCR: the worker downloads the PDF, renders the pages with Poppler (pdf2image) and reads them with Tesseract. `GET /documents/{id}/text` |
| Day 5 | Automatic retries after temporary errors, recovery of documents left behind by a dead worker or a lost job, `/metrics` (pending tasks, processing time), JSON logs, contract tests |
| Day 6 | Web page served by the API (`GET /`): upload, live status, extracted text, document list |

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

The same five words are used by the API, the worker and the database (`database/init.sql`).

| Status | Meaning | Set by |
|---|---|---|
| `UPLOADED` | File stored in MinIO and row created | API |
| `QUEUED` | The job is waiting in Redis | API |
| `PROCESSING` | A worker is running OCR | Worker |
| `COMPLETED` | The text is saved | Worker |
| `FAILED` | Processing failed, `error_message` explains why | Worker, or the recovery check |

Normal path: `UPLOADED` to `QUEUED` to `PROCESSING` to `COMPLETED` or `FAILED`. Three exceptional steps exist:
- `QUEUED` to `UPLOADED`: Redis was down at upload time (the API answers 503 and never leaves a document `QUEUED` without a job).
- `PROCESSING` to `QUEUED`: a temporary error is retried, or a dead worker is recovered.
- `UPLOADED` to `FAILED`: the document stayed `UPLOADED` for more than an hour (its job was never queued).

### API endpoints

| Method | Path | Description | Responses |
|---|---|---|---|
| GET | `/` | The web page | 200 |
| GET | `/health` | Liveness check, returns the application version | 200 |
| GET | `/metrics` | Prometheus text: pending documents, documents per status, average and maximum OCR time, age of the oldest pending document | 200 |
| POST | `/documents` | Upload a PDF (form field `file`), store it and queue it | 201, 400 empty file, 413 too large, 415 not a PDF, 503 storage or queue unavailable |
| GET | `/documents` | List documents, newest first (`limit`, `offset`) | 200 |
| GET | `/documents/{id}` | Status of one document | 200, 404 |
| GET | `/documents/{id}/text` | Extracted text | 200, 404, 409 while not `COMPLETED` (or `FAILED`, with the reason) |

Swagger UI: `http://localhost:8000/docs`.

### Code layout

```text
api/app/
  main.py                      application, routes, web page, /health
  config.py  db.py  models.py  settings, database connection, Document table
  logging_config.py            JSON logs
  routes/documents.py          document endpoints
  routes/metrics.py            /metrics
  schemas/document.py          JSON returned by the API
  repositories/document_repository.py   database queries
  services/document_service.py          upload validation, object key
  services/storage_service.py           MinIO access
  services/queue_service.py             Redis queue access (job + retry policy)
  services/metrics_service.py           monitoring numbers
  static/                      the web page
worker/
  run_worker.py                entry point: worker + background recovery check
  ocr_worker/
    config.py  db.py  models.py  logging_config.py
    tasks.py                   the job: claim, OCR, finish, retry
    storage.py                 download the PDF from MinIO
    ocr.py                     Poppler + Tesseract
    recovery.py                repairs stale documents
tests/
  api/  worker/                unit tests (fake storage, fake queue, fake Redis)
  test_contract.py             the services use the same status words and task path
  test_logging.py
pytest.ini
```

### Configuration (environment variables)

Real values live in a local `.env` file that Git ignores. Only the `.env.example` files are committed.

| Variable | Used by | Meaning |
|---|---|---|
| `DATABASE_URL` | API, worker | PostgreSQL connection string |
| `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET` | API, worker | MinIO location, credentials and bucket (`documents`) |
| `REDIS_HOST`, `REDIS_PORT`, `QUEUE_NAME` | API, worker | Redis location and queue name (`ocr`) |
| `MAX_UPLOAD_MB` | API | Upload size limit (20) |
| `APP_VERSION` | API | Version shown by `/health` (set by Jenkins) |
| `DB_AUTO_CREATE` | API | `true` only on a developer laptop; otherwise tables come from `database/init.sql` |
| `JOB_TIMEOUT`, `JOB_RETRIES` | API, worker | Seconds allowed for one job (600), automatic retries (3) |
| `LOG_LEVEL` | API, worker | Log level (`INFO`) |
| `OCR_LANGUAGE`, `OCR_DPI`, `MAX_PAGES` | Worker | Tesseract language pack (`eng`), page resolution (200), page limit (20) |
| `TESSERACT_CMD`, `POPPLER_PATH` | Worker | Windows only, when the tools are not in `PATH` |
| `RETRY_BACKOFF_SECONDS`, `STALE_PROCESSING_SECONDS`, `REQUEUE_AFTER_SECONDS`, `ABANDONED_AFTER_SECONDS`, `RECOVERY_INTERVAL_SECONDS` | Worker | Retry pause (2 s, doubled each time), and the recovery check limits (900 s, 600 s, 3600 s, every 60 s) |

### Run locally for development

1. Start PostgreSQL, MinIO and Redis with the root `docker-compose.yml` (see `database/README.md`).
2. Install **Tesseract** and **Poppler** (needed by the worker outside Docker). On Windows, install Tesseract with the UB Mannheim installer and download a Windows build of Poppler; if they are not in `PATH`, set `TESSERACT_CMD` and `POPPLER_PATH` in `worker/.env`. In the Docker image they come from the packages `tesseract-ocr` and `poppler-utils`.
3. Create the virtual environment and install the dependencies:

```powershell
python -m venv api\.venv
api\.venv\Scripts\Activate.ps1
pip install -r api/requirements.txt -r worker/requirements.txt
```

4. Copy `api/.env.example` to `api/.env` and `worker/.env.example` to `worker/.env`, and fill in the values (`DB_AUTO_CREATE=true` in `api/.env` only).
5. Start the API (terminal 1) and the worker (terminal 2):

```powershell
cd api
uvicorn app.main:app --reload
```

```powershell
cd worker
python run_worker.py
```

6. Open `http://localhost:8000/`, upload a PDF and read the text.

### Automated tests

```powershell
pytest
```

64 tests. They need no PostgreSQL, MinIO or Redis: the database is in memory (SQLite), and the storage, the queue and Redis are replaced by fakes. Two tests use the real Tesseract and Poppler and are skipped when they are not installed. The Jenkins Test stage runs the same command. `tests/test_contract.py` is also used for the failed-pipeline demonstration: changing one status word makes the pipeline fail and blocks the deployment.

### Design decisions

- **Two independent services.** The API never imports the worker code: it sends the task path as text (`ocr_worker.tasks.process_document`). Each service has its own configuration, model and dependencies, so each is built as its own image and scaled alone.
- **Redis carries only the document id.** The PDF bytes stay in MinIO and the results in PostgreSQL.
- **Status before queue.** The API sets `QUEUED` before putting the job in Redis, so a fast worker always finds the row `QUEUED`. If Redis fails, the row goes back to `UPLOADED`.
- **Atomic claim.** The worker moves a document from `QUEUED` to `PROCESSING` with one `UPDATE ... WHERE status = 'QUEUED'`. Only one worker can win, so replicas never process the same document and a duplicate job is skipped.
- **Permanent and temporary errors.** A problem with the document itself (corrupt or too long PDF) fails at once. A temporary problem (MinIO or database) puts the document back in `QUEUED` and RQ retries the job with growing pauses; the document fails only when the retries are used up.
- **Recovery.** A background check in each worker repairs documents that nobody will finish: stuck in `PROCESSING` (the worker died), stuck in `QUEUED` (the job was lost) or stuck in `UPLOADED` (never queued). Every change is a conditional `UPDATE`, so several workers can run it together.
- **Configuration from the environment.** No credentials in the code; the same images run in Docker Compose and Kubernetes.
- **Web page without a build step.** Plain HTML, CSS and JavaScript served by the API itself: no extra service, no Node.js in the images. All server data is written to the page as text, never as HTML.

### Failure handling

| Situation | Behavior |
|---|---|
| Invalid upload (not a PDF, empty, too large) | 415, 400 or 413, nothing is stored |
| MinIO unavailable at upload | 503, no row is created |
| Database error after the upload | The stored file is deleted again |
| Redis unavailable at upload | 503, the file is kept, the row stays `UPLOADED` (then `FAILED` after an hour) |
| Duplicate or unknown job | The worker skips it |
| Corrupt or too long PDF | `FAILED` with a readable `error_message`, no retry |
| MinIO or database problem while processing | Back to `QUEUED`, automatic retries, then `FAILED` |
| Worker killed during OCR | Recovered after 15 minutes: back to `QUEUED` and a new job |
| Lost job (Redis restart, API crash) | Sent again after 10 minutes |

### Monitoring

`GET /metrics` serves Prometheus-format numbers (`ocr_documents_pending`, `ocr_documents{status=...}`, `ocr_processing_seconds_avg`, `ocr_processing_seconds_max`, `ocr_oldest_pending_age_seconds`). Logs are JSON lines on standard output (`kubectl logs`, `docker compose logs`), with the `document_id` when relevant.

### Known limits

- No authentication: anyone who can reach the API can see all documents.
- The web page refreshes by polling, so updates can take up to a few seconds.
- OCR quality depends on the scan quality; only the languages installed for Tesseract are read (`OCR_LANGUAGE`).
- On Windows the worker runs jobs inside its own process (development only); Linux containers use the normal forking RQ worker.
- A retry pause blocks the worker for a few seconds.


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


## Kubernetes Deployment, Monitoring, and Recovery Guide(Abd-el Moutaleb)

This directory contains the Kubernetes manifests for the **Document Processing and OCR Platform**, running inside the `document-ocr` namespace.

This guide covers Minikube installation, application deployment, Kubernetes resource management, scaling, automatic recovery, Prometheus metrics, and Grafana monitoring.

---

## 1. Minikube Installation

Minikube is used to run a local Kubernetes cluster for deploying and testing the Document OCR Platform.

### 1.1 Start Minikube

```bash
minikube start --driver=docker
```

### 1.2 Verify the Kubernetes Cluster

```bash
minikube status
kubectl cluster-info
kubectl get nodes
kubectl get namespaces
```

---

## 2. Manifests Overview

| File | Resource(s) | Purpose |
|---|---|---|
| `namespace.yaml` | Namespace (`document-ocr`) | Isolates all platform resources |
| `configmap.yaml` | ConfigMap (`ocr-config`) | Non-sensitive application configuration |
| `postgres-init-configmap.yaml` | ConfigMap (`postgres-init-sql`) | Mounts initialization SQL into PostgreSQL |
| `secret.yaml` | Secrets (`postgres-secret`, `minio-secret`) | Database and MinIO credentials |
| `storage.yaml` | PVCs (`postgres-pvc`, `minio-pvc`) | Persistent storage for PostgreSQL and MinIO |
| `postgres-deployment.yaml` | Deployment (`postgres`) | PostgreSQL database |
| `postgres-service.yaml` | Service (`postgres`) | Internal PostgreSQL access on port 5432 |
| `minio-deployment.yaml` | Deployment (`minio`) | Object storage service |
| `minio-service.yaml` | Service (`minio`) | Internal MinIO access on ports 9000 and 9001 |
| `redis-deployment.yaml` | Deployment (`redis`) | Redis queue with AOF enabled |
| `redis-service.yaml` | Service (`redis`) | Internal Redis access on port 6379 |
| `api-deployment.yaml` | Deployment (`api`) | API application with 2 replicas and health probes |
| `api-service.yaml` | Service (`api`) | API access through NodePort |
| `worker-deployment.yaml` | Deployment (`worker`) | OCR Worker with 2 replicas |
| `worker-service.yaml` | Service (`worker`) | Headless service for Worker Pod discovery |

---

## 3. Prerequisites

### 3.1 Build and Load Custom Images

From the repository root, build the API and Worker images:

```bash
docker build -f docker/api/Dockerfile --build-arg APP_VERSION=dev -t document-ocr-api:latest api/

docker build -f docker/worker/Dockerfile -t document-ocr-worker:latest worker/
```

Load the images into Minikube:

```bash
minikube image load document-ocr-api:latest
minikube image load document-ocr-worker:latest
```

If using a container registry such as Docker Hub, push the images and update the Kubernetes image references accordingly.

### 3.2 Update Placeholder Secrets

The `kubernetes/secret.yaml` file contains placeholder credentials.

Before deploying to a shared or production environment:

- Replace placeholder passwords.
- Use secure credentials.
- Ensure PostgreSQL username, password, and database match the application configuration.
- Keep MinIO credentials consistent with the MinIO configuration.

Never commit real production credentials to GitHub.

---

## 4. Kubernetes Deployment

### 4.1 Create the Namespace

```bash
kubectl apply -f kubernetes/namespace.yaml
```

### 4.2 Apply the Kubernetes Manifests

```bash
kubectl apply -f kubernetes/
```

This deploys the API, Worker, PostgreSQL, Redis, MinIO, Services, ConfigMaps, Secrets, and storage resources.

### 4.3 Wait for Deployments

```bash
kubectl rollout status deployment/postgres -n document-ocr
kubectl rollout status deployment/minio -n document-ocr
kubectl rollout status deployment/redis -n document-ocr
kubectl rollout status deployment/api -n document-ocr
kubectl rollout status deployment/worker -n document-ocr
```

### 4.4 Verify Pods, Services, and Storage

```bash
kubectl get pods -n document-ocr
kubectl get deployments -n document-ocr
kubectl get services -n document-ocr
kubectl get pvc -n document-ocr
kubectl get all -n document-ocr
```

Expected state:

- PostgreSQL PVC: `Bound`
- MinIO PVC: `Bound`
- API: `2/2` Ready
- Worker: `2/2` Ready
- PostgreSQL: `1/1` Ready
- MinIO: `1/1` Ready
- Redis: `1/1` Ready

---

## 5. Accessing the Application

### 5.1 Document API and Web UI

Get the Minikube API service URL:

```bash
minikube service api -n document-ocr --url
```

Alternatively, use port forwarding:

```bash
kubectl port-forward -n document-ocr svc/api 8000:8000
```

Available endpoints:

- Web UI: `http://localhost:8000/`
- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`
- Prometheus metrics: `http://localhost:8000/metrics`

### 5.2 MinIO Console

Expose the MinIO console:

```bash
kubectl port-forward -n document-ocr svc/minio 9001:9001
```

Open:

`http://localhost:9001`

Sign in using the credentials configured in `minio-secret`.

---

## 6. Scaling

Kubernetes allows the API and OCR Worker replicas to be scaled independently.

### 6.1 Scale the Worker

Increase the Worker replicas to 3:

```bash
kubectl scale deployment worker --replicas=3 -n document-ocr
```

Verify:

```bash
kubectl get pods -n document-ocr
kubectl get deployments -n document-ocr
```

Restore the original configuration:

```bash
kubectl scale deployment worker --replicas=2 -n document-ocr
```

### 6.2 Scale the API

```bash
kubectl scale deployment api --replicas=3 -n document-ocr
```

Restore:

```bash
kubectl scale deployment api --replicas=2 -n document-ocr
```

Monitor the Pods during scaling:

```bash
kubectl get pods -n document-ocr -w
```

Because the Worker claims database rows atomically using `UPDATE ... WHERE status = 'QUEUED'`, multiple Worker replicas can process jobs without claiming the same document simultaneously.

---

## 7. Monitoring

### 7.1 Prometheus Metrics Endpoint

The API Deployment and Service include Prometheus scrape annotations targeting `/metrics` on port `8000`.

Expose the API:

```bash
kubectl port-forward -n document-ocr svc/api 8000:8000
```

Inspect metrics:

```bash
curl -s http://localhost:8000/metrics
```

Available application metrics include:

- `ocr_documents_pending` — Number of uploaded and queued documents.
- `ocr_documents{status="..."}` — Document counts by processing status.
- `ocr_processing_seconds_avg` — Average OCR processing duration.
- `ocr_processing_seconds_max` — Maximum OCR processing duration.
- `ocr_oldest_pending_age_seconds` — Age of the oldest pending document.

### 7.2 Structured JSON Logs

The API and Worker emit JSON logs to standard output.

View API logs:

```bash
kubectl logs -n document-ocr -l app=api --tail=50
```

View Worker logs:

```bash
kubectl logs -n document-ocr -l app=worker --tail=50 -f
```

### 7.3 Database Monitoring Queries

Count documents by status:

```bash
kubectl exec -n document-ocr deployment/postgres -- \
  sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT status, count(*) FROM documents GROUP BY status;"'
```

Inspect failed documents:

```bash
kubectl exec -n document-ocr deployment/postgres -- \
  sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT id, filename, error_message FROM documents WHERE status = '\''FAILED'\'';"'
```

### 7.4 Cluster Resource and Event Checks

```bash
kubectl get events -n document-ocr --sort-by=.lastTimestamp
kubectl top pods -n document-ocr
```

The `kubectl top` command requires the Metrics Server.

On Minikube, enable it with:

```bash
minikube addons enable metrics-server
```

---

## 8. Grafana Monitoring Dashboard

Grafana was installed as part of the `kube-prometheus-stack` Helm chart to visualize Kubernetes cluster metrics and monitor application resource utilization.

### 8.1 Install Helm

Verify Helm:

```bash
helm version
```

Add the Prometheus Community repository:

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
```

### 8.2 Install Prometheus and Grafana

Install the monitoring stack in the dedicated `monitoring` namespace:

```bash
helm install monitoring prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace
```

Verify the monitoring components:

```bash
kubectl get pods -n monitoring
kubectl get services -n monitoring
kubectl get deployments -n monitoring
```

### 8.3 Access Grafana

Expose Grafana locally using Kubernetes port forwarding:

```bash
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```

Open the Grafana interface:

`http://localhost:3000`

Default username:

`admin`

Retrieve the administrator password:

```bash
kubectl get secret monitoring-grafana -n monitoring \
  -o jsonpath="{.data.admin-password}" | base64 --decode
echo
```

### 8.4 Grafana Dashboards

Grafana dashboards provide visual information about Kubernetes resources and application performance.

The monitoring dashboards include:

- **CPU Usage:** CPU consumption by Pods and containers.
- **Memory Usage:** RAM utilization and memory limits.
- **Network Traffic:** Network activity and traffic exchanged by Kubernetes components.
- **Storage Monitoring:** Persistent volume and storage usage information.
- **Pod Monitoring:** Pod status and container resource utilization.
- **Namespace Monitoring:** Resource consumption within the `document-ocr` namespace.

### 8.5 Resource Analysis

Grafana was used to observe cluster resource consumption during deployment and scaling tests.

The dashboards help identify resource-intensive workloads, monitor CPU and memory usage, and analyze application behavior.

This monitoring setup improves observability by providing centralized visualization of Kubernetes metrics.

---

## 9. Recovery Tests

These tests verify Kubernetes self-healing, service availability, and persistent storage.

### Test 1: API Pod Failure

Check API Pods:

```bash
kubectl get pods -n document-ocr -l app=api
```

Delete one API Pod:

```bash
API_POD=$(kubectl get pods -n document-ocr -l app=api -o jsonpath='{.items[0].metadata.name}')

kubectl delete pod -n document-ocr "$API_POD"
```

Observe recovery:

```bash
kubectl get pods -n document-ocr -l app=api -w
```

Expected result:

Kubernetes automatically recreates the deleted Pod and restores the desired number of API replicas.

### Test 2: OCR Worker Pod Failure

Delete one Worker Pod:

```bash
WORKER_POD=$(kubectl get pods -n document-ocr -l app=worker -o jsonpath='{.items[0].metadata.name}')

kubectl delete pod -n document-ocr "$WORKER_POD"
```

Observe recovery:

```bash
kubectl get pods -n document-ocr -l app=worker -w
```

Expected result:

- Kubernetes recreates the deleted Worker Pod.
- The remaining Worker continues processing jobs from Redis.
- The Deployment restores the desired replica count.

If a Worker fails during OCR processing, the application recovery loop can reclaim stale processing jobs according to the configured recovery timeout.

### Test 3: Redis Pod Restart

Delete the Redis Pod:

```bash
kubectl delete pod -n document-ocr -l app=redis
```

Verify recovery:

```bash
kubectl rollout status deployment/redis -n document-ocr
kubectl get pods -n document-ocr
```

Expected result:

- Kubernetes recreates the Redis Pod.
- Worker readiness probes detect Redis availability.
- Workers resume queue processing after Redis becomes available.

### Test 4: PostgreSQL and MinIO Persistence

Upload a PDF and verify that processing completes.

Restart the PostgreSQL and MinIO Pods:

```bash
kubectl delete pod -n document-ocr -l app=postgres
kubectl delete pod -n document-ocr -l app=minio
```

Wait for recovery:

```bash
kubectl rollout status deployment/postgres -n document-ocr
kubectl rollout status deployment/minio -n document-ocr
```

Expected result:

- PostgreSQL data remains available through `postgres-pvc`.
- Document metadata and processing status remain intact.
- MinIO objects remain available through `minio-pvc`.

---

## 10. Cleanup (Destructive)

Deleting the namespace removes all Deployments, Services, Secrets, ConfigMaps, and PersistentVolumeClaims in the `document-ocr` namespace.

**Warning:** This may permanently remove stored documents and database records.

```bash
kubectl delete namespace document-ocr
```

To remove the monitoring stack:

```bash
helm uninstall monitoring -n monitoring
```

---

## Conclusion

The Kubernetes environment provides container orchestration, application deployment, scaling, and automatic Pod recovery for the Document Processing and OCR Platform.

Prometheus and Grafana provide monitoring and visualization of Kubernetes metrics, including CPU, memory, network traffic, and storage usage.

Together, these tools improve application availability, resource management, and observability in the Kubernetes environment.
