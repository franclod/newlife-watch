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
) -> None:
    """Mémorise quelles offres se trouvent derrière les boutons d'un message envoyé."""
    now = _now_iso()
    chance_by_uid = chance_by_uid or {}
    keys: list[list[Any]] = []
    for number, offer in numbered_offers:
        key = vote_key(offer.uid)
        keys.append([number, key])
        index["offers"][key] = {
            "uid": offer.uid,
            "title": offer.title,
            "company": offer.company,
            "location": offer.location,
            "chance_pct": chance_by_uid.get(offer.uid),
            "sent_at": now,
        }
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
    """Fusionne un lot de votes venant de la Mini App (`{uid: "up" | "down" | "" | None}`).

    Enregistre les métadonnées minimales (uid, titre, entreprise, lieu, chance_pct) directement
    dans `state/votes.json` pour que les offres qui n'ont jamais été envoyées sur Telegram
    puissent quand même alimenter `docs/votes.json` et le prompt Gemini.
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
        for field in ("title", "company", "location", "chance_pct"):
            if job.get(field) is not None:
                entry[field] = job[field]
            elif prev.get(field) is not None:
                entry[field] = prev[field]

        if prev.get("vote") != val or prev.get("uid") != uid:
            changed += 1
        votes[key] = entry

    return changed


# ---------------------------------------------------------------- exploitation des votes

def resolve_votes(
    votes_store: dict[str, Any],
    index: dict[str, Any],
    jobs_by_uid: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """uid -> {vote, at, title, company, location, chance_pct} pour les votes rattachables à une offre."""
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
        out[str(uid)] = {**info, "vote": v.get("vote"), "at": v.get("at", "")}
    return out


def export_public_votes(path: Path, resolved: dict[str, dict[str, Any]]) -> None:
    """docs/votes.json pour le tableau de bord : uniquement uid -> 👍/👎.

    Pas d'horodatage dans ce fichier : il ne change (et n'est enregistré) que si un vote change.
    """
    payload = {
        "votes": {uid: v["vote"] for uid, v in sorted(resolved.items()) if v.get("vote") in (VOTE_UP, VOTE_DOWN)},
    }
    _save(path, payload)


def preferences_prompt_section(resolved: dict[str, dict[str, Any]], max_each: int = 12) -> str:
    """Bloc ajouté au prompt Gemini : les offres que le candidat a aimées ou rejetées."""
    ordered = sorted(resolved.values(), key=lambda v: v.get("at", ""), reverse=True)

    def fmt(v: dict[str, Any]) -> str:
        return f"- {v.get('title', '')} — {v.get('company', '')} ({v.get('location', '')})"

    ups = [fmt(v) for v in ordered if v.get("vote") == VOTE_UP][:max_each]
    downs = [fmt(v) for v in ordered if v.get("vote") == VOTE_DOWN][:max_each]
    if not ups and not downs:
        return ""
    lines = ["AVIS RÉELS DU CANDIDAT SUR DES OFFRES DÉJÀ REÇUES (à utiliser pour affiner keep et chance_pct) :"]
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
