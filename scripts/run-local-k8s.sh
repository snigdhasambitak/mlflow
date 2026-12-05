#!/bin/bash

BASE_DIR=$(dirname "${BASH_SOURCE:-0}")
K8S_BASE_DIR="${BASE_DIR}"/../kubernetes/environments/local

echo "[INFO] - Getting into Minikube's docker environment"
eval "$(minikube docker-env)"

echo "[INFO] - Building mlflow-tracking-server..."
docker build -t mlflow-tracking-server:latest "${BASE_DIR}"/../mlflow-tracking-server

echo "[INFO] - Deploying the apps to Minikube"
kubectl config use-context minikube
kubectl apply -f "${K8S_BASE_DIR}"/general
kubectl apply -f "${K8S_BASE_DIR}"/mlflow

echo "Done!"
