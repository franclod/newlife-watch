"""Tests for downvote reasons, vote fingerprinting, and Gemini preference synthesis."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from sources.feedback import (
    apply_app_votes,
    export_public_votes,
    preferences_prompt_section,
    resolve_votes,
    votes_fingerprint,
)
from sources.preferences_analyzer import (
    render_preferences_markdown,
    update_preferences_if_needed,
)


def _sample_jobs_by_uid() -> dict[str, dict]:
    return {
        "eu:1": {
            "uid": "eu:1",
            "title": "Motor Control & Simulink Engineer",
            "company": "AeroDrive",
            "location": "Toulouse, France",
            "chance_pct": 84,
            "track": "startups",
            "primary_domain": "Automatique / Simulink",
            "remote": True,
            "summary_fr": "Conception de lois de commande PMSM sous Simulink.",
            "fit_reasons": ["✓ Commande moteur", "✓ France"],
            "matched_keywords": ["simulink", "pmsm"],
        },
        "eu:2": {
            "uid": "eu:2",
            "title": "Field Commissioning PLC Engineer",
            "company": "IndusCorp",
            "location": "Lille, France",
            "chance_pct": 55,
            "track": "startups",
            "primary_domain": "Automatisme / PLC",
            "remote": False,
            "summary_fr": "Mise en service sur site d'armoires automates.",
            "fit_reasons": ["⚠️ Déplacements fréquents"],
            "matched_keywords": ["plc", "scada"],
        },
    }


def test_apply_app_votes_supports_reasons_and_rich_metadata(tmp_path: Path):
    store = {"votes": {}}
    jobs = _sample_jobs_by_uid()

    changed = apply_app_votes(
        store,
        {
            "eu:1": "up",
            "eu:2": {"vote": "down", "reason": "domain"},
        },
        jobs_by_uid=jobs,
    )
    assert changed == 2

    resolved = resolve_votes(store, jobs_by_uid=jobs)
    assert resolved["eu:1"]["vote"] == "up"
    assert "reason" not in resolved["eu:1"]
    assert resolved["eu:1"]["summary_fr"] == "Conception de lois de commande PMSM sous Simulink."
    assert resolved["eu:2"]["vote"] == "down"
    assert resolved["eu:2"]["reason"] == "domain"

    # Changing only the reason counts as a change and updates the fingerprint
    fp1 = votes_fingerprint(resolved)
    changed_reason = apply_app_votes(
        store,
        {"eu:2": {"vote": "down", "reason": "location"}},
        jobs_by_uid=jobs,
    )
    assert changed_reason == 1
    resolved2 = resolve_votes(store, jobs_by_uid=jobs)
    assert resolved2["eu:2"]["reason"] == "location"
    assert votes_fingerprint(resolved2) != fp1

    # Export public votes keeps `votes` map and adds `reasons`
    out = tmp_path / "votes.json"
    export_public_votes(out, resolved2)
    exported = json.loads(out.read_text(encoding="utf-8"))
    assert exported["votes"] == {"eu:1": "up", "eu:2": "down"}
    assert exported["reasons"] == {"eu:2": "location"}


def test_preferences_prompt_section_includes_rules_and_downvote_reason():
    store = {"votes": {}}
    jobs = _sample_jobs_by_uid()
    apply_app_votes(
        store,
        {"eu:1": "up", "eu:2": {"vote": "down", "reason": "location"}},
        jobs_by_uid=jobs,
    )
    resolved = resolve_votes(store, jobs_by_uid=jobs)
    prompt = preferences_prompt_section(
        resolved,
        preferences_profile={
            "scoring_rules": ["Prioriser la R&D commande moteur / Simulink en France."],
        },
    )
    assert "Règles synthétisées à partir de ses votes" in prompt
    assert "Prioriser la R&D commande moteur / Simulink en France." in prompt
    assert "[motif : Lieu / zone]" in prompt


def test_update_preferences_if_needed_runs_once_per_fingerprint_and_writes_files(
    tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    store = {"votes": {}}
    jobs = _sample_jobs_by_uid()
    apply_app_votes(
        store,
        {"eu:1": "up", "eu:2": {"vote": "down", "reason": "domain"}},
        jobs_by_uid=jobs,
    )
    resolved = resolve_votes(store, jobs_by_uid=jobs)

    fake_gemini = {
        "likes_patterns": ["Postes R&D commande moteur et Simulink en France avec télétravail."],
        "dislikes_patterns": ["Postes terrain de mise en service automates / armoires."],
        "scoring_rules": ["Valoriser les rôles R&D Simulink/commande moteur en PME/scale-up."],
        "per_offer": [
            {"uid": "eu:1", "takeaway_fr": "Cœur de cible : commande PMSM sous Simulink avec télétravail."},
            {"uid": "eu:2", "takeaway_fr": "Rejetée pour le domaine (mise en service PLC terrain)."},
        ],
    }

    profile_path = tmp_path / "preferences_profile.json"
    summary_path = tmp_path / "preferences_summary.md"

    with patch("sources.preferences_analyzer._call_gemini_preferences", return_value=fake_gemini) as mock_call:
        profile, updated = update_preferences_if_needed(
            resolved, profile_path, summary_path
        )
        assert updated is True
        assert mock_call.call_count == 1
        assert profile["votes_fingerprint"] == votes_fingerprint(resolved)
        assert profile_path.exists()
        assert summary_path.exists()

        md = summary_path.read_text(encoding="utf-8")
        assert "## Ce qui te convient (👍)" in md
        assert "## Ce qui ne te convient pas (👎)" in md
        assert "## Détail offre par offre" in md
        assert "Motif : Domaine / métier" in md
        assert "Cœur de cible : commande PMSM sous Simulink" in md

        # Second call with identical votes makes ZERO Gemini calls
        profile2, updated2 = update_preferences_if_needed(
            resolved, profile_path, summary_path
        )
        assert updated2 is False
        assert mock_call.call_count == 1
        assert profile2["votes_fingerprint"] == profile["votes_fingerprint"]


def test_update_preferences_handles_gemini_failure_gracefully(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    store = {"votes": {}}
    jobs = _sample_jobs_by_uid()
    apply_app_votes(store, {"eu:1": "up"}, jobs_by_uid=jobs)
    resolved = resolve_votes(store, jobs_by_uid=jobs)

    errors: list[str] = []
    with patch("sources.preferences_analyzer._call_gemini_preferences", side_effect=RuntimeError("boom")):
        profile, updated = update_preferences_if_needed(
            resolved,
            tmp_path / "p.json",
            tmp_path / "p.md",
            errors=errors,
        )
    assert updated is False
    assert profile == {}
    assert errors and "Synthèse des préférences IA indisponible" in errors[0]


def test_render_preferences_markdown():
    profile = {
        "updated_at": "2026-12-25T18:00:00+00:00",
        "vote_counts": {"up": 1, "down": 1},
        "likes_patterns": ["R&D <Simulink>"],
        "dislikes_patterns": ["Terrain & câblage"],
        "scoring_rules": ["Privilégier R&D"],
        "per_offer": [
            {
                "uid": "eu:1",
                "vote": "up",
                "title": "Control & Power <Junior>",
                "company": "Acme",
                "location": "Toulouse",
                "takeaway_fr": "Bon fit R&D",
            }
        ],
    }
    md = render_preferences_markdown(profile)
    assert "R&D <Simulink>" in md
    assert "Control & Power <Junior>" in md
