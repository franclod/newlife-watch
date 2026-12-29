"""Tests for US exclusion, Rust+RL/EW penalties, and Gemini LLM cache/analyzer."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from sources.classifier import classify_domains, classify_zone
from sources.llm_analyzer import analyze_offers_with_llm, content_fingerprint
from sources.matcher import compute_compatibility
from sources.startups_tech import is_us_location


def test_is_us_location_filters_us_and_keeps_europe_canada_nz():
    assert is_us_location("San Francisco, California, USA") is True
    assert is_us_location("Washington, DC") is True
    assert is_us_location("Austin, TX") is True
    assert is_us_location("Remote US") is True
    assert is_us_location("Long Beach, California") is True

    assert is_us_location("Munich, Germany") is False
    assert is_us_location("Zurich, Switzerland") is False
    assert is_us_location("Auckland, New Zealand") is False
    assert is_us_location("London, United Kingdom") is False
    assert is_us_location("Toronto, Canada") is False
    assert is_us_location("Munich; Washington, DC") is False


def test_matcher_penalizes_rust_rl_and_electronic_warfare(make_offer):
    rust_rl = make_offer(
        title="Software Engineer - Autonomous Air Systems",
        location="Berlin, Germany",
        description="Bridge Python-based reinforcement learning agents with Rust runtime systems for low-latency inference.",
    )
    z1 = classify_zone(rust_rl)
    _, _, dk1 = classify_domains(rust_rl)
    c1, r1 = compute_compatibility(rust_rl, z1, dk1)
    assert c1 <= 42
    assert any("Rust + RL" in r for r in r1)

    ew = make_offer(
        title="Systems Engineer (EW)",
        location="Munich, Germany",
        description="Electronic warfare systems engineering.",
    )
    z2 = classify_zone(ew)
    _, _, dk2 = classify_domains(ew)
    c2, r2 = compute_compatibility(ew, z2, dk2)
    # Guerre électronique : domaine visé, plus de plafond ni de malus
    assert c2 > 45
    assert any("Domaine visé : RF" in r for r in r2)
    assert not any(r.startswith("⚠️") and "électronique" in r for r in r2)


def test_llm_analyzer_uses_cache_and_never_reanalyzes_unchanged_offer(tmp_path: Path, make_offer, monkeypatch):
    cache_file = tmp_path / "llm_cache.json"
    o1 = make_offer(uid="eu:test:1", title="Control Engineer - Reaction Wheels", location="Berlin, Germany")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")

    fake_gemini_resp = json.dumps({
        "candidates": [{
            "content": {
                "parts": [{
                    "text": json.dumps({
                        "results": [{
                            "uid": "eu:test:1",
                            "keep": True,
                            "chance_pct": 88,
                            "domain_key": "auto_simulink",
                            "summary_fr": "Conception d'algorithmes de commande et simulation pour roues à réaction spatiales.",
                            "fit_reasons": ["✓ CV : Commande moteur & simulation", "✓ Berlin (0 visa UE)"],
                        }]
                    })
                }]
            }
        }]
    }).encode("utf-8")

    with patch("sources.llm_analyzer.http_request", return_value=fake_gemini_resp) as mock_http:
        res1, hits1, new1 = analyze_offers_with_llm([o1], cache_file)
        assert hits1 == 0
        assert new1 == 1
        assert res1["eu:test:1"]["chance_pct"] == 88
        assert res1["eu:test:1"]["fp"] == content_fingerprint(o1)
        assert mock_http.call_count == 1
        called_url = mock_http.call_args.args[0]
        called_headers = mock_http.call_args.kwargs["headers"]
        assert "fake-test-key" not in called_url
        assert called_headers["x-goog-api-key"] == "fake-test-key"

        # Second run with identical offer must hit cache and make ZERO API calls!
        res2, hits2, new2 = analyze_offers_with_llm([o1], cache_file)
        assert hits2 == 1
        assert new2 == 0
        assert res2["eu:test:1"]["summary_fr"].startswith("Conception")
        assert mock_http.call_count == 1


def test_llm_analyzer_falls_back_to_secondary_model_on_404(tmp_path: Path, make_offer, monkeypatch):
    import io
    import urllib.error

    cache_file = tmp_path / "llm_cache.json"
    o1 = make_offer(uid="eu:test:fallback", title="Motor Control Engineer", location="Munich, Germany")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")

    err_404 = urllib.error.HTTPError("https://generativelanguage.googleapis.com/v1beta/models/old", 404, "Not Found", {}, io.BytesIO(b"{}"))
    ok_resp = json.dumps({
        "candidates": [{
            "content": {
                "parts": [{
                    "text": json.dumps({
                        "results": [{
                            "uid": "eu:test:fallback",
                            "keep": True,
                            "chance_pct": 91,
                            "domain_key": "auto_simulink",
                            "summary_fr": "Commande moteur PMSM en Simulink.",
                            "fit_reasons": ["✓ CV : Commande moteur PMSM"],
                        }]
                    })
                }]
            }
        }]
    }).encode("utf-8")

    with patch("sources.llm_analyzer.http_request", side_effect=[err_404, ok_resp]) as mock_http:
        res, hits, new = analyze_offers_with_llm([o1], cache_file)
        assert hits == 0
        assert new == 1
        assert res["eu:test:fallback"]["chance_pct"] == 91
        assert mock_http.call_count == 2
