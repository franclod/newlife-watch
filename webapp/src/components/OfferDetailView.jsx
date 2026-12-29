import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  EyeOff,
  RefreshCw,
  Save,
  Send,
  Sparkles,
  Star,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import {
  DOWNVOTE_REASONS,
  STATUS_LABELS,
  TRACK_CLEAN,
  formatContract,
  formatLocation,
  scoreTone,
  stripLeadingSymbols,
} from '../constants.js';

export default function OfferDetailView({
  job,
  interaction,
  currentIndex,
  totalCount,
  onBack,
  onPrev,
  onNext,
  onVote,
  onVoteReason,
  onToggleFavorite,
  onHide,
  onToggleAgentQueue,
  onSavePipelineAndNotes,
}) {
  const [status, setStatus] = useState(interaction?.status || 'none');
  const [notes, setNotes] = useState(interaction?.notes || '');
  const [appliedAt, setAppliedAt] = useState(interaction?.appliedAt || '');
  const [saving, setSaving] = useState(false);

  const [details, setDetails] = useState(job?.structuredDetails || null);
  const [aiBrief, setAiBrief] = useState(job?.aiBriefFr || null);
  const [aiEnabled, setAiEnabled] = useState(true);
  const [loading, setLoading] = useState(false);
  const request = useRef(null);

  useEffect(() => {
    setStatus(interaction?.status || 'none');
  }, [interaction?.status]);

  useEffect(() => {
    setNotes(interaction?.notes || '');
  }, [interaction?.notes]);

  useEffect(() => {
    setAppliedAt(interaction?.appliedAt || '');
  }, [interaction?.appliedAt]);

  async function loadOfferBrief(forceRefresh = false) {
    if (!job?._docId) {
      setDetails({ available: false, reason: 'Offre archivée.' });
      setAiBrief({ available: false, reason: 'archived' });
      setLoading(false);
      return;
    }

    if (!forceRefresh && job.aiBriefFr?.available) {
      setAiBrief(job.aiBriefFr);
      if (job.structuredDetails) setDetails(job.structuredDetails);
      setLoading(false);
      return;
    }

    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    try {
      const qs = forceRefresh ? '?refresh=1' : '';
      const resp = await fetch(`/api/jobs/${encodeURIComponent(job._docId)}/details${qs}`, {
        signal: controller.signal,
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const payload = await resp.json();
      if (controller.signal.aborted) return;
      setAiEnabled(payload.aiEnabled !== false);
      setDetails(payload.details || null);
      setAiBrief(payload.aiBrief || null);
    } catch {
      if (!controller.signal.aborted) setAiBrief({ available: false, reason: 'network_error' });
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  useEffect(() => {
    setDetails(job?.structuredDetails || null);
    setAiBrief(job?.aiBriefFr || null);
    loadOfferBrief(false);
    return () => request.current?.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.uid, job?._docId]);

  useEffect(() => {
    function onKeyDown(e) {
      if (
        e.target &&
        (e.target.tagName === 'INPUT' ||
          e.target.tagName === 'TEXTAREA' ||
          e.target.tagName === 'SELECT')
      ) {
        return;
      }
      if (e.key === 'Escape') onBack();
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onBack]);

  if (!job) return null;

  const vote = interaction?.vote || '';
  const voteReason = interaction?.voteReason || '';
  const isFav = Boolean(interaction?.favorite);
  const liveStatus = interaction?.status || 'none';
  const isQueuedForAgent = liveStatus === 'to_apply';
  const tracked = liveStatus !== 'none' && !isQueuedForAgent;
  const chancePct = Math.max(0, Math.min(100, Number(job.chance_pct || 0)));

  const trackTxt = TRACK_CLEAN[job.track] || stripLeadingSymbols(job.track_label) || 'France';
  const locTxt = formatLocation(job.location) || 'Non précisée';
  const domainTxt = stripLeadingSymbols(job.primary_domain) || '—';
  const contractTxt = formatContract(job.duration_or_contract) || 'Temps plein';
  const compensationTxt = job.compensation || 'Non précisée';

  const rawReasons = Array.isArray(job.fit_reasons) ? job.fit_reasons : [];
  const strengths = rawReasons.filter((r) => String(r).startsWith('✓'));
  const cautions = rawReasons.filter((r) => !String(r).startsWith('✓'));

  const showDateField = status === 'applied' || status === 'interview' || status === 'offer';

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

  const hasAi = Boolean(aiBrief && aiBrief.available);
  const stackItems =
    hasAi && aiBrief.stack_fr?.length > 0
      ? aiBrief.stack_fr
      : Array.isArray(job.matched_keywords)
      ? job.matched_keywords
      : [];

  return (
    <div className="brief-page">
      <div className="brief-topbar">
        <button type="button" className="btn-secondary brief-back-btn" onClick={onBack}>
          <ArrowLeft size={15} />
          <span>Retour</span>
        </button>

        <div className="brief-topbar-right">
          {totalCount > 1 && currentIndex >= 0 && (
            <div className="brief-pager">
              <span className="meta-note hide-xs">
                {currentIndex + 1} / {totalCount}
              </span>
              <button
                type="button"
                className="icon-square-btn"
                disabled={currentIndex <= 0}
                onClick={onPrev}
                aria-label="Offre précédente"
                title="Offre précédente"
              >
                <ChevronLeft size={16} />
              </button>
              <button
                type="button"
                className="icon-square-btn"
                disabled={currentIndex >= totalCount - 1}
                onClick={onNext}
                aria-label="Offre suivante"
                title="Offre suivante"
              >
                <ChevronRight size={16} />
              </button>
            </div>
          )}

          {job.url && job.url !== '#' && (
            <a
              className="btn-secondary"
              href={job.url}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Ouvrir l’annonce"
            >
              <span className="hide-xs">Annonce</span>
              <ExternalLink size={14} />
            </a>
          )}

          {(!job.availability?.expired || liveStatus !== 'none') && <button
            type="button"
            className={isQueuedForAgent ? 'btn-accent is-queued-btn' : 'btn-accent'}
            aria-pressed={tracked ? undefined : isQueuedForAgent}
            onClick={() => onToggleAgentQueue(job)}
          >
            {isQueuedForAgent ? (
              <>
                <Check size={15} />
                <span>En file</span>
              </>
            ) : (
              <>
                <Send size={14} />
                <span>{tracked ? 'Voir le suivi' : 'Postuler'}</span>
              </>
            )}
          </button>}
        </div>
      </div>

      {(job.archived || job.availability?.expired) && (
        <p className="offer-warning">{job.availability?.expired
          ? `Offre expirée · ${job.availability.reason}` : 'Offre hors catalogue · disponibilité à vérifier sur le site source'}</p>
      )}
      <div className="brief-grid">
        <article className="brief-main">
          <header className="brief-header">
            <div className="brief-kicker">
              <span className="brief-pill">{trackTxt}</span>
              <span>{locTxt}</span>
              {job.source && (
                <>
                  <span className="fact-sep">·</span>
                  <span>{job.source}</span>
                </>
              )}
              {liveStatus !== 'none' && (
                <span className={`token status-pill status-${liveStatus}`}>
                  {STATUS_LABELS[liveStatus] || liveStatus}
                </span>
              )}
            </div>

            <h1 className="brief-title">{job.title}</h1>

            <p className="brief-company">
              <strong>{job.company}</strong>
              {job.company_tag ? ` — ${job.company_tag}` : ''}
            </p>

            <div className="brief-action-strip">
              <div className="vote-group" role="group" aria-label="Donner un avis">
                <button
                  type="button"
                  className={`vote-btn ${vote === 'up' ? 'is-up' : ''}`}
                  aria-pressed={vote === 'up'}
                  title="Intéressé"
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
                <span>{isFav ? 'Favori' : 'Enregistrer'}</span>
              </button>

              <button
                type="button"
                className="act-btn is-hide"
                onClick={() => {
                  onHide(job);
                  onBack();
                }}
              >
                <EyeOff size={15} />
                <span>Masquer</span>
              </button>

              {aiEnabled && !loading && (
                <button
                  type="button"
                  className="act-btn"
                  style={{ marginLeft: 'auto' }}
                  onClick={() => loadOfferBrief(true)}
                  title="Actualiser le résumé IA en français"
                  aria-label="Régénérer le résumé IA en français"
                >
                  <RefreshCw size={14} />
                  <span className="hide-xs">Régénérer</span>
                </button>
              )}
            </div>

            {vote === 'down' && (
              <div className="down-reasons">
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
          </header>

          {loading ? (
            <div className="brief-loading">
              <div className="brief-loading-head">
                <Sparkles size={15} />
                <span>Synthèse du poste en français…</span>
              </div>
              <div className="detail-skeleton">
                <div className="skel-bar" style={{ width: '92%' }} />
                <div className="skel-bar" style={{ width: '78%' }} />
                <div className="skel-bar" style={{ width: '35%', marginTop: 12 }} />
                <div className="skel-bar" style={{ width: '88%' }} />
                <div className="skel-bar" style={{ width: '76%' }} />
              </div>
            </div>
          ) : hasAi ? (
            <div className="brief-sections">
              <section className="brief-callout">
                <p className="brief-pitch">{aiBrief.pitch_fr}</p>
                {aiBrief.verdict_fr && <p className="brief-verdict">{aiBrief.verdict_fr}</p>}
              </section>

              <section className="brief-section">
                <h2 className="brief-section-title">Missions</h2>
                {aiBrief.missions_fr?.length > 0 ? (
                  <ul className="brief-list">
                    {aiBrief.missions_fr.map((m, idx) => (
                      <li key={idx}>{m}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="meta-note">Missions non détaillées dans l’annonce.</p>
                )}
              </section>

              <section className="brief-section">
                <h2 className="brief-section-title">Profil &amp; stack</h2>
                {aiBrief.profil_fr?.length > 0 ? (
                  <ul className="brief-list">
                    {aiBrief.profil_fr.map((p, idx) => (
                      <li key={idx}>{p}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="meta-note">Prérequis non détaillés dans l’annonce.</p>
                )}

                {stackItems.length > 0 && (
                  <div className="brief-stack">
                    {stackItems.map((tag) => (
                      <span key={tag} className="token">
                        {tag}
                      </span>
                    ))}
                  </div>
                )}
              </section>

              <section className="brief-section">
                <h2 className="brief-section-title">Conditions</h2>
                {aiBrief.conditions_fr?.length > 0 ? (
                  <ul className="brief-list">
                    {aiBrief.conditions_fr.map((c, idx) => (
                      <li key={idx}>{c}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="meta-note">
                    {contractTxt} · {locTxt} ·{' '}
                    {job.remote ? 'Télétravail possible' : 'Présentiel / non précisé'}.
                  </p>
                )}
              </section>

              {details?.available && (
                <details className="brief-raw-details">
                  <summary>Voir le texte extrait de l’annonce</summary>
                  <div className="brief-raw-body">
                    {[
                      ...(details.overview || []),
                      ...(details.missions || []),
                      ...(details.requirements || []),
                      ...(details.benefits || []),
                    ].map((line, i) => (
                      <p key={i}>{line}</p>
                    ))}
                  </div>
                </details>
              )}
            </div>
          ) : (
            <div className="brief-sections">
              {job.summary_fr && (
                <section className="brief-callout">
                  <p className="brief-pitch">{job.summary_fr}</p>
                </section>
              )}

              {details?.available ? (
                <>
                  {details.overview?.length > 0 && (
                    <section className="brief-section">
                      <h2 className="brief-section-title">Présentation</h2>
                      {details.overview.map((p, i) => (
                        <p key={i} className="structured-para">
                          {p}
                        </p>
                      ))}
                    </section>
                  )}
                  {details.missions?.length > 0 && (
                    <section className="brief-section">
                      <h2 className="brief-section-title">Missions</h2>
                      <ul className="brief-list">
                        {details.missions.map((m, i) => (
                          <li key={i}>{m}</li>
                        ))}
                      </ul>
                    </section>
                  )}
                  {details.requirements?.length > 0 && (
                    <section className="brief-section">
                      <h2 className="brief-section-title">Profil attendu</h2>
                      <ul className="brief-list">
                        {details.requirements.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </section>
                  )}
                  {details.benefits?.length > 0 && (
                    <section className="brief-section">
                      <h2 className="brief-section-title">Conditions</h2>
                      <ul className="brief-list">
                        {details.benefits.map((b, i) => (
                          <li key={i}>{b}</li>
                        ))}
                      </ul>
                    </section>
                  )}
                </>
              ) : (
                <section className="brief-section">
                  <h2 className="brief-section-title">Annonce complète</h2>
                  <p className="meta-note">
                    {details?.reason || 'Ouvre le site officiel pour consulter le descriptif complet.'}
                  </p>
                </section>
              )}
            </div>
          )}
        </article>

        <aside className="brief-rail">
          {/* Card 1: Match & essential facts combined */}
          <section className="panel-card brief-rail-card">
            <div className="rail-score-head">
              <div>
                <div className="rail-label">Compatibilité</div>
                <div className="rail-score-num">{chancePct} %</div>
              </div>
              <span className={`score-badge ${scoreTone(chancePct)}`}>
                Score {job.score ?? 0}
              </span>
            </div>

            <div className="bar-track" style={{ marginBottom: 14 }}>
              <div
                className={`bar-fill ${
                  chancePct >= 70 ? '' : chancePct >= 55 ? 'caution' : 'danger'
                }`}
                style={{ width: `${chancePct}%` }}
              />
            </div>

            {(strengths.length > 0 || cautions.length > 0 || (job.warnings && job.warnings.length > 0)) && (
              <ul className="reasons rail-reasons">
                {strengths.map((r, idx) => (
                  <li key={`s-${idx}`} className="reason ok">
                    <Check size={14} />
                    <span>{stripLeadingSymbols(r)}</span>
                  </li>
                ))}
                {cautions.map((r, idx) => (
                  <li key={`c-${idx}`} className="reason warn">
                    <AlertTriangle size={14} />
                    <span>{stripLeadingSymbols(r)}</span>
                  </li>
                ))}
                {(job.warnings || []).map((w, idx) => (
                  <li key={`w-${idx}`} className="reason warn">
                    <AlertTriangle size={14} />
                    <span>{stripLeadingSymbols(w)}</span>
                  </li>
                ))}
              </ul>
            )}

            <dl className="rail-kv rail-kv-compact">
              <div>
                <dt>Domaine</dt>
                <dd>{domainTxt}</dd>
              </div>
              <div>
                <dt>Contrat</dt>
                <dd>{contractTxt}</dd>
              </div>
              <div>
                <dt>Salaire</dt>
                <dd>{compensationTxt}</dd>
              </div>
              <div>
                <dt>Télétravail</dt>
                <dd>{job.remote ? 'Oui / Hybride' : 'Non précisé'}</dd>
              </div>
            </dl>
          </section>

          {/* Card 2: Agent instructions & private tracking */}
          <section className="panel-card brief-rail-card">
            <h2 className="rail-title">Candidature &amp; consigne agent</h2>
            <form onSubmit={handleSave} className="rail-form">
              <div className="field-group">
                <label className="field-label" htmlFor="railStatus">
                  Statut
                </label>
                <select
                  id="railStatus"
                  className="select-input"
                  style={{ width: '100%' }}
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                >
                  <option value="none">Aucun statut</option>
                  <option value="to_apply">Sélectionnée (onglet Agent)</option>
                  <option value="review">À vérifier</option>
                  <option value="approved">Prêt à postuler</option>
                  <option value="manual_submit">À déposer manuellement</option>
                  <option value="applied">Postulé</option>
                  <option value="interview">Entretien</option>
                  <option value="offer">Offre reçue</option>
                  <option value="rejected">Refusé / clos</option>
                </select>
              </div>

              {showDateField && (
                <div className="field-group">
                  <label className="field-label" htmlFor="railDate">
                    Date
                  </label>
                  <input
                    id="railDate"
                    type="date"
                    className="text-input"
                    value={appliedAt}
                    onChange={(e) => setAppliedAt(e.target.value)}
                  />
                </div>
              )}

              <div className="field-group">
                <label className="field-label" htmlFor="railNotes">
                  Consigne pour l’agent / notes privées
                </label>
                <textarea
                  id="railNotes"
                  className="textarea-input"
                  style={{ minHeight: 96 }}
                  maxLength={4000}
                  placeholder="Ex : insister sur mes projets Simulink / commande moteur, dispo immédiate, prétentions…"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </div>

              <button type="submit" className="btn-primary" disabled={saving}>
                <Save size={14} />
                <span>{saving ? 'Enregistrement…' : 'Enregistrer'}</span>
              </button>
            </form>
          </section>
        </aside>
      </div>
    </div>
  );
}
