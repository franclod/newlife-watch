"""Track 1: Official Business France V.I.E API connector."""

from __future__ import annotations

import re
from typing import Any

from .models import JobOffer, clean_ws, http_get, http_post_json, strip_accents
from .scorer import ProfileScorer

SEARCH_PAGE_URL = "https://mon-vie-via.businessfrance.fr/offres/recherche"
OFFER_URL_TPL = "https://mon-vie-via.businessfrance.fr/offres/{offer_id}"

ENG_TITLE_RE = re.compile(
    r"\b(ingenieur|engineer|r&d|research|recherche|developer|developpeur|scientist|"
    r"control|controle-commande|i&c|embedded|embarque|robot|simulat|firmware|hardware|"
    r"power|energy|energie|electrical|electrique|electronic|electronique|mechatron|"
    r"mecatron|system|systeme|automat|commissioning|essais|fde|forward deployed)\b",
    re.I,
)

REMOTE_RE = re.compile(
    r"\b(teletravail|teleworking|remote|hybride|hybrid|home office|work from home)\b",
    re.I,
)


def _discover_api() -> tuple[str, str]:
    page = http_get(SEARCH_PAGE_URL)
    k = re.search(r'API_KEY:"([^"]+)"', page)
    e = re.search(r'OFFRE_API_ENDPOINT:"([^"]+)"', page)
    if not k or not e:
        raise RuntimeError("Impossible de récupérer API_KEY / OFFRE_API_ENDPOINT Business France.")
    return (
        e.group(1).encode("utf-8").decode("unicode_escape").rstrip("/"),
        k.group(1).encode("utf-8").decode("unicode_escape"),
    )


def _parse_headcount(offer: dict[str, Any]) -> int | None:
    vals: list[int] = []
    for key in ("effectifConso", "effectifFiscal", "effectifInd", "effectif"):
        v = offer.get(key)
        if v is None:
            continue
        try:
            n = int(str(v).strip())
            if n > 0:
                vals.append(n)
        except ValueError:
            pass
    return max(vals) if vals else None


def fetch_vie_offers(config: dict[str, Any], scorer: ProfileScorer) -> list[JobOffer]:
    vie_cfg = config["vie"]
    endpoint, api_key = _discover_api()
    headers = {
        "X-API-KEY": api_key,
        "Origin": "https://mon-vie-via.businessfrance.fr",
        "Referer": "https://mon-vie-via.businessfrance.fr/",
    }

    raw: list[dict[str, Any]] = []
    skip = 0
    limit = 100
    while True:
        data = http_post_json(f"{endpoint}/search", {"limit": limit, "skip": skip, "sort": ["0"]}, headers=headers)
        batch = data.get("result") or []
        raw.extend(batch)
        total = int(data.get("count") or 0)
        skip += limit
        if not batch or skip >= total:
            break

    eu_countries = {strip_accents(c) for c in vie_cfg.get("european_countries", [])}
    island_countries = {strip_accents(c) for c in vie_cfg.get("island_countries", [])}
    esn_names = [strip_accents(n) for n in vie_cfg.get("esn_names", [])]
    large_corps = [strip_accents(n) for n in vie_cfg.get("large_corps", [])]

    results: list[JobOffer] = []
    seen_ids: set[int] = set()

    for o in raw:
        oid = o.get("id")
        if not oid or oid in seen_ids:
            continue
        seen_ids.add(oid)
        if (o.get("missionType") or "").upper() != "VIE":
            continue

        title = clean_ws(o.get("missionTitle") or "")
        if scorer.is_excluded_title(title):
            continue

        company = clean_ws(o.get("organizationName") or "")
        company_norm = strip_accents(company)

        is_esn = any(n in company_norm for n in esn_names)
        if vie_cfg.get("exclude_esn", True) and is_esn:
            continue

        desc = o.get("missionDescription") or ""
        prof = o.get("missionProfile") or ""
        org_pres = o.get("organizationPresentation") or ""
        body = f"{desc}\n{prof}\n{org_pres}"

        plc_hits = scorer.detect_plc_signals(title, body)
        tech_score, matched, lang_warnings = scorer.score_text(title, body, penalize_plc=True)
        # Exclude industrial PLC / electrical cabinet / commissioning V.I.E roles
        if plc_hits and not any(
            k in matched
            for k in (
                "simulink", "matlab", "model-based design", "scade", "motor control",
                "commande moteur", "power electronics", "electronique de puissance",
                "power converter", "inverter", "pemfc", "fuel cell", "fpga", "mpc", "kalman",
            )
        ):
            continue
        if tech_score < 22:
            continue
        if not ENG_TITLE_RE.search(strip_accents(title)) and tech_score < 36:
            continue

        country = clean_ws(o.get("countryName") or "")
        city = clean_ws(o.get("cityName") or "")
        country_norm = strip_accents(country)
        is_island = any(ic in country_norm for ic in island_countries)
        is_europe = any(ec == country_norm or ec in country_norm for ec in eu_countries) and not is_island

        # Company size / type score
        headcount = _parse_headcount(o)
        is_large = any(n in company_norm for n in large_corps)
        if is_esn:
            company_tag, comp_score = "ESN / Conseil", -18
        elif is_large:
            company_tag, comp_score = "Grand Groupe", -6
        elif headcount is not None and headcount <= 50:
            company_tag, comp_score = f"Startup / TPE ({headcount}p)", 18
        elif headcount is not None and headcount <= 250:
            company_tag, comp_score = f"PME / Scale-up ({headcount}p)", 14
        elif headcount is not None and headcount <= 1000:
            company_tag, comp_score = f"ETI ({headcount}p)", 6
        elif headcount is not None:
            company_tag, comp_score = f"Grande ETI ({headcount}p)", -4
        else:
            company_tag, comp_score = "PME / Taille N/A", 0

        # Remote check
        remote = bool(o.get("teleworkingAvailable")) or bool(REMOTE_RE.search(strip_accents(body)))
        remote_bonus = 8 if remote else 0

        # Geographic bonus (user prefers Non-Europe & Islands for V.I.E)
        geo_bonus = 0
        if not is_europe:
            geo_bonus += int(vie_cfg.get("non_europe_bonus", 12))
        if is_island:
            geo_bonus += int(vie_cfg.get("island_bonus", 10))

        lang_pen = -10 * len(lang_warnings)
        total_score = tech_score + comp_score + remote_bonus + geo_bonus + lang_pen

        # Respect non_europe_only while allowing truly exceptional European R&D gems
        if vie_cfg.get("non_europe_only", True) and is_europe:
            if total_score < int(vie_cfg.get("exceptional_europe_min_score", 82)):
                continue

        if total_score < int(vie_cfg.get("min_score", 40)):
            continue

        indem = o.get("indemnite")
        comp_txt = f"{round(float(indem)):,} €/mois".replace(",", " ") if indem else ""
        dur = o.get("missionDuration")
        dur_txt = f"V.I.E {dur} mois" if dur else "V.I.E"

        results.append(
            JobOffer(
                uid=f"vie:{oid}",
                track="vie",
                track_label="🌍 V.I.E",
                source="Business France",
                title=title,
                company=company,
                location=f"{city}, {country}" if city else country,
                url=OFFER_URL_TPL.format(offer_id=oid),
                score=total_score,
                company_tag=company_tag,
                compensation=comp_txt,
                remote=remote,
                duration_or_contract=dur_txt,
                matched_keywords=matched[:6],
                warnings=lang_warnings,
                summary=clean_ws(desc)[:220],
                description=clean_ws(body),
            )
        )

    return results
