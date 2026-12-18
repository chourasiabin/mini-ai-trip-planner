"""Optional LLM access (Amazon Bedrock) with an offline extractive fallback.

The planner's routing, validation, and money math are deterministic code.
An LLM is only an optional enhancement for phrasing answers. When Bedrock is
not configured (the default), ``generate`` returns None and callers use the
extractive, citation-first path in app/qa.py, so everything runs offline
with no keys. Guardrails (app/guardrails.py) run before any model call; a
configured BEDROCK_GUARDRAIL_ID is passed through to Bedrock as well.
"""
from __future__ import annotations

from app.config import settings
from app.guardrails import check_input


def bedrock_available() -> bool:
    if not settings.bedrock_configured:
        return False
    try:
        import boto3  # noqa: F401
    except ImportError:
        return False
    return True


def generate(prompt: str, max_tokens: int = 512) -> str | None:
    """Return model text, or None when Bedrock is not configured/available."""
    guard = check_input(prompt)
    if not guard.allowed:
        return "I can't help with that request."
    if not bedrock_available():
        return None
    import boto3

    client = boto3.client("bedrock-runtime", region_name=settings.aws_region)
    kwargs: dict = {
        "modelId": settings.bedrock_model_id,
        "messages": [{"role": "user", "content": [{"text": guard.text}]}],
        "inferenceConfig": {"maxTokens": max_tokens, "temperature": 0.2},
    }
    if settings.bedrock_guardrail_id:
        kwargs["guardrailConfig"] = {
            "guardrailIdentifier": settings.bedrock_guardrail_id,
            "guardrailVersion": "DRAFT",
            "trace": "enabled",
        }
    response = client.converse(**kwargs)
    parts = response["output"]["message"]["content"]
    return "".join(part.get("text", "") for part in parts).strip() or None
