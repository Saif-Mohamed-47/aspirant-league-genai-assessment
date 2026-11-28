"""FastAPI server for PS5: Intelligent Document Understanding & Structured Data Extraction."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse

from .pipeline import PipelineProcessingError, run_extraction_pipeline
from .schemas import DocumentExtractionResponse
from .validation import DocumentValidationError

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")

app = FastAPI(
    title="PS5: Intelligent Document Understanding & Structured Data Extraction API",
    description=(
        "Extracts validated invoice data from PDF documents, making missing, ambiguous, "
        "and ungrounded fields explicit via Pydantic schemas and deterministic cross-checks."
    ),
    version="1.0.0",
)


@app.get("/health", tags=["System"])
def health():
    return {"status": "ok", "service": "ps5-doc-extraction"}


@app.post(
    "/api/v1/documents/extract",
    response_model=DocumentExtractionResponse,
    tags=["Extraction"],
    summary="Extract and validate structured invoice data from a PDF",
    responses={
        400: {"description": "Empty or missing file"},
        413: {"description": "PDF exceeds maximum allowed file size"},
        415: {"description": "Unsupported media type or invalid %PDF- magic header"},
        422: {"description": "Corrupted PDF, page limit exceeded, or schema validation failure"},
        502: {"description": "Upstream LLM provider failure"},
    },
)
async def extract_document(file: UploadFile = File(..., description="PDF invoice document (.pdf)")):
    filename = file.filename or "document.pdf"
    suffix = Path(filename).suffix or ".tmp"

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp_path = Path(tmp.name)
        tmp.write(await file.read())

    try:
        return run_extraction_pipeline(tmp_path, filename)
    except DocumentValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    except PipelineProcessingError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def ui():
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Structured Document Extraction</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; background: #0f172a; color: #e2e8f0; }
  .card { background: #1e293b; border-radius: 12px; padding: 1.5rem; margin-bottom: 1.25rem; border: 1px solid #334155; }
  button { background: #10b981; color: #022c22; border: none; padding: 0.65rem 1.25rem; border-radius: 8px; cursor: pointer; font-weight: 700; }
  button:disabled { opacity: 0.5; cursor: wait; }
  pre { background: #020617; padding: 1rem; border-radius: 8px; overflow-x: auto; font-size: 0.85rem; }
</style>
</head>
<body>
  <h1>Intelligent Document Extraction &amp; Validation</h1>
  <div class="card">
    <p>Upload a PDF invoice. OpenAPI/Swagger UI available at <a href="/docs" style="color:#34d399">/docs</a>.</p>
    <input type="file" id="file" accept=".pdf,.txt"/>
    <button id="btn" onclick="extractDoc()">Extract &amp; Validate</button>
    <p id="status"></p>
  </div>
  <div class="card"><h3>Validated JSON</h3><pre id="out">Upload a PDF to inspect extracted fields, status tags, and arithmetic checks.</pre></div>
<script>
async function extractDoc() {
  const f = document.getElementById('file').files[0];
  if (!f) { alert('Select a PDF file'); return; }
  const btn = document.getElementById('btn');
  const st = document.getElementById('status');
  const out = document.getElementById('out');
  btn.disabled = true;
  st.textContent = 'Processing PDF...';
  const fd = new FormData();
  fd.append('file', f);
  try {
    const res = await fetch('/api/v1/documents/extract', { method: 'POST', body: fd });
    const rawText = await res.text();
    let data = rawText;
    try { data = JSON.parse(rawText); } catch (_) {}
    st.textContent = res.ok
      ? `Extracted in ${data.processing_time_sec}s (${data.document.extraction_mode})`
      : `Error ${res.status}: ${data?.detail?.code || 'REQUEST_FAILED'}`;
    out.textContent = typeof data === 'string' ? data : JSON.stringify(data, null, 2);
  } catch (err) {
    st.textContent = 'Network or client error: ' + err.message;
    out.textContent = String(err);
  } finally {
    btn.disabled = false;
  }
}
</script>
</body>
</html>"""
