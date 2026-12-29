"""Tests for full-description HTML/JSON-LD extraction and hidden-requirement detection."""

from __future__ import annotations

from sources.classifier import classify_domains, classify_zone
from sources.matcher import compute_compatibility
from sources.models import extract_jobposting_jsonld, strip_html


def test_strip_html_handles_double_escaped_greenhouse_payload():
    raw = "&lt;p&gt;Build &lt;strong&gt;Simulink&lt;/strong&gt; &amp;amp; motor control.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;5+ years experience&lt;/li&gt;&lt;/ul&gt;"
    clean = strip_html(raw)
    assert "Simulink" in clean
    assert "motor control" in clean
    assert "5+ years experience" in clean
    assert "<" not in clean


def test_extract_jobposting_jsonld_parses_schema_org_block():
    html = """
    <html><head>
    <script type="application/ld+json">
    {"@context":"https://schema.org","@type":"JobPosting","title":"Ingénieur Énergie","description":"<p>Stockage BESS &amp; solaire</p>"}
    </script></head><body></body></html>
    """
    jp = extract_jobposting_jsonld(html)
    assert jp["title"] == "Ingénieur Énergie"
    assert "Stockage BESS & solaire" in strip_html(jp["description"])


def test_requires_senior_experience_catches_hidden_5plus_years_and_keeps_junior_ranges(scorer):
    assert scorer.requires_senior_experience("Qualifications: 5+ years of industry experience in power electronics.") is True
    assert scorer.requires_senior_experience("Minimum of 7 years of professional experience required.") is True
    assert scorer.requires_senior_experience("Expérience minimum de 6 ans en électronique de puissance.") is True
    # Junior / open ranges and company history must NOT be rejected
    assert scorer.requires_senior_experience("2-5 years of experience in Simulink motor control.") is False
    assert scorer.requires_senior_experience("1 to 5 years experience welcome, recent graduates encouraged.") is False
    assert scorer.requires_senior_experience("Founded over 12 years ago, our team is growing.") is False


def test_matcher_detects_hidden_itar_and_no_sponsorship_from_full_description(make_offer):
    offer = make_offer(
        company="Generic US Robotics Inc",
        location="Boston, MA",
        description="To conform to U.S. Government export regulations (ITAR), applicant must be a U.S. Person.",
    )
    zone = classify_zone(offer)
    _, _, dom_keys = classify_domains(offer)
    chance, reasons = compute_compatibility(offer, zone, dom_keys)
    assert any("ITAR" in r or "sponsorship" in r for r in reasons)
    assert chance <= 55


def test_matcher_detects_hidden_fpga_and_phd_in_full_description(make_offer):
    fpga_offer = make_offer(
        title="Embedded Systems Engineer",
        location="Munich, Germany",
        matched_keywords=["embedded", "c++"],
        summary="Build embedded modules.",
        description="Requirements: Must have hands-on experience with FPGA, VHDL, and Vivado synthesis.",
    )
    zone = classify_zone(fpga_offer)
    _, _, dom_keys = classify_domains(fpga_offer)
    chance, reasons = compute_compatibility(fpga_offer, zone, dom_keys)
    # FPGA : domaine visé, détecté dans la fiche mais sans malus ni plafond
    assert chance > 42
    assert any("Domaine visé : FPGA" in r for r in reasons)

    phd_offer = make_offer(
        title="Control Systems Engineer",
        location="Zurich, Switzerland",
        description="Qualifications: PhD required in control theory or robotics.",
    )
    z2 = classify_zone(phd_offer)
    _, _, dk2 = classify_domains(phd_offer)
    c2, r2 = compute_compatibility(phd_offer, z2, dk2)
    assert c2 <= 45
    assert any("PhD" in r for r in r2)
