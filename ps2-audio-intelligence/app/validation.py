"""Audio file validation (format, magic bytes, size, corruption, duration)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

from .config import settings


class AudioValidationError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "INVALID_AUDIO"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


@dataclass
class ValidatedAudioInfo:
    format: str
    duration_sec: float
    sample_rate: int
    channels: int
    size_bytes: int


def _detect_audio_magic(header: bytes, ext: str) -> str:
    """Verify container magic bytes rather than trusting filename extension alone."""
    if len(header) < 12:
        raise AudioValidationError("File is empty or too small to be valid audio.", 400, "EMPTY_OR_TRUNCATED")

    is_wav = header[:4] == b"RIFF" and header[8:12] == b"WAVE"
    is_mp3 = (
        header[:3] == b"ID3"
        or (header[0] == 0xFF and (header[1] & 0xE0) == 0xE0)
    )

    if ext == ".wav" and is_wav:
        return "wav"
    if ext == ".mp3" and is_mp3:
        return "mp3"
    if is_wav:
        return "wav"
    if is_mp3:
        return "mp3"

    raise AudioValidationError(
        f"Unsupported or corrupted audio header for extension '{ext}'. Only valid WAV and MP3 files are accepted.",
        415,
        "UNSUPPORTED_MEDIA_TYPE",
    )


def validate_audio_file(file_path: Path, original_filename: str) -> ValidatedAudioInfo:
    """Validate extension, size, magic bytes, and ffprobe stream integrity & duration."""
    ext = Path(original_filename).suffix.lower()
    if ext not in {".wav", ".mp3"}:
        raise AudioValidationError(
            f"Unsupported file extension '{ext or 'none'}'. Please upload a .wav or .mp3 file.",
            415,
            "UNSUPPORTED_EXTENSION",
        )

    if not file_path.exists():
        raise AudioValidationError("Uploaded file could not be read.", 400, "FILE_MISSING")

    size_bytes = file_path.stat().st_size
    if size_bytes == 0:
        raise AudioValidationError("Uploaded audio file is empty (0 bytes).", 400, "EMPTY_FILE")

    max_bytes = int(settings.max_audio_mb * 1024 * 1024)
    if size_bytes > max_bytes:
        raise AudioValidationError(
            f"File size ({size_bytes / (1024 * 1024):.2f} MB) exceeds limit of {settings.max_audio_mb:.0f} MB.",
            413,
            "PAYLOAD_TOO_LARGE",
        )

    with open(file_path, "rb") as f:
        header = f.read(64)
    detected_fmt = _detect_audio_magic(header, ext)

    duration, sample_rate, channels = _probe_audio_stream(file_path)
    if duration <= 0.05:
        raise AudioValidationError("Audio duration is zero or unreadable.", 422, "CORRUPTED_AUDIO")

    if duration > settings.max_audio_seconds:
        raise AudioValidationError(
            f"Audio duration ({duration:.1f}s) exceeds maximum allowed {settings.max_audio_seconds:.0f}s (10 minutes).",
            422,
            "DURATION_EXCEEDED",
        )

    return ValidatedAudioInfo(
        format=detected_fmt,
        duration_sec=round(duration, 3),
        sample_rate=sample_rate,
        channels=channels,
        size_bytes=size_bytes,
    )


def _probe_audio_stream(file_path: Path) -> Tuple[float, int, int]:
    """Use ffprobe to verify decodable audio stream metadata."""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=codec_type,sample_rate,channels,duration",
        "-show_entries", "format=duration",
        "-of", "json",
        str(file_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    except FileNotFoundError as exc:
        raise AudioValidationError("ffprobe is required on PATH for audio verification.", 500, "FFPROBE_MISSING") from exc
    except subprocess.TimeoutExpired as exc:
        raise AudioValidationError("Timed out while inspecting audio file.", 422, "PROBE_TIMEOUT") from exc

    if proc.returncode != 0:
        raise AudioValidationError(
            f"Corrupted or unreadable audio file: {proc.stderr.strip()[:200]}",
            422,
            "CORRUPTED_AUDIO",
        )

    try:
        info = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise AudioValidationError("Failed to parse audio metadata.", 422, "CORRUPTED_AUDIO") from exc

    streams = info.get("streams") or []
    if not streams:
        raise AudioValidationError("No decodable audio stream found inside file.", 422, "NO_AUDIO_STREAM")

    stream = streams[0]
    dur_raw = stream.get("duration") or info.get("format", {}).get("duration")
    try:
        duration = float(dur_raw)
    except (TypeError, ValueError):
        duration = 0.0

    # Fallback: decode with ffmpeg null muxer if container header lacks duration
    if duration <= 0.0:
        dec = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(file_path), "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if dec.returncode != 0:
            raise AudioValidationError("Audio stream failed integrity decode check.", 422, "CORRUPTED_AUDIO")

    sample_rate = int(stream.get("sample_rate") or 16000)
    channels = int(stream.get("channels") or 1)
    return duration, sample_rate, channels
