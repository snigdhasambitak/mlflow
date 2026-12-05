# MLFlow 

This repository is used to deploy MLFlow, a framework used for managing the end-to-end machine learning lifecycle. It runs the MLflow tracking server with a PostgreSQL backend store and a proxied artifact store. On GKE the artifacts go to a Google Cloud Storage bucket. The server also stores traces from LLM applications, see [Tracing an LLM call](#tracing-an-llm-call).

The image is built from the official [MLflow 3.18.0 image](https://mlflow.org/docs/latest/ml/docker/) (`ghcr.io/mlflow/mlflow:v3.18.0`, Python 3.11) with the PostgreSQL driver and the Google Cloud Storage client added. It runs as a non-root user.

![](/rsc/MLflow-logo.png "MLFlow logo")


#### **Pre-requirements for the cluster-mode deployment**
* A GKE cluster on Kubernetes 1.29 or later with [Workload Identity Federation for GKE](https://cloud.google.com/kubernetes-engine/docs/how-to/workload-identity) enabled. The Cloud SQL Auth Proxy runs as a native sidecar, which needs 1.29 or later.
* A PostgreSQL database in Google Cloud SQL for the MLFlow backend store, and the login credentials to access it.
* A Google Cloud Storage bucket for the MLFlow artifacts.

Additionally, if you want to deploy the platform in a local cluster:  

* minikube v1.39 or later
* kubectl within one minor version of the cluster

#### **Pre-requirements for the local-mode deployment**
* Docker with the Compose v2 plugin (`docker compose`)

---

## Deploying and running MLFlow
### **Kubernetes**

> The deployment for the staging/production cluster is a bit different than the one for the local cluster, since it uses specific features provided by GKE. The differences are:
> - the authentication mechanism: the deployment for the staging/production cluster uses Workload Identity Federation for GKE, while the deployment for the local cluster mounts a service account key file from a Kubernetes Secret.
> - the deployment for the local cluster keeps artifacts inside the pod and does not include an ingress.
  

#### Staging/Production cluster
The whole process for building and deploying all the components in Kubernetes in a staging/production cluster is automated through Estafette. The manifests under [kubernetes/environments/stg-prd](/kubernetes/environments/stg-prd/) expect these variables: `ENVIRONMENT`, `NAMESPACE`, `TEAM`, `SERVICE_ACCOUNT`, `GO_PIPELINE_LABEL`, `GCLOUD_PROJECT_NAME_SQL`, `GCLOUD_ZONE_SQL`, `GCLOUD_SQL_INSTANCE`, `MLFLOW_ARTIFACTS_BUCKET`, `MLFLOW_CPU`, `MLFLOW_MEM`, `SQL_PROXY_CPU` and `SQL_PROXY_MEM`. None of them is a secret.

The pod runs as the Kubernetes service account `mlflow-tracking-server`, which is linked to an IAM service account through the `iam.gke.io/gcp-service-account` annotation. Both the Cloud SQL Auth Proxy and the MLflow server use that identity, so no key file is needed. This follows the [Cloud SQL guide for GKE](https://cloud.google.com/sql/docs/postgres/connect-kubernetes-engine). One time setup, with `GSA` being the IAM service account email:

```sh
gcloud projects add-iam-policy-binding PROJECT_ID \
  --member="serviceAccount:GSA" \
  --role=roles/cloudsql.client

gcloud storage buckets add-iam-policy-binding gs://BUCKET \
  --member="serviceAccount:GSA" \
  --role=roles/storage.objectUser

gcloud iam service-accounts add-iam-policy-binding GSA \
  --role=roles/iam.workloadIdentityUser \
  --member="serviceAccount:PROJECT_ID.svc.id.goog[NAMESPACE/mlflow-tracking-server]"
```

The database credentials live in a Secret named `mlflow-db` that is created once per cluster and never committed. The password must be url-encoded because it becomes part of the backend store URI.

```sh
kubectl create secret generic mlflow-db \
  --namespace NAMESPACE \
  --from-literal=username=DB_USER \
  --from-literal=password=URL_ENCODED_DB_PASSWORD \
  --from-literal=database=DB_NAME
```

Since MLflow 3.5 the server rejects requests whose `Host` header is not in its allowed list, which defaults to localhost and private IP addresses. The `ALLOWED_HOSTS` value in the [configmap](/kubernetes/environments/stg-prd/mlflow/configmap.yaml) covers the ingress host and the in-cluster service names. Add any other host name clients use. See the [MLflow network security docs](https://mlflow.org/docs/latest/self-hosting/security/network/).

Experiments created before this change keep their old artifact location. New experiments store artifacts in the bucket.

#### Dev/Local cluster
For development and debugging purposes, a script to build and deploy all the resources in a local minikube cluster is provided.

1. Make sure you have minikube up and running and that you created a cluster.

2. Fill in the placeholders in these files. Do not commit real values.
    1. [secrets.yaml](/kubernetes/environments/local/general/secrets.yaml)
        - `backend-store-uri`: the SQLAlchemy URI of the MLFlow database, pointing at `127.0.0.1:5432` where the Cloud SQL Auth Proxy listens. The password must be url-encoded.
        - `service-account.json`: the JSON key of a GCP service account that has the `roles/cloudsql.client` role.
    2. [configmap.yaml](/kubernetes/environments/local/mlflow/configmap.yaml)
        - `INSTANCE_CONNECTION_NAME`: the Cloud SQL instance connection name, in the form `project:region:instance`.

    Instead of editing `secrets.yaml`, you can create the same Secret from files that stay outside the repository:

```sh
kubectl create secret generic mlflow-secrets \
  --namespace mlops \
  --from-literal=backend-store-uri='postgresql+psycopg2://USER:URL_ENCODED_PASSWORD@127.0.0.1:5432/DB' \
  --from-file=service-account.json=PATH_TO_KEY_FILE
```

3. Run the following script:

```sh
./scripts/run-local-k8s.sh
```  

The script will first enter the Minikube's docker environment and will build the docker image for the MLFlow tracking server.
Then it will switch the `kubectl` context to make sure it points to the Minikube cluster and will apply all the manifests under the [kubernetes/environments/local](/kubernetes/environments/local/) folder.

> To access the MLFlow UI, run `kubectl port-forward -n mlops svc/mlflow-tracking-server 5000:5000` and go to [http://localhost:5000](http://localhost:5000)  


4. If you want to delete all the resources, run the following script:

```sh
./scripts/destroy-local-k8s.sh
```

The script will switch the `kubectl` context to make sure it points to the Minikube cluster and will delete all the resources under the platform namespace.

### Local environment

1. In order to build and run all the components in your local machine, execute the following script:

```sh
./scripts/run-local.sh
```

It will pull/build and run all the necessary Docker images. Take into account that it may take a few seconds until all the services are in a healthy state.  
If you would like to change any configuration of the tools, refer to the files in the [`config/local`](/config/local) folder.

The database uses PostgreSQL 17 and keeps its data in the Docker volume `mlflow-postgres-data`. Artifacts are kept in the volume `mlflow-artifacts`. The `~/.mlflow-postgres-data` folder used by the earlier PostgreSQL 13 setup is no longer read.

> To access the MLFlow UI, go to [http://localhost:5000](http://localhost:5000)

2. If you want to stop all the containers, run the following script:

```sh
./scripts/stop-local.sh
```

The script will stop and delete the containers. The volumes are kept. Run `docker compose down --volumes` to delete them too.

## Tracing an LLM call

MLflow 3 can record traces of LLM calls, including calls to Claude on Amazon Bedrock, through [Bedrock auto tracing](https://mlflow.org/docs/latest/genai/tracing/integrations/listing/bedrock/). The script [examples/bedrock_tracing.py](/examples/bedrock_tracing.py) sends one `converse` call and logs its trace to this server.

Without `BEDROCK_MODEL_ID` the Bedrock response is stubbed, so the script runs without AWS credentials. CI uses it this way.

```sh
python -m venv .venv
.venv/bin/pip install -r examples/requirements.txt
.venv/bin/python examples/bedrock_tracing.py
```

| Variable | Default | Purpose |
|---|---|---|
| `MLFLOW_TRACKING_URI` | `http://localhost:5000` | The tracking server to send traces to |
| `MLFLOW_EXPERIMENT_NAME` | `bedrock-agent-traces` | The experiment that holds the traces |
| `BEDROCK_MODEL_ID` | not set | A Bedrock model or inference profile ID. When set, the script calls Bedrock for real |
| `AWS_REGION` | `eu-central-1` | The Bedrock region |

For the real call, AWS credentials come from the standard boto3 chain, for example `AWS_PROFILE` or `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`. The traces show up under the experiment in the MLflow UI.

## CI

The [CI workflow](/.github/workflows/ci.yaml) validates every manifest with `kubeconform -strict`, builds the image, starts it, waits for `/health` and sends a stubbed Bedrock trace to it.
