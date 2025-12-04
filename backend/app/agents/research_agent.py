from typing import Any, Dict, List

from .llm_client import call_llm_json


def run_research(
    account_profile: Dict[str, Any],
    signals: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Very lightweight Research Agent.

    In a full implementation, you'd also pass website content & news and use RAG.
    """
    system = "You are a B2B research agent helping SDRs."
    user = f"""Given this account and signals:

account_profile = {account_profile}
signals = {signals}

Return JSON:
{{
  "company_overview": "2-3 sentences about what they do",
  "icp_fit_score": 0.0,
  "key_pain_points": ["..."],
  "decision_makers": [
    {{"title": "VP Sales", "persona": "economic_buyer"}},
    {{"title": "Head of Sales Ops", "persona": "champion"}}
  ]
}}
"""
    return call_llm_json(system, user)
