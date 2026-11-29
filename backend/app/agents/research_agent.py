"""Research Agent: turns an account profile + signals (+ RAG context) into a
structured account brief."""

from __future__ import annotations

import json
import logging
from typing import Any

from ..services import llm
from . import heuristics

log = logging.getLogger(__name__)

PERSONAS = ["economic_buyer", "champion", "influencer", "user", "blocker"]

RESEARCH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "company_overview": {"type": "string"},
        "icp_fit_score": {"type": "number"},
        "key_pain_points": {"type": "array", "items": {"type": "string"}},
        "decision_makers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "persona": {"type": "string", "enum": PERSONAS},
                },
                "required": ["title", "persona"],
            },
        },
    },
    "required": ["company_overview", "icp_fit_score", "key_pain_points", "decision_makers"],
}

SYSTEM = (
    "You are a meticulous B2B account research agent supporting sales development reps. "
    "Base every statement on the provided profile, signals and context. Do not invent "
    "funding amounts, people's names or facts that are not given. Be concise."
)


def normalize_research(raw: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    """Coerce model output into the shape the API promises."""
    overview = str(raw.get("company_overview") or "").strip() or fallback["company_overview"]

    try:
        fit = float(raw.get("icp_fit_score", fallback["icp_fit_score"]))
    except (TypeError, ValueError):
        fit = fallback["icp_fit_score"]
    if fit > 1:  # models sometimes answer on a 0-10 or 0-100 scale
        fit = fit / 100 if fit > 10 else fit / 10
    fit = round(max(0.0, min(fit, 1.0)), 2)

    pains = raw.get("key_pain_points")
    if isinstance(pains, str):
        pains = [pains]
    pains = [str(p).strip() for p in (pains or []) if str(p).strip()][:5]

    makers = []
    for m in raw.get("decision_makers") or []:
        if isinstance(m, dict) and m.get("title"):
            persona = str(m.get("persona") or "influencer").lower().replace(" ", "_")
            makers.append(
                {
                    "title": str(m["title"]).strip(),
                    "persona": persona if persona in PERSONAS else "influencer",
                }
            )
    return {
        "company_overview": overview,
        "icp_fit_score": fit,
        "key_pain_points": pains or fallback["key_pain_points"],
        "decision_makers": makers[:5] or fallback["decision_makers"],
    }


def run_research(
    account_profile: dict[str, Any],
    signals: list[dict[str, Any]],
    context: list[str] | None = None,
    use_llm: bool = True,
) -> tuple[dict[str, Any], str]:
    """Returns (research, engine) where engine is 'llm' or 'heuristic'."""
    fallback = heuristics.heuristic_research(account_profile, signals)
    if not use_llm:
        return fallback, "heuristic"
    context_block = (
        "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(context))
        if context
        else "(no extra context)"
    )
    user = f"""Account profile:
{json.dumps(account_profile, default=str, indent=2)}

Recent buyer signals:
{json.dumps(signals, default=str, indent=2)}

Knowledge-base excerpts about this account:
{context_block}

Produce a JSON brief with:
- company_overview: 2-3 sentences on what they do and why now is a good time to reach out
- icp_fit_score: number from 0.0 to 1.0 for fit with a B2B sales-tech product
- key_pain_points: 3-4 short, specific pain points grounded in the signals
- decision_makers: 2-4 roles to contact, each with a persona from {PERSONAS}
"""
    try:
        raw = llm.chat_json(SYSTEM, user, schema=RESEARCH_SCHEMA)
        return normalize_research(raw, fallback), "llm"
    except llm.LLMError as exc:
        log.warning("Research agent falling back to heuristics: %s", exc)
        return fallback, "heuristic"
