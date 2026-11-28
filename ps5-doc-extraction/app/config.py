"""Configuration loader for PS5 Structured Document Extraction System."""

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

    max_pdf_mb: float = float(os.getenv("MAX_PDF_MB", "10"))
    max_pdf_pages: int = int(os.getenv("MAX_PDF_PAGES", "20"))
    min_text_chars_per_page: int = int(os.getenv("MIN_TEXT_CHARS_PER_PAGE", "40"))
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "45"))


settings = Settings()
