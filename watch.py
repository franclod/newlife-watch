#!/usr/bin/env python3
"""
NewLife Watch — Veille emploi automatique multi-sources pour la Web App NewLife.

Pistes suivies :
  1. 🌍 V.I.E Business France (étranger, hors ESN)
  2. 🏝️ Îles françaises & ZNI (La Réunion, Antilles, Corse, Polynésie, NC, Guyane, Mayotte)
  3. 🚀 France métropolitaine (startups & PME dynamiques, priorité Sud de la France)

Zéro dépendance externe (Python 3 standard library uniquement).
Conçu pour tourner gratuitement sur GitHub Actions.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sources.classifier import (
    DEFAULT_ZONE_ORDER,
    classify_domains,
    classify_zone,
)
from sources.eu_institutions import fetch_eu_institution_offers
from sources.feedback import (
    apply_app_votes,
    export_public_votes,
    load_votes,
    preferences_prompt_section,
    resolve_votes,
    save_votes,
    vote_stats,
)
from sources.http_client import redact_secrets
from sources.islands_zni import fetch_island_offers
from sources.llm_analyzer import analyze_offers_with_llm
from sources.matcher import compute_compatibility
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
    """Write structured JSON feed (schema v2) for the NewLife Web App."""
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
    """Résumé texte des problèmes rencontrés pendant la veille (secrets masqués)."""
    lines = [f"[WARN] Veille du {today_str} : {len(problems)} problème(s) détecté(s)"]
    for pb in problems[:8]:
        lines.append(f"- {redact_secrets(pb)[:300]}")
    if len(problems) > 8:
        lines.append(f"- ... et {len(problems) - 8} autre(s), voir le journal GitHub Actions.")
    lines.append("La veille a continué avec les autres sources.")
    return "\n".join(lines)


def _load_jobs_index(path: Path) -> dict[str, dict[str, Any]]:
    """Indexe docs/jobs.json par uid pour enrichir les votes venant de la Web App."""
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
    """Mode --collect-votes : enregistre les votes 👍 / 👎 envoyés depuis la Web App."""
    app_votes_raw = os.environ.get("APP_VOTES_JSON", "").strip()
    if not app_votes_raw:
        print("[INFO] APP_VOTES_JSON absent : aucun vote Web App à traiter.")
        return 0

    votes_path = base_dir / "state" / "votes.json"
    store = load_votes(votes_path)
    jobs_by_uid = _load_jobs_index(base_dir / "docs" / "jobs.json")

    changed_app = 0
    try:
        parsed_app_votes = json.loads(app_votes_raw)
    except ValueError as exc:
        print(f"[WARN] APP_VOTES_JSON invalide : {exc}", file=sys.stderr)
        return 0
    else:
        changed_app = apply_app_votes(store, parsed_app_votes, jobs_by_uid=jobs_by_uid)

    save_votes(votes_path, store)
    resolved = resolve_votes(store, jobs_by_uid=jobs_by_uid)
    export_public_votes(base_dir / "docs" / "votes.json", resolved)
    print(f"Votes Web App enregistrés : {changed_app}. Bilan : {vote_stats(resolved)}")
    return 0


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Veille emploi multi-sources pour la Web App NewLife.")
    parser.add_argument("--config", type=Path, default=base_dir / "config.json")
    parser.add_argument("--state", type=Path, default=base_dir / "state" / "seen_jobs.json")
    parser.add_argument("--dry-run", action="store_true", help="Mode test sans modifier l'état ni docs/jobs.json.")
    parser.add_argument("--no-save-state", action="store_true", help="Ne met pas à jour state/seen_jobs.json ni docs/jobs.json.")
    parser.add_argument("--include-seen", action="store_true", help="Inclure aussi les offres déjà vues dans le comptage.")
    parser.add_argument("--export-md", type=Path, default=None, help="Exporter toutes les offres triées par zone en Markdown.")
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
        "--collect-votes",
        action="store_true",
        help="Enregistre les votes 👍 / 👎 transmis par la Web App (via APP_VOTES_JSON).",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Désactive l'étage d'analyse sémantique Gemini même si GEMINI_API_KEY est présent.",
    )
    args = parser.parse_args()
    if args.collect_votes:
        return run_vote_collection(base_dir)

    save_state = not args.no_save_state and not args.dry_run
    config: dict[str, Any] = json.loads(args.config.read_text(encoding="utf-8"))
    watch_cfg = config.get("watch") or config.get("bot") or {}
    tracks_enabled = dict(watch_cfg.get("tracks_enabled", {}))
    if args.tracks:
        tracks_enabled = {t: (t in args.tracks) for t in ("vie", "islands", "eu", "startups")}

    zone_order = watch_cfg.get("zone_order")
    scorer = ProfileScorer(config["scoring"])

    seen = load_seen(args.state)

    # Avis 👍 / 👎 déjà donnés : transmis à Gemini pour affiner les prochaines notes
    resolved_votes = resolve_votes(
        load_votes(base_dir / "state" / "votes.json"),
        jobs_by_uid=_load_jobs_index(base_dir / "docs" / "jobs.json"),
    )
    if resolved_votes:
        print(f"[Votes] {vote_stats(resolved_votes)}")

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
    min_prev_for_alert = int(watch_cfg.get("silent_source_alert_min_previous", 5))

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
    if not args.no_llm and resolved_votes:
        prefs_profile, prefs_updated = update_preferences_if_needed(
            resolved_votes,
            prefs_profile_path,
            prefs_summary_path,
            save_files=save_state,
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
    print(f"Total uniques : {len(unique_by_uid)} | Filtrées : {len(filtered_offers)} | Nouvelles : {len(new_offers)}")

    if save_state:
        now_iso_pre = datetime.now(timezone.utc).isoformat()
        for uid in unique_by_uid:
            seen.setdefault(uid, now_iso_pre)
        export_web_app_json(
            list(unique_by_uid.values()),
            seen,
            jobs_json_path,
            llm_results=llm_results,
        )
        print(f"Flux Web App mis à jour : {jobs_json_path}")
        save_seen(args.state, seen)
        print(f"État sauvegardé dans {args.state} ({len(seen)} offres mémorisées).")

    if errors:
        today_str = datetime.now().strftime("%d/%m/%Y")
        print(build_problem_report(errors, today_str))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
