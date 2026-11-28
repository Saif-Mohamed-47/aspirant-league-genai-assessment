"""Strict PDF file upload validation (extension, magic bytes, size, page count, corruption)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import fitz  # PyMuPDF

from .config import settings


class DocumentValidationError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "INVALID_DOCUMENT"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


@dataclass
class ValidatedPDFInfo:
    size_bytes: int
    page_count: int


def validate_pdf_file(file_path: Path, original_filename: str) -> ValidatedPDFInfo:
    ext = Path(original_filename).suffix.lower()
    if ext != ".pdf":
        raise DocumentValidationError(
            f"Unsupported file type '{ext or 'none'}'. Only PDF (.pdf) documents are supported.",
            415,
            "UNSUPPORTED_MEDIA_TYPE",
        )

    if not file_path.exists():
        raise DocumentValidationError("Uploaded file could not be located.", 400, "FILE_MISSING")

    size_bytes = file_path.stat().st_size
    if size_bytes == 0:
        raise DocumentValidationError("Uploaded PDF file is empty (0 bytes).", 400, "EMPTY_FILE")

    max_bytes = int(settings.max_pdf_mb * 1024 * 1024)
    if size_bytes > max_bytes:
        raise DocumentValidationError(
            f"File size ({size_bytes / (1024 * 1024):.2f} MB) exceeds maximum limit of {settings.max_pdf_mb:.0f} MB.",
            413,
            "PAYLOAD_TOO_LARGE",
        )

    with open(file_path, "rb") as f:
        header = f.read(16)
    if not header.startswith(b"%PDF-"):
        raise DocumentValidationError(
            "Invalid PDF signature (%PDF- header missing). File may be disguised or corrupted.",
            415,
            "INVALID_PDF_MAGIC",
        )

    try:
        pdf_bytes = file_path.read_bytes()
        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            page_count = len(doc)
            if page_count == 0:
                raise DocumentValidationError("PDF contains zero pages.", 422, "EMPTY_PDF")
            if page_count > settings.max_pdf_pages:
                raise DocumentValidationError(
                    f"PDF has {page_count} pages, exceeding limit of {settings.max_pdf_pages}.",
                    422,
                    "TOO_MANY_PAGES",
                )
    except DocumentValidationError:
        raise
    except Exception as exc:
        raise DocumentValidationError(f"Corrupted or unreadable PDF structure: {exc}", 422, "CORRUPTED_PDF") from exc

    return ValidatedPDFInfo(size_bytes=size_bytes, page_count=page_count)
