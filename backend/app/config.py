"""Runtime settings. Secrets are read from the environment and never logged."""

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
load_dotenv(PROJECT_ROOT / ".env")

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
USER_AGENT = "ModelScope/1.0"
MIN_REQUEST_INTERVAL_SECONDS = 2.2
MAX_RETRY_WAIT_SECONDS = 15
REQUEST_TIMEOUT_SECONDS = 20
MIN_REMAINING_TOKENS = 200
MAX_OUTPUT_TOKENS = 64
TEMPERATURE = 0
REASONING_EFFORT = "low"
SYSTEM_PROMPT = "Reply with only the final answer. Do not explain."


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def database_path() -> Path:
    override = env("MODELSCOPE_DB")
    if override:
        return Path(override)
    return BACKEND_ROOT / "data" / "modelscope.sqlite"


def storage_name() -> str:
    return env("MODELSCOPE_STORAGE", "sqlite").lower()


def admin_token() -> str:
    return env("MODELSCOPE_ADMIN_TOKEN")


def groq_api_key() -> str:
    return env("GROQ_API_KEY")


def dynamodb_table_name() -> str:
    return env("MODELSCOPE_TABLE", "modelscope-results")


def knowledge_bucket() -> str:
    return env("MODELSCOPE_KNOWLEDGE_BUCKET")


def collection_name() -> str:
    return env("MODELSCOPE_COLLECTION", "modelscope-rag")


def vector_index_name() -> str:
    return env("MODELSCOPE_INDEX", "modelscope-chunks")
