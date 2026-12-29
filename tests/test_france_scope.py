"""Tests for France, DOM-TOM, and V.I.E abroad scoping."""

from __future__ import annotations

import json
from pathlib import Path

from sources.classifier import classify_domains, classify_zone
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
    tracks = cfg["watch"]["tracks_enabled"]
    assert tracks["vie"] is True
    assert tracks["islands"] is True
    assert tracks["startups"] is True
    assert tracks["eu"] is False

    st = cfg["startups"]
    assert st["france_only"] is True
    assert st["exclude_esn"] is True
    assert st["exclude_large_corps"] is True
    assert st["max_employees"] <= 600
    assert st["adzuna_countries"] == ["fr"]
    assert st["enable_arbeitnow"] is False
    assert st["enable_france_travail"] is True
    assert st["personio_boards"] == []
    assert any(b["slug"] == "delair" for b in st["teamtailor_boards"])
    assert any(b["slug"] == "maiaspace" for b in st["recruitee_boards"])
    assert any(b["name"] == "Ascendance" for b in st["taleez_career_pages"])


def test_esn_exclusion_blocks_capgemini_cs_exalt_without_blocking_startups(scorer):
    from sources.startups_tech import compile_company_patterns, format_salary_range, toulouse_geo_bonus

    cfg = json.loads((ROOT_DIR / "config.json").read_text(encoding="utf-8"))
    esn_pats = compile_company_patterns(cfg["vie"]["esn_names"])

    for esn in ("Capgemini", "ALTEN", "Groupe SII", "CS", "eXalt", "Link Consulting", "Groupe INGELIANCE", "Step Up", "ELSYS Design"):
        res = _evaluate_candidate(
            uid=f"startups:test:{esn}",
            source="Test",
            title="Ingénieur Commande Moteur Simulink",
            company=esn,
            location="Toulouse, France",
            url="https://example.com/esn",
            tag="Test",
            full_desc="Simulink motor control power electronics.",
            remote=False,
            contract="CDI",
            min_score=30,
            exclude_us=True,
            scorer=scorer,
            france_only=True,
            exclude_esn=True,
            esn_patterns=esn_pats,
        )
        assert res is None, f"ESN {esn} should be excluded"

    # Legitimate startups whose names contain 'cs' (e.g. Robotics/Dynamics) must NOT be blocked
    for startup in ("Stanley Robotics", "EasyMile", "Ascendance", "Delair", "Loft Orbital", "Harmattan AI"):
        res = _evaluate_candidate(
            uid=f"startups:test:{startup}",
            source="Test",
            title="eDrive Power Electronics Engineer",
            company=startup,
            location="Labège, Toulouse, France",
            url="https://example.com/ok",
            tag="Startup",
            full_desc="Power electronics, Simulink, inverter, motor control.",
            remote=False,
            contract="CDI",
            min_score=30,
            exclude_us=True,
            scorer=scorer,
            france_only=True,
            compensation=format_salary_range(45000, 52000),
            toulouse_bonus=16,
            occitanie_bonus=8,
            exclude_esn=True,
            esn_patterns=esn_pats,
        )
        assert res is not None, f"Startup {startup} must not be excluded"
        assert res.compensation == "45–52 k€/an"

    assert toulouse_geo_bonus("Labège, France") == 16
    assert toulouse_geo_bonus("Bordeaux, Nouvelle-Aquitaine, France") == 16
    assert toulouse_geo_bonus("Mérignac, France") == 16
    assert toulouse_geo_bonus("Montpellier, Occitanie") == 16
    assert toulouse_geo_bonus("Clapiers, France") == 16
    assert toulouse_geo_bonus("Aix-en-Provence, France") == 12
    assert toulouse_geo_bonus("Paris, France") == 0

