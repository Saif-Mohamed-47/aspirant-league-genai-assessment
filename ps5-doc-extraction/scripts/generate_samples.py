"""Generate 12 realistic invoice test documents (varied layouts, missing/ambiguous, scanned PDF, invalid)."""

from __future__ import annotations

import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)


def _draw_standard_invoice(path: Path, inv: dict) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    w, h = letter
    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, h - 60, inv["vendor_name"])
    c.setFont("Helvetica", 11)
    c.drawString(50, h - 85, "INVOICE")
    c.drawString(380, h - 60, f"Invoice #: {inv['invoice_number']}")
    c.drawString(380, h - 78, f"Invoice Date: {inv['invoice_date']}")
    if inv.get("due_date_line") is not None:
        c.drawString(380, h - 96, inv["due_date_line"])

    c.drawString(50, h - 135, f"Bill To: {inv['customer_name']}")
    if inv.get("payment_terms_line") is not None:
        c.drawString(50, h - 153, inv["payment_terms_line"])

    y = h - 200
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Description")
    c.drawString(300, y, "Qty")
    c.drawString(370, y, "Unit Price")
    c.drawString(460, y, "Line Total")
    c.line(50, y - 5, 540, y - 5)

    c.setFont("Helvetica", 10)
    for item in inv["items"]:
        y -= 22
        c.drawString(50, y, item["description"])
        c.drawString(300, y, str(item["qty"]))
        c.drawString(370, y, f"{inv['currency_sym']}{item['unit_price']:.2f}")
        c.drawString(460, y, f"{inv['currency_sym']}{item['line_total']:.2f}")

    y -= 40
    c.line(330, y + 18, 540, y + 18)
    c.drawString(350, y, f"Subtotal: {inv['currency']} {inv['subtotal']:.2f}")
    y -= 18
    if inv.get("tax_line") is not None:
        c.drawString(350, y, inv["tax_line"])
        y -= 18
    c.setFont("Helvetica-Bold", 11)
    c.drawString(350, y, f"Total Due: {inv['currency']} {inv['total']:.2f}")
    if inv.get("extra_note"):
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(50, y - 35, inv["extra_note"])
    c.save()


def _draw_modern_two_column_invoice(path: Path, inv: dict) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    w, h = letter
    c.setFillColorRGB(0.1, 0.22, 0.45)
    c.rect(0, h - 90, w, 90, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(45, h - 45, inv["vendor_name"])
    c.setFont("Helvetica", 10)
    c.drawString(45, h - 68, f"Ref: {inv['invoice_number']} | Issued: {inv['invoice_date']}")

    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, h - 130, "CLIENT DETAILS")
    c.drawString(330, h - 130, "BILLING SUMMARY")
    c.setFont("Helvetica", 10)
    c.drawString(45, h - 150, inv["customer_name"])
    c.drawString(45, h - 166, inv.get("payment_terms_line", "Terms: Net 30"))
    c.drawString(330, h - 150, inv.get("due_date_line", "Due: 2026-12-30"))
    c.drawString(330, h - 166, f"Currency: {inv['currency']}")

    y = h - 220
    for item in inv["items"]:
        c.drawString(45, y, f"- {item['description']} (x{item['qty']} @ {item['unit_price']:.2f})")
        c.drawRightString(545, y, f"{inv['currency']} {item['line_total']:.2f}")
        y -= 20

    y -= 25
    c.drawString(350, y, f"Net Amount: {inv['subtotal']:.2f}")
    c.drawString(350, y - 18, inv.get("tax_line", f"VAT: {inv['tax']:.2f}"))
    c.setFont("Helvetica-Bold", 12)
    c.drawString(350, y - 40, f"Grand Total: {inv['currency']} {inv['total']:.2f}")
    c.save()


def _draw_scanned_image_invoice(path: Path) -> None:
    """Create a pure image-only PDF (no selectable text) to test multimodal OCR fallback."""
    img = Image.new("RGB", (1240, 1754), color=(250, 248, 242))
    draw = ImageDraw.Draw(img)
    font_lg = ImageFont.load_default(size=36)
    font_md = ImageFont.load_default(size=24)

    lines = [
        ("SCAN-TECH LABS INC.", (80, 90), font_lg),
        ("INVOICE NO: INV-SCAN-904", (80, 160), font_md),
        ("DATE: 2026-10-18", (80, 200), font_md),
        ("DUE DATE: 2026-11-18", (80, 240), font_md),
        ("BILL TO: Delta Robotics Ltd", (80, 310), font_md),
        ("TERMS: Net 30", (80, 350), font_md),
        ("1. Edge Inference Module x2 @ 450.00 = 900.00 USD", (80, 440), font_md),
        ("SUBTOTAL: USD 900.00", (80, 540), font_md),
        ("TAX: USD 90.00", (80, 580), font_md),
        ("TOTAL: USD 990.00", (80, 625), font_lg),
    ]
    for txt, xy, fnt in lines:
        draw.text(xy, txt, fill=(25, 25, 25), font=fnt)

    img.save(path, "PDF", resolution=150.0)


def main() -> None:
    ground_truth = []

    standard_cases = [
        {
            "file": "01_clean_standard.pdf",
            "layout": "standard",
            "vendor_name": "Northstar Cloud Services",
            "invoice_number": "INV-2026-101",
            "invoice_date": "2026-11-01",
            "due_date_line": "Due Date: 2026-12-01",
            "due_date": "2026-12-01",
            "currency": "USD",
            "currency_sym": "$",
            "customer_name": "Atlas Retail Corp",
            "payment_terms_line": "Payment Terms: Net 30",
            "payment_terms": "Net 30",
            "items": [
                {"description": "Managed Kubernetes Cluster", "qty": 1, "unit_price": 1200.00, "line_total": 1200.00},
                {"description": "Object Storage 2TB", "qty": 2, "unit_price": 150.00, "line_total": 300.00},
            ],
            "subtotal": 1500.00,
            "tax": 150.00,
            "tax_line": "Tax (10%): USD 150.00",
            "total": 1650.00,
            "expected_arithmetic_ok": True,
        },
        {
            "file": "02_two_column_eur.pdf",
            "layout": "two_column",
            "vendor_name": "Berlin AI Systems GmbH",
            "invoice_number": "DE-8841",
            "invoice_date": "2026-11-05",
            "due_date_line": "Due: 2026-11-20",
            "due_date": "2026-11-20",
            "currency": "EUR",
            "currency_sym": "EUR ",
            "customer_name": "Nordic Logistics AB",
            "payment_terms_line": "Terms: Net 15",
            "payment_terms": "Net 15",
            "items": [
                {"description": "Custom RAG Tuning Sprint", "qty": 1, "unit_price": 3200.00, "line_total": 3200.00},
            ],
            "subtotal": 3200.00,
            "tax": 608.00,
            "tax_line": "VAT (19%): 608.00",
            "total": 3808.00,
            "expected_arithmetic_ok": True,
        },
        {
            "file": "03_clean_gbp.pdf",
            "layout": "standard",
            "vendor_name": "Thames Data Foundry Ltd",
            "invoice_number": "TDF-5509",
            "invoice_date": "2026-10-22",
            "due_date_line": "Due Date: 2026-11-21",
            "due_date": "2026-11-21",
            "currency": "GBP",
            "currency_sym": "GBP ",
            "customer_name": "Brightline Finance PLC",
            "payment_terms_line": "Payment Terms: Net 30",
            "payment_terms": "Net 30",
            "items": [
                {"description": "Document Pipeline Audit", "qty": 5, "unit_price": 400.00, "line_total": 2000.00},
            ],
            "subtotal": 2000.00,
            "tax": 400.00,
            "tax_line": "VAT (20%): GBP 400.00",
            "total": 2400.00,
            "expected_arithmetic_ok": True,
        },
        {
            "file": "04_missing_due_and_tax.pdf",
            "layout": "standard",
            "vendor_name": "Cairo Tech Supply",
            "invoice_number": "CTS-302",
            "invoice_date": "2026-11-10",
            "due_date_line": "Due Date: ________",
            "due_date": None,
            "currency": "EGP",
            "currency_sym": "EGP ",
            "customer_name": "Nile Health Clinic",
            "payment_terms_line": None,
            "payment_terms": None,
            "items": [
                {"description": "Speech Mic Array", "qty": 4, "unit_price": 2500.00, "line_total": 10000.00},
            ],
            "subtotal": 10000.00,
            "tax": None,
            "tax_line": "Tax: TBD",
            "total": 10000.00,
            "expected_arithmetic_ok": None,
        },
        {
            "file": "05_ambiguous_date_and_mismatch.pdf",
            "layout": "standard",
            "vendor_name": "Apex Hardware Co",
            "invoice_number": "AH-774",
            "invoice_date": "03/04/2026",
            "due_date_line": "Due Date: Upon Receipt",
            "due_date": None,
            "currency": "USD",
            "currency_sym": "$",
            "customer_name": "Horizon Studio",
            "payment_terms_line": "Payment Terms: Due on receipt",
            "payment_terms": "Due on receipt",
            "items": [
                {"description": "GPU Workstation Rental", "qty": 2, "unit_price": 500.00, "line_total": 1000.00},
            ],
            "subtotal": 1000.00,
            "tax": 100.00,
            "tax_line": "Tax: USD 100.00",
            "total": 1250.00,  # Intentional mismatch: 1000 + 100 != 1250
            "expected_arithmetic_ok": False,
        },
        {
            "file": "06_two_column_zero_tax.pdf",
            "layout": "two_column",
            "vendor_name": "Summit Consulting LLC",
            "invoice_number": "SC-9102",
            "invoice_date": "2026-11-12",
            "due_date_line": "Due: 2026-12-12",
            "due_date": "2026-12-12",
            "currency": "USD",
            "currency_sym": "$",
            "customer_name": "GreenGrid Energy",
            "payment_terms_line": "Terms: Net 30",
            "payment_terms": "Net 30",
            "items": [
                {"description": "MLOps Advisory Retainer", "qty": 1, "unit_price": 4500.00, "line_total": 4500.00},
            ],
            "subtotal": 4500.00,
            "tax": 0.00,
            "tax_line": "Tax Exempt: 0.00",
            "total": 4500.00,
            "expected_arithmetic_ok": True,
        },
        {
            "file": "07_multi_item_standard.pdf",
            "layout": "standard",
            "vendor_name": "Vertex Security Labs",
            "invoice_number": "VSL-2026-44",
            "invoice_date": "2026-09-30",
            "due_date_line": "Due Date: 2026-10-30",
            "due_date": "2026-10-30",
            "currency": "USD",
            "currency_sym": "$",
            "customer_name": "Meridian Bank",
            "payment_terms_line": "Payment Terms: Net 30",
            "payment_terms": "Net 30",
            "items": [
                {"description": "LLM Red Teaming Assessment", "qty": 1, "unit_price": 3000.00, "line_total": 3000.00},
                {"description": "Prompt Guardrail Ruleset", "qty": 3, "unit_price": 500.00, "line_total": 1500.00},
            ],
            "subtotal": 4500.00,
            "tax": 450.00,
            "tax_line": "Sales Tax (10%): USD 450.00",
            "total": 4950.00,
            "expected_arithmetic_ok": True,
        },
        {
            "file": "08_two_column_no_terms.pdf",
            "layout": "two_column",
            "vendor_name": "Solstice Creative Tech",
            "invoice_number": "SCT-118",
            "invoice_date": "2026-11-15",
            "due_date_line": "Due: 2026-12-15",
            "due_date": "2026-12-15",
            "currency": "CAD",
            "currency_sym": "CAD ",
            "customer_name": "Maple Analytics",
            "payment_terms_line": "Note: Reference invoice ID on wire transfer",
            "payment_terms": None,
            "items": [
                {"description": "ASR Benchmark Dataset", "qty": 1, "unit_price": 800.00, "line_total": 800.00},
            ],
            "subtotal": 800.00,
            "tax": 104.00,
            "tax_line": "HST (13%): 104.00",
            "total": 904.00,
            "expected_arithmetic_ok": True,
        },
        {
            "file": "09_minimal_receipt_layout.pdf",
            "layout": "standard",
            "vendor_name": "QuickHost Infrastructure",
            "invoice_number": "QH-9910",
            "invoice_date": "2026-11-20",
            "due_date_line": "Due Date: 2026-11-27",
            "due_date": "2026-11-27",
            "currency": "USD",
            "currency_sym": "$",
            "customer_name": "Aspirant Demo Team",
            "payment_terms_line": "Payment Terms: Net 7",
            "payment_terms": "Net 7",
            "items": [
                {"description": "FastAPI Container Hosting", "qty": 2, "unit_price": 75.00, "line_total": 150.00},
            ],
            "subtotal": 150.00,
            "tax": 15.00,
            "tax_line": "Tax: USD 15.00",
            "total": 165.00,
            "expected_arithmetic_ok": True,
        },
    ]

    for case in standard_cases:
        out = SAMPLES_DIR / case["file"]
        if case["layout"] == "two_column":
            _draw_modern_two_column_invoice(out, case)
        else:
            _draw_standard_invoice(out, case)
        ground_truth.append({
            "file": case["file"],
            "category": case["layout"],
            "vendor_name": case["vendor_name"],
            "invoice_number": case["invoice_number"],
            "invoice_date": case["invoice_date"],
            "due_date": case["due_date"],
            "currency": case["currency"],
            "subtotal": case["subtotal"],
            "tax_amount": case["tax"],
            "total_amount": case["total"],
            "customer_name": case["customer_name"],
            "expected_arithmetic_ok": case["expected_arithmetic_ok"],
        })

    # 10. Scanned image-only PDF
    scanned_path = SAMPLES_DIR / "10_scanned_image_invoice.pdf"
    _draw_scanned_image_invoice(scanned_path)
    ground_truth.append({
        "file": "10_scanned_image_invoice.pdf",
        "category": "scanned_image",
        "vendor_name": "SCAN-TECH LABS INC.",
        "invoice_number": "INV-SCAN-904",
        "invoice_date": "2026-10-18",
        "due_date": "2026-11-18",
        "currency": "USD",
        "subtotal": 900.00,
        "tax_amount": 90.00,
        "total_amount": 990.00,
        "customer_name": "Delta Robotics Ltd",
        "expected_arithmetic_ok": True,
    })

    # 11. Corrupted PDF
    (SAMPLES_DIR / "11_corrupted.pdf").write_bytes(b"%PDF-1.4\n%%CORRUPTED_BINARY_BODY_GARBAGE" * 10)
    # 12. Disguised non-PDF
    (SAMPLES_DIR / "12_not_a_pdf.txt").write_text("Plain text invoice disguised check", encoding="utf-8")

    gt_path = SAMPLES_DIR / "ground_truth.json"
    gt_path.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")
    print(f"Generated 12 sample files + ground_truth.json in {SAMPLES_DIR}")


if __name__ == "__main__":
    main()
