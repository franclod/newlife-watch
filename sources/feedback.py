"""Avis 👍 / 👎 sur les offres envoyées dans Telegram.

Fonctionnement (sans serveur) :
- la veille quotidienne numérote les offres du récap et ajoute sous chaque message
  des boutons « 👍 n » / « 👎 n » ; elle note dans state/vote_index.json quelle offre
  se cache derrière chaque bouton ;
- un petit workflow (toutes les 15 min) relève les clics auprès de Telegram
  (getUpdates), les enregistre dans state/votes.json, coche le bouton choisi (✅)
  et publie docs/votes.json pour le tableau de bord ;
- la veille suivante transmet les offres aimées / rejetées à Gemini, qui affine sa note.

Deux fichiers distincts, chacun écrit par un seul workflow : jamais de conflit Git.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .http_client import fetch_json, redact_secrets
from .models import JobOffer

VOTE_UP = "up"
VOTE_DOWN = "down"
CALLBACK_PREFIX = "v"
MAX_INDEXED_OFFERS = 1500
MAX_INDEXED_MESSAGES = 400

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
    """Identifiant court et stable d'une offre (callback_data Telegram limité à 64 octets)."""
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
    return _load(path, {"last_update_id": 0, "votes": {}})


def save_votes(path: Path, data: dict[str, Any]) -> None:
    _save(path, data)


def load_index(path: Path) -> dict[str, Any]:
    return _load(path, {"offers": {}, "messages": {}})


def save_index(path: Path, data: dict[str, Any]) -> None:
    offers = sorted(data["offers"].items(), key=lambda kv: kv[1].get("sent_at", ""))[-MAX_INDEXED_OFFERS:]
    messages = sorted(data["messages"].items(), key=lambda kv: kv[1].get("sent_at", ""))[-MAX_INDEXED_MESSAGES:]
    _save(path, {"offers": dict(offers), "messages": dict(messages)})


# ---------------------------------------------------------------- clavier Telegram

def vote_keyboard(
    numbered: list[tuple[int, str]],
    votes: dict[str, Any] | None = None,
    app_url: str | None = None,
    per_row: int = 2,
) -> dict[str, Any]:
    """Boutons « 👍 n » / « 👎 n » (2 offres par ligne) ; le vote enregistré est coché ✅."""
    votes = votes or {}
    buttons: list[dict[str, str]] = []
    for number, key in numbered:
        current = (votes.get(key) or {}).get("vote")
        up_txt = f"✅👍 {number}" if current == VOTE_UP else f"👍 {number}"
        down_txt = f"✅👎 {number}" if current == VOTE_DOWN else f"👎 {number}"
        buttons.append({"text": up_txt, "callback_data": f"{CALLBACK_PREFIX}|{VOTE_UP}|{key}"})
        buttons.append({"text": down_txt, "callback_data": f"{CALLBACK_PREFIX}|{VOTE_DOWN}|{key}"})
    step = 2 * max(1, per_row)
    rows: list[list[dict[str, Any]]] = [buttons[i : i + step] for i in range(0, len(buttons), step)]
    if app_url:
        rows.append([{"text": "📱 Ouvrir NewLife (Récentes · Trier · Favoris)", "web_app": {"url": app_url}}])
    return {"inline_keyboard": rows}


def register_sent_message(
    index: dict[str, Any],
    message_id: int | str,
    numbered_offers: list[tuple[int, JobOffer]],
    chance_by_uid: dict[str, int] | None = None,
    app_url: str | None = None,
    llm_by_uid: dict[str, dict[str, Any]] | None = None,
) -> None:
    """Mémorise quelles offres se trouvent derrière les boutons d'un message envoyé."""
    now = _now_iso()
    chance_by_uid = chance_by_uid or {}
    llm_by_uid = llm_by_uid or {}
    keys: list[list[Any]] = []
    for number, offer in numbered_offers:
        key = vote_key(offer.uid)
        keys.append([number, key])
        ai = llm_by_uid.get(offer.uid) or {}
        entry: dict[str, Any] = {
            "uid": offer.uid,
            "title": offer.title,
            "company": offer.company,
            "location": offer.location,
            "chance_pct": chance_by_uid.get(offer.uid),
            "track": offer.track,
            "remote": bool(offer.remote),
            "sent_at": now,
        }
        if offer.matched_keywords:
            entry["matched_keywords"] = list(offer.matched_keywords)[:6]
        if ai.get("summary_fr"):
            entry["summary_fr"] = str(ai["summary_fr"])[:240]
        if ai.get("fit_reasons"):
            entry["fit_reasons"] = list(ai["fit_reasons"])[:4]
        if ai.get("domain_key"):
            entry["primary_domain"] = str(ai["domain_key"])
        index["offers"][key] = entry
    index["messages"][str(message_id)] = {"keys": keys, "app_url": app_url or "", "sent_at": now}


# ---------------------------------------------------------------- relève des clics

TelegramCall = Callable[[str, dict[str, Any]], Any]


def make_telegram_call(token: str) -> TelegramCall:
    def call(method: str, payload: dict[str, Any]) -> Any:
        return fetch_json(
            f"https://api.telegram.org/bot{token}/{method}",
            method="POST",
            json_body=payload,
            timeout=20,
            max_retries=2,
        )
    return call


def parse_callback(data: str) -> tuple[str, str] | None:
    parts = (data or "").split("|")
    if len(parts) == 3 and parts[0] == CALLBACK_PREFIX and parts[1] in (VOTE_UP, VOTE_DOWN) and parts[2]:
        return parts[1], parts[2]
    return None


def collect_votes(
    votes_store: dict[str, Any],
    index: dict[str, Any],
    chat_id: str,
    call: TelegramCall,
) -> tuple[int, list[str]]:
    """Relève les clics en attente chez Telegram et met à jour `votes_store`.

    Retourne (nombre de votes modifiés, problèmes rencontrés).
    Recliquer sur le même pouce annule le vote ; cliquer sur l'autre le remplace.
    """
    problems: list[str] = []
    try:
        resp = call(
            "getUpdates",
            {
                "offset": int(votes_store.get("last_update_id", 0)) + 1,
                "timeout": 0,
                "allowed_updates": ["callback_query"],
            },
        )
    except urllib.error.HTTPError as exc:
        if exc.code == 409:
            problems.append(
                "Telegram refuse la relève des votes : un webhook est configuré sur le bot "
                "(le supprimer avec deleteWebhook)."
            )
        else:
            problems.append(f"Relève des votes impossible : HTTP {exc.code} {redact_secrets(str(exc.reason))[:150]}")
        return 0, problems
    except (RuntimeError, ValueError) as exc:
        problems.append(f"Relève des votes impossible : {redact_secrets(str(exc))[:150]}")
        return 0, problems

    updates = (resp or {}).get("result") or []
    changed = 0
    touched_messages: set[str] = set()
    votes = votes_store.setdefault("votes", {})

    for upd in updates:
        votes_store["last_update_id"] = max(int(votes_store.get("last_update_id", 0)), int(upd.get("update_id", 0)))
        cq = upd.get("callback_query") or {}
        msg = cq.get("message") or {}
        if str((msg.get("chat") or {}).get("id", "")) != str(chat_id):
            continue  # clic venu d'une autre conversation : ignoré
        parsed = parse_callback(cq.get("data", ""))
        if not parsed:
            continue
        vote, key = parsed
        previous = (votes.get(key) or {}).get("vote")
        if previous == vote:
            votes.pop(key, None)
            feedback_txt = "Avis retiré"
        else:
            votes[key] = {"vote": vote, "at": _now_iso()}
            feedback_txt = "👍 Noté, merci !" if vote == VOTE_UP else "👎 Noté, merci !"
        changed += 1
        if msg.get("message_id") is not None:
            touched_messages.add(str(msg["message_id"]))
        try:
            call("answerCallbackQuery", {"callback_query_id": cq.get("id"), "text": feedback_txt})
        except Exception:
            pass  # clic trop ancien pour une réponse instantanée : sans gravité

    for mid in touched_messages:
        info = (index.get("messages") or {}).get(mid)
        if not info:
            continue
        numbered = [(int(n), str(k)) for n, k in info.get("keys", [])]
        try:
            call(
                "editMessageReplyMarkup",
                {
                    "chat_id": chat_id,
                    "message_id": int(mid),
                    "reply_markup": vote_keyboard(numbered, votes, app_url=info.get("app_url") or None),
                },
            )
        except Exception:
            pass  # message trop ancien ou inchangé : le vote reste enregistré

    return changed, problems


# ---------------------------------------------------------------- avis depuis la Mini App

def apply_app_votes(
    votes_store: dict[str, Any],
    app_votes: dict[str, Any],
    jobs_by_uid: dict[str, dict[str, Any]] | None = None,
) -> int:
    """Fusionne un lot de votes venant de la Mini App.

    Formats acceptés par entrée :
    - `{uid: "up" | "down" | "" | None}` (format historique)
    - `{uid: {"vote": "down", "reason": "domain" | "location" | "level" | "company"}}`

    Enregistre les métadonnées utiles (titre, entreprise, lieu, domaine, résumé, raisons IA)
    directement dans `state/votes.json` pour que les offres qui n'ont jamais été envoyées sur
    Telegram puissent quand même alimenter `docs/votes.json` et l'affinage Gemini.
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


# ---------------------------------------------------------------- exploitation des votes

def resolve_votes(
    votes_store: dict[str, Any],
    index: dict[str, Any],
    jobs_by_uid: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """uid -> métadonnées enrichies + vote + motif éventuel pour les votes rattachables à une offre."""
    out: dict[str, dict[str, Any]] = {}
    offers = index.get("offers") or {}
    jobs_map = jobs_by_uid or {}
    for key, v in (votes_store.get("votes") or {}).items():
        if not isinstance(v, dict):
            continue
        indexed = offers.get(key) or {}
        uid = v.get("uid") or indexed.get("uid")
        if not uid:
            continue
        job = jobs_map.get(uid) or {}
        info: dict[str, Any] = {
            "uid": uid,
            "title": v.get("title") or indexed.get("title") or job.get("title") or "",
            "company": v.get("company") or indexed.get("company") or job.get("company") or "",
            "location": v.get("location") or indexed.get("location") or job.get("location") or "",
            "chance_pct": (
                v.get("chance_pct")
                if v.get("chance_pct") is not None
                else (
                    indexed.get("chance_pct")
                    if indexed.get("chance_pct") is not None
                    else job.get("chance_pct")
                )
            ),
        }
        for field in ("track", "primary_domain", "remote", "summary_fr", "fit_reasons", "matched_keywords"):
            val = v.get(field)
            if val is None:
                val = indexed.get(field)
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
    """docs/votes.json pour le tableau de bord : uid -> 👍/👎 (+ motifs éventuels sur 👎).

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
