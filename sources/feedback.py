"""Avis 👍 / 👎 sur les offres depuis la Web App NewLife.

Fonctionnement (sans dépendance externe) :
- les votes transmis par la Web App sont enregistrés dans `state/votes.json` et exportés
  dans `docs/votes.json` ;
- la veille quotidienne transmet les offres aimées / rejetées à Gemini, qui affine ses notes.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VOTE_UP = "up"
VOTE_DOWN = "down"

DOWNVOTE_REASONS: dict[str, str] = {
    "domain": "Domaine / métier",
    "location": "Lieu / zone",
    "level": "Niveau demandé",
    "company": "Entreprise / contexte",
}

_RICH_OFFER_FIELDS = (
    "title",
    "company",
    "location",
    "chance_pct",
    "track",
    "primary_domain",
    "remote",
    "summary_fr",
    "fit_reasons",
    "matched_keywords",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def vote_key(uid: str) -> str:
    """Identifiant court et stable d'une offre."""
    return hashlib.sha1(uid.encode("utf-8")).hexdigest()[:12]


def _load(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            merged = dict(default)
            merged.update(data)
            return merged
    except (OSError, ValueError):
        pass
    return json.loads(json.dumps(default))


def _save(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_votes(path: Path) -> dict[str, Any]:
    return _load(path, {"votes": {}})


def save_votes(path: Path, data: dict[str, Any]) -> None:
    _save(path, {"votes": data.get("votes") or {}})


def apply_app_votes(
    votes_store: dict[str, Any],
    app_votes: dict[str, Any],
    jobs_by_uid: dict[str, dict[str, Any]] | None = None,
) -> int:
    """Fusionne un lot de votes venant de la Web App.

    Formats acceptés par entrée :
    - `{uid: "up" | "down" | "" | None}`
    - `{uid: {"vote": "down", "reason": "domain" | "location" | "level" | "company"}}`

    Enregistre les métadonnées utiles (titre, entreprise, lieu, domaine, résumé, raisons IA)
    directement dans `state/votes.json` pour alimenter `docs/votes.json` et l'affinage Gemini.
    """
    if not isinstance(app_votes, dict):
        return 0
    jobs_map = jobs_by_uid or {}
    votes = votes_store.setdefault("votes", {})
    now = _now_iso()
    changed = 0

    for raw_uid, raw_val in app_votes.items():
        uid = str(raw_uid or "").strip()
        if not uid:
            continue
        key = vote_key(uid)
        reason = ""
        if isinstance(raw_val, dict):
            raw_vote = raw_val.get("vote")
            val = "" if raw_vote is None else str(raw_vote).strip().lower()
            raw_reason = str(raw_val.get("reason") or "").strip().lower()
            if raw_reason in DOWNVOTE_REASONS:
                reason = raw_reason
        else:
            val = "" if raw_val is None else str(raw_val).strip().lower()

        if val in ("", "clear", "none", "null"):
            if key in votes:
                votes.pop(key, None)
                changed += 1
            continue
        if val not in (VOTE_UP, VOTE_DOWN):
            continue

        prev = votes.get(key) or {}
        job = jobs_map.get(uid) or {}
        entry: dict[str, Any] = {
            "vote": val,
            "at": now,
            "uid": uid,
            "source": "app",
        }
        if val == VOTE_DOWN and reason:
            entry["reason"] = reason
        for field in _RICH_OFFER_FIELDS:
            if job.get(field) is not None:
                entry[field] = job[field]
            elif prev.get(field) is not None:
                entry[field] = prev[field]

        prev_reason = prev.get("reason") or ""
        new_reason = entry.get("reason") or ""
        if prev.get("vote") != val or prev.get("uid") != uid or prev_reason != new_reason:
            changed += 1
        votes[key] = entry

    return changed


def resolve_votes(
    votes_store: dict[str, Any],
    jobs_by_uid: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """uid -> métadonnées enrichies + vote + motif éventuel pour les votes rattachables à une offre."""
    out: dict[str, dict[str, Any]] = {}
    jobs_map = jobs_by_uid or {}
    for _key, v in (votes_store.get("votes") or {}).items():
        if not isinstance(v, dict):
            continue
        uid = v.get("uid")
        if not uid:
            continue
        job = jobs_map.get(uid) or {}
        info: dict[str, Any] = {
            "uid": uid,
            "title": v.get("title") or job.get("title") or "",
            "company": v.get("company") or job.get("company") or "",
            "location": v.get("location") or job.get("location") or "",
            "chance_pct": (
                v.get("chance_pct")
                if v.get("chance_pct") is not None
                else job.get("chance_pct")
            ),
        }
        for field in ("track", "primary_domain", "remote", "summary_fr", "fit_reasons", "matched_keywords"):
            val = v.get(field)
            if val is None:
                val = job.get(field)
            if val is not None:
                info[field] = val

        record: dict[str, Any] = {**info, "vote": v.get("vote"), "at": v.get("at", "")}
        reason = str(v.get("reason") or "").strip().lower()
        if v.get("vote") == VOTE_DOWN and reason in DOWNVOTE_REASONS:
            record["reason"] = reason
        out[str(uid)] = record
    return out


def votes_fingerprint(resolved: dict[str, dict[str, Any]]) -> str:
    """Empreinte stable de l'ensemble (uid, vote, motif) pour savoir si des avis ont changé."""
    items = [
        (uid, str(v.get("vote") or ""), str(v.get("reason") or ""))
        for uid, v in sorted(resolved.items())
        if v.get("vote") in (VOTE_UP, VOTE_DOWN)
    ]
    if not items:
        return ""
    raw = json.dumps(items, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def export_public_votes(path: Path, resolved: dict[str, dict[str, Any]]) -> None:
    """docs/votes.json pour la Web App : uid -> 👍/👎 (+ motifs éventuels sur 👎).

    Pas d'horodatage dans ce fichier : il ne change (et n'est enregistré) que si un vote change.
    """
    payload: dict[str, Any] = {
        "votes": {uid: v["vote"] for uid, v in sorted(resolved.items()) if v.get("vote") in (VOTE_UP, VOTE_DOWN)},
    }
    reasons = {
        uid: v["reason"]
        for uid, v in sorted(resolved.items())
        if v.get("vote") == VOTE_DOWN and v.get("reason") in DOWNVOTE_REASONS
    }
    if reasons:
        payload["reasons"] = reasons
    _save(path, payload)


def preferences_prompt_section(
    resolved: dict[str, dict[str, Any]],
    max_each: int = 12,
    preferences_profile: dict[str, Any] | None = None,
) -> str:
    """Bloc ajouté au prompt Gemini : synthèse des préférences + offres aimées/rejetées."""
    ordered = sorted(resolved.values(), key=lambda v: v.get("at", ""), reverse=True)

    def fmt(v: dict[str, Any]) -> str:
        base = f"- {v.get('title', '')} — {v.get('company', '')} ({v.get('location', '')})"
        reason = v.get("reason")
        if reason in DOWNVOTE_REASONS:
            base += f" [motif : {DOWNVOTE_REASONS[reason]}]"
        return base

    ups = [fmt(v) for v in ordered if v.get("vote") == VOTE_UP][:max_each]
    downs = [fmt(v) for v in ordered if v.get("vote") == VOTE_DOWN][:max_each]

    profile = preferences_profile if isinstance(preferences_profile, dict) else {}
    rules = [str(r).strip() for r in (profile.get("scoring_rules") or []) if str(r).strip()]
    likes_pat = [str(r).strip() for r in (profile.get("likes_patterns") or []) if str(r).strip()]
    dislikes_pat = [str(r).strip() for r in (profile.get("dislikes_patterns") or []) if str(r).strip()]

    if not ups and not downs and not rules and not likes_pat and not dislikes_pat:
        return ""

    lines = ["AVIS RÉELS DU CANDIDAT SUR DES OFFRES DÉJÀ REÇUES (à utiliser pour affiner keep et chance_pct) :"]
    if rules:
        lines.append("Règles synthétisées à partir de ses votes :")
        lines.extend(f"- {r}" for r in rules[:8])
    elif likes_pat or dislikes_pat:
        if likes_pat:
            lines.append("Tendances appréciées :")
            lines.extend(f"- {r}" for r in likes_pat[:5])
        if dislikes_pat:
            lines.append("Tendances rejetées :")
            lines.extend(f"- {r}" for r in dislikes_pat[:5])
    if ups:
        lines.append("Offres qu'il a aimées 👍 :")
        lines.extend(ups)
    if downs:
        lines.append("Offres qu'il a rejetées 👎 (baisser la note des offres similaires) :")
        lines.extend(downs)
    return "\n".join(lines)


def vote_stats(resolved: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compare les votes à la note prédite : l'IA donne-t-elle de meilleures notes aux 👍 ?"""
    def avg(vals: list[int]) -> float | None:
        return round(sum(vals) / len(vals), 1) if vals else None

    ups = [int(v["chance_pct"]) for v in resolved.values() if v.get("vote") == VOTE_UP and v.get("chance_pct") is not None]
    downs = [int(v["chance_pct"]) for v in resolved.values() if v.get("vote") == VOTE_DOWN and v.get("chance_pct") is not None]
    return {
        "up": sum(1 for v in resolved.values() if v.get("vote") == VOTE_UP),
        "down": sum(1 for v in resolved.values() if v.get("vote") == VOTE_DOWN),
        "avg_chance_up": avg(ups),
        "avg_chance_down": avg(downs),
    }
