"""Pure CV-to-offer compatibility & hiring probability matcher (engineering-job-matcher)."""

from __future__ import annotations

import re

from .models import JobOffer, strip_accents

US_ITAR_OR_DEFENSE_COMPANIES = (
    "cesiumastro", "impulse space", "e-space", "turion space",
    "leolabs", "chaos industries", "radiant nuclear", "anduril",
    "shield ai", "saronic", "archer",
)

_ITAR_OR_NO_SPONSOR_RE = re.compile(
    r"\b(itar|u\.?s\.?\s*person|us\s+citizen|export\s+control|ear\s+regulated|"
    r"security\s+clearance|active\s+clearance|without\s+(?:visa\s+)?sponsorship|"
    r"not\s+(?:able|eligible)\s+to\s+sponsor|no\s+visa\s+sponsorship|"
    r"cannot\s+sponsor)\b",
    re.I,
)

_PHD_REQUIRED_RE = re.compile(
    r"\b(ph\.?d\.?\s+(?:is\s+)?required|must\s+hold\s+a\s+ph\.?d|doctorate\s+required|"
    r"ph\.?d\.?\s+in\s+[a-z\s]{3,35}\s+required)\b",
    re.I,
)

_FPGA_REQUIRED_IN_BODY_RE = re.compile(
    r"\b(required|must\s+have|strong|proficiency|hands-on|experience\s+(?:with|in))[^.\n]{0,45}"
    r"\b(fpga|vhdl|verilog|systemverilog|vivado|rtl\s+design)\b",
    re.I,
)

_MID_EXP_4Y_RE = re.compile(
    r"(?<![0-3]-)(?<![0-3] to )\b4\+\s*(?:years?|ans)\b[^.\n]{0,45}\b(?:experience|industry|d'experience)\b",
    re.I,
)


def compute_compatibility(
    o: JobOffer,
    zone: str,
    dom_keys: set[str],
) -> tuple[int, list[str]]:
    """Estimate realistic match & hiring probability (12-95%) from full description + CV profile + eligibility.

    Reads the full offer description (`o.description`) when available to detect hidden blockers:
    ITAR / US Person / no visa sponsorship clauses, mandatory FPGA/VHDL, PhD requirements,
    and off-discipline mechanical/fluid requirements.
    """
    reasons: list[str] = []
    title_low = strip_accents(o.title)
    comp_low = strip_accents(o.company)
    tag_low = strip_accents(o.company_tag)
    loc_low = strip_accents(o.location)
    body_low = strip_accents(o.description or o.summary)
    full_low = f"{title_low}\n{body_low}\n{strip_accents(' '.join(o.matched_keywords))}"

    # 1. Direct CV skill fit (up to 45 pts) — Automatique et automatisme PLC restent deux catégories distinctes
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
        cv_hits.append("Automatisme industriel / PLC")
    cv_pts = min(cv_pts, 45)
    if cv_hits:
        reasons.append(f"✓ CV : {' + '.join(cv_hits[:2])}")

    # 2. Visa / administrative accessibility (reads actual ITAR/no-sponsor clauses from full description!)
    visa_pts = 0
    has_itar_or_no_sponsor = bool(_ITAR_OR_NO_SPONSOR_RE.search(body_low))
    if o.track == "islands":
        visa_pts = 30
        reasons.append("✓ Territoire FR / DOM-TOM (0 visa)")
    elif zone == "🇫🇷 France (Métropole)":
        visa_pts = 30
        reasons.append("✓ France (0 visa)")
    elif o.track == "vie":
        visa_pts = 28
        reasons.append("✓ V.I.E (visa géré Business France)")
    elif o.track == "eu":
        visa_pts = 26
        reasons.append("✓ État membre UE / Recherche (0 visa)")
    elif any(c in loc_low for c in ("united kingdom", "royaume-uni", ", uk", "(uk)", "london", "londres", "manchester", "cambridge, uk")):
        visa_pts = 10
        reasons.append("~ Visa UK requis (Skilled Worker)")
    elif zone == "🇪🇺 Europe & Institutions":
        visa_pts = 24
        reasons.append("✓ Europe (accès facile)")
    elif any(c in loc_low for c in ("canada", "montreal", "toronto", "australie", "australia", "brisbane", "sydney", "singapour", "singapore")):
        visa_pts = 10
        reasons.append("~ Visa requis (PVT / sponsor possible)")
    elif zone == "🌎 Amérique du Nord":
        if (
            has_itar_or_no_sponsor
            or any(k in comp_low for k in US_ITAR_OR_DEFENSE_COMPANIES)
            or ("helsing" in comp_low and "washington" in loc_low)
        ):
            visa_pts = -26
            reasons.append("⚠️ Visa US + ITAR / Sans sponsorship")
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
    elif _MID_EXP_4Y_RE.search(body_low):
        level_pts = 2
        reasons.append("⚠️ Demande 4+ ans d'XP dans la fiche")
    else:
        level_pts = 10

    # 4. Missing CV skill gaps (HONEST reality check on BOTH title and full description!)
    gap_pts = 0
    chance_cap = 95

    # FPGA / VHDL et RF / hyperfréquences / radar / guerre électronique : domaines que le
    # candidat veut découvrir. Pas d'expérience, mais ni malus ni plafond : simple mention.
    if any(w in title_low for w in ("fpga", "vhdl", "verilog", "asic", "rtl")) or _FPGA_REQUIRED_IN_BODY_RE.search(body_low):
        reasons.append("✓ Domaine visé : FPGA / VHDL (à découvrir)")

    if any(w in title_low for w in ("rf ", "radio frequency", "microwave", "antenna", "sy-rf", "radar", "hyperfrequence")) \
            or re.search(r"\b(ew|electronic warfare|guerre electronique)\b", title_low):
        reasons.append("✓ Domaine visé : RF / radar / guerre électronique (à découvrir)")

    if _PHD_REQUIRED_RE.search(body_low):
        gap_pts -= 18
        chance_cap = min(chance_cap, 45)
        reasons.append("⚠️ Doctorat (PhD) exigé dans la fiche")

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

    if re.search(r"\b(armament|armement)\b", title_low):
        gap_pts -= 28
        chance_cap = min(chance_cap, 45)
        reasons.append("⚠️ Armement (hors cœur CV)")

    if "reinforcement learning" in body_low and "rust" in body_low and "motor control" not in body_low and "power electronics" not in body_low:
        gap_pts -= 28
        chance_cap = min(chance_cap, 42)
        reasons.append("⚠️ Exige Rust + RL / IA (hors CV)")

    # 5. Languages & company accessibility (up to 10 pts, penalty on unmastered languages)
    extra_pts = 0
    if o.warnings:
        extra_pts -= 22 * len(o.warnings)
        reasons.append(f"⚠️ {', '.join(o.warnings)}")
    else:
        extra_pts += 6

    if any(w in tag_low for w in ("startup", "tpe", "pme", "scale-up")):
        extra_pts += 4

    nudge = min(4, max(0, (o.score - 30) // 20))
    chance = max(12, min(chance_cap, cv_pts + visa_pts + level_pts + gap_pts + extra_pts + nudge))
    return int(chance), reasons[:4]
