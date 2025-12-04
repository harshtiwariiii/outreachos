from typing import List
import requests

from ..core.config import settings


def embed_text(text: str) -> List[float]:
    """Get embedding for text using Ollama embeddings API."""
    payload = {
        "model": settings.embedding_model,
        "prompt": text,
    }
    resp = requests.post("http://localhost:11434/api/embeddings", json=payload)
    resp.raise_for_status()
    return resp.json().get("embedding", [])
