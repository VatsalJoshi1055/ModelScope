"""Local SQLite storage."""

import json
import sqlite3
import threading
from pathlib import Path

from app.rate_limit import RateState
from app.records import Item, Run


class SqliteStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init()

    def _init(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL,
                models_json TEXT NOT NULL,
                categories_json TEXT NOT NULL,
                question_count INTEGER NOT NULL,
                settings_json TEXT NOT NULL,
                error TEXT,
                cancel_requested INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                position INTEGER NOT NULL,
                question_id TEXT NOT NULL,
                category TEXT NOT NULL,
                model TEXT NOT NULL,
                question TEXT NOT NULL,
                expected TEXT NOT NULL,
                matcher TEXT NOT NULL,
                answers_json TEXT NOT NULL,
                status TEXT NOT NULL,
                correct INTEGER,
                response TEXT,
                error TEXT,
                latency_ms REAL,
                prompt_tokens INTEGER,
                completion_tokens INTEGER,
                reasoning_tokens INTEGER,
                total_tokens INTEGER,
                completion_time_s REAL,
                tokens_per_second REAL
            );
            CREATE TABLE IF NOT EXISTS rate_state (
                model TEXT PRIMARY KEY,
                last_request_at REAL,
                remaining_requests INTEGER,
                remaining_tokens INTEGER,
                reset_tokens_seconds REAL
            );
            """
        )
        self._conn.commit()

    def create_run(self, run: Run) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO runs (id, created_at, status, models_json, categories_json, question_count, settings_json, error, cancel_requested)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.id,
                    run.created_at,
                    run.status,
                    json.dumps(run.models),
                    json.dumps(run.categories),
                    run.question_count,
                    json.dumps(run.settings),
                    run.error,
                    int(run.cancel_requested),
                ),
            )
            self._conn.executemany(
                """
                INSERT INTO items (
                    id, run_id, position, question_id, category, model, question, expected, matcher, answers_json, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        item.id,
                        item.run_id,
                        item.position,
                        item.question_id,
                        item.category,
                        item.model,
                        item.question,
                        item.expected,
                        item.matcher,
                        json.dumps(item.answers),
                        item.status,
                    )
                    for item in run.items
                ],
            )
            self._conn.commit()

    def save_run_meta(self, run: Run) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE runs SET status=?, error=?, cancel_requested=? WHERE id=?",
                (run.status, run.error, int(run.cancel_requested), run.id),
            )
            self._conn.commit()

    def save_item(self, item: Item) -> None:
        with self._lock:
            self._write_item(item)
            self._conn.commit()

    def _write_item(self, item: Item) -> None:
        self._conn.execute(
            """
            UPDATE items SET status=?, correct=?, response=?, error=?, latency_ms=?, prompt_tokens=?,
                completion_tokens=?, reasoning_tokens=?, total_tokens=?, completion_time_s=?, tokens_per_second=?
            WHERE id=?
            """,
            (
                item.status,
                None if item.correct is None else int(item.correct),
                item.response,
                item.error,
                item.latency_ms,
                item.prompt_tokens,
                item.completion_tokens,
                item.reasoning_tokens,
                item.total_tokens,
                item.completion_time_s,
                item.tokens_per_second,
                item.id,
            ),
        )

    def claim_next(self, run_id: str) -> Item | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM items WHERE run_id=? AND status='pending' ORDER BY position LIMIT 1",
                (run_id,),
            ).fetchone()
            if row is None:
                return None
            updated = self._conn.execute(
                "UPDATE items SET status='running' WHERE id=? AND status='pending'",
                (row["id"],),
            )
            self._conn.commit()
            if updated.rowcount != 1:
                return None
            return self._item_by_id(row["id"])

    def get_run(self, run_id: str) -> Run | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                return None
            items = [
                self._item_from_row(item)
                for item in self._conn.execute("SELECT * FROM items WHERE run_id=? ORDER BY position", (run_id,))
            ]
            return self._run_from_row(row, items)

    def list_runs(self) -> list[Run]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM runs ORDER BY created_at DESC").fetchall()
            runs = []
            for row in rows:
                items = [
                    self._item_from_row(item)
                    for item in self._conn.execute("SELECT * FROM items WHERE run_id=? ORDER BY position", (row["id"],))
                ]
                runs.append(self._run_from_row(row, items))
            return runs

    def get_rate_state(self, model: str) -> RateState:
        with self._lock:
            row = self._conn.execute("SELECT * FROM rate_state WHERE model=?", (model,)).fetchone()
            if row is None:
                return RateState()
            return RateState(
                last_request_at=row["last_request_at"],
                remaining_requests=row["remaining_requests"],
                remaining_tokens=row["remaining_tokens"],
                reset_tokens_seconds=row["reset_tokens_seconds"],
            )

    def save_rate_state(self, model: str, state: RateState) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO rate_state (model, last_request_at, remaining_requests, remaining_tokens, reset_tokens_seconds)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(model) DO UPDATE SET
                    last_request_at=excluded.last_request_at,
                    remaining_requests=excluded.remaining_requests,
                    remaining_tokens=excluded.remaining_tokens,
                    reset_tokens_seconds=excluded.reset_tokens_seconds
                """,
                (model, state.last_request_at, state.remaining_requests, state.remaining_tokens, state.reset_tokens_seconds),
            )
            self._conn.commit()

    def _item_by_id(self, item_id: str) -> Item:
        row = self._conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        return self._item_from_row(row)

    def _run_from_row(self, row: sqlite3.Row, items: list[Item]) -> Run:
        return Run(
            id=row["id"],
            created_at=row["created_at"],
            status=row["status"],
            models=json.loads(row["models_json"]),
            categories=json.loads(row["categories_json"]),
            question_count=row["question_count"],
            settings=json.loads(row["settings_json"]),
            error=row["error"],
            cancel_requested=bool(row["cancel_requested"]),
            items=items,
        )

    def _item_from_row(self, row: sqlite3.Row) -> Item:
        correct = row["correct"]
        return Item(
            id=row["id"],
            run_id=row["run_id"],
            position=row["position"],
            question_id=row["question_id"],
            category=row["category"],
            model=row["model"],
            question=row["question"],
            expected=row["expected"],
            matcher=row["matcher"],
            answers=json.loads(row["answers_json"]),
            status=row["status"],
            correct=None if correct is None else bool(correct),
            response=row["response"],
            error=row["error"],
            latency_ms=row["latency_ms"],
            prompt_tokens=row["prompt_tokens"],
            completion_tokens=row["completion_tokens"],
            reasoning_tokens=row["reasoning_tokens"],
            total_tokens=row["total_tokens"],
            completion_time_s=row["completion_time_s"],
            tokens_per_second=row["tokens_per_second"],
        )
