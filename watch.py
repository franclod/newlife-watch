#!/usr/bin/env python3
"""
Job Watch Bot — Veille automatique multi-sources avec alertes Telegram.

Pistes suivies :
  1. 🌍 V.I.E Business France (priorité Hors Europe & Îles, hors ESN)
  2. 🏝️ Îles françaises & ZNI (La Réunion, Antilles, Corse, Polynésie, NC, Maurice)
  3. 🇪🇺 Institutions & agences européennes / recherche (CERN, ESA, EASA, EPSO AD5/CAST)
  4. 🚀 Startups & scale-ups tech (contrôle-commande, électronique de puissance, robotique, énergie)

Zéro dépendance externe (Python 3 standard library uniquement).
Conçu pour tourner gratuitement sur GitHub Actions sans PC allumé.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from concurrent.futures import ThreadPoolExecutor

from notifier_telegram import (
    DEFAULT_DOMAIN_ORDER,
    DEFAULT_ZONE_ORDER,
    classify_domains,
    classify_zone,
    notify_offers,
    send_telegram_message,
)
from sources.eu_institutions import fetch_eu_institution_offers
from sources.islands_zni import fetch_island_offers
from sources.feedback import (
    apply_app_votes,
    collect_votes,
    export_public_votes,
    load_index,
    load_votes,
    make_telegram_call,
    preferences_prompt_section,
    resolve_votes,
    save_index,
    save_votes,
    vote_stats,
)
from sources.llm_analyzer import analyze_offers_with_llm
from sources.matcher import US_ITAR_OR_DEFENSE_COMPANIES, compute_compatibility
from sources.models import JobOffer, strip_accents
from sources.preferences_analyzer import (
    load_preferences_profile,
    update_preferences_if_needed,
)
from sources.scorer import ProfileScorer
from sources.startups_tech import fetch_startup_offers
from sources.vie_businessfrance import fetch_vie_offers


def export_markdown_by_zone(
    offers: list[JobOffer],
    path: Path,
    zone_order: list[str] | None = None,
) -> None:
    """Export all matching offers grouped by geographic zone with domain tags to Markdown."""
    by_zone: dict[str, list[JobOffer]] = defaultdict(list)
    for o in offers:
        by_zone[classify_zone(o)].append(o)

    order = list(zone_order or DEFAULT_ZONE_ORDER)
    for z in by_zone:
        if z not in order:
            order.append(z)

    now = datetime.now().strftime("%d/%m/%Y à %H:%M")
    lines = [
        f"# Toutes les offres publiées (hors Senior) — triées par zone ({now})",
        "",
        f"- **Total d'offres actives retenues** : **{len(offers)}**",
        "- **Répartition par zone** : "
        + " · ".join(f"{z} ({len(by_zone[z])})" for z in order if by_zone.get(z)),
        "",
    ]

    for zone in order:
        zone_offers = by_zone.get(zone)
        if not zone_offers:
            continue
        zone_offers.sort(key=lambda o: (-o.score, strip_accents(o.location)))
        lines.append(f"## {zone} — {len(zone_offers)} offre(s)")
        lines.append("")
        lines.append("| Score | Domaine | Poste | Entreprise | Lieu | Contrat / Indemnité | Télétravail | Lien |")
        lines.append("|---:|---|---|---|---|---|---|---|")
        for o in zone_offers:
            dom, _, _ = classify_domains(o)
            comp = o.company + (f" ({o.company_tag})" if o.company_tag else "")
            meta = " · ".join(x for x in (o.duration_or_contract, o.compensation) if x) or "—"
            rem = "🏠 Oui" if o.remote else "—"
            warn = f" ⚠️ {', '.join(o.warnings)}" if o.warnings else ""
            title_clean = o.title.replace("|", "/")
            comp_clean = comp.replace("|", "/")
            loc_clean = o.location.replace("|", "/")
            lines.append(
                f"| **{o.score}** | {dom} | {title_clean}{warn} | {comp_clean} | "
                f"{loc_clean} | {meta} | {rem} | [Voir]({o.url}) |"
            )
        lines.append("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def export_web_app_json(
    offers: list[JobOffer],
    seen: dict[str, str],
    path: Path,
    llm_results: dict[str, dict[str, Any]] | None = None,
) -> None:
    """Write structured JSON feed (schema v2) for the multi-tab NewLife Mini App."""
    now_iso = datetime.now(timezone.utc).isoformat()
    llm_map = llm_results or {}
    payload_jobs = []
    by_track: dict[str, int] = defaultdict(int)
    by_zone: dict[str, int] = defaultdict(int)
    top_match_70 = 0
    ai_verified_count = 0

    for o in sorted(offers, key=lambda x: (-x.score, strip_accents(x.location))):
        primary_dom, hashtags, dom_keys = classify_domains(o)
        zone = classify_zone(o)
        chance_pct, fit_reasons = compute_compatibility(o, zone, dom_keys)

        ai = llm_map.get(o.uid)
        summary_fr = ""
        ai_verified = False
        if ai:
            if not ai.get("keep", True):
                continue
            chance_pct = int(ai.get("chance_pct", chance_pct))
            if ai.get("fit_reasons"):
                fit_reasons = list(ai["fit_reasons"])
            if ai.get("domain_key"):
                dom_keys = set(dom_keys) | {str(ai["domain_key"])}
            summary_fr = str(ai.get("summary_fr") or "")
            ai_verified = True
            ai_verified_count += 1

        by_track[o.track] += 1
        by_zone[zone] += 1
        if chance_pct >= 70:
            top_match_70 += 1
        payload_jobs.append({
            "uid": o.uid,
            "track": o.track,
            "track_label": o.track_label,
            "source": o.source,
            "title": o.title,
            "company": o.company,
            "company_tag": o.company_tag,
            "location": o.location,
            "zone": zone,
            "primary_domain": primary_dom,
            "domain_keys": sorted(dom_keys),
            "hashtags": hashtags,
            "url": o.url,
            "score": o.score,
            "chance_pct": chance_pct,
            "fit_reasons": fit_reasons,
            "summary_fr": summary_fr,
            "ai_verified": ai_verified,
            "compensation": o.compensation,
            "remote": o.remote,
            "duration_or_contract": o.duration_or_contract,
            "matched_keywords": o.matched_keywords,
            "warnings": o.warnings,
            "desc_chars": len(o.description),
            "first_seen": seen.get(o.uid, now_iso),
        })
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 2,
        "generated_at": now_iso,
        "count": len(payload_jobs),
        "stats": {
            "by_track": dict(sorted(by_track.items())),
            "by_zone": dict(sorted(by_zone.items())),
            "top_match_70_plus": top_match_70,
            "ai_verified": ai_verified_count,
        },
        "jobs": payload_jobs,
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def select_balanced_top(offers: list[JobOffer], max_alerts: int) -> list[JobOffer]:
    """Select top offers balanced across tracks so one prolific board never drowns others."""
    if len(offers) <= max_alerts:
        return sorted(offers, key=lambda o: o.score, reverse=True)

    by_track: dict[str, list[JobOffer]] = defaultdict(list)
    for o in offers:
        by_track[o.track].append(o)
    for lst in by_track.values():
        lst.sort(key=lambda o: o.score, reverse=True)

    # Also limit max 2 offers per company in a single digest to avoid spam
    selected: list[JobOffer] = []
    company_counts: dict[str, int] = defaultdict(int)
    track_order = ["vie", "islands", "eu", "startups"]

    while len(selected) < max_alerts:
        progressed = False
        for tr in track_order:
            lst = by_track.get(tr) or []
            while lst and company_counts[lst[0].company.lower()] >= 2:
                lst.pop(0)
            if lst:
                chosen = lst.pop(0)
                selected.append(chosen)
                company_counts[chosen.company.lower()] += 1
                progressed = True
                if len(selected) >= max_alerts:
                    break
        if not progressed:
            break

    return selected


def load_seen(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def save_seen(path: Path, seen: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Keep state compact (sorted keys, capped to last 5000 entries if ever huge)
    items = sorted(seen.items(), key=lambda kv: kv[1], reverse=True)[:5000]
    path.write_text(json.dumps(dict(sorted(items)), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def previous_track_counts(path: Path) -> dict[str, int]:
    """Nombre d'offres par piste lors du passage précédent (lu dans docs/jobs.json)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(k): int(v) for k, v in (data.get("stats", {}).get("by_track") or {}).items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def build_problem_report(problems: list[str], today_str: str) -> str:
    """Message Telegram (HTML) listant les problèmes rencontrés pendant la veille."""
    import html as _html

    from sources.http_client import redact_secrets

    lines = [f"⚠️ <b>Veille du {today_str} : {len(problems)} problème(s) détecté(s)</b>"]
    for pb in problems[:8]:
        lines.append(f"• {_html.escape(redact_secrets(pb)[:300])}")
    if len(problems) > 8:
        lines.append(f"• … et {len(problems) - 8} autre(s), voir le journal GitHub Actions.")
    lines.append("<i>La veille a continué avec les autres sources.</i>")
    return "\n".join(lines)


def _load_jobs_index(path: Path) -> dict[str, dict[str, Any]]:
    """Indexe docs/jobs.json par uid pour enrichir les votes venant de la Mini App."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            str(j["uid"]): j
            for j in (data.get("jobs") or [])
            if isinstance(j, dict) and j.get("uid")
        }
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def run_vote_collection(base_dir: Path) -> int:
    """Mode --collect-votes : relève les clics 👍 / 👎 (Telegram + Mini App) et met à jour les fichiers de votes."""
    import os

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    app_votes_raw = os.environ.get("APP_VOTES_JSON", "").strip()

    if not token and not chat_id and not app_votes_raw:
        print("[WARN] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID absents : relève des votes ignorée.")
        return 0

    votes_path = base_dir / "state" / "votes.json"
    store = load_votes(votes_path)
    index = load_index(base_dir / "state" / "vote_index.json")
    jobs_by_uid = _load_jobs_index(base_dir / "docs" / "jobs.json")

    changed_tg = 0
    if token and chat_id:
        changed_tg, problems = collect_votes(store, index, chat_id, make_telegram_call(token))
        for pb in problems:
            print(f"[WARN] {pb}", file=sys.stderr)
    elif not app_votes_raw:
        print("[WARN] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID absents : relève Telegram ignorée.")
        return 0

    changed_app = 0
    if app_votes_raw:
        try:
            parsed_app_votes = json.loads(app_votes_raw)
        except ValueError as exc:
            print(f"[WARN] APP_VOTES_JSON invalide : {exc}", file=sys.stderr)
        else:
            changed_app = apply_app_votes(store, parsed_app_votes, jobs_by_uid=jobs_by_uid)

    save_votes(votes_path, store)
    resolved = resolve_votes(store, index, jobs_by_uid=jobs_by_uid)
    export_public_votes(base_dir / "docs" / "votes.json", resolved)
    print(
        f"Votes relevés : {changed_tg} Telegram + {changed_app} Mini App. "
        f"Bilan : {vote_stats(resolved)}"
    )
    return 0


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Veille emploi multi-sources + bot Telegram.")
    parser.add_argument("--config", type=Path, default=base_dir / "config.json")
    parser.add_argument("--state", type=Path, default=base_dir / "state" / "seen_jobs.json")
    parser.add_argument("--dry-run", action="store_true", help="Affiche les messages sans envoyer sur Telegram.")
    parser.add_argument("--no-telegram", action="store_true", help="Désactive complètement les envois Telegram (mode Web App uniquement).")
    parser.add_argument("--no-save-state", action="store_true", help="Ne met pas à jour state/seen_jobs.json.")
    parser.add_argument("--include-seen", action="store_true", help="Inclure aussi les offres déjà vues.")
    parser.add_argument("--export-md", type=Path, default=None, help="Exporter toutes les offres triées par zone en Markdown.")
    parser.add_argument("--max-alerts", type=int, default=None, help="Nombre max d'offres par envoi.")
    parser.add_argument(
        "--group-by",
        choices=["zone", "domain"],
        default=None,
        help="Regrouper les offres Telegram par zone géographique (zone) ou par domaine technique (domain).",
    )
    parser.add_argument(
        "--domain",
        choices=["all", "auto_simulink", "power", "embedded", "modeling", "robotics", "energy", "plc_islands", "eu"],
        default="all",
        help="Filtrer sur un domaine technique précis.",
    )
    parser.add_argument(
        "--tracks",
        nargs="+",
        choices=["vie", "islands", "eu", "startups"],
        default=None,
        help="Limiter l'exécution à une ou plusieurs pistes.",
    )
    parser.add_argument(
        "--always-notify",
        action="store_true",
        help="Envoie un message même si 0 nouvelle offre est trouvée.",
    )
    parser.add_argument(
        "--collect-votes",
        action="store_true",
        help="Relève seulement les clics 👍 / 👎 sur Telegram (workflow toutes les 15 min).",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Désactive l'étage d'analyse sémantique Gemini même si GEMINI_API_KEY est présent.",
    )
    args = parser.parse_args()
    if args.collect_votes:
        return run_vote_collection(base_dir)

    config: dict[str, Any] = json.loads(args.config.read_text(encoding="utf-8"))
    bot_cfg = config.get("bot", {})
    tracks_enabled = dict(bot_cfg.get("tracks_enabled", {}))
    if args.tracks:
        tracks_enabled = {t: (t in args.tracks) for t in ("vie", "islands", "eu", "startups")}

    max_alerts = args.max_alerts or int(bot_cfg.get("max_alerts_per_run", 12))
    group_by = args.group_by or str(bot_cfg.get("group_by", "zone"))
    zone_order = bot_cfg.get("zone_order")
    domain_order = bot_cfg.get("domain_order", DEFAULT_DOMAIN_ORDER)
    scorer = ProfileScorer(config["scoring"])

    seen = load_seen(args.state)

    # Avis 👍 / 👎 déjà donnés : transmis à Gemini pour affiner les prochaines notes
    votes_enabled = bool(bot_cfg.get("votes_enabled", True))
    vote_index_path = base_dir / "state" / "vote_index.json"
    vote_index = load_index(vote_index_path) if votes_enabled else None
    resolved_votes = resolve_votes(
        load_votes(base_dir / "state" / "votes.json"),
        vote_index or {},
        jobs_by_uid=_load_jobs_index(base_dir / "docs" / "jobs.json"),
    )
    if resolved_votes:
        print(f"[Votes] {vote_stats(resolved_votes)}")
    is_first_run = len(seen) == 0

    connectors = [
        ("vie", "V.I.E Business France (Étranger)", fetch_vie_offers),
        ("islands", "DOM-TOM & Corse (Îles & ZNI)", fetch_island_offers),
        ("eu", "Institutions & Recherche UE", fetch_eu_institution_offers),
        ("startups", "France (Métropole)", fetch_startup_offers),
    ]

    all_offers: list[JobOffer] = []
    errors: list[str] = []

    active_connectors = [
        (key, label, fn) for key, label, fn in connectors if tracks_enabled.get(key, True)
    ]

    jobs_json_path = base_dir / "docs" / "jobs.json"
    prev_counts = previous_track_counts(jobs_json_path)
    min_prev_for_alert = int(bot_cfg.get("silent_source_alert_min_previous", 5))

    with ThreadPoolExecutor(max_workers=max(1, len(active_connectors))) as pool:
        futures = [
            (key, label, pool.submit(fn, config, scorer))
            for key, label, fn in active_connectors
        ]
        for key, label, fut in futures:
            try:
                found = fut.result()
                print(f"[OK] {label}: {len(found)} offres pertinentes trouvées.")
                all_offers.extend(found)
                # Panne silencieuse : une source qui ramenait des offres n'en ramène plus aucune
                if not found and prev_counts.get(key, 0) >= min_prev_for_alert:
                    errors.append(
                        f"{label} : 0 offre aujourd'hui contre {prev_counts[key]} au dernier passage "
                        "(site modifié ou bloqué ?)"
                    )
            except Exception as exc:
                msg = f"{label}: {exc}"
                print(f"[WARN] Erreur source {msg}", file=sys.stderr)
                errors.append(msg)

    # Deduplicate by uid and optionally filter by technical domain
    unique_by_uid: dict[str, JobOffer] = {}
    for o in all_offers:
        if o.uid not in unique_by_uid or o.score > unique_by_uid[o.uid].score:
            unique_by_uid[o.uid] = o

    # Synthèse automatique des préférences (uniquement si de nouveaux votes 👍/👎 sont apparus)
    prefs_profile_path = base_dir / "state" / "preferences_profile.json"
    prefs_summary_path = base_dir / "state" / "preferences_summary.md"
    prefs_profile: dict[str, Any] = {}
    prefs_updated = False
    prefs_tg_msg = ""
    if not args.no_llm and resolved_votes:
        prefs_profile, prefs_updated, prefs_tg_msg = update_preferences_if_needed(
            resolved_votes,
            prefs_profile_path,
            prefs_summary_path,
            save_files=not args.no_save_state,
            errors=errors,
        )
        if prefs_updated:
            print(f"[AI] Synthèse des préférences mise à jour : {prefs_summary_path}")
    else:
        prefs_profile = load_preferences_profile(prefs_profile_path)

    # Optional Stage-2 semantic AI evaluation (uses state/llm_cache.json; activates when GEMINI_API_KEY is set)
    llm_results: dict[str, dict[str, Any]] = {}
    if not args.no_llm:
        llm_results, cache_hits, newly_ai = analyze_offers_with_llm(
            list(unique_by_uid.values()),
            base_dir / "state" / "llm_cache.json",
            errors=errors,
            extra_context=preferences_prompt_section(resolved_votes, preferences_profile=prefs_profile),
        )
        if cache_hits or newly_ai:
            print(f"[AI] Analyse sémantique : {newly_ai} nouvelles analysées, {cache_hits} en cache.")

    # Filter out offers explicitly rejected by semantic AI (keep=False)
    filtered_offers = [
        o for o in unique_by_uid.values()
        if llm_results.get(o.uid, {}).get("keep", True)
    ]
    if args.domain and args.domain != "all":
        filtered_offers = [
            o for o in filtered_offers if args.domain in classify_domains(o)[2]
        ]

    if args.export_md:
        export_markdown_by_zone(filtered_offers, args.export_md, zone_order=zone_order)
        print(f"Rapport Markdown généré : {args.export_md}")

    new_offers = (
        filtered_offers
        if args.include_seen
        else [o for o in filtered_offers if o.uid not in seen]
    )
    print(f"Total uniques : {len(unique_by_uid)} | Filtrées : {len(filtered_offers)} | À traiter : {len(new_offers)}")

    if not args.no_save_state:
        now_iso_pre = datetime.now(timezone.utc).isoformat()
        for uid in unique_by_uid:
            seen.setdefault(uid, now_iso_pre)
        export_web_app_json(
            list(unique_by_uid.values()),
            seen,
            jobs_json_path,
            llm_results=llm_results,
        )
        print(f"Flux Web App mis à jour : {base_dir / 'docs' / 'jobs.json'}")

    to_send = select_balanced_top(new_offers, max_alerts=max_alerts)
    today_str = datetime.now().strftime("%d/%m/%Y")
    sort_label = "domaine technique" if group_by == "domain" else "zone géographique"
    app_url = str(bot_cfg.get("app_url") or "").strip() or None

    if to_send:
        if is_first_run or args.include_seen:
            dom_note = f" · filtre : #{args.domain}" if args.domain != "all" else ""
            header = (
                f"📋 <b>Sélection mise à jour ({today_str} · hors Senior{dom_note})</b>\n"
                f"Triées par <b>{sort_label}</b> ({len(to_send)} sur {len(new_offers)} offres actives).\n"
                f"💡 <i>Clique sur un #hashtag ou ouvre le tableau de bord multi-onglets ci-dessous !</i>"
            )
        else:
            extra = (
                f" (top {len(to_send)} sur {len(new_offers)})"
                if len(new_offers) > len(to_send)
                else ""
            )
            header = f"🔔 <b>{len(new_offers)} nouvelle(s) offre(s) — {today_str}</b>{extra}"

        chance_by_uid: dict[str, int] = {}
        for o in to_send:
            ai = llm_results.get(o.uid) or {}
            if ai.get("chance_pct") is not None:
                chance_by_uid[o.uid] = int(ai["chance_pct"])
            else:
                chance_by_uid[o.uid] = compute_compatibility(o, classify_zone(o), classify_domains(o)[2])[0]
        if args.no_telegram:
            print(f"Mode --no-telegram actif : {len(to_send)} offre(s) publiée(s) uniquement sur la Web App.")
        else:
            sent_msgs = notify_offers(
                to_send,
                header=header,
                dry_run=args.dry_run,
                group_by=group_by,
                zone_order=zone_order,
                domain_order=domain_order,
                app_url=app_url,
                vote_index=vote_index,
                chance_by_uid=chance_by_uid,
                llm_by_uid=llm_results,
            )
            print(f"Messages Telegram préparés/envoyés : {sent_msgs}")
            if vote_index is not None and not args.dry_run and not args.no_save_state:
                save_index(vote_index_path, vote_index)
    else:
        print("Aucune nouvelle offre à notifier.")
        if (args.always_notify or bot_cfg.get("notify_when_empty", False)) and not args.dry_run and not args.no_telegram:
            import os
            token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
            chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
            if token and chat_id:
                send_telegram_message(
                    token,
                    chat_id,
                    f"✅ <b>Veille du {today_str}</b> : RAS aujourd'hui ({len(unique_by_uid)} offres actives surveillées).",
                    app_url=app_url,
                )

    if prefs_updated and prefs_tg_msg and not args.no_telegram:
        if args.dry_run:
            print("\n--- Aperçu synthèse préférences Telegram ---\n" + prefs_tg_msg)
        else:
            import os
            token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
            chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
            if token and chat_id:
                try:
                    send_telegram_message(token, chat_id, prefs_tg_msg)
                except RuntimeError as exc:
                    print(f"[WARN] Synthèse préférences non envoyée sur Telegram : {exc}", file=sys.stderr)

    if not args.no_save_state:
        save_seen(args.state, seen)
        print(f"État sauvegardé dans {args.state} ({len(seen)} offres mémorisées).")

    if votes_enabled and not args.dry_run and not args.no_telegram:
        import os
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        if token:
            try:
                info = make_telegram_call(token)("getWebhookInfo", {}).get("result") or {}
                if info.get("url"):
                    errors.append(
                        "Un webhook Telegram est configuré sur le bot : les votes 👍/👎 ne peuvent pas "
                        "être relevés (le supprimer avec deleteWebhook)."
                    )
            except Exception:
                pass  # contrôle facultatif

    if errors:
        report = build_problem_report(errors, today_str)
        print(report)
        if not args.dry_run and not args.no_telegram:
            import os
            token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
            chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
            if token and chat_id:
                try:
                    send_telegram_message(token, chat_id, report)
                except RuntimeError as exc:
                    print(f"[WARN] Alerte problème non envoyée : {exc}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
