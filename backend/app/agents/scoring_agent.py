from typing import Any, Dict, List

from .llm_client import call_llm_json


def run_scoring(
    research: Dict[str, Any],
    signals: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Very lightweight Scoring Agent."""
    system = "You are a GTM scoring engine for B2B SaaS."
    user = f"""You receive a research summary and a list of recent signals.

research = {research}
signals = {signals}

Return JSON:
{{
  "intent_score": 0,
  "stage": "awareness",
  "reason": "1-2 sentences explaining the score"
}}
"""
    return call_llm_json(system, user)
