"""Track 2: French islands (DROM-COM & Corsica) and ZNI energy/control roles."""

from __future__ import annotations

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

ISLAND_FACET = (
    'facetFilters=[['
    '"offices.state:La Réunion","offices.state:Réunion",'
    '"offices.state:Guadeloupe","offices.state:Martinique",'
    '"offices.state:Corse","offices.state:Mayotte","offices.state:Guyane",'
    '"offices.country_code:RE","offices.country_code:GP",'
    '"offices.country_code:MQ","offices.country_code:PF",'
    '"offices.country_code:NC","offices.country_code:YT",'
    '"offices.country_code:GF","offices.country_code:MU"'
    ']]'
)

WTTJ_QUERIES = [
    "controle commande",
    "automatisme",
    "electronique de puissance",
    "stockage energie",
    "photovoltaique",
    "solaire",
    "essais",
    "electrique",
    "ingenieur energie",
    "embarque",
    "hydrogene",
]

ENG_OR_ENERGY_RE = re.compile(
    r"\b(ingenieur|engineer|expert|responsable d.etudes|controle[- ]commande|"
    r"automat|electr|energie|solaire|photovoltaique|stockage|bess|essais|fat|embarque)\b",
    re.I,
)


def fetch_island_offers(config: dict[str, Any], scorer: ProfileScorer) -> list[JobOffer]:
    min_score = int(config.get("islands", {}).get("min_score", 22))
    results: list[JobOffer] = []

    # 1. Welcome to the Jungle (French islands & Mauritius)
    seen_wttj: set[str] = set()
    for q in WTTJ_QUERIES:
        try:
            data = http_post_json(
                WTTJ_ALGOLIA_URL,
                {
                    "requests": [{
                        "indexName": "wttj_jobs_production_fr",
                        "params": f"query={q}&hitsPerPage=35&{ISLAND_FACET}",
                    }]
                },
                headers=WTTJ_HEADERS,
            )
            hits = data["results"][0].get("hits") or []
        except (urllib.error.URLError, KeyError, IndexError):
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
            if scorer.is_excluded_title(title):
                continue

            body = " ".join(str(h.get(k) or "") for k in ("summary", "profile", "description"))
            if not ENG_OR_ENERGY_RE.search(strip_accents(title)):
                continue

            tech_score, matched, warnings = scorer.score_text(title, body, penalize_plc=False)
            # On French islands/ZNI, also allow SNCC / automatisme industriel / armoires roles
            # (clearly tagged as plc_islands, never confused with Simulink / motor control!)
            t_norm = strip_accents(f"{title} {body}")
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
            url = f"https://www.welcometothejungle.com/fr/companies/{org.get('slug')}/jobs/{h.get('slug')}"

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
                    summary=clean_ws(h.get("summary") or "")[:180],
                )
            )

    # 2. Sunzil (spécialiste solaire / stockage insulaire DOM-TOM & NC)
    try:
        html = http_get("https://careers.werecruit.io/fr/sunzil/offres")
        urls = sorted(set(re.findall(r"https://careers\.werecruit\.io/fr/sunzil/offres/[a-z0-9-]+", html)))
        for u in urls:
            if "candidature-spontanee" in u:
                continue
            slug = u.rsplit("/", 1)[-1]
            parts = slug.split("-")
            title = " ".join(parts[:-1]).capitalize() if len(parts) > 1 else slug
            if scorer.is_excluded_title(title):
                continue
            if not re.search(r"(etude|ingenieur|technique|projet|electr|solaire|photovolta|stockage)", strip_accents(title)):
                continue
            tech_score, matched, warnings = scorer.score_text(title, "solaire photovoltaique stockage energie insulaire")
            if tech_score + 10 >= min_score:
                results.append(
                    JobOffer(
                        uid=f"islands:sunzil:{slug}",
                        track="islands",
                        track_label="🏝️ Îles & ZNI",
                        source="Sunzil",
                        title=title,
                        company="Sunzil",
                        location="Antilles / La Réunion / NC",
                        url=u,
                        score=tech_score + 10,
                        company_tag="PME Énergie Insulaire",
                        duration_or_contract="CDI",
                        matched_keywords=matched[:5],
                        warnings=warnings,
                    )
                )
    except urllib.error.URLError:
        pass

    return results
