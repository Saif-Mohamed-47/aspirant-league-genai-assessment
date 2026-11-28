# PS2: Real-Time Audio Intelligence & Information Extraction Pipeline

FastAPI service converting WAV/MP3 spoken recordings (up to 10 minutes) into timestamped transcripts, structured notes, key concepts, decisions, action items, and follow-up questions using `faster-whisper` and Gemini (`gemini-3.1-flash-lite`) with local Ollama (`qwen2.5:7b`) fallback.

## Features
- **Strict Validation:** Magic-byte verification (`RIFF/WAVE`, `ID3`/MP3 frames), size limit (25 MB), duration cap (600s), and `ffprobe` stream integrity checks.
- **Fast Timestamped ASR:** `faster-whisper` (`base.en`, `int8`) with Silero VAD filtering and automatic noise/silence/low-confidence diagnostics.
- **Long-Audio Map-Reduce:** Splits transcripts into 180-second windows before synthesis to avoid losing mid-recording action items.
- **Sync & Async Processing:** Synchronous endpoint for quick clips or thread-pooled async job queue (`POST /api/v1/audio/process?mode=async` + `GET /api/v1/audio/jobs/{job_id}`).
- **Separate Latency Telemetry:** Reports validation, ASR, LLM extraction, total time, and real-time factor (`RTF`).

## Quickstart
```bash
# From repo root (with Python 3.12 .venv activated)
pip install -r ps2-audio-intelligence/requirements.txt
cd ps2-audio-intelligence
uvicorn app.main:app --reload --port 8001
```
- Web UI: http://127.0.0.1:8001/
- OpenAPI Docs: http://127.0.0.1:8001/docs

## Run Sample Generation, Benchmark & Tests
```bash
python scripts/generate_samples.py
python scripts/run_benchmark.py
pytest -v
```

## Documentation
- [ARCHITECTURE.md](./ARCHITECTURE.md)
- [TECHNICAL_DECISIONS.md](./TECHNICAL_DECISIONS.md)
- [PERFORMANCE_REPORT.md](./PERFORMANCE_REPORT.md)
