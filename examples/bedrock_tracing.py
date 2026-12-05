import os

import boto3
import mlflow
from botocore.stub import Stubber

STUB_RESPONSE = {
    "output": {
        "message": {
            "role": "assistant",
            "content": [{"text": "This is a stubbed reply. Set BEDROCK_MODEL_ID to call Bedrock."}],
        }
    },
    "stopReason": "end_turn",
    "usage": {"inputTokens": 12, "outputTokens": 14, "totalTokens": 26},
    "metrics": {"latencyMs": 1},
}


def main() -> None:
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment(os.environ.get("MLFLOW_EXPERIMENT_NAME", "bedrock-agent-traces"))
    mlflow.bedrock.autolog()

    model_id = os.environ.get("BEDROCK_MODEL_ID")
    client = boto3.client("bedrock-runtime", region_name=os.environ.get("AWS_REGION", "eu-central-1"))
    request = {
        "modelId": model_id or "stubbed-model",
        "messages": [{"role": "user", "content": [{"text": "Say hello in one sentence."}]}],
    }

    if model_id:
        response = client.converse(**request)
    else:
        with Stubber(client) as stubber:
            stubber.add_response("converse", STUB_RESPONSE, request)
            response = client.converse(**request)

    print(response["output"]["message"]["content"][0]["text"])
    print(f"Trace ID: {mlflow.get_last_active_trace_id()}")


if __name__ == "__main__":
    main()
