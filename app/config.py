"""Configuration read from environment variables.

Everything has an offline-safe default: no API keys are required to run the
planner, the evals, or the tests. Optional cloud settings (Bedrock, Pinecone,
LangSmith) only take effect when explicitly configured.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """Tiny .env loader (no extra dependency). Real env vars win."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    docs_dir: Path = ROOT / "data" / "docs"
    golden_set: Path = ROOT / "data" / "golden_set.jsonl"
    answer_golden_set: Path = ROOT / "data" / "answer_golden.jsonl"

    hybrid_alpha: float = float(os.getenv("HYBRID_ALPHA", "0.5"))
    candidates_before_rerank: int = int(os.getenv("CANDIDATES_BEFORE_RERANK", "20"))

    mock_error_rate: float = float(os.getenv("MOCK_ERROR_RATE", "0.1"))
    mock_slow_rate: float = float(os.getenv("MOCK_SLOW_RATE", "0.05"))
    mock_slow_seconds: float = float(os.getenv("MOCK_SLOW_SECONDS", "0.6"))
    reliability_on: bool = _bool("RELIABILITY_ON", True)
    supplier_base_url: str = os.getenv("SUPPLIER_BASE_URL", "")

    # Optional general-knowledge LLM (disabled when blank). Travel/policy
    # questions always answer from the docs with citations; only questions
    # the docs cannot answer fall back to this model, clearly labelled.
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    # Optional cloud integrations (disabled when blank)
    aws_region: str = os.getenv("AWS_REGION", "")
    bedrock_model_id: str = os.getenv("BEDROCK_MODEL_ID", "")
    bedrock_guardrail_id: str = os.getenv("BEDROCK_GUARDRAIL_ID", "")
    pinecone_api_key: str = os.getenv("PINECONE_API_KEY", "")
    pinecone_index_name: str = os.getenv("PINECONE_INDEX_NAME", "trip-planner-practice")
    langsmith_tracing: bool = _bool("LANGSMITH_TRACING", False)
    langsmith_api_key: str = os.getenv("LANGSMITH_API_KEY", "")

    @property
    def general_llm_configured(self) -> bool:
        return bool(self.gemini_api_key or self.groq_api_key
                    or self.bedrock_configured)

    @property
    def bedrock_configured(self) -> bool:
        return bool(self.bedrock_model_id and self.aws_region)

    @property
    def pinecone_configured(self) -> bool:
        return bool(self.pinecone_api_key)


settings = Settings()
