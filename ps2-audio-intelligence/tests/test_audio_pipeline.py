"""Automated tests for PS2 Audio Intelligence Pipeline (validation, edge cases, async jobs, mocked & e2e)."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import TranscriptSegment
from app.extractor import extract_structured_notes

client = TestClient(app)


def _make_wav(path: Path, text: str = "", silent_sec: int = 2) -> Path:
    if text:
        escaped = text.replace("'", "''")
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.SetOutputToWaveFile('{path}'); $s.Speak('{escaped}'); $s.Dispose();"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    else:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", str(silent_sec), str(path)],
            check=True,
        )
    return path


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_reject_unsupported_extension():
    resp = client.post(
        "/api/v1/audio/process",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert resp.status_code == 415
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_EXTENSION"


def test_reject_empty_file():
    resp = client.post(
        "/api/v1/audio/process",
        files={"file": ("empty.wav", b"", "audio/wav")},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "EMPTY_FILE"


def test_reject_corrupted_mp3_magic_bytes():
    resp = client.post(
        "/api/v1/audio/process",
        files={"file": ("fake.mp3", b"NOT_VALID_AUDIO_BYTES_AT_ALL" * 5, "audio/mpeg")},
    )
    assert resp.status_code == 415


def test_silent_audio_abstains_without_hallucination(tmp_path: Path):
    wav = _make_wav(tmp_path / "silence.wav", silent_sec=2)
    with wav.open("rb") as f:
        resp = client.post("/api/v1/audio/process?mode=sync", files={"file": ("silence.wav", f, "audio/wav")})
    assert resp.status_code == 200
    data = resp.json()
    assert data["audio_quality_status"] == "silent_or_unintelligible"
    assert data["metrics"]["llm_provider_used"] == "none:abstained"
    assert data["structured_notes"]["action_items"] == []


def test_spoken_audio_sync_and_async_flow(tmp_path: Path):
    wav = _make_wav(
        tmp_path / "meeting.wav",
        text="We decided to launch on Friday. Action item for Ali: prepare the deployment checklist.",
    )
    mock_notes = {
        "concise_summary": "Team decided to launch on Friday with Ali preparing the checklist.",
        "important_concepts": ["deployment"],
        "key_points": ["Friday launch confirmed"],
        "decisions": [{"decision": "Launch on Friday", "context": None, "timestamp": "[00:00 - 00:05]"}],
        "action_items": [{"task": "Prepare deployment checklist", "owner": "Ali", "due_hint": "Friday", "timestamp": "[00:00 - 00:05]"}],
        "follow_up_questions": [],
        "uncertainty_warnings": [],
    }
    with patch("app.extractor.generate_structured_json", return_value=(mock_notes, "mock:test")):
        with wav.open("rb") as f:
            resp = client.post("/api/v1/audio/process?mode=sync", files={"file": ("meeting.wav", f, "audio/wav")})
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["segments"]) >= 1
        assert body["metrics"]["transcription_time_sec"] >= 0
        assert body["structured_notes"]["decisions"][0]["decision"] == "Launch on Friday"

        # Test async queue mode
        with wav.open("rb") as f:
            aresp = client.post("/api/v1/audio/process?mode=async", files={"file": ("meeting.wav", f, "audio/wav")})
        assert aresp.status_code == 200
        job_id = aresp.json()["job_id"]
        for _ in range(30):
            jr = client.get(f"/api/v1/audio/jobs/{job_id}")
            assert jr.status_code == 200
            if jr.json()["status"] in {"completed", "failed"}:
                break
            time.sleep(0.25)
        assert jr.json()["status"] == "completed"


def test_long_recording_triggers_chunked_map_reduce():
    segs = [
        TranscriptSegment(id=1, start_sec=0.0, end_sec=10.0, timestamp="[00:00 - 00:10]", text="Part one decision."),
        TranscriptSegment(id=2, start_sec=200.0, end_sec=210.0, timestamp="[03:20 - 03:30]", text="Part two action item."),
    ]
    sample_json = {
        "concise_summary": "Summary",
        "important_concepts": [],
        "key_points": ["Point"],
        "decisions": [],
        "action_items": [],
        "follow_up_questions": [],
        "uncertainty_warnings": [],
    }
    with patch("app.extractor.generate_structured_json", return_value=(sample_json, "mock:test")) as mock_llm:
        notes, provider, _, chunks = extract_structured_notes(segs, "clear")
        assert chunks == 2
        assert mock_llm.call_count == 3  # 2 map calls + 1 synthesis reduce call
        assert provider == "mock:test"
        assert notes.concise_summary == "Summary"
