"""Avis 👍 / 👎 depuis la Web App : enregistrement, export public et affinage IA."""

from __future__ import annotations

import json
from pathlib import Path

from sources.feedback import (
    apply_app_votes,
    export_public_votes,
    load_votes,
    preferences_prompt_section,
    resolve_votes,
    vote_key,
    vote_stats,
)
from watch import run_vote_collection


def test_votes_feed_prompt_stats_and_public_file(tmp_path: Path):
    jobs_by_uid = {
        "startups:1": {
            "uid": "startups:1",
            "title": "Ingénieur Commande Moteur",
            "company": "Acme",
            "location": "Toulouse",
            "chance_pct": 85,
        },
        "startups:2": {
            "uid": "startups:2",
            "title": "Technicien SAV",
            "company": "OtherCo",
            "location": "Paris",
            "chance_pct": 60,
        },
    }
    store = {"votes": {}}
    apply_app_votes(store, {"startups:1": "up", "startups:2": "down"}, jobs_by_uid=jobs_by_uid)
    resolved = resolve_votes(store, jobs_by_uid=jobs_by_uid)

    section = preferences_prompt_section(resolved)
    assert "aimées 👍" in section and "Ingénieur Commande Moteur" in section
    assert "rejetées 👎" in section and "Technicien SAV" in section
    assert vote_stats(resolved) == {"up": 1, "down": 1, "avg_chance_up": 85.0, "avg_chance_down": 60.0}

    out = tmp_path / "votes.json"
    export_public_votes(out, resolved)
    assert json.loads(out.read_text(encoding="utf-8")) == {"votes": {"startups:1": "up", "startups:2": "down"}}
    assert preferences_prompt_section({}) == ""


def test_load_votes_defaults_cleanly(tmp_path: Path):
    assert load_votes(tmp_path / "absent.json") == {"votes": {}}


def test_apply_app_votes_stores_metadata_and_supports_clear():
    store = {"votes": {}}
    jobs_by_uid = {
        "startups:gh:1": {
            "uid": "startups:gh:1",
            "title": "Motor Control Engineer",
            "company": "Acme Drives",
            "location": "Toulouse (FR)",
            "chance_pct": 88,
        },
        "startups:gh:2": {
            "uid": "startups:gh:2",
            "title": "Sales Engineer",
            "company": "OtherCo",
            "location": "Paris (FR)",
            "chance_pct": 40,
        },
    }

    changed = apply_app_votes(
        store,
        {"startups:gh:1": "up", "startups:gh:2": "down", "bad:val": "maybe"},
        jobs_by_uid=jobs_by_uid,
    )
    assert changed == 2
    resolved = resolve_votes(store)
    assert set(resolved) == {"startups:gh:1", "startups:gh:2"}
    assert resolved["startups:gh:1"]["title"] == "Motor Control Engineer"
    assert resolved["startups:gh:1"]["chance_pct"] == 88
    assert vote_stats(resolved) == {"up": 1, "down": 1, "avg_chance_up": 88.0, "avg_chance_down": 40.0}

    prompt = preferences_prompt_section(resolved)
    assert "Motor Control Engineer" in prompt and "Sales Engineer" in prompt

    # Annulation d'un vote depuis la Web App
    cleared = apply_app_votes(store, {"startups:gh:2": ""})
    assert cleared == 1
    resolved_after = resolve_votes(store)
    assert set(resolved_after) == {"startups:gh:1"}


def test_run_vote_collection_applies_web_app_votes(tmp_path: Path, monkeypatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "jobs.json").write_text(
        json.dumps({
            "jobs": [{
                "uid": "vie:999",
                "title": "VIE Power Electronics Engineer",
                "company": "VoltCo",
                "location": "Madrid, Espagne",
                "chance_pct": 91,
            }]
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("APP_VOTES_JSON", json.dumps({"vie:999": "up"}))

    rc = run_vote_collection(tmp_path)
    assert rc == 0

    saved_state = load_votes(tmp_path / "state" / "votes.json")
    assert saved_state["votes"][vote_key("vie:999")]["vote"] == "up"
    assert saved_state["votes"][vote_key("vie:999")]["title"] == "VIE Power Electronics Engineer"

    public_votes = json.loads((tmp_path / "docs" / "votes.json").read_text(encoding="utf-8"))
    assert public_votes == {"votes": {"vie:999": "up"}}
