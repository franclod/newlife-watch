"""API contract tests for docs/jobs.json and public-repo zero-PII guardrails."""

from __future__ import annotations

import json
import re
from pathlib import Path

from watch import export_web_app_json

ROOT_DIR = Path(__file__).resolve().parent.parent

REQUIRED_JOB_FIELDS = {
    "uid", "track", "track_label", "source", "title", "company",
    "location", "zone", "primary_domain", "domain_keys", "hashtags",
    "url", "score", "chance_pct", "fit_reasons", "remote",
    "matched_keywords", "warnings", "first_seen",
}


def test_export_web_app_json_produces_valid_v2_contract(tmp_path: Path, make_offer):
    out_file = tmp_path / "jobs.json"
    offers = [
        make_offer(uid="vie:1", track="vie", location="BARCELONE, ESPAGNE", score=90),
        make_offer(uid="startups:2", track="startups", location="Munich, Germany", score=75),
    ]
    export_web_app_json(offers, {"vie:1": "2026-12-18T00:00:00+00:00"}, out_file)

    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["schema_version"] == 2
    assert data["count"] == 2
    assert "stats" in data
    assert data["stats"]["by_track"] == {"startups": 1, "vie": 1}
    assert len(data["jobs"]) == 2
    for job in data["jobs"]:
        assert REQUIRED_JOB_FIELDS.issubset(job.keys())
        assert 12 <= job["chance_pct"] <= 95


def test_public_docs_contain_no_personal_identifiers():
    # Guard against accidentally committing personal email addresses or CV paths into public docs/
    email_re = re.compile(r"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    for rel in ("docs/index.html", "docs/jobs.json", "config.json"):
        text = (ROOT_DIR / rel).read_text(encoding="utf-8")
        assert email_re.search(text) is None, f"Unexpected email found in {rel}"
        assert ".docx" not in text.lower(), f"CV filename reference found in {rel}"
