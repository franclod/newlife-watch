import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  ExternalLink,
  Save,
  Star,
  ThumbsDown,
  ThumbsUp,
  X,
} from 'lucide-react';
import {
  DOWNVOTE_REASONS,
  TRACK_CLEAN,
  formatContract,
  formatDateTime,
  formatLocation,
  scoreTone,
  stripLeadingSymbols,
} from '../constants.js';

export default function OfferDrawer({
  job,
  interaction,
  onClose,
  onVote,
  onVoteReason,
  onToggleFavorite,
  onSavePipelineAndNotes,
}) {
  const [status, setStatus] = useState(interaction?.status || 'none');
  const [notes, setNotes] = useState(interaction?.notes || '');
  const [appliedAt, setAppliedAt] = useState(interaction?.appliedAt || '');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setStatus(interaction?.status || 'none');
    setNotes(interaction?.notes || '');
    setAppliedAt(interaction?.appliedAt || '');
  }, [job?.uid, interaction?.status, interaction?.notes, interaction?.appliedAt]);

  if (!job) return null;

  const vote = interaction?.vote || '';
  const voteReason = interaction?.voteReason || '';
  const isFav = Boolean(interaction?.favorite);

  async function handleSave(e) {
    e.preventDefault();
    setSaving(true);
    try {
      await onSavePipelineAndNotes(job, {
        status,
        notes: notes.slice(0, 4000),
        appliedAt: appliedAt.slice(0, 40),
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="drawer-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
      <aside className="drawer-panel" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-header">
          <div>
            <h2 className="panel-title" style={{ fontSize: '1.08rem', lineHeight: 1.3 }}>
              {job.title}
            </h2>
            <p className="panel-desc" style={{ marginBottom: 0 }}>
              <strong>{job.company}</strong> · {formatLocation(job.location)} ·{' '}
              {TRACK_CLEAN[job.track] || stripLeadingSymbols(job.track_label)}
            </p>
          </div>
          <button type="button" className="btn-ghost" onClick={onClose} aria-label="Fermer">
            <X size={18} />
          </button>
        </div>

        <div className="drawer-body">
          <div className="controls-bar" style={{ marginBottom: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <span className={`score-badge ${scoreTone(job.chance_pct)}`}>
                Compatibilité : {job.chance_pct} %
              </span>
              <span className="token">Score technique : {job.score}</span>
              {job.remote && <span className="token">Télétravail</span>}
              {job.duration_or_contract && (
                <span className="token">{formatContract(job.duration_or_contract)}</span>
              )}
              {job.compensation && <span className="token">{job.compensation}</span>}
            </div>
            <a
              className="btn-primary"
              href={job.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              <span>Ouvrir l'annonce</span>
              <ExternalLink size={14} />
            </a>
          </div>

          <section>
            <h3 className="drawer-section-title">Avis & Favori</h3>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <div className="vote-group">
                <button
                  type="button"
                  className={`vote-btn ${vote === 'up' ? 'is-up' : ''}`}
                  onClick={() => onVote(job, 'up')}
                >
                  <ThumbsUp size={15} />
                </button>
                <button
                  type="button"
                  className={`vote-btn ${vote === 'down' ? 'is-down' : ''}`}
                  onClick={() => onVote(job, 'down')}
                >
                  <ThumbsDown size={15} />
                </button>
              </div>

              <button
                type="button"
                className={`act-btn ${isFav ? 'is-fav' : ''}`}
                onClick={() => onToggleFavorite(job)}
              >
                <Star size={15} fill={isFav ? 'currentColor' : 'none'} />
                <span>{isFav ? 'Dans tes favoris' : 'Ajouter aux favoris'}</span>
              </button>
            </div>

            {vote === 'down' && (
              <div className="down-reasons" style={{ borderTop: 0, paddingTop: 8 }}>
                <span className="down-reasons-label">Motif :</span>
                {DOWNVOTE_REASONS.map((r) => (
                  <button
                    key={r.code}
                    type="button"
                    className={`reason-chip ${voteReason === r.code ? 'is-active' : ''}`}
                    onClick={() => onVoteReason(job, r.code)}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
            )}
          </section>

          {job.summary_fr && (
            <section>
              <h3 className="drawer-section-title">Synthèse du poste</h3>
              <p className="offer-summary" style={{ marginTop: 0 }}>
                {job.summary_fr}
              </p>
            </section>
          )}

          {Array.isArray(job.fit_reasons) && job.fit_reasons.length > 0 && (
            <section>
              <h3 className="drawer-section-title">Analyse de compatibilité</h3>
              <ul className="reasons" style={{ marginTop: 0 }}>
                {job.fit_reasons.map((r, idx) => {
                  const text = String(r);
                  const isWarn = text.startsWith('⚠');
                  const isOk = text.startsWith('✓');
                  return (
                    <li key={idx} className={`reason ${isWarn ? 'warn' : isOk ? 'ok' : ''}`}>
                      {isWarn ? <AlertTriangle size={14} /> : isOk ? <Check size={14} /> : null}
                      <span>{stripLeadingSymbols(text)}</span>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          <section>
            <h3 className="drawer-section-title">Suivi de candidature & notes privées</h3>
            <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="form-grid">
                <div className="field-group">
                  <label className="field-label" htmlFor="drawerStatus">
                    Statut
                  </label>
                  <select
                    id="drawerStatus"
                    className="select-input"
                    style={{ width: '100%' }}
                    value={status}
                    onChange={(e) => setStatus(e.target.value)}
                  >
                    <option value="none">Aucun statut</option>
                    <option value="to_apply">À postuler</option>
                    <option value="applied">Postulé</option>
                    <option value="interview">Entretien</option>
                    <option value="offer">Offre reçue</option>
                    <option value="rejected">Refusé / clos</option>
                  </select>
                </div>
                <div className="field-group">
                  <label className="field-label" htmlFor="drawerAppliedAt">
                    Date de candidature / relance
                  </label>
                  <input
                    id="drawerAppliedAt"
                    type="date"
                    className="text-input"
                    value={appliedAt}
                    onChange={(e) => setAppliedAt(e.target.value)}
                  />
                </div>
              </div>

              <div className="field-group">
                <label className="field-label" htmlFor="drawerNotes">
                  Notes personnelles (privées sur ton compte)
                </label>
                <textarea
                  id="drawerNotes"
                  className="textarea-input"
                  maxLength={4000}
                  placeholder="Contact recruteur, points à préparer en entretien, salaire évoqué, lien lettre de motivation…"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span className="meta-note">
                  {interaction?.updatedAt
                    ? `Enregistré le ${formatDateTime(interaction.updatedAt)}`
                    : 'Non encore enregistré'}
                </span>
                <button type="submit" className="btn-accent" disabled={saving}>
                  <Save size={15} />
                  <span>{saving ? 'Enregistrement…' : 'Enregistrer'}</span>
                </button>
              </div>
            </form>
          </section>

          <section>
            <h3 className="drawer-section-title">Métadonnées</h3>
            <div className="meta-tokens" style={{ marginTop: 0 }}>
              <span className="token">Zone : {stripLeadingSymbols(job.zone)}</span>
              <span className="token">Domaine : {stripLeadingSymbols(job.primary_domain)}</span>
              <span className="token">Source : {job.source}</span>
              <span className="token">Détectée : {formatDateTime(job.first_seen)}</span>
              {(job.matched_keywords || []).map((k) => (
                <span key={k} className="token">
                  {k}
                </span>
              ))}
            </div>
          </section>
        </div>
      </aside>
    </div>
  );
}
