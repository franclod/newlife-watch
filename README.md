# NewLife — Web App & Veille Emploi Ingénieur

Veille emploi automatisée centrée sur les **startups & PME dynamiques en France (priorité Sud de la France : Bordeaux, Toulouse, Montpellier et autour)**, les **DOM-TOM / Corse** et les **V.I.E à l'étranger** — **zéro ESN**.

Voir [**OBJECTIFS_ET_CRITERES.md**](OBJECTIFS_ET_CRITERES.md) pour le détail à jour des critères, exclusions et sources actives.

## Architecture

- **Web App complète (`webapp/`)** — Hébergée sur Google Cloud Run (`https://newlife-watch-1071805340335.us-east1.run.app`), responsive desktop & mobile avec connexion Google et sauvegarde temps réel :
  - **Offres** : Récentes, Top Match, Explorer (recherche + filtres croisés), Favoris.
  - **Suivi de candidatures** : tableau Kanban (À postuler, Postulé, Entretien, Offre, Refusé) et notes privées par offre.
  - **Statistiques & IA** : répartition par zone/domaine/piste, bilan des votes 👍/👎 et motifs, synthèse IA des préférences.
  - **Veille & Sources** : santé des connecteurs, synchronisation immédiate du catalogue, lancement de veille à la demande et préférences d'affichage.
- **Collecte quotidienne (`watch.py`, `sources/`, `.github/workflows/job_watch.yml`)** — Python 3.12 stdlib uniquement, exécution quotidienne à 08h30 (heure de Paris) qui alimente `docs/jobs.json` et synchronise automatiquement la Web App.

## Développement local

Prérequis : **Node.js 22+**, **Python 3.12+**, **Git**.

```bash
# 1. Frontend local connecté à Firestore + API Cloud Run (aucune config GCP locale requise)
cd webapp
npm install
npm run dev:cloud
# -> http://localhost:5173

# 2. Mode full-stack local (si vous modifiez aussi webapp/server.js)
# Terminal 1 (requiert ADC via `gcloud auth application-default login`) :
npm start
# Terminal 2 :
npm run dev

# 3. Tests Python & veille locale
cd ..
python3 -m pytest -q
python3 watch.py
```

Pour travailler en parallèle avec plusieurs agents IA (Antigravity + Codex), voir la section **§5. Multi-Agent Collaboration Protocol** dans [AGENTS.md](AGENTS.md).
