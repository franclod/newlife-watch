import React from 'react';
import { ExternalLink, FileText, Search } from 'lucide-react';
import {
  PIPELINE_STAGES,
  formatLocation,
  scoreTone,
} from '../constants.js';

export default function PipelineView({
  user,
  jobsByUid,
  interactions,
  onSignIn,
  onStatusChange,
  onOpenDetail,
  onSwitchToExplore,
}) {
  const [queryText, setQueryText] = React.useState('');

  if (!user) {
    return (
      <div className="state-box">
        <p className="state-title">Connecte-toi pour suivre tes candidatures</p>
        <p className="state-desc">
          Tes statuts (À postuler, Postulé, Entretien, Offre, Refusé) et tes notes personnelles sont
          privés et synchronisés sur tous tes appareils via ton compte Google.
        </p>
        <button type="button" className="btn-accent" onClick={onSignIn}>
          Se connecter avec Google
        </button>
      </div>
    );
  }

  const tracked = Object.values(interactions).filter(
    (it) => it && it.status && it.status !== 'none'
  );

  const q = queryText.trim().toLowerCase();
  const filtered = tracked.filter((it) => {
    if (!q) return true;
    const hay = [it.jobTitle, it.jobCompany, it.jobLocation, it.notes]
      .join(' ')
      .toLowerCase();
    return hay.includes(q);
  });

  if (tracked.length === 0) {
    return (
      <div className="state-box">
        <p className="state-title">Aucune candidature en cours de suivi</p>
        <p className="state-desc">
          Depuis n'importe quelle offre, choisis un statut (« À postuler », « Postulé », « Entretien »…)
          pour la retrouver automatiquement dans ton tableau de suivi.
        </p>
        <button type="button" className="btn-secondary" onClick={onSwitchToExplore}>
          Explorer les offres
        </button>
      </div>
    );
  }

  return (
    <div>
      <div className="controls-bar">
        <div className="search-field" style={{ flex: '1 1 280px', maxWidth: 420 }}>
          <Search size={16} />
          <input
            type="search"
            className="search-input"
            placeholder="Filtrer par entreprise, poste ou note…"
            value={queryText}
            onChange={(e) => setQueryText(e.target.value)}
          />
        </div>
        <span className="meta-note">
          {filtered.length} candidature{filtered.length > 1 ? 's' : ''} suivie
          {filtered.length > 1 ? 's' : ''}
        </span>
      </div>

      <div className="pipeline-grid">
        {PIPELINE_STAGES.map((stage) => {
          const items = filtered
            .filter((it) => it.status === stage.key)
            .sort((a, b) => String(b.updatedAt || '').localeCompare(String(a.updatedAt || '')));

          return (
            <section key={stage.key} className="pipeline-col" aria-label={stage.label}>
              <div className="pipeline-col-head">
                <span>{stage.label}</span>
                <span className="nav-count">{items.length}</span>
              </div>

              {items.length === 0 ? (
                <p className="meta-note" style={{ margin: '8px 0', fontSize: '0.78rem' }}>
                  Aucune offre
                </p>
              ) : (
                items.map((it) => {
                  const liveJob = jobsByUid.get(it.jobUid);
                  const jobProxy = liveJob || {
                    uid: it.jobUid,
                    _docId: it.jobDocId || '',
                    title: it.jobTitle || 'Offre archivée',
                    company: it.jobCompany || '',
                    location: it.jobLocation || '',
                    url: it.jobUrl || '#',
                    zone: it.jobZone || '',
                    track: it.jobTrack || 'startups',
                    chance_pct: it.jobChancePct ?? 0,
                    score: 0,
                    fit_reasons: [],
                    matched_keywords: [],
                  };
                  return (
                    <article key={it.jobUid} className="pipeline-card">
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'flex-start',
                          gap: 6,
                        }}
                      >
                        <button
                          type="button"
                          className="pipeline-card-title"
                          onClick={() => onOpenDetail(jobProxy)}
                        >
                          {jobProxy.title}
                        </button>
                        {jobProxy.chance_pct != null && (
                          <span
                            className={`score-badge ${scoreTone(jobProxy.chance_pct)}`}
                            style={{ fontSize: '0.7rem', padding: '1px 6px' }}
                          >
                            {jobProxy.chance_pct}%
                          </span>
                        )}
                      </div>

                      <div className="meta-note" style={{ fontSize: '0.77rem' }}>
                        <strong>{jobProxy.company}</strong>
                        {jobProxy.location ? ` · ${formatLocation(jobProxy.location)}` : ''}
                      </div>

                      {it.appliedAt && (
                        <div className="meta-note" style={{ fontSize: '0.73rem' }}>
                          Date : {it.appliedAt}
                        </div>
                      )}

                      {it.notes && it.notes.trim() && (
                        <div className="pipeline-note-preview">{it.notes}</div>
                      )}

                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: 6,
                          marginTop: 4,
                        }}
                      >
                        <select
                          className="status-select"
                          style={{ fontSize: '0.74rem', padding: '3px 6px', flex: 1 }}
                          aria-label="Changer de statut"
                          value={it.status}
                          onChange={(e) => onStatusChange(jobProxy, e.target.value)}
                        >
                          <option value="none">Retirer</option>
                          <option value="to_apply">À postuler</option>
                          <option value="applied">Postulé</option>
                          <option value="interview">Entretien</option>
                          <option value="offer">Offre</option>
                          <option value="rejected">Refusé</option>
                        </select>
                        <button
                          type="button"
                          className="btn-ghost"
                          style={{ padding: 4 }}
                          title="Notes & fiche"
                          onClick={() => onOpenDetail(jobProxy)}
                        >
                          <FileText size={14} />
                        </button>
                        {jobProxy.url && jobProxy.url !== '#' && (
                          <a
                            className="btn-ghost"
                            style={{ padding: 4 }}
                            href={jobProxy.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            title="Ouvrir l'annonce"
                          >
                            <ExternalLink size={14} />
                          </a>
                        )}
                      </div>
                    </article>
                  );
                })
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
