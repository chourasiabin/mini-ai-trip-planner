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


def _gemini(prompt: str) -> str | None:
    import httpx

    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{settings.gemini_model}:generateContent")
    response = httpx.post(
        url,
        headers={"x-goog-api-key": settings.gemini_api_key},
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=30.0,
    )
    response.raise_for_status()
    parts = response.json()["candidates"][0]["content"]["parts"]
    return "".join(part.get("text", "") for part in parts).strip() or None


def _groq(prompt: str) -> str | None:
    import httpx

    response = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.groq_api_key}"},
        json={"model": settings.groq_model,
              "messages": [{"role": "user", "content": prompt}],
              "temperature": 0.2},
        timeout=30.0,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"].strip() or None


def generate_general(question: str) -> str | None:
    """Answer a general-knowledge question with a configured LLM.

    Used only when the travel documents cannot answer (see app/qa.py), and
    the caller labels the answer as general knowledge, never as cited.
    Returns None when no provider is configured or every provider fails,
    so the caller can fall back to an honest refusal. Provider errors are
    swallowed deliberately: a flaky general-knowledge call must not break
    the cited travel Q&A path.
    """
    guard = check_input(question)
    if not guard.allowed:
        return "I can't help with that request."
    prompt = (
        "Answer the question concisely and accurately. If you are not sure, "
        "say so instead of guessing. Do not invent citations.\n\n"
        f"Question: {guard.text}"
    )
    providers = []
    if settings.gemini_api_key:
        providers.append(_gemini)
    if settings.groq_api_key:
        providers.append(_groq)
    for provider in providers:
        try:
            text = provider(prompt)
        except Exception:  # noqa: BLE001 - fall through to next provider/refusal
            text = None
        if text:
            return text
    if bedrock_available():
        return generate(prompt)
    return None
