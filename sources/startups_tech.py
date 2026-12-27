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
    compile_kw,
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
    r"\b(control|controls|controle|commande|automatique|automatisme|automaticien|"
    r"plc|scada|power electronics|electronique de puissance|electrotechnique|puissance|"
    r"inverter|onduleur|converter|convertisseur|motor|moteur|edrive|e-drive|embedded|embarque|firmware|"
    r"fpga|vhdl|verilog|rf|radar|radio|hyperfrequence\w*|guerre electronique|electronic warfare|"
    r"robotics|robotique|mechatronics|mecatronique|gnc|aocs|flight control|avionique|avionics|"
    r"simulation|modelisation|modeling|modelling|simulink|matlab|bms|battery|batterie|bess|microgrid|"
    r"energy|energie|solaire|photovoltaique|hydrogene|stockage|powertrain|"
    r"hardware|hil|sil|essais|systems engineer|ingenieur systeme\w*|guidance|navigation|"
    r"autonomy|autonomous|drone\w*|actuator|drive|dynam\w*|electrical|electrique|"
    r"electronics|electronique|propulsion|fuel cell|pile a combustible)\b",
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

_US_HOMONYM_RE = re.compile(
    r"\b(?:paris|lyon|bordeaux|montpellier|orleans|versailles),?\s*"
    r"(?:tx|texas|tn|tennessee|ky|kentucky|il|illinois|la|louisiana|va|virginia|vt|vermont|us|usa)\b",
    re.I,
)

_DOMTOM_TOKENS = (
    "reunion", "guadeloupe", "martinique", "guyane", "mayotte",
    "nouvelle-caledonie", "polynesie", "corse", "ajaccio", "bastia",
    "saint-denis", "fort-de-france", "cayenne", "matoury", "baie-mahault",
    "pointe-a-pitre", "noumea", "papeete", "mamoudzou", "antilles", "outre-mer", "dom-tom",
)

_FRANCE_TOKENS = (
    "france", "ile-de-france", "auvergne-rhone-alpes", "occitanie",
    "nouvelle-aquitaine", "hauts-de-france", "provence-alpes", "paca",
    "bretagne", "pays de la loire", "grand est", "normandie",
    "bourgogne", "franche-comte", "centre-val de loire",
    "paris", "toulouse", "lyon", "grenoble", "bordeaux", "lille", "croix",
    "nantes", "marseille", "aix-en-provence", "sophia antipolis", "nice",
    "rennes", "strasbourg", "montpellier", "massy", "saclay", "palaiseau",
    "velizy", "clichy", "boulogne-billancourt", "issy-les-moulineaux",
    "courbevoie", "nanterre", "aubervilliers", "saint-ouen", "meudon",
    "chatillon", "clamart", "levallois", "neuilly", "suresnes", "antony",
    "gennevilliers", "elancourt", "guyancourt", "les ulis", "orleans",
    "tours", "angers", "brest", "caen", "rouen", "le havre", "amiens",
    "dunkerque", "bourbourg", "valenciennes", "reims", "nancy", "metz",
    "mulhouse", "belfort", "besancon", "dijon", "clermont-ferrand",
    "saint-etienne", "annecy", "chambery", "valence", "avignon", "toulon",
    "pau", "tarbes", "merignac", "pessac", "blagnac", "colomiers", "labege",
    "balma", "cherbourg", "lorient", "saint-nazaire", "la rochelle",
    "poitiers", "limoges", "niort", "perpignan", "nimes", "cannes",
    "antibes", "moirans", "meylan", "crolles", "venissieux", "villeurbanne",
    "marignane", "istres", "vitrolles", "cadarache", "manosque", "vernon",
    "evry", "corbeil", "moissy", "trappes", "rueil", "colombes", "argenteuil",
    "bezons", "cergy", "pontoise", "saint-quentin-en-yvelines", "plaisir",
    "chartres", "le mans", "laval", "cholet", "vannes", "quimper", "lannion",
    "le creusot", "troyes", "calais", "douai", "arras", "beauvais", "compiegne",
    "evreux", "blois", "bourges", "angouleme", "biarritz", "bayonne",
    "pantin", "montreuil", "vincennes", "creteil", "puteaux", "la defense",
    "saint-cloud", "gif-sur-yvette", "orsay", "versailles", "poissy",
    "melun", "bruz", "cesson-sevigne", "saint-herblain", "carquefou",
    "gradignan", "talence", "le haillan", "ramonville", "saint-martin-d'heres",
    "echirolles", "voiron", "saint-priest", "villeneuve-d'ascq", "roubaix",
    "tourcoing", "valbonne", "biot", "gemenos", "gardanne", "la seyne",
)

_FRANCE_CODE_RE = re.compile(
    r"(\(fr\)|,\s*fr\b|\bfr\s*$|\(\s*(?:0[1-9]|[1-8]\d|9[0-5]|2[ab]|97[1-6]|98[78])\s*\))",
    re.I,
)


def is_domtom_location(loc: str) -> bool:
    """Return True if the job location is in French overseas territories (DOM-TOM) or Corsica."""
    norm = strip_accents(loc)
    if not norm:
        return False
    if any(tok in norm for tok in _DOMTOM_TOKENS):
        return True
    return bool(re.search(r"(\((?:re|gp|mq|gf|yt|nc|pf|2a|2b|97[1-6]|98[78])\)|,\s*(?:re|gp|mq|gf|yt|nc|pf)\b)", norm))


def is_france_location(loc: str) -> bool:
    """Return True if the job location is in France (metropolitan France or DOM-TOM)."""
    norm = strip_accents(loc)
    if not norm:
        return False
    if _US_HOMONYM_RE.search(norm) and "france" not in norm and "(fr)" not in norm and ", fr" not in norm:
        return False
    if is_domtom_location(norm):
        return True
    if _FRANCE_CODE_RE.search(norm):
        return True
    return any(re.search(rf"(?<![a-z]){re.escape(tok)}(?![a-z])", norm) for tok in _FRANCE_TOKENS)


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


_SOUTH_FRANCE_CORE_TOKENS = (
    # Toulouse & Haute-Garonne
    "toulouse", "labege", "ramonville", "castanet", "auzeville", "escalquens",
    "muret", "portet", "cugnaux", "francazal", "montaudran", "balma",
    "blagnac", "colomiers", "tournefeuille", "saint-orens", "basso cambo",
    "rangueil", "rangueuil", "haute-garonne", "(31)",
    # Bordeaux & Gironde / Nouvelle-Aquitaine Sud
    "bordeaux", "merignac", "pessac", "talence", "begles", "blanquefort",
    "gradignan", "le haillan", "saint-medard", "bruges", "canejan",
    "villenave-d'ornon", "arcachon", "gironde", "(33)",
    "pau", "bayonne", "biarritz", "anglet", "tarbes", "lourdes", "agen", "dax",
    # Montpellier, Hérault, Gard & Occitanie
    "montpellier", "clapiers", "castelnau-le-lez", "perols",
    "saint-clement-de-riviere", "lattes", "mauguio", "herault", "(34)",
    "nimes", "gard", "(30)", "perpignan", "beziers", "sete", "albi",
    "castres", "montauban", "carcassonne", "narbonne", "rodez",
    "occitanie", "nouvelle-aquitaine",
)

_SOUTH_FRANCE_WIDE_TOKENS = (
    "marseille", "aix-en-provence", "aubagne", "gemenos", "gardanne", "vitrolles",
    "marignane", "istres", "salon-de-provence", "la ciotat", "meyreuil",
    "toulon", "la seyne", "six-fours", "hyeres", "ollioules",
    "nice", "sophia antipolis", "valbonne", "biot", "cannes", "antibes",
    "mougins", "carros", "grasse", "avignon", "cadarache", "manosque",
    "provence-alpes", "paca", "cote d'azur", "bouches-du-rhone", "alpes-maritimes", "var",
    "la rochelle", "poitiers", "limoges", "angouleme", "niort", "brive",
)

_ESN_BODY_RE = re.compile(
    r"\b(societe de conseil en ingenierie|cabinet de conseil en ingenierie|"
    r"esn\b|entreprise de services du numerique|societe de prestation|"
    r"cabinet de recrutement|agence d'interim|travail temporaire)\b",
    re.I,
)

_SALARY_K_RE = re.compile(r"\b([3-9]\d)\s*(?:k|000)\s*(?:€|eur)?", re.I)


def compile_company_patterns(names: tuple[str, ...] | list[str]) -> tuple[re.Pattern[str], ...]:
    return tuple(compile_kw(n) for n in names if str(n or "").strip())


def matches_company_patterns(company: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    norm = strip_accents(company)
    if not norm or not patterns:
        return False
    return any(p.search(norm) for p in patterns)


def is_esn_body(desc: str) -> bool:
    norm = strip_accents(desc[:1500])
    return bool(_ESN_BODY_RE.search(norm))


def south_france_geo_bonus(location: str, core_bonus: int = 16, wide_bonus: int = 12) -> int:
    """Reward offers in South of France (Bordeaux, Toulouse, Montpellier & surroundings)."""
    norm = strip_accents(location)
    if not norm:
        return 0
    if any(tok in norm for tok in _SOUTH_FRANCE_CORE_TOKENS):
        return core_bonus
    if any(tok in norm for tok in _SOUTH_FRANCE_WIDE_TOKENS):
        return wide_bonus
    return 0


def toulouse_geo_bonus(location: str, toulouse_bonus: int = 16, occitanie_bonus: int = 12) -> int:
    """Backwards-compatible alias for south_france_geo_bonus."""
    return south_france_geo_bonus(location, toulouse_bonus, occitanie_bonus)


def format_salary_range(sal_min: Any, sal_max: Any, currency: str = "EUR", period: str = "yearly") -> str:
    try:
        lo = float(sal_min) if sal_min else 0.0
    except (TypeError, ValueError):
        lo = 0.0
    try:
        hi = float(sal_max) if sal_max else 0.0
    except (TypeError, ValueError):
        hi = 0.0
    if lo <= 0 and hi <= 0:
        return ""
    if lo > 0 and lo < 200:
        lo *= 1000
    if hi > 0 and hi < 200:
        hi *= 1000
    sym = "€" if str(currency or "EUR").upper() in ("EUR", "€", "") else str(currency).upper()
    if period and "month" in str(period).lower():
        if lo and hi and hi > lo:
            return f"{round(lo):,}–{round(hi):,} {sym}/mois".replace(",", " ")
        val = round(hi or lo)
        return f"{val:,} {sym}/mois".replace(",", " ")
    lo_k = round(lo / 1000) if lo else 0
    hi_k = round(hi / 1000) if hi else 0
    if lo_k and hi_k and hi_k > lo_k:
        return f"{lo_k}–{hi_k} k{sym}/an"
    val_k = hi_k or lo_k
    return f"{val_k} k{sym}/an" if val_k else ""


def salary_bonus_from_text(compensation: str) -> int:
    if not compensation:
        return 0
    vals = [int(m.group(1)) for m in _SALARY_K_RE.finditer(compensation)]
    if not vals:
        return 0
    top_k = max(vals)
    if top_k >= 48:
        return 8
    if top_k >= 42:
        return 5
    return 0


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
    france_only: bool = False,
    compensation: str = "",
    extra_bonus: int = 0,
    toulouse_bonus: int = 0,
    occitanie_bonus: int = 0,
    exclude_esn: bool = False,
    esn_patterns: tuple[re.Pattern[str], ...] = (),
    exclude_large_corps: bool = False,
    large_corp_patterns: tuple[re.Pattern[str], ...] = (),
) -> JobOffer | None:
    if not title or not url:
        return None
    if france_only and not is_france_location(location):
        return None
    if exclude_us and is_us_location(location):
        return None
    if exclude_esn:
        if not company.strip():
            return None
        if matches_company_patterns(company, esn_patterns) or is_esn_body(full_desc):
            return None
    if exclude_large_corps and matches_company_patterns(company, large_corp_patterns):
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

    geo_b = toulouse_geo_bonus(location, toulouse_bonus, occitanie_bonus) if (toulouse_bonus or occitanie_bonus) else 0
    sal_b = salary_bonus_from_text(compensation)
    total = tech_score + 12 + (6 if remote else 0) + extra_bonus + geo_b + sal_b
    if total < min_score:
        return None

    is_island = france_only and is_domtom_location(location)
    track = "islands" if is_island else "startups"
    track_label = "🏝️ Îles & ZNI" if is_island else ("🇫🇷 France" if france_only else "🚀 Startup Tech")

    return JobOffer(
        uid=uid,
        track=track,
        track_label=track_label,
        source=source,
        title=title,
        company=company,
        location=location or ("France" if france_only else "Europe"),
        url=url,
        score=total,
        company_tag=tag,
        compensation=compensation,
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
    france_only: bool = False,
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
            france_only=france_only,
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
    france_only: bool = False,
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
            france_only=france_only,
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
    france_only: bool = False,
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
            france_only=france_only,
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
    france_only: bool = False,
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
            location=office or ("France" if france_only else "Europe"),
            url=url,
            tag=tag,
            full_desc=full_desc,
            remote=remote,
            contract=emp_type,
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
            france_only=france_only,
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
    france_only: bool = False,
) -> list[JobOffer]:
    """Fetch job postings from a Workable career board + full descriptions."""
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
        if france_only and not is_france_location(loc):
            continue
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
            location=loc or ("France" if france_only else "Europe"),
            url=f"https://apply.workable.com/{slug}/j/{sc}/",
            tag=tag,
            full_desc=full_desc,
            remote=bool(job.get("remote")),
            contract=clean_ws(str(job.get("type") or "")),
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
            france_only=france_only,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_jsonld_page(url: str) -> tuple[str, str, str, str]:
    """Fetch (title, location, full_description, compensation) from a JobPosting JSON-LD page."""
    try:
        page = http_get(url, timeout=12)
        jp = extract_jobposting_jsonld(page)
        if not jp:
            return "", "", "", ""
        title = clean_ws(str(jp.get("title") or ""))
        loc = ""
        jloc = jp.get("jobLocation")
        if isinstance(jloc, list) and jloc:
            jloc = jloc[0]
        if isinstance(jloc, dict):
            addr = jloc.get("address") or {}
            if isinstance(addr, dict):
                loc = clean_ws(", ".join(
                    str(addr.get(k) or "")
                    for k in ("addressLocality", "addressRegion", "addressCountry")
                    if addr.get(k)
                ))
        parts = [
            strip_html(str(jp.get("description") or "")),
            strip_html(str(jp.get("qualifications") or "")),
            strip_html(str(jp.get("experienceRequirements") or "")),
        ]
        desc = "\n".join(p for p in parts if p)
        comp = ""
        base_sal = jp.get("baseSalary")
        if isinstance(base_sal, dict):
            val = base_sal.get("value") or {}
            if isinstance(val, dict):
                comp = format_salary_range(
                    val.get("minValue") or val.get("value"),
                    val.get("maxValue"),
                    str(base_sal.get("currency") or "EUR"),
                    str(val.get("unitText") or "YEAR"),
                )
        return title, loc, desc, comp
    except (urllib.error.URLError, RuntimeError):
        return "", "", "", ""


def _fetch_teamtailor_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
    france_only: bool = True,
    toulouse_bonus: int = 0,
    occitanie_bonus: int = 0,
) -> list[JobOffer]:
    """Fetch full job postings from a Teamtailor career site via JobPosting JSON-LD."""
    results: list[JobOffer] = []
    base = f"https://{slug}.teamtailor.com"
    try:
        html = http_get(f"{base}/jobs", timeout=15)
    except (urllib.error.URLError, RuntimeError):
        return results

    rel_links = re.findall(r'href=["\']((?:https://[^"\']+)?/jobs/\d+-[a-z0-9-]+)["\']', html, re.I)
    urls: list[str] = []
    seen_u: set[str] = set()
    for link in rel_links:
        full_u = link if link.startswith("http") else f"{base}{link}"
        if full_u in seen_u:
            continue
        seen_u.add(full_u)
        slug_part = full_u.rsplit("/", 1)[-1].lower()
        if any(w in slug_part for w in ("stage", "stagiaire", "alternance", "intern", "comptable", "rh-", "commercial", "marketing", "juriste")):
            continue
        urls.append(full_u)

    if not urls:
        return results

    with ThreadPoolExecutor(max_workers=6) as pool:
        details = dict(zip(urls, pool.map(_fetch_jsonld_page, urls)))

    for u in urls:
        title, loc, full_desc, comp = details.get(u, ("", "", "", ""))
        if not title:
            continue
        jid = u.rsplit("/", 1)[-1].split("-", 1)[0]
        offer = _evaluate_candidate(
            uid=f"startups:tt:{slug}:{jid}",
            source=f"Teamtailor ({company_name})",
            title=title,
            company=company_name,
            location=loc or "France",
            url=u,
            tag=tag,
            full_desc=full_desc,
            remote="hybride" in strip_accents(f"{loc} {full_desc[:400]}") or "remote" in strip_accents(loc),
            contract="CDI",
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
            france_only=france_only,
            compensation=comp,
            extra_bonus=10,
            toulouse_bonus=toulouse_bonus,
            occitanie_bonus=occitanie_bonus,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_recruitee_board(
    company_name: str,
    slug: str,
    tag: str,
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
    france_only: bool = True,
    toulouse_bonus: int = 0,
    occitanie_bonus: int = 0,
) -> list[JobOffer]:
    """Fetch full job postings from a Recruitee JSON API board."""
    results: list[JobOffer] = []
    try:
        data = json.loads(http_get(f"https://{slug}.recruitee.com/api/offers/", timeout=15))
    except (urllib.error.URLError, RuntimeError, json.JSONDecodeError):
        return results

    for item in data.get("offers") or []:
        oid = str(item.get("id") or "")
        title = clean_ws(item.get("title") or "")
        loc = clean_ws(item.get("location") or f"{item.get('city') or ''}, {item.get('country') or ''}".strip(", "))
        parts = [
            strip_html(str(item.get("description") or "")),
            strip_html(str(item.get("requirements") or "")),
        ]
        full_desc = "\n".join(p for p in parts if p)
        url = str(item.get("careers_url") or "")
        offer = _evaluate_candidate(
            uid=f"startups:recruitee:{slug}:{oid}",
            source=f"Recruitee ({company_name})",
            title=title,
            company=company_name,
            location=loc or "France",
            url=url,
            tag=tag,
            full_desc=full_desc,
            remote=bool(item.get("remote")) or bool(item.get("hybrid")),
            contract=clean_ws(str(item.get("employment_type_code") or "CDI")),
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
            france_only=france_only,
            extra_bonus=10,
            toulouse_bonus=toulouse_bonus,
            occitanie_bonus=occitanie_bonus,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_taleez_career_page(
    company_name: str,
    career_url: str,
    tag: str,
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
    france_only: bool = True,
    toulouse_bonus: int = 0,
    occitanie_bonus: int = 0,
) -> list[JobOffer]:
    """Discover Taleez offer links from a startup career page and parse their JobPosting JSON-LD."""
    results: list[JobOffer] = []
    try:
        html = http_get(career_url, timeout=15)
    except (urllib.error.URLError, RuntimeError):
        return results

    urls = sorted(set(re.findall(r"https://taleez\.com/apply/[a-z0-9-]+", html, re.I)))
    urls = [u for u in urls if not any(w in u.lower() for w in ("stage-", "alternance-", "intern-"))]
    if not urls:
        return results

    with ThreadPoolExecutor(max_workers=6) as pool:
        details = dict(zip(urls, pool.map(_fetch_jsonld_page, urls)))

    comp_slug = re.sub(r"[^a-z0-9]+", "-", strip_accents(company_name)).strip("-")
    for u in urls:
        title, loc, full_desc, comp = details.get(u, ("", "", "", ""))
        if not title:
            continue
        jid = u.rsplit("/", 1)[-1]
        offer = _evaluate_candidate(
            uid=f"startups:taleez:{comp_slug}:{jid}",
            source=f"Taleez ({company_name})",
            title=title,
            company=company_name,
            location=loc or "Toulouse, France",
            url=u,
            tag=tag,
            full_desc=full_desc,
            remote="hybride" in strip_accents(full_desc[:500]) or "remote" in strip_accents(full_desc[:500]),
            contract="CDI",
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
            france_only=france_only,
            compensation=comp,
            extra_bonus=12,
            toulouse_bonus=toulouse_bonus,
            occitanie_bonus=occitanie_bonus,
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


def _company_tag_from_size(
    company: str,
    nb_emp: Any,
    esn_patterns: tuple[re.Pattern[str], ...],
) -> tuple[str, bool, int]:
    is_esn = matches_company_patterns(company, esn_patterns)
    if is_esn:
        return "ESN / Conseil", True, -20
    try:
        n = int(nb_emp) if nb_emp else 0
    except (TypeError, ValueError):
        n = 0
    if 0 < n <= 80:
        return f"Startup ({n}p)", False, 14
    if 80 < n <= 250:
        return f"Startup / PME ({n}p)", False, 12
    if 250 < n <= 600:
        return f"Scale-up / PME ({n}p)", False, 8
    if 600 < n <= 1000:
        return f"ETI ({n}p)", False, 0
    if n > 1000:
        return f"Grand Groupe ({n}p)", False, -10
    return "PME / Startup FR", False, 6


def _fetch_wttj_europe_startups(
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
    france_only: bool = True,
    exclude_esn: bool = True,
    esn_patterns: tuple[re.Pattern[str], ...] = (),
    exclude_large_corps: bool = True,
    large_corp_patterns: tuple[re.Pattern[str], ...] = (),
    max_employees: int = 600,
    toulouse_bonus: int = 16,
    occitanie_bonus: int = 8,
) -> list[JobOffer]:
    """Query Welcome to the Jungle (France + dedicated Toulouse/Occitanie pass) for dynamic startups & PMEs."""
    candidates: list[tuple[dict[str, Any], str]] = []
    seen: set[str] = set()
    search_batches: list[tuple[list[str], str]] = []
    if france_only:
        fr_queries = [
            "simulink",
            "electronique de puissance",
            "power electronics",
            "commande moteur",
            "motor control",
            "ingenieur automatique",
            "controle commande",
            "automatisme",
            "robotique embarque",
            "bess stockage",
            "pile a combustible",
            "hydrogene",
            "fpga vhdl",
            "rf radar",
            "hardware in the loop",
            "modelisation simulation",
        ]
        fr_facet = 'facetFilters=[["offices.country_code:FR"],["contract_type:full_time","contract_type:temporary"]]'
        search_batches.append((fr_queries, fr_facet))

        # Dedicated South of France passes (Bordeaux, Toulouse, Montpellier & surroundings)
        south_queries = [
            "electronique",
            "embarque",
            "puissance",
            "robotique",
            "automatique",
            "simulink",
            "drone",
            "spatial",
            "energie",
            "fpga",
            "rf",
        ]
        occitanie_facet = (
            'facetFilters=[["offices.country_code:FR"],'
            '["offices.state:Occitanie","offices.city:Toulouse","offices.city:Labège",'
            '"offices.city:Ramonville-Saint-Agne","offices.city:Blagnac","offices.city:Balma",'
            '"offices.city:Colomiers","offices.city:Cugnaux","offices.city:Muret",'
            '"offices.city:Montpellier","offices.city:Clapiers","offices.city:Castelnau-le-Lez",'
            '"offices.city:Saint-Clément-de-Rivière","offices.city:Nîmes","offices.city:Perpignan"],'
            '["contract_type:full_time","contract_type:temporary"]]'
        )
        na_paca_facet = (
            'facetFilters=[["offices.country_code:FR"],'
            '["offices.state:Nouvelle-Aquitaine","offices.state:Provence-Alpes-Côte d\'Azur",'
            '"offices.city:Bordeaux","offices.city:Mérignac","offices.city:Pessac","offices.city:Blanquefort",'
            '"offices.city:Talence","offices.city:Bègles","offices.city:Pau","offices.city:Bayonne",'
            '"offices.city:Marseille","offices.city:Aix-en-Provence","offices.city:Nice","offices.city:Sophia Antipolis","offices.city:Toulon"],'
            '["contract_type:full_time","contract_type:temporary"]]'
        )
        search_batches.append((south_queries, occitanie_facet))
        search_batches.append((south_queries, na_paca_facet))
    else:
        eu_queries = [
            "simulink", "power electronics", "electronique de puissance",
            "motor control", "commande moteur", "control engineer",
            "automatique", "robotics embedded", "bess microgrid",
            "fuel cell", "pile a combustible", "hardware in the loop",
        ]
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
        search_batches.append((eu_queries, eu_facet))

    for queries, facet in search_batches:
        for q in queries:
            try:
                data = http_post_json(
                    WTTJ_ALGOLIA_URL,
                    {
                        "requests": [{
                            "indexName": "wttj_jobs_production_fr",
                            "params": f"query={urllib.parse.quote(q)}&hitsPerPage=25&{facet}",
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
                company = clean_ws(org.get("name") or "")
                if not company or "ministere" in strip_accents(company):
                    continue
                if exclude_esn and matches_company_patterns(company, esn_patterns):
                    continue
                if exclude_large_corps and matches_company_patterns(company, large_corp_patterns):
                    continue
                nb_emp = org.get("nb_employees")
                try:
                    n_emp = int(nb_emp) if nb_emp else 0
                except (TypeError, ValueError):
                    n_emp = 0
                if max_employees > 0 and n_emp > max_employees:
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
        company = clean_ws(org.get("name") or "")
        nb_emp = org.get("nb_employees")
        offices = h.get("offices") or []
        fr_offices = [o for o in offices if str(o.get("country_code") or "").upper() in ("FR", "RE", "GP", "MQ", "GF", "YT", "NC", "PF")]
        chosen_offices = fr_offices[:2] if (france_only and fr_offices) else offices[:2]
        loc = ", ".join(
            f"{o.get('city') or ''} ({o.get('country_code') or ''})" for o in chosen_offices
        )
        tag, _, size_bonus = _company_tag_from_size(company, nb_emp, esn_patterns)
        comp_txt = format_salary_range(
            h.get("salary_min"),
            h.get("salary_max"),
            str(h.get("salary_currency") or "EUR"),
            str(h.get("salary_period") or "yearly"),
        )

        algolia_txt = "\n".join(str(h.get(k) or "") for k in ("summary", "profile") if h.get(k))
        page_txt = full_descs.get(url, "")
        full_desc = "\n".join(part for part in (algolia_txt, page_txt) if part).strip()

        offer = _evaluate_candidate(
            uid=f"startups:wttj:{oid}",
            source="Welcome to the Jungle",
            title=title,
            company=company,
            location=loc or ("France" if france_only else "Europe"),
            url=url,
            tag=tag,
            full_desc=full_desc,
            remote=str(h.get("remote") or "") in ("partial", "fulltime"),
            contract=str(h.get("contract_type") or ""),
            min_score=min_score,
            exclude_us=exclude_us,
            scorer=scorer,
            france_only=france_only,
            compensation=comp_txt,
            extra_bonus=size_bonus,
            toulouse_bonus=toulouse_bonus,
            occitanie_bonus=occitanie_bonus,
            exclude_esn=exclude_esn,
            esn_patterns=esn_patterns,
            exclude_large_corps=exclude_large_corps,
            large_corp_patterns=large_corp_patterns,
        )
        if offer:
            results.append(offer)
    return results


def _fetch_arbeitnow_eu(min_score: int, exclude_us: bool, scorer: ProfileScorer, france_only: bool = False) -> list[JobOffer]:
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
                france_only=france_only,
            )
            if offer:
                results.append(offer)
    return results


def _fetch_adzuna_eu(
    min_score: int,
    exclude_us: bool,
    scorer: ProfileScorer,
    countries: tuple[str, ...] = ("fr",),
    france_only: bool = True,
    exclude_esn: bool = True,
    esn_patterns: tuple[re.Pattern[str], ...] = (),
    exclude_large_corps: bool = True,
    large_corp_patterns: tuple[re.Pattern[str], ...] = (),
    toulouse_bonus: int = 16,
    occitanie_bonus: int = 8,
) -> list[JobOffer]:
    """Optional free-tier Adzuna job board aggregator (activates when ADZUNA_APP_ID/KEY are set)."""
    app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
    app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key or not countries:
        return []

    results: list[JobOffer] = []
    seen: set[str] = set()
    fr_queries = [
        ("simulink", ""),
        ("electronique de puissance", ""),
        ("power electronics", ""),
        ("commande moteur", ""),
        ("ingenieur automatique", ""),
        ("controle commande", ""),
        ("fpga vhdl", ""),
        ("rf radar", ""),
        ("stockage energie", ""),
        ("robotique embarque", ""),
        # Dedicated South of France passes (Toulouse, Bordeaux, Montpellier & surroundings)
        ("electronique", "Toulouse"),
        ("embarque", "Toulouse"),
        ("automatique simulink", "Toulouse"),
        ("robotique drone", "Toulouse"),
        ("energie puissance", "Toulouse"),
        ("electronique", "Bordeaux"),
        ("embarque", "Bordeaux"),
        ("automatique energie", "Bordeaux"),
        ("electronique", "Montpellier"),
        ("embarque", "Montpellier"),
        ("automatique energie", "Montpellier"),
    ]
    intl_queries = [("simulink control", ""), ("power electronics", ""), ("motor control", "")]

    for cc in countries:
        cc_low = cc.lower().strip()
        queries = fr_queries if cc_low == "fr" else intl_queries
        for q, where in queries:
            where_param = f"&where={urllib.parse.quote(where)}&distance=35" if where else ""
            url = (
                f"https://api.adzuna.com/v1/api/jobs/{cc_low}/search/1?"
                f"app_id={urllib.parse.quote(app_id)}&app_key={urllib.parse.quote(app_key)}"
                f"&results_per_page=15&what={urllib.parse.quote(q)}{where_param}&content-type=application/json"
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
                if exclude_esn and (not company or matches_company_patterns(company, esn_patterns)):
                    continue
                if exclude_large_corps and matches_company_patterns(company, large_corp_patterns):
                    continue
                is_esn = matches_company_patterns(company, esn_patterns)
                loc = clean_ws((item.get("location") or {}).get("display_name") or cc_low.upper())
                desc = strip_html(item.get("description") or "")
                comp_txt = format_salary_range(item.get("salary_min"), item.get("salary_max"), "EUR", "yearly")
                tag = "ESN / Conseil" if is_esn else ("PME / Entreprise FR" if cc_low == "fr" else "Job Board Agrégateur EU")
                offer = _evaluate_candidate(
                    uid=f"startups:adzuna:{cc_low}:{jid}",
                    source=f"Adzuna ({cc_low.upper()})",
                    title=title,
                    company=company,
                    location=f"{loc} ({cc_low.upper()})",
                    url=str(item.get("redirect_url") or ""),
                    tag=tag,
                    full_desc=desc,
                    remote="remote" in strip_accents(f"{title} {desc}") or "teletravail" in strip_accents(f"{title} {desc}"),
                    contract=clean_ws(str(item.get("contract_time") or item.get("contract_type") or "")),
                    min_score=min_score,
                    exclude_us=exclude_us,
                    scorer=scorer,
                    france_only=france_only,
                    compensation=comp_txt,
                    toulouse_bonus=toulouse_bonus,
                    occitanie_bonus=occitanie_bonus,
                    exclude_esn=exclude_esn,
                    esn_patterns=esn_patterns,
                    exclude_large_corps=exclude_large_corps,
                    large_corp_patterns=large_corp_patterns,
                )
                if offer:
                    results.append(offer)
    return results


def _fetch_france_travail_france(
    min_score: int,
    scorer: ProfileScorer,
    exclude_esn: bool = True,
    esn_patterns: tuple[re.Pattern[str], ...] = (),
    exclude_large_corps: bool = True,
    large_corp_patterns: tuple[re.Pattern[str], ...] = (),
    toulouse_bonus: int = 16,
    occitanie_bonus: int = 12,
) -> list[JobOffer]:
    """Official free France Travail API v2 across metropolitan France (activates when credentials are set)."""
    from .islands_zni import get_france_travail_token

    access_token = get_france_travail_token()
    if not access_token:
        return []

    headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}
    queries = (
        ("simulink", ""),
        ("electronique de puissance", ""),
        ("commande moteur", ""),
        ("ingenieur automatique", ""),
        ("ingenieur controle commande", ""),
        ("fpga vhdl", ""),
        ("ingenieur rf radar", ""),
        ("stockage energie bess", ""),
        ("ingenieur systemes embarques", ""),
        # Dedicated South of France pass: Toulouse (31), Bordeaux (33), Montpellier (34)
        ("ingenieur electronique", "31,33,34"),
        ("ingenieur embarque", "31,33,34"),
        ("ingenieur automatique", "31,33,34"),
    )
    results: list[JobOffer] = []
    seen: set[str] = set()

    for kw, dept in queries:
        dept_param = f"&departement={urllib.parse.quote(dept)}" if dept else ""
        url = (
            "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search?"
            f"motsCles={urllib.parse.quote(kw)}{dept_param}&typeContrat=CDI,CDD&range=0-24"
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
            company = clean_ws((item.get("entreprise") or {}).get("nom") or "")
            if exclude_esn and (not company or matches_company_patterns(company, esn_patterns)):
                continue
            if exclude_large_corps and matches_company_patterns(company, large_corp_patterns):
                continue
            is_esn = matches_company_patterns(company, esn_patterns)
            loc = clean_ws((item.get("lieuTravail") or {}).get("libelle") or "France")
            full_desc = clean_ws(item.get("description") or "")
            sal_obj = item.get("salaire") or {}
            comp_txt = clean_ws(str(sal_obj.get("libelle") or sal_obj.get("commentaire") or ""))[:60]
            url_off = (item.get("origineOffre") or {}).get("urlOrigine") or f"https://candidat.francetravail.fr/offres/recherche/detail/{oid}"
            is_island = is_domtom_location(loc)
            offer = _evaluate_candidate(
                uid=f"islands:ft:{oid}" if is_island else f"startups:ft:{oid}",
                source="France Travail (DOM-TOM)" if is_island else "France Travail",
                title=title,
                company=company or "Entreprise France",
                location=f"{loc} (FR)" if "(fr)" not in loc.lower() and not is_island else loc,
                url=url_off,
                tag="ESN / Conseil" if is_esn else "Offre France Travail",
                full_desc=full_desc,
                remote="teletravail" in strip_accents(full_desc) or "remote" in strip_accents(full_desc),
                contract=clean_ws(item.get("typeContratLibelle") or item.get("typeContrat") or "CDI"),
                min_score=min_score,
                exclude_us=True,
                scorer=scorer,
                france_only=True,
                compensation=comp_txt,
                toulouse_bonus=toulouse_bonus,
                occitanie_bonus=occitanie_bonus,
                exclude_esn=exclude_esn,
                esn_patterns=esn_patterns,
                exclude_large_corps=exclude_large_corps,
                large_corp_patterns=large_corp_patterns,
            )
            if offer:
                results.append(offer)
    return results


def fetch_startup_offers(config: dict[str, Any], scorer: ProfileScorer) -> list[JobOffer]:
    st_cfg = config.get("startups", {})
    min_score = int(st_cfg.get("min_score", 36))
    exclude_us = bool(st_cfg.get("exclude_us", True))
    france_only = bool(st_cfg.get("france_only", True))
    exclude_esn = bool(st_cfg.get("exclude_esn", True))
    exclude_large_corps = bool(st_cfg.get("exclude_large_corps", True))
    max_employees = int(st_cfg.get("max_employees", 600))
    south_core_bonus = int(st_cfg.get("south_france_bonus", st_cfg.get("toulouse_bonus", 16)))
    south_wide_bonus = int(st_cfg.get("south_france_wide_bonus", st_cfg.get("occitanie_bonus", 12)))

    esn_patterns = compile_company_patterns(config.get("vie", {}).get("esn_names", []))
    large_corp_patterns = compile_company_patterns(config.get("vie", {}).get("large_corps", []))

    adzuna_countries = tuple(st_cfg.get("adzuna_countries", ("fr",) if france_only else ("de", "ch", "nl", "gb", "es", "at", "be", "nz", "ca")))
    enable_arbeitnow = bool(st_cfg.get("enable_arbeitnow", not france_only))
    enable_france_travail = bool(st_cfg.get("enable_france_travail", france_only))

    tasks: list[tuple[Any, tuple[Any, ...]]] = []
    default_tag = "Startup / PME FR" if france_only else "Startup EU"
    for b in st_cfg.get("greenhouse_boards", []):
        tasks.append((_fetch_greenhouse_board, (b["name"], b["slug"], b.get("tag", default_tag), min_score, exclude_us, scorer, france_only)))
    for b in st_cfg.get("ashby_boards", []):
        tasks.append((_fetch_ashby_board, (b["name"], b["slug"], b.get("tag", default_tag), min_score, exclude_us, scorer, france_only)))
    for b in st_cfg.get("lever_boards", []):
        tasks.append((_fetch_lever_board, (b["name"], b["slug"], b.get("tag", default_tag), min_score, exclude_us, scorer, france_only)))
    for b in st_cfg.get("personio_boards", []):
        tasks.append((_fetch_personio_board, (b["name"], b["slug"], b.get("tag", default_tag), min_score, exclude_us, scorer, france_only)))
    for b in st_cfg.get("workable_boards", []):
        tasks.append((_fetch_workable_board, (b["name"], b["slug"], b.get("tag", default_tag), min_score, exclude_us, scorer, france_only)))
    for b in st_cfg.get("teamtailor_boards", []):
        tasks.append((_fetch_teamtailor_board, (b["name"], b["slug"], b.get("tag", default_tag), min_score, exclude_us, scorer, france_only, south_core_bonus, south_wide_bonus)))
    for b in st_cfg.get("recruitee_boards", []):
        tasks.append((_fetch_recruitee_board, (b["name"], b["slug"], b.get("tag", default_tag), min_score, exclude_us, scorer, france_only, south_core_bonus, south_wide_bonus)))
    for b in st_cfg.get("taleez_career_pages", []):
        tasks.append((_fetch_taleez_career_page, (b["name"], b["url"], b.get("tag", default_tag), min_score, exclude_us, scorer, france_only, south_core_bonus, south_wide_bonus)))

    tasks.append((
        _fetch_wttj_europe_startups,
        (min_score, exclude_us, scorer, france_only, exclude_esn, esn_patterns, exclude_large_corps, large_corp_patterns, max_employees, south_core_bonus, south_wide_bonus),
    ))
    if enable_arbeitnow:
        tasks.append((_fetch_arbeitnow_eu, (min_score, exclude_us, scorer, france_only)))
    if adzuna_countries:
        tasks.append((
            _fetch_adzuna_eu,
            (min_score, exclude_us, scorer, adzuna_countries, france_only, exclude_esn, esn_patterns, exclude_large_corps, large_corp_patterns, south_core_bonus, south_wide_bonus),
        ))
    if enable_france_travail:
        tasks.append((
            _fetch_france_travail_france,
            (min_score, scorer, exclude_esn, esn_patterns, exclude_large_corps, large_corp_patterns, south_core_bonus, south_wide_bonus),
        ))

    offers: list[JobOffer] = []
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(fn, *args) for fn, args in tasks]
        for fut in futures:
            try:
                offers.extend(fut.result())
            except Exception:
                continue

    # Apply South of France bonus to legacy ATS board offers that don't take geo bonus params directly
    for o in offers:
        if any(o.uid.startswith(p) for p in ("startups:gh:", "startups:ashby:", "startups:lever:", "startups:personio:", "startups:workable:")):
            o.score += south_france_geo_bonus(o.location, south_core_bonus, south_wide_bonus)
    return offers
