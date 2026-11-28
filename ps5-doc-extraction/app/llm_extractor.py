"""LLM structured invoice extractor supporting Gemini (text + multimodal OCR) and Ollama fallback."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Dict, List, Tuple

import httpx

from .config import settings
from .ingestion import IngestedDocument

logger = logging.getLogger(__name__)


class ExtractionLLMError(Exception):
    pass


EXTRACTION_SYSTEM_PROMPT = """You are a strict, evidence-grounded Document Understanding & Data Extraction engine.
Your job is to extract structured invoice fields into JSON WITHOUT EVER INVENTING OR GUESSING VALUES.

Rules:
1. For EVERY top-level scalar field, return an object with:
   - "value": extracted value (string or float as specified) or null if not clearly present.
   - "status": one of ["extracted", "missing", "ambiguous", "not_found"]
     * "extracted": value is explicitly stated in the document.
     * "missing": the label/placeholder exists (e.g., "Due Date: ____" or "Tax: TBD" or blank column), but the value itself is blank.
     * "ambiguous": multiple conflicting values appear (e.g., two different totals or unclear currency/date format) or OCR text is unreadable.
     * "not_found": the field does not appear anywhere in the document.
   - "confidence": float 0.0 to 1.0.
   - "source_quote": exact short substring copied verbatim from the document (or null if not_found/missing).
   - "warning": short explanation if status is missing/ambiguous or formatting is unusual, else null.
2. NEVER calculate or extrapolate missing subtotal/tax/total values on your own. If a field is not written, mark it "not_found" or "missing" with value=null.
3. Dates should be normalized to YYYY-MM-DD when unambiguous; if ambiguous (e.g., 03/04/2026 without format clue), keep raw value and mark status "ambiguous" with a warning.
4. Numeric amounts (subtotal, tax_amount, total_amount) must be plain floats (no currency symbols).
5. Return ONLY valid JSON matching this exact structure:
{
  "vendor_name": {"value": "string|null", "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "invoice_number": {"value": "string|null", "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "invoice_date": {"value": "string|null", "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "due_date": {"value": "string|null", "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "currency": {"value": "string|null", "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "subtotal": {"value": 0.0, "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "tax_amount": {"value": 0.0, "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "total_amount": {"value": 0.0, "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "customer_name": {"value": "string|null", "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "payment_terms": {"value": "string|null", "status": "...", "confidence": 0.0, "source_quote": "string|null", "warning": "string|null"},
  "line_items": [{"description": "string", "quantity": 1.0, "unit_price": 0.0, "line_total": 0.0}]
}"""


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


def _call_gemini(doc: IngestedDocument) -> str:
    if not settings.gemini_api_key:
        raise ExtractionLLMError("GEMINI_API_KEY is not configured.")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    )

    parts: List[Dict[str, Any]] = [
        {
            "text": (
                f"Extraction mode: {doc.extraction_mode}\n"
                f"Document text:\n{doc.extracted_text}"
            )
        }
    ]
    for img_b64 in doc.page_images_b64:
        parts.append({"inlineData": {"mimeType": "image/png", "data": img_b64}})

    payload = {
        "systemInstruction": {"parts": [{"text": EXTRACTION_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }

    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
                resp = client.post(url, json=payload)
            if resp.status_code in {429, 500, 502, 503, 504}:
                last_err = ExtractionLLMError(f"Gemini transient HTTP {resp.status_code}: {resp.text[:200]}")
                time.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            data = resp.json()
            cands = data.get("candidates") or []
            if not cands:
                raise ExtractionLLMError(f"Empty Gemini candidates: {data}")
            out_parts = cands[0].get("content", {}).get("parts") or []
            return "".join(p.get("text", "") for p in out_parts)
        except httpx.TimeoutException as exc:
            last_err = ExtractionLLMError(f"Gemini timeout: {exc}")
            time.sleep(1.0 * (attempt + 1))
        except httpx.HTTPError as exc:
            raise ExtractionLLMError(f"Gemini HTTP error: {exc}") from exc

    raise last_err or ExtractionLLMError("Gemini failed after retries.")


def _call_ollama_fallback(doc: IngestedDocument) -> str:
    url = f"{settings.openai_compat_base_url.rstrip('/')}/chat/completions"
    user_text = (
        f"Extraction mode: {doc.extraction_mode}\n"
        "Output strict JSON only.\n"
        f"Document text:\n{doc.extracted_text}"
    )
    payload = {
        "model": settings.openai_compat_model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ],
    }
    headers = {"Authorization": f"Bearer {settings.openai_compat_api_key}"}
    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]
    except Exception as exc:
        raise ExtractionLLMError(f"Ollama fallback failed: {exc}") from exc


def extract_invoice_raw(doc: IngestedDocument) -> Tuple[Dict[str, Any], str]:
    """Run LLM extraction with deterministic temperature=0 and provider fallback."""
    errors: List[str] = []
    if settings.gemini_api_key:
        try:
            raw = _call_gemini(doc)
            return json.loads(_strip_json_fences(raw)), f"gemini:{settings.gemini_model}"
        except Exception as exc:
            logger.warning("Gemini extraction failed: %s", exc)
            errors.append(str(exc))

    if settings.enable_ollama_fallback:
        try:
            raw = _call_ollama_fallback(doc)
            return json.loads(_strip_json_fences(raw)), f"ollama:{settings.openai_compat_model}"
        except Exception as exc:
            errors.append(str(exc))

    raise ExtractionLLMError("All extraction providers failed: " + " | ".join(errors))
