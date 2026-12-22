# Kubernetes Deployment, Monitoring, and Recovery Guide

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