import { approvalStatus, inTracking } from './applicationFlow';
import React, { lazy, Suspense, useLayoutEffect, useEffect, useMemo, useRef, useState } from 'react';
import { onAuthStateChanged } from 'firebase/auth';
import {
  collection,
  doc,
  getDocsFromServer,
  onSnapshot,
  query,
  setDoc,
  updateDoc,
  where,
} from 'firebase/firestore';
import {
  BarChart3,
  Compass,
  ExternalLink,
  LogIn,
  LogOut,
  Radio,
  RefreshCw,
  Search,
  Send,
  SlidersHorizontal,
  Star,
} from 'lucide-react';
import {
  POPUP_FALLBACK_CODES,
  auth,
  db,
  getStandaloneUrl,
  isEmbeddedPreview,
  normalizeLocalhostIfNeeded,
  signInWithGoogle,
  signOutUser,
} from './firebase.js';
import {
  DOMAIN_DEFS,
  TRACK_CLEAN,
  daysAgo,
  formatDateTime,
  stripLeadingSymbols,
} from './constants.js';
import OfferCard from './components/OfferCard.jsx';
const OfferDetailView = lazy(() => import('./components/OfferDetailView.jsx'));
const PipelineView = lazy(() => import('./components/PipelineView.jsx'));
const AnalyticsAIView = lazy(() => import('./components/AnalyticsAIView.jsx'));
const WatchControlView = lazy(() => import('./components/WatchControlView.jsx'));

const NAV_ITEMS = [
  { id: 'offers', label: 'Offres', mobileLabel: 'Offres', icon: Compass },
  { id: 'pipeline', label: 'Candidatures', mobileLabel: 'Agent', icon: Send },
  { id: 'favorites', label: 'Favoris', mobileLabel: 'Favoris', icon: Star },
  { id: 'analytics', label: 'Stats & IA', mobileLabel: 'Stats', icon: BarChart3 },
  { id: 'watch', label: 'Veille', mobileLabel: 'Veille', icon: Radio },
];

function BrandLogo({ size = 28 }) {
  return (
    <svg
      className="brand-logo"
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
    >
      <rect width="64" height="64" rx="16" fill="#136647" />
      <path
        d="M17.5 44V21L41.5 44V20.5"
        stroke="#FFFFFF"
        strokeWidth="5.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M35.5 25.5L41.5 19.5L47.5 25.5"
        stroke="#A7E8CB"
        strokeWidth="5.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [authReady, setAuthReady] = useState(false);
  const [authFallbackUrl, setAuthFallbackUrl] = useState('');
  const [authError, setAuthError] = useState('');

  const [jobs, setJobs] = useState([]);
  const [jobsLoaded, setJobsLoaded] = useState(false);
  const [meta, setMeta] = useState(null);
  const [watchStatus, setWatchStatus] = useState(null);

  const [interactions, setInteractions] = useState({});
  const [watchRuns, setWatchRuns] = useState([]);
  const [userSettings, setUserSettings] = useState(null);

  // Unified 5-tab navigation + sub-view inside Offres
  const [activeTab, setActiveTab] = useState('offers');
  const [offersView, setOffersView] = useState('match'); // 'match' | 'recent' | 'all'
  const [recentDays, setRecentDays] = useState(7);
  const [matchMin, setMatchMin] = useState(70);

  // Offer search & filters
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState('chance');
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [selectedZones, setSelectedZones] = useState([]);
  const [selectedDomains, setSelectedDomains] = useState([]);
  const [selectedTracks, setSelectedTracks] = useState([]);
  const [remoteOnly, setRemoteOnly] = useState(false);
  const [includeExpired, setIncludeExpired] = useState(false);
  const [salaryOnly, setSalaryOnly] = useState(false);
  const [likedOnly, setLikedOnly] = useState(false);

  const [selectedJob, setSelectedJob] = useState(null);
  const [syncingCatalog, setSyncingCatalog] = useState(false);
  const [dispatchingWatch, setDispatchingWatch] = useState(false);
  const [pushingVotes, setPushingVotes] = useState(false);
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);

  const [historyOpen, setHistoryOpen] = useState(false);
  const [history, setHistory] = useState(null);
  const [historyError, setHistoryError] = useState(false);
  const [historyVersion, setHistoryVersion] = useState(0);
  const listY = useRef(0);

  useEffect(() => {
    if (!user || activeTab !== 'favorites') return;
    const controller = new AbortController();
    setHistoryError(false);
    user.getIdToken().then(token => fetch(historyOpen ? '/api/favorites?log=1' : '/api/favorites', {
      headers: { Authorization: `Bearer ${token}` }, signal: controller.signal,
    })).then(response => {
      if (!response.ok) throw Error();
      return response.json();
    }).then(data => {
      if (!controller.signal.aborted) setHistory(data);
    }).catch(() => {
      if (!controller.signal.aborted) setHistoryError(true);
    });
    return () => controller.abort();
  }, [activeTab, user, historyVersion, historyOpen]);

  useLayoutEffect(() => {
    if (selectedJob) window.scrollTo(0, 0);
    else window.scrollTo(0, listY.current);
  }, [selectedJob, activeTab]);

  useEffect(() => {
    function back() {
      setSelectedJob(null);
    }
    const previous = window.history.scrollRestoration;
    window.history.scrollRestoration = 'manual';
    window.addEventListener('popstate', back);
    return () => {
      window.history.scrollRestoration = previous;
      window.removeEventListener('popstate', back);
    };
  }, []);

  function closeOffer() {
    if (window.history.state?.newlifeOffer) window.history.back();
    else setSelectedJob(null);
  }

  function openOfferDetail(job) {
    if (!selectedJob) {
      listY.current = window.scrollY;
      window.history.pushState({ newlifeOffer: true }, '');
    }
    setSelectedJob(job);
    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  const [pipelinePage, setPipelinePage] = useState('files');

  function switchTab(tabId, page = 'files') {
    if (tabId === 'pipeline') setPipelinePage(page);
    if (selectedJob && tabId === activeTab) return closeOffer();
    if (selectedJob && window.history.state?.newlifeOffer) window.history.back();
    listY.current = 0;
    setHistoryOpen(false);
    setSelectedJob(null);
    setActiveTab(tabId);
    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  useEffect(() => {
    normalizeLocalhostIfNeeded();
    if (isEmbeddedPreview()) {
      setAuthFallbackUrl(getStandaloneUrl());
    }
  }, []);

  function showToast(message, actionLabel = '', onAction = null) {
    clearTimeout(toastTimerRef.current);
    setToast({ message, actionLabel, onAction });
    toastTimerRef.current = setTimeout(() => setToast(null), 4800);
  }

  function reportFirestoreError(error, writing = false) {
    console.error('Firestore', error?.code || 'unknown');
    showToast(writing
      ? 'Enregistrement impossible. Vérifie ta connexion et réessaie.'
      : 'Chargement incomplet. Vérifie ta connexion et recharge la page.');
  }

  // Public catalog listeners (jobs + watchMeta/latest) + backend status check
  useEffect(() => {
    const unsubJobs = onSnapshot(
      collection(db, 'jobs'),
      (snap) => {
        const list = snap.docs.map((d) => ({ _docId: d.id, ...d.data() }));
        setJobs(list);
        setJobsLoaded(true);
      },
      (err) => {
        setJobsLoaded(true);
        reportFirestoreError(err);
      }
    );

    const unsubMeta = onSnapshot(
      doc(db, 'watchMeta', 'latest'),
      (snap) => {
        if (snap.exists()) setMeta(snap.data());
      },
      (err) => reportFirestoreError(err)
    );

    fetch('/api/watch/status')
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data) setWatchStatus(data);
      })
      .catch(() => {});

    return () => {
      unsubJobs();
      unsubMeta();
    };
  }, []);

  // Auth-gated private listeners (jobInteractions, watchRuns, userSettings)
  useEffect(() => {
    let unsubInteractions = null;
    let unsubRuns = null;
    let unsubSettings = null;

    const unsubAuth = onAuthStateChanged(auth, (currentUser) => {
      unsubInteractions?.();
      unsubRuns?.();
      unsubSettings?.();
      unsubInteractions = null;
      unsubRuns = null;
      unsubSettings = null;

      setUser(currentUser);
      setAuthReady(true);

      setHistory(null);
      setHistoryOpen(false);
      setInteractions({});
      setWatchRuns([]);
      setUserSettings(null);
      setMatchMin(70);
      setRecentDays(7);
      setSortBy('chance');
      if (!currentUser) setSelectedJob(null);
      setToast(null);
      if (!currentUser) return;

      const qInteractions = query(
        collection(db, 'jobInteractions'),
        where('ownerId', '==', currentUser.uid)
      );
      unsubInteractions = onSnapshot(
        qInteractions,
        (snap) => {
          const map = {};
          snap.forEach((docSnap) => {
            const data = docSnap.data();
            if (data?.jobUid) {
              map[data.jobUid] = { ...data, id: docSnap.id };
            }
          });
          setInteractions(map);
        },
        (err) => reportFirestoreError(err)
      );

      const qRuns = query(
        collection(db, 'watchRuns'),
        where('ownerId', '==', currentUser.uid)
      );
      unsubRuns = onSnapshot(
        qRuns,
        (snap) => {
          const list = snap.docs
            .map((d) => ({ id: d.id, ...d.data() }))
            .sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || '')));
          setWatchRuns(list);
        },
        (err) => reportFirestoreError(err)
      );

      unsubSettings = onSnapshot(
        doc(db, 'userSettings', currentUser.uid),
        (snap) => {
          if (snap.exists()) {
            const cfg = snap.data();
            setUserSettings(cfg);
            if (typeof cfg.minMatchThreshold === 'number') setMatchMin(cfg.minMatchThreshold);
            if (typeof cfg.defaultRecentDays === 'number') setRecentDays(cfg.defaultRecentDays);
            if (cfg.defaultSort) setSortBy(cfg.defaultSort);
          } else {
            setUserSettings(null);
          }
        },
        (err) => reportFirestoreError(err)
      );
    });

    return () => {
      unsubAuth();
      unsubInteractions?.();
      unsubRuns?.();
      unsubSettings?.();
    };
  }, []);

  async function ensureSignedIn() {
    if (auth.currentUser) return auth.currentUser;
    setAuthError('');
    try {
      const signed = await signInWithGoogle();
      return signed;
    } catch (err) {
      const code = err?.code || '';
      if (POPUP_FALLBACK_CODES.has(code) || isEmbeddedPreview()) {
        setAuthFallbackUrl(getStandaloneUrl());
        setAuthError(
          'La fenêtre de connexion Google a été bloquée ou annulée. Ouvre l’application dans un onglet navigateur complet pour te connecter.'
        );
      } else {
        setAuthError(err?.message || 'Connexion impossible.');
      }
      return null;
    }
  }

  async function upsertInteraction(job, patch) {
    const activeUser = await ensureSignedIn();
    if (!activeUser || (user && activeUser.uid !== user.uid)) return false;

    let existing = interactions[job.uid];
    if (existing?.ownerId !== activeUser.uid) existing = null;

    // A login popup can resolve before the first private snapshot arrives.
    // Read by owner and job rather than assuming a missing local row is new.
    if (!existing) {
      try {
        const matches = await getDocsFromServer(query(
          collection(db, 'jobInteractions'),
          where('ownerId', '==', activeUser.uid),
          where('jobUid', '==', String(job.uid).slice(0, 200))
        ));
        const match = matches.docs[0];
        if (match) existing = { ...match.data(), id: match.id };
      } catch (err) {
        reportFirestoreError(err, true);
        return false;
      }
    }
    if (auth.currentUser?.uid !== activeUser.uid) return false;
    if (!existing && !job._docId) {
      showToast('Cette candidature est introuvable. Recharge la page.');
      return false;
    }
    if (patch.status === 'applied' && existing?.status !== 'applied') {
      if (!window.confirm(
        `${job.company} — ${job.title}\n\nLe portail ou un e-mail confirme-t-il le dépôt ? OK enregistre ta déclaration dans le suivi. Aucun document ne sera envoyé. En cas de doute, annule.`
      )) return false;
      patch = { ...patch, appliedAt: patch.appliedAt || new Date().toISOString().slice(0, 10) };
    } else if (['none', 'to_apply', 'review', 'approved', 'manual_submit'].includes(patch.status)) {
      patch = { ...patch, appliedAt: '' };
    }
    if (patch.favorite !== undefined) {
      try {
        const token = await activeUser.getIdToken();
        const response = await fetch('/api/favorites', {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
          body: JSON.stringify({ jobUid: job.uid, interactionId: existing?.id,
            favorite: patch.favorite, hidden: patch.hidden }),
        });
        if (!response.ok) throw Error();
        setHistoryVersion(n => n + 1);
        return true;
      } catch (error) {
        reportFirestoreError(error, true);
        return false;
      }
    }
    const interactionId = existing?.id || `${activeUser.uid}_${job._docId}`;
    const ref = doc(db, 'jobInteractions', interactionId);
    existing ||= {};

    const nextDoc = {
      ownerId: activeUser.uid,
      jobUid: String(job.uid || '').slice(0, 200),
      jobTitle: String(job.title || existing.jobTitle || '').slice(0, 300),
      jobCompany: String(job.company || existing.jobCompany || '').slice(0, 180),
      jobLocation: String(job.location || existing.jobLocation || '').slice(0, 200),
      jobUrl: String(job.url || existing.jobUrl || '').slice(0, 600),
      jobZone: String(job.zone || existing.jobZone || '').slice(0, 100),
      jobTrack: String(job.track || existing.jobTrack || 'startups').slice(0, 40),
      jobChancePct: Number.isFinite(Number(job.chance_pct))
        ? Number(job.chance_pct)
        : Number(existing.jobChancePct || 0),
      vote: patch.vote !== undefined ? patch.vote : existing.vote || '',
      voteReason: patch.voteReason !== undefined ? patch.voteReason : existing.voteReason || '',
      favorite: patch.favorite !== undefined ? Boolean(patch.favorite) : Boolean(existing.favorite),
      hidden: patch.hidden !== undefined ? Boolean(patch.hidden) : Boolean(existing.hidden),
      status: patch.status !== undefined ? patch.status : existing.status || 'none',
      urgent: patch.urgent !== undefined ? Boolean(patch.urgent) : Boolean(existing.urgent),
      notes: patch.notes !== undefined ? String(patch.notes).slice(0, 4000) : existing.notes || '',
      appliedAt:
        patch.appliedAt !== undefined
          ? String(patch.appliedAt).slice(0, 40)
          : existing.appliedAt || '',
      updatedAt: new Date().toISOString(),
    };

    const nextPack = patch.applicationPack;
    if (nextPack && typeof nextPack === 'object') {
      nextDoc.applicationPack = {
        lang: nextPack.lang === 'en' ? 'en' : 'fr',
        cvSummary: String(nextPack.cvSummary || '').slice(0, 1500),
        cvHtml: String(nextPack.cvHtml || '').slice(0, 40000),
        cvFilename: String(nextPack.cvFilename || '').slice(0, 160),
        coverLetter: String(nextPack.coverLetter || '').slice(0, 6000),
        lmFilename: String(nextPack.lmFilename || '').slice(0, 160),
        revisionMemo: String(nextPack.revisionMemo || '').slice(0, 4000),
        portalNote: String(nextPack.portalNote || '').slice(0, 600),
        generatedAt: String(nextPack.generatedAt || '').slice(0, 50),
        approvedAt: String(nextPack.approvedAt || '').slice(0, 50),
      };
    }

    try {
      if (existing.id) {
        // Never send stale notes, votes or application files from another tab.
        const changes = { updatedAt: nextDoc.updatedAt };
        for (const key of Object.keys(patch)) {
          if (patch[key] !== undefined && key in nextDoc) changes[key] = nextDoc[key];
        }
        await updateDoc(ref, changes);
      } else {
        await setDoc(ref, nextDoc);
      }
      return true;
    } catch (err) {
      reportFirestoreError(err, true);
      return false;
    }
  }

  async function handleVote(job, clicked) {
    const current = interactions[job.uid]?.vote || '';
    const nextVote = current === clicked ? '' : clicked;
    const ok = await upsertInteraction(job, {
      vote: nextVote,
      voteReason: nextVote === 'down' ? interactions[job.uid]?.voteReason || '' : '',
    });
    if (ok && nextVote) {
      showToast(nextVote === 'up' ? 'Avis positif enregistré' : 'Offre écartée');
    }
  }

  async function handleVoteReason(job, reasonCode) {
    const current = interactions[job.uid]?.voteReason || '';
    const nextReason = current === reasonCode ? '' : reasonCode;
    await upsertInteraction(job, { vote: 'down', voteReason: nextReason });
  }

  async function handleToggleFavorite(job) {
    const nextFav = !interactions[job.uid]?.favorite;
    const ok = await upsertInteraction(job, { favorite: nextFav });
    if (ok) {
      showToast(nextFav ? 'Ajoutée aux favoris' : 'Retirée des favoris');
    }
  }

  async function handleToggleAgentQueue(job) {
    const currentStatus = interactions[job.uid]?.status || 'none';
    if (currentStatus !== 'none' && currentStatus !== 'to_apply') {
      switchTab('pipeline', inTracking(currentStatus) ? 'tracking' : 'files');
      return;
    }
    const currentlyQueued = currentStatus === 'to_apply';
    const nextStatus = currentlyQueued ? 'none' : 'to_apply';
    const ok = await upsertInteraction(job, {
      status: nextStatus,
      urgent: false,
    });
    if (ok) {
      if (currentlyQueued) {
        showToast('Retirée de la sélection');
      } else {
        showToast('Offre sélectionnée pour préparation', 'Voir', () => switchTab('pipeline'));
      }
    }
  }

  async function handleApproveApplication(job, { coverLetter }) {
    const existingPack = interactions[job.uid]?.applicationPack || {};
    const ok = await upsertInteraction(job, {
      status: approvalStatus(job),
      urgent: false,
      applicationPack: {
        ...existingPack,
        coverLetter: String(coverLetter ?? existingPack.coverLetter ?? '').slice(0, 6000),
        approvedAt: new Date().toISOString(),
      },
    });
    if (ok) {
      showToast('Dossier validé. Dépôt à effectuer en haut de page.');
      window.scrollTo(0, 0);
    }
  }

  async function handleApproveAllApplications(entries) {
    let count = 0;
    for (const { item, job, coverLetter } of entries) {
      const existingPack = item.applicationPack || {};
      const ok = await upsertInteraction(job, {
        status: approvalStatus(job),
        urgent: false,
        applicationPack: {
          ...existingPack,
          coverLetter: coverLetter ?? existingPack.coverLetter,
          approvedAt: new Date().toISOString(),
        },
      });
      if (ok) count += 1;
    }
    if (count < entries.length) {
      showToast(`${count} sur ${entries.length} dossiers validés. Vérifie les dossiers restants.`);
    } else if (count > 0) {
      showToast(`${count} dossier${count > 1 ? 's' : ''} validé${count > 1 ? 's' : ''} — aucun envoi effectué`);
      window.scrollTo(0, 0);
    }
  }

  async function handleHide(job) {
    const favorite = Boolean(interactions[job.uid]?.favorite);
    const ok = await upsertInteraction(job, { hidden: true, favorite: false });
    if (ok) {
      showToast('Offre masquée', 'Annuler', () => {
        upsertInteraction(job, { hidden: false, favorite });
      });
    }
  }

  async function handleRestoreHidden() {
    const hiddenEntries = Object.values(interactions).filter((it) => it.hidden);
    for (const entry of hiddenEntries) {
      const liveJob = jobsByUid.get(entry.jobUid) || { uid: entry.jobUid };
      const restored = await upsertInteraction(liveJob, { hidden: false });
      if (!restored) return;
    }
    showToast('Offres masquées réaffichées');
  }

  async function handleStatusChange(job, nextStatus) {
    const resetUrgent = !['to_apply', 'review', 'approved'].includes(nextStatus);
    const ok = await upsertInteraction(job, {
      status: nextStatus,
      ...(resetUrgent ? { urgent: false } : {}),
    });
    if (ok) {
      showToast(
        nextStatus === 'applied' ? 'Dépôt déclaré dans Suivi' :
        nextStatus === 'none' ? 'Offre retirée du suivi' : 'Statut de candidature mis à jour'
      );
    }
  }

  async function handleSavePipelineAndNotes(job, { status, notes, appliedAt, urgent }) {
    const ok = await upsertInteraction(job, {
      status,
      notes,
      appliedAt,
      ...(urgent !== undefined ? { urgent } : {}),
    });
    if (ok) {
      showToast('Consigne et suivi enregistrés');
    }
  }

  async function handleSaveSettings(newSettings) {
    const activeUser = await ensureSignedIn();
    if (!activeUser) return;
    const payload = {
      ownerId: activeUser.uid,
      enabledTracks: newSettings.enabledTracks,
      minMatchThreshold: Number(newSettings.minMatchThreshold),
      defaultRecentDays: Number(newSettings.defaultRecentDays),
      defaultSort: newSettings.defaultSort,
      updatedAt: new Date().toISOString(),
    };
    try {
      await setDoc(doc(db, 'userSettings', activeUser.uid), payload);
      showToast('Préférences enregistrées');
    } catch (err) {
      reportFirestoreError(err, true);
    }
  }

  async function handleSyncCatalog() {
    const activeUser = await ensureSignedIn();
    if (!activeUser) return;
    setSyncingCatalog(true);
    try {
      const idToken = await activeUser.getIdToken();
      const resp = await fetch('/api/watch/sync', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${idToken}`,
          'Content-Type': 'application/json',
        },
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      showToast(`${data.count} offres synchronisées`);
      fetch('/api/watch/status')
        .then((r) => (r.ok ? r.json() : null))
        .then((st) => st && setWatchStatus(st))
        .catch(() => {});
    } catch (err) {
      showToast(`Erreur synchro : ${err.message}`);
    } finally {
      setSyncingCatalog(false);
    }
  }

  async function handleDispatchWatch({ githubToken, inputs }) {
    const activeUser = await ensureSignedIn();
    if (!activeUser) return;
    setDispatchingWatch(true);
    try {
      const idToken = await activeUser.getIdToken();
      const resp = await fetch('/api/watch/dispatch', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${idToken}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          workflow: 'job_watch.yml',
          githubToken,
          inputs,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      showToast('Veille lancée sur GitHub Actions');
    } catch (err) {
      showToast(err.message);
    } finally {
      setDispatchingWatch(false);
    }
  }

  async function handlePushVotesToWatch() {
    const activeUser = await ensureSignedIn();
    if (!activeUser) return;
    const token = window.prompt(
      'Colle ton jeton GitHub (Actions : Read and write) pour transmettre tes avis à la veille IA :'
    );
    if (!token || !token.trim()) return;

    const delta = {};
    for (const it of Object.values(interactions)) {
      if (it.vote === 'up') delta[it.jobUid] = 'up';
      else if (it.vote === 'down') {
        delta[it.jobUid] = it.voteReason ? { vote: 'down', reason: it.voteReason } : 'down';
      }
    }
    if (Object.keys(delta).length === 0) {
      showToast('Aucun avis à transmettre');
      return;
    }

    setPushingVotes(true);
    try {
      const idToken = await activeUser.getIdToken();
      const resp = await fetch('/api/watch/dispatch', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${idToken}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          workflow: 'votes.yml',
          githubToken: token.trim(),
          inputs: { app_votes: JSON.stringify(delta) },
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      showToast(`${Object.keys(delta).length} avis envoyés à la veille IA`);
    } catch (err) {
      showToast(err.message);
    } finally {
      setPushingVotes(false);
    }
  }

  const jobsByUid = useMemo(() => {
    const map = new Map();
    for (const j of jobs) map.set(j.uid, j);
    return map;
  }, [jobs]);

  const allowedTracksSet = useMemo(() => {
    if (userSettings?.enabledTracks?.length) {
      return new Set(userSettings.enabledTracks);
    }
    return null;
  }, [userSettings]);

  const visibleCatalog = useMemo(() => {
    return jobs.filter((j) => {
      if (interactions[j.uid]?.hidden || (!includeExpired && j.availability?.expired)) return false;
      if (allowedTracksSet && !allowedTracksSet.has(j.track)) return false;
      return true;
    });
  }, [jobs, interactions, allowedTracksSet, includeExpired]);

  const matchCount = useMemo(
    () => visibleCatalog.filter((j) => (j.chance_pct || 0) >= matchMin).length,
    [visibleCatalog, matchMin]
  );

  const recentCount = useMemo(
    () => visibleCatalog.filter((j) => daysAgo(j.first_seen) <= recentDays).length,
    [visibleCatalog, recentDays]
  );

  const filteredOffers = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = visibleCatalog.filter((j) => {
      if (offersView === 'match' && (j.chance_pct || 0) < matchMin) return false;
      if (offersView === 'recent' && daysAgo(j.first_seen) > recentDays) return false;
      if (selectedZones.length && !selectedZones.includes(j.zone)) return false;
      if (selectedTracks.length && !selectedTracks.includes(j.track)) return false;
      if (remoteOnly && !j.remote) return false;
      if (salaryOnly && !(j.compensation && String(j.compensation).trim())) return false;
      if (likedOnly && interactions[j.uid]?.vote !== 'up') return false;
      if (selectedDomains.length) {
        const keys = j.domain_keys || [];
        if (!selectedDomains.some((k) => keys.includes(k))) return false;
      }
      if (q) {
        const hay = [
          j.title,
          j.company,
          j.location,
          j.zone,
          j.primary_domain,
          j.company_tag,
          j.summary_fr,
          ...(j.fit_reasons || []),
          ...(j.matched_keywords || []),
        ]
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (sortBy === 'chance') {
      list.sort((a, b) => (b.chance_pct || 0) - (a.chance_pct || 0) || b.score - a.score);
    } else if (sortBy === 'date') {
      list.sort(
        (a, b) =>
          new Date(b.first_seen || 0) - new Date(a.first_seen || 0) ||
          (b.chance_pct || 0) - (a.chance_pct || 0)
      );
    } else if (sortBy === 'zone') {
      list.sort(
        (a, b) =>
          stripLeadingSymbols(a.zone).localeCompare(stripLeadingSymbols(b.zone)) ||
          (b.chance_pct || 0) - (a.chance_pct || 0)
      );
    } else if (sortBy === 'domain') {
      list.sort(
        (a, b) =>
          stripLeadingSymbols(a.primary_domain).localeCompare(
            stripLeadingSymbols(b.primary_domain)
          ) || (b.chance_pct || 0) - (a.chance_pct || 0)
      );
    } else {
      list.sort((a, b) => b.score - a.score);
    }
    return list;
  }, [
    visibleCatalog,
    offersView,
    matchMin,
    recentDays,
    search,
    selectedZones,
    selectedDomains,
    selectedTracks,
    remoteOnly,
    salaryOnly,
    likedOnly,
    sortBy,
    interactions,
  ]);

  const favoriteList = useMemo(() => {
    return Object.values(interactions).filter(it => it.favorite).map(it =>
      jobsByUid.get(it.jobUid) || {
        uid: it.jobUid, title: it.jobTitle, company: it.jobCompany,
        location: it.jobLocation, track: it.jobTrack, zone: it.jobZone,
        chance_pct: it.jobChancePct, url: it.jobUrl, archived: true,
        availability: history?.archived?.[it.jobUid],
      }
    ).sort((a,b) => Number(!!a.availability?.expired) - Number(!!b.availability?.expired)
      || (b.chance_pct || 0) - (a.chance_pct || 0));
  }, [jobsByUid, interactions, history]);

  const hiddenCount = useMemo(
    () => Object.values(interactions).filter((it) => it.hidden).length,
    [interactions]
  );

  const agentQueueCount = useMemo(
    () =>
      Object.values(interactions).filter((it) =>
        ['to_apply', 'review', 'approved', 'manual_submit'].includes(it.status)
      ).length,
    [interactions]
  );

  const pipelineTotalCount = useMemo(
    () => Object.values(interactions).filter((it) => it.status && it.status !== 'none').length,
    [interactions]
  );

  const availableZones = useMemo(
    () => [...new Set(jobs.map((j) => j.zone).filter(Boolean))],
    [jobs]
  );

  function toggleArrayItem(setter, val) {
    setter((prev) => (prev.includes(val) ? prev.filter((x) => x !== val) : [...prev, val]));
  }

  function resetOfferFilters() {
    setSearch('');
    setSortBy(userSettings?.defaultSort || 'chance');
    setSelectedZones([]);
    setSelectedDomains([]);
    setSelectedTracks([]);
    setRemoteOnly(false);
    setSalaryOnly(false);
    setIncludeExpired(false);
    setLikedOnly(false);
  }

  const activeFilterCount =
    selectedZones.length +
    selectedDomains.length +
    selectedTracks.length +
    (remoteOnly ? 1 : 0) +
    (salaryOnly ? 1 : 0) +
    (includeExpired ? 1 : 0) +
    (likedOnly ? 1 : 0);

  const pageMeta = {
    offers: {
      title: 'Offres',
      sub: 'France, DOM-TOM & V.I.E — sélectionne celles à confier à l’agent.',
    },
    pipeline: {
      title: 'Candidatures',
      sub: 'Valider un dossier prépare le dépôt. Aucun envoi automatique.',
    },
    favorites: {
      title: 'Favoris',
      sub: 'Offres enregistrées sur ton compte.',
    },
    analytics: {
      title: 'Stats & IA',
      sub: 'Répartition du catalogue et préférences apprises.',
    },
    watch: {
      title: 'Veille',
      sub: 'Synchronisation, pistes actives et préférences.',
    },
  }[activeTab];

  function renderOfferList(list, grouped = false) {
    if (!jobsLoaded) {
      return (
        <div className="state-box">
          <p className="state-title">Chargement des offres…</p>
        </div>
      );
    }

    if (list.length === 0) {
      if (activeTab === 'favorites') {
        return (
          <div className="state-box">
            <p className="state-title">Aucun favori enregistré</p>
            <p className="state-desc">
              Clique sur l’étoile d’une offre pour la retrouver ici à tout moment.
            </p>
          </div>
        );
      }
      return (
        <div className="state-box">
          <p className="state-title">Aucune offre ne correspond</p>
          <p className="state-desc">
            Élargis la sélection ou réinitialise tes filtres pour afficher le catalogue complet.
          </p>
          <div style={{ display: 'flex', gap: 8, justifyContent: 'center', flexWrap: 'wrap' }}>
            {offersView !== 'all' && (
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setOffersView('all')}
              >
                Voir toutes les offres
              </button>
            )}
            {(activeFilterCount > 0 || search.trim()) && (
              <button type="button" className="btn-secondary" onClick={resetOfferFilters}>
                Réinitialiser les filtres
              </button>
            )}
          </div>
        </div>
      );
    }

    if (grouped) {
      const groups = [];
      let curKey = null;
      let curItems = [];
      for (const j of list) {
        const g =
          stripLeadingSymbols(sortBy === 'zone' ? j.zone : j.primary_domain) || 'Autres';
        if (g !== curKey) {
          if (curItems.length) groups.push({ title: curKey, items: curItems });
          curKey = g;
          curItems = [j];
        } else {
          curItems.push(j);
        }
      }
      if (curItems.length) groups.push({ title: curKey, items: curItems });

      return groups.map((grp) => (
        <div key={grp.title}>
          <div className="group-head">
            {grp.title} ({grp.items.length})
          </div>
          <div className="sheet">
            {grp.items.map((j) => (
              <OfferCard
                key={j.uid}
                job={j}
                interaction={interactions[j.uid]}
                onVote={handleVote}
                onVoteReason={handleVoteReason}
                onToggleFavorite={handleToggleFavorite}
                onHide={handleHide}
                onToggleAgentQueue={handleToggleAgentQueue}
                onOpenDetail={openOfferDetail}
              />
            ))}
          </div>
        </div>
      ));
    }

    return (
      <div className="sheet">
        {list.map((j) => (
          <OfferCard
            key={j.uid}
            job={j}
            interaction={interactions[j.uid]}
            onVote={handleVote}
            onVoteReason={handleVoteReason}
            onToggleFavorite={handleToggleFavorite}
            onHide={handleHide}
            onToggleAgentQueue={handleToggleAgentQueue}
            onOpenDetail={openOfferDetail}
          />
        ))}
      </div>
    );
  }

  const activeOfferList =
    activeTab === 'offers' ? filteredOffers : activeTab === 'favorites' ? favoriteList : [];

  const selectedIndex = selectedJob
    ? activeOfferList.findIndex((j) => j.uid === selectedJob.uid)
    : -1;

  const liveSelectedJob = selectedJob ? jobsByUid.get(selectedJob.uid) || selectedJob : null;

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark">
            <BrandLogo size={28} />
            <h1 className="brand-name">NewLife</h1>
          </div>
          <p className="brand-sub">
            {meta?.generatedAt ? `Màj ${formatDateTime(meta.generatedAt)}` : 'Veille Ingénieur'}
          </p>
        </div>

        <nav className="sidebar-nav" aria-label="Navigation principale">
          <div className="nav-list">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const badge =
                item.id === 'offers'
                  ? visibleCatalog.length
                  : item.id === 'pipeline'
                  ? agentQueueCount || pipelineTotalCount
                  : item.id === 'favorites'
                  ? favoriteList.length
                  : null;
              const highlightBadge = item.id === 'pipeline' && agentQueueCount > 0;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`nav-item ${activeTab === item.id ? 'is-active' : ''}`}
                  onClick={() => switchTab(item.id)}
                >
                  <span className="nav-item-left">
                    <Icon size={16} />
                    <span>{item.label}</span>
                  </span>
                  {badge !== null && badge > 0 && (
                    <span className={`nav-count ${highlightBadge ? 'is-accent' : ''}`}>
                      {badge}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </nav>

        <div className="sidebar-footer">
          {user ? (
            <div className="user-card">
              <div className="user-info">
                {user.photoURL ? (
                  <img src={user.photoURL} alt="" className="user-avatar" />
                ) : (
                  <span className="user-avatar-fallback">
                    {(user.displayName || user.email || 'U').slice(0, 1).toUpperCase()}
                  </span>
                )}
                <div className="user-meta">
                  <div className="user-name">{user.displayName || 'Mon compte'}</div>
                  <div className="user-state">Synchronisé</div>
                </div>
              </div>
              <button
                type="button"
                className="btn-ghost"
                onClick={signOutUser}
                title="Se déconnecter"
              >
                <LogOut size={15} />
              </button>
            </div>
          ) : (
            <button
              type="button"
              className="btn-primary"
              disabled={!authReady}
              onClick={ensureSignedIn}
            >
              <LogIn size={15} />
              <span>Connexion Google</span>
            </button>
          )}
        </div>
      </aside>

      <div className="main-area">
        <header className="mobile-topbar">
          <div className="brand-mark">
            <BrandLogo size={26} />
            <span className="brand-name">NewLife</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            {user ? (
              <button
                type="button"
                className="btn-ghost"
                onClick={signOutUser}
                title="Se déconnecter"
                aria-label="Se déconnecter"
              >
                <LogOut size={16} />
              </button>
            ) : (
              <button
                type="button"
                className="btn-primary"
                style={{ padding: '5px 10px', fontSize: '0.78rem' }}
                onClick={ensureSignedIn}
              >
                Connexion
              </button>
            )}
          </div>
        </header>

        <main className="content-wrap">
          <Suspense fallback={<p role="status">Chargement…</p>}>
          {liveSelectedJob ? (
            <OfferDetailView
              key={`${user?.uid || 'guest'}:${liveSelectedJob.uid}`}
              job={liveSelectedJob}
              interaction={interactions[liveSelectedJob.uid]}
              currentIndex={selectedIndex}
              totalCount={activeOfferList.length}
              onBack={closeOffer}
              onPrev={() => {
                if (selectedIndex > 0) openOfferDetail(activeOfferList[selectedIndex - 1]);
              }}
              onNext={() => {
                if (selectedIndex >= 0 && selectedIndex < activeOfferList.length - 1) {
                  openOfferDetail(activeOfferList[selectedIndex + 1]);
                }
              }}
              onVote={handleVote}
              onVoteReason={handleVoteReason}
              onToggleFavorite={handleToggleFavorite}
              onHide={handleHide}
              onToggleAgentQueue={handleToggleAgentQueue}
              onSavePipelineAndNotes={handleSavePipelineAndNotes}
            />
          ) : (
            <>
              <div className="page-header">
                <div>
                  <h2 className="page-title">{pageMeta.title}</h2>
                  <p className="page-sub">{pageMeta.sub}</p>
                </div>
                {activeTab === 'offers' && (
                  <div className="page-actions">
                    {agentQueueCount > 0 && (
                      <button
                        type="button"
                        className="btn-accent"
                        onClick={() => switchTab('pipeline')}
                      >
                        <Send size={14} />
                        <span>File agent ({agentQueueCount})</span>
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn-secondary"
                      disabled={syncingCatalog}
                      onClick={handleSyncCatalog}
                      title="Actualiser le catalogue"
                    >
                      <RefreshCw size={14} />
                      <span>{syncingCatalog ? 'Synchro…' : 'Actualiser'}</span>
                    </button>
                  </div>
                )}
              </div>

              {authError && (
                <div className="notice-banner is-error" role="alert">
                  <span>{authError}</span>
                  {authFallbackUrl && (
                    <a
                      className="btn-secondary"
                      href={authFallbackUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <span>Ouvrir dans le navigateur</span>
                      <ExternalLink size={14} />
                    </a>
                  )}
                </div>
              )}

              {!user && authFallbackUrl && !authError && (
                <div className="notice-banner is-warn">
                  <span>Ouvre l’application dans un onglet navigateur pour te connecter.</span>
                  <a
                    className="btn-secondary"
                    href={authFallbackUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <span>Ouvrir dans le navigateur</span>
                    <ExternalLink size={14} />
                  </a>
                </div>
              )}

              {activeTab === 'offers' && (
                <>
                  {/* Unified view tabs + contextual sub-filter */}
                  <div className="controls-bar">
                    <div className="segmented segmented-scroll" role="tablist" aria-label="Vue des offres">
                      <button
                        type="button"
                        className="pill-btn"
                        aria-pressed={offersView === 'match'}
                        onClick={() => setOffersView('match')}
                      >
                        Top Match <span className="pill-n">{matchCount}</span>
                      </button>
                      <button
                        type="button"
                        className="pill-btn"
                        aria-pressed={offersView === 'recent'}
                        onClick={() => setOffersView('recent')}
                      >
                        Récentes <span className="pill-n">{recentCount}</span>
                      </button>
                      <button
                        type="button"
                        className="pill-btn"
                        aria-pressed={offersView === 'all'}
                        onClick={() => setOffersView('all')}
                      >
                        Toutes <span className="pill-n">{visibleCatalog.length}</span>
                      </button>
                    </div>

                    <div className="controls-right">
                      {offersView === 'recent' && (
                        <select
                          className="select-input compact-select"
                          aria-label="Fenêtre de temps"
                          value={recentDays}
                          onChange={(e) => setRecentDays(Number(e.target.value))}
                        >
                          <option value={2}>48 h</option>
                          <option value={7}>7 jours</option>
                          <option value={30}>30 jours</option>
                        </select>
                      )}
                      {offersView === 'match' && (
                        <select
                          className="select-input compact-select"
                          aria-label="Seuil de compatibilité"
                          value={matchMin}
                          onChange={(e) => setMatchMin(Number(e.target.value))}
                        >
                          <option value={70}>≥ 70 %</option>
                          <option value={55}>≥ 55 %</option>
                          <option value={0}>Toutes (≥ 0 %)</option>
                        </select>
                      )}
                      <span className="meta-note">
                        {filteredOffers.length} résultat{filteredOffers.length > 1 ? 's' : ''}
                      </span>
                    </div>
                  </div>

                  {/* Clean search + filters + sort row */}
                  <div className="explore-bar">
                    <div className="search-field">
                      <Search size={15} />
                      <input
                        type="search"
                        className="search-input"
                        placeholder="Poste, ville, entreprise, Simulink…"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                      />
                    </div>
                    <div className="explore-secondary">
                      <button
                        type="button"
                        className={`btn-secondary ${activeFilterCount > 0 ? 'is-filter-active' : ''}`}
                        aria-expanded={filtersOpen}
                        onClick={() => setFiltersOpen((v) => !v)}
                      >
                        <SlidersHorizontal size={14} />
                        <span>
                          {activeFilterCount > 0 ? `Filtres (${activeFilterCount})` : 'Filtres'}
                        </span>
                      </button>
                      <select
                        className="select-input"
                        aria-label="Trier par"
                        value={sortBy}
                        onChange={(e) => setSortBy(e.target.value)}
                      >
                        <option value="chance">Meilleures chances</option>
                        <option value="date">Plus récentes</option>
                        <option value="score">Score technique</option>
                        <option value="zone">Par zone</option>
                        <option value="domain">Par domaine</option>
                      </select>
                    </div>
                  </div>

                  {filtersOpen && (
                    <div className="filter-drawer">
                      <div>
                        <p className="filter-label">Zone</p>
                        <div className="chip-wrap">
                          {availableZones.map((z) => {
                            const cnt = visibleCatalog.filter((j) => j.zone === z).length;
                            return (
                              <button
                                key={z}
                                type="button"
                                className="pill-btn"
                                aria-pressed={selectedZones.includes(z)}
                                onClick={() => toggleArrayItem(setSelectedZones, z)}
                              >
                                {stripLeadingSymbols(z)} <span className="pill-n">{cnt}</span>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                      <div>
                        <p className="filter-label">Domaine</p>
                        <div className="chip-wrap">
                          {DOMAIN_DEFS.map((d) => {
                            const cnt = visibleCatalog.filter((j) =>
                              (j.domain_keys || []).includes(d.key)
                            ).length;
                            if (cnt === 0 && !selectedDomains.includes(d.key)) return null;
                            return (
                              <button
                                key={d.key}
                                type="button"
                                className="pill-btn"
                                aria-pressed={selectedDomains.includes(d.key)}
                                onClick={() => toggleArrayItem(setSelectedDomains, d.key)}
                              >
                                {d.label} <span className="pill-n">{cnt}</span>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                      <div>
                        <p className="filter-label">Piste &amp; critères</p>
                        <div className="chip-wrap">
                          {Object.entries(TRACK_CLEAN).map(([key, label]) => (
                            <button
                              key={key}
                              type="button"
                              className="pill-btn"
                              aria-pressed={selectedTracks.includes(key)}
                              onClick={() => toggleArrayItem(setSelectedTracks, key)}
                            >
                              {label}
                            </button>
                          ))}
                          <button
                            type="button"
                            className="pill-btn"
                            aria-pressed={salaryOnly}
                            onClick={() => setSalaryOnly((v) => !v)}
                          >
                            Salaire affiché
                          </button>
                          <button
                            type="button"
                            className="pill-btn"
                            aria-pressed={remoteOnly}
                            onClick={() => setRemoteOnly((v) => !v)}
                          >
                            Télétravail
                          </button>
                          <button
                            type="button"
                            className="pill-btn"
                            aria-pressed={likedOnly}
                            onClick={() => setLikedOnly((v) => !v)}
                          >
                            Aimées
                          </button>
                          <button
                            type="button"
                            className="pill-btn"
                            aria-pressed={includeExpired}
                            onClick={() => setIncludeExpired(v => !v)}
                          >
                            Inclure les expirées
                          </button>
                        </div>
                      </div>
                      {(activeFilterCount > 0 || search.trim()) && (
                        <div>
                          <button
                            type="button"
                            className="btn-ghost"
                            onClick={resetOfferFilters}
                          >
                            Réinitialiser les filtres
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {renderOfferList(
                    filteredOffers,
                    sortBy === 'zone' || sortBy === 'domain'
                  )}
                </>
              )}

              {activeTab === 'favorites' && (
                <>
                  {user && (
                    <div className="segmented favorite-tabs">
                      <button className="pill-btn" aria-pressed={!historyOpen} onClick={() => setHistoryOpen(false)}>
                        Enregistrées ({favoriteList.length})
                      </button>
                      <button className="pill-btn" aria-pressed={historyOpen} onClick={() => setHistoryOpen(true)}>
                        Historique
                      </button>
                    </div>
                  )}
                  {!historyOpen && hiddenCount > 0 && (
                    <div className="controls-bar">
                      <span className="meta-note">
                        {favoriteList.length} favori{favoriteList.length > 1 ? 's' : ''}
                      </span>
                      <button type="button" className="btn-ghost" onClick={handleRestoreHidden}>
                        Réafficher les masquées ({hiddenCount})
                      </button>
                    </div>
                  )}
                  {historyError && <p role="alert">Historique indisponible. <button className="btn-ghost"
                    onClick={() => setHistoryVersion(n => n+1)}>Réessayer</button></p>}
                  {!historyOpen ? renderOfferList(favoriteList) : (
                    <div className="sheet">
                      {!history && !historyError && <p className="offer">Chargement…</p>}
                      {history?.events?.map(event => (
                        <article key={event.id} className="offer">
                          <div className="meta-note">{event.at
                            ? `${event.favorite ? 'Ajoutée' : 'Retirée'} · ${new Date(event.at).toLocaleString('fr-FR')}`
                            : 'Déjà enregistrée · date inconnue'}</div>
                          <button className="offer-title-btn" onClick={() => openOfferDetail(jobsByUid.get(event.jobUid) || {
                            uid: event.jobUid, title: event.title, company: event.company, url: event.url,
                            location: event.location, archived: true, availability: history.archived?.[event.jobUid],
                          })}>{event.title}</button>
                          <div className="offer-facts">{event.company} · {event.location}</div>
                        </article>
                      ))}
                      {history && favoriteList.filter(job => !history.events?.some(e => e.jobUid === job.uid))
                        .map(job => <article className="offer" key={job.uid}>
                          <div className="meta-note">Déjà enregistrée · date inconnue</div>
                          <button className="offer-title-btn" onClick={() => openOfferDetail(job)}>{job.title}</button>
                          <div className="offer-facts">{job.company}</div>
                        </article>)}
                      {history && !history.events?.length && !favoriteList.length && <p className="offer">Aucun mouvement enregistré.</p>}
                    </div>
                  )}
                </>
              )}

              {activeTab === 'pipeline' && (
                <PipelineView
                  page={pipelinePage}
                  setPage={setPipelinePage}
                  key={user?.uid || 'guest'}
                  user={user}
                  jobsByUid={jobsByUid}
                  interactions={interactions}
                  onSignIn={ensureSignedIn}
                  onStatusChange={handleStatusChange}
                  onSavePipelineAndNotes={handleSavePipelineAndNotes}
                  onApproveApplication={handleApproveApplication}
                  onApproveAllApplications={handleApproveAllApplications}
                  onOpenDetail={openOfferDetail}
                  onSwitchToOffers={() => switchTab('offers')}
                  onNotify={(msg) => showToast(msg)}
                />
              )}

              {activeTab === 'analytics' && (
                <AnalyticsAIView
                  jobs={visibleCatalog}
                  meta={meta}
                  interactions={interactions}
                  user={user}
                  onSignIn={ensureSignedIn}
                  onPushVotesToWatch={handlePushVotesToWatch}
                  pushingVotes={pushingVotes}
                />
              )}

              {activeTab === 'watch' && (
                <WatchControlView
                  key={user?.uid || 'guest'}
                  user={user}
                  meta={meta}
                  jobs={jobs}
                  watchStatus={watchStatus}
                  watchRuns={watchRuns}
                  userSettings={userSettings}
                  syncingCatalog={syncingCatalog}
                  dispatchingWatch={dispatchingWatch}
                  onSignIn={ensureSignedIn}
                  onSyncCatalog={handleSyncCatalog}
                  onDispatchWatch={handleDispatchWatch}
                  onSaveSettings={handleSaveSettings}
                />
              )}
            </>
          )}
          </Suspense>
        </main>
      </div>

      <nav className="mobile-nav" aria-label="Navigation mobile">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const showDot = item.id === 'pipeline' && agentQueueCount > 0;
          return (
            <button
              key={item.id}
              type="button"
              className={`mobile-nav-btn ${activeTab === item.id ? 'is-active' : ''}`}
              onClick={() => switchTab(item.id)}
            >
              <span className="mobile-nav-icon">
                <Icon size={18} />
                {showDot && <span className="mobile-nav-badge">{agentQueueCount}</span>}
              </span>
              <span>{item.mobileLabel}</span>
            </button>
          );
        })}
      </nav>

      {toast && (
        <div className="toast" role="status" aria-live="polite">
          <span>{toast.message}</span>
          {toast.actionLabel && toast.onAction && (
            <button
              type="button"
              onClick={() => {
                const fn = toast.onAction;
                setToast(null);
                fn();
              }}
            >
              {toast.actionLabel}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
