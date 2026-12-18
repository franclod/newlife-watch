"""Track 3: European institutions & research organizations (CERN, ESA, EASA, EPSO)."""

from __future__ import annotations

import html as html_lib
import json
import re
import urllib.error
from typing import Any

from .models import JobOffer, clean_ws, http_get, strip_accents
from .scorer import ProfileScorer


EU_TECH_TITLE_RE = re.compile(
    r"\b(control|controls|power|electrical|electronics|embedded|firmware|software|"
    r"robotics|gnc|flight|avionics|simulation|modelling|modeling|systems|"
    r"energy|propulsion|mechatronics|guidance|navigation|research|engineer|scientist|"
    r"physicist|algorithm|signal|fpga|administrator|ad5|ad6|ad7|cast)\b",
    re.I,
)


def _fetch_cern_detail_text(pid: str) -> str:
    """Fetch full CERN SmartRecruiters job description to distinguish Control Theory/Power from PLC/cabinets."""
    try:
        raw = http_get(
            f"https://api.smartrecruiters.com/v1/companies/CERN/postings/{pid}",
            headers={"Accept": "application/json"},
            timeout=12,
        )
        d = json.loads(raw)
        sec = (d.get("jobAd") or {}).get("sections") or {}
        parts = [
            (sec.get("jobDescription") or {}).get("text") or "",
            (sec.get("qualifications") or {}).get("text") or "",
        ]
        txt = re.sub(r"<[^>]+>", " ", " ".join(parts))
        return clean_ws(html_lib.unescape(txt))
    except (urllib.error.URLError, json.JSONDecodeError):
        return ""


from concurrent.futures import ThreadPoolExecutor

def _fetch_cern(min_score: int, scorer: ProfileScorer) -> list[JobOffer]:
    results: list[JobOffer] = []
    candidates: list[dict[str, Any]] = []
    offset = 0
    limit = 100
    while True:
        try:
            body = http_get(
                f"https://api.smartrecruiters.com/v1/companies/CERN/postings?limit={limit}&offset={offset}",
                headers={"Accept": "application/json"},
            )
            data = json.loads(body)
        except (urllib.error.URLError, json.JSONDecodeError):
            break

        items = data.get("content") or []
        for item in items:
            pid = str(item.get("id") or "")
            title = clean_ws(item.get("name") or "")
            if not pid or scorer.is_excluded_title(title):
                continue
            if not EU_TECH_TITLE_RE.search(strip_accents(title)):
                continue
            candidates.append(item)

        offset += limit
        if not items or offset >= int(data.get("totalFound") or 0):
            break

    # Fetch full CERN job descriptions concurrently (~1-2s total) to cleanly separate
    # Control Theory / Power Electronics / FPGA R&D from PLC / Siemens S7 / electrical cabinets!
    pids = [str(c.get("id")) for c in candidates]
    with ThreadPoolExecutor(max_workers=8) as pool:
        details = dict(zip(pids, pool.map(_fetch_cern_detail_text, pids)))

    for item in candidates:
        pid = str(item.get("id") or "")
        title = clean_ws(item.get("name") or "")
        dept = clean_ws((item.get("department") or {}).get("label") or "")
        exp = clean_ws((item.get("experienceLevel") or {}).get("label") or "")
        detail_txt = details.get(pid, "")

        plc_hits = scorer.detect_plc_signals(title, detail_txt)
        tech_score, matched, warnings = scorer.score_text(
            title, f"{dept} {exp} {detail_txt}", penalize_plc=True
        )
        # Strictly reject Siemens S7 / TIA Portal / PLC-based industrial automation roles at CERN
        if any(k in plc_hits for k in ("siemens s7", "s7-1500", "s7-1200", "tia portal", "unicos", "plc-based")):
            continue
        if plc_hits and not any(
            k in matched
            for k in (
                "simulink", "matlab", "power electronics", "pulsed power",
                "power converter", "motor control", "fpga", "vhdl", "verilog",
                "mpc", "kalman", "control law", "gnc",
            )
        ):
            continue

        early_bonus = 12 if (
            "grae" in title.lower()
            or "grap" in title.lower()
            or "graduate" in title.lower()
            or "junior" in title.lower()
            or "early career" in exp.lower()
        ) else 0
        total = tech_score + early_bonus
        if total < min_score:
            continue

        loc_obj = item.get("location") or {}
        loc = clean_ws(f"{loc_obj.get('city') or 'Genève'}, {loc_obj.get('country') or 'Suisse'}")
        url = f"https://jobs.smartrecruiters.com/CERN/{pid}"

        results.append(
            JobOffer(
                uid=f"eu:cern:{pid}",
                track="eu",
                track_label="🇪🇺 Europe & Recherche",
                source="CERN",
                title=title,
                company="CERN",
                location=loc,
                url=url,
                score=total,
                company_tag=f"Recherche Internationale ({exp or 'CERN'})",
                duration_or_contract=clean_ws((item.get("typeOfEmployment") or {}).get("label") or ""),
                matched_keywords=matched[:6],
                warnings=warnings,
                summary=detail_txt[:220],
            )
        )

    return results


def _fetch_successfactors_site(
    site_key: str,
    org_name: str,
    base_url: str,
    min_score: int,
    scorer: ProfileScorer,
) -> list[JobOffer]:
    results: list[JobOffer] = []
    try:
        page = http_get(f"{base_url}/search/?q=")
    except urllib.error.URLError:
        return results

    seen: set[str] = set()
    for path, raw_title in re.findall(r'href="(/job/[^"]+)"[^>]*>([^<]+)<', page):
        title = clean_ws(html_lib.unescape(raw_title))
        if not title or path in seen:
            continue
        seen.add(path)
        if scorer.is_excluded_title(title):
            continue
        t_low = title.lower()
        if "national" in t_low and "trainee" in t_low and "french" not in t_low:
            continue
        if not EU_TECH_TITLE_RE.search(strip_accents(title)):
            continue

        city_match = re.match(r"^/job/([A-Za-zÀ-ÿ]+)-", path)
        loc = city_match.group(1) if city_match else "Europe"
        id_match = re.search(r"/(\d+)/?$", path)
        jid = id_match.group(1) if id_match else path

        tech_score, matched, warnings = scorer.score_text(title, f"{org_name} aerospace space engineering")
        ygt_bonus = 15 if any(w in t_low for w in ("ygt", "young graduate", "junior", "graduate")) else 0
        total = tech_score + ygt_bonus
        if total < min_score:
            continue

        results.append(
            JobOffer(
                uid=f"eu:{site_key}:{jid}",
                track="eu",
                track_label="🇪🇺 Europe & Recherche",
                source=org_name,
                title=title,
                company=org_name,
                location=loc,
                url=f"{base_url}{path}",
                score=total,
                company_tag=f"Agence Européenne ({org_name})",
                matched_keywords=matched[:6],
                warnings=warnings,
            )
        )

    return results


def _fetch_epso(always_include_ad: bool) -> list[JobOffer]:
    """Monitor EPSO EU Careers open-for-application page for new AD5/CAST/EU competitions."""
    results: list[JobOffer] = []
    try:
        page = http_get("https://eu-careers.europa.eu/en/job-opportunities/open-for-application")
    except urllib.error.URLError:
        return results

    seen: set[str] = set()
    pattern = re.compile(
        r'href="(/en/job-opportunities/(?!in-progress|closed|open-for-application)[^"]+)"[^>]*>([^<]{5,180})<',
        re.I,
    )
    for path, raw_title in pattern.findall(page):
        title = clean_ws(html_lib.unescape(raw_title))
        if not title or path in seen:
            continue
        seen.add(path)
        t_low = title.lower()
        is_ad_or_cast = any(k in t_low for k in ("ad5", "ad 5", "ad6", "ad7", "administrator", "administrateur", "cast", "engineer", "scientific", "research", "energy", "digital", "space", "transport"))
        if always_include_ad or is_ad_or_cast:
            results.append(
                JobOffer(
                    uid=f"eu:epso:{path}",
                    track="eu",
                    track_label="🇪🇺 Europe & Recherche",
                    source="EPSO (Institutions UE)",
                    title=title,
                    company="Institutions Européennes (EPSO)",
                    location="Bruxelles / Luxembourg / UE",
                    url=f"https://eu-careers.europa.eu{path}",
                    score=65 if is_ad_or_cast else 45,
                    company_tag="Concours / Sélection UE",
                    matched_keywords=["epso", "institutions ue"],
                )
            )

    return results


def fetch_eu_institution_offers(config: dict[str, Any], scorer: ProfileScorer) -> list[JobOffer]:
    eu_cfg = config.get("eu_institutions", {})
    min_score = int(eu_cfg.get("min_score", 25))
    always_ad = bool(eu_cfg.get("always_include_epso_ad", True))

    offers: list[JobOffer] = []
    offers.extend(_fetch_cern(min_score, scorer))
    offers.extend(_fetch_successfactors_site("esa", "ESA", "https://jobs.esa.int", min_score, scorer))
    offers.extend(_fetch_successfactors_site("easa", "EASA", "https://careers.easa.europa.eu", min_score, scorer))
    offers.extend(_fetch_epso(always_ad))
    return offers
