"""Track 4: Tech startups & scale-ups (Greenhouse, Ashby, Lever, WTTJ) with full-description analysis."""

from __future__ import annotations

import json
import re
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .models import (
    JobOffer,
    clean_ws,
    extract_jobposting_jsonld,
    http_get,
    http_post_json,
    strip_accents,
    strip_html,
)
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
    r"guidance|navigation|autonomy|autonomous|actuator|drive|dynam|electrical)\b",
    re.I,
)

SENIOR_ONLY_RE = re.compile(
    r"\b(senior|sr\.?|lead|staff|principal|distinguished|director|vp|head of|manager|iii|iv|level\s*[345])\b",
    re.I,
)


def _should_reject_plc_body(title: str, body: str, matched: list[str], scorer: ProfileScorer) -> bool:
    """Reject industrial PLC/cabinet automation roles disguised under generic engineering titles."""
    plc_hits = scorer.detect_plc_signals(title, body)
    if not plc_hits:
        return False
    strong_rd = {
        "simulink", "matlab", "model-based design", "scade", "motor control",
        "commande moteur", "power electronics", "electronique de puissance",
        "power converter", "inverter", "pemfc", "fuel cell", "mpc", "kalman",
        "flight control", "gnc", "hil", "hardware-in-the-loop", "hardware in the loop",
    }
    return not any(k in matched for k in strong_rd)


def _fetch_greenhouse_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    scorer: ProfileScorer,
) -> list[JobOffer]:
    results: list[JobOffer] = []
    try:
        # ?content=true returns the full job description HTML in one single request!
        data = json.loads(http_get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"))
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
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
        full_desc = strip_html(job.get("content") or "")
        body = f"{tag}\n{loc}\n{full_desc}"
        tech_score, matched, warnings = scorer.score_text(title, body, penalize_plc=True)
        if _should_reject_plc_body(title, full_desc, matched, scorer):
            continue
        if scorer.requires_senior_experience(full_desc):
            continue

        remote = "remote" in loc.lower()
        total = tech_score + 12 + (6 if remote else 0)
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
                summary=clean_ws(full_desc)[:220],
                description=full_desc,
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
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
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
        full_desc = clean_ws(job.get("descriptionPlain") or "") or strip_html(job.get("descriptionHtml") or "")
        body = f"{tag}\n{loc}\n{full_desc}"
        tech_score, matched, warnings = scorer.score_text(title, body, penalize_plc=True)
        if _should_reject_plc_body(title, full_desc, matched, scorer):
            continue
        if scorer.requires_senior_experience(full_desc):
            continue

        total = tech_score + 12 + (6 if remote else 0)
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
                duration_or_contract=clean_ws(str(job.get("employmentType") or "")),
                matched_keywords=matched[:6],
                warnings=warnings,
                summary=clean_ws(full_desc)[:220],
                description=full_desc,
            )
        )
    return results


def _fetch_wttj_full_description(url: str) -> str:
    """Fetch full job description + qualifications from a WTTJ offer page's JSON-LD."""
    try:
        page = http_get(url, timeout=12)
        jp = extract_jobposting_jsonld(page)
        if not jp:
            return ""
        parts = [
            strip_html(str(jp.get("description") or "")),
            strip_html(str(jp.get("qualifications") or "")),
            strip_html(str(jp.get("experienceRequirements") or "")),
        ]
        return "\n".join(p for p in parts if p)
    except (urllib.error.URLError, RuntimeError):
        return ""


def _fetch_wttj_international_startups(min_score: int, scorer: ProfileScorer) -> list[JobOffer]:
    """Query WTTJ for non-France startups/scale-ups and fetch full job descriptions concurrently."""
    candidates: list[tuple[dict[str, Any], str]] = []
    seen: set[str] = set()
    queries = ["simulink", "power electronics", "control engineer", "motor control", "robotics embedded", "bess microgrid"]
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
        except (urllib.error.URLError, RuntimeError, KeyError, IndexError):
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
            if nb_emp and int(nb_emp) > 500:
                continue

            url = f"https://www.welcometothejungle.com/fr/companies/{org.get('slug')}/jobs/{h.get('slug')}"
            candidates.append((h, url))

    # Concurrently fetch full WTTJ descriptions for all candidate offers
    urls = [u for _, u in candidates]
    with ThreadPoolExecutor(max_workers=6) as pool:
        full_descs = dict(zip(urls, pool.map(_fetch_wttj_full_description, urls)))

    results: list[JobOffer] = []
    for h, url in candidates:
        oid = str(h.get("objectID") or "")
        title = clean_ws(h.get("name") or "")
        org = h.get("organization") or {}
        nb_emp = org.get("nb_employees")

        algolia_txt = "\n".join(str(h.get(k) or "") for k in ("summary", "profile") if h.get(k))
        page_txt = full_descs.get(url, "")
        full_desc = "\n".join(part for part in (algolia_txt, page_txt) if part).strip()

        tech_score, matched, warnings = scorer.score_text(title, full_desc, penalize_plc=True)
        if _should_reject_plc_body(title, full_desc, matched, scorer):
            continue
        if scorer.requires_senior_experience(full_desc):
            continue

        remote = str(h.get("remote") or "") in ("partial", "fulltime")
        total = tech_score + 12 + (6 if remote else 0)
        if total < min_score:
            continue

        offices = h.get("offices") or []
        loc = ", ".join(
            f"{o.get('city') or ''} ({o.get('country_code') or ''})" for o in offices[:2]
        )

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
                summary=clean_ws(full_desc)[:220],
                description=full_desc,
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
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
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

        # Extract 100% of Lever text: descriptionPlain + all requirement lists + additionalPlain
        desc_parts = [
            clean_ws(str(job.get("descriptionPlain") or "")),
            clean_ws(str(job.get("openingPlain") or "")),
        ]
        for lst in job.get("lists") or []:
            if isinstance(lst, dict):
                heading = clean_ws(str(lst.get("text") or ""))
                content = strip_html(str(lst.get("content") or ""))
                if heading or content:
                    desc_parts.append(f"{heading}\n{content}".strip())
        add_plain = clean_ws(str(job.get("additionalPlain") or ""))
        if add_plain:
            desc_parts.append(add_plain)
        full_desc = "\n".join(p for p in desc_parts if p)

        remote = "remote" in loc.lower() or "hybrid" in str(job.get("workplaceType") or "").lower()
        tech_score, matched, warnings = scorer.score_text(title, f"{tag}\n{loc}\n{full_desc}", penalize_plc=True)
        if _should_reject_plc_body(title, full_desc, matched, scorer):
            continue
        if scorer.requires_senior_experience(full_desc):
            continue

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
                summary=clean_ws(full_desc)[:220],
                description=full_desc,
            )
        )
    return results


def fetch_startup_offers(config: dict[str, Any], scorer: ProfileScorer) -> list[JobOffer]:
    st_cfg = config.get("startups", {})
    min_score = int(st_cfg.get("min_score", 36))

    tasks: list[tuple[Any, tuple[Any, ...]]] = []
    for b in st_cfg.get("greenhouse_boards", []):
        tasks.append((_fetch_greenhouse_board, (b["name"], b["slug"], b.get("tag", "Startup"), min_score, scorer)))
    for b in st_cfg.get("ashby_boards", []):
        tasks.append((_fetch_ashby_board, (b["name"], b["slug"], b.get("tag", "Startup"), min_score, scorer)))
    for b in st_cfg.get("lever_boards", []):
        tasks.append((_fetch_lever_board, (b["name"], b["slug"], b.get("tag", "Startup"), min_score, scorer)))
    tasks.append((_fetch_wttj_international_startups, (min_score, scorer)))

    offers: list[JobOffer] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(fn, *args) for fn, args in tasks]
        for fut in futures:
            try:
                offers.extend(fut.result())
            except Exception:
                continue
    return offers
