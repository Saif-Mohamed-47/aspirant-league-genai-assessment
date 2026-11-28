"""Pydantic schemas for PS2 Audio Intelligence Pipeline."""

from __future__ import annotations

from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class JobState(str, Enum):
    PENDING = "pending"
    VALIDATING = "validating"
    TRANSCRIBING = "transcribing"
    EXTRACTING = "extracting"
    COMPLETED = "completed"
    FAILED = "failed"


class TranscriptSegment(BaseModel):
    id: int
    start_sec: float = Field(..., ge=0.0)
    end_sec: float = Field(..., ge=0.0)
    timestamp: str
    text: str
    avg_logprob: Optional[float] = None
    no_speech_prob: Optional[float] = None


class ActionItem(BaseModel):
    task: str
    owner: Optional[str] = None
    due_hint: Optional[str] = None
    timestamp: Optional[str] = None


class DecisionItem(BaseModel):
    decision: str
    context: Optional[str] = None
    timestamp: Optional[str] = None


class StructuredNotes(BaseModel):
    concise_summary: str
    important_concepts: List[str] = Field(default_factory=list)
    key_points: List[str] = Field(default_factory=list)
    decisions: List[DecisionItem] = Field(default_factory=list)
    action_items: List[ActionItem] = Field(default_factory=list)
    follow_up_questions: List[str] = Field(default_factory=list)
    uncertainty_warnings: List[str] = Field(default_factory=list)


class ProcessingMetrics(BaseModel):
    audio_duration_sec: float
    validation_time_sec: float
    transcription_time_sec: float
    extraction_time_sec: float
    total_time_sec: float
    realtime_factor: float
    asr_model: str
    llm_provider_used: str
    chunks_processed: int = 1


class AudioAnalysisResult(BaseModel):
    filename: str
    format: str
    language: str
    language_probability: float
    audio_quality_status: str  # "clear", "low_speech_or_noisy", "silent_or_unintelligible"
    transcript_text: str
    segments: List[TranscriptSegment]
    structured_notes: Optional[StructuredNotes] = None
    metrics: ProcessingMetrics
    warnings: List[str] = Field(default_factory=list)


class JobAcceptedResponse(BaseModel):
    job_id: str
    status: JobState
    message: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: JobState
    stage_detail: str
    created_at: str
    updated_at: str
    error: Optional[str] = None
    result: Optional[AudioAnalysisResult] = None
