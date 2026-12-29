"""Alertes de panne et profil candidat hors du code public."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from sources.llm_analyzer import analyze_offers_with_llm
from watch import build_problem_report, previous_track_counts

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_missing_profile_secret_skips_ai_and_reports(tmp_path: Path, make_offer, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.delenv("CANDIDATE_PROFILE", raising=False)
    errors: list[str] = []
    with patch("sources.llm_analyzer.http_request") as mock_http:
        res, hits, new = analyze_offers_with_llm([make_offer(uid="eu:x")], tmp_path / "c.json", errors=errors)
    assert mock_http.call_count == 0
    assert (res, hits, new) == ({}, 0, 0)
    assert errors and "CANDIDATE_PROFILE" in errors[0]


def test_gemini_failure_is_reported(tmp_path: Path, make_offer, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    errors: list[str] = []
    with patch("sources.llm_analyzer.http_request", side_effect=RuntimeError("quota AIzaSyFakeExampleKey1234567890abcdef")):
        analyze_offers_with_llm([make_offer(uid="eu:y")], tmp_path / "c.json", errors=errors)
    assert len(errors) == 1
    assert "Gemini indisponible" in errors[0]
    assert "AIzaSy" not in errors[0]


def test_profile_prompt_is_sent_to_gemini(tmp_path: Path, make_offer, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setenv("CANDIDATE_PROFILE", "PROFIL-SECRET-123")
    ok = json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps({"results": []})}]}}]}).encode()
    with patch("sources.llm_analyzer.http_request", return_value=ok) as mock_http:
        analyze_offers_with_llm([make_offer(uid="eu:z")], tmp_path / "c.json")
    body = json.loads(mock_http.call_args.kwargs["data"].decode())
    sent = body["system_instruction"]["parts"][0]["text"]
    assert sent.startswith("PROFIL-SECRET-123")
    assert "CONSIGNES DE NOTATION" in sent


def test_candidate_profile_is_not_in_public_code():
    for path in list((ROOT_DIR / "sources").glob("*.py")) + [ROOT_DIR / "watch.py"]:
        text = path.read_text(encoding="utf-8")
        assert "PROFIL RÉEL DU CANDIDAT" not in text, f"Profil candidat en clair dans {path.name}"


def test_problem_report_redacts_secrets():
    msg = build_problem_report(["Source A : Bearer super_secret_token_12345"], "19/12/2026")
    assert "super_secret_token_12345" not in msg
    assert "Bearer <REDACTED>" in msg
    assert "1 problème" in msg


def test_previous_track_counts_reads_stats(tmp_path: Path):
    f = tmp_path / "jobs.json"
    f.write_text(json.dumps({"stats": {"by_track": {"startups": 99, "eu": 3}}}), encoding="utf-8")
    assert previous_track_counts(f) == {"startups": 99, "eu": 3}
    assert previous_track_counts(tmp_path / "absent.json") == {}
