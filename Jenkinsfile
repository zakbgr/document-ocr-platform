
pipeline {
    agent any

    options {
        skipDefaultCheckout(true)
        timestamps()
    }

    stages {

        stage('Checkout') {
            steps {
                echo 'Checking out the source code...'

                checkout scm

                sh '''
                    echo "Repository checked out successfully"
                    git branch --show-current
                    git log -1 --oneline
                '''
            }
        }

        stage('Test') {
            steps {
                echo 'Installing dependencies and running tests...'

                sh '''
                    python3 --version

                    python3 -m venv .jenkins-venv
                    . .jenkins-venv/bin/activate

                    python -m pip install --upgrade pip
                    python -m pip install -r api/requirements.txt
                    python -m pip install -r worker/requirements.txt

                    mkdir -p reports

                    python -m pytest -v --junitxml=reports/junit.xml
                '''
            }

            post {
                always {
                    junit 'reports/junit.xml'
                }
            }
        }

        stage('Build API Docker Image') {
            steps {
                echo 'Building API Docker image...'

                sh '''
                    docker build \
                        -f docker/api/Dockerfile \
                        --build-arg APP_VERSION=$(git rev-parse --short HEAD) \
                        -t document-ocr-api:$(git rev-parse --short HEAD) \
                        api/
                '''
            }
        }

        stage('Build Worker Docker Image') {
            steps {
                echo 'Building Worker Docker image...'

                sh '''
                    docker build \
                        -f docker/worker/Dockerfile \
                        -t document-ocr-worker:$(git rev-parse --short HEAD) \
                        worker/
                '''
            }
        }


        stage('Push Docker Images') {
            steps {
        echo 'Pushing Docker images to Docker Hub...'

        withCredentials([
            usernamePassword(
                credentialsId: 'dockerhub-credentials',
                usernameVariable: 'DOCKERHUB_USERNAME',
                passwordVariable: 'DOCKERHUB_TOKEN'
            )
        ]) {
            sh '''
                set -eu
                set +x

                IMAGE_TAG=$(git rev-parse --short HEAD)

                API_LOCAL="document-ocr-api:${IMAGE_TAG}"
                WORKER_LOCAL="document-ocr-worker:${IMAGE_TAG}"

                API_REMOTE="${DOCKERHUB_USERNAME}/document-ocr-api"
                WORKER_REMOTE="${DOCKERHUB_USERNAME}/document-ocr-worker"

                echo "Logging in to Docker Hub..."

                printf '%s' "$DOCKERHUB_TOKEN" | \
                    docker login \
                    --username "$DOCKERHUB_USERNAME" \
                    --password-stdin

                trap 'docker logout >/dev/null 2>&1 || true' EXIT

                echo "Tagging images..."

                docker tag "$API_LOCAL" "${API_REMOTE}:${IMAGE_TAG}"
                docker tag "$API_LOCAL" "${API_REMOTE}:latest"

                docker tag "$WORKER_LOCAL" "${WORKER_REMOTE}:${IMAGE_TAG}"
                docker tag "$WORKER_LOCAL" "${WORKER_REMOTE}:latest"

                echo "================================"
                echo "Pushing API image: ${IMAGE_TAG}"
                echo "================================"

                timeout 10m docker push "${API_REMOTE}:${IMAGE_TAG}"
                timeout 10m docker push "${API_REMOTE}:latest"

                echo "API image pushed successfully!"

                echo "================================"
                echo "Pushing Worker image: ${IMAGE_TAG}"
                echo "================================"

                timeout 10m docker push "${WORKER_REMOTE}:${IMAGE_TAG}"
                timeout 10m docker push "${WORKER_REMOTE}:latest"

                echo "Worker image pushed successfully!"

                echo "All Docker images pushed successfully!"
            '''
        }
    }
}

    }

    post {
        success {
            echo 'Pipeline completed successfully!'
        }

        failure {
            echo 'Pipeline failed. Check the logs.'
        }

        always {
            echo 'CI pipeline execution finished.'
        }
    }
}
