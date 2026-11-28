"""End-to-end audio intelligence pipeline and asynchronous job coordinator."""

from __future__ import annotations

import logging
import shutil
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from .asr import ASRProcessingError, transcribe_audio
from .config import settings
from .extractor import extract_structured_notes
from .llm_client import LLMError
from .schemas import (
    AudioAnalysisResult,
    JobState,
    JobStatusResponse,
    ProcessingMetrics,
)
from .validation import AudioValidationError, validate_audio_file

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_audio_pipeline(
    file_path: Path,
    original_filename: str,
    status_hook=None,
) -> AudioAnalysisResult:
    """Execute validation -> ASR -> structured extraction and return full metrics."""
    t_total_start = time.perf_counter()

    if status_hook:
        status_hook(JobState.VALIDATING, "Validating audio format, size, and stream integrity")
    t_val_start = time.perf_counter()
    info = validate_audio_file(file_path, original_filename)
    val_time = round(time.perf_counter() - t_val_start, 3)

    if status_hook:
        status_hook(JobState.TRANSCRIBING, f"Transcribing {info.duration_sec:.1f}s {info.format.upper()} audio via faster-whisper")
    asr_res = transcribe_audio(file_path, info.duration_sec)

    if status_hook:
        status_hook(JobState.EXTRACTING, "Extracting structured notes, decisions, and action items")
    try:
        notes, provider_used, ext_time, chunks_count = extract_structured_notes(
            asr_res.segments, asr_res.quality_status
        )
    except LLMError as exc:
        # Graceful degradation: still return valid timestamped transcript even if LLM is down
        notes = None
        provider_used = "unavailable"
        ext_time = 0.0
        chunks_count = 0
        asr_res.warnings.append(f"LLM extraction failed ({exc}); returning timestamped transcript only.")

    total_time = round(time.perf_counter() - t_total_start, 3)
    rtf = round(total_time / max(info.duration_sec, 0.01), 4)

    metrics = ProcessingMetrics(
        audio_duration_sec=info.duration_sec,
        validation_time_sec=val_time,
        transcription_time_sec=asr_res.transcription_time_sec,
        extraction_time_sec=ext_time,
        total_time_sec=total_time,
        realtime_factor=rtf,
        asr_model=f"faster-whisper-{settings.whisper_model_size} ({settings.whisper_compute_type})",
        llm_provider_used=provider_used,
        chunks_processed=chunks_count,
    )

    return AudioAnalysisResult(
        filename=original_filename,
        format=info.format,
        language=asr_res.language,
        language_probability=asr_res.language_probability,
        audio_quality_status=asr_res.quality_status,
        transcript_text=asr_res.full_text,
        segments=asr_res.segments,
        structured_notes=notes,
        metrics=metrics,
        warnings=asr_res.warnings,
    )


class AsyncJobManager:
    """Thread-pooled asynchronous job store for concurrent audio processing requests."""

    def __init__(self, max_workers: int = 3):
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._jobs: Dict[str, JobStatusResponse] = {}
        self._lock = threading.Lock()
        self._work_dir = Path(tempfile.mkdtemp(prefix="ps2_jobs_"))

    def submit(self, temp_file: Path, original_filename: str) -> JobStatusResponse:
        job_id = uuid.uuid4().hex[:12]
        job_file = self._work_dir / f"{job_id}_{Path(original_filename).name}"
        shutil.copy2(temp_file, job_file)

        now = _utc_now()
        record = JobStatusResponse(
            job_id=job_id,
            status=JobState.PENDING,
            stage_detail="Queued for processing",
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._jobs[job_id] = record

        self._executor.submit(self._process_job, job_id, job_file, original_filename)
        return record

    def _update(self, job_id: str, status: JobState, detail: str, error: str | None = None, result: AudioAnalysisResult | None = None):
        with self._lock:
            job = self._jobs[job_id]
            job.status = status
            job.stage_detail = detail
            job.updated_at = _utc_now()
            if error is not None:
                job.error = error
            if result is not None:
                job.result = result

    def _process_job(self, job_id: str, job_file: Path, original_filename: str):
        try:
            res = run_audio_pipeline(
                job_file,
                original_filename,
                status_hook=lambda st, msg: self._update(job_id, st, msg),
            )
            self._update(job_id, JobState.COMPLETED, "Processing completed successfully", result=res)
        except (AudioValidationError, ASRProcessingError) as exc:
            logger.warning("Job %s failed cleanly: %s", job_id, exc.message)
            self._update(job_id, JobState.FAILED, "Processing failed", error=exc.message)
        except Exception as exc:
            logger.exception("Unexpected failure in job %s", job_id)
            self._update(job_id, JobState.FAILED, "Internal error", error=str(exc))
        finally:
            try:
                job_file.unlink(missing_ok=True)
            except Exception:
                pass

    def get(self, job_id: str) -> JobStatusResponse | None:
        with self._lock:
            return self._jobs.get(job_id)


job_manager = AsyncJobManager(max_workers=3)
