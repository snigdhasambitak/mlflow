FROM ghcr.io/mlflow/mlflow:v3.18.0@sha256:257204c77980b0f3450a26eb6089e487603fcdd4509529eadaf88f90669f5c13

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && \
    rm /tmp/requirements.txt

RUN useradd --uid 10001 --create-home mlflow && \
    mkdir /home/mlflow/mlartifacts && \
    chown mlflow:mlflow /home/mlflow/mlartifacts

COPY entrypoint.sh /usr/local/bin/entrypoint.sh

USER 10001
WORKDIR /home/mlflow
EXPOSE 5000

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
