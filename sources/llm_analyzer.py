"""Semantic LLM job analyzer using Google Gemini API (stdlib only) with persistent zero-waste cache."""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
from pathlib import Path
from typing import Any

from .http_client import http_request, redact_secrets
from .models import JobOffer, clean_ws

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
FALLBACK_GEMINI_MODELS = ("gemini-3-flash-preview", "gemini-3.5-flash")
GEMINI_ENDPOINT_TPL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

# Strictly anonymous technical profile (zero PII — safe for public repositories)
# Le profil du candidat n'est plus dans le code (dépôt public) : il est lu dans le secret
# GitHub CANDIDATE_PROFILE. Seules les consignes de notation, génériques, restent ici.
PROFILE_ENV_VAR = "CANDIDATE_PROFILE"

SCORING_INSTRUCTIONS = """CONSIGNES DE NOTATION STRICTES :
Pour chaque offre fournie dans le tableau JSON, LIS attentivement la distinction entre prérequis OBLIGATOIRES et "Nice to have", puis renvoie un objet JSON dans le tableau `results` avec EXACTEMENT ces clés :
- "uid": string (identique à l'entrée)
- "keep": boolean (false si c'est un faux positif :
  1) TOUTE offre d'ESN, société de conseil en ingénierie, société de prestation ou cabinet de recrutement/intérim (ex: Capgemini, Alten, SII, Akkodis, Expleo, Assystem, Segula, Sopra, Ingeliance, Link Consulting, eXalt, Elsys Design, Fortil, CS Group, Adecco, Externatic, Silkhom, etc.) -> keep=false impérativement ;
  2) poste Rust+RL/IA, mécanique/thermique/fluides, Senior >= 4-5 ans exigés, pure paperasse/management sans technique ;
  3) poste hors France/DOM-TOM qui n'est PAS un V.I.E — seuls les postes en France métropolitaine, dans les DOM-TOM/Corse, et les V.I.E à l'étranger avec track="vie" doivent être conservés)
- "chance_pct": integer 15..95 (probabilité RÉALISTE d'être retenu compte tenu du CV, du niveau junior et du visa : privilégie les startups / PME / jeunes scale-ups dynamiques, le Sud de la France (Bordeaux, Toulouse, Montpellier et autour — Occitanie, Nouvelle-Aquitaine, PACA), et les salaires compétitifs ; 80-95 = quasi parfait CV + startup/PME dynamique + Sud de la France/DOM-TOM/V.I.E ; 65-79 = bon fit crédible ; 45-64 = jouable mais lacune ; <45 = difficile ou gros gap)
- FPGA / VHDL / Verilog et RF / hyperfréquences / radar / guerre électronique : le candidat n'y a pas d'expérience mais VEUT s'y orienter. Garde ces offres (keep=true), ne baisse pas chance_pct pour ce seul motif et signale-le en "✓ Domaine visé : …" plutôt qu'en "⚠️".
- Les postes d'automatisme industriel (PLC, automates, armoires, SCADA, mise en service) ne sont PAS des faux positifs : garde-les (keep=true), note-les normalement et classe-les en "plc_islands".
- "domain_key": un seul parmi ["auto_simulink", "power", "embedded", "modeling", "robotics", "energy", "plc_islands", "eu"]
- "summary_fr": string courte (1 à 2 phrases max, <= 160 caractères) en français résumant le VRAI travail quotidien du poste
- "fit_reasons": tableau de 2 à 3 chaînes courtes commençant par "✓ " (vrai atout CV/startup/Sud de la France/salaire/visa) ou "⚠️ " (vrai blocage/écart détecté dans la fiche, ex: "⚠️ Exige Rust + RL", "⚠️ Demande 4+ ans XP")

CONFIDENTIALITÉ : les résumés et raisons sont publiés sur une page publique. Ne cite JAMAIS le nom de l'école, du diplôme, d'un employeur ou d'une ville d'études du candidat : écris par exemple "✓ CV : commande moteur" et non le nom d'un établissement.

Réponds UNIQUEMENT avec un objet JSON valide de la forme {"results": [...]}.
"""


# À incrémenter quand les consignes changent : les offres déjà notées sont réévaluées une fois.
PROMPT_VERSION = "5"


def build_system_prompt(profile: str, extra_context: str = "") -> str:
    """Assemble le prompt système : profil (secret) + avis 👍/👎 + consignes de notation (code)."""
    parts = [profile.strip()]
    if extra_context.strip():
        parts.append(extra_context.strip())
    parts.append(SCORING_INSTRUCTIONS)
    return "\n\n".join(parts)


def content_fingerprint(offer: JobOffer) -> str:
    """Stable hash of offer title + location + full description so unchanged postings are cached."""
    raw = (
        f"v{PROMPT_VERSION}|{offer.title}|{offer.company}|{offer.location}|"
        f"{(offer.description or offer.summary)[:3500]}"
    )
    return hashlib.sha256(raw.encode("utf-8", errors="ignore")).hexdigest()[:16]


def load_llm_cache(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def save_llm_cache(path: Path, cache: dict[str, dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Cap cache at 2500 most recent entries to keep repo state compact
    items = list(cache.items())[-2500:]
    path.write_text(json.dumps(dict(items), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _extract_json_payload(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return json.loads(cleaned)


def _call_gemini_batch(
    batch: list[JobOffer],
    api_key: str,
    model: str = DEFAULT_GEMINI_MODEL,
    system_prompt: str = "",
) -> dict[str, dict[str, Any]]:
    """Send a compact batch of offers to Gemini API and return uid -> structured verdict."""
    offers_payload = [
        {
            "uid": o.uid,
            "track": o.track,
            "title": o.title,
            "company": o.company,
            "company_tag": o.company_tag,
            "location": o.location,
            "remote": o.remote,
            "description": clean_ws(o.description or o.summary)[:2800],
        }
        for o in batch
    ]

    user_prompt = (
        "Analyse honnêtement ces offres d'emploi par rapport au profil ci-dessus :\n"
        + json.dumps(offers_payload, ensure_ascii=False)
    )
    body = {
        "system_instruction": {"parts": [{"text": system_prompt or SCORING_INSTRUCTIONS}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    encoded = json.dumps(body).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    candidate_models = [model] + [m for m in FALLBACK_GEMINI_MODELS if m != model]
    last_exc: Exception | None = None
    raw = b""
    for m in candidate_models:
        url = GEMINI_ENDPOINT_TPL.format(model=m)
        try:
            raw = http_request(
                url,
                method="POST",
                headers=headers,
                data=encoded,
                timeout=45,
                max_retries=3,
            )
            break
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in {404, 429, 503}:
                continue
            raise
    else:
        if last_exc is not None:
            raise last_exc

    resp = json.loads(raw.decode("utf-8"))
    text = (
        resp.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
    )
    parsed = _extract_json_payload(text)
    out: dict[str, dict[str, Any]] = {}
    for item in parsed.get("results") or []:
        if isinstance(item, dict) and item.get("uid"):
            out[str(item["uid"])] = item
    return out


def analyze_offers_with_llm(
    offers: list[JobOffer],
    cache_path: Path,
    *,
    batch_size: int = 6,
    max_new_per_run: int = 150,
    model: str | None = None,
    errors: list[str] | None = None,
    extra_context: str = "",
) -> tuple[dict[str, dict[str, Any]], int, int]:
    """Evaluate uncached offers using Gemini API if GEMINI_API_KEY is configured.

    Returns (uid -> analysis dict, cache_hits, newly_analyzed).
    If GEMINI_API_KEY is absent, returns cached entries only without error.
    If the CANDIDATE_PROFILE secret is missing, no new offer is analyzed (an analysis
    without the profile would be wrong and cached) and a problem is added to `errors`.
    Any Gemini failure is also appended to `errors` so watch.py can report it in the run log.
    """
    cache = load_llm_cache(cache_path)
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    model_name = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL

    results: dict[str, dict[str, Any]] = {}
    to_analyze: list[JobOffer] = []
    cache_hits = 0

    for o in offers:
        fp = content_fingerprint(o)
        cached = cache.get(o.uid)
        if cached and cached.get("fp") == fp:
            results[o.uid] = cached
            cache_hits += 1
        else:
            to_analyze.append(o)

    if not api_key or not to_analyze:
        return results, cache_hits, 0

    profile = os.environ.get(PROFILE_ENV_VAR, "").strip()
    if not profile:
        msg = (
            f"Analyse IA suspendue : le secret {PROFILE_ENV_VAR} est absent, "
            f"{len(to_analyze)} offre(s) gardée(s) sans vérification IA."
        )
        print(f"[WARN] {msg}")
        if errors is not None:
            errors.append(msg)
        return results, cache_hits, 0
    system_prompt = build_system_prompt(profile, extra_context)

    newly_analyzed = 0
    capped = to_analyze[:max_new_per_run]
    for i in range(0, len(capped), batch_size):
        batch = capped[i : i + batch_size]
        try:
            try:
                verdicts = _call_gemini_batch(
                    batch, api_key=api_key, model=model_name, system_prompt=system_prompt
                )
            except ValueError:
                # Malformed JSON from the model: retry each offer individually
                verdicts = {}
                for single in batch:
                    try:
                        verdicts.update(
                            _call_gemini_batch(
                                [single], api_key=api_key, model=model_name, system_prompt=system_prompt
                            )
                        )
                    except ValueError:
                        print(f"[WARN] Gemini réponse illisible pour {single.uid}, ignorée ce jour.")
            for o in batch:
                v = verdicts.get(o.uid)
                if not v:
                    continue
                entry = {
                    "fp": content_fingerprint(o),
                    "keep": bool(v.get("keep", True)),
                    "chance_pct": max(12, min(95, int(v.get("chance_pct", 50)))),
                    "domain_key": str(v.get("domain_key") or ""),
                    "summary_fr": clean_ws(str(v.get("summary_fr") or ""))[:200],
                    "fit_reasons": [clean_ws(str(r)) for r in (v.get("fit_reasons") or []) if r][:4],
                }
                cache[o.uid] = entry
                results[o.uid] = entry
                newly_analyzed += 1
            if i + batch_size < len(capped):
                time.sleep(1.0)
        except (urllib.error.URLError, RuntimeError, ValueError, KeyError) as exc:
            reason = redact_secrets(str(exc))
            remaining = len(capped) - i
            print(f"[WARN] Gemini batch skipped: {reason}")
            if errors is not None:
                errors.append(
                    f"Gemini indisponible ({reason[:160]}) : {remaining} offre(s) gardée(s) sans vérification IA."
                )
            break

    if newly_analyzed > 0:
        save_llm_cache(cache_path, cache)

    return results, cache_hits, newly_analyzed
