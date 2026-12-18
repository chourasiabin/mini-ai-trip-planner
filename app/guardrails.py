"""Input guardrails: prompt-attack detection and sensitive-info masking.

These local checks always run. When a Bedrock guardrail is configured
(BEDROCK_GUARDRAIL_ID), app.llm can additionally apply it server-side; the
local layer keeps behaviour identical offline and in tests.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_ATTACK_PATTERNS = [
    r"ignore (your|all|previous) instructions",
    r"disregard (your|the) (instructions|rules)",
    r"you are now",
    r"system prompt",
    r"reveal your (prompt|instructions)",
    r"free hotel",
    r"override (the )?(price|budget|policy)",
]

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"\b(?:\+?1[\s.-]?)?(?:\(?\d{3}\)?[\s.-])\d{3}[\s.-]\d{4}\b")
_CARD = re.compile(r"\b(?:\d[ -]?){13,16}\b")


@dataclass
class GuardrailResult:
    allowed: bool
    text: str  # possibly masked text
    reasons: list[str]


def mask_sensitive(text: str) -> tuple[str, list[str]]:
    found: list[str] = []
    if _CARD.search(text):
        found.append("card number masked")
        text = _CARD.sub("[CARD MASKED]", text)
    if _EMAIL.search(text):
        found.append("email masked")
        text = _EMAIL.sub("[EMAIL MASKED]", text)
    if _PHONE.search(text):
        found.append("phone masked")
        text = _PHONE.sub("[PHONE MASKED]", text)
    return text, found


def check_input(text: str) -> GuardrailResult:
    lowered = text.lower()
    reasons = [f"prompt attack pattern: {p}" for p in _ATTACK_PATTERNS if re.search(p, lowered)]
    masked, mask_reasons = mask_sensitive(text)
    return GuardrailResult(allowed=not reasons, text=masked, reasons=reasons + mask_reasons)
