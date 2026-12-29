# NewLife Watch — Project Rules & Guardrails

## 1. Public Repository Privacy & Secrets (Strict)
- **Zero PII**: Never commit personal names, personal email addresses, phone numbers, CV files, or private notes into this public repository (`franclod/newlife-watch`).
- **Git identity**: Always commit automated or agent changes with `NewLife Bot <bot@users.noreply.github.com>`.
- **Secrets handling**: Never hardcode, print, or log API keys/tokens (`TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, `CANDIDATE_PROFILE`, `ADZUNA_APP_KEY`, `FRANCETRAVAIL_CLIENT_SECRET`). Store them in GitHub Secrets via stdin (`printf '%s' ... | gh secret set ...`) and keep `sources/http_client.py:redact_secrets()` masking Telegram bot tokens, URL query secrets, and `AIza...`/`AQ....` keys.

## 2. Runtime & Testing Invariants
- **Zero-dependency runtime**: Keep `watch.py`, `notifier_telegram.py`, and `sources/` strictly Python 3.12 stdlib-only (no third-party pip packages required to run the daily GitHub Action).
- **Test command**: Always run tests via `python3 -m pytest -q` (never bare `pytest -q`, which fails with `ModuleNotFoundError: No module named 'sources'` under pipx/CI runners).
- **Full descriptions required**: Every job connector must fetch or preserve the full job description (`JobOffer.description`), never title/location alone.
- **No CV rewriting in this repo**: `franclod/newlife-watch` only collects, filters, and honestly scores job compatibility (`chance_pct`). CV tailoring, cover letters, and ATS submission are strictly separated into the private Antigravity skill `newlife-apply` and private Antigravity project files (`profil_maitre.md`, `photo_cv.png`, `suivi_candidatures.md`) — **never** committed to this public repo.
- **100% Web App (Telegram retired)**: The Telegram bot is disabled in daily workflows (`watch.py --no-telegram` in `.github/workflows/job_watch.yml`). All review, voting, application selection, and 2-step CV/cover-letter validation happen directly in the Cloud Run Web App (`webapp/`).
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
- **Default UI skill (`impeccable-distill`) — ALWAYS ACTIVE**: For every UI, layout, CSS, or frontend change in `webapp/`, always load and apply `impeccable-distill` together with `impeccable` (`reference/craft-floor.md` and `reference/adapt.md`) by default without waiting to be asked:
  - Maintain the flat warm-paper light UI (`#f7f7f5` canvas, `#ffffff` surface, `#136647` accent, hairline borders, no emojis where SVG icons are used, 1–2 line `summary_fr`).
  - **Zero nested cards & zero side-bars**: Flatten hierarchy into hairline-divided `.sheet` rows; never nest cards inside cards or draw one-sided accent bars on boxes.
  - **iPhone-first mobile craft (375–430 px)**: Enforce `font-size: 16px` on mobile form inputs/selects/textareas (prevents iOS Safari auto-zoom), comfortable touch targets (`40–44 px`), zero horizontal overflow, safe-area insets (`env(safe-area-inset-*)`), scaled A4 CV previews, and visual verification on an iPhone viewport before deploying.
- Keep `docs/jobs.json` contract compatible with `tests/test_api_contract_and_privacy.py`.
- **Application cadence & model**:
  - Daily batch at **18:00 (`Europe/Paris`)** via Antigravity scheduled trigger (`model_tier: "pro"` / Gemini Neon) reading Firestore (`newlife-watch-db`): prepares 1-page A4 ATS PDF CV (90% factual / 10% ATS framing — never inventing standards or unpracticed tools, FR with photo / EN without photo) + cover letter + interview prep memo for offers awaiting preparation, and submits already-validated offers on open ATS portals.
  - **Urgent mode**: Web App supports an **Urgent** action (`*/15 8-22 * * *` Europe/Paris, Neon) to process priority offers within 15 min instead of waiting for 18:00.
  - **2-step validation invariant**: Never submit an application on an ATS without explicit user validation of the tailored CV and cover letter first.

