# PS5: Intelligent Document Understanding & Structured Data Extraction API

FastAPI + Pydantic invoice extraction system designed to make missing, ambiguous, and ungrounded data explicit rather than silently hallucinating values.

## Features
- **Clean 3-Stage Separation:** `ingestion.py` (pdfplumber + PyMuPDF + scanned page detection) -> `llm_extractor.py` (Gemini `temperature=0.0` + Ollama fallback) -> `validator.py` (Pydantic + quote grounding + arithmetic checks).
- **Explicit Uncertainty Schema:** Every field reports `status` (`extracted`, `missing`, `ambiguous`, `not_found`), `confidence`, `source_quote`, and `warning`.
- **Scanned PDF Support:** Automatically detects low-text pages (`< 40 chars/page`), renders 180 DPI PNGs, and invokes multimodal extraction.
- **OpenAPI / Swagger Documentation:** Interactive docs at `/docs` with full response schemas and 4xx/5xx error documentation.

## Quickstart
```bash
pip install -r ps5-doc-extraction/requirements.txt
cd ps5-doc-extraction
uvicorn app.main:app --reload --port 8002
```
- Web UI: http://127.0.0.1:8002/
- Swagger Docs: http://127.0.0.1:8002/docs

## Run Sample Generation, 10-Doc Evaluation & Tests
```bash
python scripts/generate_samples.py
python scripts/run_evaluation.py
pytest -v
```

## Documentation
- [ARCHITECTURE.md](./ARCHITECTURE.md)
- [TECHNICAL_DECISIONS.md](./TECHNICAL_DECISIONS.md)
- [EVALUATION_REPORT.md](./EVALUATION_REPORT.md)
