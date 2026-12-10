# CI/CD Documentation

## 1. Project Overview

The Document Processing and OCR Platform uses a Jenkins CI/CD pipeline to automate source code checkout, testing, Docker image building, and publishing images to Docker Hub.

The objective is to automate the integration process and ensure that application changes are tested and packaged consistently.

## 2. Technologies

- **GitHub:** Source code management.
- **Jenkins:** CI/CD automation.
- **Docker:** Application containerization.
- **Docker Hub:** Container image registry.
- **Kubernetes:** Container orchestration.

## 3. Implemented Jenkins Pipeline Stages

The pipeline is defined in the root `Jenkinsfile`.

It contains the following stages:

### Stage 1: Checkout

- Retrieves the source code from the configured GitHub repository.
- Checks out the configured branch.
- Displays the current branch and latest commit.

### Stage 2: Test

- Creates a Python virtual environment.
- Installs API and Worker dependencies.
- Executes automated tests using pytest.
- Generates a JUnit XML test report.

Jenkins publishes the test results so they can be viewed from the build page.

### Stage 3: Build API Docker Image

- Uses `docker/api/Dockerfile`.
- Builds the API Docker image.
- Uses the current Git commit SHA as the image version.

### Stage 4: Build Worker Docker Image

- Uses `docker/worker/Dockerfile`.
- Builds the Worker Docker image.
- Tags the image with the current Git commit SHA.

### Stage 5: Push Docker Images

- Retrieves Docker Hub credentials from Jenkins Credentials.
- Authenticates with Docker Hub.
- Tags both images with a commit-specific tag and `latest`.
- Pushes both images to Docker Hub.

## 4. Docker Hub Images

Docker Hub username: `zacktherealworld`

Published repositories:

- `zacktherealworld/document-ocr-api`
- `zacktherealworld/document-ocr-worker`

Each successful pipeline execution publishes two tags:

- A commit-specific tag, such as `1bbd8c1`.
- The `latest` tag.

Example commands to retrieve the images:

```bash
docker pull zacktherealworld/document-ocr-api:latest
docker pull zacktherealworld/document-ocr-worker:latest
```

To retrieve a specific version:

```bash
docker pull zacktherealworld/document-ocr-api:1bbd8c1
docker pull zacktherealworld/document-ocr-worker:1bbd8c1
```

Replace `1bbd8c1` with the desired commit tag.

## 5. Jenkins Configuration

- Jenkins job name: `document-ocr-platform-ci`
- Pipeline definition: `Jenkinsfile`
- GitHub repository: `https://github.com/zakbgr/document-ocr-platform`
- Configured branch: `feature/jenkins-cicd`
- Build trigger: Poll SCM
- Polling schedule: `H/5 * * * *`
- Docker Hub credentials ID: `dockerhub-credentials`

Jenkins checks the configured GitHub branch approximately every five minutes for new commits.

Docker Hub credentials are stored securely in Jenkins Credentials and are not included in the source code.

## 6. Git Workflow

The project uses the following branch structure:

- `main`: Stable project version.
- `dev`: Integration branch.
- Feature branches: Individual development branches.

All feature branches submit Pull Requests into `dev`.

## 7. Security

The CI/CD pipeline follows these security practices:

- Store credentials using Jenkins Credentials.
- Never commit passwords, access tokens, or secrets.
- Use environment variables to access credentials.
- Authenticate with Docker Hub using `--password-stdin`.
- Avoid exposing credentials in pipeline logs.

## 8. Jenkins Environment Requirements

### Required Tools

- Java: Jenkins runtime.
- Python 3: Application dependencies and tests.
- Git: Source code checkout.
- Docker Engine: Image building and publishing.

### Required Jenkins Plugins

- Git Plugin.
- Pipeline Plugin.
- JUnit Plugin.
- Credentials Binding Plugin.

### External Dependencies

- GitHub repository access.
- Docker Hub account.
- API requirements file.
- Worker requirements file.
- API and Worker Dockerfiles.

## 9. Student Responsibilities

### Student 4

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
| Jenkins Poll SCM | Configured |
| Automatic trigger verification | Pending |
| Kubernetes deployment integration | Pending |

## 11. Pipeline Execution

A successful pipeline execution should:

1. Retrieve the latest source code from the configured branch.
2. Install dependencies and execute automated tests.
3. Publish the JUnit test report.
4. Build the API and Worker Docker images.
5. Authenticate with Docker Hub.
6. Push both images using commit-specific and `latest` tags.

The Jenkins build page provides the execution logs and test results.
