"""Ingest one document per call, then evaluate one model call per benchmark step."""

import threading
import time
import uuid
from datetime import datetime, timezone

from app.catalog import MODEL_IDS
from app.config import MIN_REMAINING_TOKENS, MIN_REQUEST_INTERVAL_SECONDS, knowledge_bucket
from app.groq_client import ConfigurationError, GroqError, QuotaExhausted
from app.question_bank import expected_display
from app.rag.chunking import split_document
from app.rag.documents import SourceDocument, load_corpus
from app.rag.prompting import build_augmented_prompt, retrieval_relevance
from app.rag.questions import RAG_QUESTIONS
from app.rag.repository import RagContext, RagItem, RagRun, StoredDocument, build_repository
from app.rate_limit import decide
from app.scoring import is_correct

TOP_K = 3


class RagService:
    def __init__(self, groq, rate_store, repository=None, embedder=None, vectors=None, documents=None, s3_client=None):
        self.groq = groq
        self.rate_store = rate_store
        self.repository = repository if repository is not None else build_repository()
        self.embedder = embedder
        self.vectors = vectors
        self.documents = documents if documents is not None else load_corpus()
        self._s3 = s3_client
        self._lock = threading.Lock()

    def list_documents(self) -> list[dict]:
        stored = {document.id: document for document in self.repository.list_documents()}
        rows = []
        for source in self.documents:
            current = stored.get(source.id)
            rows.append(
                {
                    "id": source.id,
                    "title": source.title,
                    "filename": source.filename,
                    "characters": len(source.text),
                    "content_hash": source.content_hash,
                    "status": current.status if current else "not_ingested",
                    "chunk_count": current.chunk_count if current else 0,
                    "error": current.error if current else None,
                    "up_to_date": bool(current and current.status == "indexed" and current.content_hash == source.content_hash),
                }
            )
        return rows

    def ingest_next(self) -> dict:
        if not self._lock.acquire(blocking=False):
            return {"done": False, "busy": True, "document": None}
        try:
            stored = {document.id: document for document in self.repository.list_documents()}
            for source in self.documents:
                current = stored.get(source.id)
                if current and current.status == "indexed" and current.content_hash == source.content_hash:
                    continue
                return {"done": False, "busy": False, "document": self._ingest_one(source, current)}
            return {"done": True, "busy": False, "document": None}
        finally:
            self._lock.release()

    def create_run(self, models: list[str] | None = None) -> RagRun:
        selected = models or list(MODEL_IDS)
        now = _now()
        run_id = uuid.uuid4().hex[:12]
        items = []
        position = 0
        for question in RAG_QUESTIONS:
            for use_rag in (True, False):
                for model in selected:
                    items.append(
                        RagItem(
                            id=uuid.uuid4().hex[:12],
                            run_id=run_id,
                            position=position,
                            question_id=question["id"],
                            model=model,
                            use_rag=use_rag,
                            question=question["prompt"],
                            expected=expected_display(question),
                            matcher=question["matcher"],
                            answers=list(question["answers"]),
                            source_document=question["source_document"],
                        )
                    )
                    position += 1
        run = RagRun(id=run_id, created_at=now, status="running", items=items)
        self.repository.create_run(run)
        return run

    def step(self, run_id: str) -> dict | None:
        if not self._lock.acquire(blocking=False):
            run = self.repository.get_run(run_id)
            if run is None:
                return None
            return {"run": run, "throttled": True, "retry_after_ms": 400, "phase": "busy"}
        try:
            return self._step(run_id)
        finally:
            self._lock.release()

    def cancel(self, run_id: str) -> RagRun | None:
        run = self.repository.get_run(run_id)
        if run is None:
            return None
        run.cancel_requested = True
        run.status = "cancelled"
        run.error = "Cancelled by the administrator."
        for item in run.items:
            if item.status in {"pending", "running"}:
                item.status = "skipped"
                self.repository.save_item(item)
        self.repository.save_run_meta(run)
        return self.repository.get_run(run_id)

    def get_run(self, run_id: str) -> RagRun | None:
        return self.repository.get_run(run_id)

    def list_runs(self) -> list[RagRun]:
        return self.repository.list_runs()

    def _ingest_one(self, source: SourceDocument, current: StoredDocument | None) -> dict:
        updated = StoredDocument(
            id=source.id,
            title=source.title,
            content_hash=source.content_hash,
            status="failed",
            chunk_count=0,
            vector_ids=list(current.vector_ids) if current else [],
            updated_at=_now(),
        )
        try:
            self._store_original(source)
            chunks = split_document(source.text)
            vectors = self._vectors()
            vectors.ensure_index()
            vectors.delete_vectors(updated.vector_ids)
            updated.vector_ids = []
            new_ids = []
            for position, text in enumerate(chunks):
                vector, _latency = self._embedder().embed(text)
                vector_id = vectors.index_chunk(
                    {
                        "embedding": vector,
                        "text": text,
                        "chunk_id": f"{source.id}#{position}",
                        "document_id": source.id,
                        "title": source.title,
                        "content_hash": source.content_hash,
                    }
                )
                new_ids.append(vector_id)
                updated.vector_ids = list(new_ids)
            updated.status = "indexed"
            updated.chunk_count = len(chunks)
            updated.error = None
        except Exception as exc:
            updated.status = "failed"
            updated.error = _safe_error(exc)
        self.repository.save_document(updated)
        return {
            "id": updated.id,
            "status": updated.status,
            "chunk_count": updated.chunk_count,
            "error": updated.error,
        }

    def _step(self, run_id: str) -> dict | None:
        run = self.repository.get_run(run_id)
        if run is None:
            return None
        if run.status in {"completed", "partial", "cancelled", "failed"}:
            return {"run": run, "throttled": False, "retry_after_ms": 0, "phase": "done"}
        if run.cancel_requested:
            return {"run": self.cancel(run_id), "throttled": False, "retry_after_ms": 0, "phase": "done"}

        pending = next((item for item in run.items if item.status == "pending"), None)
        if pending is None:
            self._finish(run)
            return {"run": self.repository.get_run(run_id), "throttled": False, "retry_after_ms": 0, "phase": "done"}

        if pending.question_id not in run.contexts:
            try:
                context = self._retrieve(pending.question_id, pending.question)
            except Exception as exc:
                self._halt(run, _safe_error(exc), "failed")
                return {"run": self.repository.get_run(run_id), "throttled": False, "retry_after_ms": 0, "phase": "retrieval"}
            self.repository.save_context(run_id, context)
            return {"run": self.repository.get_run(run_id), "throttled": False, "retry_after_ms": 0, "phase": "retrieval"}

        decision = decide(
            time.time(),
            self.rate_store.get_rate_state(pending.model),
            MIN_REQUEST_INTERVAL_SECONDS,
            MIN_REMAINING_TOKENS,
        )
        if decision.action == "wait":
            return {
                "run": run,
                "throttled": True,
                "retry_after_ms": max(int(decision.wait_seconds * 1000), 200),
                "phase": "wait",
            }
        if decision.action == "stop":
            self._halt(run, decision.reason, "partial")
            return {"run": self.repository.get_run(run_id), "throttled": False, "retry_after_ms": 0, "phase": "done"}

        item = self.repository.claim_next(run_id)
        if item is None:
            self._finish(run)
            return {"run": self.repository.get_run(run_id), "throttled": False, "retry_after_ms": 0, "phase": "done"}
        context = self.repository.get_run(run_id).contexts[item.question_id]
        prompt = build_augmented_prompt(item.question, context.chunks) if item.use_rag else item.question
        try:
            reply = self.groq.chat(item.model, item.question, user_content=prompt)
        except QuotaExhausted as exc:
            self._remember(item.model, remaining_requests=0)
            item.status = "pending"
            self.repository.save_item(item)
            self._halt(self.repository.get_run(run_id), str(exc), "partial")
            return {"run": self.repository.get_run(run_id), "throttled": False, "retry_after_ms": 0, "phase": "model"}
        except ConfigurationError as exc:
            item.status = "pending"
            self.repository.save_item(item)
            self._halt(self.repository.get_run(run_id), str(exc), "failed")
            return {"run": self.repository.get_run(run_id), "throttled": False, "retry_after_ms": 0, "phase": "model"}
        except GroqError as exc:
            item.status = "failed"
            item.error = str(exc)
            item.correct = None
            self.repository.save_item(item)
            self._remember(item.model)
            return self._after(run_id)

        relevance, source_hit = retrieval_relevance(context.chunks, item.source_document)
        embedding_ms = round(context.embedding_ms, 1) if item.use_rag else 0.0
        retrieval_ms = round(context.retrieval_ms, 1) if item.use_rag else 0.0
        item.status = "completed"
        item.response = reply.content
        item.correct = is_correct(item.matcher, item.answers, reply.content)
        item.error = None
        item.latency_ms = round(reply.latency_ms, 1)
        item.prompt_tokens = reply.prompt_tokens
        item.completion_tokens = reply.completion_tokens
        item.reasoning_tokens = reply.reasoning_tokens
        item.total_tokens = reply.total_tokens
        item.completion_time_s = reply.completion_time_s
        item.tokens_per_second = reply.tokens_per_second
        item.embedding_ms = embedding_ms
        item.retrieval_ms = retrieval_ms
        item.total_ms = round(embedding_ms + retrieval_ms + reply.latency_ms, 1)
        item.relevance = round(relevance, 3) if item.use_rag else None
        item.source_hit = source_hit if item.use_rag else None
        item.context = context.chunks if item.use_rag else []
        self.repository.save_item(item)
        self._remember(
            item.model,
            remaining_requests=reply.remaining_requests,
            remaining_tokens=reply.remaining_tokens,
            reset_tokens_seconds=reply.reset_tokens_seconds,
        )
        return self._after(run_id)

    def _retrieve(self, question_id: str, question: str) -> RagContext:
        vector, embedding_ms = self._embedder().embed(question)
        chunks, retrieval_ms = self._vectors().search(vector, TOP_K)
        return RagContext(
            question_id=question_id,
            chunks=chunks,
            embedding_ms=embedding_ms,
            retrieval_ms=retrieval_ms,
        )

    def _after(self, run_id: str) -> dict:
        run = self.repository.get_run(run_id)
        if run.cancel_requested:
            return {"run": self.cancel(run_id), "throttled": False, "retry_after_ms": 0, "phase": "model"}
        if not any(item.status == "pending" for item in run.items):
            self._finish(run)
            run = self.repository.get_run(run_id)
        return {"run": run, "throttled": False, "retry_after_ms": 0, "phase": "model"}

    def _finish(self, run: RagRun) -> None:
        completed = [item for item in run.items if item.status == "completed"]
        run.status = "completed" if completed else "failed"
        if run.status == "failed" and not run.error:
            run.error = "No model calls completed."
        self.repository.save_run_meta(run)

    def _halt(self, run: RagRun, message: str, status: str) -> None:
        for item in run.items:
            if item.status in {"pending", "running"}:
                item.status = "skipped"
                self.repository.save_item(item)
        run.status = status
        run.error = message
        self.repository.save_run_meta(run)

    def _remember(self, model: str, remaining_requests=None, remaining_tokens=None, reset_tokens_seconds=None) -> None:
        state = self.rate_store.get_rate_state(model)
        state.last_request_at = time.time()
        if remaining_requests is not None:
            state.remaining_requests = remaining_requests
        if remaining_tokens is not None:
            state.remaining_tokens = remaining_tokens
        if reset_tokens_seconds is not None:
            state.reset_tokens_seconds = reset_tokens_seconds
        self.rate_store.save_rate_state(model, state)

    def _store_original(self, source: SourceDocument) -> None:
        bucket = knowledge_bucket()
        if not bucket:
            return
        if self._s3 is None:
            import boto3

            self._s3 = boto3.client("s3", region_name="us-east-2")
        self._s3.put_object(
            Bucket=bucket,
            Key=f"documents/{source.filename}",
            Body=source.text.encode("utf-8"),
            ContentType="text/markdown; charset=utf-8",
        )

    def _embedder(self):
        if self.embedder is None:
            from app.rag.embeddings import TitanEmbedder

            self.embedder = TitanEmbedder()
        return self.embedder

    def _vectors(self):
        if self.vectors is None:
            from app.rag.vectors import OpenSearchVectors

            self.vectors = OpenSearchVectors()
        return self.vectors


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_error(exc: Exception) -> str:
    text = str(exc).strip() or exc.__class__.__name__
    return text[:300]
