pipeline {
    agent any

    options {
        skipDefaultCheckout(true)
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '20', artifactNumToKeepStr: '10'))
        timeout(time: 60, unit: 'MINUTES')
    }

    environment {
        K8S_NAMESPACE = 'document-ocr'
        API_IMAGE     = 'document-ocr-api'
        WORKER_IMAGE  = 'document-ocr-worker'
    }

    stages {

        stage('Checkout') {
            options {
                timeout(time: 5, unit: 'MINUTES')
            }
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
                    set -eu
                    echo "Repository checked out successfully"
                    echo "Branch: ${GIT_BRANCH:-$(git rev-parse --abbrev-ref HEAD)}"
                    echo "Image tag: ${IMAGE_TAG}"
                    git log -1 --oneline
                '''
            }
        }

        stage('Test') {
            options {
                timeout(time: 15, unit: 'MINUTES')
            }
            steps {
                echo 'Installing dependencies and running tests...'

                sh '''
                    set -eu
                    python3 --version

                    python3 -m venv --clear .jenkins-venv
                    . .jenkins-venv/bin/activate

                    python -m pip install --upgrade pip
                    python -m pip install -r api/requirements.txt
                    python -m pip install -r worker/requirements.txt

                    mkdir -p reports
                    python -m pytest -v --junitxml=reports/junit.xml
                    test -s reports/junit.xml
                '''
            }

            post {
                always {
                    // Le plugin JUnit n'est pas installe sur ce serveur Jenkins : on archive le rapport XML nativement
                    archiveArtifacts artifacts: 'reports/junit.xml', allowEmptyArchive: true
                }
            }
        }

        stage('Build Docker Images') {
            options {
                timeout(time: 20, unit: 'MINUTES')
            }
            parallel {
                stage('Build API Docker Image') {
                    steps {
                        echo 'Building API Docker image...'
                        sh '''
                            set -eu
                            TAG="${IMAGE_TAG:-$(git rev-parse --short=7 HEAD)}"
                            docker build \
                                -f docker/api/Dockerfile \
                                --build-arg APP_VERSION="$TAG" \
                                -t "${API_IMAGE}:${TAG}" \
                                api/
                        '''
                    }
                }

                stage('Build Worker Docker Image') {
                    steps {
                        echo 'Building Worker Docker image...'
                        sh '''
                            set -eu
                            TAG="${IMAGE_TAG:-$(git rev-parse --short=7 HEAD)}"
                            docker build \
                                -f docker/worker/Dockerfile \
                                -t "${WORKER_IMAGE}:${TAG}" \
                                worker/
                        '''
                    }
                }
            }
        }

        stage('Smoke Test Docker Images') {
            options {
                timeout(time: 10, unit: 'MINUTES')
            }
            steps {
                sh '''
                    set -eu

                    TAG="${IMAGE_TAG:-$(git rev-parse --short=7 HEAD)}"
                    API_IMG="${API_IMAGE}:${TAG}"
                    WORKER_IMG="${WORKER_IMAGE}:${TAG}"

                    NETWORK="ocr-smoke-${BUILD_NUMBER}"
                    POSTGRES_CONTAINER="ocr-smoke-postgres-${BUILD_NUMBER}"
                    REDIS_CONTAINER="ocr-smoke-redis-${BUILD_NUMBER}"
                    API_CONTAINER="ocr-smoke-api-${BUILD_NUMBER}"
                    WORKER_CONTAINER="ocr-smoke-worker-${BUILD_NUMBER}"

                    cleanup() {
                        docker rm -f "$API_CONTAINER" "$WORKER_CONTAINER" "$REDIS_CONTAINER" "$POSTGRES_CONTAINER" >/dev/null 2>&1 || true
                        docker network rm "$NETWORK" >/dev/null 2>&1 || true
                    }

                    trap cleanup EXIT

                    echo "=== Creating isolated smoke-test network ==="
                    docker network create "$NETWORK"

                    echo "=== Starting temporary PostgreSQL ==="
                    docker run -d \
                        --name "$POSTGRES_CONTAINER" \
                        --network "$NETWORK" \
                        --network-alias postgres \
                        -e POSTGRES_USER=smoke \
                        -e POSTGRES_PASSWORD=smoke \
                        -e POSTGRES_DB=smoke \
                        postgres:16

                    PG_READY=0
                    for i in $(seq 1 20); do
                        if docker exec "$POSTGRES_CONTAINER" pg_isready -U smoke -d smoke >/dev/null 2>&1; then
                            PG_READY=1
                            break
                        fi
                        sleep 2
                    done

                    if [ "$PG_READY" -ne 1 ]; then
                        echo "PostgreSQL did not become ready"
                        docker logs "$POSTGRES_CONTAINER"
                        exit 1
                    fi

                    docker exec -i "$POSTGRES_CONTAINER" psql -U smoke -d smoke < database/init.sql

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
                        "$API_IMG"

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
                    docker exec "$API_CONTAINER" python -c \
                        'import json, urllib.request; docs=json.load(urllib.request.urlopen("http://127.0.0.1:8000/documents")); assert docs == [], docs; print("API /documents OK")'
                    docker exec "$API_CONTAINER" python -c \
                        'import urllib.request; metrics=urllib.request.urlopen("http://127.0.0.1:8000/metrics").read().decode(); assert "ocr_documents_pending" in metrics; print("API /metrics OK")'

                    echo "=== Checking Worker OCR dependencies ==="
                    docker run --rm \
                        --entrypoint sh \
                        "$WORKER_IMG" \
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
                        "$WORKER_IMG"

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

        stage('Security Scan') {
            options {
                timeout(time: 10, unit: 'MINUTES')
            }
            steps {
                sh '''
                    set -eu
                    TAG="${IMAGE_TAG:-$(git rev-parse --short=7 HEAD)}"
                    if command -v trivy >/dev/null 2>&1; then
                        trivy image --exit-code 1 --severity CRITICAL,HIGH --no-progress "${API_IMAGE}:${TAG}"
                        trivy image --exit-code 1 --severity CRITICAL,HIGH --no-progress "${WORKER_IMAGE}:${TAG}"
                    else
                        echo "WARNING: trivy is not installed on the Jenkins agent; skipping container vulnerability scan."
                    fi
                '''
            }
        }

        stage('Push Docker Images') {
            options {
                timeout(time: 30, unit: 'MINUTES')
            }
            steps {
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

                        TAG="${IMAGE_TAG:-$(git rev-parse --short=7 HEAD)}"
                        BRANCH="${GIT_BRANCH:-$(git rev-parse --abbrev-ref HEAD)}"
                        BRANCH="${BRANCH#origin/}"

                        DOCKER_CONFIG_DIR=$(mktemp -d)
                        export DOCKER_CONFIG="$DOCKER_CONFIG_DIR"

                        cleanup_docker_auth() {
                            docker logout >/dev/null 2>&1 || true
                            rm -rf "$DOCKER_CONFIG_DIR"
                        }
                        trap cleanup_docker_auth EXIT

                        push_image() {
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

                        TAGS_TO_PUSH="$TAG"
                        if [ "$BRANCH" = "main" ] || [ "$BRANCH" = "dev" ]; then
                            TAGS_TO_PUSH="$TAG latest"
                        fi

                        for NAME in "$API_IMAGE" "$WORKER_IMAGE"; do
                            REMOTE="${DOCKERHUB_USERNAME}/${NAME}"
                            for PUSH_TAG in $TAGS_TO_PUSH; do
                                docker tag "${NAME}:${TAG}" "${REMOTE}:${PUSH_TAG}"
                                push_image "${REMOTE}:${PUSH_TAG}"
                                docker rmi "${REMOTE}:${PUSH_TAG}" >/dev/null 2>&1 || true
                            done
                        done
                    '''
                }
            }
        }

        stage('Deploy to Kubernetes') {
            options {
                timeout(time: 15, unit: 'MINUTES')
            }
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

                        TAG="${IMAGE_TAG:-$(git rev-parse --short=7 HEAD)}"
                        echo "Deploying image tag: ${TAG}"
                        kubectl get nodes

                        TMP_DIR=$(mktemp -d)
                        trap 'rm -rf "$TMP_DIR"' EXIT

                        # Load local images into Minikube when running with a local Minikube container
                        if docker inspect minikube >/dev/null 2>&1; then
                            RUNTIME=$(kubectl get nodes -o jsonpath='{.items[0].status.nodeInfo.containerRuntimeVersion}')
                            echo "Minikube container runtime: ${RUNTIME}"

                            for IMAGE in "${API_IMAGE}:${TAG}" "${WORKER_IMAGE}:${TAG}"; do
                                echo "Loading ${IMAGE} into Minikube..."
                                ARCHIVE="${TMP_DIR}/$(echo "$IMAGE" | tr '/:' '_').tar"
                                docker save -o "$ARCHIVE" "$IMAGE"
                                case "$RUNTIME" in
                                    docker://*)     docker exec -i minikube docker load < "$ARCHIVE" ;;
                                    containerd://*) docker exec -i minikube ctr -n k8s.io images import - < "$ARCHIVE" ;;
                                    *)              echo "Unsupported runtime: ${RUNTIME}"; exit 1 ;;
                                esac
                                rm -f "$ARCHIVE"
                            done
                        else
                            echo "Local 'minikube' Docker container not found; assuming cluster pulls images from registry."
                        fi

                        kubectl apply -f kubernetes/namespace.yaml

                        # Verify required Secrets exist before deploying workloads
                        for SECRET_NAME in postgres-secret minio-secret; do
                            if ! kubectl get secret "$SECRET_NAME" -n "$K8S_NAMESPACE" >/dev/null 2>&1; then
                                echo "ERROR: Required secret '${SECRET_NAME}' is missing in namespace '${K8S_NAMESPACE}'."
                                echo "Create it before deploying (see kubernetes/secret.yaml)."
                                exit 1
                            fi
                        done

                        kubectl apply -f kubernetes/configmap.yaml
                        kubectl patch configmap ocr-config -n "$K8S_NAMESPACE" --type merge \
                            -p "{\"data\":{\"APP_VERSION\":\"${TAG}\"}}"
                        kubectl apply -f kubernetes/postgres-init-configmap.yaml
                        kubectl apply -f kubernetes/storage.yaml

                        for NAME in api worker postgres redis minio; do
                            kubectl apply -f "kubernetes/${NAME}-service.yaml"
                        done

                        for NAME in postgres redis minio; do
                            kubectl apply -f "kubernetes/${NAME}-deployment.yaml"
                            kubectl rollout status "deployment/${NAME}" -n "$K8S_NAMESPACE" --timeout=180s
                        done

                        kubectl set image --local -f kubernetes/api-deployment.yaml \
                            "api=${API_IMAGE}:${TAG}" -o yaml | kubectl apply -f -

                        kubectl set image --local -f kubernetes/worker-deployment.yaml \
                            "wait-for-dependencies=${WORKER_IMAGE}:${TAG}" \
                            "worker=${WORKER_IMAGE}:${TAG}" -o yaml | kubectl apply -f -

                        if ! kubectl rollout status deployment/api -n "$K8S_NAMESPACE" --timeout=300s || \
                           ! kubectl rollout status deployment/worker -n "$K8S_NAMESPACE" --timeout=300s; then
                            echo "=== Rollout failed: diagnostics ==="
                            kubectl get pods -n "$K8S_NAMESPACE"
                            kubectl get events -n "$K8S_NAMESPACE" --sort-by=.lastTimestamp | tail -n 20
                            exit 1
                        fi

                        kubectl get deployments -n "$K8S_NAMESPACE"
                        kubectl get pods -n "$K8S_NAMESPACE"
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
            sh '''
                rm -rf .jenkins-venv
            '''
            echo 'CI pipeline execution finished.'
        }
    }
}
