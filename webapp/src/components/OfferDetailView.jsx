import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  Building2,
  Calendar,
  Check,
  ChevronLeft,
  ChevronRight,
  Compass,
  Euro,
  ExternalLink,
  EyeOff,
  FileText,
  Home,
  Layers,
  MapPin,
  Save,
  Star,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import {
  DOWNVOTE_REASONS,
  STATUS_LABELS,
  TRACK_CLEAN,
  formatContract,
  formatDateTime,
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
  onSavePipelineAndNotes,
}) {
  const [status, setStatus] = useState(interaction?.status || 'none');
  const [notes, setNotes] = useState(interaction?.notes || '');
  const [appliedAt, setAppliedAt] = useState(interaction?.appliedAt || '');
  const [saving, setSaving] = useState(false);

  const [details, setDetails] = useState(job?.structuredDetails || null);
  const [loadingDetails, setLoadingDetails] = useState(false);

  useEffect(() => {
    setStatus(interaction?.status || 'none');
    setNotes(interaction?.notes || '');
    setAppliedAt(interaction?.appliedAt || '');
  }, [job?.uid, interaction?.status, interaction?.notes, interaction?.appliedAt]);

  useEffect(() => {
    let cancelled = false;
    if (!job) return;

    if (job.structuredDetails && job.structuredDetails.available) {
      setDetails(job.structuredDetails);
      setLoadingDetails(false);
      return;
    }

    if (!job._docId) {
      setDetails({
        available: false,
        reason: 'Offre archivée — ouvre le lien officiel pour consulter le texte complet.',
      });
      setLoadingDetails(false);
      return;
    }

    setDetails(null);
    setLoadingDetails(true);
    fetch(`/api/jobs/${encodeURIComponent(job._docId)}/details`)
      .then((r) => (r.ok ? r.json() : null))
      .then((payload) => {
        if (cancelled) return;
        if (payload && payload.details) {
          setDetails(payload.details);
        } else {
          setDetails({
            available: false,
            reason: 'Impossible de charger la description structurée pour cette annonce.',
          });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setDetails({
            available: false,
            reason: 'Impossible de contacter le serveur pour charger la description complète.',
          });
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingDetails(false);
      });

    return () => {
      cancelled = true;
    };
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
  const trackTxt = TRACK_CLEAN[job.track] || stripLeadingSymbols(job.track_label) || '—';
  const locTxt = formatLocation(job.location) || 'Non précisée';
  const zoneTxt = stripLeadingSymbols(job.zone) || '—';
  const domainTxt = stripLeadingSymbols(job.primary_domain) || '—';
  const contractTxt = formatContract(job.duration_or_contract) || 'Temps plein / Non précisé';
  const compensationTxt = job.compensation || 'Non précisée';

  const rawReasons = Array.isArray(job.fit_reasons) ? job.fit_reasons : [];
  const strengths = rawReasons.filter((r) => String(r).startsWith('✓'));
  const cautions = rawReasons.filter((r) => !String(r).startsWith('✓'));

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
    <div className="detail-page">
      <div className="detail-nav-bar">
        <button type="button" className="btn-secondary" onClick={onBack}>
          <ArrowLeft size={15} />
          <span>Retour aux offres</span>
        </button>

        {totalCount > 1 && currentIndex >= 0 && (
          <div className="detail-pager">
            <span className="meta-note">
              Offre {currentIndex + 1} / {totalCount}
            </span>
            <button
              type="button"
              className="btn-secondary"
              style={{ padding: '6px 9px' }}
              disabled={currentIndex <= 0}
              onClick={onPrev}
              title="Offre précédente"
            >
              <ChevronLeft size={15} />
              <span>Précédente</span>
            </button>
            <button
              type="button"
              className="btn-secondary"
              style={{ padding: '6px 9px' }}
              disabled={currentIndex >= totalCount - 1}
              onClick={onNext}
              title="Offre suivante"
            >
              <span>Suivante</span>
              <ChevronRight size={15} />
            </button>
          </div>
        )}
      </div>

      {/* En-tête uniforme de la fiche */}
      <section className="panel-card detail-hero">
        <div className="detail-hero-top">
          <div style={{ minWidth: 0 }}>
            <div className="detail-kicker">
              <span>{trackTxt}</span>
              <span className="fact-sep">·</span>
              <span>{job.source || 'Source veille'}</span>
              {status !== 'none' && (
                <>
                  <span className="fact-sep">·</span>
                  <span className={`token status-pill status-${status}`}>
                    {STATUS_LABELS[status] || status}
                  </span>
                </>
              )}
            </div>
            <h1 className="detail-title">{job.title}</h1>
            <p className="detail-company-line">
              <strong>{job.company}</strong>
              {job.company_tag ? ` · ${job.company_tag}` : ''}
            </p>
          </div>

          <div className="detail-score-box">
            <span className={`score-badge ${scoreTone(job.chance_pct)}`} style={{ fontSize: '0.95rem', padding: '5px 12px' }}>
              {job.chance_pct ?? 0} % match
            </span>
            <span className="meta-note" style={{ fontSize: '0.76rem' }}>
              Score technique : {job.score ?? 0}
            </span>
          </div>
        </div>

        <div className="detail-actions-row">
          <div className="actions-left">
            <div className="vote-group" role="group" aria-label="Avis sur l'offre">
              <button
                type="button"
                className={`vote-btn ${vote === 'up' ? 'is-up' : ''}`}
                aria-pressed={vote === 'up'}
                onClick={() => onVote(job, 'up')}
              >
                <ThumbsUp size={15} />
              </button>
              <button
                type="button"
                className={`vote-btn ${vote === 'down' ? 'is-down' : ''}`}
                aria-pressed={vote === 'down'}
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
          </div>

          {job.url && job.url !== '#' && (
            <a
              className="btn-primary"
              href={job.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              <span>Postuler / Site officiel</span>
              <ExternalLink size={14} />
            </a>
          )}
        </div>

        {vote === 'down' && (
          <div className="down-reasons">
            <span className="down-reasons-label">Pourquoi cette offre ne convient pas ?</span>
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

      {/* Section 1 : Fiche synthétique standardisée (même grille 2x3 pour chaque offre) */}
      <section className="panel-card">
        <h2 className="detail-section-heading">1. Fiche synthétique</h2>
        <div className="facts-grid">
          <div className="fact-tile">
            <div className="fact-tile-label">
              <MapPin size={14} />
              <span>Localisation &amp; Zone</span>
            </div>
            <div className="fact-tile-val">{locTxt}</div>
            <div className="fact-tile-sub">{zoneTxt}</div>
          </div>

          <div className="fact-tile">
            <div className="fact-tile-label">
              <Layers size={14} />
              <span>Domaine principal</span>
            </div>
            <div className="fact-tile-val">{domainTxt}</div>
            <div className="fact-tile-sub">Piste : {trackTxt}</div>
          </div>

          <div className="fact-tile">
            <div className="fact-tile-label">
              <Building2 size={14} />
              <span>Contrat / Durée</span>
            </div>
            <div className="fact-tile-val">{contractTxt}</div>
            <div className="fact-tile-sub">Source : {job.source || '—'}</div>
          </div>

          <div className="fact-tile">
            <div className="fact-tile-label">
              <Euro size={14} />
              <span>Rémunération</span>
            </div>
            <div className="fact-tile-val">{compensationTxt}</div>
            <div className="fact-tile-sub">Selon annonce officielle</div>
          </div>

          <div className="fact-tile">
            <div className="fact-tile-label">
              <Home size={14} />
              <span>Télétravail</span>
            </div>
            <div className="fact-tile-val">{job.remote ? 'Oui / Hybride ouvert' : 'Présentiel ou non précisé'}</div>
            <div className="fact-tile-sub">Vérifier les modalités</div>
          </div>

          <div className="fact-tile">
            <div className="fact-tile-label">
              <Calendar size={14} />
              <span>Détectée par la veille</span>
            </div>
            <div className="fact-tile-val">{formatDateTime(job.first_seen)}</div>
            <div className="fact-tile-sub">
              {job.desc_chars ? `${job.desc_chars} caractères analysés` : 'Fiche indexée'}
            </div>
          </div>
        </div>
      </section>

      {/* Section 2 : Analyse de compatibilité (même structure pour chaque offre) */}
      <section className="panel-card">
        <h2 className="detail-section-heading">2. Analyse de compatibilité avec ton profil</h2>

        {job.summary_fr && (
          <p className="detail-summary-callout">{job.summary_fr}</p>
        )}

        <div className="two-col" style={{ marginBottom: 14 }}>
          <div>
            <h3 className="drawer-section-title">Points forts détectés</h3>
            {strengths.length > 0 ? (
              <ul className="reasons" style={{ marginTop: 0 }}>
                {strengths.map((r, idx) => (
                  <li key={idx} className="reason ok">
                    <Check size={14} />
                    <span>{stripLeadingSymbols(r)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="meta-note">Aucun point fort spécifique remonté.</p>
            )}
          </div>

          <div>
            <h3 className="drawer-section-title">Points d'attention &amp; prérequis</h3>
            {cautions.length > 0 || (job.warnings && job.warnings.length > 0) ? (
              <ul className="reasons" style={{ marginTop: 0 }}>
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
            ) : (
              <p className="meta-note">Aucun blocage majeur détecté sur cette fiche.</p>
            )}
          </div>
        </div>

        <div>
          <h3 className="drawer-section-title">Compétences &amp; mots-clés repérés</h3>
          {Array.isArray(job.matched_keywords) && job.matched_keywords.length > 0 ? (
            <div className="meta-tokens" style={{ marginTop: 0 }}>
              {job.matched_keywords.map((kw) => (
                <span key={kw} className="token">
                  {kw}
                </span>
              ))}
            </div>
          ) : (
            <p className="meta-note">Aucun mot-clé technique spécifique.</p>
          )}
        </div>
      </section>

      {/* Section 3 : Contenu détaillé uniformisé de l'annonce */}
      <section className="panel-card">
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 10,
            marginBottom: 12,
          }}
        >
          <h2 className="detail-section-heading" style={{ margin: 0 }}>
            3. Contenu détaillé de l'offre
          </h2>
          {details?.available && (
            <span className="token">Structure uniformisée</span>
          )}
        </div>

        {loadingDetails ? (
          <div className="detail-skeleton">
            <div className="skel-bar" style={{ width: '42%' }} />
            <div className="skel-bar" style={{ width: '92%' }} />
            <div className="skel-bar" style={{ width: '84%' }} />
            <div className="skel-bar" style={{ width: '68%' }} />
          </div>
        ) : details?.available ? (
          <div className="structured-body">
            {details.overview && details.overview.length > 0 && (
              <div className="structured-block">
                <h3 className="drawer-section-title">Contexte &amp; présentation</h3>
                {details.overview.map((p, idx) => (
                  <p key={idx} className="structured-para">
                    {p}
                  </p>
                ))}
              </div>
            )}

            {details.missions && details.missions.length > 0 && (
              <div className="structured-block">
                <h3 className="drawer-section-title">Missions &amp; responsabilités</h3>
                <ul className="bullet-list">
                  {details.missions.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            {details.requirements && details.requirements.length > 0 && (
              <div className="structured-block">
                <h3 className="drawer-section-title">Profil &amp; compétences recherchées</h3>
                <ul className="bullet-list">
                  {details.requirements.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            {details.benefits && details.benefits.length > 0 && (
              <div className="structured-block">
                <h3 className="drawer-section-title">Environnement &amp; avantages</h3>
                <ul className="bullet-list">
                  {details.benefits.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        ) : (
          <div className="detail-fallback-box">
            <Compass size={18} />
            <div style={{ flex: 1 }}>
              <div style={{ fontWeight: 600, marginBottom: 2 }}>
                Texte complet hébergé sur le site officiel
              </div>
              <div className="meta-note">
                {details?.reason ||
                  'Le site source ne permet pas l’extraction directe du texte complet.'}
              </div>
            </div>
            {job.url && job.url !== '#' && (
              <a
                className="btn-secondary"
                href={job.url}
                target="_blank"
                rel="noopener noreferrer"
              >
                <span>Lire sur le site</span>
                <ExternalLink size={14} />
              </a>
            )}
          </div>
        )}
      </section>

      {/* Section 4 : Suivi de candidature & notes privées */}
      <section className="panel-card">
        <h2 className="detail-section-heading" style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
          <FileText size={16} />
          <span>4. Mon suivi de candidature &amp; notes privées</span>
        </h2>

        <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="form-grid">
            <div className="field-group">
              <label className="field-label" htmlFor="detailStatus">
                Statut d'avancement
              </label>
              <select
                id="detailStatus"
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
              <label className="field-label" htmlFor="detailAppliedAt">
                Date de candidature / relance
              </label>
              <input
                id="detailAppliedAt"
                type="date"
                className="text-input"
                value={appliedAt}
                onChange={(e) => setAppliedAt(e.target.value)}
              />
            </div>
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="detailNotes">
              Notes personnelles (privées sur ton compte)
            </label>
            <textarea
              id="detailNotes"
              className="textarea-input"
              maxLength={4000}
              placeholder="Contact recruteur, questions techniques à préparer, rémunération évoquée, prochaines étapes…"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
            <span className="meta-note">
              {interaction?.updatedAt
                ? `Dernière sauvegarde : ${formatDateTime(interaction.updatedAt)}`
                : 'Aucune note enregistrée pour cette offre'}
            </span>
            <button type="submit" className="btn-accent" disabled={saving}>
              <Save size={15} />
              <span>{saving ? 'Enregistrement…' : 'Enregistrer le suivi'}</span>
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
