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
    format_preferences_telegram_message,
    render_preferences_markdown,
    update_preferences_if_needed,
)


def _sample_jobs_by_uid() -> dict[str, dict]:
    return {
        "eu:1": {
            "uid": "eu:1",
            "title": "Motor Control & Simulink Engineer",
            "company": "AeroDrive",
            "location": "Munich, Germany",
            "chance_pct": 84,
            "track": "startups",
            "primary_domain": "Automatique / Simulink",
            "remote": True,
            "summary_fr": "Conception de lois de commande PMSM sous Simulink.",
            "fit_reasons": ["✓ Commande moteur", "✓ UE"],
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
    store = {"last_update_id": 0, "votes": {}}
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

    resolved = resolve_votes(store, {}, jobs_by_uid=jobs)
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
    resolved2 = resolve_votes(store, {}, jobs_by_uid=jobs)
    assert resolved2["eu:2"]["reason"] == "location"
    assert votes_fingerprint(resolved2) != fp1

    # Export public votes keeps legacy `votes` map and adds `reasons`
    out = tmp_path / "votes.json"
    export_public_votes(out, resolved2)
    exported = json.loads(out.read_text(encoding="utf-8"))
    assert exported["votes"] == {"eu:1": "up", "eu:2": "down"}
    assert exported["reasons"] == {"eu:2": "location"}


def test_preferences_prompt_section_includes_rules_and_downvote_reason():
    store = {"last_update_id": 0, "votes": {}}
    jobs = _sample_jobs_by_uid()
    apply_app_votes(
        store,
        {"eu:1": "up", "eu:2": {"vote": "down", "reason": "location"}},
        jobs_by_uid=jobs,
    )
    resolved = resolve_votes(store, {}, jobs_by_uid=jobs)
    prompt = preferences_prompt_section(
        resolved,
        preferences_profile={
            "scoring_rules": ["Prioriser la R&D commande moteur / Simulink en Europe."],
        },
    )
    assert "Règles synthétisées à partir de ses votes" in prompt
    assert "Prioriser la R&D commande moteur / Simulink en Europe." in prompt
    assert "[motif : Lieu / zone]" in prompt


def test_update_preferences_if_needed_runs_once_per_fingerprint_and_writes_files(
    tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    store = {"last_update_id": 0, "votes": {}}
    jobs = _sample_jobs_by_uid()
    apply_app_votes(
        store,
        {"eu:1": "up", "eu:2": {"vote": "down", "reason": "domain"}},
        jobs_by_uid=jobs,
    )
    resolved = resolve_votes(store, {}, jobs_by_uid=jobs)

    fake_gemini = {
        "likes_patterns": ["Postes R&D commande moteur et Simulink en Europe avec télétravail."],
        "dislikes_patterns": ["Postes terrain de mise en service automates / armoires."],
        "scoring_rules": ["Valoriser les rôles R&D Simulink/commande moteur en PME/scale-up UE."],
        "per_offer": [
            {"uid": "eu:1", "takeaway_fr": "Cœur de cible : commande PMSM sous Simulink avec télétravail."},
            {"uid": "eu:2", "takeaway_fr": "Rejetée pour le domaine (mise en service PLC terrain)."},
        ],
    }

    profile_path = tmp_path / "preferences_profile.json"
    summary_path = tmp_path / "preferences_summary.md"

    with patch("sources.preferences_analyzer._call_gemini_preferences", return_value=fake_gemini) as mock_call:
        profile, updated, tg_msg = update_preferences_if_needed(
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

        assert "Préférences affinées" in tg_msg
        assert "Domaine / métier" in tg_msg

        # Second call with identical votes makes ZERO Gemini calls
        profile2, updated2, tg_msg2 = update_preferences_if_needed(
            resolved, profile_path, summary_path
        )
        assert updated2 is False
        assert tg_msg2 == ""
        assert mock_call.call_count == 1
        assert profile2["votes_fingerprint"] == profile["votes_fingerprint"]


def test_update_preferences_handles_gemini_failure_gracefully(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    store = {"last_update_id": 0, "votes": {}}
    jobs = _sample_jobs_by_uid()
    apply_app_votes(store, {"eu:1": "up"}, jobs_by_uid=jobs)
    resolved = resolve_votes(store, {}, jobs_by_uid=jobs)

    errors: list[str] = []
    with patch("sources.preferences_analyzer._call_gemini_preferences", side_effect=RuntimeError("boom")):
        profile, updated, tg_msg = update_preferences_if_needed(
            resolved,
            tmp_path / "p.json",
            tmp_path / "p.md",
            errors=errors,
        )
    assert updated is False
    assert tg_msg == ""
    assert profile == {}
    assert errors and "Synthèse des préférences IA indisponible" in errors[0]


def test_render_markdown_and_telegram_escape_html():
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
                "location": "Munich",
                "takeaway_fr": "Bon fit R&D",
            }
        ],
    }
    md = render_preferences_markdown(profile)
    assert "R&D <Simulink>" in md
    tg = format_preferences_telegram_message(profile)
    assert "R&amp;D &lt;Simulink&gt;" in tg
    assert "Control &amp; Power &lt;Junior&gt;" in tg
