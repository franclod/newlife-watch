"""Track 2: French islands (DROM-COM & Corsica) and ZNI energy/control roles with full descriptions."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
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

ISLAND_FACET = (
    'facetFilters=[['
    '"offices.state:La Réunion","offices.state:Réunion",'
    '"offices.state:Guadeloupe","offices.state:Martinique",'
    '"offices.state:Corse","offices.state:Mayotte","offices.state:Guyane",'
    '"offices.state:Nouvelle-Calédonie","offices.state:Polynésie française",'
    '"offices.country_code:RE","offices.country_code:GP",'
    '"offices.country_code:MQ","offices.country_code:PF",'
    '"offices.country_code:NC","offices.country_code:YT",'
    '"offices.country_code:GF"'
    '],["contract_type:full_time","contract_type:temporary"]]'
)

WTTJ_QUERIES = [
    "controle commande",
    "automatisme",
    "automatique",
    "electronique de puissance",
    "electronique",
    "stockage energie",
    "photovoltaique",
    "solaire",
    "essais",
    "electrique",
    "ingenieur energie",
    "ingenieur systeme",
    "embarque",
    "hydrogene",
    "rf radar",
    "fpga",
]

ENG_OR_ENERGY_RE = re.compile(
    r"\b(ingenieur|engineer|expert|responsable d.etudes|controle[- ]commande|"
    r"automat\w*|electr\w*|energie|energy|solaire|photovoltaique|stockage|bess|"
    r"essais|fat|embarque|embedded|hydrogene|microgrid|simulink|fpga|vhdl|rf|radar|systeme\w*)\b",
    re.I,
)


def _fetch_jsonld_job_details(url: str) -> tuple[str, str, str]:
    """Fetch (title, location, full_description) from an offer page's JobPosting JSON-LD or HTML fallback."""
    try:
        page = http_get(url, timeout=12)
        jp = extract_jobposting_jsonld(page)
        if jp:
            title = clean_ws(str(jp.get("title") or ""))
            loc = ""
            jloc = jp.get("jobLocation")
            if isinstance(jloc, list) and jloc:
                jloc = jloc[0]
            if isinstance(jloc, dict):
                addr = jloc.get("address") or {}
                if isinstance(addr, dict):
                    loc = clean_ws(", ".join(
                        str(addr.get(k) or "") for k in ("addressLocality", "addressRegion") if addr.get(k)
                    ))
            parts = [
                strip_html(str(jp.get("description") or "")),
                strip_html(str(jp.get("qualifications") or "")),
                strip_html(str(jp.get("experienceRequirements") or "")),
            ]
            desc = "\n".join(p for p in parts if p)
            if desc:
                return title, loc, desc

        h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.I | re.S)
        fb_title = clean_ws(strip_html(h1_m.group(1))) if h1_m else ""
        main_m = re.search(r"<main[^>]*>(.*?)</main>", page, re.I | re.S) or re.search(
            r"<article[^>]*>(.*?)</article>", page, re.I | re.S
        )
        fb_desc = strip_html(main_m.group(1) if main_m else page)[:8000]
        return fb_title, "", fb_desc
    except (urllib.error.URLError, RuntimeError):
        return "", "", ""


def _fetch_smartrecruiters_zni(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    scorer: ProfileScorer,
    france_only: bool = True,
) -> list[JobOffer]:
    """Fetch France & DOM-TOM/ZNI renewable-energy postings from SmartRecruiters (e.g. Akuo Energy)."""
    results: list[JobOffer] = []
    try:
        data = json.loads(
            http_get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100", headers={"Accept": "application/json"})
        )
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
        return results

    items = data.get("content") or []
    candidates = []
    for item in items:
        pid = str(item.get("id") or "")
        title = clean_ws(item.get("name") or "")
        if not pid or scorer.is_excluded_title(title):
            continue
        if not ENG_OR_ENERGY_RE.search(strip_accents(title)):
            continue
        loc_obj = item.get("location") or {}
        cc = str(loc_obj.get("country") or "").strip().lower()
        if france_only and cc and cc not in ("fr", "re", "gp", "mq", "gf", "yt", "nc", "pf"):
            continue
        candidates.append(item)

    def _detail(pid: str) -> str:
        try:
            raw = http_get(
                f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{pid}",
                headers={"Accept": "application/json"},
                timeout=10,
            )
            d = json.loads(raw)
            sec = (d.get("jobAd") or {}).get("sections") or {}
            parts = [
                (sec.get("jobDescription") or {}).get("text") or "",
                (sec.get("qualifications") or {}).get("text") or "",
            ]
            return strip_html("\n".join(parts))
        except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
            return ""

    pids = [str(c.get("id")) for c in candidates]
    with ThreadPoolExecutor(max_workers=6) as pool:
        descs = dict(zip(pids, pool.map(_detail, pids)))

    for item in candidates:
        pid = str(item.get("id") or "")
        title = clean_ws(item.get("name") or "")
        loc_obj = item.get("location") or {}
        cc = str(loc_obj.get("country") or "").strip().lower()
        loc = clean_ws(f"{loc_obj.get('city') or ''}, {loc_obj.get('country') or ''}".strip(", "))
        if any(u in strip_accents(loc) for u in ("united states", ", us", "(us)")):
            continue
        if france_only and cc not in ("fr", "re", "gp", "mq", "gf", "yt", "nc", "pf"):
            continue
        full_desc = descs.get(pid, "")
        if scorer.requires_senior_experience(full_desc):
            continue
        is_island = cc in ("re", "gp", "mq", "gf", "yt", "nc", "pf") or any(
            k in strip_accents(f"{loc} {full_desc[:500]}")
            for k in ("reunion", "guadeloupe", "martinique", "corse", "guyane", "mayotte", "caledonie", "polynesie", "zni")
        )
        tech_score, matched, warnings = scorer.score_text(title, full_desc, penalize_plc=not is_island)
        if tech_score + 10 < min_score:
            continue

        results.append(
            JobOffer(
                uid=f"islands:sr:{slug}:{pid}",
                track="islands" if is_island else "startups",
                track_label="🏝️ Îles & ZNI" if is_island else "🇫🇷 France",
                source=f"SmartRecruiters ({company_name})",
                title=title,
                company=company_name,
                location=loc or "France / ZNI",
                url=f"https://jobs.smartrecruiters.com/{slug}/{pid}",
                score=tech_score + 10,
                company_tag=tag,
                duration_or_contract=clean_ws((item.get("typeOfEmployment") or {}).get("label") or "CDI"),
                matched_keywords=matched[:6],
                warnings=warnings,
                summary=clean_ws(full_desc)[:220],
                description=full_desc,
            )
        )
    return results


def get_france_travail_token() -> str | None:
    """Obtain an OAuth2 access token for official France Travail Offres d'emploi API v2."""
    import sys

    from .http_client import redact_secrets

    cid = os.environ.get("FRANCETRAVAIL_CLIENT_ID", "").strip()
    csec = os.environ.get("FRANCETRAVAIL_CLIENT_SECRET", "").strip()
    if not cid or not csec:
        return None

    try:
        token_data = urllib.parse.urlencode({
            "grant_type": "client_credentials",
            "client_id": cid,
            "client_secret": csec,
            "scope": "api_offresdemploiv2 o2dsoffre",
        }).encode("utf-8")
        raw_tok = http_request(
            "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire",
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data=token_data,
            timeout=15,
        )
        access_token = json.loads(raw_tok.decode("utf-8")).get("access_token")
        return str(access_token) if access_token else None
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError) as exc:
        print(
            f"[WARN] France Travail OAuth2 échoué ({redact_secrets(str(exc))[:180]}) — "
            "vérifier l'abonnement 'Offres d'emploi v2' sur francetravail.io.",
            file=sys.stderr,
        )
        return None


def _fetch_france_travail_islands(min_score: int, scorer: ProfileScorer) -> list[JobOffer]:
    """Optional free official France Travail API v2 for French overseas islands & Corsica."""
    access_token = get_france_travail_token()
    if not access_token:
        return []

    headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}
    depts = "971,972,973,974,976,2A,2B"
    keywords = (
        "ingenieur controle commande",
        "ingenieur automatisme",
        "ingenieur energie solaire",
        "electronique de puissance",
        "ingenieur electronique",
        "ingenieur automatique",
        "ingenieur embarque",
        "stockage energie photovoltaique",
    )
    results: list[JobOffer] = []
    seen: set[str] = set()

    for kw in keywords:
        url = (
            "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search?"
            f"departement={urllib.parse.quote(depts)}&motsCles={urllib.parse.quote(kw)}&range=0-29"
        )
        try:
            raw = http_get(url, headers=headers, timeout=15)
            items = json.loads(raw).get("resultats") or []
        except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
            continue

        for item in items:
            oid = str(item.get("id") or "")
            if not oid or oid in seen:
                continue
            seen.add(oid)
            title = clean_ws(item.get("intitule") or "")
            if scorer.is_excluded_title(title):
                continue
            if not ENG_OR_ENERGY_RE.search(strip_accents(title)):
                continue
            full_desc = clean_ws(item.get("description") or "")
            if scorer.requires_senior_experience(full_desc):
                continue
            tech_score, matched, warnings = scorer.score_text(title, full_desc, penalize_plc=False)
            t_norm = strip_accents(f"{title} {full_desc}")
            if any(k in t_norm for k in ("controle-commande", "controle commande", "sncc", "automatisme", "scada")):
                if "automatisme zni" not in matched:
                    matched.append("automatisme zni")
                tech_score = max(tech_score, 32)
            if tech_score < min_score:
                continue

            loc = clean_ws((item.get("lieuTravail") or {}).get("libelle") or "Outre-mer / Corse")
            company = clean_ws((item.get("entreprise") or {}).get("nom") or "Entreprise ZNI")
            url_off = (item.get("origineOffre") or {}).get("urlOrigine") or f"https://candidat.francetravail.fr/offres/recherche/detail/{oid}"

            results.append(
                JobOffer(
                    uid=f"islands:ft:{oid}",
                    track="islands",
                    track_label="🏝️ Îles & ZNI",
                    source="France Travail (DOM-TOM)",
                    title=title,
                    company=company,
                    location=loc,
                    url=url_off,
                    score=tech_score + 6,
                    company_tag="Offre DOM-TOM / Corse",
                    duration_or_contract=clean_ws(item.get("typeContratLibelle") or item.get("typeContrat") or "CDI"),
                    matched_keywords=matched[:6],
                    warnings=warnings,
                    summary=full_desc[:220],
                    description=full_desc,
                )
            )
    return results


def fetch_island_offers(config: dict[str, Any], scorer: ProfileScorer) -> list[JobOffer]:
    from .models import compile_kw

    isl_cfg = config.get("islands", {})
    min_score = int(isl_cfg.get("min_score", 22))
    france_only = bool(isl_cfg.get("france_only", True))
    exclude_esn = bool(isl_cfg.get("exclude_esn", True))
    esn_patterns = [compile_kw(n) for n in config.get("vie", {}).get("esn_names", []) if str(n or "").strip()]
    results: list[JobOffer] = []

    # 1. Welcome to the Jungle (DOM-TOM & Corse)
    seen_wttj: set[str] = set()
    wttj_candidates: list[tuple[dict[str, Any], str]] = []
    for q in WTTJ_QUERIES:
        try:
            data = http_post_json(
                WTTJ_ALGOLIA_URL,
                {
                    "requests": [{
                        "indexName": "wttj_jobs_production_fr",
                        "params": f"query={urllib.parse.quote(q)}&hitsPerPage=35&{ISLAND_FACET}",
                    }]
                },
                headers=WTTJ_HEADERS,
            )
            hits = data["results"][0].get("hits") or []
        except (urllib.error.URLError, RuntimeError, KeyError, IndexError):
            continue

        for h in hits:
            oid = str(h.get("objectID") or "")
            if not oid or oid in seen_wttj:
                continue
            seen_wttj.add(oid)

            title = clean_ws(h.get("name") or "")
            org = h.get("organization") or {}
            company = clean_ws(org.get("name") or "")
            if "ministere" in strip_accents(company):
                continue
            if exclude_esn and any(p.search(strip_accents(company)) for p in esn_patterns):
                continue
            if scorer.is_excluded_title(title):
                continue
            if not ENG_OR_ENERGY_RE.search(strip_accents(title)):
                continue

            url = f"https://www.welcometothejungle.com/fr/companies/{org.get('slug')}/jobs/{h.get('slug')}"
            wttj_candidates.append((h, url))

    wttj_urls = [u for _, u in wttj_candidates]
    with ThreadPoolExecutor(max_workers=6) as pool:
        wttj_details = dict(zip(wttj_urls, pool.map(_fetch_jsonld_job_details, wttj_urls)))

    for h, url in wttj_candidates:
        oid = str(h.get("objectID") or "")
        title = clean_ws(h.get("name") or "")
        org = h.get("organization") or {}
        company = clean_ws(org.get("name") or "")
        _, _, page_desc = wttj_details.get(url, ("", "", ""))
        algolia_txt = "\n".join(str(h.get(k) or "") for k in ("summary", "profile", "description") if h.get(k))
        full_desc = "\n".join(p for p in (algolia_txt, page_desc) if p).strip()
        if scorer.requires_senior_experience(full_desc):
            continue

        tech_score, matched, warnings = scorer.score_text(title, full_desc, penalize_plc=False)
        t_norm = strip_accents(f"{title} {full_desc}")
        if any(k in t_norm for k in ("controle-commande", "controle commande", "sncc", "automatisme", "scada")):
            if "automatisme zni" not in matched:
                matched.append("automatisme zni")
            tech_score = max(tech_score, 32)
        if tech_score < min_score:
            continue

        nb_emp = org.get("nb_employees")
        size_bonus = 10 if (nb_emp and nb_emp <= 250) else 0
        company_tag = f"PME ({nb_emp}p)" if (nb_emp and nb_emp <= 250) else (f"{nb_emp}p" if nb_emp else "")
        remote_val = str(h.get("remote") or "")
        remote = remote_val in ("partial", "fulltime", "punctual")
        total_score = tech_score + size_bonus + (6 if remote else 0)

        offices = h.get("offices") or []
        loc = ", ".join(
            f"{o.get('city') or ''} ({o.get('state') or o.get('country_code') or ''})"
            for o in offices[:2]
        )

        results.append(
            JobOffer(
                uid=f"islands:wttj:{oid}",
                track="islands",
                track_label="🏝️ Îles & ZNI",
                source="Welcome to the Jungle",
                title=title,
                company=company,
                location=loc or "Outre-mer / Îles",
                url=url,
                score=total_score,
                company_tag=company_tag,
                remote=remote,
                duration_or_contract=str(h.get("contract_type") or "CDI"),
                matched_keywords=matched[:6],
                warnings=warnings,
                summary=clean_ws(full_desc)[:220],
                description=full_desc,
            )
        )

    # 2. Sunzil (solaire / stockage insulaire DOM-TOM & NC)
    try:
        html = http_get("https://careers.werecruit.io/fr/sunzil/offres")
        raw_urls = sorted(set(re.findall(r"https://careers\.werecruit\.io/fr/sunzil/offres/[a-z0-9-]+", html)))
        sunzil_candidates = [u for u in raw_urls if "candidature-spontanee" not in u]
        with ThreadPoolExecutor(max_workers=6) as pool:
            sunzil_details = dict(zip(sunzil_candidates, pool.map(_fetch_jsonld_job_details, sunzil_candidates)))

        for u in sunzil_candidates:
            slug = u.rsplit("/", 1)[-1]
            parts = slug.split("-")
            fallback_title = " ".join(parts[:-1]).capitalize() if len(parts) > 1 else slug
            real_title, real_loc, full_desc = sunzil_details.get(u, ("", "", ""))
            title = real_title or fallback_title
            if scorer.is_excluded_title(title):
                continue
            if not re.search(r"(etude|ingenieur|technique|projet|electr|solaire|photovolta|stockage)", strip_accents(title)):
                continue

            body = full_desc or "solaire photovoltaique stockage energie insulaire"
            tech_score, matched, warnings = scorer.score_text(title, body, penalize_plc=False)
            if scorer.requires_senior_experience(body):
                continue
            if tech_score + 10 >= min_score:
                results.append(
                    JobOffer(
                        uid=f"islands:sunzil:{slug}",
                        track="islands",
                        track_label="🏝️ Îles & ZNI",
                        source="Sunzil",
                        title=title,
                        company="Sunzil",
                        location=real_loc or "Antilles / La Réunion / NC",
                        url=u,
                        score=tech_score + 10,
                        company_tag="PME Énergie Insulaire",
                        duration_or_contract="CDI",
                        matched_keywords=matched[:6],
                        warnings=warnings,
                        summary=clean_ws(body)[:220],
                        description=full_desc,
                    )
                )
    except (urllib.error.URLError, RuntimeError):
        pass

    # 3. SmartRecruiters FR & DOM-TOM/ZNI Energy companies (e.g. Akuo Energy)
    for b in isl_cfg.get("smartrecruiters_boards", []):
        results.extend(
            _fetch_smartrecruiters_zni(
                b["name"],
                b["slug"],
                b.get("tag", "Énergie FR/ZNI"),
                min_score,
                scorer,
                france_only=france_only,
            )
        )

    # 4. France Travail API v2 (activates automatically when free API credentials are set)
    results.extend(_fetch_france_travail_islands(min_score, scorer))

    return results
