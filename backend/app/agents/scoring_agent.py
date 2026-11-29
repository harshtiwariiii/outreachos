"""Scoring Agent: hybrid intent score = 50% rule-based signal score + 50% LLM
judgement. The stage is always derived from the final score so the two never
disagree."""

from __future__ import annotations

import json
import logging
from typing import Any

from ..services import llm
from . import heuristics

log = logging.getLogger(__name__)

SCORING_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "intent_score": {"type": "integer"},
        "reason": {"type": "string"},
    },
    "required": ["intent_score", "reason"],
}

SYSTEM = (
    "You are a go-to-market scoring engine for B2B SaaS. You estimate how likely an "
    "account is to buy a sales-tech product in the next 90 days, from 0 (no intent) "
    "to 100 (actively buying). Be calibrated: a single weak signal is below 30."
)

LLM_WEIGHT = 0.5


def _rule_only(rule: int, signals: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "intent_score": rule,
        "rule_score": rule,
        "llm_score": None,
        "stage": heuristics.stage_for_score(rule),
        "reason": heuristics.heuristic_reason(signals, rule),
    }


def run_scoring(
    research: dict[str, Any], signals: list[dict[str, Any]], use_llm: bool = True
) -> tuple[dict[str, Any], str]:
    try:
        fit = float(research.get("icp_fit_score") or 0)
    except (TypeError, ValueError):
        fit = 0.0
    rule = heuristics.rule_score(signals, fit)
    if not use_llm:
        return _rule_only(rule, signals), "heuristic"
    user = f"""Account research:
{json.dumps(research, default=str, indent=2)}

Signals:
{json.dumps(signals, default=str, indent=2)}

Return JSON with intent_score (0-100 integer) and reason (1-2 sentences that cite the signals)."""

    try:
        raw = llm.chat_json(SYSTEM, user, schema=SCORING_SCHEMA)
        llm_score = int(round(float(raw.get("intent_score", rule))))
        llm_score = max(0, min(llm_score, 100))
        final = int(round(LLM_WEIGHT * llm_score + (1 - LLM_WEIGHT) * rule))
        reason = str(raw.get("reason") or "").strip() or heuristics.heuristic_reason(signals, final)
        return (
            {
                "intent_score": final,
                "rule_score": rule,
                "llm_score": llm_score,
                "stage": heuristics.stage_for_score(final),
                "reason": reason,
            },
            "llm",
        )
    except (llm.LLMError, TypeError, ValueError) as exc:
        log.warning("Scoring agent falling back to rules: %s", exc)
        return _rule_only(rule, signals), "heuristic"
