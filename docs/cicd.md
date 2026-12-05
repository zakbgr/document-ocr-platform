
# CI/CD Documentation

## 1. Project Overview

The Document Processing and OCR Platform uses a CI/CD pipeline to automate application building, testing, containerization, and deployment.

## 2. Technologies

- GitHub: Source code management.
- Jenkins: CI/CD automation.
- Docker: Application containerization.
- Docker Hub: Container image registry.
- Kubernetes: Container orchestration.

## 3. Planned Pipeline Stages

1. Checkout source code.
2. Build application.
3. Run automated tests.
4. Build Docker images.
5. Tag Docker images.
6. Push images to Docker Hub.
7. Deploy to Kubernetes.

## 4. Git Workflow

- main: Stable project version.
- dev: Integration branch.
- feature branches: Individual development.

All feature branches submit Pull Requests into dev.

## 5. Security

- Store credentials using Jenkins Credentials.
- Never commit passwords, tokens, or secrets.
- Use environment variables for application configuration.

## 6. Responsibilities

Student 4 (Zaki):
- Git workflow coordination.
- Jenkins preparation.
- CI/CD pipeline implementation.
- CI/CD documentation.

## 7. Jenkins Environment Requirements

### Installed Tools
- Java 25.0.5
- Docker 29.9.3
- Docker Compose 5.7.1
- Git 2.56.0

### Required Jenkins Plugins
- Git Plugin
- Pipeline Plugin
- GitHub Integration Plugin
- Credentials Binding Plugin

### External Dependencies
- GitHub repository access.
- Docker Hub account.
- Application test commands from the API developer.
- Dockerfiles from the containerization developer.
- Kubernetes configuration from the Kubernetes developer.

### Planned Jenkins Configuration
- Jenkins connected to GitHub.
- GitHub webhook configured.
- Jenkins credentials configured securely.
- Pipeline executed using a Jenkinsfile.
