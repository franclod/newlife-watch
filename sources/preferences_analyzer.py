"""Synthèse automatique des préférences à partir des votes 👍 / 👎 via Gemini.

Fonctionnement (100 % stdlib, 0 appel API si aucun nouveau vote) :
- compare `votes_fingerprint(resolved_votes)` à la dernière synthèse enregistrée
  dans `state/preferences_profile.json` ;
- dès que de nouveaux votes ou motifs 👎 apparaissent, demande à Gemini d'analyser
  les offres votées pour en extraire :
  * ce qui convient au candidat (`likes_patterns`) ;
  * ce qui ne convient pas (`dislikes_patterns`) ;
  * des règles d'affinage directement réinjectées dans le prompt de notation (`scoring_rules`) ;
  * une explication courte offre par offre (`per_offer`) ;
- génère un fichier Markdown lisible et strictement anonyme (`state/preferences_summary.md`)
  dans le dépôt et prépare un résumé HTML compact pour Telegram.
"""

from __future__ import annotations

import html
import json
import os
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .feedback import DOWNVOTE_REASONS, VOTE_DOWN, VOTE_UP, vote_stats, votes_fingerprint
from .http_client import http_request, redact_secrets
from .llm_analyzer import (
    DEFAULT_GEMINI_MODEL,
    FALLBACK_GEMINI_MODELS,
    GEMINI_ENDPOINT_TPL,
    _extract_json_payload,
)

PREFERENCES_SYSTEM_PROMPT = """Tu es un analyste carrière qui aide un jeune ingénieur à affiner sa veille emploi à partir de ses votes 👍 (intéressé) et 👎 (pas intéressé).

À partir de la liste JSON des offres votées (avec éventuellement le motif explicite sur certains 👎 : Domaine / métier, Lieu / zone, Niveau demandé, Entreprise / contexte), renvoie UNIQUEMENT un objet JSON valide avec EXACTEMENT ces clés :
- "likes_patterns": tableau de 2 à 5 phrases courtes en français décrivant ce qui revient dans ses 👍 (types de missions, domaines, zones, formats d'entreprise). Vide si aucun 👍.
- "dislikes_patterns": tableau de 2 à 5 phrases courtes en français décrivant ce qui revient dans ses 👎 (ce qu'il rejette et pourquoi). Vide si aucun 👎.
- "scoring_rules": tableau de 3 à 6 consignes courtes et actionnables pour le modèle de notation (ex: "Privilégier les postes R&D commande moteur / électronique de puissance en PME ou scale-up UE", "Pénaliser les postes orientés support terrain ou hors zone cible").
- "per_offer": tableau d'objets, UN par offre reçue en entrée, avec EXACTEMENT :
  * "uid": string (identique à l'entrée)
  * "takeaway_fr": string courte (1 phrase, <= 150 caractères) résumant concrètement ce qui lui a convenu (si 👍) ou ce qui n'a pas convenu (si 👎, en tenant compte du motif indiqué s'il existe).

CONFIDENTIALITÉ STRICTE (fichier publié dans un dépôt public) :
Ne mentionne JAMAIS de nom personnel, d'adresse email, de nom d'école, de diplôme précis ou d'employeur du candidat. Reste 100 % factuel sur les critères techniques, géographiques et le contenu des offres publiques.
"""


def load_preferences_profile(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_preferences_profile(path: Path, profile: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _call_gemini_preferences(
    voted_payload: list[dict[str, Any]],
    api_key: str,
    model: str = DEFAULT_GEMINI_MODEL,
) -> dict[str, Any]:
    user_prompt = (
        "Voici les offres votées par le candidat (du plus récent au plus ancien). "
        "Analyse ce qui lui va et ce qui ne lui va pas :\n"
        + json.dumps(voted_payload, ensure_ascii=False)
    )
    body = {
        "system_instruction": {"parts": [{"text": PREFERENCES_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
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
    if not isinstance(parsed, dict):
        raise ValueError("Réponse JSON inattendue pour la synthèse des préférences")
    return parsed


def _clean_str_list(items: Any, limit: int = 8) -> list[str]:
    if not isinstance(items, list):
        return []
    out: list[str] = []
    for item in items:
        txt = str(item or "").strip()
        if txt:
            out.append(txt)
        if len(out) >= limit:
            break
    return out


def render_preferences_markdown(profile: dict[str, Any], stats: dict[str, Any] | None = None) -> str:
    """Génère le fichier Markdown anonyme `state/preferences_summary.md`."""
    stats = stats or {}
    updated = str(profile.get("updated_at") or "")[:10] or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    counts = profile.get("vote_counts") or {}
    up_n = int(counts.get("up", stats.get("up", 0)))
    down_n = int(counts.get("down", stats.get("down", 0)))

    lines: list[str] = [
        "# Synthèse des préférences (votes 👍 / 👎)",
        "",
        f"- **Dernière mise à jour** : {updated}",
        f"- **Votes analysés** : 👍 {up_n} · 👎 {down_n}",
    ]
    avg_up = stats.get("avg_chance_up")
    avg_down = stats.get("avg_chance_down")
    if avg_up is not None or avg_down is not None:
        up_s = f"{avg_up} %" if avg_up is not None else "—"
        down_s = f"{avg_down} %" if avg_down is not None else "—"
        lines.append(f"- **Score moyen prédit par l'IA** : 👍 {up_s} vs 👎 {down_s}")
    lines.append("")

    likes = _clean_str_list(profile.get("likes_patterns"), limit=8)
    lines.append("## Ce qui te convient (👍)")
    if likes:
        lines.extend(f"- {p}" for p in likes)
    else:
        lines.append("- *Pas encore assez de votes 👍 pour dégager une tendance.*")
    lines.append("")

    dislikes = _clean_str_list(profile.get("dislikes_patterns"), limit=8)
    lines.append("## Ce qui ne te convient pas (👎)")
    if dislikes:
        lines.extend(f"- {p}" for p in dislikes)
    else:
        lines.append("- *Pas encore assez de votes 👎 pour dégager une tendance.*")
    lines.append("")

    rules = _clean_str_list(profile.get("scoring_rules"), limit=8)
    lines.append("## Règles d'affinage actives (injectées dans Gemini)")
    if rules:
        lines.extend(f"- {r}" for r in rules)
    else:
        lines.append("- *Aucune règle spécifique pour le moment.*")
    lines.append("")

    per_offer = profile.get("per_offer") or []
    lines.append("## Détail offre par offre")
    if per_offer:
        for item in per_offer:
            if not isinstance(item, dict):
                continue
            icon = "👍" if item.get("vote") == VOTE_UP else "👎"
            title = str(item.get("title") or item.get("uid") or "").strip()
            company = str(item.get("company") or "").strip()
            location = str(item.get("location") or "").strip()
            reason_code = str(item.get("reason") or "").strip()
            reason_txt = f" · *Motif : {DOWNVOTE_REASONS[reason_code]}*" if reason_code in DOWNVOTE_REASONS else ""
            takeaway = str(item.get("takeaway_fr") or "").strip()
            meta = " — ".join(p for p in (title, company) if p)
            loc_part = f" ({location})" if location else ""
            lines.append(f"- {icon} **{meta}**{loc_part}{reason_txt}")
            if takeaway:
                lines.append(f"  - {takeaway}")
    else:
        lines.append("- *Aucune offre votée pour le moment.*")
    lines.append("")
    return "\n".join(lines)


def format_preferences_telegram_message(profile: dict[str, Any], stats: dict[str, Any] | None = None) -> str:
    """Construit un récapitulatif HTML concis pour Telegram lors d'une mise à jour des préférences."""
    counts = profile.get("vote_counts") or {}
    up_n = int(counts.get("up", (stats or {}).get("up", 0)))
    down_n = int(counts.get("down", (stats or {}).get("down", 0)))

    lines: list[str] = [
        f"🎯 <b>Préférences affinées</b> (👍 {up_n} · 👎 {down_n})",
    ]
    likes = _clean_str_list(profile.get("likes_patterns"), limit=4)
    if likes:
        lines.append("")
        lines.append("<b>Ce qui te va :</b>")
        lines.extend(f"• {html.escape(p)}" for p in likes)

    dislikes = _clean_str_list(profile.get("dislikes_patterns"), limit=4)
    if dislikes:
        lines.append("")
        lines.append("<b>Ce qui ne te va pas :</b>")
        lines.extend(f"• {html.escape(p)}" for p in dislikes)

    per_offer = [x for x in (profile.get("per_offer") or []) if isinstance(x, dict)][:5]
    if per_offer:
        lines.append("")
        lines.append("<b>Dernières offres votées :</b>")
        for item in per_offer:
            icon = "👍" if item.get("vote") == VOTE_UP else "👎"
            title = html.escape(str(item.get("title") or "")[:60])
            reason_code = str(item.get("reason") or "")
            reason_badge = f" [{html.escape(DOWNVOTE_REASONS[reason_code])}]" if reason_code in DOWNVOTE_REASONS else ""
            takeaway = html.escape(str(item.get("takeaway_fr") or "")[:140])
            entry = f"{icon} <b>{title}</b>{reason_badge}"
            if takeaway:
                entry += f" — {takeaway}"
            lines.append(entry)

    lines.append("")
    lines.append("<i>Synthèse enregistrée dans <code>state/preferences_summary.md</code> et active pour la veille.</i>")
    text = "\n".join(lines)
    if len(text) > 3800:
        text = text[:3790] + "…"
    return text


def update_preferences_if_needed(
    resolved_votes: dict[str, dict[str, Any]],
    profile_path: Path,
    summary_md_path: Path,
    *,
    save_files: bool = True,
    max_offers: int = 40,
    model: str | None = None,
    errors: list[str] | None = None,
) -> tuple[dict[str, Any], bool, str]:
    """Met à jour la synthèse des préférences si de nouveaux votes sont apparus.

    Retourne `(profile_dict, updated_bool, telegram_html_message)`.
    Si aucun vote n'a changé depuis la dernière synthèse (ou si `GEMINI_API_KEY` est absent),
    n'effectue aucun appel API et renvoie `(existing_profile, False, "")`.
    """
    existing = load_preferences_profile(profile_path)
    fp = votes_fingerprint(resolved_votes)
    if not fp:
        return existing, False, ""
    if existing.get("votes_fingerprint") == fp:
        return existing, False, ""

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return existing, False, ""

    ordered = sorted(
        resolved_votes.values(),
        key=lambda v: v.get("at", ""),
        reverse=True,
    )[:max_offers]

    voted_payload: list[dict[str, Any]] = []
    by_uid: dict[str, dict[str, Any]] = {}
    for v in ordered:
        uid = str(v.get("uid") or "")
        if not uid:
            continue
        by_uid[uid] = v
        item: dict[str, Any] = {
            "uid": uid,
            "vote": v.get("vote"),
            "title": v.get("title", ""),
            "company": v.get("company", ""),
            "location": v.get("location", ""),
        }
        if v.get("reason") in DOWNVOTE_REASONS:
            item["reason_label"] = DOWNVOTE_REASONS[v["reason"]]
        for field in ("track", "primary_domain", "remote", "chance_pct", "summary_fr", "fit_reasons", "matched_keywords"):
            if v.get(field) is not None:
                item[field] = v[field]
        voted_payload.append(item)

    if not voted_payload:
        return existing, False, ""

    model_name = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    try:
        raw_result = _call_gemini_preferences(voted_payload, api_key=api_key, model=model_name)
    except (urllib.error.URLError, RuntimeError, ValueError, KeyError) as exc:
        reason = redact_secrets(str(exc))
        print(f"[WARN] Synthèse des préférences ignorée : {reason}")
        if errors is not None:
            errors.append(f"Synthèse des préférences IA indisponible ({reason[:140]}).")
        return existing, False, ""

    takeaways_by_uid: dict[str, str] = {}
    for entry in raw_result.get("per_offer") or []:
        if isinstance(entry, dict) and entry.get("uid"):
            takeaways_by_uid[str(entry["uid"])] = str(entry.get("takeaway_fr") or "").strip()[:220]

    per_offer_out: list[dict[str, Any]] = []
    for v in ordered:
        uid = str(v.get("uid") or "")
        if not uid:
            continue
        row: dict[str, Any] = {
            "uid": uid,
            "vote": v.get("vote"),
            "title": v.get("title", ""),
            "company": v.get("company", ""),
            "location": v.get("location", ""),
            "takeaway_fr": takeaways_by_uid.get(uid, ""),
        }
        if v.get("reason") in DOWNVOTE_REASONS:
            row["reason"] = v["reason"]
        per_offer_out.append(row)

    stats = vote_stats(resolved_votes)
    new_profile: dict[str, Any] = {
        "votes_fingerprint": fp,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "vote_counts": {"up": stats["up"], "down": stats["down"]},
        "likes_patterns": _clean_str_list(raw_result.get("likes_patterns"), limit=6),
        "dislikes_patterns": _clean_str_list(raw_result.get("dislikes_patterns"), limit=6),
        "scoring_rules": _clean_str_list(raw_result.get("scoring_rules"), limit=6),
        "per_offer": per_offer_out,
    }

    if save_files:
        save_preferences_profile(profile_path, new_profile)
        summary_md_path.parent.mkdir(parents=True, exist_ok=True)
        summary_md_path.write_text(render_preferences_markdown(new_profile, stats), encoding="utf-8")

    tg_msg = format_preferences_telegram_message(new_profile, stats)
    return new_profile, True, tg_msg
