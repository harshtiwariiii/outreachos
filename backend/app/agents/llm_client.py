import json
from typing import Dict, Any

import requests

from ..core.config import settings


def call_llm_json(system_prompt: str, user_prompt: str) -> Dict[str, Any]:
    """Call local Ollama model and parse JSON response."""
    prompt = f"{system_prompt}\nRespond in valid JSON ONLY.\nUSER:\n{user_prompt}"

    payload = {
        "model": settings.ollama_model,
        "prompt": prompt,
        "stream": False,
    }

    resp = requests.post("http://localhost:11434/api/generate", json=payload)
    resp.raise_for_status()
    txt = resp.json().get("response", "{}")

    # Try direct JSON
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        # Try to extract first {...}
        start = txt.find("{")
        end = txt.rfind("}") + 1
        if start != -1 and end != -1:
            snippet = txt[start:end]
            return json.loads(snippet)
        raise
