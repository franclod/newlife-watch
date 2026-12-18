"""Pure CV-to-offer compatibility & hiring probability matcher (engineering-job-matcher)."""

from __future__ import annotations

from .models import JobOffer, strip_accents

US_ITAR_OR_DEFENSE_COMPANIES = (
    "cesiumastro", "impulse space", "e-space", "turion space",
    "leolabs", "chaos industries", "radiant nuclear", "anduril",
    "shield ai", "saronic", "archer",
)


def compute_compatibility(
    o: JobOffer,
    zone: str,
    dom_keys: set[str],
) -> tuple[int, list[str]]:
    """Estimate realistic match & hiring probability (12-95%) from CV profile + eligibility.

    Enforces strict separation between Control Theory (Automatique / Motor Control / Simulink)
    and Industrial PLC Automation (kept only on French Islands / ZNI), and caps offers that
    explicitly require hard skills absent from the CV (FPGA/VHDL, RF/microwave, pure fluid/CAD).
    """
    reasons: list[str] = []
    title_low = strip_accents(o.title)
    comp_low = strip_accents(o.company)
    tag_low = strip_accents(o.company_tag)
    loc_low = strip_accents(o.location)

    # 1. Direct CV skill fit (up to 45 pts) — STRICT separation between Automatique and PLC!
    cv_pts = 0
    cv_hits: list[str] = []
    if "auto_simulink" in dom_keys:
        cv_pts += 26
        cv_hits.append("Automatique / Simulink")
    if "power" in dom_keys:
        cv_pts += 24
        cv_hits.append("Élec. de puissance")
    if "embedded" in dom_keys:
        cv_pts += 16
        cv_hits.append("Embarqué / C++")
    if "modeling" in dom_keys:
        cv_pts += 15
        cv_hits.append("Modélisation R&D")
    if "energy" in dom_keys:
        cv_pts += 14
        cv_hits.append("Énergie / PEMFC / BESS")
    if "robotics" in dom_keys:
        cv_pts += 12
        cv_hits.append("Robotique / Mécatronique")
    if "plc_islands" in dom_keys:
        cv_pts += 16
        cv_hits.append("Automatisme / Armoires (ZNI)")
    cv_pts = min(cv_pts, 45)
    if cv_hits:
        reasons.append(f"✓ CV : {' + '.join(cv_hits[:2])}")

    # 2. Visa / administrative accessibility (up to 30 pts, or negative for US ITAR/H-1B)
    visa_pts = 0
    if o.track == "islands":
        visa_pts = 30
        reasons.append("✓ Territoire FR (0 visa)")
    elif o.track == "vie":
        visa_pts = 28
        reasons.append("✓ V.I.E (visa géré Business France)")
    elif o.track == "eu":
        visa_pts = 26
        reasons.append("✓ État membre UE / Recherche (0 visa)")
    elif zone == "🇪🇺 Europe & Institutions":
        visa_pts = 24
        reasons.append("✓ Europe (accès facile)")
    elif any(c in loc_low for c in ("canada", "montreal", "toronto", "australie", "australia", "brisbane", "sydney", "singapour", "singapore", "uk", "london")):
        visa_pts = 10
        reasons.append("~ Visa requis (PVT / sponsor possible)")
    elif zone == "🌎 Amérique du Nord":
        if any(k in comp_low for k in US_ITAR_OR_DEFENSE_COMPANIES) or ("helsing" in comp_low and "washington" in loc_low):
            visa_pts = -24
            reasons.append("⚠️ Visa US + ITAR probable")
        else:
            visa_pts = -12
            reasons.append("⚠️ Visa US (H-1B difficile junior)")
    elif "saudi" in loc_low or "arabie" in loc_low or "king abdullah" in loc_low:
        visa_pts = -6
        reasons.append("~ Expatriation locale (sélectif)")
    else:
        visa_pts = 8

    # 3. Seniority / Early-career fit (up to 15 pts)
    if (
        o.track == "vie"
        or "entry level" in tag_low
        or any(w in title_low for w in ("junior", "graduate", "grae", "grap", "ygt", "entry"))
    ):
        level_pts = 15
        reasons.append("✓ Niveau Jeune Ingénieur")
    elif " ii" in title_low or "expert" in title_low:
        level_pts = 4
    else:
        level_pts = 10

    # 4. Missing CV skill gaps (HONEST reality check + realistic ceiling on blockers)
    gap_pts = 0
    chance_cap = 95
    full_low = strip_accents(f"{o.title} {o.summary} {' '.join(o.matched_keywords)}")

    if any(w in title_low for w in ("fpga", "vhdl", "verilog", "asic", "rtl")):
        gap_pts -= 34
        chance_cap = min(chance_cap, 35)
        reasons.append("⚠️ Exige FPGA/VHDL (absent du CV)")

    if any(w in title_low for w in ("rf ", "radio frequency", "microwave", "antenna", "sy-rf")):
        gap_pts -= 30
        chance_cap = min(chance_cap, 35)
        reasons.append("⚠️ Exige RF/Hyperfréquences (absent du CV)")

    if any(w in title_low for w in ("pcb", "hardware reliability", "hardware engineer")) and "power" not in dom_keys and "auto_simulink" not in dom_keys:
        gap_pts -= 24
        chance_cap = min(chance_cap, 42)
        reasons.append("⚠️ Exige Hardware/PCB pur (hors CV)")

    if any(w in full_low for w in ("mecanique des fluides", "turbomachines", "ventilateurs", "cooling", "refrigeration", "solidworks")) and "auto_simulink" not in dom_keys and "power" not in dom_keys:
        gap_pts -= 38
        chance_cap = min(chance_cap, 28)
        reasons.append("⚠️ Profil Mécanique/Fluides (hors CV)")

    if ("firmware" in title_low or "bare-metal" in title_low) and "auto_simulink" not in dom_keys and "power" not in dom_keys:
        gap_pts -= 16
        reasons.append("⚠️ Firmware bas niveau pur (hors cœur CV)")

    # 5. Languages & company accessibility (up to 10 pts, penalty on unmastered languages)
    extra_pts = 0
    if o.warnings:
        extra_pts -= 22 * len(o.warnings)
        reasons.append(f"⚠️ {', '.join(o.warnings)}")
    else:
        extra_pts += 6

    if any(w in tag_low for w in ("startup", "tpe", "pme", "scale-up")):
        extra_pts += 4

    # Small technical-score nudge (0-4 pts) to break ties cleanly
    nudge = min(4, max(0, (o.score - 30) // 20))
    chance = max(12, min(chance_cap, cv_pts + visa_pts + level_pts + gap_pts + extra_pts + nudge))
    return int(chance), reasons[:4]
