"""RAG documents, runs, and shared retrieval context.

Records use a RAG key prefix in DynamoDB so existing benchmark items stay untouched.
"""

import json
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class StoredDocument:
    id: str
    title: str
    content_hash: str
    status: str
    chunk_count: int = 0
    vector_ids: list[str] = field(default_factory=list)
    error: str | None = None
    updated_at: str = ""


@dataclass
class RagItem:
    id: str
    run_id: str
    position: int
    question_id: str
    model: str
    use_rag: bool
    question: str
    expected: str
    matcher: str
    answers: list[str]
    source_document: str
    status: str = "pending"
    correct: bool | None = None
    response: str | None = None
    error: str | None = None
    latency_ms: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = None
    completion_time_s: float | None = None
    tokens_per_second: float | None = None
    embedding_ms: float | None = None
    retrieval_ms: float | None = None
    total_ms: float | None = None
    relevance: float | None = None
    source_hit: bool | None = None
    context: list[dict] = field(default_factory=list)


@dataclass
class RagContext:
    question_id: str
    chunks: list[dict]
    embedding_ms: float
    retrieval_ms: float


@dataclass
class RagRun:
    id: str
    created_at: str
    status: str
    error: str | None = None
    cancel_requested: bool = False
    items: list[RagItem] = field(default_factory=list)
    contexts: dict[str, RagContext] = field(default_factory=dict)


class SqliteRagRepository:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS rag_documents (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                status TEXT NOT NULL,
                chunk_count INTEGER NOT NULL,
                vector_ids_json TEXT NOT NULL,
                error TEXT,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS rag_runs (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL,
                error TEXT,
                cancel_requested INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS rag_items (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                position INTEGER NOT NULL,
                payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS rag_context (
                run_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (run_id, question_id)
            );
            """
        )
        self._conn.commit()

    def list_documents(self) -> list[StoredDocument]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM rag_documents ORDER BY id").fetchall()
        return [self._document(row) for row in rows]

    def save_document(self, document: StoredDocument) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO rag_documents (id, title, content_hash, status, chunk_count, vector_ids_json, error, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    content_hash=excluded.content_hash,
                    status=excluded.status,
                    chunk_count=excluded.chunk_count,
                    vector_ids_json=excluded.vector_ids_json,
                    error=excluded.error,
                    updated_at=excluded.updated_at
                """,
                (
                    document.id,
                    document.title,
                    document.content_hash,
                    document.status,
                    document.chunk_count,
                    json.dumps(document.vector_ids),
                    document.error,
                    document.updated_at,
                ),
            )
            self._conn.commit()

    def create_run(self, run: RagRun) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO rag_runs (id, created_at, status, error, cancel_requested) VALUES (?, ?, ?, ?, ?)",
                (run.id, run.created_at, run.status, run.error, int(run.cancel_requested)),
            )
            for item in run.items:
                self._write_item(item)
            self._conn.commit()

    def save_run_meta(self, run: RagRun) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE rag_runs SET status=?, error=?, cancel_requested=? WHERE id=?",
                (run.status, run.error, int(run.cancel_requested), run.id),
            )
            self._conn.commit()

    def save_item(self, item: RagItem) -> None:
        with self._lock:
            self._write_item(item)
            self._conn.commit()

    def claim_next(self, run_id: str) -> RagItem | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, payload_json FROM rag_items WHERE run_id=? ORDER BY position",
                (run_id,),
            ).fetchall()
            for candidate in row:
                item = self._item(candidate["payload_json"])
                if item.status != "pending":
                    continue
                item.status = "running"
                self._write_item(item)
                self._conn.commit()
                return item
        return None

    def save_context(self, run_id: str, context: RagContext) -> None:
        payload = json.dumps(
            {
                "question_id": context.question_id,
                "chunks": context.chunks,
                "embedding_ms": context.embedding_ms,
                "retrieval_ms": context.retrieval_ms,
            }
        )
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO rag_context (run_id, question_id, payload_json) VALUES (?, ?, ?)
                ON CONFLICT(run_id, question_id) DO UPDATE SET payload_json=excluded.payload_json
                """,
                (run_id, context.question_id, payload),
            )
            self._conn.commit()

    def get_run(self, run_id: str) -> RagRun | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM rag_runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                return None
            items = [
                self._item(item["payload_json"])
                for item in self._conn.execute(
                    "SELECT payload_json FROM rag_items WHERE run_id=? ORDER BY position",
                    (run_id,),
                )
            ]
            contexts = {}
            for context_row in self._conn.execute("SELECT payload_json FROM rag_context WHERE run_id=?", (run_id,)):
                context = self._context(context_row["payload_json"])
                contexts[context.question_id] = context
        return RagRun(
            id=row["id"],
            created_at=row["created_at"],
            status=row["status"],
            error=row["error"],
            cancel_requested=bool(row["cancel_requested"]),
            items=items,
            contexts=contexts,
        )

    def list_runs(self) -> list[RagRun]:
        with self._lock:
            rows = self._conn.execute("SELECT id FROM rag_runs ORDER BY created_at DESC").fetchall()
        return [run for row in rows if (run := self.get_run(row["id"])) is not None]

    def _write_item(self, item: RagItem) -> None:
        self._conn.execute(
            """
            INSERT INTO rag_items (id, run_id, position, payload_json) VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET payload_json=excluded.payload_json, position=excluded.position
            """,
            (item.id, item.run_id, item.position, json.dumps(_item_payload(item))),
        )

    def _document(self, row) -> StoredDocument:
        return StoredDocument(
            id=row["id"],
            title=row["title"],
            content_hash=row["content_hash"],
            status=row["status"],
            chunk_count=row["chunk_count"],
            vector_ids=json.loads(row["vector_ids_json"]),
            error=row["error"],
            updated_at=row["updated_at"],
        )

    def _item(self, payload: str) -> RagItem:
        return _item_from_payload(json.loads(payload))

    def _context(self, payload: str) -> RagContext:
        data = json.loads(payload)
        return RagContext(
            question_id=data["question_id"],
            chunks=data["chunks"],
            embedding_ms=data["embedding_ms"],
            retrieval_ms=data["retrieval_ms"],
        )


class DynamoRagRepository:
    def __init__(self, table):
        self.table = table

    def _attempt(self, action):
        for attempt in range(6):
            try:
                return action()
            except Exception as exc:
                response = getattr(exc, "response", {})
                code = response.get("Error", {}).get("Code") if isinstance(response, dict) else ""
                if code != "ProvisionedThroughputExceededException" or attempt == 5:
                    raise
                time.sleep(2 * (attempt + 1))

    def list_documents(self) -> list[StoredDocument]:
        response = self._attempt(lambda: self.table.query(
            IndexName="gsi1",
            KeyConditionExpression="gsi1pk = :pk",
            ExpressionAttributeValues={":pk": "RAGDOC"},
        ))
        documents = [_document_from_item(item) for item in response.get("Items", [])]
        documents.sort(key=lambda document: document.id)
        return documents

    def save_document(self, document: StoredDocument) -> None:
        self._attempt(lambda: self.table.put_item(Item=_clean(_document_item(document))))

    def create_run(self, run: RagRun) -> None:
        self._attempt(lambda: self.table.put_item(Item=_clean(_run_item(run))))
        for item in run.items:
            self.save_item(item)

    def save_run_meta(self, run: RagRun) -> None:
        self._attempt(lambda: self.table.put_item(Item=_clean(_run_item(run))))

    def save_item(self, item: RagItem) -> None:
        self._attempt(lambda: self.table.put_item(Item=_clean(_rag_item_record(item))))

    def claim_next(self, run_id: str) -> RagItem | None:
        run = self.get_run(run_id)
        if run is None:
            return None
        for item in run.items:
            if item.status != "pending":
                continue
            try:
                self._attempt(lambda: self.table.update_item(
                    Key={"pk": f"RAGRUN#{run_id}", "sk": f"ITEM#{item.position:04d}"},
                    UpdateExpression="SET #status = :running",
                    ConditionExpression="#status = :pending",
                    ExpressionAttributeNames={"#status": "status"},
                    ExpressionAttributeValues={":running": "running", ":pending": "pending"},
                ))
            except Exception as exc:
                response = getattr(exc, "response", {})
                code = response.get("Error", {}).get("Code") if isinstance(response, dict) else ""
                if code == "ConditionalCheckFailedException":
                    continue
                raise
            item.status = "running"
            return item
        return None

    def save_context(self, run_id: str, context: RagContext) -> None:
        self._attempt(lambda: self.table.put_item(
            Item=_clean(
                {
                    "pk": f"RAGRUN#{run_id}",
                    "sk": f"CTX#{context.question_id}",
                    "entity": "rag-context",
                    "question_id": context.question_id,
                    "chunks_json": json.dumps(context.chunks),
                    "embedding_ms": context.embedding_ms,
                    "retrieval_ms": context.retrieval_ms,
                }
            )
        ))

    def get_run(self, run_id: str) -> RagRun | None:
        response = self._attempt(lambda: self.table.query(
            KeyConditionExpression="pk = :pk",
            ExpressionAttributeValues={":pk": f"RAGRUN#{run_id}"},
        ))
        records = [_plain(record) for record in response.get("Items", [])]
        meta = next((record for record in records if record.get("sk") == "META"), None)
        if meta is None:
            return None
        items = [_item_from_payload(record) for record in records if record.get("entity") == "rag-item"]
        items.sort(key=lambda item: item.position)
        contexts = {}
        for record in records:
            if record.get("entity") != "rag-context":
                continue
            context = RagContext(
                question_id=record["question_id"],
                chunks=json.loads(record["chunks_json"]),
                embedding_ms=float(record["embedding_ms"]),
                retrieval_ms=float(record["retrieval_ms"]),
            )
            contexts[context.question_id] = context
        return RagRun(
            id=meta["run_id"],
            created_at=meta["created_at"],
            status=meta["status"],
            error=meta.get("error"),
            cancel_requested=bool(meta.get("cancel_requested")),
            items=items,
            contexts=contexts,
        )

    def list_runs(self) -> list[RagRun]:
        response = self._attempt(lambda: self.table.query(
            IndexName="gsi1",
            KeyConditionExpression="gsi1pk = :pk",
            ExpressionAttributeValues={":pk": "RAGRUN"},
            ScanIndexForward=False,
        ))
        runs = []
        for record in response.get("Items", []):
            run = self.get_run(_plain(record)["run_id"])
            if run is not None:
                runs.append(run)
        return runs


def build_repository():
    from app.config import database_path, dynamodb_table_name, storage_name

    if storage_name() == "dynamodb":
        import boto3

        return DynamoRagRepository(boto3.resource("dynamodb").Table(dynamodb_table_name()))
    return SqliteRagRepository(database_path())


def _item_payload(item: RagItem) -> dict:
    return {
        "id": item.id,
        "run_id": item.run_id,
        "position": item.position,
        "question_id": item.question_id,
        "model": item.model,
        "use_rag": item.use_rag,
        "question": item.question,
        "expected": item.expected,
        "matcher": item.matcher,
        "answers": item.answers,
        "source_document": item.source_document,
        "status": item.status,
        "correct": item.correct,
        "response": item.response,
        "error": item.error,
        "latency_ms": item.latency_ms,
        "prompt_tokens": item.prompt_tokens,
        "completion_tokens": item.completion_tokens,
        "reasoning_tokens": item.reasoning_tokens,
        "total_tokens": item.total_tokens,
        "completion_time_s": item.completion_time_s,
        "tokens_per_second": item.tokens_per_second,
        "embedding_ms": item.embedding_ms,
        "retrieval_ms": item.retrieval_ms,
        "total_ms": item.total_ms,
        "relevance": item.relevance,
        "source_hit": item.source_hit,
        "context": item.context,
    }


def _item_from_payload(data: dict) -> RagItem:
    return RagItem(
        id=data["id"],
        run_id=data["run_id"],
        position=int(data["position"]),
        question_id=data["question_id"],
        model=data["model"],
        use_rag=bool(data["use_rag"]),
        question=data["question"],
        expected=data["expected"],
        matcher=data["matcher"],
        answers=list(data["answers"]),
        source_document=data["source_document"],
        status=data["status"],
        correct=data.get("correct"),
        response=data.get("response"),
        error=data.get("error"),
        latency_ms=data.get("latency_ms"),
        prompt_tokens=data.get("prompt_tokens"),
        completion_tokens=data.get("completion_tokens"),
        reasoning_tokens=data.get("reasoning_tokens"),
        total_tokens=data.get("total_tokens"),
        completion_time_s=data.get("completion_time_s"),
        tokens_per_second=data.get("tokens_per_second"),
        embedding_ms=data.get("embedding_ms"),
        retrieval_ms=data.get("retrieval_ms"),
        total_ms=data.get("total_ms"),
        relevance=data.get("relevance"),
        source_hit=data.get("source_hit"),
        context=list(data.get("context") or []),
    )


def _document_item(document: StoredDocument) -> dict:
    return {
        "pk": f"RAGDOC#{document.id}",
        "sk": "META",
        "gsi1pk": "RAGDOC",
        "gsi1sk": document.id,
        "entity": "rag-document",
        "document_id": document.id,
        "title": document.title,
        "content_hash": document.content_hash,
        "status": document.status,
        "chunk_count": document.chunk_count,
        "vector_ids_json": json.dumps(document.vector_ids),
        "error": document.error,
        "updated_at": document.updated_at,
    }


def _document_from_item(item: dict) -> StoredDocument:
    data = _plain(item)
    return StoredDocument(
        id=data["document_id"],
        title=data["title"],
        content_hash=data["content_hash"],
        status=data["status"],
        chunk_count=int(data.get("chunk_count") or 0),
        vector_ids=json.loads(data.get("vector_ids_json") or "[]"),
        error=data.get("error"),
        updated_at=data.get("updated_at") or "",
    )


def _run_item(run: RagRun) -> dict:
    return {
        "pk": f"RAGRUN#{run.id}",
        "sk": "META",
        "gsi1pk": "RAGRUN",
        "gsi1sk": run.created_at,
        "entity": "rag-run",
        "run_id": run.id,
        "created_at": run.created_at,
        "status": run.status,
        "error": run.error,
        "cancel_requested": run.cancel_requested,
    }


def _rag_item_record(item: RagItem) -> dict:
    payload = _item_payload(item)
    payload.update(
        {
            "pk": f"RAGRUN#{item.run_id}",
            "sk": f"ITEM#{item.position:04d}",
            "entity": "rag-item",
        }
    )
    return payload


def _clean(record: dict) -> dict:
    from app.dynamodb_store import to_dynamo

    prepared = to_dynamo(record)
    return {key: value for key, value in prepared.items() if value is not None}


def _plain(record: dict) -> dict:
    from app.dynamodb_store import from_dynamo

    return from_dynamo(record)
