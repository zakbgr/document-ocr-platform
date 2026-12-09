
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
