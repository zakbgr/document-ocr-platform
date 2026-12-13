pipeline {
    // Single Fedora server: Docker Engine and Minikube are local to it
    agent any

    options {
        skipDefaultCheckout(true)
        timestamps()
        disableConcurrentBuilds()
        timeout(time: 90, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
    }

    parameters {
        booleanParam(
            name: 'RUN_CD_ON_THIS_BRANCH',
            defaultValue: false,
            description: 'Manual test only: deploy and push the commit tag from another branch. Never moves latest.'
        )
    }

    environment {
        DEPLOY_BRANCH = 'dev'
        LATEST_BRANCH = 'main'
        K8S_NAMESPACE = 'document-ocr'
    }

    stages {

        stage('Checkout') {
            steps {
                script {
                    def scmVars
                    retry(3) {
                        scmVars = checkout scm
                    }
                    // Take the branch from the checkout result: the workspace itself is a detached HEAD
                    env.SOURCE_BRANCH = (env.BRANCH_NAME ?: scmVars.GIT_BRANCH ?: '').replaceFirst('^origin/', '')
                    env.IMAGE_TAG = sh(returnStdout: true, script: 'git rev-parse --short=7 HEAD').trim()
                }

                sh '''
                    echo "Branch: ${SOURCE_BRANCH:-unknown}   Image tag: ${IMAGE_TAG}"
                    git log -1 --oneline
                '''
            }
        }

        stage('Test') {
            steps {
                sh '''
                    # Keep host bytecode out of the Docker build contexts
                    export PYTHONDONTWRITEBYTECODE=1
                    find api worker -type d -name __pycache__ -prune -exec rm -rf {} +

                    python3 --version
                    # --clear: a reused venv can hide a dependency removed from requirements.txt
                    python3 -m venv --clear .jenkins-venv
                    . .jenkins-venv/bin/activate

                    python -m pip install --upgrade pip
                    python -m pip install -r api/requirements.txt -r worker/requirements.txt

                    rm -rf reports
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
                // --pull: pick up security updates of the base image
                sh '''
                    docker build --pull \
                        -f docker/api/Dockerfile \
                        --build-arg APP_VERSION="$IMAGE_TAG" \
                        -t document-ocr-api:"$IMAGE_TAG" \
                        api/
                '''
            }
        }

        stage('Build Worker Docker Image') {
            steps {
                sh '''
                    docker build --pull \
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
                    PG="ocr-smoke-postgres-${BUILD_NUMBER}"
                    REDIS="ocr-smoke-redis-${BUILD_NUMBER}"
                    API="ocr-smoke-api-${BUILD_NUMBER}"
                    WORKER="ocr-smoke-worker-${BUILD_NUMBER}"

                    cleanup() {
                        # -v also removes the anonymous volumes of the redis and postgres images
                        docker rm -fv "$API" "$WORKER" "$REDIS" "$PG" >/dev/null 2>&1 || true
                        docker network rm "$NETWORK" >/dev/null 2>&1 || true
                    }
                    trap cleanup EXIT

                    wait_for() {
                        # usage: wait_for <container> <command...>
                        TARGET="$1"
                        shift
                        for i in $(seq 1 30); do
                            if "$@" >/dev/null 2>&1; then
                                return 0
                            fi
                            sleep 2
                        done
                        echo "${TARGET} did not become ready"
                        docker logs "$TARGET"
                        return 1
                    }

                    docker network create "$NETWORK"

                    docker run -d --name "$PG" --network "$NETWORK" --network-alias postgres \
                        -e POSTGRES_USER=smoke -e POSTGRES_PASSWORD=smoke -e POSTGRES_DB=smoke \
                        postgres:16
                    # -h 127.0.0.1: the temporary server used during first start has no TCP listener
                    wait_for "$PG" docker exec "$PG" pg_isready -h 127.0.0.1 -U smoke -d smoke
                    docker exec -i "$PG" psql -v ON_ERROR_STOP=1 -U smoke -d smoke < database/init.sql

                    docker run -d --name "$REDIS" --network "$NETWORK" --network-alias redis redis:7
                    wait_for "$REDIS" docker exec "$REDIS" redis-cli ping

                    # These are throwaway test values, not real credentials
                    docker run -d --name "$API" --network "$NETWORK" \
                        -e DATABASE_URL="postgresql://smoke:smoke@postgres:5432/smoke" \
                        -e MINIO_ACCESS_KEY=smoke -e MINIO_SECRET_KEY=smoke -e MINIO_ENDPOINT=minio:9000 \
                        -e REDIS_HOST=redis -e REDIS_PORT=6379 \
                        "$API_IMAGE"

                    wait_for "$API" docker exec "$API" python -c \
                        'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/health")'
                    docker exec "$API" python -c \
                        'import json, urllib.request; d=json.load(urllib.request.urlopen("http://127.0.0.1:8000/health")); assert d["status"] == "ok", d'
                    # Unlike /health, this one really queries PostgreSQL
                    docker exec "$API" python -c \
                        'import json, urllib.request; d=json.load(urllib.request.urlopen("http://127.0.0.1:8000/documents")); assert d == [], d'

                    docker run --rm --entrypoint sh "$WORKER_IMAGE" \
                        -c 'command -v tesseract && command -v pdftoppm'

                    docker run -d --name "$WORKER" --network "$NETWORK" \
                        -e DATABASE_URL="postgresql://smoke:smoke@postgres:5432/smoke" \
                        -e MINIO_ACCESS_KEY=smoke -e MINIO_SECRET_KEY=smoke -e MINIO_ENDPOINT=minio:9000 \
                        -e REDIS_HOST=redis -e REDIS_PORT=6379 \
                        -e QUEUE_NAME=ocr -e OCR_LANGUAGE=eng \
                        "$WORKER_IMAGE"

                    # The "Waiting for jobs" log line is printed before Redis is contacted,
                    # so check that RQ actually registered the worker in Redis
                    wait_for "$WORKER" sh -c "docker exec '$REDIS' redis-cli scard rq:workers | grep -qx '[1-9][0-9]*'"

                    sleep 5
                    if [ "$(docker inspect -f '{{.State.Running}}' "$WORKER")" != "true" ]; then
                        echo "Worker stopped after registering"
                        docker logs "$WORKER"
                        exit 1
                    fi

                    echo "=== Docker smoke tests passed ==="
                '''
            }
        }

        stage('Deploy to Kubernetes') {
            when {
                expression { env.SOURCE_BRANCH == env.DEPLOY_BRANCH || params.RUN_CD_ON_THIS_BRANCH }
            }
            steps {
                withCredentials([file(credentialsId: 'minikube-kubeconfig', variable: 'KUBECONFIG')]) {
                    sh '''
                        set -eu

                        # Inside the workspace, not /tmp: on Fedora /tmp is RAM-backed and images are large
                        WORK=$(mktemp -d "${WORKSPACE}/.deploy.XXXXXX")
                        trap 'rm -rf "${WORK:?}"' EXIT

                        kubectl --request-timeout=30s get nodes
                        RUNTIME=$(kubectl get nodes -o jsonpath='{.items[0].status.nodeInfo.containerRuntimeVersion}')
                        echo "Minikube container runtime: ${RUNTIME}"

                        for NAME in api worker; do
                            ARCHIVE="${WORK:?}/${NAME}.tar"
                            docker save -o "$ARCHIVE" "document-ocr-${NAME}:${IMAGE_TAG}"
                            case "$RUNTIME" in
                                docker://*)     docker exec -i minikube docker load < "$ARCHIVE" ;;
                                containerd://*) docker exec -i minikube ctr -n k8s.io images import - < "$ARCHIVE" ;;
                                *)              echo "Unsupported runtime: ${RUNTIME}"; exit 1 ;;
                            esac
                            rm -f "${ARCHIVE:?}"
                        done

                        kubectl apply -f kubernetes/namespace.yaml

                        # Secrets are created by hand and never applied here: fail early if missing
                        kubectl get secret postgres-secret minio-secret -n "$K8S_NAMESPACE" -o name

                        sed "s|APP_VERSION: .*|APP_VERSION: '${IMAGE_TAG}'|" kubernetes/configmap.yaml \
                            | kubectl apply -f -
                        kubectl apply -f kubernetes/postgres-init-configmap.yaml
                        kubectl apply -f kubernetes/storage.yaml

                        for NAME in api worker postgres redis minio; do
                            kubectl apply -f "kubernetes/${NAME}-service.yaml"
                        done

                        for NAME in postgres redis minio; do
                            kubectl apply -f "kubernetes/${NAME}-deployment.yaml"
                        done
                        for NAME in postgres redis minio; do
                            kubectl rollout status "deployment/${NAME}" -n "$K8S_NAMESPACE" --timeout=300s
                        done

                        # A new annotation on every build forces new pods, even when the same commit
                        # (same image tag) is rebuilt
                        PATCH='{"spec":{"template":{"metadata":{"annotations":{"ci/build-number":"'"${BUILD_NUMBER}"'"}}}}}'

                        for NAME in api worker; do
                            sed "s|document-ocr-${NAME}:latest|document-ocr-${NAME}:${IMAGE_TAG}|g" \
                                "kubernetes/${NAME}-deployment.yaml" > "$WORK/${NAME}.yaml"

                            # Stop if the manifest changed and the substitution silently did nothing
                            grep -q "image: document-ocr-${NAME}:${IMAGE_TAG}" "$WORK/${NAME}.yaml"

                            kubectl patch --local -f "$WORK/${NAME}.yaml" --type merge -p "$PATCH" -o yaml \
                                | kubectl apply -f -
                        done

                        for NAME in api worker; do
                            if ! kubectl rollout status "deployment/${NAME}" -n "$K8S_NAMESPACE" --timeout=300s; then
                                echo "=== Rollout of ${NAME} failed: diagnostics ==="
                                kubectl get pods -n "$K8S_NAMESPACE" || true
                                kubectl describe pods -n "$K8S_NAMESPACE" -l "app=${NAME}" || true
                                kubectl logs -n "$K8S_NAMESPACE" -l "app=${NAME}" --all-containers --tail=50 || true
                                exit 1
                            fi
                        done

                        kubectl get deployments -n "$K8S_NAMESPACE"
                        kubectl get pods -n "$K8S_NAMESPACE"
                    '''
                }
            }
        }

        stage('Push Docker Images') {
            when {
                expression {
                    env.SOURCE_BRANCH == env.DEPLOY_BRANCH ||
                    env.SOURCE_BRANCH == env.LATEST_BRANCH ||
                    params.RUN_CD_ON_THIS_BRANCH
                }
            }
            steps {
                // A registry problem marks the build UNSTABLE, but an abort or timeout stays an abort
                catchError(buildResult: 'UNSTABLE', stageResult: 'FAILURE', catchInterruptions: false) {
                    withCredentials([usernamePassword(
                        credentialsId: 'dockerhub-credentials',
                        usernameVariable: 'DOCKERHUB_USERNAME',
                        passwordVariable: 'DOCKERHUB_TOKEN'
                    )]) {
                        sh '''
                            set +x
                            set -eu

                            # Private, temporary login file instead of ~/.docker/config.json
                            DOCKER_CONFIG=$(mktemp -d)
                            export DOCKER_CONFIG
                            trap 'docker logout >/dev/null 2>&1 || true; rm -rf "${DOCKER_CONFIG:?}"' EXIT

                            push() {
                                for ATTEMPT in 1 2 3; do
                                    echo "Pushing $1 (attempt ${ATTEMPT}/3)"
                                    if timeout 15m docker push "$1"; then
                                        return 0
                                    fi
                                    echo "Push failed or timed out: $1"
                                    if [ "$ATTEMPT" -lt 3 ]; then sleep 15; fi
                                done
                                return 1
                            }

                            publish() {
                                # usage: publish <tag>   (pushes both images under that tag)
                                for NAME in api worker; do
                                    REMOTE="${DOCKERHUB_USERNAME}/document-ocr-${NAME}:$1"
                                    docker tag "document-ocr-${NAME}:${IMAGE_TAG}" "$REMOTE"
                                    push "$REMOTE"
                                    docker image rm "$REMOTE" >/dev/null
                                done
                            }

                            printf '%s' "$DOCKERHUB_TOKEN" | \
                                docker login --username "$DOCKERHUB_USERNAME" --password-stdin

                            # Commit tags first: "latest" moves only after both uploads succeeded
                            publish "$IMAGE_TAG"

                            if [ "${SOURCE_BRANCH:-}" = "$LATEST_BRANCH" ]; then
                                publish latest
                            fi
                        '''
                    }
                }
            }
        }
    }

    post {
        success {
            // Remove only this build's images, so the disk does not fill up
            sh 'docker image rm "document-ocr-api:${IMAGE_TAG}" "document-ocr-worker:${IMAGE_TAG}" >/dev/null 2>&1 || true'
            echo 'Pipeline completed successfully!'
        }
        unstable {
            echo 'Pipeline UNSTABLE: check the Push stage. Images may be missing from Docker Hub.'
        }
        failure {
            echo 'Pipeline failed. Check the logs.'
        }
        always {
            echo 'CI pipeline execution finished.'
        }
    }
}