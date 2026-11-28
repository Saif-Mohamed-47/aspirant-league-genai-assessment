# PS5 Evaluation Report (10 Invoices + 2 Invalid Inputs)

**Overall Field-Level Accuracy:** **97.78%** (88/90 fields matched across 10 documents)

## Per-Document Results

| Document | Layout / Type | Mode | Fields Matched | Arithmetic Check | Missing / Ambiguous | Time (s) |
| :--- | :--- | :--- | :---: | :---: | :--- | ---: |
| `01_clean_standard.pdf` | standard | `native_text` | 9/9 | `True` | - | 3.492 |
| `02_two_column_eur.pdf` | two_column | `native_text` | 9/9 | `True` | - | 2.569 |
| `03_clean_gbp.pdf` | standard | `native_text` | 9/9 | `True` | - | 3.12 |
| `04_missing_due_and_tax.pdf` | standard | `native_text` | 9/9 | `None` | due_date, tax_amount, payment_terms | 3.08 |
| `05_ambiguous_date_and_mismatch.pdf` | standard | `native_text` | 7/9 | `False` | total_amount (ambig) | 3.89 |
| `06_two_column_zero_tax.pdf` | two_column | `native_text` | 9/9 | `True` | - | 3.578 |
| `07_multi_item_standard.pdf` | standard | `native_text` | 9/9 | `True` | - | 3.507 |
| `08_two_column_no_terms.pdf` | two_column | `native_text` | 9/9 | `True` | payment_terms | 3.796 |
| `09_minimal_receipt_layout.pdf` | standard | `native_text` | 9/9 | `True` | - | 3.327 |
| `10_scanned_image_invoice.pdf` | scanned_image | `multimodal_ocr_fallback` | 9/9 | `True` | - | 4.82 |

## Per-Field Accuracy

| Field | Correct | Total | Accuracy |
| :--- | ---: | ---: | ---: |
| `vendor_name` | 10 | 10 | 100.0% |
| `invoice_number` | 10 | 10 | 100.0% |
| `invoice_date` | 9 | 10 | 90.0% |
| `due_date` | 9 | 10 | 90.0% |
| `currency` | 10 | 10 | 100.0% |
| `subtotal` | 10 | 10 | 100.0% |
| `tax_amount` | 10 | 10 | 100.0% |
| `total_amount` | 10 | 10 | 100.0% |
| `customer_name` | 10 | 10 | 100.0% |

## Invalid & Corrupted Input Handling

- `11_corrupted.pdf` -> Rejected: `True` (`HTTP 422 CORRUPTED_PDF`)
- `12_not_a_pdf.txt` -> Rejected: `True` (`HTTP 415 UNSUPPORTED_MEDIA_TYPE`)