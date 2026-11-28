"""Resilient LLM client supporting Gemini REST API + optional local Ollama fallback."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Dict, Tuple

import httpx

from .config import settings

logger = logging.getLogger(__name__)


class LLMError(Exception):
    pass


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    fence = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _call_gemini(system_prompt: str, user_prompt: str) -> str:
    if not settings.gemini_api_key:
        raise LLMError("GEMINI_API_KEY is not configured.")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
                resp = client.post(url, json=payload)
            if resp.status_code in {429, 500, 502, 503, 504}:
                last_err = LLMError(f"Gemini transient HTTP {resp.status_code}: {resp.text[:200]}")
                time.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise LLMError(f"Gemini returned empty candidates: {data}")
            parts = candidates[0].get("content", {}).get("parts") or []
            return "".join(p.get("text", "") for p in parts)
        except httpx.TimeoutException as exc:
            last_err = LLMError(f"Gemini request timed out: {exc}")
            time.sleep(1.0 * (attempt + 1))
        except httpx.HTTPError as exc:
            raise LLMError(f"Gemini HTTP error: {exc}") from exc

    raise last_err or LLMError("Gemini failed after retries.")


def _call_openai_compat(system_prompt: str, user_prompt: str) -> str:
    url = f"{settings.openai_compat_base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": settings.openai_compat_model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {"Authorization": f"Bearer {settings.openai_compat_api_key}"}
    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    except Exception as exc:
        raise LLMError(f"OpenAI-compatible fallback failed: {exc}") from exc


def generate_structured_json(system_prompt: str, user_prompt: str) -> Tuple[Dict[str, Any], str]:
    """Call primary Gemini provider with retry; fallback to local Ollama if enabled."""
    errors = []

    if settings.gemini_api_key:
        try:
            raw = _call_gemini(system_prompt, user_prompt)
            return json.loads(_strip_json_fences(raw)), f"gemini:{settings.gemini_model}"
        except Exception as exc:
            logger.warning("Primary Gemini provider failed, evaluating fallback: %s", exc)
            errors.append(str(exc))

    if settings.enable_ollama_fallback:
        try:
            raw = _call_openai_compat(system_prompt, user_prompt)
            return json.loads(_strip_json_fences(raw)), f"ollama:{settings.openai_compat_model}"
        except Exception as exc:
            errors.append(str(exc))

    raise LLMError("All LLM providers failed: " + " | ".join(errors))
