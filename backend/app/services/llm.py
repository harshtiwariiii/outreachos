"""Thin client for a local Ollama server.

All agents go through `chat_json`, which asks the model for JSON (optionally
constrained by a JSON schema) and raises a typed error instead of crashing the
request, so callers can fall back to deterministic logic.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import requests

from ..core.config import settings

log = logging.getLogger(__name__)


class LLMError(Exception):
    """The model answered, but not with something we can use."""


class LLMUnavailable(LLMError):
    """Ollama is disabled, not running, or the model is not pulled."""


def _url(path: str) -> str:
    return settings.ollama_base_url.rstrip("/") + path


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, tolerating chatter around it."""
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise LLMError("Model did not return JSON") from None
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMError(f"Model returned malformed JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise LLMError("Model returned JSON that is not an object")
    return data


def chat_json(
    system: str,
    user: str,
    schema: dict[str, Any] | None = None,
    temperature: float | None = None,
) -> dict[str, Any]:
    if not settings.llm_enabled:
        raise LLMUnavailable("LLM is disabled (LLM_ENABLED=false)")

    payload = {
        "model": settings.ollama_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "format": schema or "json",
        "options": {
            "temperature": settings.llm_temperature if temperature is None else temperature
        },
    }
    try:
        resp = requests.post(
            _url("/api/chat"), json=payload, timeout=settings.llm_timeout_seconds
        )
    except requests.RequestException as exc:
        raise LLMUnavailable(f"Cannot reach Ollama at {settings.ollama_base_url}: {exc}") from exc

    if resp.status_code == 404:
        raise LLMUnavailable(
            f"Model '{settings.ollama_model}' is not installed. "
            f"Run: ollama pull {settings.ollama_model}"
        )
    if not resp.ok:
        raise LLMError(f"Ollama error {resp.status_code}: {resp.text[:200]}")

    content = resp.json().get("message", {}).get("content", "")
    return parse_json_object(content)


def embed(texts: list[str]) -> list[list[float]]:
    """Return one embedding vector per input text."""
    if not settings.llm_enabled:
        raise LLMUnavailable("LLM is disabled (LLM_ENABLED=false)")
    if not texts:
        return []
    try:
        resp = requests.post(
            _url("/api/embed"),
            json={"model": settings.embedding_model, "input": texts},
            timeout=settings.llm_timeout_seconds,
        )
    except requests.RequestException as exc:
        raise LLMUnavailable(f"Cannot reach Ollama: {exc}") from exc
    if resp.status_code == 404:
        raise LLMUnavailable(
            f"Embedding model '{settings.embedding_model}' is not installed. "
            f"Run: ollama pull {settings.embedding_model}"
        )
    if not resp.ok:
        raise LLMError(f"Ollama embed error {resp.status_code}: {resp.text[:200]}")
    vectors = resp.json().get("embeddings") or []
    if len(vectors) != len(texts):
        raise LLMError("Embedding count does not match input count")
    return vectors


def _installed(name: str, installed: set[str]) -> bool:
    return name in installed or f"{name}:latest" in installed


def status() -> dict[str, Any]:
    """Cheap health probe used by the UI status badge."""
    info: dict[str, Any] = {
        "enabled": settings.llm_enabled,
        "available": False,
        "base_url": settings.ollama_base_url,
        "model": settings.ollama_model,
        "embedding_model": settings.embedding_model,
        "model_installed": False,
        "embedding_model_installed": False,
        "detail": None,
    }
    if not settings.llm_enabled:
        info["detail"] = "LLM disabled – running in rule-based mode"
        return info
    try:
        resp = requests.get(_url("/api/tags"), timeout=2)
        resp.raise_for_status()
    except requests.RequestException as exc:
        info["detail"] = f"Ollama not reachable: {exc.__class__.__name__}"
        return info

    names = {m.get("name", "") for m in resp.json().get("models", [])}
    info["available"] = True
    info["model_installed"] = _installed(settings.ollama_model, names)
    info["embedding_model_installed"] = _installed(settings.embedding_model, names)
    if not info["model_installed"]:
        info["detail"] = f"Run: ollama pull {settings.ollama_model}"
    return info
