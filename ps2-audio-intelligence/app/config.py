"""Configuration loader for PS2 Audio Intelligence Pipeline."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

    openai_compat_base_url: str = os.getenv("OPENAI_COMPAT_BASE_URL", "http://localhost:11434/v1")
    openai_compat_api_key: str = os.getenv("OPENAI_COMPAT_API_KEY", "ollama")
    openai_compat_model: str = os.getenv("OPENAI_COMPAT_MODEL", "qwen2.5:7b")
    enable_ollama_fallback: bool = os.getenv("ENABLE_OLLAMA_FALLBACK", "true").lower() == "true"

    whisper_model_size: str = os.getenv("WHISPER_MODEL_SIZE", "base.en")
    whisper_compute_type: str = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
    whisper_beam_size: int = int(os.getenv("WHISPER_BEAM_SIZE", "1"))

    max_audio_mb: float = float(os.getenv("MAX_AUDIO_MB", "25"))
    max_audio_seconds: float = float(os.getenv("MAX_AUDIO_SECONDS", "600"))
    asr_timeout_seconds: float = float(os.getenv("ASR_TIMEOUT_SECONDS", "120"))
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "45"))
    chunk_window_seconds: float = float(os.getenv("CHUNK_WINDOW_SECONDS", "180"))


settings = Settings()
