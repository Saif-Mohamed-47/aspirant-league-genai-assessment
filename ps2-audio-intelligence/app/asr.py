"""ASR engine powered by faster-whisper with VAD, timing, and audio quality diagnostics."""

from __future__ import annotations

import logging
import subprocess
import tempfile
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np
from faster_whisper import WhisperModel

from .config import settings
from .schemas import TranscriptSegment

logger = logging.getLogger(__name__)

_MODEL_LOCK = threading.Lock()
_CACHED_MODEL: Optional[WhisperModel] = None


class ASRProcessingError(Exception):
    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class ASRResult:
    segments: List[TranscriptSegment]
    full_text: str
    language: str
    language_probability: float
    quality_status: str
    warnings: List[str]
    transcription_time_sec: float


def format_timestamp(seconds: float) -> str:
    total_ms = int(round(max(0.0, seconds) * 1000))
    hrs, rem = divmod(total_ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, _ = divmod(rem, 1000)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def get_whisper_model() -> WhisperModel:
    """Lazy-load and cache faster-whisper model thread-safely."""
    global _CACHED_MODEL
    if _CACHED_MODEL is not None:
        return _CACHED_MODEL
    with _MODEL_LOCK:
        if _CACHED_MODEL is None:
            logger.info(
                "Loading faster-whisper model=%s compute_type=%s",
                settings.whisper_model_size,
                settings.whisper_compute_type,
            )
            _CACHED_MODEL = WhisperModel(
                settings.whisper_model_size,
                device="cpu",
                compute_type=settings.whisper_compute_type,
                cpu_threads=4,
            )
    return _CACHED_MODEL


def _preprocess_to_clean_wav(input_path: Path, tmp_dir: Path) -> Path:
    """Normalize audio to 16kHz mono WAV with mild high-pass/low-pass noise cleanup."""
    out_wav = tmp_dir / "normalized_16k.wav"
    cmd = [
        "ffmpeg",
        "-y",
        "-v", "error",
        "-i", str(input_path),
        "-ac", "1",
        "-ar", "16000",
        "-af", "highpass=f=80,lowpass=f=7600",
        str(out_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0 or not out_wav.exists():
        raise ASRProcessingError(f"Audio preprocessing failed: {proc.stderr.strip()[:200]}", 422)
    return out_wav


def _load_pcm16_wav_as_float32(wav_path: Path) -> np.ndarray:
    """Decode normalized 16kHz mono 16-bit PCM WAV to float32 [-1, 1] without PyAV version issues."""
    with wave.open(str(wav_path), "rb") as wf:
        raw_frames = wf.readframes(wf.getnframes())
    if not raw_frames:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0


def _run_whisper_sync(audio_path: Path, audio_duration_sec: float) -> ASRResult:
    t0 = time.perf_counter()
    warnings: List[str] = []

    with tempfile.TemporaryDirectory() as tmp_str:
        norm_wav = _preprocess_to_clean_wav(audio_path, Path(tmp_str))
        audio_np = _load_pcm16_wav_as_float32(norm_wav)
        model = get_whisper_model()

        raw_segments, info = model.transcribe(
            audio_np,
            beam_size=settings.whisper_beam_size,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 200},
            condition_on_previous_text=False,
        )

        segments: List[TranscriptSegment] = []
        low_conf_count = 0
        high_nospeech_count = 0

        for idx, seg in enumerate(raw_segments, start=1):
            text = (seg.text or "").strip()
            if not text:
                continue
            avg_lp = round(float(seg.avg_logprob), 3) if seg.avg_logprob is not None else None
            no_sp = round(float(seg.no_speech_prob), 3) if seg.no_speech_prob is not None else None
            if avg_lp is not None and avg_lp < -1.0:
                low_conf_count += 1
            if no_sp is not None and no_sp > 0.6:
                high_nospeech_count += 1

            segments.append(
                TranscriptSegment(
                    id=idx,
                    start_sec=round(float(seg.start), 2),
                    end_sec=round(float(seg.end), 2),
                    timestamp=f"[{format_timestamp(seg.start)} - {format_timestamp(seg.end)}]",
                    text=text,
                    avg_logprob=avg_lp,
                    no_speech_prob=no_sp,
                )
            )

    elapsed = round(time.perf_counter() - t0, 3)
    full_text = " ".join(s.text for s in segments).strip()

    # Quality & edge-case diagnostics
    if not segments or len(full_text) < 5:
        quality_status = "silent_or_unintelligible"
        warnings.append("No intelligible speech detected (audio may be silent, purely noise, or unintelligible).")
    elif low_conf_count >= max(1, len(segments) // 2) or high_nospeech_count >= max(1, len(segments) // 2):
        quality_status = "low_speech_or_noisy"
        warnings.append(
            f"Degraded transcription confidence detected in {max(low_conf_count, high_nospeech_count)}/{len(segments)} segments due to noise or unclear speech."
        )
    else:
        quality_status = "clear"

    # Check if speech covered very little of a long recording (incomplete / mostly silence)
    if segments and audio_duration_sec > 10.0:
        covered = sum(max(0.0, s.end_sec - s.start_sec) for s in segments)
        if covered / audio_duration_sec < 0.15:
            warnings.append(
                f"Speech detected in only {covered:.1f}s out of {audio_duration_sec:.1f}s (significant silence or incomplete audio)."
            )

    return ASRResult(
        segments=segments,
        full_text=full_text,
        language=getattr(info, "language", "en") or "en",
        language_probability=round(float(getattr(info, "language_probability", 1.0) or 1.0), 3),
        quality_status=quality_status,
        warnings=warnings,
        transcription_time_sec=elapsed,
    )


def transcribe_audio(audio_path: Path, audio_duration_sec: float) -> ASRResult:
    """Run ASR with strict timeout guard."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_run_whisper_sync, audio_path, audio_duration_sec)
        try:
            return future.result(timeout=settings.asr_timeout_seconds)
        except FutureTimeoutError as exc:
            raise ASRProcessingError(
                f"ASR transcription exceeded timeout of {settings.asr_timeout_seconds}s.",
                504,
            ) from exc
        except ASRProcessingError:
            raise
        except Exception as exc:
            raise ASRProcessingError(f"ASR failure: {exc}", 500) from exc
