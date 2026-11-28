"""Evaluate PS5 extraction pipeline across 10+ PDF documents + invalid inputs and generate accuracy report."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.pipeline import run_extraction_pipeline  # noqa: E402
from app.validation import DocumentValidationError  # noqa: E402

SAMPLES_DIR = ROOT / "samples"
REPORTS_DIR = ROOT / "reports"
REPORTS_DIR.mkdir(exist_ok=True)

EVAL_FIELDS = [
    "vendor_name",
    "invoice_number",
    "invoice_date",
    "due_date",
    "currency",
    "subtotal",
    "tax_amount",
    "total_amount",
    "customer_name",
]


def _match_value(expected, actual_field: dict) -> bool:
    actual_val = actual_field.get("value")
    actual_status = actual_field.get("status")
    if expected is None:
        return actual_val is None and actual_status in {"missing", "not_found", "ambiguous"}
    if actual_val is None:
        return False
    if isinstance(expected, (int, float)):
        try:
            return abs(float(expected) - float(actual_val)) <= 0.05
        except (TypeError, ValueError):
            return False
    return str(expected).strip().lower() == str(actual_val).strip().lower()


def main() -> None:
    gt_list = json.loads((SAMPLES_DIR / "ground_truth.json").read_text(encoding="utf-8"))

    field_stats = {f: {"correct": 0, "total": 0} for f in EVAL_FIELDS}
    doc_results = []

    for gt in gt_list:
        fname = gt["file"]
        fpath = SAMPLES_DIR / fname
        print(f"Evaluating {fname}...")
        res = run_extraction_pipeline(fpath, fname)
        data_dict = res.data.model_dump()

        correct_here = 0
        per_field = {}
        for f in EVAL_FIELDS:
            field_stats[f]["total"] += 1
            ok = _match_value(gt[f], data_dict[f])
            if ok:
                field_stats[f]["correct"] += 1
                correct_here += 1
            per_field[f] = {
                "expected": gt[f],
                "actual": data_dict[f]["value"],
                "status": data_dict[f]["status"],
                "match": ok,
            }

        doc_results.append({
            "file": fname,
            "category": gt["category"],
            "mode": res.document.extraction_mode,
            "provider": res.llm_provider_used,
            "time_sec": res.processing_time_sec,
            "correct_fields": correct_here,
            "total_fields": len(EVAL_FIELDS),
            "arithmetic_consistent": res.validation.arithmetic_consistent,
            "expected_arithmetic_ok": gt["expected_arithmetic_ok"],
            "missing_or_not_found": res.validation.missing_or_not_found_fields,
            "ambiguous": res.validation.ambiguous_fields,
            "warnings": res.warnings,
            "fields": per_field,
        })

    # Invalid/corrupt rejection checks
    invalid_checks = []
    for bad in ["11_corrupted.pdf", "12_not_a_pdf.txt"]:
        try:
            run_extraction_pipeline(SAMPLES_DIR / bad, bad)
            invalid_checks.append({"file": bad, "rejected": False})
        except DocumentValidationError as exc:
            invalid_checks.append({"file": bad, "rejected": True, "http": exc.status_code, "code": exc.code})

    total_correct = sum(v["correct"] for v in field_stats.values())
    total_eval = sum(v["total"] for v in field_stats.values())
    overall_acc = round(100.0 * total_correct / max(total_eval, 1), 2)

    out_json = REPORTS_DIR / "evaluation_results.json"
    out_json.write_text(
        json.dumps({"overall_accuracy_pct": overall_acc, "field_stats": field_stats, "docs": doc_results, "invalid_checks": invalid_checks}, indent=2),
        encoding="utf-8",
    )

    lines = [
        "# PS5 Evaluation Report (10 Invoices + 2 Invalid Inputs)",
        "",
        f"**Overall Field-Level Accuracy:** **{overall_acc}%** ({total_correct}/{total_eval} fields matched across 10 documents)",
        "",
        "## Per-Document Results",
        "",
        "| Document | Layout / Type | Mode | Fields Matched | Arithmetic Check | Missing / Ambiguous | Time (s) |",
        "| :--- | :--- | :--- | :---: | :---: | :--- | ---: |",
    ]
    for d in doc_results:
        flags = ", ".join(d["missing_or_not_found"] + [f"{x} (ambig)" for x in d["ambiguous"]]) or "-"
        lines.append(
            f"| `{d['file']}` | {d['category']} | `{d['mode']}` | {d['correct_fields']}/{d['total_fields']} | "
            f"`{d['arithmetic_consistent']}` | {flags} | {d['time_sec']} |"
        )

    lines.extend([
        "",
        "## Per-Field Accuracy",
        "",
        "| Field | Correct | Total | Accuracy |",
        "| :--- | ---: | ---: | ---: |",
    ])
    for f, st in field_stats.items():
        pct = round(100.0 * st["correct"] / max(st["total"], 1), 1)
        lines.append(f"| `{f}` | {st['correct']} | {st['total']} | {pct}% |")

    lines.extend([
        "",
        "## Invalid & Corrupted Input Handling",
        "",
    ])
    for chk in invalid_checks:
        lines.append(f"- `{chk['file']}` -> Rejected: `{chk['rejected']}` (`HTTP {chk.get('http')} {chk.get('code')}`)")

    md_out = ROOT / "EVALUATION_REPORT.md"
    md_out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nOverall accuracy: {overall_acc}% | Saved report -> {md_out}")


if __name__ == "__main__":
    main()
