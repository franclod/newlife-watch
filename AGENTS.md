# NewLife Watch — Project Rules & Guardrails

## 1. Public Repository Privacy & Secrets (Strict)
- **Zero PII**: Never commit personal names, personal email addresses, phone numbers, CV files, or private notes into this public repository (`franclod/newlife-watch`).
- **Git identity**: Always commit automated or agent changes with `NewLife Bot <bot@users.noreply.github.com>`.
- **Secrets handling**: Never hardcode, print, or log API keys/tokens (`GEMINI_API_KEY`, `CANDIDATE_PROFILE`, `ADZUNA_APP_KEY`, `FRANCETRAVAIL_CLIENT_SECRET`). Store them in GitHub Secrets via stdin (`printf '%s' ... | gh secret set ...`) and keep `sources/http_client.py:redact_secrets()` masking bearer tokens, URL query secrets, and `AIza...`/`AQ....` keys.

## 2. Runtime & Testing Invariants
- **Zero-dependency runtime**: Keep `watch.py` and `sources/` strictly Python 3.12 stdlib-only (no third-party pip packages required to run the daily GitHub Action).
- **Test command**: Always run tests via `python3 -m pytest -q` (never bare `pytest -q`, which fails with `ModuleNotFoundError: No module named 'sources'` under pipx/CI runners).
- **Full descriptions required**: Every job connector must fetch or preserve the full job description (`JobOffer.description`), never title/location alone.
- **No CV rewriting in this repo**: `franclod/newlife-watch` only collects, filters, and honestly scores job compatibility (`chance_pct`). CV tailoring, cover letters, and ATS submission are strictly separated into the private Antigravity skill `newlife-apply` and private Antigravity project files (`profil_maitre.md`, `photo_cv.png`, `suivi_candidatures.md`) — **never** committed to this public repo.
- **100% Web App**: All review, voting, application selection, and 2-step CV/cover-letter validation happen directly in the Cloud Run Web App (`webapp/`).
- **Living criteria document ([OBJECTIFS_ET_CRITERES.md](OBJECTIFS_ET_CRITERES.md))**: Always read `OBJECTIFS_ET_CRITERES.md` before changing sources, filters, or scoring, and update it (including its changelog) whenever the user refines their job-search criteria or objectives — keeping it strictly zero PII.

## 3. External API Pitfalls (Verified Solutions)
- **Google Gemini (`sources/llm_analyzer.py`)**:
  - Pass `GEMINI_API_KEY` via the `x-goog-api-key` HTTP header (never `?key=` in the URL).
  - Do **not** use deprecated `gemini-2.5-flash` / `gemini-2.5-flash-lite` (HTTP 404 on new keys). Default to `gemini-3.5-flash-lite` with automatic fallback (`gemini-3-flash-preview`, `gemini-3.5-flash`) on HTTP 404/429/503.
  - Never abort the full run if one batch returns malformed JSON: catch `ValueError` and retry that batch offer-by-offer.
  - Always gate calls behind `state/llm_cache.json` keyed by `content_fingerprint` so unchanged postings cost 0 API calls.
- **France Travail API v2 (`sources/islands_zni.py`)**:
  - The real OAuth2 token endpoint is `https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire` (do **not** use `francetravail.io`, which returns an HTTP 200 HTML SPA page).
  - HTTP 400 `invalid_client` with valid `PAR_...` credentials usually means the app on `francetravail.io` is not subscribed to **Offres d'emploi v2** (`api_offresdemploiv2 o2dsoffre`).
- **ATS & Job Boards**:
  - Exclude US-only locations (`exclude_us: true`) and check UK post-Brexit visa **before** EU/Europe rules in `sources/matcher.py`.
  - Keep Helsing on Greenhouse (its Ashby board returns 404).

## 4. Web App (`webapp/`) & Delegated Applications (`newlife-apply`)
- **NewLife development**: For every conversation involving app development, load the project skill Impeccable Distilled (`impeccable-distilled`, installed in the parent NewLife workspace under `.agents/skills/impeccable-distilled/SKILL.md`). Apply its local Impeccable guides to interface and navigation work.
  - Maintain the flat warm-paper light UI (`#f7f7f5` canvas, `#ffffff` surface, `#136647` accent, hairline borders, no emojis where SVG icons are used, 1–2 line `summary_fr`).
  - **Zero nested cards & zero side-bars**: Flatten hierarchy into hairline-divided `.sheet` rows; never nest cards inside cards or draw one-sided accent bars on boxes.
  - **iPhone-first mobile craft (375–430 px)**: Enforce `font-size: 16px` on mobile form inputs/selects/textareas (prevents iOS Safari auto-zoom), comfortable touch targets (`40–44 px`), zero horizontal overflow, safe-area insets (`env(safe-area-inset-*)`), scaled A4 CV previews, and visual verification on an iPhone viewport before deploying.
- Keep `docs/jobs.json` contract compatible with `tests/test_api_contract_and_privacy.py`.
- **On-demand session workflow (no daily 18:00 cron, no Urgent mode)**:
  - The user runs application sessions on demand from the Web App (`https://newlife-jobs.cloud.run`): selects offers in the catalog → opens the **Agent** tab → taps **Préparer CV & lettres (N)** (copies a short command to paste into Antigravity) → Antigravity prepares 1-page A4 ATS PDF CVs (90% factual / 10% ATS framing — never inventing standards or unpracticed tools, FR with photo / EN without photo) + cover letters + interview prep memos and writes `status: "review"` + `applicationPack` to Firestore (`newlife-watch-db`) → user verifies and approves in the Web App (`status: "approved"`) → user taps **Postuler à ces N offres** (copies the submit command to paste into Antigravity) → Antigravity submits on open ATS portals (or marks `manual_submit` if login/CAPTCHA blocks).
  - **2-step validation invariant**: Never submit an application on an ATS without explicit user validation of the tailored CV and cover letter first.

## 5. Multi-Agent Collaboration Protocol (Antigravity + Codex)
When both **Antigravity** and **OpenAI Codex** (or a local editor) work on `franclod/newlife-watch` in parallel, follow these strict Git guardrails so neither agent overwrites the other:
- **Single source of truth**: GitHub (`franclod/newlife-watch`) is the only synchronization channel. Always run `git fetch origin` before starting any task.
- **Branch isolation (never push concurrent work directly to `main`)**:
  - Codex creates feature branches named `codex/<short-topic>` from `origin/main` (`git checkout -b codex/<topic> origin/main`).
  - Antigravity creates feature branches named `antigravity/<short-topic>` from `origin/main` (`git checkout -b antigravity/<topic> origin/main`).
  - Never force-push `main` or another agent's branch.
- **File ownership boundaries when running in parallel**:
  - Keep parallel tasks on disjoint folders whenever possible (e.g., Agent A owns `webapp/src/` while Agent B owns `sources/`, `watch.py`, and `tests/`).
  - Never hand-edit auto-generated catalog files (`docs/jobs.json`, `state/*`, `webapp/seed/jobs.json`) inside feature branches; GitHub Actions updates them on `main`.
- **Mandatory verification before pushing / opening a PR**:
  - Python changes: `python3 -m pytest -q`
  - Web App changes: `cd webapp && npm run build && npm run lint:rules`
  - Zero PII verification (Section 1): private CV/profile files live in a separate sibling folder outside Git.
- **Clean merge & single deployment owner**:
  - Merge feature branches into `main` via GitHub Pull Request (rebase/update against `origin/main` first if `main` moved).
  - Deployments to Google Cloud Run and Firestore rules releases happen only from a clean `main` branch (never concurrently from two unmerged feature branches).
