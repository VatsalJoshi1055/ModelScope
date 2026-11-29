"""Public reads and administrator-only ingestion and RAG runs."""

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from app.catalog import MODEL_IDS
from app.rag.serialize import run_json
from app.rag.service import RagService


class RagCreate(BaseModel):
    models: list[str] = Field(default_factory=lambda: list(MODEL_IDS), min_length=1)

    def validated(self) -> list[str]:
        if any(model not in MODEL_IDS for model in self.models):
            raise HTTPException(status_code=422, detail="Only verified Groq free-tier text models are allowed.")
        if len(set(self.models)) != len(self.models):
            raise HTTPException(status_code=422, detail="Duplicate models are not allowed.")
        return self.models


def register_rag(app, groq, rate_store, require_admin, rag=None) -> None:
    holder = {"service": rag}

    def service() -> RagService:
        if holder["service"] is None:
            holder["service"] = RagService(groq=groq, rate_store=rate_store)
        return holder["service"]

    @app.get("/api/rag/documents")
    def rag_documents():
        return {"documents": service().list_documents()}

    @app.post("/api/rag/ingest", dependencies=[Depends(require_admin)])
    def rag_ingest():
        return service().ingest_next()

    @app.get("/api/rag/benchmarks")
    def rag_benchmarks():
        return {"runs": [run_json(run, include_items=False) for run in service().list_runs()]}

    @app.get("/api/rag/benchmarks/{run_id}")
    def rag_benchmark(run_id: str):
        run = service().get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="RAG benchmark not found.")
        return run_json(run)

    @app.post("/api/rag/benchmarks", dependencies=[Depends(require_admin)])
    def rag_create(body: RagCreate):
        run = service().create_run(body.validated())
        return run_json(run)

    @app.post("/api/rag/benchmarks/{run_id}/step", dependencies=[Depends(require_admin)])
    def rag_step(run_id: str):
        result = service().step(run_id)
        if result is None:
            raise HTTPException(status_code=404, detail="RAG benchmark not found.")
        return {
            "run": run_json(result["run"]),
            "throttled": result["throttled"],
            "retry_after_ms": result["retry_after_ms"],
            "phase": result["phase"],
        }

    @app.post("/api/rag/benchmarks/{run_id}/cancel", dependencies=[Depends(require_admin)])
    def rag_cancel(run_id: str):
        run = service().cancel(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="RAG benchmark not found.")
        return run_json(run)
