#!/bin/sh
set -eu

mlflow db upgrade "${MLFLOW_BACKEND_STORE_URI}"

exec mlflow server "$@"
