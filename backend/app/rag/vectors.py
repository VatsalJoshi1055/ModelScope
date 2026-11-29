"""OpenSearch Serverless NextGen k-NN index. GPU index builds stay off."""

import time

from app.config import collection_name, vector_index_name
from app.rag.embeddings import EMBEDDING_DIMENSIONS

INDEX_BODY = {
    "settings": {
        "index.knn": True,
        "index.knn.remote_index_build.enabled": False,
    },
    "mappings": {
        "properties": {
            "embedding": {
                "type": "knn_vector",
                "dimension": EMBEDDING_DIMENSIONS,
                "method": {
                    "name": "hnsw",
                    "space_type": "cosinesimil",
                    "parameters": {"ef_construction": 128, "m": 16},
                },
            },
            "text": {"type": "text"},
            "chunk_id": {"type": "keyword"},
            "document_id": {"type": "keyword"},
            "title": {"type": "keyword"},
            "content_hash": {"type": "keyword"},
        }
    },
}


class VectorError(Exception):
    """The vector index could not be read or updated."""


class OpenSearchVectors:
    def __init__(self, client=None, index_name: str | None = None, collection: str | None = None, region: str = "us-east-2"):
        self._client = client
        self.index_name = index_name or vector_index_name()
        self.collection = collection or collection_name()
        self.region = region

    def _os(self):
        if self._client is None:
            self._client = connect(self.collection, self.region)
        return self._client

    def ensure_index(self) -> None:
        client = self._os()
        if client.indices.exists(index=self.index_name):
            return
        client.indices.create(index=self.index_name, body=INDEX_BODY)

    def delete_vectors(self, vector_ids: list[str]) -> None:
        client = self._os()
        for vector_id in vector_ids:
            try:
                client.delete(index=self.index_name, id=vector_id)
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                if status == 404:
                    continue
                raise VectorError("Could not delete a stored vector.") from exc

    def index_chunk(self, chunk: dict) -> str:
        """Index one chunk and return the id OpenSearch assigned.

        Serverless collections generate document ids, so callers persist the
        returned id and use it for later deletes.
        """
        try:
            response = self._os().index(index=self.index_name, body=chunk)
        except Exception as exc:
            raise VectorError(f"Could not index chunk {chunk.get('chunk_id')}.") from exc
        vector_id = response.get("_id")
        if not vector_id:
            raise VectorError("OpenSearch did not return a document id.")
        return str(vector_id)

    def search(self, vector: list[float], k: int = 3) -> tuple[list[dict], float]:
        started = time.perf_counter()
        try:
            response = self._os().search(
                index=self.index_name,
                body={
                    "size": k,
                    "_source": ["text", "chunk_id", "document_id", "title"],
                    "query": {"knn": {"embedding": {"vector": vector, "k": k}}},
                },
            )
        except Exception as exc:
            raise VectorError("Vector search failed.") from exc
        latency_ms = (time.perf_counter() - started) * 1000
        hits = response.get("hits", {}).get("hits", [])
        chunks = []
        for hit in hits:
            source = hit.get("_source", {})
            chunks.append(
                {
                    "chunk_id": source.get("chunk_id"),
                    "document_id": source.get("document_id"),
                    "title": source.get("title"),
                    "text": source.get("text"),
                    "score": hit.get("_score"),
                }
            )
        return chunks, latency_ms


def connect(collection: str, region: str):
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError
    from opensearchpy import OpenSearch, RequestsAWSV4SignerAuth, RequestsHttpConnection

    control = boto3.client("opensearchserverless", region_name=region)
    try:
        details = control.batch_get_collection(names=[collection]).get("collectionDetails", [])
    except (BotoCoreError, ClientError) as exc:
        raise VectorError("Could not resolve the OpenSearch collection.") from exc
    if not details or not details[0].get("collectionEndpoint"):
        raise VectorError("The OpenSearch collection is not active yet.")
    host = details[0]["collectionEndpoint"].replace("https://", "").rstrip("/")
    credentials = boto3.Session(region_name=region).get_credentials()
    return OpenSearch(
        hosts=[{"host": host, "port": 443}],
        http_auth=RequestsAWSV4SignerAuth(credentials, region, "aoss"),
        use_ssl=True,
        verify_certs=True,
        connection_class=RequestsHttpConnection,
        timeout=90,
    )
