# PS5 Technical Decisions & Limitations

## 1. `ExtractionField[T]` Wrapper Instead of Flat JSON
- **Alternatives:** Plain flat JSON (`{"total_amount": 1500.0, "due_date": null}`).
- **Choice:** Wrap every field with `value`, `status` (`extracted | missing | ambiguous | not_found`), `confidence`, `source_quote`, and `warning`.
- **Why:** Flat JSON can't tell if a `null` field was blank on the form (`missing`), omitted (`not_found`), or conflicting (`ambiguous`). Making uncertainty explicit prevents silent errors downstream.

## 2. PyMuPDF Page Rendering + Multimodal OCR Fallback
- **Alternatives:** Requiring a local Tesseract install, or rejecting scanned PDFs.
- **Choice:** If extracted text is `< 40 chars/page`, render pages to 180 DPI PNGs and send them to Gemini's multimodal endpoint.
- **Why:** Avoids OS-level Tesseract setup issues and keeps 2D invoice tables intact.
- **Trade-off:** If the app falls back to text-only local Ollama (`qwen2.5:7b`) during a cloud outage, scanned PDFs need a local vision model or Tesseract.

## 3. Deterministic Grounding & Math Validation After LLM Output
- **Alternatives:** Trusting raw LLM JSON after Pydantic type checks.
- **Choice:** Verify `source_quote` (or value) exists in the PDF text, and check `abs((subtotal + tax) - total) <= 0.05`.
- **Why:** Type checks alone don't stop an LLM from guessing currency or miscalculating totals; cross-checking flags ungrounded values and marks math mismatches `ambiguous`.

## Limitations
1. **Invoice-only schema** right now (supporting resumes/certificates needs an upfront document router).
2. **Very long multi-page tables** (>10 pages of line items) could hit output token limits without page chunking.
3. **Ambiguous numeric dates** (like `03/04/2026`) are flagged rather than guessed.
