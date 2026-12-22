# Student 4 – Zaki: Weekly Contribution Report

## 1. Project Overview
**Document OCR Platform** (`zakbgr/document-ocr-platform`) processes uploaded PDF documents and extracts their text. It uses FastAPI, an OCR worker (Tesseract), PostgreSQL, Redis and MinIO, with Docker, Minikube and Jenkins.

## 2. My Role and Responsibilities
Git workflow coordination, Jenkins CI/CD, Docker Hub publishing and CI/CD documentation.

| Category | Content |
|---|---|
| Implemented by me | `Jenkinsfile` on `dev`, `docs/cicd.md`, initial repository structure |
| Integration and coordination | Pull requests, branch synchronisation, a merge conflict |
| Teammates' implementations | API and worker, database/storage, Dockerfiles and Compose, Kubernetes manifests |
| Not implemented | See Section 10 |

## 3. Technologies and Tools Used
Git, GitHub, Jenkins (declarative pipeline, credentials, JUnit), Python, pytest, Docker, Docker Hub, Kubernetes (`kubectl`, Minikube) and Bash.

## 4. Weekly Progress and Contributions
*Weeks are approximate 7-day periods from repository creation. Objectives and challenges are inferred from commits and PRs.*

### Week 1 – 27 November to 3 December 2026
**Objectives:** Establish the repository, workflow and CI/CD preparation.

**Activities and implementation**
- Created the repository (`112fd81`).
- Added the folder structure, `.gitignore` and initial CI/CD documentation (`c0860d9`).
- Documented the `main` / `dev` / `feature/*` branching model and planned pipeline stages.
- Opened PR #1 (`feature/jenkins-cicd` → `dev`).

**Challenges and solutions:** The pipeline depended on components not yet written; I documented these dependencies.

**Results:** Repository foundation prepared; PR #1 was merged in Week 2.

**Git evidence:** `112fd81`, `c0860d9`, PR #1.

### Week 2 – 4 to 10 December 2026
**Objectives:** Build the CI pipeline, integrate team components and publish images.

**Personally implemented**
- Checkout stage (`8dd4625`), automated tests (`976161d`) and API image build (`3484ad3`).
- JUnit reporting and Worker image build (`291ea16`).
- Docker Hub publishing with commit and `latest` tags (`1bbd8c1`).
- Push stage restructuring with 10-minute timeouts (`dbdac23`).
- CI/CD documentation updates (`ec37b03`, `265f196`).

**Integration and coordination**
- Merged teammates' PRs #2, #3, #5 and #7 into `dev`.
- Resolved a `.gitignore` conflict (`a1f2bb6`).
- Synchronised `dev` into the Jenkins branch (`28a6de0`, `603e622`).

**Challenges and solutions:** Corrected the Worker build context from the repository root to `worker/` (`76dfe2e`).

**Results:** Checkout, tests, image builds and publishing were merged into `dev`.

**Git evidence:** PR #8 (`d374951`), PR #9 (`d005ae0`).

### Week 3 – 11 to 13 December 2026
**Objectives:** Validate images, automate deployment and harden delivery.

**Personally implemented**
- Docker smoke tests using Redis, API `/health`, OCR tool checks and a worker log check (`59b4127`).
- Moved smoke tests before image publishing (`1b47503`).
- Kubernetes deployment stage with commit-tagged images and rollout checks (`c21a8b8`).
- Reworked image substitution and raised rollout timeouts from 180 to 300 seconds (`347c158`).
- Loaded local images directly into Minikube (Docker or containerd), deploying before the push (`d94cf47`).
- Added checkout retries, a 90-minute pipeline timeout, no concurrent builds, push retries and `UNSTABLE` status for registry failures (`d94cf47`).
- Updated documentation (`c63c743`).
- Hardened the pipeline (`4453732`).

**Hardening in `4453732`**
- Deployment from `dev`; publishing from `dev` and `main`; `latest` only from `main`.
- Manual parameter to deploy and publish a commit tag from another branch.
- PostgreSQL in smoke tests, with schema initialisation and a database-backed API query.
- Worker registration check through Redis.
- Secret existence check, infrastructure rollout waits, new pods on each build and rollout diagnostics.
- Temporary Docker configuration, `--pull` builds and a cleared virtual environment.
- Build log rotation and removal of local build images after success.

**Challenges and solutions**

| Challenge | Solution | Evidence |
|---|---|---|
| Push ran before smoke testing | Reordered stages | `1b47503` |
| Push time limits | 10 → 20 minutes; then 3 attempts of 5 minutes; then 15 minutes each | `dbdac23`, `ad962d3`, `d94cf47`, `4608ee9` |
| Deployment depended on the registry | Loaded images into Minikube directly | `d94cf47` |
| Weak worker readiness check (log message) | Checked registration in Redis | `4453732` |

**Results:** The seven-stage pipeline was merged into `dev`.

**Git evidence:** PR #10 (`38de5c7`), PR #12 (`a223def`), PR #13 (`3d70fc4`). PR #11 was closed unmerged; its work reached `dev` through PR #12.

## 5. CI/CD Pipeline Architecture

```mermaid
flowchart LR
    A[Checkout] --> B[Test]
    B --> C[Build API image]
    C --> D[Build Worker image]
    D --> E[Smoke test]
    E --> F[Deploy to Kubernetes]
    F --> G[Push Docker images]
```

| Stage | Behaviour |
|---|---|
| 1. Checkout | Up to 3 attempts; sets branch and image tag |
| 2. Test | pytest with JUnit report |
| 3. Build API image | Commit-tagged build |
| 4. Build Worker image | Commit-tagged build |
| 5. Smoke test | API, PostgreSQL, Redis and worker checks |
| 6. Deploy | Minikube; `dev` or manual override |
| 7. Push | Docker Hub; `dev`, `main` or manual override |

The smoke test is not end-to-end: it starts no MinIO service and processes no document.
## 5.1 CI/CD Pipeline Evolution

The CI/CD pipeline was developed incrementally throughout the project:

| Phase | Development |
|---|---|
| Phase 1 – Initial CI | Repository checkout, automated tests and JUnit reporting. |
| Phase 2 – Containerization | Automated API and Worker Docker image builds. |
| Phase 3 – Publishing | Docker Hub authentication and commit-based image publishing. |
| Phase 4 – Validation | Docker smoke tests to validate container startup and service availability. |
| Phase 5 – Deployment | Automated Kubernetes deployment through Minikube, including image loading and rollout verification. |
| Phase 6 – Reliability | Retry mechanisms, execution timeouts, error handling and pipeline cleanup. |
| Phase 7 – Hardening | Improvements to deployment safety, credentials handling, infrastructure checks and worker readiness validation. |

This evolution demonstrates the transition from basic continuous integration to a more complete continuous integration and delivery workflow.
## 6. Major Technical Challenges and Solutions
- **Release safety:** smoke tests precede deployment and publication.
- **Registry reliability:** bounded retries, with deployment independent of Docker Hub.
- **Traceability:** commit-SHA image tags.
- **Credential handling:** Jenkins credentials, `--password-stdin` and a temporary login directory.
- **Repeatability:** cleared virtual environment and per-build test resource names.

## 7. Final Deliverables
- Seven-stage `Jenkinsfile` on `dev`.
- `docs/cicd.md`.
- Publishing logic for the API and Worker Docker Hub repositories.
- Branch and pull-request workflow.

## 8. Skills and Knowledge Acquired
Branch integration, conflict resolution, declarative pipelines, shell error handling, container testing, Kubernetes rollouts and technical documentation.

## 9. Git and Implementation Evidence

| Area | Commits |
|---|---|
| Setup | `112fd81`, `c0860d9` |
| Core CI | `8dd4625`, `976161d`, `3484ad3`, `291ea16`, `76dfe2e` |
| Publishing | `1bbd8c1`, `dbdac23`, `ad962d3`, `4608ee9` |
| Smoke tests | `59b4127`, `1b47503` |
| Deployment | `c21a8b8`, `347c158`, `d94cf47` |
| Hardening | `4453732` |
| Documentation | `ec37b03`, `265f196`, `c63c743` |

## 10. Conclusion
My work connected the team's application, container and Kubernetes components into an automated path from commit to deployment and image publishing.

**Proposed, not implemented:** updating `docs/cicd.md` to match the hardened pipeline, merging `dev` into `main`, an end-to-end OCR test and webhook triggering.