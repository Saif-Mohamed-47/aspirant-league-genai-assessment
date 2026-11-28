"""Modular document extraction pipeline separating ingestion, extraction, and validation."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from .ingestion import ingest_pdf
from .llm_extractor import ExtractionLLMError, extract_invoice_raw
from .schemas import DocumentExtractionResponse, DocumentMetadata
from .validation import validate_pdf_file
from .validator import validate_and_ground

logger = logging.getLogger(__name__)


class PipelineProcessingError(Exception):
    def __init__(self, message: str, status_code: int = 500, code: str = "EXTRACTION_FAILED"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def run_extraction_pipeline(file_path: Path, original_filename: str) -> DocumentExtractionResponse:
    t0 = time.perf_counter()

    # Step 1: Upload & container validation
    pdf_info = validate_pdf_file(file_path, original_filename)

    # Step 2: Text & layout ingestion (+ scanned page rendering if needed)
    doc = ingest_pdf(file_path)
    logger.info(
        "Ingested '%s' | pages=%d | chars=%d | mode=%s",
        original_filename,
        doc.page_count,
        doc.char_count,
        doc.extraction_mode,
    )

    # Step 3: LLM structured extraction
    try:
        raw_json, provider = extract_invoice_raw(doc)
    except ExtractionLLMError as exc:
        logger.error("LLM extraction failed for '%s': %s", original_filename, exc)
        raise PipelineProcessingError(str(exc), status_code=502, code="LLM_PROVIDER_ERROR") from exc

    # Step 4: Pydantic validation, grounding check, and arithmetic check
    try:
        invoice_data, val_summary, warnings = validate_and_ground(raw_json, doc)
    except ValueError as exc:
        logger.error("Validation failed for '%s': %s", original_filename, exc)
        raise PipelineProcessingError(str(exc), status_code=422, code="SCHEMA_VALIDATION_FAILED") from exc

    elapsed = round(time.perf_counter() - t0, 3)
    meta = DocumentMetadata(
        filename=original_filename,
        size_bytes=pdf_info.size_bytes,
        page_count=doc.page_count,
        extraction_mode=doc.extraction_mode,
        ocr_triggered=doc.ocr_triggered,
        extracted_char_count=doc.char_count,
    )

    return DocumentExtractionResponse(
        document=meta,
        data=invoice_data,
        validation=val_summary,
        llm_provider_used=provider,
        processing_time_sec=elapsed,
        warnings=warnings,
    )
