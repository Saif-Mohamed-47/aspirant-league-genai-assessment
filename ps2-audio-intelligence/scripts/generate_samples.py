"""Generate realistic spoken WAV/MP3 test samples (clear, noisy, unclear, silent, corrupted, 2-min benchmark)."""

from __future__ import annotations

import subprocess
from pathlib import Path

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
(SAMPLES_DIR / ".gitkeep").touch()

SHORT_MEETING_SCRIPT = (
    "Good morning everyone. Let us start our Tuesday engineering sync. "
    "First, Sarah reported that the checkout latency spiked to 850 milliseconds yesterday after the cache update. "
    "We decided to roll back the Redis TTL change to 300 seconds immediately. "
    "Action item for Omar: please add a p95 latency alert in Grafana by Thursday afternoon. "
    "Second, the mobile team confirmed the v2.4 release will ship on December 5th instead of December 2nd. "
    "Action item for Maya: update the release notes and notify customer support before Friday. "
    "Before we wrap up, does anyone know whether the staging database migration script has been tested on the latest snapshot?"
)

LONG_MEETING_PARTS = [
    (
        "Welcome to the quarterly AI platform architecture review. Today we are evaluating our document ingestion "
        "and real-time speech pipelines before next month's enterprise pilot. "
        "Let us begin with reliability metrics from last week's load test."
    ),
    (
        "Daniel presented the ingestion benchmarks. On clean digital PDFs, parsing averaged 180 milliseconds per document. "
        "However, scanned invoices took 4.2 seconds because OCR ran synchronously on the API worker thread. "
        "We decided to move OCR jobs to a dedicated background worker queue with a 30-second timeout."
    ),
    (
        "Next, we discussed LLM extraction accuracy. Approximately 6 percent of responses failed JSON schema validation "
        "when fields were missing from the invoice. Action item for Daniel: enforce Pydantic field-level status flags "
        "so missing values return null with an explicit not_found status rather than guessed numbers."
    ),
    (
        "Turning to the audio intelligence service. Faster-whisper with int8 quantization and voice activity detection "
        "reduced transcription time by 48 percent compared to the unquantized baseline. "
        "We agreed to standardize on base.en for English meetings and keep a fallback timeout of 120 seconds."
    ),
    (
        "Security and compliance review: Nadia noted that raw uploaded files must be deleted immediately after processing "
        "and never logged in plain text. Action item for Nadia: audit the FastAPI middleware logs by Monday "
        "and verify zero personally identifiable information leaks."
    ),
    (
        "Finally, let us review open questions for next week. Can our retry backoff handle upstream 503 bursts without "
        "blocking concurrent users? Action item for Karim: run a 10-user concurrency test on Friday and share the latency percentiles. "
        "Thanks everyone, meeting adjourned."
    ),
]


def _tts_to_wav(text: str, out_wav: Path) -> None:
    escaped = text.replace("'", "''")
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$synth.Rate = 0; "
        f"$synth.SetOutputToWaveFile('{out_wav}'); "
        f"$synth.Speak('{escaped}'); "
        "$synth.Dispose();"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True)


def main() -> None:
    clear_wav = SAMPLES_DIR / "01_clear_meeting.wav"
    print("Generating 01_clear_meeting.wav...")
    _tts_to_wav(SHORT_MEETING_SCRIPT, clear_wav)

    noisy_mp3 = SAMPLES_DIR / "02_noisy_meeting.mp3"
    print("Generating 02_noisy_meeting.mp3...")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(clear_wav),
            "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.05",
            "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=0[out]",
            "-map", "[out]", "-b:a", "128k", str(noisy_mp3),
        ],
        check=True,
    )

    unclear_wav = SAMPLES_DIR / "03_unclear_muffled.wav"
    print("Generating 03_unclear_muffled.wav...")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(clear_wav),
            "-f", "lavfi", "-i", "anoisesrc=color=white:amplitude=0.12",
            "-filter_complex", "[0:a]lowpass=f=1200,volume=0.3[s];[s][1:a]amix=inputs=2:duration=first[out]",
            "-map", "[out]", str(unclear_wav),
        ],
        check=True,
    )

    silent_wav = SAMPLES_DIR / "04_silent_audio.wav"
    print("Generating 04_silent_audio.wav...")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
            "-t", "5", str(silent_wav),
        ],
        check=True,
    )

    corrupt_mp3 = SAMPLES_DIR / "05_corrupted_file.mp3"
    print("Generating 05_corrupted_file.mp3...")
    corrupt_mp3.write_bytes(b"NOT_A_VALID_MP3_HEADER_CORRUPTED_BYTES_1234567890" * 10)

    # 2-minute (~120s) benchmark recording
    bench_mp3 = SAMPLES_DIR / "06_benchmark_2min.mp3"
    print("Generating 06_benchmark_2min.mp3...")
    part_wavs = []
    for i, text in enumerate(LONG_MEETING_PARTS, start=1):
        p = SAMPLES_DIR / f"_tmp_part_{i}.wav"
        _tts_to_wav(text, p)
        part_wavs.append(p)

    # Concatenate parts twice with short pauses if needed to reach ~120s
    concat_list = SAMPLES_DIR / "_concat.txt"
    lines = []
    for p in part_wavs * 2:
        lines.append(f"file '{p.as_posix()}'")
    concat_list.write_text("\n".join(lines), encoding="utf-8")

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-t", "122", "-b:a", "128k", str(bench_mp3),
        ],
        check=True,
    )

    concat_list.unlink(missing_ok=True)
    for p in part_wavs:
        p.unlink(missing_ok=True)

    print("All sample audio files generated in:", SAMPLES_DIR)


if __name__ == "__main__":
    main()
