from typing import Dict, Any

from .llm_client import call_llm_json


def run_outreach(context: Dict[str, Any]) -> Dict[str, Any]:
    """Outreach Agent generates subject + body from simple context.

    context example:
    {{
        "name": "John",
        "company": "Acme",
        "pain": "SDRs waste time on manual research"
    }}
    """
    system = "You are an SDR writing concise, personalized outbound emails."
    user = f"""Using this context:

{context}

Write a short, specific email that:
- references the pain,
- explains how an AI-powered outbound/intent platform could help,
- ends with a simple CTA for a 15-minute call.

Return JSON:
{{
  "subject": "subject line",
  "body": "email body"
}}
"""
    return call_llm_json(system, user)
