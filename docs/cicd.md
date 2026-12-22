# CI/CD Documentation

## 1. Project Overview

The Document Processing and OCR Platform uses a Jenkins-based CI/CD pipeline to automate source code checkout, automated testing, Docker image building, and publishing images to Docker Hub.

The main objective is to automate the integration workflow, detect errors early through automated testing, and ensure that application components are packaged consistently.

## 2. Technologies

- **GitHub:** Source code management and version control.
- **Jenkins:** Continuous Integration and Continuous Delivery automation.
- **Docker:** Application containerization.
- **Docker Hub:** Container image registry.
- **Kubernetes:** Container orchestration (deployment integration is pending).

## 3. Jenkins Pipeline Architecture

The pipeline is defined in the `Jenkinsfile` located at the root of the repository.

It consists of five main stages.

### Stage 1: Checkout

- Retrieves the source code from the configured GitHub repository.
- Checks out the configured branch.
- Displays the current branch and latest commit information.

### Stage 2: Test

- Creates a Python virtual environment.
- Installs dependencies from `api/requirements.txt` and `worker/requirements.txt`.
- Executes automated tests using pytest.
- Generates a JUnit XML test report.

Jenkins publishes the test results through the JUnit plugin, making test execution results accessible from the build page.

### Stage 3: Build API Docker Image

- Uses `docker/api/Dockerfile`.
- Builds the API Docker image.
- Retrieves the short Git commit SHA.
- Passes the commit SHA as the `APP_VERSION` build argument.
- Tags the image using the commit SHA.

### Stage 4: Build Worker Docker Image

- Uses `docker/worker/Dockerfile`.
- Builds the Worker Docker image.
- Tags the image using the short Git commit SHA.

### Stage 5: Push Docker Images

- Retrieves Docker Hub credentials from Jenkins Credentials.
- Authenticates with Docker Hub using `docker login --password-stdin`.
- Tags both images with a commit-specific tag and the `latest` tag.
- Pushes both API and Worker images to Docker Hub.
- Applies a 10-minute timeout to each individual image push.
- Logs out of Docker Hub after the publishing operation.

If any stage fails, the pipeline reports a failed execution.

## 4. Docker Hub Images

Docker Hub username: `zacktherealworld`

Published repositories:

- `zacktherealworld/document-ocr-api`
- `zacktherealworld/document-ocr-worker`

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
docker pull zacktherealworld/document-ocr-api:1bbd8c1
docker pull zacktherealworld/document-ocr-worker:1bbd8c1
```

Replace `1bbd8c1` with the desired commit SHA tag.

## 5. Jenkins Configuration

- **Jenkins job:** `document-ocr-platform-ci`
- **Pipeline definition:** `Jenkinsfile`
- **GitHub repository:** https://github.com/zakbgr/document-ocr-platform
- **Configured branch:** `feature/jenkins-cicd`
- **Build trigger:** Poll SCM
- **Polling schedule:** `H/5 * * * *`
- **Docker Hub credentials ID:** `dockerhub-credentials`

Jenkins checks the configured GitHub branch approximately every five minutes for new commits.

Docker Hub credentials are stored in Jenkins Credentials and are not included in the repository.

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

## 8. Jenkins Environment Requirements

### Required Tools

- Java: Required to run Jenkins.
- Python 3: Required for application dependencies and automated tests.
- Git: Required for source code checkout.
- Docker Engine: Required for image building and publishing.

### Required Jenkins Plugins

- Git Plugin.
- Pipeline Plugin.
- JUnit Plugin.
- Credentials Binding Plugin.

### External Dependencies

- GitHub repository access.
- Docker Hub account and repositories.
- API requirements file.
- Worker requirements file.
- API and Worker Dockerfiles.

## 9. Student Responsibilities

### Student 4 – CI/CD and Git Workflow

Responsibilities include:

- Git workflow coordination.
- Jenkins preparation and configuration.
- CI/CD pipeline implementation.
- Automated testing integration.
- Docker image building and publishing.
- CI/CD documentation.

## 10. Implementation Status

| Feature | Status |
|---|---|
| GitHub checkout | Implemented |
| Automated testing | Implemented |
| JUnit reporting | Implemented |
| API Docker image build | Implemented |
| Worker Docker image build | Implemented |
| Docker Hub authentication | Implemented |
| Docker Hub image publishing | Implemented |
| Commit-specific image tagging | Implemented |
| Latest image tagging | Implemented |
| Jenkins Poll SCM configuration | Configured |
| Automatic trigger verification | Pending confirmation |
| Kubernetes deployment integration | Pending |

## 11. Pipeline Execution

A successful pipeline execution performs the following operations:

1. Retrieves the latest source code from the configured GitHub branch.
2. Creates a Python virtual environment and installs dependencies.
3. Executes automated tests using pytest.
4. Publishes the JUnit test report.
5. Builds the API Docker image.
6. Builds the Worker Docker image.
7. Authenticates with Docker Hub.
8. Tags both images using the commit SHA and `latest`.
9. Pushes the images to their respective Docker Hub repositories.

The Jenkins build page provides console logs, stage execution results, and automated test reports.

## 12. Future Improvements

Potential extensions to the CI/CD workflow include:

- Integrating Kubernetes deployment after successful image publishing.
- Automating deployment to a test environment.
- Adding additional security and image vulnerability checks.
- Improving build performance through Docker layer caching.
