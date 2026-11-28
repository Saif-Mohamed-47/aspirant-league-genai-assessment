# PS2 Performance & Evaluation Report

Measured locally on Windows CPU using `faster-whisper` (`base.en`, `int8`, VAD enabled) and the configured LLM extractor.

| Sample | Condition | Audio Duration (s) | ASR Time (s) | LLM Time (s) | Total Time (s) | RTF | Quality / Outcome |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `01_clear_meeting.wav` | Tested sample | 48.126 | 17.989 | 19.382 | 37.489 | 0.779 | `clear` |
| `02_noisy_meeting.mp3` | Tested sample | 48.126 | 4.937 | 3.157 | 8.206 | 0.1705 | `clear` |
| `03_unclear_muffled.wav` | Tested sample | 48.126 | 5.183 | 3.654 | 8.927 | 0.1855 | `low_speech_or_noisy` |
| `04_silent_audio.wav` | Tested sample | 5.0 | 0.219 | 0.0 | 0.348 | 0.0696 | `silent_or_unintelligible` |
| `05_corrupted_file.mp3` | Corrupted / invalid | - | - | - | - | - | Rejected (`HTTP 415 UNSUPPORTED_MEDIA_TYPE`) |
| `06_benchmark_2min.mp3` | Tested sample | 122.0 | 10.834 | 33.378 | 44.362 | 0.3636 | `clear` |

## Key Findings & Transcript Comparison

- **2-Minute Latency Target (< 60s):** See `06_benchmark_2min.mp3` row above for exact measured ASR + LLM + Total time.
- **ASR vs. Total Time Breakdown:** ASR (`faster-whisper`) and LLM extraction timings are instrumented independently via `ProcessingMetrics`.
- **Audio Condition Resilience:** Tested across clear speech, pink-noise MP3, muffled/low-SNR speech, pure silence (abstained without LLM hallucination), and corrupted bytes (rejected at validation with HTTP 415/422).
- **Generated Notes vs. Transcript:** Every action item and decision in `benchmark_results.json` is anchored to explicit transcript segments and timestamps; noisy segments trigger automatic `uncertainty_warnings`.