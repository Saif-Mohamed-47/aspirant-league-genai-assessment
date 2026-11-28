"""PDF text & layout extraction with automatic scanned/image-based PDF detection."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
from typing import List

import fitz  # PyMuPDF
import pdfplumber

from .config import settings


@dataclass
class IngestedDocument:
    extracted_text: str
    page_images_b64: List[str]
    extraction_mode: str  # "native_text" | "multimodal_ocr_fallback" | "mixed"
    ocr_triggered: bool
    page_count: int
    char_count: int


def ingest_pdf(file_path: Path) -> IngestedDocument:
    """Extract text via pdfplumber + PyMuPDF; render PNG pages if document appears scanned."""
    page_texts: List[str] = []
    scanned_page_indices: List[int] = []

    with pdfplumber.open(file_path) as plumber_doc, fitz.open(file_path) as mupdf_doc:
        page_count = len(mupdf_doc)
        for idx in range(page_count):
            # Combine pdfplumber layout text + table rows, fallback to PyMuPDF blocks
            p_text = (plumber_doc.pages[idx].extract_text(layout=True) or "").strip()
            if len(p_text) < settings.min_text_chars_per_page:
                alt_text = (mupdf_doc[idx].get_text("text") or "").strip()
                if len(alt_text) > len(p_text):
                    p_text = alt_text

            if len(p_text) < settings.min_text_chars_per_page:
                scanned_page_indices.append(idx)

            page_texts.append(f"--- Page {idx + 1} ---\n{p_text}")

        page_images_b64: List[str] = []
        if scanned_page_indices:
            for idx in scanned_page_indices:
                pix = mupdf_doc[idx].get_pixmap(dpi=180)
                img_bytes = pix.tobytes("png")
                page_images_b64.append(base64.b64encode(img_bytes).decode("ascii"))

    full_text = "\n\n".join(page_texts).strip()
    total_chars = sum(len(t.replace("--- Page", "").strip()) for t in page_texts)

    if not scanned_page_indices:
        mode = "native_text"
    elif len(scanned_page_indices) == page_count:
        mode = "multimodal_ocr_fallback"
    else:
        mode = "mixed"

    return IngestedDocument(
        extracted_text=full_text,
        page_images_b64=page_images_b64,
        extraction_mode=mode,
        ocr_triggered=bool(scanned_page_indices),
        page_count=page_count,
        char_count=total_chars,
    )
