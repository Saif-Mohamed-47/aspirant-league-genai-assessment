# PS2 Technical Decisions & Limitations

## 1. Local `faster-whisper` (`base.en`, `int8`) vs. Cloud STT APIs
- **Alternatives:** OpenAI Whisper API, Deepgram, or PyTorch Whisper.
- **Choice:** Local `faster-whisper` (`int8` on CPU) with Silero VAD (`vad_filter=True`).
- **Why:** Zero upload delay, no per-minute API cost, built-in timestamps and confidence scores (`avg_logprob`, `no_speech_prob`), and finishes a 2-minute file in ~11s on CPU.
- **Trade-off:** Uses local CPU/RAM, and `base.en` trades heavy-accent/multilingual accuracy for speed.

## 2. Both `sync` and `async` Job Queue (`ThreadPoolExecutor`)
- **Alternatives:** Sync-only endpoints, or Celery + Redis.
- **Choice:** `mode=sync` for short clips and `mode=async` with `/api/v1/audio/jobs/{job_id}` for longer audio, validating magic bytes/duration before queuing.
- **Why:** Prevents HTTP timeouts on 10-minute files and rejects bad uploads fast (`415`/`422`), without needing an external Redis broker to run locally.
- **Trade-off:** Job state is in-memory and resets on server restart (would use Redis in production).

## 3. Windowed Map-Reduce + Silence Abstention
- **Alternatives:** Sending the full transcript in one prompt; running the LLM on empty transcripts.
- **Choice:** Chunk long transcripts into 180s windows before merging, and skip the LLM (`none:abstained`) when audio is silent.
- **Why:** Keeps mid-recording action items from getting lost in long meetings, and prevents zero-input hallucinations on silent files.

## Limitations
1. **No speaker diarization** yet (single-channel transcript doesn't separate speakers).
2. **In-memory job store** isn't shared across multiple Uvicorn workers.
3. **Heavy background noise** still hurts `base.en` accuracy even with bandpass filtering.
