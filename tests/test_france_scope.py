"""Tests for France, DOM-TOM, and V.I.E abroad scoping."""

from __future__ import annotations

import json
from pathlib import Path

from notifier_telegram import classify_domains, classify_zone
from sources.matcher import compute_compatibility
from sources.startups_tech import (
    _evaluate_candidate,
    is_domtom_location,
    is_france_location,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_is_france_location_keeps_france_and_domtom_and_rejects_foreign():
    assert is_france_location("Paris, France") is True
    assert is_france_location("Toulouse (FR)") is True
    assert is_france_location("Grenoble, Auvergne-Rhône-Alpes") is True
    assert is_france_location("Bourbourg, Hauts-de-France") is True
    assert is_france_location("Bordeaux") is True
    assert is_france_location("Massy, France") is True
    assert is_france_location("Ajaccio, France") is True
    assert is_france_location("Saint-Denis (La Réunion)") is True
    assert is_france_location("Fort-de-France (MQ)") is True
    assert is_france_location("Barcelona; Berlin; London; Munich; Paris") is True

    assert is_france_location("Munich, Germany") is False
    assert is_france_location("Zurich, Switzerland") is False
    assert is_france_location("London, United Kingdom") is False
    assert is_france_location("Madrid, Spain") is False
    assert is_france_location("Toronto, Canada") is False
    assert is_france_location("Paris, TX") is False
    assert is_france_location("Paris, Texas, USA") is False
    assert is_france_location("Abu Dhabi") is False
    assert is_france_location("Nijmegen, Netherlands") is False


def test_is_domtom_location_identifies_overseas_and_corsica():
    assert is_domtom_location("Saint-Denis (La Réunion)") is True
    assert is_domtom_location("Fort-de-France, Martinique") is True
    assert is_domtom_location("Baie-Mahault (GP)") is True
    assert is_domtom_location("Ajaccio, France") is True
    assert is_domtom_location("Nouméa, Nouvelle-Calédonie") is True

    assert is_domtom_location("Paris, France") is False
    assert is_domtom_location("Toulouse (FR)") is False


def test_classify_zone_separates_france_domtom_and_europe(make_offer):
    fr = make_offer(track="startups", location="Toulouse (FR)")
    corse = make_offer(track="startups", location="Ajaccio, France")
    reunion = make_offer(track="islands", location="Saint-Denis (Réunion)")
    vie_es = make_offer(track="vie", location="BARCELONE, ESPAGNE")

    assert classify_zone(fr) == "🇫🇷 France (Métropole)"
    assert classify_zone(corse) == "🏝️ Îles françaises & ZNI"
    assert classify_zone(reunion) == "🏝️ Îles françaises & ZNI"
    assert classify_zone(vie_es) == "🇪🇺 Europe & Institutions"


def test_france_offer_gets_full_zero_visa_score(make_offer):
    offer = make_offer(
        uid="startups:fr:1",
        track="startups",
        title="Ingénieur Commande Moteur Simulink (H/F)",
        company="Verkor",
        location="Grenoble, France",
        score=80,
        matched_keywords=["simulink", "commande moteur", "power electronics"],
    )
    zone = classify_zone(offer)
    _, _, dom_keys = classify_domains(offer)
    chance, reasons = compute_compatibility(offer, zone, dom_keys)
    assert zone == "🇫🇷 France (Métropole)"
    assert chance >= 80
    assert any("France (0 visa)" in r for r in reasons)


def test_evaluate_candidate_enforces_france_only_and_routes_domtom(scorer):
    foreign = _evaluate_candidate(
        uid="startups:test:de",
        source="Test",
        title="Power Electronics Engineer",
        company="Test GmbH",
        location="Munich, Germany",
        url="https://example.com/de",
        tag="Test",
        full_desc="Power electronics, MATLAB/Simulink, inverter, motor control.",
        remote=False,
        contract="CDI",
        min_score=30,
        exclude_us=True,
        scorer=scorer,
        france_only=True,
    )
    assert foreign is None

    fr = _evaluate_candidate(
        uid="startups:test:fr",
        source="Test",
        title="Ingénieur Électronique de Puissance (H/F)",
        company="Test SAS",
        location="Toulouse, France",
        url="https://example.com/fr",
        tag="Test",
        full_desc="Conception convertisseur de puissance, MATLAB/Simulink, onduleur.",
        remote=False,
        contract="CDI",
        min_score=30,
        exclude_us=True,
        scorer=scorer,
        france_only=True,
    )
    assert fr is not None
    assert fr.track == "startups"
    assert fr.track_label == "🇫🇷 France"

    corse = _evaluate_candidate(
        uid="startups:test:corse",
        source="Test",
        title="Ingénieur Énergie & Automatisme (H/F)",
        company="Test SAS",
        location="Ajaccio, France",
        url="https://example.com/corse",
        tag="Test",
        full_desc="Stockage énergie BESS, contrôle-commande, photovoltaïque, onduleur.",
        remote=False,
        contract="CDI",
        min_score=30,
        exclude_us=True,
        scorer=scorer,
        france_only=True,
    )
    assert corse is not None
    assert corse.track == "islands"
    assert corse.track_label == "🏝️ Îles & ZNI"


def test_config_is_scoped_to_france_domtom_and_vie_abroad():
    cfg = json.loads((ROOT_DIR / "config.json").read_text(encoding="utf-8"))
    tracks = cfg["bot"]["tracks_enabled"]
    assert tracks["vie"] is True
    assert tracks["islands"] is True
    assert tracks["startups"] is True
    assert tracks["eu"] is False

    st = cfg["startups"]
    assert st["france_only"] is True
    assert st["adzuna_countries"] == ["fr"]
    assert st["enable_arbeitnow"] is False
    assert st["enable_france_travail"] is True
    assert st["personio_boards"] == []
