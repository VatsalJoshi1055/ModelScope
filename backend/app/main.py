"""HTTP API. Reads are public. Live runs and other writes require the admin token."""

import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.benchmark import BenchmarkService
from app.catalog import FREE_TEXT_MODELS, MODEL_IDS
from app.config import admin_token, database_path, storage_name
from app.question_bank import CATEGORIES, category_ids
from app.rag.routes import register_rag
from app.serialize import LATENCY_NOTE, run_json
from app.sqlite_store import SqliteStore


class CreateRunRequest(BaseModel):
    models: list[str] = Field(min_length=1)
    categories: list[str] = Field(min_length=1)
    question_count: int = Field(ge=1, le=10)

    @field_validator("models")
    @classmethod
    def known_models(cls, value: list[str]) -> list[str]:
        if any(model not in MODEL_IDS for model in value):
            raise ValueError("Only verified Groq free-tier text models are allowed.")
        if len(set(value)) != len(value):
            raise ValueError("Duplicate models are not allowed.")
        return value

    @field_validator("categories")
    @classmethod
    def known_categories(cls, value: list[str]) -> list[str]:
        known = set(category_ids())
        if any(category not in known for category in value):
            raise ValueError("Unknown category.")
        if len(set(value)) != len(value):
            raise ValueError("Duplicate categories are not allowed.")
        return value


def require_admin(x_admin_token: str = Header(default="")) -> None:
    expected = admin_token()
    if not expected:
        raise HTTPException(status_code=503, detail="Administrator authorization is not configured.")
    provided = x_admin_token or ""
    if len(provided) != len(expected) or not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Administrator authorization is required.")


def build_store():
    if storage_name() == "dynamodb":
        from app.dynamodb_store import DynamoDbStore

        return DynamoDbStore.from_env()
    return SqliteStore(database_path())


def create_app(store=None, groq=None, rag=None) -> FastAPI:
    app = FastAPI(title="ModelScope", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Admin-Token"],
    )
    if groq is None:
        from app.groq_client import GroqClient

        groq = GroqClient()
    app.state.service = BenchmarkService(store or build_store(), groq)
    register_rag(app, groq, app.state.service.store, require_admin, rag)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        messages = []
        for error in exc.errors():
            location = " ".join(str(part) for part in error["loc"] if part != "body")
            messages.append(f"{location}: {error['msg']}" if location else error["msg"])
        return JSONResponse(status_code=422, content={"detail": "; ".join(messages)})

    @app.get("/api/health")
    def health():
        return {"status": "ok", "storage": storage_name()}

    @app.get("/api/models")
    def models():
        return {"models": FREE_TEXT_MODELS, "latency_note": LATENCY_NOTE}

    @app.get("/api/categories")
    def categories():
        return {
            "categories": [
                {"id": category_id, "label": label, "question_count": 10}
                for category_id, label in CATEGORIES
            ]
        }

    @app.get("/api/stats")
    def stats():
        runs = app.state.service.store.list_runs()
        items = [item for run in runs for item in run.items]
        from app.metrics import summarize_models

        return {
            "run_count": len(runs),
            "scored_count": sum(item.status == "completed" for item in items),
            "failed_count": sum(item.status == "failed" for item in items),
            "skipped_count": sum(item.status == "skipped" for item in items),
            "models": summarize_models(items),
            "recent_runs": [run_json(run, include_items=False) for run in runs[:8]],
            "latency_note": LATENCY_NOTE,
        }

    @app.get("/api/benchmarks")
    def list_benchmarks(status: str | None = None, model: str | None = None, category: str | None = None):
        runs = app.state.service.store.list_runs()
        if status:
            runs = [run for run in runs if run.status == status]
        if model:
            runs = [run for run in runs if model in run.models]
        if category:
            runs = [run for run in runs if category in run.categories]
        return {"runs": [run_json(run, include_items=False) for run in runs]}

    @app.get("/api/benchmarks/{run_id}")
    def get_benchmark(run_id: str):
        run = app.state.service.store.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Benchmark run not found.")
        return run_json(run)

    @app.post("/api/benchmarks", dependencies=[Depends(require_admin)])
    def create_benchmark(body: CreateRunRequest):
        run = app.state.service.create_run(body.models, body.categories, body.question_count)
        return run_json(run)

    @app.post("/api/benchmarks/{run_id}/step", dependencies=[Depends(require_admin)])
    def step_benchmark(run_id: str):
        result = app.state.service.step(run_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Benchmark run not found.")
        return {
            "run": run_json(result["run"]),
            "throttled": result["throttled"],
            "retry_after_ms": result["retry_after_ms"],
        }

    @app.post("/api/benchmarks/{run_id}/cancel", dependencies=[Depends(require_admin)])
    def cancel_benchmark(run_id: str):
        run = app.state.service.cancel(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Benchmark run not found.")
        return run_json(run)

    return app


app = create_app()
