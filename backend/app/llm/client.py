"""Minimal OpenAI-compatible chat client.

Only a JSON response is ever requested. The client is deliberately small so a
reviewer can audit every network call the system makes.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass

import httpx

from ..config import get_settings


class LLMUnavailable(RuntimeError):
    pass


@dataclass
class ChatCompletion:
    ok: bool
    data: dict | None
    raw_content: str | None
    error: str | None
    model: str
    latency_ms: int


def _chat_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _parse_json_content(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Response did not contain a JSON object")
    parsed = json.loads(text[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Response JSON was not an object")
    return parsed


def chat_json(system_prompt: str, user_prompt: str, *, max_tokens: int = 800) -> ChatCompletion:
    settings = get_settings()
    if not settings.llm_enabled:
        raise LLMUnavailable("LLM is disabled")
    if settings.llm_requires_api_key and not settings.llm_api_key:
        raise LLMUnavailable("LLM API key is not configured")
    if not settings.llm_model:
        raise LLMUnavailable("LLM model is not configured")

    headers = {"Content-Type": "application/json"}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"

    body = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": settings.llm_temperature,
        "max_tokens": max_tokens,
    }
    if settings.llm_json_mode:
        body["response_format"] = {"type": "json_object"}

    last_error: str | None = None
    started = time.perf_counter()

    for _attempt in range(max(0, settings.llm_max_retries) + 1):
        try:
            with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
                response = client.post(_chat_url(settings.llm_base_url), headers=headers, json=body)
            latency_ms = int((time.perf_counter() - started) * 1000)
            if response.status_code >= 400:
                last_error = f"HTTP {response.status_code}: {response.text[:300]}"
                continue
            payload = response.json()
            content = (payload.get("choices") or [{}])[0].get("message", {}).get("content")
            if not content:
                last_error = "LLM response contained no message content"
                continue
            return ChatCompletion(
                ok=True,
                data=_parse_json_content(content),
                raw_content=content,
                error=None,
                model=payload.get("model") or settings.llm_model,
                latency_ms=latency_ms,
            )
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            last_error = f"{type(exc).__name__}: {str(exc)[:300]}"

    return ChatCompletion(
        ok=False,
        data=None,
        raw_content=None,
        error=last_error or "LLM call failed",
        model=settings.llm_model,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
