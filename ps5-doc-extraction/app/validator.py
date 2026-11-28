"""Deterministic Pydantic validation, quote grounding verification, and arithmetic cross-checks."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from pydantic import ValidationError

from .ingestion import IngestedDocument
from .schemas import ExtractionField, FieldStatus, InvoiceExtraction, ValidationSummary

SCALAR_FIELDS = [
    "vendor_name",
    "invoice_number",
    "invoice_date",
    "due_date",
    "currency",
    "subtotal",
    "tax_amount",
    "total_amount",
    "customer_name",
    "payment_terms",
]


def _normalize_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def _coerce_raw_fields(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize minor LLM shape variations before strict Pydantic validation."""
    coerced = dict(raw)
    for fname in SCALAR_FIELDS:
        val = coerced.get(fname)
        if not isinstance(val, dict):
            coerced[fname] = {
                "value": val,
                "status": FieldStatus.EXTRACTED.value if val not in (None, "") else FieldStatus.NOT_FOUND.value,
                "confidence": 0.7 if val not in (None, "") else 0.9,
                "source_quote": None,
                "warning": None,
            }
        else:
            st = str(val.get("status") or FieldStatus.NOT_FOUND.value).lower()
            if st not in {s.value for s in FieldStatus}:
                st = FieldStatus.AMBIGUOUS.value
            val["status"] = st
            if st in {FieldStatus.MISSING.value, FieldStatus.NOT_FOUND.value}:
                val["value"] = None
            coerced[fname] = val
    if not isinstance(coerced.get("line_items"), list):
        coerced["line_items"] = []
    return coerced


def validate_and_ground(
    raw_dict: Dict[str, Any],
    doc: IngestedDocument,
) -> Tuple[InvoiceExtraction, ValidationSummary, List[str]]:
    """Validate schema with Pydantic, check quote grounding against source text, and verify arithmetic."""
    coerced = _coerce_raw_fields(raw_dict)
    warnings: List[str] = []

    try:
        invoice = InvoiceExtraction.model_validate(coerced)
    except ValidationError as exc:
        raise ValueError(f"Extracted payload failed Pydantic schema validation: {exc}") from exc

    norm_doc_text = _normalize_for_match(doc.extracted_text)
    ungrounded_warnings: List[str] = []
    missing_or_nf: List[str] = []
    ambiguous: List[str] = []
    grounded_count = 0
    confidences: List[float] = []

    for fname in SCALAR_FIELDS:
        field: ExtractionField = getattr(invoice, fname)
        confidences.append(field.confidence)

        if field.status in {FieldStatus.MISSING, FieldStatus.NOT_FOUND}:
            missing_or_nf.append(fname)
            continue
        if field.status == FieldStatus.AMBIGUOUS:
            ambiguous.append(fname)

        # Grounding verification on native text documents
        if not doc.ocr_triggered and field.value is not None:
            quote_norm = _normalize_for_match(field.source_quote or "")
            val_norm = _normalize_for_match(str(field.value))
            quote_ok = bool(quote_norm and quote_norm in norm_doc_text)
            val_ok = bool(val_norm and val_norm in norm_doc_text)

            if quote_ok or val_ok:
                grounded_count += 1
            elif fname in {"invoice_date", "due_date"} and field.source_quote and _normalize_for_match(field.source_quote) in norm_doc_text:
                grounded_count += 1
            else:
                msg = f"Field '{fname}' value '{field.value}' could not be directly matched in extracted document text."
                ungrounded_warnings.append(msg)
                field.confidence = min(field.confidence, 0.5)
                if not field.warning:
                    field.warning = msg
        elif doc.ocr_triggered and field.value is not None:
            # Scanned PDFs rely on visual OCR; count if source_quote was supplied
            if field.source_quote:
                grounded_count += 1

    # Arithmetic cross-field verification
    arithmetic_ok = None
    sub = invoice.subtotal.value
    tax = invoice.tax_amount.value
    tot = invoice.total_amount.value
    if (
        invoice.subtotal.status == FieldStatus.EXTRACTED
        and invoice.tax_amount.status == FieldStatus.EXTRACTED
        and invoice.total_amount.status == FieldStatus.EXTRACTED
        and sub is not None and tax is not None and tot is not None
    ):
        expected = round(sub + tax, 2)
        arithmetic_ok = abs(expected - round(tot, 2)) <= 0.05
        if not arithmetic_ok:
            msg = f"Arithmetic mismatch: subtotal ({sub}) + tax ({tax}) = {expected}, but total_amount is {tot}."
            warnings.append(msg)
            invoice.total_amount.status = FieldStatus.AMBIGUOUS
            invoice.total_amount.warning = msg
            if "total_amount" not in ambiguous:
                ambiguous.append("total_amount")

    # Negative amount sanity guard
    for num_field in ("subtotal", "tax_amount", "total_amount"):
        fobj: ExtractionField = getattr(invoice, num_field)
        if fobj.value is not None and fobj.value < 0:
            warnings.append(f"Unexpected negative monetary value for '{num_field}': {fobj.value}.")

    if doc.ocr_triggered:
        warnings.append(
            f"Document used '{doc.extraction_mode}' because native text was sparse (<40 chars/page); verify OCR fields carefully."
        )

    overall_conf = round(sum(confidences) / max(len(confidences), 1), 3)
    summary = ValidationSummary(
        schema_valid=True,
        arithmetic_consistent=arithmetic_ok,
        grounded_fields_count=grounded_count,
        ungrounded_warnings=ungrounded_warnings,
        missing_or_not_found_fields=missing_or_nf,
        ambiguous_fields=ambiguous,
        overall_confidence=overall_conf,
    )
    return invoice, summary, warnings
