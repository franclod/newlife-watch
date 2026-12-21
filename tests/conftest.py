"""Shared pytest fixtures for NewLife Watch backend tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from sources.models import JobOffer
from sources.scorer import ProfileScorer

ROOT_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def app_config() -> dict[str, Any]:
    return json.loads((ROOT_DIR / "config.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def scorer(app_config: dict[str, Any]) -> ProfileScorer:
    return ProfileScorer(app_config["scoring"])


@pytest.fixture
def make_offer():
    """Factory fixture producing clean JobOffer instances for unit/regression tests."""

    def _factory(**overrides: Any) -> JobOffer:
        defaults: dict[str, Any] = {
            "uid": "test:1",
            "track": "startups",
            "track_label": "🚀 Startup Tech",
            "source": "UnitTest",
            "title": "Motor Control & Power Electronics Engineer",
            "company": "Acme Drive",
            "location": "Munich, Germany",
            "url": "https://example.com/job/1",
            "score": 80,
            "summary": "Simulink vector control MTPA power electronics inverter",
            "company_tag": "Startup / PME (120p)",
            "compensation": "",
            "remote": False,
            "duration_or_contract": "CDI",
            "matched_keywords": ["simulink", "motor control", "power electronics"],
            "warnings": [],
        }
        defaults.update(overrides)
        return JobOffer(**defaults)

    return _factory


@pytest.fixture(autouse=True)
def fake_candidate_profile(monkeypatch):
    """Le profil réel vit dans le secret GitHub CANDIDATE_PROFILE : les tests en utilisent un factice."""
    monkeypatch.setenv("CANDIDATE_PROFILE", "Profil de test : jeune ingénieur en automatique.")
