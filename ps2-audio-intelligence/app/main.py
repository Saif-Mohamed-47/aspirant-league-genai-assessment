"""FastAPI server for PS2: Real-Time Audio Intelligence & Information Extraction Pipeline."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse

from .asr import ASRProcessingError
from .pipeline import job_manager, run_audio_pipeline
from .schemas import AudioAnalysisResult, JobAcceptedResponse, JobState, JobStatusResponse
from .validation import AudioValidationError, validate_audio_file

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")

app = FastAPI(
    title="PS2: Real-Time Audio Intelligence Pipeline",
    description="Converts WAV/MP3 spoken conversations (up to 10 min) into timestamped transcripts, structured notes, decisions, and action items.",
    version="1.0.0",
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "ps2-audio-intelligence"}


@app.post(
    "/api/v1/audio/process",
    response_model=AudioAnalysisResult | JobAcceptedResponse,
    summary="Process an audio recording synchronously or asynchronously",
)
async def process_audio(
    file: UploadFile = File(...),
    mode: str = Query("sync", pattern="^(sync|async)$", description="'sync' returns full result; 'async' returns job_id immediately."),
):
    filename = file.filename or "upload.wav"
    suffix = Path(filename).suffix or ".tmp"

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp_path = Path(tmp.name)
        content = await file.read()
        tmp.write(content)

    try:
        if mode == "async":
            # Validate upfront so invalid files fail fast with 4xx rather than queuing bad jobs
            validate_audio_file(tmp_path, filename)
            job = job_manager.submit(tmp_path, filename)
            return JobAcceptedResponse(
                job_id=job.job_id,
                status=JobState.PENDING,
                message="Audio accepted and queued for background processing. Poll /api/v1/audio/jobs/{job_id}.",
            )

        return run_audio_pipeline(tmp_path, filename)
    except AudioValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    except ASRProcessingError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": "ASR_ERROR", "message": exc.message}) from exc
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


@app.get("/api/v1/audio/jobs/{job_id}", response_model=JobStatusResponse, summary="Poll async job status")
def get_job_status(job_id: str):
    job = job_manager.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail={"code": "JOB_NOT_FOUND", "message": f"Job '{job_id}' not found."})
    return job


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def ui():
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Audio Intelligence Pipeline</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; background: #0f172a; color: #e2e8f0; }
  .card { background: #1e293b; border-radius: 12px; padding: 1.5rem; margin-bottom: 1.25rem; border: 1px solid #334155; }
  button { background: #3b82f6; color: white; border: none; padding: 0.65rem 1.25rem; border-radius: 8px; cursor: pointer; font-weight: 600; }
  button:disabled { opacity: 0.5; cursor: wait; }
  pre { background: #020617; padding: 1rem; border-radius: 8px; overflow-x: auto; font-size: 0.85rem; }
  select, input[type=file] { margin-right: 0.75rem; color: #e2e8f0; }
</style>
</head>
<body>
  <h1>Audio Intelligence &amp; Extraction Pipeline</h1>
  <div class="card">
    <p>Upload a WAV or MP3 recording (up to 10 minutes). View API docs at <a href="/docs" style="color:#60a5fa">/docs</a>.</p>
    <input type="file" id="file" accept=".wav,.mp3"/>
    <select id="mode"><option value="sync">Sync</option><option value="async">Async (Job Queue)</option></select>
    <button id="btn" onclick="submitAudio()">Analyze Audio</button>
    <p id="status"></p>
  </div>
  <div class="card"><h3>Output</h3><pre id="out">Upload an audio file to inspect structured intelligence and latency metrics.</pre></div>
<script>
async function submitAudio() {
  const f = document.getElementById('file').files[0];
  if (!f) { alert('Choose a WAV or MP3 file'); return; }
  const mode = document.getElementById('mode').value;
  const btn = document.getElementById('btn');
  const st = document.getElementById('status');
  const out = document.getElementById('out');
  btn.disabled = true;
  st.textContent = 'Uploading & processing...';
  const fd = new FormData();
  fd.append('file', f);
  try {
    const res = await fetch('/api/v1/audio/process?mode=' + mode, { method: 'POST', body: fd });
    const rawText = await res.text();
    let data = rawText;
    try { data = JSON.parse(rawText); } catch (_) {}
    if (!res.ok) {
      st.textContent = `Error ${res.status}: ${data?.detail?.code || 'REQUEST_FAILED'}`;
      out.textContent = typeof data === 'string' ? data : JSON.stringify(data, null, 2);
      return;
    }
    if (mode === 'async' && data.job_id) {
      st.textContent = 'Job queued: ' + data.job_id;
      while (true) {
        await new Promise(r => setTimeout(r, 1000));
        const jr = await fetch('/api/v1/audio/jobs/' + data.job_id);
        const jd = await jr.json();
        st.textContent = `Job ${jd.job_id}: ${jd.status} — ${jd.stage_detail}`;
        if (jd.status === 'completed' || jd.status === 'failed') {
          out.textContent = JSON.stringify(jd, null, 2);
          break;
        }
      }
    } else {
      st.textContent = `Completed in ${data.metrics.total_time_sec}s (ASR: ${data.metrics.transcription_time_sec}s)`;
      out.textContent = JSON.stringify(data, null, 2);
    }
  } finally { btn.disabled = false; }
}
</script>
</body>
</html>"""
