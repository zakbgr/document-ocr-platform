pipeline {
    agent any

    options {
        skipDefaultCheckout(true)
        timestamps()
        disableConcurrentBuilds()
        timeout(time: 90, unit: 'MINUTES')
    }

    stages {

        stage('Checkout') {
            steps {
                echo 'Checking out the source code...'

                retry(3) {
                    checkout scm
                }

                script {
                    env.IMAGE_TAG = sh(
                        returnStdout: true,
                        script: 'git rev-parse --short=7 HEAD'
                    ).trim()
                }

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
                    junit allowEmptyResults: true, testResults: 'reports/junit.xml'
                }
            }
        }

        stage('Build API Docker Image') {
            steps {
                echo 'Building API Docker image...'

                sh '''
                    docker build \
                        -f docker/api/Dockerfile \
                        --build-arg APP_VERSION="$IMAGE_TAG" \
                        -t document-ocr-api:"$IMAGE_TAG" \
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
                        -t document-ocr-worker:"$IMAGE_TAG" \
                        worker/
                '''
            }
        }

        stage('Smoke Test Docker Images') {
            steps {
                sh '''
                    set -eu

                    API_IMAGE="document-ocr-api:${IMAGE_TAG}"
                    WORKER_IMAGE="document-ocr-worker:${IMAGE_TAG}"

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

                        echo "Image tag: ${IMAGE_TAG}"
                        kubectl get nodes

                        RUNTIME=$(kubectl get nodes -o jsonpath='{.items[0].status.nodeInfo.containerRuntimeVersion}')
                        echo "Minikube container runtime: ${RUNTIME}"

                        # Copy the freshly built images into Minikube (no Docker Hub needed)
                        for IMAGE in "document-ocr-api:${IMAGE_TAG}" "document-ocr-worker:${IMAGE_TAG}"; do
                            echo "Loading ${IMAGE}..."
                            ARCHIVE="${IMAGE%%:*}.tar"
                            docker save -o "$ARCHIVE" "$IMAGE"
                            case "$RUNTIME" in
                                docker://*)     docker exec -i minikube docker load < "$ARCHIVE" ;;
                                containerd://*) docker exec -i minikube ctr -n k8s.io images import - < "$ARCHIVE" ;;
                                *)              echo "Unsupported runtime: ${RUNTIME}"; exit 1 ;;
                            esac
                            rm -f "$ARCHIVE"
                        done

                        kubectl apply -f kubernetes/namespace.yaml

                        # Secrets are created by hand and are deliberately not applied here
                        sed "s|APP_VERSION: .*|APP_VERSION: '${IMAGE_TAG}'|" \
                            kubernetes/configmap.yaml | kubectl apply -f -
                        kubectl apply -f kubernetes/postgres-init-configmap.yaml
                        kubectl apply -f kubernetes/storage.yaml

                        for NAME in api worker postgres redis minio; do
                            kubectl apply -f "kubernetes/${NAME}-service.yaml"
                        done

                        for NAME in postgres redis minio; do
                            kubectl apply -f "kubernetes/${NAME}-deployment.yaml"
                        done

                        for NAME in api worker; do
                            sed "s|document-ocr-${NAME}:latest|document-ocr-${NAME}:${IMAGE_TAG}|g" \
                                "kubernetes/${NAME}-deployment.yaml" | kubectl apply -f -
                        done

                        kubectl rollout status deployment/api -n document-ocr --timeout=300s
                        kubectl rollout status deployment/worker -n document-ocr --timeout=300s

                        kubectl get deployments -n document-ocr
                        kubectl get pods -n document-ocr
                    '''
                }
            }
        }

        stage('Push Docker Images') {
            steps {
                // A registry problem marks the build UNSTABLE; the deploy has already happened
                catchError(buildResult: 'UNSTABLE', stageResult: 'FAILURE') {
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

                            push() {
                                for ATTEMPT in 1 2 3; do
                                    echo "Pushing $1 (attempt ${ATTEMPT}/3)"
                                    if timeout 15m docker push "$1"; then
                                        return 0
                                    fi
                                    echo "Push failed or timed out: $1"
                                    sleep 15
                                done
                                return 1
                            }

                            printf '%s' "$DOCKERHUB_TOKEN" | \
                                docker login --username "$DOCKERHUB_USERNAME" --password-stdin

                            trap 'docker logout >/dev/null 2>&1 || true' EXIT

                            for NAME in api worker; do
                                REMOTE="${DOCKERHUB_USERNAME}/document-ocr-${NAME}"
                                for TAG in "$IMAGE_TAG" latest; do
                                    docker tag "document-ocr-${NAME}:${IMAGE_TAG}" "${REMOTE}:${TAG}"
                                    push "${REMOTE}:${TAG}"
                                done
                            done
                        '''
                    }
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