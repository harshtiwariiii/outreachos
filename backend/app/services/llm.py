"""Model client with two providers:

* ``ollama`` – a local Ollama server (private, free, needs a machine that can run it)
* ``anthropic`` – the hosted Claude API (works on free hosting, which has no GPU)

All agents go through `chat_json`, which asks the model for JSON (constrained by a
JSON schema when one is given) and raises a typed error instead of crashing the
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
    """The AI is disabled, unreachable, not configured, or the model is missing."""


PROVIDERS = ("ollama", "anthropic")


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
    if settings.provider == "anthropic":
        return _anthropic_chat_json(system, user, schema)
    if settings.provider != "ollama":
        raise LLMUnavailable(f"Unknown LLM_PROVIDER '{settings.llm_provider}' (use ollama or anthropic)")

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
    if settings.provider != "ollama":
        # The Claude API has no embeddings endpoint; retrieval uses keyword matching.
        raise LLMUnavailable("Embeddings need Ollama – using keyword retrieval")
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
    """Cheap health probe used by the UI status badge (no paid calls)."""
    if settings.provider == "anthropic":
        return _anthropic_status()
    info: dict[str, Any] = {
        "provider": "ollama",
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


# ---------------------------------------------------------------- Claude API
# Structured outputs accept a subset of JSON Schema; numeric and length limits are
# enforced in our own normalisation code instead.
_UNSUPPORTED_SCHEMA_KEYS = {
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
    "minLength", "maxLength", "minItems", "maxItems", "uniqueItems", "pattern", "format",
}

_anthropic_client_instance = None


def strict_schema(schema: Any) -> Any:
    """Make a schema valid for Claude structured outputs: every object closes
    with additionalProperties=false and lists all of its properties as required."""
    if isinstance(schema, list):
        return [strict_schema(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key in _UNSUPPORTED_SCHEMA_KEYS:
            continue
        if key == "properties" and isinstance(value, dict):
            # keys here are property names, not schema keywords
            out[key] = {name: strict_schema(sub) for name, sub in value.items()}
        else:
            out[key] = strict_schema(value)
    if out.get("type") == "object":
        out.setdefault("properties", {})
        out["required"] = list(out["properties"])
        out["additionalProperties"] = False
    return out


def _anthropic_client():
    global _anthropic_client_instance
    if _anthropic_client_instance is None:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - dependency is in requirements.txt
            raise LLMUnavailable("The 'anthropic' package is not installed") from exc
        kwargs: dict[str, Any] = {"timeout": settings.llm_timeout_seconds, "max_retries": 2}
        if settings.anthropic_api_key:
            kwargs["api_key"] = settings.anthropic_api_key
        try:
            _anthropic_client_instance = anthropic.Anthropic(**kwargs)
        except Exception as exc:  # missing credentials surface here in some SDK versions
            raise LLMUnavailable(f"Claude API is not configured: {exc}") from exc
    return _anthropic_client_instance


def _anthropic_key_configured() -> bool:
    import os

    return bool(settings.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY")
                or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _anthropic_chat_json(system: str, user: str, schema: dict[str, Any] | None) -> dict[str, Any]:
    import anthropic

    if not _anthropic_key_configured():
        # Without credentials the SDK raises a TypeError at request time; fall
        # back to rules before ever building a request.
        raise LLMUnavailable("Set ANTHROPIC_API_KEY to enable Claude")
    client = _anthropic_client()
    output_config: dict[str, Any] = {"effort": settings.anthropic_effort}
    if schema:
        output_config["format"] = {"type": "json_schema", "schema": strict_schema(schema)}
    else:
        system = f"{system}\n\nRespond with a single JSON object and nothing else."
    try:
        response = client.beta.messages.create(
            model=settings.anthropic_model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config=output_config,
            # if a safety classifier declines, the API re-runs the request on a
            # suitable fallback model instead of returning a refusal
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
        raise LLMUnavailable(f"Claude API rejected the key: {exc.message}") from exc
    except anthropic.NotFoundError as exc:
        raise LLMUnavailable(f"Claude model '{settings.anthropic_model}' not found") from exc
    except anthropic.RateLimitError as exc:
        raise LLMError("Claude API rate limit reached") from exc
    except anthropic.APIStatusError as exc:
        raise LLMError(f"Claude API error {exc.status_code}: {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise LLMUnavailable(f"Cannot reach the Claude API: {exc}") from exc
    except Exception as exc:  # anything else from the SDK must not take the request down
        log.exception("Unexpected error from the Claude API client")
        raise LLMError(f"Claude API call failed: {exc.__class__.__name__}") from exc

    if response.stop_reason == "refusal":
        raise LLMError("Claude declined the request")
    if response.stop_reason == "max_tokens":
        raise LLMError("Claude response was cut off")
    text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
    return parse_json_object(text)


def _anthropic_status() -> dict[str, Any]:
    configured = _anthropic_key_configured()
    info: dict[str, Any] = {
        "provider": "anthropic",
        "enabled": settings.llm_enabled,
        "available": settings.llm_enabled and configured,
        "base_url": "https://api.anthropic.com",
        "model": settings.anthropic_model,
        "embedding_model": None,
        "model_installed": configured,
        "embedding_model_installed": False,
        "detail": None,
    }
    if not settings.llm_enabled:
        info["detail"] = "LLM disabled – running in rule-based mode"
    elif not configured:
        info["detail"] = "Set ANTHROPIC_API_KEY to enable Claude"
    return info
