"""Outreach Agent: writes a personalised cold email grounded in the account
research, the recipient's role and the strongest buyer signal."""

from __future__ import annotations

import json
import logging
from typing import Any

from ..core.config import settings
from ..services import llm
from . import heuristics

log = logging.getLogger(__name__)

EMAIL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"subject": {"type": "string"}, "body": {"type": "string"}},
    "required": ["subject", "body"],
}

TONES = {
    "professional": "polished and respectful",
    "friendly": "warm, conversational and upbeat",
    "direct": "short, punchy and straight to the point",
}


def run_outreach(
    context: dict[str, Any], tone: str = "professional", use_llm: bool = True
) -> tuple[dict[str, str], str]:
    """Returns ({subject, body}, engine)."""
    fallback = heuristics.template_email(context, tone)
    if not use_llm:
        return fallback, "heuristic"
    system = (
        "You are a top-performing SDR who writes short, specific outbound emails. "
        f"You work for {settings.seller_company}, which is {settings.seller_value_prop}. "
        "Never invent facts, statistics or customer names. No placeholders like [Name]. "
        "Never say or imply that you tracked the prospect (website visits, content downloads, "
        "vendor research) – only reference public events such as funding, hiring or launches."
    )
    user = f"""Context about the prospect:
{json.dumps(context, default=str, indent=2)}

Write a cold email that:
- opens by referencing the most relevant signal or pain point (not a generic compliment),
- connects that pain to how {settings.seller_company} helps, in one or two sentences,
- is under 120 words, tone: {TONES.get(tone, TONES['professional'])},
- ends with a low-friction CTA for a 15-minute call,
- is signed "The {settings.seller_company} team".
{f"Extra instructions from the rep: {context['focus']}" if context.get("focus") else ""}

Return JSON with "subject" (under 8 words) and "body" (plain text with line breaks)."""

    try:
        raw = llm.chat_json(system, user, schema=EMAIL_SCHEMA, temperature=0.6)
        subject = str(raw.get("subject") or "").strip()
        body = str(raw.get("body") or "").strip()
        if not subject or not body:
            raise llm.LLMError("Empty subject or body")
        return {"subject": subject[:300], "body": body}, "llm"
    except llm.LLMError as exc:
        log.warning("Outreach agent falling back to template: %s", exc)
        return fallback, "heuristic"
