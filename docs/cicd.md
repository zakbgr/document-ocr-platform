# CI/CD Documentation

## 1. Project Overview

The Document Processing and OCR Platform uses Jenkins to automate source code checkout, testing, Docker image building, container smoke testing, Kubernetes deployment, and Docker Hub publishing.

The objective is to detect errors early, package application components consistently, and automate deployment to the local Kubernetes environment.

## 2. Technologies

- **GitHub:** Source code management and version control.
- **Jenkins:** Continuous Integration and Continuous Delivery automation.
- **Python / pytest:** Application testing.
- **Docker:** Application containerization and smoke testing.
- **Docker Hub:** Container image registry.
- **Kubernetes:** Container orchestration.
- **Minikube:** Local Kubernetes environment.

## 3. Jenkins Pipeline Architecture

The pipeline is defined in the `Jenkinsfile` at the root of the repository.

It contains seven stages.

### Stage 1: Checkout

- Retrieves source code from the configured GitHub repository.
- Checks out the configured branch.
- Uses retry logic for checkout operations.
- Retrieves the short Git commit SHA for image tagging.

### Stage 2: Test

- Creates a Python virtual environment.
- Installs dependencies from `api/requirements.txt` and `worker/requirements.txt`.
- Executes automated tests using pytest.
- Generates a JUnit XML report at `reports/junit.xml`.
- Publishes test results through the Jenkins JUnit plugin.

### Stage 3: Build API Docker Image

- Uses `docker/api/Dockerfile`.
- Builds the API Docker image.
- Passes the Git commit SHA through the `APP_VERSION` build argument.
- Tags the image using the commit SHA.

### Stage 4: Build Worker Docker Image

- Uses `docker/worker/Dockerfile`.
- Builds the Worker Docker image.
- Tags the image using the short Git commit SHA.

### Stage 5: Smoke Test Docker Images

- Starts the built containers for testing.
- Checks that the API and Worker containers can start and operate in the test environment.
- Uses Docker commands to validate the images before deployment.
- Cleans up test containers after execution.

### Stage 6: Deploy to Kubernetes

- Retrieves the Kubernetes configuration from Jenkins Credentials.
- Connects to the local Minikube cluster.
- Checks the Kubernetes node and its container runtime.
- Transfers the built Docker images into the Minikube environment.
- Supports Docker and containerd image import methods.
- Applies the Kubernetes namespace, ConfigMaps, storage, Services, and Deployments.
- Waits for the API and Worker deployments to complete their rollouts.
- Displays deployment and pod status.

The latest successful pipeline execution confirmed that the API and Worker deployments became ready in Minikube.

### Stage 7: Push Docker Images

- Retrieves Docker Hub credentials from Jenkins Credentials.
- Authenticates using `docker login --password-stdin`.
- Tags API and Worker images with their commit-specific tags and `latest`.
- Pushes both images to Docker Hub.
- Uses up to three attempts for each image push.
- Applies a 15-minute timeout to each individual push attempt.
- Waits 15 seconds before retrying a failed or timed-out push.
- Logs out of Docker Hub after publishing.

The complete Jenkins pipeline has a maximum execution timeout of 90 minutes.

If a stage fails, Jenkins reports the build as failed.

## 4. Docker Hub Images

Docker Hub username: `zacktherealworld`

Published repositories:

- API: https://hub.docker.com/r/zacktherealworld/document-ocr-api
- Worker: https://hub.docker.com/r/zacktherealworld/document-ocr-worker

Each successful publishing operation produces two tags for each image:

- **Commit-specific tag:** Identifies the Git revision used to build the image.
- **latest:** Identifies the most recently published image.

Example:

```bash
docker pull zacktherealworld/document-ocr-api:latest
docker pull zacktherealworld/document-ocr-worker:latest
```

To retrieve a specific version:

```bash
docker pull zacktherealworld/document-ocr-api:COMMIT_SHA
docker pull zacktherealworld/document-ocr-worker:COMMIT_SHA
```

Replace `COMMIT_SHA` with the desired commit SHA tag.

## 5. Jenkins Configuration

- **Jenkins job:** `document-ocr-platform-ci`
- **Pipeline definition:** `Jenkinsfile`
- **GitHub repository:** https://github.com/zakbgr/document-ocr-platform
- **Configured branch:** `feature/jenkins-cicd`
- **Build trigger:** Poll SCM
- **Polling schedule:** `H/5 * * * *`
- **Docker Hub credentials ID:** `dockerhub-credentials`
- **Kubernetes configuration credential ID:** `minikube-kubeconfig`

Jenkins checks the configured GitHub branch approximately every five minutes for new commits.

Credentials are stored in Jenkins Credentials and are not committed to the repository.

## 6. Git Workflow

The project follows a feature-branch Git workflow.

- `main`: Stable project version.
- `dev`: Integration branch.
- `feature/*`: Individual development branches.

Each student works on an assigned feature branch. Completed changes are submitted through Pull Requests targeting the `dev` branch.

The Jenkins pipeline currently monitors the `feature/jenkins-cicd` branch.

## 7. Security Practices

The CI/CD implementation follows these security practices:

- Store credentials using Jenkins Credentials.
- Never commit passwords, access tokens, or other secrets.
- Access credentials through environment variables.
- Authenticate with Docker Hub using `--password-stdin`.
- Disable shell command tracing when handling credentials.
- Log out of Docker Hub after publishing images.
- Store Kubernetes configuration in Jenkins Credentials rather than the repository.

## 8. Jenkins Environment Requirements

### Required Tools

- Java: Required to run Jenkins.
- Python 3: Required for application dependencies and automated tests.
- Git: Required for source code checkout.
- Docker Engine: Required for image building and container testing.
- kubectl: Required for Kubernetes operations.
- Minikube: Required for the local Kubernetes deployment environment.

### Required Jenkins Plugins

- Git Plugin.
- Pipeline Plugin.
- JUnit Plugin.
- Credentials Binding Plugin.

### External Dependencies

- GitHub repository access.
- Docker Hub account and repositories.
- API and Worker requirements files.
- API and Worker Dockerfiles.
- Kubernetes manifests.
- A running and accessible Minikube cluster.

## 9. Student Responsibilities

### Student 4 – CI/CD and Git Workflow

Responsibilities include:

- Git workflow coordination.
- Jenkins preparation and configuration.
- CI/CD pipeline implementation.
- Automated testing integration.
- Docker image building and smoke testing.
- Docker Hub image publishing.
- Kubernetes deployment integration.
- CI/CD documentation.

## 10. Implementation Status

| Feature | Status |
|---|---|
| GitHub checkout | Implemented |
| Automated testing | Implemented |
| JUnit reporting | Implemented |
| API Docker image build | Implemented |
| Worker Docker image build | Implemented |
| Docker image smoke tests | Implemented |
| Docker Hub authentication | Implemented |
| Docker Hub image publishing | Implemented |
| Commit-specific image tagging | Implemented |
| Latest image tagging | Implemented |
| Docker Hub push retry mechanism | Implemented |
| Jenkins Poll SCM configuration | Configured |
| Automatic trigger verification | Pending confirmation |
| Minikube connectivity | Implemented |
| Kubernetes deployment integration | Implemented |
| API and Worker rollout verification | Implemented |

## 11. Pipeline Execution

A successful pipeline execution performs the following operations:

1. Checks out the configured GitHub branch.
2. Creates a Python virtual environment and installs dependencies.
3. Executes automated tests using pytest.
4. Publishes the JUnit test report.
5. Builds the API Docker image.
6. Builds the Worker Docker image.
7. Runs Docker smoke tests.
8. Connects to the Minikube Kubernetes cluster.
9. Imports the built images into the cluster.
10. Applies the Kubernetes resources.
11. Waits for API and Worker deployment rollouts.
12. Authenticates with Docker Hub.
13. Tags and pushes both images using commit-specific and `latest` tags.

The Jenkins build page provides console logs, stage execution results, and automated test reports.

## 12. Future Improvements

Potential extensions to the CI/CD workflow include:

- Verifying automatic Poll SCM triggering.
- Adding image vulnerability scanning.
- Improving build performance through Docker layer caching.
- Extending deployment verification with application-level health checks.
- Adding automated rollback procedures.
