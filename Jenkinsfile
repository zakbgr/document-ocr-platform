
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

        stage('Smoke Test Docker Images') {
            steps {
                sh '''
                    set -eu

                    SHORT_SHA=$(git rev-parse --short HEAD)

                    API_IMAGE="document-ocr-api:${SHORT_SHA}"
                    WORKER_IMAGE="document-ocr-worker:${SHORT_SHA}"

                    NETWORK="ocr-smoke-${BUILD_NUMBER}"
                    REDIS_CONTAINER="ocr-smoke-redis-${BUILD_NUMBER}"
                    API_CONTAINER="ocr-smoke-api-${BUILD_NUMBER}"
                    WORKER_CONTAINER="ocr-smoke-worker-${BUILD_NUMBER}"

                    cleanup() {
                        docker rm -f "$API_CONTAINER" "$WORKER_CONTAINER" "$REDIS_CONTAINER" >/dev/null 2>&1 || true
                        docker network rm "$NETWORK" >/dev/null 2>&1 || true
                    }

                    trap cleanup EXIT

                    echo "=== Creating isolated smoke-test network ==="
                    docker network create "$NETWORK"

                    echo "=== Starting temporary Redis ==="
                    docker run -d \
                        --name "$REDIS_CONTAINER" \
                        --network "$NETWORK" \
                        --network-alias redis \
                        redis:7

                    REDIS_READY=0
                    for i in $(seq 1 20); do
                        if docker exec "$REDIS_CONTAINER" redis-cli ping 2>/dev/null | grep -q PONG; then
                            REDIS_READY=1
                            break
                        fi
                        sleep 2
                    done

                    if [ "$REDIS_READY" -ne 1 ]; then
                        echo "Redis did not become ready"
                        docker logs "$REDIS_CONTAINER"
                        exit 1
                    fi

                    echo "=== Checking API container ==="

                    docker run -d \
                        --name "$API_CONTAINER" \
                        --network "$NETWORK" \
                        -e DATABASE_URL="postgresql://smoke:smoke@postgres:5432/smoke" \
                        -e MINIO_ACCESS_KEY="smoke" \
                        -e MINIO_SECRET_KEY="smoke" \
                        -e MINIO_ENDPOINT="minio:9000" \
                        -e REDIS_HOST="redis" \
                        -e REDIS_PORT="6379" \
                        "$API_IMAGE"

                    API_READY=0

                    for i in $(seq 1 30); do
                        if docker exec "$API_CONTAINER" python -c \
                            'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/health")' \
                            >/dev/null 2>&1; then
                            API_READY=1
                            break
                        fi
                        sleep 2
                    done

                    if [ "$API_READY" -ne 1 ]; then
                        echo "API failed to become ready"
                        docker logs "$API_CONTAINER"
                        exit 1
                    fi

                    docker exec "$API_CONTAINER" python -c \
                        'import json, urllib.request; d=json.load(urllib.request.urlopen("http://127.0.0.1:8000/health")); assert d["status"] == "ok", d; print("API health:", d)'

                    echo "=== Checking Worker OCR dependencies ==="

                    docker run --rm \
                        --network "$NETWORK" \
                        --entrypoint sh \
                        "$WORKER_IMAGE" \
                        -c 'command -v tesseract && command -v pdftoppm'

                    echo "=== Starting Worker container ==="

                    docker run -d \
                        --name "$WORKER_CONTAINER" \
                        --network "$NETWORK" \
                        -e DATABASE_URL="postgresql://smoke:smoke@postgres:5432/smoke" \
                        -e MINIO_ACCESS_KEY="smoke" \
                        -e MINIO_SECRET_KEY="smoke" \
                        -e MINIO_ENDPOINT="minio:9000" \
                        -e REDIS_HOST="redis" \
                        -e REDIS_PORT="6379" \
                        -e QUEUE_NAME="ocr" \
                        -e OCR_LANGUAGE="eng" \
                        "$WORKER_IMAGE"

                    WORKER_READY=0

                    for i in $(seq 1 20); do
                        if ! docker inspect -f '{{.State.Running}}' "$WORKER_CONTAINER" 2>/dev/null | grep -q true; then
                            echo "Worker container stopped unexpectedly"
                            docker logs "$WORKER_CONTAINER"
                            exit 1
                        fi

                        if docker logs "$WORKER_CONTAINER" 2>&1 | grep -q "Waiting for jobs on queue"; then
                            WORKER_READY=1
                            break
                        fi

                        sleep 2
                    done

                    if [ "$WORKER_READY" -ne 1 ]; then
                        echo "Worker did not start correctly"
                        docker logs "$WORKER_CONTAINER"
                        exit 1
                    fi

                    echo "Worker started and connected to Redis."

                    echo "=== Docker smoke tests passed ==="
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




        stage('Deploy to Kubernetes') {
            steps {
                echo 'Deploying application to Kubernetes...'

                withCredentials([
                    file(
                        credentialsId: 'minikube-kubeconfig',
                        variable: 'KUBECONFIG'
                    )
                ]) {
                    sh '''
                        set -eu

                        IMAGE_TAG=$(git rev-parse --short=7 HEAD)

                        echo "================================"
                        echo "Kubernetes deployment"
                        echo "Image tag: ${IMAGE_TAG}"
                        echo "================================"

                        echo "Checking Kubernetes connection..."
                        kubectl get nodes

                        echo "Applying namespace..."
                        kubectl apply -f kubernetes/namespace.yaml

                        echo "Applying configurations..."
                        kubectl apply -f kubernetes/configmap.yaml
                        kubectl apply -f kubernetes/postgres-init-configmap.yaml
                        kubectl apply -f kubernetes/storage.yaml

                        echo "Applying services..."
                        kubectl apply -f kubernetes/api-service.yaml
                        kubectl apply -f kubernetes/worker-service.yaml
                        kubectl apply -f kubernetes/postgres-service.yaml
                        kubectl apply -f kubernetes/redis-service.yaml
                        kubectl apply -f kubernetes/minio-service.yaml

                        echo "Deploying PostgreSQL..."
                        kubectl apply -f kubernetes/postgres-deployment.yaml

                        echo "Deploying Redis..."
                        kubectl apply -f kubernetes/redis-deployment.yaml

                        echo "Deploying MinIO..."
                        kubectl apply -f kubernetes/minio-deployment.yaml

                        echo "Deploying API with commit image..."
                        sed "s|document-ocr-api:latest|zacktherealworld/document-ocr-api:${IMAGE_TAG}|g" \
                            kubernetes/api-deployment.yaml | kubectl apply -f -

                        echo "Deploying Worker with commit image..."
                        sed "s|document-ocr-worker:latest|zacktherealworld/document-ocr-worker:${IMAGE_TAG}|g" \
                            kubernetes/worker-deployment.yaml | kubectl apply -f -

                        echo "Waiting for API rollout..."
                        kubectl rollout status deployment/api \
                            -n document-ocr --timeout=300s

                        echo "Waiting for Worker rollout..."
                        kubectl rollout status deployment/worker \
                            -n document-ocr --timeout=300s

                        echo "================================"
                        echo "Deployment completed successfully!"
                        echo "================================"

                        kubectl get deployments -n document-ocr
                        kubectl get pods -n document-ocr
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
