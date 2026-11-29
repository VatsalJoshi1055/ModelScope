"""Amazon Titan Text Embeddings V2. Vectors are normalized and 1024-dimensional."""

import json
import time

EMBEDDING_MODEL_ID = "amazon.titan-embed-text-v2:0"
EMBEDDING_DIMENSIONS = 1024


class EmbeddingError(Exception):
    """Bedrock rejected or could not complete an embedding request."""


class TitanEmbedder:
    def __init__(self, client=None, region: str = "us-east-2"):
        self._client = client
        self.region = region

    def _runtime(self):
        if self._client is None:
            import boto3

            self._client = boto3.client("bedrock-runtime", region_name=self.region)
        return self._client

    def embed(self, text: str) -> tuple[list[float], float]:
        started = time.perf_counter()
        try:
            response = self._runtime().invoke_model(
                modelId=EMBEDDING_MODEL_ID,
                body=json.dumps({"inputText": text, "dimensions": EMBEDDING_DIMENSIONS, "normalize": True}),
                accept="application/json",
                contentType="application/json",
            )
            payload = json.loads(response["body"].read())
        except Exception as exc:
            raise EmbeddingError("Titan embedding request failed.") from exc
        latency_ms = (time.perf_counter() - started) * 1000
        vector = payload.get("embedding")
        if not isinstance(vector, list) or len(vector) != EMBEDDING_DIMENSIONS:
            raise EmbeddingError("Titan returned an unexpected embedding.")
        return [float(value) for value in vector], latency_ms
