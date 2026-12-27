import React, { useEffect, useMemo, useRef, useState } from 'react';
import { onAuthStateChanged } from 'firebase/auth';
import {
  collection,
  doc,
  onSnapshot,
  query,
  setDoc,
  where,
} from 'firebase/firestore';
import {
  BarChart3,
  Briefcase,
  Compass,
  ExternalLink,
  LogIn,
  LogOut,
  Radio,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Sparkles,
  Star,
  Target,
} from 'lucide-react';
import {
  OperationType,
  POPUP_FALLBACK_CODES,
  auth,
  db,
  getStandaloneUrl,
  handleFirestoreError,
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
import OfferDetailView from './components/OfferDetailView.jsx';
import PipelineView from './components/PipelineView.jsx';
import AnalyticsAIView from './components/AnalyticsAIView.jsx';
import WatchControlView from './components/WatchControlView.jsx';

const NAV_ITEMS = [
  { id: 'recent', label: 'Récentes', group: 'offers', icon: Sparkles },
  { id: 'match', label: 'Top Match', group: 'offers', icon: Target },
  { id: 'explore', label: 'Explorer', group: 'offers', icon: Compass },
  { id: 'favorites', label: 'Favoris', group: 'offers', icon: Star },
  { id: 'pipeline', label: 'Candidatures', group: 'space', icon: Briefcase },
  { id: 'analytics', label: 'Stats & IA', group: 'space', icon: BarChart3 },
  { id: 'watch', label: 'Veille & Sources', group: 'space', icon: Radio },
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

  const [activeTab, setActiveTab] = useState('recent');
  const [recentDays, setRecentDays] = useState(2);
  const [matchMin, setMatchMin] = useState(70);

  // Explore filters
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState('chance');
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [selectedZones, setSelectedZones] = useState([]);
  const [selectedDomains, setSelectedDomains] = useState([]);
  const [selectedTracks, setSelectedTracks] = useState([]);
  const [remoteOnly, setRemoteOnly] = useState(false);
  const [likedOnly, setLikedOnly] = useState(false);

  const [selectedJob, setSelectedJob] = useState(null);
  const [syncingCatalog, setSyncingCatalog] = useState(false);
  const [dispatchingWatch, setDispatchingWatch] = useState(false);
  const [pushingVotes, setPushingVotes] = useState(false);
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);

  function openOfferDetail(job) {
    setSelectedJob(job);
    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  function switchTab(tabId) {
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
        handleFirestoreError(err, OperationType.LIST, 'jobs');
      }
    );

    const unsubMeta = onSnapshot(
      doc(db, 'watchMeta', 'latest'),
      (snap) => {
        if (snap.exists()) setMeta(snap.data());
      },
      (err) => handleFirestoreError(err, OperationType.GET, 'watchMeta/latest')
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

      if (!currentUser) {
        setInteractions({});
        setWatchRuns([]);
        setUserSettings(null);
        return;
      }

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
              map[data.jobUid] = { id: docSnap.id, ...data };
            }
          });
          setInteractions(map);
        },
        (err) => handleFirestoreError(err, OperationType.LIST, 'jobInteractions')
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
        (err) => handleFirestoreError(err, OperationType.LIST, 'watchRuns')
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
        (err) => handleFirestoreError(err, OperationType.GET, `userSettings/${currentUser.uid}`)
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
    if (!activeUser) return false;

    const existing = interactions[job.uid] || {};
    const docKey = job._docId || String(job.uid).replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 60);
    const interactionId = `${activeUser.uid}_${docKey}`;
    const docPath = `jobInteractions/${interactionId}`;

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
      notes: patch.notes !== undefined ? String(patch.notes).slice(0, 4000) : existing.notes || '',
      appliedAt:
        patch.appliedAt !== undefined
          ? String(patch.appliedAt).slice(0, 40)
          : existing.appliedAt || '',
      updatedAt: new Date().toISOString(),
    };

    try {
      await setDoc(doc(db, 'jobInteractions', interactionId), nextDoc);
      return true;
    } catch (err) {
      handleFirestoreError(err, OperationType.WRITE, docPath);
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
      showToast(nextVote === 'up' ? 'Avis 👍 enregistré' : 'Avis 👎 enregistré');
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

  async function handleHide(job) {
    const ok = await upsertInteraction(job, { hidden: true, favorite: false });
    if (ok) {
      showToast('Offre masquée', 'Annuler', () => {
        upsertInteraction(job, { hidden: false });
      });
    }
  }

  async function handleRestoreHidden() {
    const hiddenEntries = Object.values(interactions).filter((it) => it.hidden);
    for (const entry of hiddenEntries) {
      const liveJob = jobsByUid.get(entry.jobUid) || { uid: entry.jobUid };
      await upsertInteraction(liveJob, { hidden: false });
    }
    showToast('Offres masquées réaffichées');
  }

  async function handleStatusChange(job, nextStatus) {
    const appliedAt =
      nextStatus === 'applied' && !interactions[job.uid]?.appliedAt
        ? new Date().toISOString().slice(0, 10)
        : interactions[job.uid]?.appliedAt || '';
    const ok = await upsertInteraction(job, { status: nextStatus, appliedAt });
    if (ok) {
      showToast('Statut de candidature mis à jour');
    }
  }

  async function handleSavePipelineAndNotes(job, { status, notes, appliedAt }) {
    const ok = await upsertInteraction(job, { status, notes, appliedAt });
    if (ok) {
      showToast('Fiche et notes enregistrées');
    }
  }

  async function handleSaveSettings(newSettings) {
    const activeUser = await ensureSignedIn();
    if (!activeUser) return;
    const path = `userSettings/${activeUser.uid}`;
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
      handleFirestoreError(err, OperationType.WRITE, path);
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
      'Colle ton jeton GitHub (Actions : Read and write) pour transmettre tes avis 👍/👎 à la veille IA :'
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
      showToast('Aucun avis 👍/👎 à transmettre');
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
      if (interactions[j.uid]?.hidden) return false;
      if (allowedTracksSet && !allowedTracksSet.has(j.track)) return false;
      return true;
    });
  }, [jobs, interactions, allowedTracksSet]);

  const recentList = useMemo(() => {
    return visibleCatalog
      .filter((j) => daysAgo(j.first_seen) <= recentDays)
      .sort(
        (a, b) =>
          new Date(b.first_seen || 0) - new Date(a.first_seen || 0) ||
          (b.chance_pct || 0) - (a.chance_pct || 0)
      );
  }, [visibleCatalog, recentDays]);

  const matchList = useMemo(() => {
    return visibleCatalog
      .filter((j) => (j.chance_pct || 0) >= matchMin)
      .sort((a, b) => (b.chance_pct || 0) - (a.chance_pct || 0) || b.score - a.score);
  }, [visibleCatalog, matchMin]);

  const exploreList = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = visibleCatalog.filter((j) => {
      if (selectedZones.length && !selectedZones.includes(j.zone)) return false;
      if (selectedTracks.length && !selectedTracks.includes(j.track)) return false;
      if (remoteOnly && !j.remote) return false;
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
    search,
    selectedZones,
    selectedDomains,
    selectedTracks,
    remoteOnly,
    likedOnly,
    sortBy,
    interactions,
  ]);

  const favoriteList = useMemo(() => {
    return jobs
      .filter((j) => interactions[j.uid]?.favorite)
      .sort((a, b) => (b.chance_pct || 0) - (a.chance_pct || 0) || b.score - a.score);
  }, [jobs, interactions]);

  const hiddenCount = useMemo(
    () => Object.values(interactions).filter((it) => it.hidden).length,
    [interactions]
  );

  const pipelineCount = useMemo(
    () => Object.values(interactions).filter((it) => it.status && it.status !== 'none').length,
    [interactions]
  );

  const availableZones = useMemo(
    () => [...new Set(jobs.map((j) => j.zone).filter(Boolean))],
    [jobs]
  );

  const navCounts = {
    recent: recentList.length,
    match: matchList.length,
    explore: exploreList.length,
    favorites: favoriteList.length,
    pipeline: pipelineCount,
  };

  function toggleArrayItem(setter, val) {
    setter((prev) => (prev.includes(val) ? prev.filter((x) => x !== val) : [...prev, val]));
  }

  function resetExploreFilters() {
    setSearch('');
    setSortBy('chance');
    setSelectedZones([]);
    setSelectedDomains([]);
    setSelectedTracks([]);
    setRemoteOnly(false);
    setLikedOnly(false);
  }

  const activeFilterCount =
    selectedZones.length +
    selectedDomains.length +
    selectedTracks.length +
    (remoteOnly ? 1 : 0) +
    (likedOnly ? 1 : 0);

  const pageMeta = {
    recent: {
      title: 'Offres récentes',
      sub: 'Nouvelles opportunités détectées sur tes 4 pistes de veille.',
    },
    match: {
      title: 'Top Match',
      sub: 'Offres classées par probabilité réaliste de sélection selon ton profil R&D.',
    },
    explore: {
      title: 'Explorer le catalogue',
      sub: 'Recherche plein texte et filtres croisés par zone, domaine et piste.',
    },
    favorites: {
      title: 'Favoris enregistrés',
      sub: 'Sélection personnelle synchronisée sur ton compte.',
    },
    pipeline: {
      title: 'Suivi de candidatures',
      sub: 'Avancement de tes démarches et notes privées par offre.',
    },
    analytics: {
      title: 'Statistiques & Préférences IA',
      sub: 'Vue d’ensemble du marché suivi et règles apprises de tes avis 👍 / 👎.',
    },
    watch: {
      title: 'Veille & Sources',
      sub: 'Santé des connecteurs, synchronisation du catalogue et pilotage quotidien.',
    },
  }[activeTab];

  function renderOfferList(list, showAllReasons, grouped = false) {
    if (!jobsLoaded) {
      return (
        <div className="state-box">
          <p className="state-title">Chargement des offres…</p>
          <p className="state-desc">Récupération du catalogue NewLife en cours.</p>
        </div>
      );
    }

    if (list.length === 0) {
      if (activeTab === 'favorites') {
        return (
          <div className="state-box">
            <p className="state-title">Aucun favori enregistré</p>
            <p className="state-desc">
              Clique sur Favori sur une offre pour la retrouver ici à tout moment.
            </p>
          </div>
        );
      }
      if (activeTab === 'recent' && recentDays < 9999) {
        return (
          <div className="state-box">
            <p className="state-title">Aucune nouvelle offre sur cette fenêtre</p>
            <p className="state-desc">
              Élargis la période pour consulter les offres détectées ces derniers jours.
            </p>
            <button type="button" className="btn-secondary" onClick={() => setRecentDays(9999)}>
              Afficher toutes les offres
            </button>
          </div>
        );
      }
      return (
        <div className="state-box">
          <p className="state-title">Aucune offre ne correspond</p>
          <p className="state-desc">Ajuste tes filtres ou élargis les critères de recherche.</p>
          {activeTab === 'explore' && (
            <button type="button" className="btn-secondary" onClick={resetExploreFilters}>
              Réinitialiser les filtres
            </button>
          )}
          {activeTab === 'match' && matchMin > 55 && (
            <button type="button" className="btn-secondary" onClick={() => setMatchMin(55)}>
              Voir dès 55 %
            </button>
          )}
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
                showAllReasons={showAllReasons}
                onVote={handleVote}
                onVoteReason={handleVoteReason}
                onToggleFavorite={handleToggleFavorite}
                onHide={handleHide}
                onStatusChange={handleStatusChange}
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
            showAllReasons={showAllReasons}
            onVote={handleVote}
            onVoteReason={handleVoteReason}
            onToggleFavorite={handleToggleFavorite}
            onHide={handleHide}
            onStatusChange={handleStatusChange}
            onOpenDetail={openOfferDetail}
          />
        ))}
      </div>
    );
  }

  const activeOfferList =
    activeTab === 'recent'
      ? recentList
      : activeTab === 'match'
      ? matchList
      : activeTab === 'explore'
      ? exploreList
      : activeTab === 'favorites'
      ? favoriteList
      : [];

  const selectedIndex = selectedJob
    ? activeOfferList.findIndex((j) => j.uid === selectedJob.uid)
    : -1;

  const liveSelectedJob = selectedJob
    ? jobsByUid.get(selectedJob.uid) || selectedJob
    : null;

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-row">
            <div className="brand-mark">
              <BrandLogo size={28} />
              <h1 className="brand-name">NewLife</h1>
            </div>
            <span className="nav-count">{jobs.length}</span>
          </div>
          <p className="brand-sub">
            {meta?.generatedAt ? `Màj ${formatDateTime(meta.generatedAt)}` : 'Veille Ingénieur'}
          </p>
        </div>

        <nav className="sidebar-nav" aria-label="Navigation principale">
          <div>
            <p className="nav-group-label">Offres</p>
            <div className="nav-list">
              {NAV_ITEMS.filter((n) => n.group === 'offers').map((item) => {
                const Icon = item.icon;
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
                    <span className="nav-count">{navCounts[item.id] ?? 0}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <p className="nav-group-label">Mon espace</p>
            <div className="nav-list">
              {NAV_ITEMS.filter((n) => n.group === 'space').map((item) => {
                const Icon = item.icon;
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
                    {navCounts[item.id] !== undefined && (
                      <span className="nav-count">{navCounts[item.id]}</span>
                    )}
                  </button>
                );
              })}
            </div>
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
            <BrandLogo size={28} />
            <span className="brand-name">NewLife</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <button
              type="button"
              className="btn-secondary"
              style={{ padding: '5px 9px', fontSize: '0.78rem' }}
              onClick={() => switchTab('watch')}
            >
              <Radio size={14} />
              <span>Veille</span>
            </button>
            {user ? (
              <button
                type="button"
                className="btn-ghost"
                onClick={signOutUser}
                title="Se déconnecter"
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
          {liveSelectedJob ? (
            <OfferDetailView
              job={liveSelectedJob}
              interaction={interactions[liveSelectedJob.uid]}
              currentIndex={selectedIndex}
              totalCount={activeOfferList.length}
              onBack={() => setSelectedJob(null)}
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
              onSavePipelineAndNotes={handleSavePipelineAndNotes}
            />
          ) : (
            <>
              <div className="page-header">
                <div>
                  <h2 className="page-title">{pageMeta.title}</h2>
                  <p className="page-sub">{pageMeta.sub}</p>
                </div>
                <div className="page-actions">
                  <button
                    type="button"
                    className="btn-secondary"
                    disabled={syncingCatalog}
                    onClick={handleSyncCatalog}
                  >
                    <RefreshCw size={14} />
                    <span>{syncingCatalog ? 'Synchro…' : 'Actualiser'}</span>
                  </button>
                </div>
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
                      <span>Ouvrir dans le navigateur pour se connecter</span>
                      <ExternalLink size={14} />
                    </a>
                  )}
                </div>
              )}

              {!user && authFallbackUrl && !authError && (
                <div className="notice-banner is-warn">
                  <span>
                    Aperçu intégré détecté : ouvre l'application dans un onglet navigateur pour te
                    connecter avec Google.
                  </span>
                  <a
                    className="btn-secondary"
                    href={authFallbackUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <span>Open in Browser to Sign In</span>
                    <ExternalLink size={14} />
                  </a>
                </div>
              )}

              {activeTab === 'recent' && (
                <>
                  <div className="controls-bar">
                    <div className="segmented">
                      {[
                        [2, '48 h'],
                        [7, '7 jours'],
                        [30, '30 jours'],
                        [9999, 'Toutes'],
                      ].map(([days, label]) => (
                        <button
                          key={days}
                          type="button"
                          className="pill-btn"
                          aria-pressed={recentDays === days}
                          onClick={() => setRecentDays(days)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                    <span className="meta-note">
                      {recentList.length} offre{recentList.length > 1 ? 's' : ''}
                    </span>
                  </div>
                  {renderOfferList(recentList, false)}
                </>
              )}

              {activeTab === 'match' && (
                <>
                  <div className="controls-bar">
                    <div className="segmented">
                      {[
                        [70, '≥ 70 %'],
                        [55, '≥ 55 %'],
                        [0, 'Toutes'],
                      ].map(([min, label]) => (
                        <button
                          key={min}
                          type="button"
                          className="pill-btn"
                          aria-pressed={matchMin === min}
                          onClick={() => setMatchMin(min)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                    <span className="meta-note">Profil R&amp;D · Chances réalistes</span>
                  </div>
                  {renderOfferList(matchList, true)}
                </>
              )}

              {activeTab === 'explore' && (
                <>
                  <div className="explore-bar">
                    <div className="search-field">
                      <Search size={16} />
                      <input
                        type="search"
                        className="search-input"
                        placeholder="Poste, boîte, ville, Simulink, convertisseur…"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                      />
                    </div>
                    <button
                      type="button"
                      className="btn-secondary"
                      aria-expanded={filtersOpen}
                      onClick={() => setFiltersOpen((v) => !v)}
                    >
                      <SlidersHorizontal size={15} />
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
                      <option value="chance">Tri : Meilleures chances</option>
                      <option value="score">Tri : Score technique</option>
                      <option value="date">Tri : Plus récentes</option>
                      <option value="zone">Tri : Par zone</option>
                      <option value="domain">Tri : Par domaine</option>
                    </select>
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
                        <p className="filter-label">Piste &amp; format</p>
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
                            Aimées (👍)
                          </button>
                        </div>
                      </div>
                    </div>
                  )}

                  <div className="controls-bar">
                    <span className="meta-note">
                      {exploreList.length} offre{exploreList.length > 1 ? 's' : ''}
                    </span>
                    {(activeFilterCount > 0 || search.trim()) && (
                      <button type="button" className="btn-ghost" onClick={resetExploreFilters}>
                        Réinitialiser les filtres
                      </button>
                    )}
                  </div>

                  {renderOfferList(
                    exploreList,
                    sortBy === 'chance',
                    sortBy === 'zone' || sortBy === 'domain'
                  )}
                </>
              )}

              {activeTab === 'favorites' && (
                <>
                  <div className="controls-bar">
                    <span className="meta-note">
                      {user
                        ? 'Synchronisés sur ton compte Google'
                        : 'Connecte-toi pour enregistrer et retrouver tes favoris'}
                    </span>
                    {hiddenCount > 0 && (
                      <button type="button" className="btn-ghost" onClick={handleRestoreHidden}>
                        Réafficher les masquées ({hiddenCount})
                      </button>
                    )}
                  </div>
                  {renderOfferList(favoriteList, true)}
                </>
              )}

              {activeTab === 'pipeline' && (
                <PipelineView
                  user={user}
                  jobsByUid={jobsByUid}
                  interactions={interactions}
                  onSignIn={ensureSignedIn}
                  onStatusChange={handleStatusChange}
                  onOpenDetail={openOfferDetail}
                  onSwitchToExplore={() => switchTab('explore')}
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
        </main>
      </div>

      <nav className="mobile-nav" aria-label="Navigation mobile">
        {NAV_ITEMS.filter((n) => n.id !== 'watch').map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              className={`mobile-nav-btn ${activeTab === item.id ? 'is-active' : ''}`}
              onClick={() => switchTab(item.id)}
            >
              <Icon size={17} />
              <span>{item.label.split(' ')[0]}</span>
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
