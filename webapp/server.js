import { registerFavorites, inspectOldest } from './lifecycle.js';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import express from 'express';
import { initializeApp, getApps, applicationDefault } from 'firebase-admin/app';
import { getAuth } from 'firebase-admin/auth';
import { getFirestore } from 'firebase-admin/firestore';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const firebaseConfigPath = path.join(__dirname, 'firebase-applet-config.json');
const firebaseConfig = JSON.parse(fs.readFileSync(firebaseConfigPath, 'utf-8'));

const adminApp = getApps().length
  ? getApps()[0]
  : initializeApp({
      credential: applicationDefault(),
      projectId: firebaseConfig.projectId,
    });

const adminAuth = getAuth(adminApp);
const db = getFirestore(adminApp, firebaseConfig.firestoreDatabaseId);

const GH_REPO = process.env.NEWLIFE_GH_REPO || 'franclod/newlife-watch';
const LIVE_RAW_JOBS_URL = `https://raw.githubusercontent.com/${GH_REPO}/main/docs/jobs.json`;
const LIVE_PAGES_JOBS_URL = 'https://franclod.github.io/newlife-watch/jobs.json';
const LIVE_JOBS_URLS = process.env.NEWLIFE_JOBS_URL
  ? [process.env.NEWLIFE_JOBS_URL, LIVE_RAW_JOBS_URL, LIVE_PAGES_JOBS_URL]
  : [LIVE_RAW_JOBS_URL, LIVE_PAGES_JOBS_URL];
const LIVE_PREFS_URL =
  process.env.NEWLIFE_PREFS_URL ||
  `https://raw.githubusercontent.com/${GH_REPO}/main/state/preferences_profile.json`;
const LIVE_VOTES_URL =
  process.env.NEWLIFE_VOTES_URL || 'https://franclod.github.io/newlife-watch/votes.json';
const SEED_JOBS_PATH = path.join(__dirname, 'seed', 'jobs.json');
const FALLBACK_DOCS_JOBS_PATH = path.join(__dirname, '..', 'docs', 'jobs.json');

const AUTO_SYNC_INTERVAL_MS = 2 * 60 * 1000;
let lastSyncAttemptMs = 0;
let syncInFlight = null;

export function jobDocId(uid) {
  return crypto.createHash('sha1').update(String(uid)).digest('hex').slice(0, 20);
}

async function fetchJsonSafe(url, timeoutMs = 15000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(url, {
      signal: controller.signal,
      headers: {
        Accept: 'application/json',
        'Cache-Control': 'no-cache',
        'User-Agent': 'NewLife-Watch-WebApp/1.0',
      },
    });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status} sur ${url}`);
    }
    return await resp.json();
  } finally {
    clearTimeout(timer);
  }
}

function loadLocalSeedJobs() {
  for (const candidate of [SEED_JOBS_PATH, FALLBACK_DOCS_JOBS_PATH]) {
    if (fs.existsSync(candidate)) {
      return JSON.parse(fs.readFileSync(candidate, 'utf-8'));
    }
  }
  return null;
}

function normalizeJobForFirestore(raw, syncedAt) {
  return {
    uid: String(raw.uid || '').slice(0, 200),
    track: String(raw.track || 'startups').slice(0, 40),
    track_label: String(raw.track_label || '').slice(0, 80),
    source: String(raw.source || '').slice(0, 120),
    title: String(raw.title || 'Sans titre').slice(0, 300),
    company: String(raw.company || '').slice(0, 180),
    company_tag: String(raw.company_tag || '').slice(0, 180),
    location: String(raw.location || '').slice(0, 200),
    zone: String(raw.zone || '').slice(0, 100),
    primary_domain: String(raw.primary_domain || '').slice(0, 120),
    domain_keys: Array.isArray(raw.domain_keys) ? raw.domain_keys.slice(0, 12).map(String) : [],
    hashtags: Array.isArray(raw.hashtags) ? raw.hashtags.slice(0, 12).map(String) : [],
    url: String(raw.url || '').slice(0, 600),
    score: Number.isFinite(Number(raw.score)) ? Number(raw.score) : 0,
    chance_pct: Number.isFinite(Number(raw.chance_pct)) ? Number(raw.chance_pct) : 0,
    fit_reasons: Array.isArray(raw.fit_reasons) ? raw.fit_reasons.slice(0, 10).map(String) : [],
    summary_fr: String(raw.summary_fr || '').slice(0, 800),
    ai_verified: Boolean(raw.ai_verified),
    compensation: String(raw.compensation || '').slice(0, 160),
    remote: Boolean(raw.remote),
    duration_or_contract: String(raw.duration_or_contract || '').slice(0, 120),
    matched_keywords: Array.isArray(raw.matched_keywords)
      ? raw.matched_keywords.slice(0, 16).map(String)
      : [],
    warnings: Array.isArray(raw.warnings) ? raw.warnings.slice(0, 8).map(String) : [],
    desc_chars: Number.isFinite(Number(raw.desc_chars)) ? Number(raw.desc_chars) : 0,
    first_seen: String(raw.first_seen || syncedAt).slice(0, 50),
    syncedAt,
  };
}

async function fetchLiveJobsFeed() {
  const errors = [];
  for (const baseUrl of [...new Set(LIVE_JOBS_URLS)]) {
    try {
      const payload = await fetchJsonSafe(`${baseUrl}?v=${Date.now()}`, 15000);
      if (payload && Array.isArray(payload.jobs)) {
        return { payload, sourceUsed: baseUrl };
      }
      errors.push(`${baseUrl}: format invalide`);
    } catch (err) {
      errors.push(`${baseUrl}: ${err.message}`);
    }
  }
  throw new Error(errors.join(' | '));
}

async function syncCatalogToFirestore({ force = false } = {}) {
  if (syncInFlight) return syncInFlight;
  const now = Date.now();
  if (!force && now - lastSyncAttemptMs < AUTO_SYNC_INTERVAL_MS) {
    return { skipped: true };
  }
  lastSyncAttemptMs = now;

  syncInFlight = (async () => {
    const syncedAt = new Date().toISOString();
    const metaRef = db.collection('watchMeta').doc('latest');
    const [existingMetaSnap, existingJobsCountSnap] = await Promise.all([
      metaRef.get(),
      db.collection('jobs').limit(1).get(),
    ]);
    const existingMeta = existingMetaSnap.exists ? existingMetaSnap.data() : null;
    const dbIsEmpty = existingJobsCountSnap.empty;

    let payload = null;
    let sourceUsed = LIVE_RAW_JOBS_URL;

    try {
      const live = await fetchLiveJobsFeed();
      payload = live.payload;
      sourceUsed = live.sourceUsed;
    } catch (err) {
      console.warn('All live jobs feeds unreachable:', err.message);
      // Never overwrite an already-populated Firestore catalog with a local seed
      if (!dbIsEmpty && existingMeta) {
        lastSyncAttemptMs = 0;
        return {
          synced: false,
          keptExisting: true,
          count: Number(existingMeta.count || 0),
          generatedAt: existingMeta.generatedAt || syncedAt,
          syncedAt: existingMeta.syncedAt || syncedAt,
          sourceUsed: existingMeta.sourceFeedUrl || 'firestore-existing',
        };
      }
      payload = loadLocalSeedJobs();
      sourceUsed = 'seed';
    }

    if (!payload || !Array.isArray(payload.jobs)) {
      throw new Error('Flux offres invalide ou indisponible.');
    }

    const incomingGeneratedAt = String(payload.generated_at || syncedAt);
    const incomingTs = Date.parse(incomingGeneratedAt);
    const existingTs = Date.parse(existingMeta?.generatedAt || '');

    // Guard against downgrading Firestore to an older snapshot
    if (
      !dbIsEmpty &&
      !force &&
      Number.isFinite(incomingTs) &&
      Number.isFinite(existingTs) &&
      incomingTs < existingTs
    ) {
      return {
        synced: false,
        skippedOlder: true,
        count: Number(existingMeta.count || 0),
        generatedAt: existingMeta.generatedAt,
        syncedAt: existingMeta.syncedAt || syncedAt,
        sourceUsed: existingMeta.sourceFeedUrl || sourceUsed,
      };
    }

    let preferencesProfile = null;
    try {
      preferencesProfile = await fetchJsonSafe(`${LIVE_PREFS_URL}?v=${Date.now()}`, 7000);
    } catch {
      preferencesProfile = null;
    }

    let legacyVotes = { votes: {}, reasons: {} };
    try {
      const v = await fetchJsonSafe(`${LIVE_VOTES_URL}?v=${Date.now()}`, 7000);
      if (v && typeof v === 'object') {
        legacyVotes = {
          votes: v.votes && typeof v.votes === 'object' ? v.votes : {},
          reasons: v.reasons && typeof v.reasons === 'object' ? v.reasons : {},
        };
      }
    } catch {
      // Optional legacy votes feed
    }

    const jobs = payload.jobs.filter((j) => j && j.uid);
    const activeIds = new Set();

    const existingSnap = await db.collection('jobs').select('uid', 'url', 'availability').get();
    const needsJobWrite =
      force ||
      dbIsEmpty ||
      !existingMeta ||
      existingMeta.generatedAt !== incomingGeneratedAt ||
      Number(existingMeta.count || 0) !== jobs.length ||
      existingSnap.size !== jobs.length;

    if (needsJobWrite) {
      const ops = [];

      for (const raw of jobs) {
        const docId = jobDocId(raw.uid);
        activeIds.add(docId);
        ops.push({
          type: 'set',
          ref: db.collection('jobs').doc(docId),
          data: normalizeJobForFirestore(raw, syncedAt),
        });
      }

      for (const docSnap of existingSnap.docs) {
        if (!activeIds.has(docSnap.id)) {
          ops.push({ type: 'set', ref: db.collection('jobArchive').doc(docSnap.id),
            data: { ...docSnap.data(), removedAt: syncedAt } });
          ops.push({ type: 'delete', ref: docSnap.ref });
        }
      }

      const CHUNK = 400;
      for (let i = 0; i < ops.length; i += CHUNK) {
        const batch = db.batch();
        for (const op of ops.slice(i, i + CHUNK)) {
          if (op.type === 'set') batch.set(op.ref, op.data, { merge: true });
          else batch.delete(op.ref);
        }
        await batch.commit();
      }
    }

    const metaDoc = {
      generatedAt: incomingGeneratedAt,
      syncedAt,
      count: jobs.length,
      stats: payload.stats || {},
      preferencesProfile: preferencesProfile || existingMeta?.preferencesProfile || null,
      legacyVotesCount: Object.keys(legacyVotes.votes || {}).length,
      sourceFeedUrl: sourceUsed,
    };
    // Full replace so stale nested keys (e.g. legacy stats.by_track.eu) are removed
    await metaRef.set(metaDoc);

    return {
      synced: true,
      rewroteJobs: needsJobWrite,
      count: jobs.length,
      generatedAt: incomingGeneratedAt,
      syncedAt,
      sourceUsed,
    };
  })();

  try {
    return await syncInFlight;
  } finally {
    syncInFlight = null;
  }
}

function decodeHtmlEntities(str) {
  return String(str || '')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&#(\d+);/g, (_, code) => {
      const n = Number(code);
      return Number.isFinite(n) ? String.fromCharCode(n) : '';
    })
    .replace(/&#x([0-9a-f]+);/gi, (_, hex) => {
      const n = parseInt(hex, 16);
      return Number.isFinite(n) ? String.fromCharCode(n) : '';
    });
}

function htmlToCleanLines(rawHtml) {
  if (!rawHtml) return [];
  let text = decodeHtmlEntities(decodeHtmlEntities(String(rawHtml)));
  text = text
    .replace(/<(script|style|noscript|svg|iframe)\b[^>]*>[\s\S]*?<\/\1>/gi, ' ')
    .replace(/<(li)\b[^>]*>/gi, '\n• ')
    .replace(/<(h[1-6]|p|div|section|article|br|tr)\b[^>]*>/gi, '\n')
    .replace(/<\/(h[1-6]|p|div|li|section|article|ul|ol)>/gi, '\n')
    .replace(/<[^>]+>/g, ' ');
  text = decodeHtmlEntities(text);
  const rawLines = text
    .split(/\r?\n/)
    .map((l) => l.replace(/\s+/g, ' ').trim())
    .filter((l) => l.length > 1);

  const deduped = [];
  for (const line of rawLines) {
    if (deduped.length && deduped[deduped.length - 1] === line) continue;
    deduped.push(line);
  }
  return deduped;
}

function extractJobPostingJsonLd(pageHtml) {
  const regex = /<script[^>]*type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi;
  let match;
  while ((match = regex.exec(pageHtml || '')) !== null) {
    try {
      const parsed = JSON.parse(match[1].trim());
      const items = Array.isArray(parsed) ? parsed : [parsed];
      for (const item of items) {
        if (!item || typeof item !== 'object') continue;
        if (item['@type'] === 'JobPosting') return item;
        if (Array.isArray(item['@graph'])) {
          const found = item['@graph'].find((n) => n && n['@type'] === 'JobPosting');
          if (found) return found;
        }
      }
    } catch {
      // ignore invalid JSON-LD block
    }
  }
  return null;
}

function classifySectionHeading(line) {
  const clean = line
    .replace(/^[•\-–—*\d.)\s]+/, '')
    .replace(/[:：]+$/, '')
    .trim();
  if (!clean || clean.length > 75 || clean.split(' ').length > 10) return null;
  const norm = clean
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();

  if (
    /^(missions?|responsabilites?|votre role|vos missions|le poste|descriptif du poste|description du poste|activites|what you.?ll do|what you will do|your role|the role|key responsibilities|responsibilities|job description|your impact|day[- ]to[- ]day|what we.?re working on|in this role)/.test(
      norm
    )
  ) {
    return 'missions';
  }
  if (
    /^(profil|votre profil|competences|qualifications|prerequis|formation|requirements|what you bring|what we.?re looking for|who you are|your background|your profile|skills|experience|must have|nice to have|preferred qualifications|minimum qualifications|basic qualifications|technical skills|eligibility)/.test(
      norm
    )
  ) {
    return 'requirements';
  }
  if (
    /^(avantages|ce que nous offrons|pourquoi nous rejoindre|remuneration|conditions|benefits|what we offer|perks|why join|compensation|working conditions|our offer|what.?s in it for you|relocation|location)/.test(
      norm
    )
  ) {
    return 'benefits';
  }
  if (
    /^(a propos|qui sommes[- ]nous|l.?entreprise|contexte|presentation|about us|about the team|about the company|about |company overview|who we are|overview|introduction)/.test(
      norm
    )
  ) {
    return 'overview';
  }
  return null;
}

function structureLinesIntoSections(lines) {
  const sections = {
    overview: [],
    missions: [],
    requirements: [],
    benefits: [],
  };
  let current = 'overview';

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;
    const headingBucket = classifySectionHeading(line);
    if (headingBucket) {
      current = headingBucket;
      continue;
    }
    const cleanItem = line.replace(/^[•\-–—*]\s*/, '').trim();
    if (cleanItem.length < 3) continue;
    if (sections[current].length < 14) {
      sections[current].push(cleanItem.slice(0, 500));
    }
  }

  // If everything landed in overview (no recognized headings), keep overview clean
  return {
    overview: sections.overview.slice(0, 6),
    missions: sections.missions.slice(0, 12),
    requirements: sections.requirements.slice(0, 12),
    benefits: sections.benefits.slice(0, 10),
  };
}

async function fetchAndStructureJobOffer(jobUrl) {
  if (!jobUrl || !/^https?:\/\//i.test(jobUrl)) {
    return { available: false, reason: 'Lien source invalide.' };
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 11000);
  try {
    const resp = await fetch(jobUrl, {
      signal: controller.signal,
      redirect: 'follow',
      headers: {
        'User-Agent':
          'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        Accept: 'text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8',
        'Accept-Language': 'fr-FR,fr;q=0.9,en;q=0.8',
      },
    });
    if (!resp.ok) {
      return { available: false, reason: `Source temporairement inaccessible (HTTP ${resp.status}).` };
    }
    const html = await resp.text();
    const jsonLd = extractJobPostingJsonLd(html);

    let lines = [];
    let sourceType = 'html';

    if (jsonLd && (jsonLd.description || jsonLd.responsibilities || jsonLd.qualifications)) {
      sourceType = 'jsonld';
      const chunks = [];
      if (jsonLd.description) chunks.push(...htmlToCleanLines(jsonLd.description));
      if (jsonLd.responsibilities) {
        chunks.push('Responsibilities');
        chunks.push(...htmlToCleanLines(jsonLd.responsibilities));
      }
      if (jsonLd.qualifications || jsonLd.experienceRequirements || jsonLd.skills) {
        chunks.push('Qualifications');
        if (jsonLd.qualifications) chunks.push(...htmlToCleanLines(jsonLd.qualifications));
        if (jsonLd.experienceRequirements) {
          chunks.push(...htmlToCleanLines(jsonLd.experienceRequirements));
        }
        if (jsonLd.skills) chunks.push(...htmlToCleanLines(jsonLd.skills));
      }
      if (jsonLd.jobBenefits) {
        chunks.push('Benefits');
        chunks.push(...htmlToCleanLines(jsonLd.jobBenefits));
      }
      lines = chunks;
    } else {
      // Fallback: focus on <main> or <article> when available
      const strippedChrome = html
        .replace(/<(header|footer|nav|aside|form)\b[^>]*>[\s\S]*?<\/\1>/gi, ' ');
      const mainMatch =
        strippedChrome.match(/<main\b[^>]*>([\s\S]*?)<\/main>/i) ||
        strippedChrome.match(/<article\b[^>]*>([\s\S]*?)<\/article>/i);
      const targetHtml = mainMatch ? mainMatch[1] : strippedChrome;
      lines = htmlToCleanLines(targetHtml).filter((l) => l.length >= 4);
    }

    const sections = structureLinesIntoSections(lines);
    const totalItems =
      sections.overview.length +
      sections.missions.length +
      sections.requirements.length +
      sections.benefits.length;

    if (totalItems === 0) {
      return {
        available: false,
        reason: 'Cette annonce nécessite le site officiel pour afficher son texte complet.',
      };
    }

    return {
      available: true,
      sourceType,
      fetchedAt: new Date().toISOString(),
      ...sections,
    };
  } catch (err) {
    return {
      available: false,
      reason: 'Impossible de récupérer le texte complet depuis la source pour le moment.',
    };
  } finally {
    clearTimeout(timer);
  }
}

const GEMINI_MODELS = [
  process.env.GEMINI_MODEL || 'gemini-3.5-flash-lite',
  'gemini-3-flash-preview',
  'gemini-3.5-flash',
];

const AI_BRIEF_SYSTEM_PROMPT = `Tu es un assistant carrière qui synthétise des offres d'emploi d'ingénieur en français clair, sobre et ultra-lisible.

À partir des métadonnées et du texte extrait d'une offre (souvent en anglais ou en français), produis UNIQUEMENT un objet JSON valide avec EXACTEMENT ces clés :
- "pitch_fr": string (2 phrases max, <= 280 caractères) résumant concrètement le rôle, le projet et le contexte de l'entreprise en français naturel.
- "missions_fr": tableau de 3 à 5 chaînes courtes en français (<= 140 caractères chacune), verbes d'action à l'infinitif, résumant le vrai travail quotidien.
- "profil_fr": tableau de 3 à 5 chaînes courtes en français (<= 140 caractères chacune) résumant le diplôme, le niveau d'expérience, les compétences techniques exigées et les langues.
- "stack_fr": tableau de 3 à 8 mots-clés courts (outils, logiciels, langages, domaines techniques cités dans l'offre, ex: "Simulink", "MATLAB", "Électronique de puissance", "C++", "PLC Siemens").
- "conditions_fr": tableau de 2 à 4 chaînes courtes en français résumant les modalités pratiques (type de contrat / durée, lieu, télétravail, salaire ou avantages si mentionnés).
- "verdict_fr": string (1 à 2 phrases, <= 240 caractères) donnant un éclairage franc et utile pour un jeune ingénieur (Automatique / Commande / Électronique de puissance / R&D) : pourquoi le poste est intéressant et quel est le principal point de vigilance s'il y en a un.

Règles strictes :
- Traduis TOUT en français naturel et professionnel (garde uniquement les acronymes/noms d'outils standards).
- N'invente jamais une information absente de l'offre (ex: ne devine pas un salaire non mentionné).
- Aucune donnée personnelle. Aucun Markdown, aucun préfixe de puce ("-", "•") dans les chaînes.
- Réponds UNIQUEMENT avec l'objet JSON.`;

function extractJsonObject(text) {
  let cleaned = String(text || '').trim();
  if (cleaned.startsWith('```')) {
    const lines = cleaned.split(/\r?\n/);
    if (lines[0]?.startsWith('```')) lines.shift();
    if (lines[lines.length - 1]?.trim() === '```') lines.pop();
    cleaned = lines.join('\n').trim();
  }
  return JSON.parse(cleaned);
}

function sanitizeStringArray(arr, maxItems, maxLen) {
  if (!Array.isArray(arr)) return [];
  return arr
    .map((s) => String(s || '').replace(/^[•\-–—*]\s*/, '').trim().slice(0, maxLen))
    .filter((s) => s.length >= 2)
    .slice(0, maxItems);
}

async function generateAiFrenchBrief(job, extractedDetails) {
  const apiKey = String(process.env.GEMINI_API_KEY || '').trim();
  if (!apiKey) {
    return { available: false, reason: 'missing_api_key' };
  }

  const rawContentParts = [];
  if (extractedDetails?.available) {
    if (extractedDetails.overview?.length) {
      rawContentParts.push('OVERVIEW:\n' + extractedDetails.overview.join('\n'));
    }
    if (extractedDetails.missions?.length) {
      rawContentParts.push('MISSIONS:\n' + extractedDetails.missions.join('\n'));
    }
    if (extractedDetails.requirements?.length) {
      rawContentParts.push('REQUIREMENTS:\n' + extractedDetails.requirements.join('\n'));
    }
    if (extractedDetails.benefits?.length) {
      rawContentParts.push('BENEFITS:\n' + extractedDetails.benefits.join('\n'));
    }
  }

  const offerInput = {
    title: job.title,
    company: job.company,
    company_tag: job.company_tag,
    location: job.location,
    zone: job.zone,
    track: job.track,
    source: job.source,
    contract: job.duration_or_contract,
    compensation: job.compensation,
    remote: Boolean(job.remote),
    primary_domain: job.primary_domain,
    matched_keywords: job.matched_keywords || [],
    fit_reasons: job.fit_reasons || [],
    warnings: job.warnings || [],
    summary_fr_existing: job.summary_fr || '',
    extracted_text: rawContentParts.join('\n\n').slice(0, 6500),
  };

  const body = JSON.stringify({
    system_instruction: { parts: [{ text: AI_BRIEF_SYSTEM_PROMPT }] },
    contents: [
      {
        role: 'user',
        parts: [
          {
            text:
              "Résume cette offre d'emploi en français selon le schéma JSON exact demandé :\n" +
              JSON.stringify(offerInput),
          },
        ],
      },
    ],
    generationConfig: {
      temperature: 0.15,
      responseMimeType: 'application/json',
    },
  });

  const triedModels = [...new Set(GEMINI_MODELS.filter(Boolean))];
  let lastError = 'Erreur Gemini inconnue';

  for (const model of triedModels) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 25000);
    try {
      const resp = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`,
        {
          method: 'POST',
          signal: controller.signal,
          headers: {
            'Content-Type': 'application/json',
            'x-goog-api-key': apiKey,
          },
          body,
        }
      );

      if ([404, 429, 503].includes(resp.status)) {
        lastError = `Modèle ${model} indisponible (HTTP ${resp.status})`;
        continue;
      }
      if (!resp.ok) {
        lastError = `Erreur API Gemini (HTTP ${resp.status})`;
        break;
      }

      const data = await resp.json();
      const text = data?.candidates?.[0]?.content?.parts?.[0]?.text || '';
      const parsed = extractJsonObject(text);

      return {
        available: true,
        model,
        generatedAt: new Date().toISOString(),
        pitch_fr: String(parsed.pitch_fr || '').trim().slice(0, 400),
        missions_fr: sanitizeStringArray(parsed.missions_fr, 6, 220),
        profil_fr: sanitizeStringArray(parsed.profil_fr, 6, 220),
        stack_fr: sanitizeStringArray(parsed.stack_fr, 10, 50),
        conditions_fr: sanitizeStringArray(parsed.conditions_fr, 5, 180),
        verdict_fr: String(parsed.verdict_fr || '').trim().slice(0, 320),
      };
    } catch (err) {
      lastError = err?.message || 'Erreur réseau Gemini';
    } finally {
      clearTimeout(timer);
    }
  }

  return { available: false, reason: lastError };
}

async function verifyBearerUser(req, res, next) {
  const header = req.headers.authorization || '';
  const match = header.match(/^Bearer\s+(.+)$/i);
  if (!match) {
    return res.status(401).json({ error: 'Authentification requise.' });
  }
  try {
    const decoded = await adminAuth.verifyIdToken(match[1]);
    req.user = decoded;
    return next();
  } catch (err) {
    return res.status(401).json({ error: 'Session expirée ou invalide.' });
  }
}

const app = express();
app.use(express.json({ limit: '1mb' }));
registerFavorites(app, db, verifyBearerUser, jobDocId);
let lastInspection = 0;

app.get('/api/health', (_req, res) => {
  res.json({
    ok: true,
    aiEnabled: Boolean(process.env.GEMINI_API_KEY),
    time: new Date().toISOString(),
  });
});

app.get('/api/jobs/:docId/details', async (req, res) => {
  const docId = String(req.params.docId || '').trim();
  const forceRefresh = req.query.refresh === '1';
  if (!/^[a-f0-9]{10,40}$/i.test(docId)) {
    return res.status(400).json({ error: 'Identifiant offre invalide.' });
  }

  try {
    const ref = db.collection('jobs').doc(docId);
    const snap = await ref.get();
    if (!snap.exists) {
      return res.status(404).json({ error: 'Offre introuvable.' });
    }
    const job = snap.data();

    let details = job.structuredDetails || null;
    let detailsCached = Boolean(details && details.available);
    if (!detailsCached || forceRefresh) {
      details = await fetchAndStructureJobOffer(job.url);
      detailsCached = false;
    }

    let aiBrief = job.aiBriefFr || null;
    let aiCached = Boolean(aiBrief && aiBrief.available);
    if (!aiCached || forceRefresh) {
      aiBrief = await generateAiFrenchBrief(job, details);
      aiCached = false;
    }

    const patch = {};
    if (details && details.available && !detailsCached) {
      patch.structuredDetails = details;
    }
    if (aiBrief && aiBrief.available && !aiCached) {
      patch.aiBriefFr = aiBrief;
    }
    if (Object.keys(patch).length > 0) {
      await ref.update(patch).catch(() => {});
    }

    return res.json({
      cached: detailsCached && aiCached,
      aiEnabled: Boolean(process.env.GEMINI_API_KEY),
      details,
      aiBrief,
    });
  } catch (err) {
    return res.status(500).json({ error: err.message });
  }
});

// Sync catalog if stale before reading latest meta (prevents Cloud Run post-response CPU throttling)
app.get('/api/watch/status', async (_req, res) => {
  try {
    await syncCatalogToFirestore({ force: false }).catch((err) => {
      console.error('Auto sync error:', err.message);
    });

    const inspect = Date.now() - lastInspection > 5 * 60000;
    if (inspect) lastInspection = Date.now();
    const [metaSnap, ghRuns] = await Promise.all([
      db.collection('watchMeta').doc('latest').get(),
      fetchJsonSafe(
        `https://api.github.com/repos/${GH_REPO}/actions/runs?per_page=8`,
        7000
      ).catch(() => null),
      inspect && db.collection('jobs').select('url', 'availability').get()
        .then(snap => inspectOldest(snap.docs)).catch(() => {}),
    ]);

    const recentWorkflows = Array.isArray(ghRuns?.workflow_runs)
      ? ghRuns.workflow_runs.map((r) => ({
          id: r.id,
          name: r.name,
          status: r.status,
          conclusion: r.conclusion,
          event: r.event,
          createdAt: r.created_at,
          updatedAt: r.updated_at,
          url: r.html_url,
        }))
      : [];

    res.json({
      meta: metaSnap.exists ? metaSnap.data() : null,
      repo: GH_REPO,
      recentWorkflows,
    });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Authenticated manual catalog sync
app.post('/api/watch/sync', verifyBearerUser, async (req, res) => {
  try {
    const result = await syncCatalogToFirestore({ force: true });
    const runDoc = {
      ownerId: req.user.uid,
      action: 'sync_catalog',
      status: 'success',
      jobsCount: Number(result.count || 0),
      message: `${result.count} offres synchronisées (${result.sourceUsed === 'seed' ? 'copie locale' : 'flux en direct'}).`,
      createdAt: new Date().toISOString(),
    };
    await db.collection('watchRuns').add(runDoc);
    res.json({ ok: true, ...result, run: runDoc });
  } catch (err) {
    const runDoc = {
      ownerId: req.user.uid,
      action: 'sync_catalog',
      status: 'error',
      jobsCount: 0,
      message: String(err.message || 'Erreur de synchronisation').slice(0, 480),
      createdAt: new Date().toISOString(),
    };
    await db.collection('watchRuns').add(runDoc).catch(() => {});
    res.status(500).json({ error: err.message });
  }
});

// Authenticated GitHub Actions workflow dispatch (watch or votes) using optional user-provided PAT (never stored server-side)
app.post('/api/watch/dispatch', verifyBearerUser, async (req, res) => {
  const { workflow = 'job_watch.yml', githubToken = '', inputs = {} } = req.body || {};
  const allowedWorkflows = new Set(['job_watch.yml', 'votes.yml']);
  if (!allowedWorkflows.has(workflow)) {
    return res.status(400).json({ error: 'Workflow non autorisé.' });
  }
  const token = String(githubToken || '').trim();
  if (!token) {
    return res.status(400).json({
      error: 'Un jeton GitHub (Actions : Read and write) est requis pour déclencher GitHub Actions.',
    });
  }

  try {
    const resp = await fetch(
      `https://api.github.com/repos/${GH_REPO}/actions/workflows/${workflow}/dispatches`,
      {
        method: 'POST',
        headers: {
          Accept: 'application/vnd.github+json',
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
          'X-GitHub-Api-Version': '2022-11-28',
          'User-Agent': 'NewLife-Watch-WebApp/1.0',
        },
        body: JSON.stringify({
          ref: 'main',
          inputs,
        }),
      }
    );

    if (resp.status !== 204 && !resp.ok) {
      let detail = `GitHub HTTP ${resp.status}`;
      if (resp.status === 401) detail = 'Jeton GitHub invalide ou expiré (401).';
      if (resp.status === 403) detail = 'Permission refusée (403) : active Actions Read & Write.';
      const runDoc = {
        ownerId: req.user.uid,
        action: workflow === 'votes.yml' ? 'dispatch_votes' : 'dispatch_watch',
        status: 'error',
        jobsCount: 0,
        message: detail,
        createdAt: new Date().toISOString(),
      };
      await db.collection('watchRuns').add(runDoc).catch(() => {});
      return res.status(resp.status).json({ error: detail });
    }

    const action = workflow === 'votes.yml' ? 'dispatch_votes' : 'dispatch_watch';
    const message =
      workflow === 'votes.yml'
        ? 'Avis transmis à la veille IA (workflow votes.yml lancé).'
        : `Veille complète lancée sur GitHub Actions (domaine : ${inputs.domain || 'all'}).`;
    const runDoc = {
      ownerId: req.user.uid,
      action,
      status: 'queued',
      jobsCount: 0,
      message,
      createdAt: new Date().toISOString(),
    };
    await db.collection('watchRuns').add(runDoc);
    res.json({ ok: true, run: runDoc });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Authenticated agent application queue (offers in active agent workflow: to_apply, review, approved)
app.get('/api/agent-queue', verifyBearerUser, async (req, res) => {
  try {
    const snap = await db
      .collection('jobInteractions')
      .where('ownerId', '==', req.user.uid)
      .where('status', 'in', ['to_apply', 'review', 'approved'])
      .get();

    const items = snap.docs.map((d) => ({ id: d.id, ...d.data() }));
    items.sort((a, b) => {
      const urgDiff = Number(Boolean(b.urgent)) - Number(Boolean(a.urgent));
      if (urgDiff !== 0) return urgDiff;
      return String(b.updatedAt || '').localeCompare(String(a.updatedAt || ''));
    });

    const enriched = await Promise.all(
      items.map(async (it) => {
        const docId = jobDocId(it.jobUid);
        let live = null;
        try {
          const jobSnap = await db.collection('jobs').doc(docId).get();
          if (jobSnap.exists) live = jobSnap.data();
        } catch {
          live = null;
        }
        return {
          interactionId: it.id,
          jobUid: it.jobUid,
          jobDocId: docId,
          status: it.status || 'to_apply',
          urgent: Boolean(it.urgent),
          title: live?.title || it.jobTitle || '',
          company: live?.company || it.jobCompany || '',
          location: live?.location || it.jobLocation || '',
          zone: live?.zone || it.jobZone || '',
          track: live?.track || it.jobTrack || 'startups',
          url: live?.url || it.jobUrl || '',
          source: live?.source || '',
          compensation: live?.compensation || '',
          contract: live?.duration_or_contract || '',
          remote: Boolean(live?.remote),
          chancePct: Number(live?.chance_pct ?? it.jobChancePct ?? 0),
          summaryFr: live?.summary_fr || '',
          instructions: String(it.notes || '').trim(),
          applicationPack: it.applicationPack || null,
          updatedAt: it.updatedAt || '',
        };
      })
    );

    res.json({
      count: enriched.length,
      urgentCount: enriched.filter((it) => it.urgent).length,
      generatedAt: new Date().toISOString(),
      queue: enriched,
    });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

// Serve static built frontend
const distDir = path.join(__dirname, 'dist');
app.use('/assets', (req, res, next) => {
  res.vary('Accept-Encoding');
  if (/^\/[\w.-]+\.(js|css)$/.test(req.path) && req.headers['accept-encoding'] &&
      req.acceptsEncodings('gzip', 'identity') === 'gzip' &&
      fs.existsSync(path.join(distDir, 'assets', req.path + '.gz'))) {
    res.type(path.extname(req.path));
    res.set('Content-Encoding', 'gzip');
    req.url = req.path + '.gz';
  }
  next();
}, express.static(path.join(distDir, 'assets'), { immutable: true, maxAge: '1y' }));
app.use(express.static(distDir));
app.get('*', (_req, res) => {
  const indexFile = path.join(distDir, 'index.html');
  if (fs.existsSync(indexFile)) {
    res.sendFile(indexFile);
  } else {
    res.status(503).send('Application en cours de compilation.');
  }
});

const port = Number(process.env.PORT || 8080);
const host = process.env.K_SERVICE ? '0.0.0.0' : '127.0.0.1';

app.listen(port, host, () => {
  console.log(`NewLife Web App listening at http://localhost:${port}`);
  // Perform initial sync on boot so Firestore catalog is always populated
  syncCatalogToFirestore({ force: false }).catch((err) => {
    console.warn('Initial catalog sync deferred:', err.message);
  });
});
