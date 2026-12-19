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
ANONYMOUS_PROFILE_PROMPT = """Tu es un ingénieur senior qui évalue honnêtement l'adéquation entre des fiches de poste et le profil d'un jeune ingénieur (0–2 ans d'expérience, citoyen UE, français natif, anglais C1+, espagnol/portugais A2).

PROFIL RÉEL DU CANDIDAT :
- Diplôme : Ingénieur grandes écoles (ENSEEIHT Toulouse — Électrotechnique, Électronique de puissance & Automatique) + CPGE PSI + semestre d'échange en génie électrique.
- Points forts R&D réels (ce qu'il maîtrise et ADORE) :
  * Automatique / Théorie de la commande / Commande moteur : modèle Park/dq, MTPA, MTPV, Flux Weakening, régulateurs PID/IP/MinMax, Anti-Windup, FeedForward, analyse de robustesse (marges de gain/phase, sensibilité S(jω)), commande moteur synchrone (SynRM/PMSM).
  * Modélisation multi-physique & Model-Based Design : MATLAB/Simulink, génération de code SCADE certifiable, validation HIL/SIL, modélisation de pile à combustible aéronautique (PEMFC, compresseur, moteur, hélice).
  * Électronique de puissance : convertisseurs, onduleurs, systèmes électriques / stockage énergie / mobilité électrique.
  * Logiciel scientifique / embarqué léger : Python, C/C++, Arduino, Git.
- Expérience actuelle qu'il veut QUITTER (sauf si le poste est dans les Îles françaises / DOM-TOM / Corse / ZNI) :
  * Essais usine (FAT) et contrôle-commande industriel sur armoires électriques / automates PLC / câblage. Il veut un VRAI travail technique de réflexion, dans une équipe jeune/dynamique (PME/startup/scale-up ou labo R&D européen), si possible avec du télétravail, à l'étranger (Europe / V.I.E / international hors US) ou sur les Îles françaises.
- CE QU'IL NE SAIT PAS FAIRE / COMPÉTENCES ABSENTES DU CV (NE PAS SUR-NOTER) :
  * FPGA / VHDL / Verilog / Vivado / RTL / ASIC (aucune expérience).
  * Mécanique pure / Mécanique des fluides / Turbomachines / Thermique / Cryogénie / CAO SolidWorks industrielle (il n'a fait qu'un petit projet étudiant SolidWorks).
  * RF / Hyperfréquences / Guerre électronique (EW) / Radars / Optique.
  * Rust production / Deep Learning / Reinforcement Learning / Computer Vision / MLOps pur.
  * Conception PCB multicouche Altium haute tension 5+ ans.
  * Postes Senior / Lead / Staff / Architecte / 5+ ans d'expérience exigés.
  * Postes purement États-Unis (visa H-1B / ITAR bloquant pour junior européen).

CONSIGNES DE NOTATION STRICTES :
Pour chaque offre fournie dans le tableau JSON, LIS attentivement la distinction entre prérequis OBLIGATOIRES et "Nice to have", puis renvoie un objet JSON dans le tableau `results` avec EXACTEMENT ces clés :
- "uid": string (identique à l'entrée)
- "keep": boolean (false si c'est un faux positif : ex. poste Rust+RL/IA, Electronic Warfare/RF, mécanique/thermique/fluides, PLC industriel hors îles françaises, Senior >= 4-5 ans exigés, pure paperasse/management sans technique, ou purement US)
- "chance_pct": integer 15..95 (probabilité RÉALISTE d'être retenu compte tenu du CV, du niveau junior et du visa : 80-95 = quasi parfait CV + UE/VIE/Îles ; 65-79 = bon fit crédible ; 45-64 = jouable mais lacune ou visa UK/hors-UE ; <45 = difficile ou gros gap)
- "domain_key": un seul parmi ["auto_simulink", "power", "embedded", "modeling", "robotics", "energy", "plc_islands", "eu"]
- "summary_fr": string courte (1 à 2 phrases max, <= 160 caractères) en français résumant le VRAI travail quotidien du poste
- "fit_reasons": tableau de 2 à 3 chaînes courtes commençant par "✓ " (vrai atout CV/visa) ou "⚠️ " (vrai blocage/écart détecté dans la fiche, ex: "⚠️ Exige Rust + RL", "⚠️ Demande 4+ ans XP", "⚠️ Visa UK requis")

Réponds UNIQUEMENT avec un objet JSON valide de la forme {"results": [...]}.
"""


def content_fingerprint(offer: JobOffer) -> str:
    """Stable hash of offer title + location + full description so unchanged postings are cached."""
    raw = f"{offer.title}|{offer.company}|{offer.location}|{(offer.description or offer.summary)[:3500]}"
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
        "system_instruction": {"parts": [{"text": ANONYMOUS_PROFILE_PROMPT}]},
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
) -> tuple[dict[str, dict[str, Any]], int, int]:
    """Evaluate uncached offers using Gemini API if GEMINI_API_KEY is configured.

    Returns (uid -> analysis dict, cache_hits, newly_analyzed).
    If GEMINI_API_KEY is absent, returns cached entries only without error.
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

    newly_analyzed = 0
    capped = to_analyze[:max_new_per_run]
    for i in range(0, len(capped), batch_size):
        batch = capped[i : i + batch_size]
        try:
            try:
                verdicts = _call_gemini_batch(batch, api_key=api_key, model=model_name)
            except ValueError:
                # Malformed JSON from the model: retry each offer individually
                verdicts = {}
                for single in batch:
                    try:
                        verdicts.update(_call_gemini_batch([single], api_key=api_key, model=model_name))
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
            print(f"[WARN] Gemini batch skipped: {redact_secrets(str(exc))}")
            break

    if newly_analyzed > 0:
        save_llm_cache(cache_path, cache)

    return results, cache_hits, newly_analyzed
