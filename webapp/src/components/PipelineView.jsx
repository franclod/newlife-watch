import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  ExternalLink,
  FileText,
  Printer,
  RotateCcw,
  Search,
  Send,
  ShieldAlert,
  X,
  Zap,
} from 'lucide-react';
import {
  PIPELINE_STAGES,
  STATUS_LABELS,
  formatLocation,
  scoreTone,
} from '../constants.js';

function buildJobProxy(it, jobsByUid) {
  const liveJob = jobsByUid.get(it.jobUid);
  return (
    liveJob || {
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
      compensation: '',
      fit_reasons: [],
      matched_keywords: [],
    }
  );
}

function openPrintableHtml(htmlContent) {
  if (!htmlContent) return;
  const win = window.open('', '_blank', 'noopener,noreferrer');
  if (!win) return;
  win.document.open();
  win.document.write(htmlContent);
  win.document.close();
  setTimeout(() => {
    try {
      win.focus();
      win.print();
    } catch {
      // User can still print manually from the opened window
    }
  }, 250);
}

function formatAgentBriefMarkdown(items, jobsByUid) {
  const lines = [
    `Traite ces ${items.length} offre${items.length > 1 ? 's' : ''} sélectionnée${items.length > 1 ? 's' : ''} dans NewLife avec newlife-apply :`,
    '',
  ];
  items.forEach((it, idx) => {
    const job = buildJobProxy(it, jobsByUid);
    const loc = formatLocation(job.location);
    const meta = [job.company, loc, job.compensation].filter(Boolean).join(' · ');
    const urg = it.urgent ? ' [URGENT]' : '';
    lines.push(`${idx + 1}. **${job.title}**${urg} — ${meta} (${job.chance_pct ?? 0} %)`);
    if (job.url && job.url !== '#') {
      lines.push(`   - Lien : ${job.url}`);
    }
    if (it.notes && it.notes.trim()) {
      lines.push(`   - Consigne : ${it.notes.trim()}`);
    }
  });
  return lines.join('\n');
}

function ReviewCard({ item, job, onOpenDetail, onApprove, onRequestRevision, onRemove }) {
  const pack = item.applicationPack || {};
  const [activeSubTab, setActiveSubTab] = useState('cv');
  const [letterDraft, setLetterDraft] = useState(pack.coverLetter || '');
  const [submitting, setSubmitting] = useState(false);

  React.useEffect(() => {
    setLetterDraft(pack.coverLetter || '');
  }, [pack.coverLetter]);

  const loc = formatLocation(job.location);

  async function handleApprove(urgentMode) {
    setSubmitting(true);
    try {
      await onApprove(job, { coverLetter: letterDraft, urgent: urgentMode });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <article className="review-card">
      <div className="queue-row-top">
        <div className="queue-row-info">
          <div className="queue-row-head">
            <button
              type="button"
              className="offer-title-btn queue-row-title"
              onClick={() => onOpenDetail(job)}
            >
              {job.title}
            </button>
            <span className="token status-pill status-review">À valider</span>
            {pack.lang && (
              <span className="token">{pack.lang === 'en' ? 'EN · sans photo' : 'FR · avec photo'}</span>
            )}
          </div>
          <div className="offer-facts" style={{ marginTop: 4 }}>
            <span className="fact-company">{job.company}</span>
            {loc && (
              <>
                <span className="fact-sep">·</span>
                <span>{loc}</span>
              </>
            )}
            {pack.cvFilename && (
              <>
                <span className="fact-sep">·</span>
                <span>{pack.cvFilename}</span>
              </>
            )}
          </div>
          {pack.cvSummary && <p className="review-summary">{pack.cvSummary}</p>}
        </div>

        <div className="queue-row-actions">
          {pack.cvHtml && (
            <button
              type="button"
              className="btn-secondary"
              onClick={() => openPrintableHtml(pack.cvHtml)}
              title="Ouvrir le CV pour impression / PDF"
            >
              <Printer size={14} />
              <span>PDF</span>
            </button>
          )}
          {job.url && job.url !== '#' && (
            <a
              className="icon-act-btn"
              href={job.url}
              target="_blank"
              rel="noopener noreferrer"
              title="Ouvrir l’annonce"
              aria-label="Ouvrir l’annonce"
            >
              <ExternalLink size={15} />
            </a>
          )}
          <button
            type="button"
            className="icon-act-btn is-hide"
            onClick={() => onRemove(job)}
            title="Retirer"
            aria-label="Retirer"
          >
            <X size={15} />
          </button>
        </div>
      </div>

      <div className="review-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'cv'}
          className={`pill-btn ${activeSubTab === 'cv' ? 'is-active' : ''}`}
          onClick={() => setActiveSubTab('cv')}
        >
          <FileText size={13} />
          <span>CV adapté</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'lm'}
          className={`pill-btn ${activeSubTab === 'lm' ? 'is-active' : ''}`}
          onClick={() => setActiveSubTab('lm')}
        >
          <span>Lettre de motivation</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'memo'}
          className={`pill-btn ${activeSubTab === 'memo' ? 'is-active' : ''}`}
          onClick={() => setActiveSubTab('memo')}
        >
          <ShieldAlert size={13} />
          <span>Mémo 20 % à réviser</span>
        </button>
      </div>

      <div className="review-panel">
        {activeSubTab === 'cv' && (
          pack.cvHtml ? (
            <iframe
              title={`Aperçu CV ${job.company}`}
              className="cv-preview-frame"
              sandbox=""
              srcDoc={pack.cvHtml}
            />
          ) : (
            <p className="meta-note">
              Le PDF est archivé dans les fichiers du projet ({pack.cvFilename || 'CV PDF'}).
            </p>
          )
        )}

        {activeSubTab === 'lm' && (
          <textarea
            className="lm-editor"
            rows={10}
            value={letterDraft}
            maxLength={6000}
            onChange={(e) => setLetterDraft(e.target.value)}
            placeholder="Lettre de motivation générée par Neon…"
          />
        )}

        {activeSubTab === 'memo' && (
          <div className="memo-box">
            {pack.revisionMemo ? (
              <pre className="memo-text">{pack.revisionMemo}</pre>
            ) : (
              <p className="meta-note">Aucun point extrapolé signalé pour cette offre.</p>
            )}
          </div>
        )}
      </div>

      <div className="review-actions">
        <button
          type="button"
          className="btn-accent"
          disabled={submitting}
          onClick={() => handleApprove(false)}
        >
          <CheckCircle2 size={15} />
          <span>Valider · Envoi 18h</span>
        </button>
        <button
          type="button"
          className="btn-urgent"
          disabled={submitting}
          onClick={() => handleApprove(true)}
          title="Envoyer par Antigravity Neon sous 15 min sans attendre 18h"
        >
          <Zap size={14} />
          <span>Valider · Urgent (&le; 15 min)</span>
        </button>
        <button
          type="button"
          className="btn-secondary"
          disabled={submitting}
          onClick={() => onRequestRevision(job)}
        >
          <RotateCcw size={14} />
          <span>Demander une retouche</span>
        </button>
      </div>
    </article>
  );
}

function AgentQueueRow({
  item,
  job,
  onOpenDetail,
  onSaveNotes,
  onToggleUrgent,
  onMarkApplied,
  onRemove,
}) {
  const [draftNote, setDraftNote] = useState(item.notes || '');
  const [savingNote, setSavingNote] = useState(false);

  React.useEffect(() => {
    setDraftNote(item.notes || '');
  }, [item.notes]);

  const isDirty = draftNote.trim() !== String(item.notes || '').trim();
  const isApproved = item.status === 'approved';
  const isUrgent = Boolean(item.urgent);
  const loc = formatLocation(job.location);

  async function handleSaveNote(e) {
    e.preventDefault();
    setSavingNote(true);
    try {
      await onSaveNotes(job, {
        status: item.status || 'to_apply',
        notes: draftNote.trim().slice(0, 4000),
        appliedAt: item.appliedAt || '',
        urgent: isUrgent,
      });
    } finally {
      setSavingNote(false);
    }
  }

  return (
    <article className={`queue-row ${isUrgent ? 'is-urgent' : ''}`}>
      <div className="queue-row-top">
        <div className="queue-row-info">
          <div className="queue-row-head">
            <button
              type="button"
              className="offer-title-btn queue-row-title"
              onClick={() => onOpenDetail(job)}
            >
              {job.title}
            </button>
            <span className={`token status-pill status-${item.status || 'to_apply'}`}>
              {isApproved ? 'Envoi validé' : 'Préparation CV/LM'}
            </span>
            <span className={`token inline-token ${isUrgent ? 'token-urgent' : ''}`}>
              {isUrgent ? <Zap size={12} /> : <Clock size={12} />}
              <span>{isUrgent ? 'Urgent ≤ 15 min' : 'Lot 18h00'}</span>
            </span>
            {job.chance_pct != null && (
              <span className={`score-badge ${scoreTone(job.chance_pct)}`}>
                {job.chance_pct} %
              </span>
            )}
          </div>
          <div className="offer-facts" style={{ marginTop: 4 }}>
            <span className="fact-company">{job.company}</span>
            {loc && (
              <>
                <span className="fact-sep">·</span>
                <span>{loc}</span>
              </>
            )}
            {job.compensation && (
              <>
                <span className="fact-sep">·</span>
                <span className="fact-pay">{job.compensation}</span>
              </>
            )}
          </div>
        </div>

        <div className="queue-row-actions">
          <button
            type="button"
            className={`btn-urgent-toggle ${isUrgent ? 'is-active' : ''}`}
            onClick={() => onToggleUrgent(job)}
            title={
              isUrgent
                ? 'Désactiver Urgent (repasser sur le lot de 18h00)'
                : 'Activer Urgent : passage Antigravity Neon sous 15 min'
            }
          >
            <Zap size={14} />
            <span>{isUrgent ? 'Urgent actif' : 'Urgent'}</span>
          </button>
          {job.url && job.url !== '#' && (
            <a
              className="icon-act-btn"
              href={job.url}
              target="_blank"
              rel="noopener noreferrer"
              title="Ouvrir l’annonce"
              aria-label="Ouvrir l’annonce"
            >
              <ExternalLink size={15} />
            </a>
          )}
          <button
            type="button"
            className="btn-secondary queue-applied-btn"
            onClick={() => onMarkApplied(job)}
            title="Passer en Postulé"
          >
            <CheckCircle2 size={14} />
            <span>Postulé</span>
          </button>
          <button
            type="button"
            className="icon-act-btn is-hide"
            onClick={() => onRemove(job)}
            title="Retirer de la sélection"
            aria-label="Retirer de la sélection"
          >
            <X size={15} />
          </button>
        </div>
      </div>

      <form className="queue-note-form" onSubmit={handleSaveNote}>
        <input
          type="text"
          className="queue-note-input"
          placeholder="Consigne optionnelle pour Neon (ex : inclure SCLE, angle élec puissance, dispo)…"
          value={draftNote}
          maxLength={4000}
          onChange={(e) => setDraftNote(e.target.value)}
        />
        {isDirty && (
          <button type="submit" className="btn-accent queue-save-btn" disabled={savingNote}>
            {savingNote ? '…' : 'Enregistrer'}
          </button>
        )}
      </form>
    </article>
  );
}

export default function PipelineView({
  user,
  jobsByUid,
  interactions,
  onSignIn,
  onStatusChange,
  onSavePipelineAndNotes,
  onToggleUrgent,
  onApproveApplication,
  onOpenDetail,
  onSwitchToOffers,
  onNotify,
}) {
  const [stageFilter, setStageFilter] = useState('all');
  const [queryText, setQueryText] = useState('');
  const [copied, setCopied] = useState(false);
  const [expandedArchiveUid, setExpandedArchiveUid] = useState('');

  const allTracked = useMemo(
    () =>
      Object.values(interactions)
        .filter((it) => it && it.status && it.status !== 'none')
        .sort((a, b) => {
          const urgDiff = Number(Boolean(b.urgent)) - Number(Boolean(a.urgent));
          if (urgDiff !== 0) return urgDiff;
          return String(b.updatedAt || '').localeCompare(String(a.updatedAt || ''));
        }),
    [interactions]
  );

  const manualSubmitItems = useMemo(
    () => allTracked.filter((it) => it.status === 'manual_submit'),
    [allTracked]
  );

  const reviewItems = useMemo(
    () => allTracked.filter((it) => it.status === 'review'),
    [allTracked]
  );

  const agentQueue = useMemo(
    () => allTracked.filter((it) => it.status === 'to_apply' || it.status === 'approved'),
    [allTracked]
  );

  const sentItems = useMemo(
    () =>
      allTracked.filter(
        (it) => it.status !== 'to_apply' && it.status !== 'review' && it.status !== 'approved'
      ),
    [allTracked]
  );

  const filteredSent = useMemo(() => {
    const q = queryText.trim().toLowerCase();
    return sentItems.filter((it) => {
      if (stageFilter !== 'all' && it.status !== stageFilter) return false;
      if (!q) return true;
      return [it.jobTitle, it.jobCompany, it.jobLocation, it.notes]
        .join(' ')
        .toLowerCase()
        .includes(q);
    });
  }, [sentItems, stageFilter, queryText]);

  if (!user) {
    return (
      <div className="state-box">
        <p className="state-title">Connecte-toi pour gérer tes candidatures</p>
        <p className="state-desc">
          Sélectionne les offres à préparer par Antigravity (Neon à 18h00 ou en mode Urgent sous
          15 min), valide tes CV et lettres, puis suis tes envois.
        </p>
        <button type="button" className="btn-accent" onClick={onSignIn}>
          Se connecter avec Google
        </button>
      </div>
    );
  }

  async function handleCopyBrief() {
    if (agentQueue.length === 0) return;
    const text = formatAgentBriefMarkdown(agentQueue, jobsByUid);
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      onNotify?.('Brief copié dans le presse-papiers');
      setTimeout(() => setCopied(false), 2600);
    } catch {
      onNotify?.('Impossible d’accéder au presse-papiers sur ce navigateur');
    }
  }

  return (
    <div className="pipeline-stack">
      {/* Warning banner: failed auto-submits (CAPTCHA, anti-bot, login required) */}
      {manualSubmitItems.length > 0 && (
        <section
          className="warning-section"
          role="alert"
          aria-label="Envois automatiques bloqués"
        >
          <div className="agent-queue-title-row">
            <AlertTriangle size={18} className="warning-icon" />
            <h3 className="agent-queue-title">
              Envoi automatique bloqué — dépôt manuel requis ({manualSubmitItems.length})
            </h3>
          </div>
          <p className="agent-queue-sub">
            Un filtre anti-bot / CAPTCHA ou une connexion au portail a empêché l’envoi automatique.
            Ton CV PDF et ta lettre sont déjà prêts : clique sur le formulaire pour finaliser en
            30 secondes.
          </p>

          <div className="warning-list">
            {manualSubmitItems.map((it) => {
              const jobProxy = buildJobProxy(it, jobsByUid);
              const pack = it.applicationPack || {};
              return (
                <article key={it.jobUid} className="warning-card">
                  <div className="queue-row-top">
                    <div className="queue-row-info">
                      <button
                        type="button"
                        className="offer-title-btn queue-row-title"
                        onClick={() => onOpenDetail(jobProxy)}
                      >
                        {jobProxy.title} — {jobProxy.company}
                      </button>
                      <p className="warning-reason">
                        {pack.portalNote ||
                          'Envoi automatique bloqué (CAPTCHA, protection anti-bot ou compte requis).'}
                      </p>
                    </div>
                  </div>

                  <div className="review-actions">
                    {jobProxy.url && jobProxy.url !== '#' && (
                      <a
                        className="btn-accent"
                        href={jobProxy.url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <ExternalLink size={14} />
                        <span>Ouvrir le formulaire</span>
                      </a>
                    )}
                    {pack.cvHtml && (
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={() => openPrintableHtml(pack.cvHtml)}
                      >
                        <Printer size={14} />
                        <span>CV PDF</span>
                      </button>
                    )}
                    {pack.coverLetter && (
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={() => {
                          navigator.clipboard?.writeText(pack.coverLetter);
                          onNotify?.('Lettre copiée');
                        }}
                      >
                        <Copy size={14} />
                        <span>Copier la lettre</span>
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() => onStatusChange(jobProxy, 'applied')}
                    >
                      <CheckCircle2 size={14} />
                      <span>Marquer Postulé</span>
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {/* Section 0: Dossiers prêts à valider (2-step validation) */}
      {reviewItems.length > 0 && (
        <section className="review-section" aria-label="Dossiers à valider">
          <div className="agent-queue-head">
            <div>
              <div className="agent-queue-title-row">
                <FileText size={16} className="accent-icon" />
                <h3 className="agent-queue-title">CV &amp; lettres à valider avant envoi</h3>
                <span className="nav-count is-accent">{reviewItems.length}</span>
              </div>
              <p className="agent-queue-sub">
                Relis ton CV adapté et ta lettre (modifiable), puis valide pour déclencher l’envoi
                automatique à 18h00 ou sous 15 min en mode Urgent.
              </p>
            </div>
          </div>

          <div className="review-list">
            {reviewItems.map((it) => {
              const jobProxy = buildJobProxy(it, jobsByUid);
              return (
                <ReviewCard
                  key={it.jobUid}
                  item={it}
                  job={jobProxy}
                  onOpenDetail={onOpenDetail}
                  onApprove={onApproveApplication}
                  onRequestRevision={(j) => onStatusChange(j, 'to_apply')}
                  onRemove={(j) => onStatusChange(j, 'none')}
                />
              );
            })}
          </div>
        </section>
      )}

      {/* Section 1: Agent Application Queue */}
      <section className="agent-queue-section" aria-label="File d’attente Antigravity">
        <div className="agent-queue-head">
          <div>
            <div className="agent-queue-title-row">
              <Send size={16} className="accent-icon" />
              <h3 className="agent-queue-title">File d’attente Antigravity (Neon)</h3>
              <span className="nav-count is-accent">{agentQueue.length}</span>
            </div>
            <p className="agent-queue-sub">
              Passage automatique tous les jours à <strong>18h00</strong> — active{' '}
              <strong>Urgent</strong> sur une offre pour un traitement Neon sous{' '}
              <strong>15 min</strong>.
            </p>
          </div>

          {agentQueue.length > 0 && (
            <button type="button" className="btn-secondary" onClick={handleCopyBrief}>
              {copied ? <Check size={15} /> : <Copy size={15} />}
              <span>{copied ? 'Brief copié' : 'Copier le brief'}</span>
            </button>
          )}
        </div>

        {agentQueue.length === 0 ? (
          <div className="state-box state-box-compact">
            <p className="state-title">Aucune offre en file d’attente</p>
            <p className="state-desc">
              Clique sur « Postuler (Agent) » depuis une offre du catalogue pour lancer sa
              préparation à 18h00 (ou en mode Urgent).
            </p>
            <button type="button" className="btn-secondary" onClick={onSwitchToOffers}>
              Parcourir les offres
            </button>
          </div>
        ) : (
          <div className="sheet">
            {agentQueue.map((it) => {
              const jobProxy = buildJobProxy(it, jobsByUid);
              return (
                <AgentQueueRow
                  key={it.jobUid}
                  item={it}
                  job={jobProxy}
                  onOpenDetail={onOpenDetail}
                  onSaveNotes={onSavePipelineAndNotes}
                  onToggleUrgent={onToggleUrgent}
                  onMarkApplied={(j) => onStatusChange(j, 'applied')}
                  onRemove={(j) => onStatusChange(j, 'none')}
                />
              );
            })}
          </div>
        )}
      </section>

      {/* Section 2: Sent applications tracking */}
      <section className="sent-section" aria-label="Suivi des candidatures envoyées">
        <div className="sent-head">
          <h3 className="section-heading">Candidatures suivies</h3>
          <span className="meta-note">{sentItems.length}</span>
        </div>

        {sentItems.length === 0 ? (
          <p className="meta-note" style={{ margin: 0 }}>
            Les offres passées en « À déposer », « Postulé », « Entretien », « Offre » ou « Refusé »
            apparaîtront ici avec leur CV et lettre archivés.
          </p>
        ) : (
          <>
            <div className="controls-bar">
              <div className="segmented">
                <button
                  type="button"
                  className="pill-btn"
                  aria-pressed={stageFilter === 'all'}
                  onClick={() => setStageFilter('all')}
                >
                  Toutes <span className="pill-n">{sentItems.length}</span>
                </button>
                {PIPELINE_STAGES.map((stage) => {
                  const count = sentItems.filter((it) => it.status === stage.key).length;
                  if (count === 0 && stageFilter !== stage.key) return null;
                  return (
                    <button
                      key={stage.key}
                      type="button"
                      className="pill-btn"
                      aria-pressed={stageFilter === stage.key}
                      onClick={() => setStageFilter(stage.key)}
                    >
                      {stage.short} <span className="pill-n">{count}</span>
                    </button>
                  );
                })}
              </div>

              {sentItems.length >= 4 && (
                <div className="search-field" style={{ width: 240 }}>
                  <Search size={15} />
                  <input
                    type="search"
                    className="search-input"
                    placeholder="Filtrer…"
                    value={queryText}
                    onChange={(e) => setQueryText(e.target.value)}
                  />
                </div>
              )}
            </div>

            <div className="sheet">
              {filteredSent.map((it) => {
                const jobProxy = buildJobProxy(it, jobsByUid);
                const loc = formatLocation(jobProxy.location);
                const pack = it.applicationPack || null;
                const isExpanded = expandedArchiveUid === it.jobUid;
                return (
                  <article key={it.jobUid} className="sent-row-wrap">
                    <div className="sent-row">
                      <div className="sent-row-main">
                        <div className="sent-row-title-line">
                          <button
                            type="button"
                            className="offer-title-btn sent-row-title"
                            onClick={() => onOpenDetail(jobProxy)}
                          >
                            {jobProxy.title}
                          </button>
                          <span className={`token status-pill status-${it.status}`}>
                            {STATUS_LABELS[it.status] || it.status}
                          </span>
                        </div>
                        <div className="offer-facts" style={{ marginTop: 3 }}>
                          <span className="fact-company">{jobProxy.company}</span>
                          {loc && (
                            <>
                              <span className="fact-sep">·</span>
                              <span>{loc}</span>
                            </>
                          )}
                          {it.appliedAt && (
                            <>
                              <span className="fact-sep">·</span>
                              <span>{it.appliedAt}</span>
                            </>
                          )}
                          {pack?.cvFilename && (
                            <>
                              <span className="fact-sep">·</span>
                              <span>{pack.cvFilename}</span>
                            </>
                          )}
                        </div>
                        {pack?.portalNote && (
                          <p className="sent-note-preview">{pack.portalNote}</p>
                        )}
                        {it.notes && it.notes.trim() && (
                          <p className="sent-note-preview">{it.notes}</p>
                        )}
                      </div>

                      <div className="sent-row-controls">
                        {pack && (
                          <button
                            type="button"
                            className="btn-secondary"
                            onClick={() =>
                              setExpandedArchiveUid(isExpanded ? '' : it.jobUid)
                            }
                          >
                            <FileText size={14} />
                            <span>{isExpanded ? 'Masquer' : 'CV / LM'}</span>
                          </button>
                        )}
                        <select
                          className="status-select"
                          aria-label="Changer de statut"
                          value={it.status}
                          onChange={(e) => onStatusChange(jobProxy, e.target.value)}
                        >
                          <option value="to_apply">Préparation</option>
                          <option value="review">À valider</option>
                          <option value="approved">Envoi validé</option>
                          <option value="manual_submit">À déposer</option>
                          <option value="applied">Postulé</option>
                          <option value="interview">Entretien</option>
                          <option value="offer">Offre reçue</option>
                          <option value="rejected">Refusé / clos</option>
                          <option value="none">Retirer</option>
                        </select>
                        {jobProxy.url && jobProxy.url !== '#' && (
                          <a
                            className="icon-act-btn"
                            href={jobProxy.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            title="Ouvrir l’annonce"
                          >
                            <ExternalLink size={15} />
                          </a>
                        )}
                      </div>
                    </div>

                    {isExpanded && pack && (
                      <div className="archive-drawer">
                        <div className="archive-drawer-actions">
                          {pack.cvHtml && (
                            <button
                              type="button"
                              className="btn-secondary"
                              onClick={() => openPrintableHtml(pack.cvHtml)}
                            >
                              <Printer size={14} />
                              <span>Ouvrir / PDF ({pack.cvFilename || 'CV'})</span>
                            </button>
                          )}
                          {pack.coverLetter && (
                            <button
                              type="button"
                              className="btn-secondary"
                              onClick={() => {
                                navigator.clipboard?.writeText(pack.coverLetter);
                                onNotify?.('Lettre copiée');
                              }}
                            >
                              <Copy size={14} />
                              <span>Copier la lettre</span>
                            </button>
                          )}
                        </div>
                        {pack.revisionMemo && (
                          <div className="memo-box" style={{ marginTop: 10 }}>
                            <strong className="memo-title">Mémo 20 % à réviser</strong>
                            <pre className="memo-text">{pack.revisionMemo}</pre>
                          </div>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          </>
        )}
      </section>
    </div>
  );
}
