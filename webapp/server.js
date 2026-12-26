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
const LIVE_JOBS_URL =
  process.env.NEWLIFE_JOBS_URL || 'https://franclod.github.io/newlife-watch/jobs.json';
const LIVE_PREFS_URL =
  process.env.NEWLIFE_PREFS_URL ||
  `https://raw.githubusercontent.com/${GH_REPO}/main/state/preferences_profile.json`;
const LIVE_VOTES_URL =
  process.env.NEWLIFE_VOTES_URL || 'https://franclod.github.io/newlife-watch/votes.json';
const SEED_JOBS_PATH = path.join(__dirname, 'seed', 'jobs.json');
const FALLBACK_DOCS_JOBS_PATH = path.join(__dirname, '..', 'docs', 'jobs.json');

const AUTO_SYNC_INTERVAL_MS = 15 * 60 * 1000;
let lastSyncAttemptMs = 0;
let syncInFlight = null;

export function jobDocId(uid) {
  return crypto.createHash('sha1').update(String(uid)).digest('hex').slice(0, 20);
}

async function fetchJsonSafe(url, timeoutMs = 12000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(url, {
      signal: controller.signal,
      headers: { Accept: 'application/json', 'User-Agent': 'NewLife-Watch-WebApp/1.0' },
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

async function syncCatalogToFirestore({ force = false } = {}) {
  if (syncInFlight) return syncInFlight;
  const now = Date.now();
  if (!force && now - lastSyncAttemptMs < AUTO_SYNC_INTERVAL_MS) {
    return { skipped: true };
  }
  lastSyncAttemptMs = now;

  syncInFlight = (async () => {
    const syncedAt = new Date().toISOString();
    let payload = null;
    let sourceUsed = LIVE_JOBS_URL;

    try {
      payload = await fetchJsonSafe(`${LIVE_JOBS_URL}?v=${Date.now()}`);
    } catch (err) {
      console.warn('Live jobs feed unreachable, falling back to local seed:', err.message);
      payload = loadLocalSeedJobs();
      sourceUsed = 'seed';
    }

    if (!payload || !Array.isArray(payload.jobs)) {
      throw new Error('Flux offres invalide ou indisponible.');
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

    // Check whether catalog actually changed before rewriting all job docs
    const metaRef = db.collection('watchMeta').doc('latest');
    const existingMetaSnap = await metaRef.get();
    const existingMeta = existingMetaSnap.exists ? existingMetaSnap.data() : null;
    const incomingGeneratedAt = String(payload.generated_at || syncedAt);
    const existingJobsCountSnap = await db.collection('jobs').limit(1).get();
    const needsJobWrite =
      force ||
      existingJobsCountSnap.empty ||
      !existingMeta ||
      existingMeta.generatedAt !== incomingGeneratedAt ||
      Number(existingMeta.count || 0) !== jobs.length;

    if (needsJobWrite) {
      const existingSnap = await db.collection('jobs').select('uid').get();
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
          ops.push({ type: 'delete', ref: docSnap.ref });
        }
      }

      const CHUNK = 400;
      for (let i = 0; i < ops.length; i += CHUNK) {
        const batch = db.batch();
        for (const op of ops.slice(i, i + CHUNK)) {
          if (op.type === 'set') batch.set(op.ref, op.data);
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
    await metaRef.set(metaDoc, { merge: true });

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

app.get('/api/health', (_req, res) => {
  res.json({ ok: true, time: new Date().toISOString() });
});

// Trigger background sync if stale when users check status
app.get('/api/watch/status', async (_req, res) => {
  try {
    syncCatalogToFirestore({ force: false }).catch((err) => {
      console.error('Background sync error:', err.message);
    });

    const [metaSnap, ghRuns] = await Promise.all([
      db.collection('watchMeta').doc('latest').get(),
      fetchJsonSafe(
        `https://api.github.com/repos/${GH_REPO}/actions/runs?per_page=8`,
        7000
      ).catch(() => null),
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

// Serve static built frontend
const distDir = path.join(__dirname, 'dist');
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
