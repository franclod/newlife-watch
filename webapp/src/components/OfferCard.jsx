import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  EyeOff,
  FileText,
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
  formatContract,
  formatLocation,
  scoreTone,
  stripLeadingSymbols,
} from '../constants.js';

export default function OfferCard({
  job,
  interaction,
  showAllReasons = false,
  onVote,
  onVoteReason,
  onToggleFavorite,
  onHide,
  onStatusChange,
  onOpenDetail,
}) {
  const isNew = daysAgo(job.first_seen) <= 2;
  const vote = interaction?.vote || '';
  const voteReason = interaction?.voteReason || '';
  const isFav = Boolean(interaction?.favorite);
  const status = interaction?.status || 'none';
  const hasNotes = Boolean(interaction?.notes && interaction.notes.trim());

  const trackTxt = TRACK_CLEAN[job.track] || stripLeadingSymbols(job.track_label);
  const locTxt = formatLocation(job.location);
  const contractTxt = formatContract(job.duration_or_contract);
  const ageTxt = formatAge(job.first_seen);

  const facts = [
    <span key="comp" className="fact-company">
      {job.company}
    </span>,
  ];
  if (locTxt) facts.push(<span key="loc">{locTxt}</span>);
  if (trackTxt) facts.push(<span key="track">{trackTxt}</span>);
  if (contractTxt && contractTxt !== 'Temps plein') facts.push(<span key="ct">{contractTxt}</span>);
  if (job.compensation) facts.push(<span key="pay">{job.compensation}</span>);
  if (job.remote) {
    facts.push(
      <span key="rem" className="fact-remote">
        Télétravail
      </span>
    );
  }
  if (ageTxt) facts.push(<span key="age">{ageTxt}</span>);

  const rawReasons = Array.isArray(job.fit_reasons) ? job.fit_reasons : [];
  const visibleReasons = showAllReasons
    ? rawReasons
    : rawReasons.filter((r) => String(r).startsWith('⚠'));

  const titleLower = String(job.title || '').toLowerCase();
  const domTxt = stripLeadingSymbols(job.primary_domain);
  const kwFiltered = (job.matched_keywords || [])
    .filter((k) => k && !titleLower.includes(k.toLowerCase()))
    .slice(0, 2);
  const tokens = [domTxt, ...kwFiltered]
    .filter((v, idx, arr) => v && arr.indexOf(v) === idx)
    .slice(0, 3);

  function handleCardClick(e) {
    if (e.target.closest('button, a, select, input, textarea, [data-no-card-open="true"]')) {
      return;
    }
    onOpenDetail(job);
  }

  return (
    <article
      className="offer offer-clickable"
      onClick={handleCardClick}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          if (e.target === e.currentTarget) {
            e.preventDefault();
            onOpenDetail(job);
          }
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
            {isNew && <span className="new-dot" title="Détectée récemment" />}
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

      {job.summary_fr && <p className="offer-summary">{job.summary_fr}</p>}

      {visibleReasons.length > 0 && (
        <ul className="reasons">
          {visibleReasons.map((r, idx) => {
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
      )}

      {(tokens.length > 0 || (job.warnings && job.warnings.length > 0) || status !== 'none') && (
        <div className="meta-tokens">
          {status !== 'none' && (
            <span className={`token status-pill status-${status}`}>
              {STATUS_LABELS[status] || status}
            </span>
          )}
          {tokens.map((t) => (
            <span key={t} className="token">
              {t}
            </span>
          ))}
          {(job.warnings || []).map((w) => (
            <span key={w} className="token warn">
              {stripLeadingSymbols(w)}
            </span>
          ))}
        </div>
      )}

      <div className="offer-actions">
        <div className="actions-left">
          <div className="vote-group" role="group" aria-label="Avis sur l'offre">
            <button
              type="button"
              className={`vote-btn ${vote === 'up' ? 'is-up' : ''}`}
              aria-pressed={vote === 'up'}
              title="Cette offre m'intéresse"
              onClick={() => onVote(job, 'up')}
            >
              <ThumbsUp size={15} />
            </button>
            <button
              type="button"
              className={`vote-btn ${vote === 'down' ? 'is-down' : ''}`}
              aria-pressed={vote === 'down'}
              title="Pas intéressé"
              onClick={() => onVote(job, 'down')}
            >
              <ThumbsDown size={15} />
            </button>
          </div>

          <button
            type="button"
            className={`act-btn ${isFav ? 'is-fav' : ''}`}
            aria-pressed={isFav}
            onClick={() => onToggleFavorite(job)}
          >
            <Star size={15} fill={isFav ? 'currentColor' : 'none'} />
            <span>{isFav ? 'Enregistrée' : 'Favori'}</span>
          </button>

          <select
            className="status-select"
            aria-label="Statut de candidature"
            value={status}
            onChange={(e) => onStatusChange(job, e.target.value)}
          >
            <option value="none">Suivi…</option>
            <option value="to_apply">À postuler</option>
            <option value="applied">Postulé</option>
            <option value="interview">Entretien</option>
            <option value="offer">Offre reçue</option>
            <option value="rejected">Refusé / clos</option>
          </select>

          {hasNotes && (
            <button
              type="button"
              className="act-btn"
              onClick={() => onOpenDetail(job)}
              title="Voir mes notes"
            >
              <FileText size={15} />
              <span>Notes ✓</span>
            </button>
          )}

          <button
            type="button"
            className="act-btn is-hide"
            onClick={() => onHide(job)}
            title="Masquer cette offre"
          >
            <EyeOff size={15} />
          </button>
        </div>

        <button
          type="button"
          className="btn-primary"
          onClick={() => onOpenDetail(job)}
        >
          <span>Ouvrir la fiche</span>
          <ArrowRight size={14} />
        </button>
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
