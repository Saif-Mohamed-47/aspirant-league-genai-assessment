"""Automated tests for PS5 Document Understanding & Validation API."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.main import app
from app.ingestion import IngestedDocument
from app.validator import validate_and_ground

client = TestClient(app)


def _make_pdf(path: Path, lines: list[str]) -> Path:
    c = canvas.Canvas(str(path), pagesize=letter)
    y = 740
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.save()
    return path


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_reject_non_pdf_extension():
    r = client.post("/api/v1/documents/extract", files={"file": ("doc.docx", b"abc", "application/octet-stream")})
    assert r.status_code == 415
    assert r.json()["detail"]["code"] == "UNSUPPORTED_MEDIA_TYPE"


def test_reject_fake_pdf_magic_bytes():
    r = client.post("/api/v1/documents/extract", files={"file": ("fake.pdf", b"NOT_A_PDF_HEADER_1234", "application/pdf")})
    assert r.status_code == 415
    assert r.json()["detail"]["code"] == "INVALID_PDF_MAGIC"


def test_reject_corrupted_pdf():
    r = client.post(
        "/api/v1/documents/extract",
        files={"file": ("11_corrupted.pdf", b"%PDF-1.4\n%%CORRUPTED_BINARY_BODY_GARBAGE" * 10, "application/pdf")},
    )
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "CORRUPTED_PDF"


def test_reject_empty_pdf():
    r = client.post("/api/v1/documents/extract", files={"file": ("empty.pdf", b"", "application/pdf")})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "EMPTY_FILE"


def test_grounding_and_arithmetic_mismatch_detection():
    doc = IngestedDocument(
        extracted_text="Vendor: Acme Corp\nInvoice #: INV-1\nSubtotal: 100.00\nTax: 10.00\nTotal: 150.00",
        page_images_b64=[],
        extraction_mode="native_text",
        ocr_triggered=False,
        page_count=1,
        char_count=85,
    )
    raw = {
        "vendor_name": {"value": "Acme Corp", "status": "extracted", "confidence": 0.99, "source_quote": "Vendor: Acme Corp"},
        "invoice_number": {"value": "INV-1", "status": "extracted", "confidence": 0.99, "source_quote": "Invoice #: INV-1"},
        "invoice_date": {"value": None, "status": "not_found", "confidence": 0.95},
        "due_date": {"value": None, "status": "not_found", "confidence": 0.95},
        "currency": {"value": "USD", "status": "extracted", "confidence": 0.8, "source_quote": None},  # Ungrounded!
        "subtotal": {"value": 100.0, "status": "extracted", "confidence": 0.99, "source_quote": "Subtotal: 100.00"},
        "tax_amount": {"value": 10.0, "status": "extracted", "confidence": 0.99, "source_quote": "Tax: 10.00"},
        "total_amount": {"value": 150.0, "status": "extracted", "confidence": 0.99, "source_quote": "Total: 150.00"},
        "customer_name": {"value": None, "status": "not_found", "confidence": 0.95},
        "payment_terms": {"value": None, "status": "not_found", "confidence": 0.95},
        "line_items": [],
    }
    invoice, summary, warnings = validate_and_ground(raw, doc)
    assert summary.schema_valid is True
    assert summary.arithmetic_consistent is False
    assert invoice.total_amount.status.value == "ambiguous"
    assert any("currency" in w for w in summary.ungrounded_warnings)
    assert any("Arithmetic mismatch" in w for w in warnings)


def test_api_end_to_end_with_mocked_llm(tmp_path: Path):
    pdf = _make_pdf(
        tmp_path / "inv.pdf",
        ["Northstar Cloud", "Invoice #: INV-10", "Subtotal: 100.00", "Tax: 10.00", "Total: 110.00"],
    )
    mock_payload = {
        "vendor_name": {"value": "Northstar Cloud", "status": "extracted", "confidence": 0.98, "source_quote": "Northstar Cloud"},
        "invoice_number": {"value": "INV-10", "status": "extracted", "confidence": 0.98, "source_quote": "Invoice #: INV-10"},
        "invoice_date": {"value": None, "status": "not_found", "confidence": 0.95},
        "due_date": {"value": None, "status": "not_found", "confidence": 0.95},
        "currency": {"value": None, "status": "not_found", "confidence": 0.95},
        "subtotal": {"value": 100.0, "status": "extracted", "confidence": 0.98, "source_quote": "Subtotal: 100.00"},
        "tax_amount": {"value": 10.0, "status": "extracted", "confidence": 0.98, "source_quote": "Tax: 10.00"},
        "total_amount": {"value": 110.0, "status": "extracted", "confidence": 0.98, "source_quote": "Total: 110.00"},
        "customer_name": {"value": None, "status": "not_found", "confidence": 0.95},
        "payment_terms": {"value": None, "status": "not_found", "confidence": 0.95},
        "line_items": [],
    }
    with patch("app.pipeline.extract_invoice_raw", return_value=(mock_payload, "mock:test")):
        with pdf.open("rb") as f:
            r = client.post("/api/v1/documents/extract", files={"file": ("inv.pdf", f, "application/pdf")})
    assert r.status_code == 200
    body = r.json()
    assert body["validation"]["arithmetic_consistent"] is True
    assert body["data"]["vendor_name"]["value"] == "Northstar Cloud"
    assert "invoice_date" in body["validation"]["missing_or_not_found_fields"]
