# PS2 Architecture Diagram & Pipeline Design

```mermaid
flowchart LR
    U["Client / Web UI"] -->|POST /api/v1/audio/process?mode=sync|async| API["FastAPI Gateway"]
    API --> VAL["Validation Layer\n(Ext, Size <= 25MB, Magic Bytes, ffprobe <= 600s)"]
    VAL -->|Invalid / Corrupt| ERR["HTTP 400/413/415/422"]
    VAL -->|Valid WAV/MP3| MODE{Mode?}
    MODE -->|async| Q["ThreadPool Job Queue\n(GET /jobs/{id})"]
    MODE -->|sync| PRE
    Q --> PRE["FFmpeg Preprocessor\n(16kHz Mono + Bandpass 80-7600Hz)"]
    PRE --> ASR["faster-whisper (base.en, int8, VAD)\nTimestamped Segments + Confidence"]
    ASR -->|Silent / Unintelligible| ABSTAIN["Abstain LLM Call\nReturn Empty Notes + Warning"]
    ASR -->|Speech Detected| CHUNK["Time-Window Chunker (180s windows)"]
    CHUNK -->|1 chunk| LLM["LLM Extractor\n(Gemini Flash + Retry + Ollama Fallback)"]
    CHUNK -->|Multi-chunk| MAP["Map-Reduce LLM Synthesis"]
    MAP --> LLM
    LLM --> OUT["Structured JSON\n(Transcript + Notes + Latency Metrics)"]
```

## Concurrency & Latency Design
1. **Model Singleton:** `faster-whisper` loads once under a thread lock (`_MODEL_LOCK`) so concurrent requests reuse memory instead of reloading weights.
2. **Pre-filtering Silence:** `vad_filter=True` skips non-speech regions before decoding, accelerating long meetings with pauses.
3. **Separate Latency Instrumentation:** Validation, ASR transcription, LLM extraction, and total end-to-end latency are timed independently.
4. **Graceful Degradation:** If all LLM providers fail, the pipeline still returns the validated timestamped transcript with a clear warning instead of discarding ASR work.
