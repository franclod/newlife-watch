"""Track 4: European & non-US career sites (Greenhouse, Ashby, Lever, Personio, Workable) + EU job boards."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .http_client import http_request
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
    r"\b(control|controls|commande|automatique|power electronics|electronique de puissance|"
    r"inverter|onduleur|converter|convertisseur|motor|moteur|embedded|embarque|firmware|"
    r"robotics|robotique|mechatronics|mecatronique|gnc|aocs|flight control|simulation|"
    r"simulink|matlab|bms|battery|batterie|bess|microgrid|energy|energie|powertrain|"
    r"hardware|hil|sil|systems engineer|guidance|navigation|autonomy|autonomous|"
    r"actuator|drive|dynam|electrical|electrique|electronics|electronique|propulsion|fuel cell)\b",
    re.I,
)

SENIOR_ONLY_RE = re.compile(
    r"\b(senior|sr\.?|lead|staff|principal|distinguished|director|vp|head of|manager|"
    r"iii|iv|level\s*[345]|architect|technical specialist)\b",
    re.I,
)

_US_LOC_RE = re.compile(
    r"(\bunited states\b|\busa\b|\(us\)|,\s*us\b|\betats-unis\b|\bremote\s+us\b|"
    r"\bcalifornia\b|\btexas\b|\bwashington,?\s*d\.?c\.?\b|\bnew york\b|\bboston\b|"
    r"\bsan francisco\b|\bsunnyvale\b|\bsan jose\b|\bmountain view\b|\bpalo alto\b|"
    r"\blong beach\b|\bhuntington beach\b|\bel segundo\b|\bhollister\b|\bvirginia\b|"
    r"\bwallops\b|\bmiddle river\b|\blittleton\b|\bphoenix\b|\bpittsburgh\b|\baustin\b|"
    r"\bseattle\b|\bdetroit\b|\bchicago\b|\bmiami\b|\bnewark\b|\bsan carlos\b|"
    r"(?:,\s*|-\s*)(?:ca|ny|tx|fl|ga|il|co|wa|ma|nv|az|or|nc|mi|nj|pa|oh|va|ut|md|nm|al)\b)",
    re.I,
)


def is_us_location(loc: str) -> bool:
    """Return True if the job location is in the United States (when exclude_us is active)."""
    norm = strip_accents(loc)
    if not norm:
        return False
    # Never confuse Ontario/Canada or New Zealand or Europe with US
    if any(k in norm for k in ("new zealand", "auckland", "mahia", "canada", "toronto", "montreal", "vancouver")):
        return False
    if any(k in norm for k in ("germany", "munich", "berlin", "zurich", "switzerland", "london", "united kingdom", "france", "paris", "spain", "madrid", "barcelona", "norway", "oslo", "moss", "sweden", "netherlands", "italy", "austria", "belgium")):
        # Multi-location jobs that include Europe are kept (e.g. "Munich; Washington, DC")
        return False
    return bool(_US_LOC_RE.search(norm))


def _should_reject_plc_body(title: str, body: str, matched: list[str], scorer: ProfileScorer) -> bool:
    """Plus de rejet : l'automatisme industriel (PLC) est une catégorie à part entière."""
    return False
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


def _evaluate_candidate(
    *,
    uid: str,
    source: str,
    title: str,
    company: str,
    location: str,
    url: str,
    tag: str,
    full_desc: str,
    remote: bool,
    contract: str,
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
) -> JobOffer | None:
    if not title or not url:
        return None
    if exclude_us and is_us_location(location):
        return None
    if scorer.is_excluded_title(title) or SENIOR_ONLY_RE.search(title):
        return None
    if not STARTUP_TITLE_RE.search(strip_accents(title)):
        return None

    body = f"{tag}\n{location}\n{full_desc}"
    tech_score, matched, warnings = scorer.score_text(title, body, penalize_plc=True)
    if _should_reject_plc_body(title, full_desc, matched, scorer):
        return None
    if scorer.requires_senior_experience(full_desc):
        return None

    total = tech_score + 12 + (6 if remote else 0)
    if total < min_score:
        return None

    return JobOffer(
        uid=uid,
        track="startups",
        track_label="🚀 Startup Tech",
        source=source,
        title=title,
        company=company,
        location=location or "Europe",
        url=url,
        score=total,
        company_tag=tag,
        remote=remote,
        duration_or_contract=contract,
        matched_keywords=matched[:6],
        warnings=warnings,
        summary=clean_ws(full_desc)[:220],
        description=full_desc,
    )


def _fetch_greenhouse_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
) -> list[JobOffer]:
    results: list[JobOffer] = []
    try:
        data = json.loads(http_get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"))
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
        return results

    for job in data.get("jobs") or []:
        jid = str(job.get("id") or "")
        title = clean_ws(job.get("title") or "")
        loc = clean_ws((job.get("location") or {}).get("name") or "")
        full_desc = strip_html(job.get("content") or "")
        offer = _evaluate_candidate(
            uid=f"startups:gh:{slug}:{jid}",
            source=f"Greenhouse ({company_name})",
            title=title,
            company=company_name,
            location=loc,
            url=str(job.get("absolute_url") or ""),
            tag=tag,
            full_desc=full_desc,
            remote="remote" in loc.lower(),
            contract="",
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_ashby_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
) -> list[JobOffer]:
    results: list[JobOffer] = []
    try:
        data = json.loads(http_get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}"))
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
        return results

    for job in data.get("jobs") or []:
        if not job.get("isListed", True):
            continue
        jid = str(job.get("id") or "")
        title = clean_ws(job.get("title") or "")
        loc = clean_ws(str(job.get("location") or ""))
        full_desc = clean_ws(job.get("descriptionPlain") or "") or strip_html(job.get("descriptionHtml") or "")
        offer = _evaluate_candidate(
            uid=f"startups:ashby:{slug}:{jid}",
            source=f"Ashby ({company_name})",
            title=title,
            company=company_name,
            location=loc,
            url=str(job.get("jobUrl") or job.get("applyUrl") or ""),
            tag=tag,
            full_desc=full_desc,
            remote=bool(job.get("isRemote")) or ("remote" in loc.lower()),
            contract=clean_ws(str(job.get("employmentType") or "")),
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_lever_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    exclude_us: bool,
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
        cats = job.get("categories") or {}
        loc = clean_ws(str(cats.get("location") or ""))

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

        offer = _evaluate_candidate(
            uid=f"startups:lever:{slug}:{jid}",
            source=f"Lever ({company_name})",
            title=title,
            company=company_name,
            location=loc,
            url=str(job.get("hostedUrl") or ""),
            tag=tag,
            full_desc=full_desc,
            remote="remote" in loc.lower() or "hybrid" in str(job.get("workplaceType") or "").lower(),
            contract=clean_ws(str(cats.get("commitment") or "")),
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_personio_board(
    company_name: str,
    host: str,
    tag: str,
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
) -> list[JobOffer]:
    """Fetch full European job postings from a Personio XML career feed."""
    results: list[JobOffer] = []
    try:
        xml_txt = http_get(f"https://{host}/xml", timeout=15)
        root = ET.fromstring(xml_txt)
    except (urllib.error.URLError, RuntimeError, ET.ParseError):
        return results

    for pos in root.findall(".//position"):
        pid = clean_ws(pos.findtext("id") or "")
        title = clean_ws(pos.findtext("name") or "")
        office = clean_ws(pos.findtext("office") or "")
        emp_type = clean_ws(pos.findtext("employmentType") or "")
        if emp_type.lower() in ("intern", "working_student", "trainee"):
            continue

        desc_chunks: list[str] = []
        for jd in pos.findall(".//jobDescription"):
            heading = clean_ws(jd.findtext("name") or "")
            val = strip_html(jd.findtext("value") or "")
            if heading or val:
                desc_chunks.append(f"{heading}\n{val}".strip())
        full_desc = "\n".join(desc_chunks)

        remote = "remote" in strip_accents(f"{office} {full_desc[:400]}") or "hybrid" in strip_accents(office)
        url = f"https://{host}/job/{pid}" if pid else f"https://{host}/"

        offer = _evaluate_candidate(
            uid=f"startups:personio:{host}:{pid}",
            source=f"Personio ({company_name})",
            title=title,
            company=company_name,
            location=office or "Europe",
            url=url,
            tag=tag,
            full_desc=full_desc,
            remote=remote,
            contract=emp_type,
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_workable_detail(slug: str, shortcode: str) -> str:
    try:
        raw = http_get(f"https://apply.workable.com/api/v2/accounts/{slug}/jobs/{shortcode}", timeout=10)
        d = json.loads(raw)
        parts = [
            strip_html(str(d.get("description") or "")),
            strip_html(str(d.get("requirements") or "")),
            strip_html(str(d.get("benefits") or "")),
        ]
        return "\n".join(p for p in parts if p)
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
        return ""


def _fetch_workable_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
) -> list[JobOffer]:
    """Fetch European job postings from a Workable career board + full descriptions."""
    results: list[JobOffer] = []
    try:
        raw = http_request(
            f"https://apply.workable.com/api/v3/accounts/{slug}/jobs",
            method="POST",
            headers={"Content-Type": "application/json"},
            data=json.dumps({"query": "", "location": [], "department": [], "worktype": [], "remote": []}).encode("utf-8"),
            timeout=15,
        )
        data = json.loads(raw.decode("utf-8"))
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
        return results

    candidates: list[dict[str, Any]] = []
    for job in data.get("results") or []:
        title = clean_ws(job.get("title") or "")
        loc_obj = job.get("location") or {}
        loc = clean_ws(", ".join(str(loc_obj.get(k) or "") for k in ("city", "country") if loc_obj.get(k)))
        if exclude_us and is_us_location(loc):
            continue
        if scorer.is_excluded_title(title) or SENIOR_ONLY_RE.search(title):
            continue
        if not STARTUP_TITLE_RE.search(strip_accents(title)):
            continue
        candidates.append(job)

    if not candidates:
        return results

    codes = [str(c.get("shortcode") or "") for c in candidates]
    with ThreadPoolExecutor(max_workers=6) as pool:
        descs = dict(zip(codes, pool.map(lambda sc: _fetch_workable_detail(slug, sc), codes)))

    for job in candidates:
        sc = str(job.get("shortcode") or "")
        title = clean_ws(job.get("title") or "")
        loc_obj = job.get("location") or {}
        loc = clean_ws(", ".join(str(loc_obj.get(k) or "") for k in ("city", "country") if loc_obj.get(k)))
        full_desc = descs.get(sc, "")
        offer = _evaluate_candidate(
            uid=f"startups:workable:{slug}:{sc}",
            source=f"Workable ({company_name})",
            title=title,
            company=company_name,
            location=loc or "Europe",
            url=f"https://apply.workable.com/{slug}/j/{sc}/",
            tag=tag,
            full_desc=full_desc,
            remote=bool(job.get("remote")),
            contract=clean_ws(str(job.get("type") or "")),
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_wttj_full_description(url: str) -> str:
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


def _fetch_wttj_europe_startups(min_score: int, exclude_us: bool, scorer: ProfileScorer) -> list[JobOffer]:
    """Query Welcome to the Jungle across Europe (excluding US) and fetch full descriptions."""
    candidates: list[tuple[dict[str, Any], str]] = []
    seen: set[str] = set()
    queries = [
        "simulink", "power electronics", "electronique de puissance",
        "motor control", "commande moteur", "control engineer",
        "automatique", "robotics embedded", "bess microgrid",
        "fuel cell", "pile a combustible", "hardware in the loop",
    ]
    # Target European & non-US countries on WTTJ (outside mainland FR handled via V.I.E/islands, plus EU neighbors)
    eu_facet = (
        'facetFilters=[['
        '"offices.country_code:DE","offices.country_code:CH","offices.country_code:ES",'
        '"offices.country_code:NL","offices.country_code:BE","offices.country_code:GB",'
        '"offices.country_code:SE","offices.country_code:IT","offices.country_code:PT",'
        '"offices.country_code:AT","offices.country_code:LU","offices.country_code:IE",'
        '"offices.country_code:NO","offices.country_code:DK","offices.country_code:FI",'
        '"offices.country_code:CA","offices.country_code:SG","offices.country_code:AU","offices.country_code:NZ"'
        ']]'
    )

    for q in queries:
        try:
            data = http_post_json(
                WTTJ_ALGOLIA_URL,
                {
                    "requests": [{
                        "indexName": "wttj_jobs_production_fr",
                        "params": f"query={urllib.parse.quote(q)}&hitsPerPage=20&{eu_facet}",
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
            if nb_emp and int(nb_emp) > 600:
                continue

            url = f"https://www.welcometothejungle.com/fr/companies/{org.get('slug')}/jobs/{h.get('slug')}"
            candidates.append((h, url))

    urls = [u for _, u in candidates]
    with ThreadPoolExecutor(max_workers=6) as pool:
        full_descs = dict(zip(urls, pool.map(_fetch_wttj_full_description, urls)))

    results: list[JobOffer] = []
    for h, url in candidates:
        oid = str(h.get("objectID") or "")
        title = clean_ws(h.get("name") or "")
        org = h.get("organization") or {}
        nb_emp = org.get("nb_employees")
        offices = h.get("offices") or []
        loc = ", ".join(
            f"{o.get('city') or ''} ({o.get('country_code') or ''})" for o in offices[:2]
        )

        algolia_txt = "\n".join(str(h.get(k) or "") for k in ("summary", "profile") if h.get(k))
        page_txt = full_descs.get(url, "")
        full_desc = "\n".join(part for part in (algolia_txt, page_txt) if part).strip()

        offer = _evaluate_candidate(
            uid=f"startups:wttj:{oid}",
            source="Welcome to the Jungle",
            title=title,
            company=clean_ws(org.get("name") or ""),
            location=loc or "Europe",
            url=url,
            tag=f"Startup / PME ({nb_emp}p)" if nb_emp else "Startup / PME",
            full_desc=full_desc,
            remote=str(h.get("remote") or "") in ("partial", "fulltime"),
            contract=str(h.get("contract_type") or ""),
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_arbeitnow_eu(min_score: int, exclude_us: bool, scorer: ProfileScorer) -> list[JobOffer]:
    """Fetch Germany/Europe engineering postings from the open Arbeitnow job board API (full HTML descriptions)."""
    results: list[JobOffer] = []
    for page_num in (1, 2, 3):
        try:
            data = json.loads(http_get(f"https://www.arbeitnow.com/api/job-board-api?page={page_num}", timeout=14))
        except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
            break
        items = data.get("data") or []
        if not items:
            break
        for item in items:
            slug = str(item.get("slug") or "")
            title = clean_ws(item.get("title") or "")
            company = clean_ws(item.get("company_name") or "")
            loc = clean_ws(item.get("location") or "Germany")
            full_desc = strip_html(item.get("description") or "")
            offer = _evaluate_candidate(
                uid=f"startups:arbeitnow:{slug}",
                source="Arbeitnow (Job Board EU)",
                title=title,
                company=company,
                location=loc,
                url=str(item.get("url") or ""),
                tag="Job Board EU / DE",
                full_desc=full_desc,
                remote=bool(item.get("remote")),
                contract=", ".join(item.get("job_types") or [])[:40],
                min_score=min_score,
                exclude_us=exclude_us,
                scorer=scorer,
            )
            if offer:
                results.append(offer)
    return results


def _fetch_adzuna_eu(min_score: int, exclude_us: bool, scorer: ProfileScorer) -> list[JobOffer]:
    """Optional free-tier Adzuna multi-country job board aggregator (activates when ADZUNA_APP_ID/KEY are set)."""
    app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
    app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        return []

    results: list[JobOffer] = []
    seen: set[str] = set()
    countries = ("de", "ch", "nl", "gb", "es", "at", "be", "nz", "ca")
    queries = ("simulink control", "power electronics", "motor control")

    for cc in countries:
        for q in queries:
            url = (
                f"https://api.adzuna.com/v1/api/jobs/{cc}/search/1?"
                f"app_id={urllib.parse.quote(app_id)}&app_key={urllib.parse.quote(app_key)}"
                f"&results_per_page=15&what={urllib.parse.quote(q)}&content-type=application/json"
            )
            try:
                data = json.loads(http_get(url, timeout=12))
            except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
                continue
            for item in data.get("results") or []:
                jid = str(item.get("id") or "")
                if not jid or jid in seen:
                    continue
                seen.add(jid)
                title = clean_ws(item.get("title") or "")
                company = clean_ws((item.get("company") or {}).get("display_name") or "")
                loc = clean_ws((item.get("location") or {}).get("display_name") or cc.upper())
                desc = strip_html(item.get("description") or "")
                offer = _evaluate_candidate(
                    uid=f"startups:adzuna:{cc}:{jid}",
                    source=f"Adzuna ({cc.upper()})",
                    title=title,
                    company=company,
                    location=f"{loc} ({cc.upper()})",
                    url=str(item.get("redirect_url") or ""),
                    tag="Job Board Agrégateur EU",
                    full_desc=desc,
                    remote="remote" in strip_accents(f"{title} {desc}"),
                    contract=clean_ws(str(item.get("contract_time") or "")),
                    min_score=min_score,
                    exclude_us=exclude_us,
                    scorer=scorer,
                )
                if offer:
                    results.append(offer)
    return results


def fetch_startup_offers(config: dict[str, Any], scorer: ProfileScorer) -> list[JobOffer]:
    st_cfg = config.get("startups", {})
    min_score = int(st_cfg.get("min_score", 38))
    exclude_us = bool(st_cfg.get("exclude_us", True))

    tasks: list[tuple[Any, tuple[Any, ...]]] = []
    for b in st_cfg.get("greenhouse_boards", []):
        tasks.append((_fetch_greenhouse_board, (b["name"], b["slug"], b.get("tag", "Startup EU"), min_score, exclude_us, scorer)))
    for b in st_cfg.get("ashby_boards", []):
        tasks.append((_fetch_ashby_board, (b["name"], b["slug"], b.get("tag", "Startup EU"), min_score, exclude_us, scorer)))
    for b in st_cfg.get("lever_boards", []):
        tasks.append((_fetch_lever_board, (b["name"], b["slug"], b.get("tag", "Startup EU"), min_score, exclude_us, scorer)))
    for b in st_cfg.get("personio_boards", []):
        tasks.append((_fetch_personio_board, (b["name"], b["slug"], b.get("tag", "Startup EU"), min_score, exclude_us, scorer)))
    for b in st_cfg.get("workable_boards", []):
        tasks.append((_fetch_workable_board, (b["name"], b["slug"], b.get("tag", "Startup EU"), min_score, exclude_us, scorer)))

    tasks.append((_fetch_wttj_europe_startups, (min_score, exclude_us, scorer)))
    tasks.append((_fetch_arbeitnow_eu, (min_score, exclude_us, scorer)))
    tasks.append((_fetch_adzuna_eu, (min_score, exclude_us, scorer)))

    offers: list[JobOffer] = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(fn, *args) for fn, args in tasks]
        for fut in futures:
            try:
                offers.extend(fut.result())
            except Exception:
                continue
    return offers
