"""Structured note and action-item extraction with timestamped chunking for long audio."""

from __future__ import annotations

import json
import time
from typing import List, Tuple

from .config import settings
from .llm_client import LLMError, generate_structured_json
from .schemas import ActionItem, DecisionItem, StructuredNotes, TranscriptSegment

CHUNK_SYSTEM_PROMPT = """You are an accurate Audio Intelligence analyst.
Extract ONLY facts explicitly supported by the timestamped transcript below.
Never invent owners, deadlines, decisions, or facts not present in the transcript.
If the transcript is noisy, incomplete, or ambiguous, note that in uncertainty_warnings.
Return strict JSON matching this schema:
{
  "concise_summary": "string (2-4 sentences)",
  "important_concepts": ["string"],
  "key_points": ["string"],
  "decisions": [{"decision": "string", "context": "string or null", "timestamp": "[MM:SS - MM:SS] or null"}],
  "action_items": [{"task": "string", "owner": "string or null", "due_hint": "string or null", "timestamp": "[MM:SS - MM:SS] or null"}],
  "follow_up_questions": ["string"],
  "uncertainty_warnings": ["string"]
}"""

SYNTHESIS_SYSTEM_PROMPT = """You are a senior Audio Intelligence synthesizer.
Merge the chronological chunk extractions below into ONE unified, non-redundant JSON object
preserving all distinct decisions, action items, key points, and timestamps.
Do NOT drop specific details or invent anything absent from the chunks.
Return strict JSON with the exact schema:
{
  "concise_summary": "string (3-5 sentences covering the full recording)",
  "important_concepts": ["string"],
  "key_points": ["string"],
  "decisions": [{"decision": "string", "context": "string or null", "timestamp": "[MM:SS - MM:SS] or null"}],
  "action_items": [{"task": "string", "owner": "string or null", "due_hint": "string or null", "timestamp": "[MM:SS - MM:SS] or null"}],
  "follow_up_questions": ["string"],
  "uncertainty_warnings": ["string"]
}"""


def _group_segments_by_window(segments: List[TranscriptSegment], window_sec: float) -> List[List[TranscriptSegment]]:
    """Split long transcripts into chronological time windows so details are not lost."""
    if not segments:
        return []
    chunks: List[List[TranscriptSegment]] = []
    current: List[TranscriptSegment] = []
    window_start = segments[0].start_sec

    for seg in segments:
        if current and (seg.end_sec - window_start) > window_sec:
            chunks.append(current)
            current = [seg]
            window_start = seg.start_sec
        else:
            current.append(seg)
    if current:
        chunks.append(current)
    return chunks


def _format_segments(segments: List[TranscriptSegment]) -> str:
    return "\n".join(f"{s.timestamp} {s.text}" for s in segments)


def _parse_notes(data: dict) -> StructuredNotes:
    decisions = [DecisionItem(**d) for d in (data.get("decisions") or []) if isinstance(d, dict) and d.get("decision")]
    actions = [ActionItem(**a) for a in (data.get("action_items") or []) if isinstance(a, dict) and a.get("task")]
    return StructuredNotes(
        concise_summary=str(data.get("concise_summary") or "No summary generated."),
        important_concepts=[str(x) for x in (data.get("important_concepts") or [])],
        key_points=[str(x) for x in (data.get("key_points") or [])],
        decisions=decisions,
        action_items=actions,
        follow_up_questions=[str(x) for x in (data.get("follow_up_questions") or [])],
        uncertainty_warnings=[str(x) for x in (data.get("uncertainty_warnings") or [])],
    )


def extract_structured_notes(
    segments: List[TranscriptSegment],
    quality_status: str,
) -> Tuple[StructuredNotes, str, float, int]:
    """Extract structured intelligence; uses map-reduce over time windows for long recordings."""
    t0 = time.perf_counter()

    if quality_status == "silent_or_unintelligible" or not segments:
        notes = StructuredNotes(
            concise_summary="No intelligible speech was detected in the recording.",
            uncertainty_warnings=["Transcript is empty or unintelligible; skipping LLM hallucination risk."],
        )
        return notes, "none:abstained", round(time.perf_counter() - t0, 3), 0

    chunks = _group_segments_by_window(segments, settings.chunk_window_seconds)
    providers_used: List[str] = []

    if len(chunks) == 1:
        prompt = (
            f"Audio quality indicator: {quality_status}\n"
            f"Timestamped transcript:\n{_format_segments(chunks[0])}"
        )
        raw_dict, provider = generate_structured_json(CHUNK_SYSTEM_PROMPT, prompt)
        notes = _parse_notes(raw_dict)
        if quality_status == "low_speech_or_noisy":
            notes.uncertainty_warnings.append(
                "Transcript had low-confidence segments; verify extracted figures and names against the audio."
            )
        return notes, provider, round(time.perf_counter() - t0, 3), 1

    # Map phase across time windows to avoid information loss on long recordings
    partial_results = []
    for idx, ch in enumerate(chunks, start=1):
        prompt = (
            f"Chunk {idx}/{len(chunks)} | Audio quality: {quality_status}\n"
            f"Timestamped transcript:\n{_format_segments(ch)}"
        )
        part_dict, provider = generate_structured_json(CHUNK_SYSTEM_PROMPT, prompt)
        providers_used.append(provider)
        partial_results.append(part_dict)

    # Reduce phase
    synth_prompt = "Chronological chunk extractions:\n" + json.dumps(partial_results, ensure_ascii=False, indent=2)
    try:
        merged_dict, synth_provider = generate_structured_json(SYNTHESIS_SYSTEM_PROMPT, synth_prompt)
        providers_used.append(synth_provider)
        notes = _parse_notes(merged_dict)
    except LLMError:
        # Deterministic fallback merge if synthesis fails
        notes = _parse_notes(partial_results[0])
        for pr in partial_results[1:]:
            extra = _parse_notes(pr)
            notes.concise_summary += " " + extra.concise_summary
            notes.important_concepts.extend(extra.important_concepts)
            notes.key_points.extend(extra.key_points)
            notes.decisions.extend(extra.decisions)
            notes.action_items.extend(extra.action_items)
            notes.follow_up_questions.extend(extra.follow_up_questions)
            notes.uncertainty_warnings.extend(extra.uncertainty_warnings)

    return notes, providers_used[-1], round(time.perf_counter() - t0, 3), len(chunks)
