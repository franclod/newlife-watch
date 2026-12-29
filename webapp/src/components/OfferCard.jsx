import React from 'react';
import {
  AlertTriangle,
  Check,
  EyeOff,
  FileText,
  Send,
  Star,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import {
  DOWNVOTE_REASONS,
  STATUS_LABELS,
  TRACK_CLEAN,
  daysAgo,
  formatAge,
  formatLocation,
  scoreTone,
  stripLeadingSymbols,
} from '../constants.js';

export default function OfferCard({
  job,
  interaction,
  onVote,
  onVoteReason,
  onToggleFavorite,
  onHide,
  onToggleAgentQueue,
  onOpenDetail,
}) {
  const isNew = daysAgo(job.first_seen) <= 2;
  const vote = interaction?.vote || '';
  const voteReason = interaction?.voteReason || '';
  const isFav = Boolean(interaction?.favorite);
  const status = interaction?.status || 'none';
  const isQueuedForAgent = status === 'to_apply';
  const hasNotes = Boolean(interaction?.notes && interaction.notes.trim());

  const locTxt = formatLocation(job.location);
  const ageTxt = formatAge(job.first_seen);
  const trackBadge = job.track && job.track !== 'startups' ? TRACK_CLEAN[job.track] : '';

  const facts = [
    <span key="comp" className="fact-company">
      {job.company}
    </span>,
  ];
  if (locTxt) facts.push(<span key="loc">{locTxt}</span>);
  if (trackBadge) facts.push(<span key="track">{trackBadge}</span>);
  if (job.compensation) {
    facts.push(
      <span key="pay" className="fact-pay">
        {job.compensation}
      </span>
    );
  }
  if (job.remote) {
    facts.push(
      <span key="rem" className="fact-remote">
        Télétravail
      </span>
    );
  }
  if (ageTxt) facts.push(<span key="age">{ageTxt}</span>);

  // Only surface real cautions/warnings on list cards; full match breakdown lives in OfferDetailView
  const rawReasons = Array.isArray(job.fit_reasons) ? job.fit_reasons : [];
  const warningText =
    rawReasons
      .filter((r) => String(r).startsWith('⚠'))
      .map((r) => stripLeadingSymbols(r))
      .concat((job.warnings || []).map((w) => stripLeadingSymbols(w)))
      .filter((v, idx, arr) => v && arr.indexOf(v) === idx)[0] || '';

  function handleCardClick(e) {
    if (e.target.closest('button, a, select, input, textarea, [data-no-card-open="true"]')) {
      return;
    }
    onOpenDetail(job);
  }

  return (
    <article
      className={`offer offer-clickable ${isQueuedForAgent ? 'is-queued' : ''}`}
      onClick={handleCardClick}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if ((e.key === 'Enter' || e.key === ' ') && e.target === e.currentTarget) {
          e.preventDefault();
          onOpenDetail(job);
        }
      }}
    >
      <div className="offer-head">
        <h3 className="offer-title">
          <button
            type="button"
            className="offer-title-btn"
            onClick={() => onOpenDetail(job)}
          >
            {isNew && <span className="new-dot" title="Détectée ces dernières 48 h" />}
            {job.title}
          </button>
        </h3>
        {job.chance_pct != null && (
          <span
            className={`score-badge ${scoreTone(job.chance_pct)}`}
            title="Compatibilité estimée avec ton profil"
          >
            {job.chance_pct} %
          </span>
        )}
      </div>

      <div className="offer-facts">
        {facts.map((el, i) => (
          <React.Fragment key={el.key}>
            {i > 0 && (
              <span className="fact-sep" aria-hidden="true">
                ·
              </span>
            )}
            {el}
          </React.Fragment>
        ))}
      </div>

      {(job.availability?.expired || job.archived) && (
        <div className="offer-warning">
          {job.availability?.expired ? `Expirée · ${job.availability.reason}` : 'Hors catalogue · disponibilité à vérifier'}
        </div>
      )}
      {job.summary_fr && <p className="offer-summary">{job.summary_fr}</p>}

      {warningText && (
        <div className="offer-warning">
          <AlertTriangle size={13} />
          <span>{warningText}</span>
        </div>
      )}

      <div className="offer-actions">
        <div className="actions-left">
          <div className="vote-group" role="group" aria-label="Avis sur l'offre">
            <button
              type="button"
              className={`vote-btn ${vote === 'up' ? 'is-up' : ''}`}
              aria-pressed={vote === 'up'}
              aria-label="Cette offre m'intéresse"
              title="Cette offre m'intéresse"
              onClick={() => onVote(job, 'up')}
            >
              <ThumbsUp size={14} />
            </button>
            <button
              type="button"
              className={`vote-btn ${vote === 'down' ? 'is-down' : ''}`}
              aria-pressed={vote === 'down'}
              aria-label="Pas intéressé"
              title="Pas intéressé"
              onClick={() => onVote(job, 'down')}
            >
              <ThumbsDown size={14} />
            </button>
          </div>

          <button
            type="button"
            className={`icon-act-btn ${isFav ? 'is-fav' : ''}`}
            aria-pressed={isFav}
            aria-label={isFav ? 'Retirer des favoris' : 'Ajouter aux favoris'}
            title={isFav ? 'Retirer des favoris' : 'Favori'}
            onClick={() => onToggleFavorite(job)}
          >
            <Star size={15} fill={isFav ? 'currentColor' : 'none'} />
          </button>

          <button
            type="button"
            className="icon-act-btn is-hide"
            aria-label="Masquer cette offre"
            title="Masquer"
            onClick={() => onHide(job)}
          >
            <EyeOff size={15} />
          </button>

          {hasNotes && (
            <button
              type="button"
              className="icon-act-btn is-noted"
              aria-label="Voir la consigne ou les notes"
              title="Consigne / notes enregistrées"
              onClick={() => onOpenDetail(job)}
            >
              <FileText size={14} />
            </button>
          )}
        </div>

        <div className="actions-right">
          {job.availability?.expired && status === 'none' ? null : status !== 'none' && !isQueuedForAgent ? (
            <button
              type="button"
              className={`token status-pill status-${status}`}
              onClick={() => onOpenDetail(job)}
            >
              {STATUS_LABELS[status] || status}
            </button>
          ) : (
            <button
              type="button"
              className={`agent-select-btn ${isQueuedForAgent ? 'is-selected' : ''}`}
              aria-pressed={isQueuedForAgent}
              aria-label={
                isQueuedForAgent
                  ? 'Retirer de la file agent'
                  : 'Confier cette offre à l’agent pour postuler'
              }
              onClick={() => onToggleAgentQueue(job)}
            >
              {isQueuedForAgent ? (
                <>
                  <Check size={14} />
                  <span>En file</span>
                </>
              ) : (
                <>
                  <Send size={13} />
                  <span>Postuler</span>
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {vote === 'down' && (
        <div className="down-reasons" role="group" aria-label="Motif du rejet">
          <span className="down-reasons-label">Pourquoi ?</span>
          {DOWNVOTE_REASONS.map((r) => (
            <button
              key={r.code}
              type="button"
              className={`reason-chip ${voteReason === r.code ? 'is-active' : ''}`}
              aria-pressed={voteReason === r.code}
              onClick={() => onVoteReason(job, r.code)}
            >
              {r.label}
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
