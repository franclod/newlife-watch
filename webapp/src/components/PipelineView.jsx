import React, { useMemo, useState } from 'react';
import {
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Search,
  Send,
  X,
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

function formatAgentBriefMarkdown(items, jobsByUid) {
  const lines = [
    `Postule pour moi à ces ${items.length} offre${items.length > 1 ? 's' : ''} sélectionnée${items.length > 1 ? 's' : ''} dans NewLife :`,
    '',
  ];
  items.forEach((it, idx) => {
    const job = buildJobProxy(it, jobsByUid);
    const loc = formatLocation(job.location);
    const meta = [job.company, loc, job.compensation].filter(Boolean).join(' · ');
    lines.push(`${idx + 1}. **${job.title}** — ${meta} (${job.chance_pct ?? 0} %)`);
    if (job.url && job.url !== '#') {
      lines.push(`   - Lien : ${job.url}`);
    }
    if (it.notes && it.notes.trim()) {
      lines.push(`   - Consigne : ${it.notes.trim()}`);
    }
  });
  return lines.join('\n');
}

function AgentQueueRow({
  item,
  job,
  onOpenDetail,
  onSaveNotes,
  onMarkApplied,
  onRemove,
}) {
  const [draftNote, setDraftNote] = useState(item.notes || '');
  const [savingNote, setSavingNote] = useState(false);

  React.useEffect(() => {
    setDraftNote(item.notes || '');
  }, [item.notes]);

  const isDirty = draftNote.trim() !== String(item.notes || '').trim();
  const loc = formatLocation(job.location);

  async function handleSaveNote(e) {
    e.preventDefault();
    setSavingNote(true);
    try {
      await onSaveNotes(job, {
        status: 'to_apply',
        notes: draftNote.trim().slice(0, 4000),
        appliedAt: item.appliedAt || '',
      });
    } finally {
      setSavingNote(false);
    }
  }

  return (
    <article className="queue-row">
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
          placeholder="Consigne optionnelle pour l’agent (ex : point CV à souligner, prétentions, dispo)…"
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
  onOpenDetail,
  onSwitchToOffers,
  onNotify,
}) {
  const [stageFilter, setStageFilter] = useState('all');
  const [queryText, setQueryText] = useState('');
  const [copied, setCopied] = useState(false);

  const allTracked = useMemo(
    () =>
      Object.values(interactions)
        .filter((it) => it && it.status && it.status !== 'none')
        .sort((a, b) => String(b.updatedAt || '').localeCompare(String(a.updatedAt || ''))),
    [interactions]
  );

  const agentQueue = useMemo(
    () => allTracked.filter((it) => it.status === 'to_apply'),
    [allTracked]
  );

  const sentItems = useMemo(
    () => allTracked.filter((it) => it.status !== 'to_apply'),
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
        <p className="state-title">Connecte-toi pour préparer tes candidatures</p>
        <p className="state-desc">
          Sélectionne les offres à confier à l’agent, ajoute tes consignes privées et suis
          l’avancement de tes candidatures en toute confidentialité.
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
      onNotify?.('Brief copié : colle-le dans le chat pour lancer les candidatures');
      setTimeout(() => setCopied(false), 2600);
    } catch {
      onNotify?.('Impossible d’accéder au presse-papiers sur ce navigateur');
    }
  }

  return (
    <div className="pipeline-stack">
      {/* Section 1: Agent Application Queue */}
      <section className="agent-queue-section" aria-label="Sélection pour l’agent">
        <div className="agent-queue-head">
          <div>
            <div className="agent-queue-title-row">
              <Send size={16} className="accent-icon" />
              <h3 className="agent-queue-title">Sélection à faire postuler par l’agent</h3>
              <span className="nav-count is-accent">{agentQueue.length}</span>
            </div>
            <p className="agent-queue-sub">
              Ajoute une consigne si besoin, puis copie ce brief dans le chat pour que je postule
              à ta place.
            </p>
          </div>

          {agentQueue.length > 0 && (
            <button type="button" className="btn-accent" onClick={handleCopyBrief}>
              {copied ? <Check size={15} /> : <Copy size={15} />}
              <span>{copied ? 'Brief copié' : 'Copier le brief pour l’agent'}</span>
            </button>
          )}
        </div>

        {agentQueue.length === 0 ? (
          <div className="state-box state-box-compact">
            <p className="state-title">Aucune offre sélectionnée pour l’instant</p>
            <p className="state-desc">
              Clique sur « Postuler (Agent) » depuis une offre du catalogue pour la préparer ici.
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
                  onMarkApplied={(j) => onStatusChange(j, 'applied')}
                  onRemove={(j) => onStatusChange(j, 'none')}
                />
              );
            })}
          </div>
        )}
      </section>

      {/* Section 2: Sent applications tracking (linear, calm, responsive) */}
      <section className="sent-section" aria-label="Suivi des candidatures envoyées">
        <div className="sent-head">
          <h3 className="section-heading">Candidatures suivies</h3>
          <span className="meta-note">{sentItems.length}</span>
        </div>

        {sentItems.length === 0 ? (
          <p className="meta-note" style={{ margin: 0 }}>
            Les offres passées en « Postulé », « Entretien », « Offre » ou « Refusé » apparaîtront
            ici.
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
                return (
                  <article key={it.jobUid} className="sent-row">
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
                      </div>
                      {it.notes && it.notes.trim() && (
                        <p className="sent-note-preview">{it.notes}</p>
                      )}
                    </div>

                    <div className="sent-row-controls">
                      <select
                        className="status-select"
                        aria-label="Changer de statut"
                        value={it.status}
                        onChange={(e) => onStatusChange(jobProxy, e.target.value)}
                      >
                        <option value="to_apply">File agent</option>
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
