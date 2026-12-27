import React, { useState } from 'react';
import { ExternalLink, Play, RefreshCw, Save, Settings } from 'lucide-react';
import { DOMAIN_DEFS, TRACK_DEFS, formatDateTime } from '../constants.js';

export default function WatchControlView({
  user,
  meta,
  jobs,
  watchStatus,
  watchRuns,
  userSettings,
  syncingCatalog,
  dispatchingWatch,
  onSignIn,
  onSyncCatalog,
  onDispatchWatch,
  onSaveSettings,
}) {
  const [domain, setDomain] = useState('all');
  const [groupBy, setGroupBy] = useState('zone');
  const [includeSeen, setIncludeSeen] = useState(false);
  const [dryRun, setDryRun] = useState(false);
  const [ghToken, setGhToken] = useState('');

  const [enabledTracks, setEnabledTracks] = useState(
    userSettings?.enabledTracks || ['startups', 'islands', 'vie']
  );
  const [minMatchThreshold, setMinMatchThreshold] = useState(
    userSettings?.minMatchThreshold ?? 70
  );
  const [defaultRecentDays, setDefaultRecentDays] = useState(
    userSettings?.defaultRecentDays ?? 7
  );
  const [defaultSort, setDefaultSort] = useState(userSettings?.defaultSort || 'chance');
  const [savingSettings, setSavingSettings] = useState(false);

  React.useEffect(() => {
    if (!userSettings) return;
    if (Array.isArray(userSettings.enabledTracks)) {
      const cleaned = userSettings.enabledTracks.filter((k) => k !== 'eu');
      setEnabledTracks(cleaned.length ? cleaned : ['startups', 'islands', 'vie']);
    }
    if (typeof userSettings.minMatchThreshold === 'number') {
      setMinMatchThreshold(userSettings.minMatchThreshold);
    }
    if (typeof userSettings.defaultRecentDays === 'number') {
      setDefaultRecentDays(userSettings.defaultRecentDays);
    }
    if (userSettings.defaultSort) setDefaultSort(userSettings.defaultSort);
  }, [userSettings]);

  function toggleTrack(key) {
    setEnabledTracks((prev) =>
      prev.includes(key) ? (prev.length > 1 ? prev.filter((k) => k !== key) : prev) : [...prev, key]
    );
  }

  async function handleSaveSettings(e) {
    e.preventDefault();
    setSavingSettings(true);
    try {
      await onSaveSettings({
        enabledTracks,
        minMatchThreshold: Number(minMatchThreshold),
        defaultRecentDays: Number(defaultRecentDays),
        defaultSort,
      });
    } finally {
      setSavingSettings(false);
    }
  }

  async function handleTriggerSubmit(e) {
    e.preventDefault();
    await onDispatchWatch({
      githubToken: ghToken,
      inputs: {
        group_by: groupBy,
        domain,
        include_seen: includeSeen ? 'true' : 'false',
        dry_run: dryRun ? 'true' : 'false',
        always_notify: 'false',
      },
    });
  }

  const byTrack = meta?.stats?.by_track || {};
  const recentWorkflows = watchStatus?.recentWorkflows || [];

  return (
    <div className="view-stack">
      <div className="two-col">
        <section className="panel-card">
          <div className="panel-head-row">
            <div>
              <h3 className="panel-title">Pistes de veille actives</h3>
              <p className="panel-desc" style={{ marginBottom: 0 }}>
                Auto 08h30 Paris (alertes Telegram) · Collecte {formatDateTime(meta?.generatedAt)}
              </p>
            </div>
            <button
              type="button"
              className="btn-accent"
              disabled={syncingCatalog}
              onClick={onSyncCatalog}
            >
              <RefreshCw size={14} />
              <span>{syncingCatalog ? 'Synchro…' : 'Synchroniser'}</span>
            </button>
          </div>

          <div className="run-list" style={{ marginTop: 14 }}>
            {TRACK_DEFS.map((t) => {
              const count = byTrack[t.key] ?? jobs.filter((j) => j.track === t.key).length;
              const isHealthy = count > 0;
              return (
                <div key={t.key} className="run-row">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <span className={`status-dot ${isHealthy ? 'success' : 'queued'}`} />
                    <div>
                      <div style={{ fontWeight: 600 }}>{t.label}</div>
                      <div className="meta-note" style={{ fontSize: '0.76rem' }}>
                        {t.desc}
                      </div>
                    </div>
                  </div>
                  <strong>
                    {count} offre{count > 1 ? 's' : ''}
                  </strong>
                </div>
              );
            })}
          </div>
        </section>

        <section className="panel-card">
          <h3 className="panel-title inline-title">
            <Settings size={15} />
            <span>Préférences d’affichage</span>
          </h3>

          <form
            onSubmit={handleSaveSettings}
            style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 12 }}
          >
            <div className="field-group">
              <span className="field-label">Pistes visibles</span>
              <div className="chip-wrap">
                {TRACK_DEFS.map((t) => {
                  const active = enabledTracks.includes(t.key);
                  return (
                    <button
                      key={t.key}
                      type="button"
                      className="pill-btn"
                      aria-pressed={active}
                      onClick={() => toggleTrack(t.key)}
                    >
                      {t.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="form-grid">
              <div className="field-group">
                <label className="field-label" htmlFor="prefMatch">
                  Seuil Top Match
                </label>
                <select
                  id="prefMatch"
                  className="select-input"
                  style={{ width: '100%' }}
                  value={minMatchThreshold}
                  onChange={(e) => setMinMatchThreshold(Number(e.target.value))}
                >
                  <option value={70}>≥ 70 %</option>
                  <option value={55}>≥ 55 %</option>
                  <option value={0}>Toutes (≥ 0 %)</option>
                </select>
              </div>
              <div className="field-group">
                <label className="field-label" htmlFor="prefDays">
                  Fenêtre Récentes
                </label>
                <select
                  id="prefDays"
                  className="select-input"
                  style={{ width: '100%' }}
                  value={defaultRecentDays}
                  onChange={(e) => setDefaultRecentDays(Number(e.target.value))}
                >
                  <option value={2}>48 h</option>
                  <option value={7}>7 jours</option>
                  <option value={30}>30 jours</option>
                </select>
              </div>
            </div>

            <div className="field-group">
              <label className="field-label" htmlFor="prefSort">
                Tri par défaut
              </label>
              <select
                id="prefSort"
                className="select-input"
                style={{ width: '100%' }}
                value={defaultSort}
                onChange={(e) => setDefaultSort(e.target.value)}
              >
                <option value="chance">Meilleures chances</option>
                <option value="score">Score technique</option>
                <option value="date">Plus récentes</option>
                <option value="zone">Par zone</option>
                <option value="domain">Par domaine</option>
              </select>
            </div>

            <div>
              <button type="submit" className="btn-primary" disabled={savingSettings}>
                <Save size={14} />
                <span>{savingSettings ? 'Enregistrement…' : 'Enregistrer'}</span>
              </button>
            </div>
          </form>
        </section>
      </div>

      <div className="two-col">
        <section className="panel-card">
          <h3 className="panel-title">Exécutions GitHub Actions</h3>
          {recentWorkflows.length === 0 ? (
            <p className="meta-note" style={{ margin: 0 }}>
              Aucun historique récent récupéré.
            </p>
          ) : (
            <div className="run-list" style={{ marginTop: 10 }}>
              {recentWorkflows.slice(0, 5).map((wf) => {
                const dot =
                  wf.conclusion === 'success'
                    ? 'success'
                    : wf.conclusion === 'failure'
                    ? 'error'
                    : 'queued';
                return (
                  <div key={wf.id} className="run-row">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 9, minWidth: 0 }}>
                      <span className={`status-dot ${dot}`} />
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 600 }}>{wf.name}</div>
                        <div className="meta-note" style={{ fontSize: '0.75rem' }}>
                          {formatDateTime(wf.createdAt)} · {wf.conclusion || wf.status}
                        </div>
                      </div>
                    </div>
                    <a
                      href={wf.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn-ghost"
                      title="Voir le journal"
                    >
                      <ExternalLink size={14} />
                    </a>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <section className="panel-card">
          <h3 className="panel-title">Historique de tes actions</h3>
          {!user ? (
            <div className="panel-head-row" style={{ marginTop: 10 }}>
              <span className="meta-note">Connecte-toi pour voir ton historique.</span>
              <button type="button" className="btn-secondary" onClick={onSignIn}>
                Se connecter
              </button>
            </div>
          ) : watchRuns.length === 0 ? (
            <p className="meta-note" style={{ margin: '10px 0 0' }}>
              Aucune action manuelle enregistrée.
            </p>
          ) : (
            <div className="run-list" style={{ marginTop: 10 }}>
              {watchRuns.slice(0, 5).map((r) => (
                <div key={r.id} className="run-row">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
                    <span className={`status-dot ${r.status || 'success'}`} />
                    <div>
                      <div style={{ fontWeight: 500 }}>{r.message}</div>
                      <div className="meta-note" style={{ fontSize: '0.75rem' }}>
                        {formatDateTime(r.createdAt)}
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Progressive disclosure for rare manual GitHub Actions trigger */}
      <details className="panel-card panel-disclosure">
        <summary className="panel-disclosure-summary">
          <span className="inline-title">
            <Play size={15} />
            <span>Déclencher une veille manuelle sur GitHub Actions</span>
          </span>
          <span className="meta-note">Avancé</span>
        </summary>

        <form
          onSubmit={handleTriggerSubmit}
          style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 14 }}
        >
          <p className="panel-desc" style={{ marginBottom: 0 }}>
            Lance <code>job_watch.yml</code> immédiatement. Ton jeton GitHub n’est jamais stocké.
          </p>

          <div className="form-grid">
            <div className="field-group">
              <label className="field-label" htmlFor="watchDomain">
                Domaine
              </label>
              <select
                id="watchDomain"
                className="select-input"
                style={{ width: '100%' }}
                value={domain}
                onChange={(e) => setDomain(e.target.value)}
              >
                <option value="all">Tous les domaines</option>
                {DOMAIN_DEFS.map((d) => (
                  <option key={d.key} value={d.key}>
                    {d.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="field-group">
              <label className="field-label" htmlFor="watchGroupBy">
                Regroupement Telegram
              </label>
              <select
                id="watchGroupBy"
                className="select-input"
                style={{ width: '100%' }}
                value={groupBy}
                onChange={(e) => setGroupBy(e.target.value)}
              >
                <option value="zone">Par zone</option>
                <option value="domain">Par domaine</option>
              </select>
            </div>
          </div>

          <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: '0.84rem' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={includeSeen}
                onChange={(e) => setIncludeSeen(e.target.checked)}
              />
              Inclure les offres déjà vues
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={dryRun}
                onChange={(e) => setDryRun(e.target.checked)}
              />
              Mode test (sans Telegram)
            </label>
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="watchGhToken">
              Jeton GitHub ponctuel (Actions : Read &amp; write)
            </label>
            <input
              id="watchGhToken"
              type="password"
              className="text-input"
              placeholder="github_pat_…"
              value={ghToken}
              onChange={(e) => setGhToken(e.target.value)}
              autoComplete="off"
            />
          </div>

          <div>
            <button type="submit" className="btn-primary" disabled={dispatchingWatch}>
              <Play size={14} />
              <span>{dispatchingWatch ? 'Lancement…' : 'Lancer maintenant'}</span>
            </button>
          </div>
        </form>
      </details>
    </div>
  );
}
