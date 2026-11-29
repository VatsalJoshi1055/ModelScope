import pytest
from fastapi.testclient import TestClient

from app.groq_client import GroqReply
from app.main import create_app
from app.rag.chunking import CHUNK_SIZE, split_document
from app.rag.documents import load_corpus
from app.rag.prompting import build_augmented_prompt, retrieval_relevance
from app.rag.repository import SqliteRagRepository
from app.rag.service import RagService
from app.rate_limit import RateState
from app.scoring import is_correct


class MemoryRate:
    def __init__(self):
        self.states = {}

    def get_rate_state(self, model):
        return self.states.get(model, RateState())

    def save_rate_state(self, model, state):
        self.states[model] = state


class RecordingGroq:
    def __init__(self):
        self.prompts = []

    def chat(self, model, question, user_content=None):
        self.prompts.append((model, user_content or question))
        answer = {
            "rag-01": "amber",
            "rag-05": "86",
        }.get(question[:6], "unknown")
        if question.startswith("What color"):
            answer = "amber"
        return GroqReply(
            content=answer,
            latency_ms=20,
            prompt_tokens=30,
            completion_tokens=2,
            reasoning_tokens=0,
            total_tokens=32,
            completion_time_s=0.02,
            tokens_per_second=100,
            remaining_requests=900,
            remaining_tokens=7000,
            reset_tokens_seconds=2,
        )


class FakeVectors:
    def __init__(self):
        self.rows = []
        self.searches = 0

    def ensure_index(self):
        self.ready = True

    def delete_vectors(self, vector_ids):
        self.rows = [row for row in self.rows if row["vector_id"] not in set(vector_ids)]

    def index_chunk(self, chunk):
        vector_id = f"vec-{len(self.rows)}"
        self.rows.append({**chunk, "vector_id": vector_id})
        return vector_id

    def search(self, vector, k=3):
        self.searches += 1
        ranked = sorted(self.rows, key=lambda row: row["chunk_id"])[:k]
        return [
            {
                "chunk_id": row["chunk_id"],
                "document_id": row["document_id"],
                "title": row["title"],
                "text": row["text"],
                "score": 0.9,
            }
            for row in ranked
        ], 7.0


class FakeEmbedder:
    def __init__(self):
        self.calls = 0

    def embed(self, text):
        self.calls += 1
        return [0.01] * 1024, 4.0


def test_corpus_chunks_overlap_and_cover_every_fact():
    documents = load_corpus()
    assert [document.id for document in documents] == [
        "badge-policy",
        "boiler-room",
        "catalog-server",
        "lantern-grant",
    ]
    for document in documents:
        chunks = split_document(document.text)
        assert len(chunks) >= 2
        assert len(chunks[0]) <= CHUNK_SIZE
        assert chunks[0][-40:] in chunks[1]


def test_prompt_and_relevance_use_retrieved_chunks():
    chunks = [{"document_id": "boiler-room", "text": "The boiler room is B-12.", "score": 0.8}]
    prompt = build_augmented_prompt("What is the boiler room identifier?", chunks)
    assert "B-12" in prompt
    assert "using only the context" in prompt
    relevance, hit = retrieval_relevance(chunks, "boiler-room")
    assert hit is True
    assert relevance == 1
    assert is_correct("exact", ["b-12"], "B-12")


def test_ingest_is_idempotent_and_benchmark_reuses_retrieval(tmp_path):
    embedder = FakeEmbedder()
    vectors = FakeVectors()
    groq = RecordingGroq()
    service = RagService(
        groq=groq,
        rate_store=MemoryRate(),
        repository=SqliteRagRepository(tmp_path / "rag.sqlite"),
        embedder=embedder,
        vectors=vectors,
        documents=load_corpus(),
    )
    seen = set()
    for _ in range(8):
        result = service.ingest_next()
        if result["done"]:
            break
        seen.add(result["document"]["id"])
    assert service.ingest_next()["done"] is True
    calls_after_ingest = embedder.calls
    assert service.ingest_next()["done"] is True
    assert embedder.calls == calls_after_ingest
    assert seen == {"badge-policy", "boiler-room", "catalog-server", "lantern-grant"}

    run = service.create_run(["openai/gpt-oss-20b"])
    first = service.step(run.id)
    assert first["phase"] == "retrieval"
    assert groq.prompts == []
    second = service.step(run.id)
    assert second["phase"] == "model"
    assert "Context:" in groq.prompts[0][1]
    searches = vectors.searches
    service.step(run.id)
    assert vectors.searches == searches


def test_rag_writes_require_the_administrator(tmp_path, monkeypatch):
    monkeypatch.setenv("MODELSCOPE_ADMIN_TOKEN", "test-admin-token")
    service = RagService(
        groq=RecordingGroq(),
        rate_store=MemoryRate(),
        repository=SqliteRagRepository(tmp_path / "rag.sqlite"),
        embedder=FakeEmbedder(),
        vectors=FakeVectors(),
        documents=load_corpus()[:1],
    )
    client = TestClient(create_app(rag=service))
    assert client.get("/api/rag/documents").status_code == 200
    denied = client.post("/api/rag/benchmarks", json={"models": ["openai/gpt-oss-20b"]})
    assert denied.status_code == 401
    created = client.post(
        "/api/rag/benchmarks",
        json={"models": ["openai/gpt-oss-20b"]},
        headers={"X-Admin-Token": "test-admin-token"},
    )
    assert created.status_code == 200
    assert created.json()["progress"]["total"] == 20
