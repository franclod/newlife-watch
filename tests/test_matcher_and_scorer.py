"""Anti-regression tests for engineering-job-matcher rules, scorer, and compatibility."""

from __future__ import annotations

import pytest

from sources.classifier import classify_domains, classify_zone
from sources.matcher import compute_compatibility


@pytest.mark.parametrize(
    "title",
    [
        "Senior Power Electronics Engineer",
        "Sr. Control Systems Engineer",
        "Staff Firmware Engineer",
        "Principal Systems Engineer",
        "Lead Motor Control Engineer",
        "Robotics DFM Engineer",
        "Purple Teaming Engineer - Embedded Security",
        "Lean Systems Engineer",
        "Perception Software Engineer, Autonomous Driving",
        "AI Research Engineer - Robotics",
        "Chassis Electronics Architect",
        "Technical Specialist, Battery Safety",
        "Electromechanical Engineer & Support Coordinator",
        "Cooling System Mechanical Engineer",
    ],
)
def test_excluded_titles_are_rejected(scorer, title: str):
    assert scorer.is_excluded_title(title) is True


@pytest.mark.parametrize(
    "title",
    [
        "Power Electronics Engineer (Pulsed Power)",
        "Flight Control Systems Engineer",
        "VIE Ingénieur Mobilité Électrique (H/F)",
        "Hardware-in-the-loop Simulation Engineer",
        "Ingénieur Commande Moteur Simulink",
    ],
)
def test_valid_junior_rd_titles_are_not_excluded(scorer, title: str):
    assert scorer.is_excluded_title(title) is False


def test_industrial_plc_automation_is_no_longer_penalized(scorer):
    """L'automatisme industriel (PLC) n'a plus de malus : c'est une catégorie à part."""
    score, matched, warnings = scorer.score_text(
        "Controls Engineer - Industrial Systems",
        "Programming Siemens S7-1500 PLC with TIA Portal and WinCC SCADA for electrical cabinets.",
        penalize_plc=True,
    )
    assert score >= 38  # passe le seuil le plus exigeant (startups)
    assert "plc" in matched
    assert warnings == []


def test_plc_offer_lands_in_its_own_category(make_offer):
    from sources.classifier import classify_domains

    offer = make_offer(title="Automaticien Siemens S7", matched_keywords=["plc", "tia portal"])
    label, hashtags, keys = classify_domains(offer)
    assert "plc_islands" in keys
    assert "#AutomatismePLC" in hashtags


def test_language_alerts_are_removed(scorer):
    _, _, warnings = scorer.score_text(
        "Motor Control Engineer", "Fluent German required. Japanese JLPT N2 indispensable. Simulink."
    )
    assert warnings == []


def test_scorer_penalizes_fluid_mechanics_and_turbomachines(scorer):
    score, _, _ = scorer.score_text(
        "Ingénieur Essais Ventilateurs & Turbomachines",
        "Bonne base en mécanique des fluides, turbomachines, assemblage SolidWorks et simulation.",
        penalize_plc=True,
    )
    assert score <= 0


def test_scorer_rewards_control_theory_and_power_electronics(scorer):
    score, matched, warnings = scorer.score_text(
        "Motor Control & Power Electronics Engineer",
        "MATLAB/Simulink model-based design, MTPA/MTPV vector control, PMSM/SynRM inverter, HIL.",
        penalize_plc=True,
    )
    assert score >= 70
    assert "simulink" in matched
    assert "power electronics" in matched
    assert warnings == []


def test_cern_fpga_role_is_no_longer_capped(make_offer):
    offer = make_offer(
        uid="eu:cern:fpga",
        track="eu",
        title="Electronics Engineer for FPGA Development Project (TE-MSC-2026)",
        company="CERN",
        location="Geneva, ch",
        score=74,
        company_tag="Entry Level",
        matched_keywords=["power electronics", "fpga", "vhdl", "embedded"],
    )
    zone = classify_zone(offer)
    _, _, dom_keys = classify_domains(offer)
    chance, reasons = compute_compatibility(offer, zone, dom_keys)

    assert chance > 35
    assert any("Domaine visé : FPGA" in r for r in reasons)
    assert not any("absent du CV" in r for r in reasons)


def test_vie_europe_power_electronics_scores_high_chance(make_offer):
    offer = make_offer(
        uid="vie:yego",
        track="vie",
        title="VIE Ingénieur Mobilité Électrique (H/F)",
        company="YEGO",
        location="BARCELONE, ESPAGNE",
        score=82,
        matched_keywords=["power electronics", "embedded", "mobilite electrique"],
    )
    zone = classify_zone(offer)
    _, _, dom_keys = classify_domains(offer)
    chance, reasons = compute_compatibility(offer, zone, dom_keys)

    assert zone == "🇪🇺 Europe & Institutions"
    assert chance >= 85
    assert any("V.I.E" in r for r in reasons)


def test_us_itar_defense_company_is_heavily_penalized(make_offer):
    offer = make_offer(
        uid="startups:cesium",
        track="startups",
        title="Power Electronics Engineer",
        company="CesiumAstro",
        location="El Segundo (US)",
        score=120,
        matched_keywords=["simulink", "power electronics", "control theory"],
    )
    zone = classify_zone(offer)
    _, _, dom_keys = classify_domains(offer)
    chance, reasons = compute_compatibility(offer, zone, dom_keys)

    assert zone == "🌎 Amérique du Nord"
    assert chance <= 50
    assert any("ITAR" in r for r in reasons)


def test_hil_role_classifies_under_auto_simulink(make_offer):
    offer = make_offer(
        title="Power Systems Engineer, Hardware in the Loop",
        summary="Build real-time hardware-in-the-loop simulation rigs.",
        matched_keywords=["hardware in the loop", "power systems"],
    )
    _, _, dom_keys = classify_domains(offer)
    assert "auto_simulink" in dom_keys


def test_zone_regex_does_not_misclassify_casablanca_or_suwon_as_us(make_offer):
    casa = make_offer(location="CASABLANCA, MAROC")
    suwon = make_offer(location="SUWON, COREE DU SUD")
    assert classify_zone(casa) == "🌍 Afrique, Moyen-Orient & Autres"
    assert classify_zone(suwon) == "🌏 Asie & Océanie"


@pytest.mark.parametrize(
    "title",
    [
        "Motor Controller Software Engineer",
        "Controller Design Engineer - Flight Control",
        "Power Quality Engineer",
        "Ingénieur Qualité de l'énergie / Power Quality",
        "Gate Driver Design Engineer",
        "Motor Driver Firmware Engineer",
        "Power Stage Design Engineer",
        "Ingénieur conception étage de puissance (Power Stage)",
        "Communication Systems Engineer",
        "Commercial Vehicle Powertrain Control Engineer",
        "CERN Junior Fellow - Power Converters",
        "Ingénieur maintenance automatismes",
        "Field Service Engineer - PLC & SCADA",
        "Substation Protection Engineer",
        "Automation Engineer - Production Equipment",
        "Ingénieur Performance Industrielle Automatisme",
        "Commissioning Engineer BESS",
        "Automaticien",
        "RF Engineer",
        "Radar Systems Engineer",
        "FPGA Engineer",
    ],
)
def test_relevant_titles_are_not_excluded_anymore(scorer, title: str):
    assert scorer.is_excluded_title(title) is False


@pytest.mark.parametrize(
    "title",
    [
        "Financial Controller",
        "Business Controller Europe",
        "Contrôleur de gestion",
        "Quality Engineer",
        "Ingénieur Qualité Fournisseur",
        "Senior Power Quality Engineer",
        "Truck Driver",
        "Chauffeur livreur",
        "Stage - Ingénieur Électronique de Puissance",
        "Stagiaire Automatique",
        "Chargé de communication",
        "Brand Ambassador",
        "Technical Fellow - Power Electronics",
        "Technicien de maintenance",
        "Sales Engineer",
        "Commercial Sédentaire",
        "Thermal Engineer",
    ],
)
def test_irrelevant_titles_are_still_excluded(scorer, title: str):
    assert scorer.is_excluded_title(title) is True


def test_rf_role_is_no_longer_penalized(scorer):
    score, matched, _ = scorer.score_text(
        "RF Engineer", "RF front-end design, antenna integration, microwave and radar systems."
    )
    assert score >= 38
    assert "radar" in matched
