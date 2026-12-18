"""Track 4: Tech startups & scale-ups (Greenhouse, Ashby, and WTTJ) in control, power, robotics & energy."""

from __future__ import annotations

import json
import re
import urllib.error
from typing import Any

from .models import JobOffer, clean_ws, http_get, http_post_json, strip_accents
from .scorer import ProfileScorer

WTTJ_ALGOLIA_URL = "https://csekhvms53-dsn.algolia.net/1/indexes/*/queries"
WTTJ_HEADERS = {
    "x-algolia-application-id": "CSEKHVMS53",
    "x-algolia-api-key": "4bd8f6215d0cc52b26430765769e65a0",
    "Referer": "https://www.welcometothejungle.com/",
    "Origin": "https://www.welcometothejungle.com",
}

STARTUP_TITLE_RE = re.compile(
    r"\b(control|controls|power electronics|inverter|motor|embedded|firmware|"
    r"robotics|mechatronics|gnc|flight control|simulation|simulink|matlab|"
    r"bms|battery|bess|microgrid|energy|powertrain|hardware|hil|sil|systems engineer|"
    r"guidance|navigation|autonomy|autonomous|actuator|drive|dynam)\b",
    re.I,
)

SENIOR_ONLY_RE = re.compile(
    r"\b(senior|sr\.?|lead|staff|principal|distinguished|director|vp|head of|manager|iii|iv|level\s*[345])\b",
    re.I,
)


def _fetch_greenhouse_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    scorer: ProfileScorer,
) -> list[JobOffer]:
    results: list[JobOffer] = []
    try:
        data = json.loads(http_get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"))
    except (urllib.error.URLError, json.JSONDecodeError):
        return results

    for job in data.get("jobs") or []:
        jid = str(job.get("id") or "")
        title = clean_ws(job.get("title") or "")
        if not jid or not title:
            continue
        if scorer.is_excluded_title(title) or SENIOR_ONLY_RE.search(title):
            continue
        if not STARTUP_TITLE_RE.search(strip_accents(title)):
            continue

        loc = clean_ws((job.get("location") or {}).get("name") or "")
        tech_score, matched, warnings = scorer.score_text(title, f"{tag} {loc}")
        # Slight penalty for explicit Senior roles (still keep if exact control/power match!)
        senior_pen = -8 if re.search(r"\b(senior|sr\.?)\b", title, re.I) else 0
        remote = "remote" in loc.lower()
        total = tech_score + 12 + (6 if remote else 0) + senior_pen
        if total < min_score:
            continue

        results.append(
            JobOffer(
                uid=f"startups:gh:{slug}:{jid}",
                track="startups",
                track_label="🚀 Startup Tech",
                source=f"Greenhouse ({company_name})",
                title=title,
                company=company_name,
                location=loc or "International",
                url=str(job.get("absolute_url") or ""),
                score=total,
                company_tag=tag,
                remote=remote,
                matched_keywords=matched[:6],
                warnings=warnings,
            )
        )
    return results


def _fetch_ashby_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    scorer: ProfileScorer,
) -> list[JobOffer]:
    results: list[JobOffer] = []
    try:
        data = json.loads(http_get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}"))
    except (urllib.error.URLError, json.JSONDecodeError):
        return results

    for job in data.get("jobs") or []:
        jid = str(job.get("id") or "")
        title = clean_ws(job.get("title") or "")
        if not jid or not title:
            continue
        if scorer.is_excluded_title(title) or SENIOR_ONLY_RE.search(title):
            continue
        if not STARTUP_TITLE_RE.search(strip_accents(title)):
            continue

        loc = clean_ws(str(job.get("location") or ""))
        remote = bool(job.get("isRemote")) or ("remote" in loc.lower())
        tech_score, matched, warnings = scorer.score_text(title, f"{tag} {loc}")
        senior_pen = -8 if re.search(r"\b(senior|sr\.?)\b", title, re.I) else 0
        total = tech_score + 12 + (6 if remote else 0) + senior_pen
        if total < min_score:
            continue

        results.append(
            JobOffer(
                uid=f"startups:ashby:{slug}:{jid}",
                track="startups",
                track_label="🚀 Startup Tech",
                source=f"Ashby ({company_name})",
                title=title,
                company=company_name,
                location=loc or "International",
                url=str(job.get("jobUrl") or job.get("applyUrl") or ""),
                score=total,
                company_tag=tag,
                remote=remote,
                matched_keywords=matched[:6],
                warnings=warnings,
            )
        )
    return results


def _fetch_wttj_international_startups(min_score: int, scorer: ProfileScorer) -> list[JobOffer]:
    """Query WTTJ for non-France startups/scale-ups in control/power/simulink/robotics."""
    results: list[JobOffer] = []
    seen: set[str] = set()
    queries = ["simulink", "power electronics", "control engineer", "motor control", "robotics embedded", "bess microgrid"]
    # Focus outside mainland France (international startups)
    facet = 'facetFilters=[["offices.country_code:-FR"]]'

    for q in queries:
        try:
            data = http_post_json(
                WTTJ_ALGOLIA_URL,
                {
                    "requests": [{
                        "indexName": "wttj_jobs_production_fr",
                        "params": f"query={q}&hitsPerPage=20&{facet}",
                    }]
                },
                headers=WTTJ_HEADERS,
            )
            hits = data["results"][0].get("hits") or []
        except (urllib.error.URLError, KeyError, IndexError):
            continue

        for h in hits:
            oid = str(h.get("objectID") or "")
            if not oid or oid in seen:
                continue
            seen.add(oid)

            title = clean_ws(h.get("name") or "")
            if scorer.is_excluded_title(title) or SENIOR_ONLY_RE.search(title):
                continue
            if not STARTUP_TITLE_RE.search(strip_accents(title)):
                continue

            org = h.get("organization") or {}
            nb_emp = org.get("nb_employees")
            # Keep startups/scale-ups/PMEs (< 500 employees)
            if nb_emp and int(nb_emp) > 500:
                continue

            body = " ".join(str(h.get(k) or "") for k in ("summary", "profile"))
            tech_score, matched, warnings = scorer.score_text(title, body)
            remote = str(h.get("remote") or "") in ("partial", "fulltime")
            total = tech_score + 12 + (6 if remote else 0)
            if total < min_score:
                continue

            offices = h.get("offices") or []
            loc = ", ".join(
                f"{o.get('city') or ''} ({o.get('country_code') or ''})" for o in offices[:2]
            )
            url = f"https://www.welcometothejungle.com/fr/companies/{org.get('slug')}/jobs/{h.get('slug')}"

            results.append(
                JobOffer(
                    uid=f"startups:wttj:{oid}",
                    track="startups",
                    track_label="🚀 Startup Tech",
                    source="Welcome to the Jungle",
                    title=title,
                    company=clean_ws(org.get("name") or ""),
                    location=loc or "International",
                    url=url,
                    score=total,
                    company_tag=f"Startup / PME ({nb_emp}p)" if nb_emp else "Startup / PME",
                    remote=remote,
                    duration_or_contract=str(h.get("contract_type") or ""),
                    matched_keywords=matched[:6],
                    warnings=warnings,
                )
            )
    return results


def _fetch_lever_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    scorer: ProfileScorer,
) -> list[JobOffer]:
    results: list[JobOffer] = []
    try:
        data = json.loads(http_get(f"https://api.lever.co/v0/postings/{slug}?mode=json"))
    except (urllib.error.URLError, json.JSONDecodeError):
        return results
    if not isinstance(data, list):
        return results

    for job in data:
        jid = str(job.get("id") or "")
        title = clean_ws(job.get("text") or "")
        if not jid or not title:
            continue
        if scorer.is_excluded_title(title) or SENIOR_ONLY_RE.search(title):
            continue
        if not STARTUP_TITLE_RE.search(strip_accents(title)):
            continue

        cats = job.get("categories") or {}
        loc = clean_ws(str(cats.get("location") or ""))
        desc = clean_ws(str(job.get("descriptionPlain") or ""))[:1500]
        remote = "remote" in loc.lower() or "hybrid" in str(job.get("workplaceType") or "").lower()
        tech_score, matched, warnings = scorer.score_text(title, f"{tag} {loc} {desc}")
        total = tech_score + 12 + (6 if remote else 0)
        if total < min_score:
            continue

        results.append(
            JobOffer(
                uid=f"startups:lever:{slug}:{jid}",
                track="startups",
                track_label="🚀 Startup Tech",
                source=f"Lever ({company_name})",
                title=title,
                company=company_name,
                location=loc or "International",
                url=str(job.get("hostedUrl") or ""),
                score=total,
                company_tag=tag,
                remote=remote,
                matched_keywords=matched[:6],
                warnings=warnings,
                summary=desc[:200],
            )
        )
    return results


def fetch_startup_offers(config: dict[str, Any], scorer: ProfileScorer) -> list[JobOffer]:
    st_cfg = config.get("startups", {})
    min_score = int(st_cfg.get("min_score", 36))
    offers: list[JobOffer] = []

    for b in st_cfg.get("greenhouse_boards", []):
        offers.extend(_fetch_greenhouse_board(b["name"], b["slug"], b.get("tag", "Startup"), min_score, scorer))
    for b in st_cfg.get("ashby_boards", []):
        offers.extend(_fetch_ashby_board(b["name"], b["slug"], b.get("tag", "Startup"), min_score, scorer))
    for b in st_cfg.get("lever_boards", []):
        offers.extend(_fetch_lever_board(b["name"], b["slug"], b.get("tag", "Startup"), min_score, scorer))
    offers.extend(_fetch_wttj_international_startups(min_score, scorer))
    return offers
