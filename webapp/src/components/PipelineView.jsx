import { businessFrance, inTracking } from '../applicationFlow';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import CvQuestions, { useCvQuestions } from './CvQuestions.jsx';
import {
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  FileText,
  MessageSquare,
  Printer,
  RotateCcw,
  Search,
  Send,
  Sparkles,
  X,
} from 'lucide-react';
import {
  PIPELINE_STAGES,
  STATUS_LABELS,
  formatLocation,
  scoreTone,
} from '../constants.js';

const A4_WIDTH_PX = 794;
const A4_HEIGHT_PX = 1123;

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
  // Keep the printable document isolated, just like the inline preview.
  // With the noopener feature, window.open returns null even on success.
  const win = window.open('', '_blank');
  if (!win) {
    window.alert('Autorise les fenêtres contextuelles pour ouvrir le CV.');
    return;
  }
  win.opener = null;
  const page = win.document;
  page.title = 'CV';
  const style = page.createElement('style');
  style.textContent = '@page { size: A4; margin: 0 } body { margin: 0 } iframe { display: block; border: 0; width: 210mm; height: 297mm }';
  page.head.append(style);
  const frame = page.createElement('iframe');
  frame.title = 'CV à imprimer';
  frame.setAttribute('sandbox', '');
  frame.addEventListener('load', () => {
    if (!win.closed) {
      win.focus();
      win.print();
    }
  }, { once: true });
  frame.srcdoc = htmlContent;
  page.body.append(frame);
}

function formatPrepareOrder(items, jobsByUid, questionsOnly = false) {
  const n = items.length;
  const lines = [
    questionsOnly
      ? 'Avec newlife-apply, compare uniquement cette offre au profil privé et pose tes questions dans NewLife. Ne génère aucun dossier, ne change aucun statut et ne postule pas.'
      : `Prépare ${n === 1 ? 'ce dossier' : `ces ${n} dossiers`} NewLife (CV PDF 1 page A4 + lettre de motivation + mémo) depuis Firestore avec newlife-apply et renvoie-${n === 1 ? 'le' : 'les'} dans la Web App pour vérification :`,
    'Lis userSettings/{ownerId}/cvQuestions pour chaque dossier. Respecte les refus (rejected) et les limites des faits confirmés (accepted, detail). Pour chaque ajout incertain, crée seulement si absent un document par fait (claim, source entreprise et poste, jobUids [jobUid], decision pending, detail vide). Ajoute le jobUid aux jobUids des questions communes par arrayUnion. Laisse le dossier en to_apply jusqu’à réponse. Ne repose pas les questions déjà tranchées.',
    '',
  ];
  items.forEach((it, idx) => {
    const job = buildJobProxy(it, jobsByUid);
    const loc = formatLocation(job.location);
    const meta = [job.company, loc].filter(Boolean).join(' · ');
    lines.push(`${idx + 1}. **${job.title}** — ${meta}`);
    lines.push(`   - jobUid : ${it.jobUid}`);
    if (job.url && job.url !== '#') {
      lines.push(`   - Lien : ${job.url}`);
    }
    if (it.notes && it.notes.trim()) {
      lines.push(`   - Consigne : ${it.notes.trim()}`);
    }
  });
  return lines.join('\n');
}

function formatSubmitOrder(items, jobsByUid) {
  const n = items.length;
  const lines = [
    'Vérifie le compte, le statut approved, les documents validés et l’absence de doublon avant chaque envoi. Si connexion ou CAPTCHA requis, passe en manual_submit. Sans confirmation du portail, ne marque jamais applied et ne réessaie pas automatiquement. Consigne le résultat dans applicationPack.portalNote.',
    `Postule maintenant à ${n === 1 ? 'cette offre validée' : `ces ${n} offres validées`} (status: approved) depuis Firestore avec newlife-apply :`,
    '',
  ];
  items.forEach((it, idx) => {
    const job = buildJobProxy(it, jobsByUid);
    const loc = formatLocation(job.location);
    const meta = [job.company, loc].filter(Boolean).join(' · ');
    lines.push(`${idx + 1}. **${job.title}** — ${meta} · ${it.jobUid} · ${job.url}`);
  });
  return lines.join('\n');
}

function CvPreviewFrame({ html, company, filename }) {
  const shellRef = useRef(null);
  const [scale, setScale] = useState(1);

  useEffect(() => {
    const el = shellRef.current;
    if (!el) return undefined;

    function updateScale() {
      const w = el.clientWidth;
      if (!w) return;
      setScale(Math.min(1, w / A4_WIDTH_PX));
    }

    updateScale();
    if (typeof ResizeObserver === 'undefined') return undefined;
    const obs = new ResizeObserver(updateScale);
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  const scaledHeight = Math.max(320, Math.round(A4_HEIGHT_PX * scale));

  return (
    <div className="cv-preview-wrap">
      <div className="cv-preview-bar">
        <span className="cv-preview-name" title={filename || 'CV A4'}>
          {filename || 'CV adapté (A4)'}
        </span>
        <button
          type="button"
          className="btn-secondary cv-preview-open-btn"
          onClick={() => openPrintableHtml(html)}
        >
          <Printer size={14} />
          <span>Ouvrir PDF</span>
        </button>
      </div>
      <div ref={shellRef} className="cv-preview-shell" style={{ height: scaledHeight }}>
        <iframe
          title={`Aperçu CV ${company}`}
          className="cv-preview-frame"
          sandbox=""
          srcDoc={html}
          style={{
            width: A4_WIDTH_PX,
            height: A4_HEIGHT_PX,
            transform: `scale(${scale})`,
          }}
        />
      </div>
    </div>
  );
}

function ReviewRow({
  item, job, onOpenDetail, onApprove, onRequestRevision, onRemove,
  letterDraft, onEditLetter, approvingAll,
}) {
  const pack = item.applicationPack || {};
  const [expanded, setExpanded] = useState(false);
  const [activeSubTab, setActiveSubTab] = useState('cv');
  const [submitting, setSubmitting] = useState(false);

  const loc = formatLocation(job.location);
  const langLabel = pack.lang ? (pack.lang === 'en' ? 'EN · sans photo' : 'FR · avec photo') : '';

  async function handleApprove() {
    setSubmitting(true);
    try {
      await onApprove(job, { coverLetter: letterDraft });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <article className="review-row">
      <div className="row-head-line">
        <div className="row-title-block">
          <button
            type="button"
            className="offer-title-btn queue-row-title"
            onClick={() => onOpenDetail(job)}
          >
            {job.title}
          </button>
          <div className="offer-facts row-facts">
            <span className="fact-company">{job.company}</span>
            {loc && (
              <>
                <span className="fact-sep" aria-hidden="true">·</span>
                <span>{loc}</span>
              </>
            )}
            {langLabel && (
              <>
                <span className="fact-sep" aria-hidden="true">·</span>
                <span>{langLabel}</span>
              </>
            )}
          </div>
        </div>

        <div className="row-top-icons">
          {job.url && job.url !== '#' && (
            <a
              className="icon-act-btn"
              href={job.url}
              target="_blank"
              rel="noopener noreferrer"
              title="Ouvrir l’annonce"
              aria-label="Ouvrir l’annonce"
            >
              <ExternalLink size={16} />
            </a>
          )}
          <button
            type="button"
            className="icon-act-btn is-hide"
            onClick={() => onRemove(job)}
            title="Retirer"
            aria-label="Retirer"
          >
            <X size={16} />
          </button>
        </div>
      </div>

      <button type="button" className="btn-secondary review-toggle"
        aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
        <FileText size={15} />
        {expanded ? 'Replier le dossier' : 'Voir le CV et la lettre'}
      </button>
      {expanded && <>
      {pack.cvSummary && <p className="review-summary">{pack.cvSummary}</p>}

      <div className="review-segmented" role="tablist" aria-label="Pièces du dossier">
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'cv'}
          className={`seg-tab ${activeSubTab === 'cv' ? 'is-active' : ''}`}
          onClick={() => setActiveSubTab('cv')}
        >
          CV
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'lm'}
          className={`seg-tab ${activeSubTab === 'lm' ? 'is-active' : ''}`}
          onClick={() => setActiveSubTab('lm')}
        >
          Lettre
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'memo'}
          className={`seg-tab ${activeSubTab === 'memo' ? 'is-active' : ''}`}
          onClick={() => setActiveSubTab('memo')}
        >
          Mémo
        </button>
      </div>

      <div className="review-panel">
        {activeSubTab === 'cv' &&
          (pack.cvHtml ? (
            <CvPreviewFrame
              html={pack.cvHtml}
              company={job.company}
              filename={pack.cvFilename}
            />
          ) : (
            <div className="memo-box">
              <p className="meta-note" style={{ margin: 0 }}>
                Archivé dans les fichiers du projet ({pack.cvFilename || 'CV PDF'}).
              </p>
            </div>
          ))}

        {activeSubTab === 'lm' && (
          <textarea
            className="lm-editor"
            rows={10}
            value={letterDraft}
            maxLength={6000}
            onChange={(e) => onEditLetter(e.target.value)}
            disabled={submitting || approvingAll}
            placeholder="Lettre de motivation…"
            aria-label="Lettre de motivation"
          />
        )}

        {activeSubTab === 'memo' && (
          <div className="memo-box">
            {pack.revisionMemo ? (
              <pre className="memo-text">{pack.revisionMemo}</pre>
            ) : (
              <p className="meta-note" style={{ margin: 0 }}>
                Aucun point à réviser signalé pour cette offre.
              </p>
            )}
          </div>
        )}
      </div>

      <div className="review-actions">
        <button
          type="button"
          className="btn-accent"
          disabled={submitting || approvingAll}
          onClick={handleApprove}
        >
          <CheckCircle2 size={15} />
          <span>Valider le dossier</span>
        </button>
        <button
          type="button"
          className="btn-secondary"
          disabled={submitting || approvingAll}
          onClick={() => onRequestRevision(job)}
        >
          <RotateCcw size={14} />
          <span>Retouche</span>
        </button>
      </div>
      </>}
    </article>
  );
}

function SelectedOfferRow({
  onQuestions,
  questionCount,
  item,
  job,
  onOpenDetail,
  onSaveNotes,
  onMarkApplied,
  onRemove,
}) {
  const savedNote = String(item.notes || '').trim();
  const [draftNote, setDraftNote] = useState(item.notes || '');
  const [noteOpen, setNoteOpen] = useState(Boolean(savedNote));
  const [savingNote, setSavingNote] = useState(false);

  useEffect(() => {
    setDraftNote(item.notes || '');
    if (String(item.notes || '').trim()) {
      setNoteOpen(true);
    }
  }, [item.notes]);

  const isDirty = draftNote.trim() !== savedNote;
  const loc = formatLocation(job.location);

  async function handleSaveNote(e) {
    e.preventDefault();
    setSavingNote(true);
    try {
      await onSaveNotes(job, {
        status: 'to_apply',
        notes: draftNote.trim().slice(0, 4000),
        appliedAt: item.appliedAt || '',
        urgent: false,
      });
    } finally {
      setSavingNote(false);
    }
  }

  return (
    <article className="queue-row">
      <div className="row-head-line">
        <div className="row-title-block">
          <button
            type="button"
            className="offer-title-btn queue-row-title"
            onClick={() => onOpenDetail(job)}
          >
            {job.title}
          </button>
          <div className="offer-facts row-facts">
            <span className="fact-company">{job.company}</span>
            {loc && (
              <>
                <span className="fact-sep" aria-hidden="true">·</span>
                <span>{loc}</span>
              </>
            )}
            {job.compensation && (
              <>
                <span className="fact-sep" aria-hidden="true">·</span>
                <span className="fact-pay">{job.compensation}</span>
              </>
            )}
          </div>
        </div>

        {job.chance_pct != null && (
          <span className={`score-badge ${scoreTone(job.chance_pct)}`}>
            {job.chance_pct} %
          </span>
        )}
      </div>

      <button className="btn-secondary cv-trigger" onClick={onQuestions}>
        <MessageSquare size={16} /> Questions CV{questionCount > 0 && ` (${questionCount})`}
      </button>
      {noteOpen && (
        <form className="queue-note-form" onSubmit={handleSaveNote}>
          <input
            type="text"
            className="queue-note-input"
            placeholder="Consigne optionnelle (angle technique, dispo…)"
            value={draftNote}
            maxLength={4000}
            onChange={(e) => setDraftNote(e.target.value)}
            aria-label="Consigne pour l’agent"
          />
          {isDirty && (
            <button type="submit" className="btn-accent queue-save-btn" disabled={savingNote}>
              {savingNote ? '…' : 'OK'}
            </button>
          )}
        </form>
      )}

      <div className="queue-bar">
        <div className="queue-bar-left">
          <button
            type="button"
            className={`btn-secondary queue-compact-btn ${savedNote ? 'is-filter-active' : ''}`}
            aria-expanded={noteOpen}
            onClick={() => setNoteOpen((v) => !v)}
          >
            <MessageSquare size={14} />
            <span>Consigne</span>
          </button>
        </div>

        <div className="queue-bar-right">
          <button
            type="button"
            className="btn-secondary queue-compact-btn"
            onClick={() => onMarkApplied(job)}
            title="Marquer comme déjà postulé"
          >
            <CheckCircle2 size={14} />
            <span>Déclarer le dépôt</span>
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
              <ExternalLink size={16} />
            </a>
          )}
          <button
            type="button"
            className="icon-act-btn is-hide"
            onClick={() => onRemove(job)}
            title="Retirer de la sélection"
            aria-label="Retirer de la sélection"
          >
            <X size={16} />
          </button>
        </div>
      </div>
    </article>
  );
}

export default function PipelineView({
  page, setPage,
  user,
  jobsByUid,
  interactions,
  onSignIn,
  onStatusChange,
  onSavePipelineAndNotes,
  onApproveApplication,
  onApproveAllApplications,
  onOpenDetail,
  onSwitchToOffers,
  onNotify,
}) {
  const [stageFilter, setStageFilter] = useState('all');
  const questions = useCvQuestions(user?.uid);
  const [focusUid, setFocusUid] = useState('');
  const [queryText, setQueryText] = useState('');
  const [copiedAction, setCopiedAction] = useState(''); // '' | 'prepare' | 'submit'
  const [approvingAll, setApprovingAll] = useState(false);
  const [drafts, setDrafts] = useState({});
  function letterFor(item) {
    const draft = drafts[item.jobUid];
    return draft && draft.source === item.applicationPack?.coverLetter &&
      draft.generatedAt === item.applicationPack?.generatedAt
      ? draft.value : item.applicationPack?.coverLetter || '';
  }
  const [expandedArchiveUid, setExpandedArchiveUid] = useState('');

  const allTracked = useMemo(
    () =>
      Object.values(interactions)
        .filter((it) => it && it.status && it.status !== 'none')
        .sort((a, b) => String(b.updatedAt || '').localeCompare(String(a.updatedAt || ''))),
    [interactions]
  );

  const manualSubmitItems = useMemo(
    () => allTracked.filter((it) =>
      it.status === 'manual_submit' || (it.status === 'approved' && businessFrance(buildJobProxy(it, jobsByUid)))),
    [allTracked, jobsByUid]
  );

  const selectedItems = useMemo(
    () => allTracked.filter((it) => it.status === 'to_apply'),
    [allTracked]
  );

  const focusItem = selectedItems.find(it => it.jobUid === focusUid);
  const reviewItems = useMemo(
    () => allTracked.filter((it) => it.status === 'review'),
    [allTracked]
  );

  const approvedItems = useMemo(
    () => allTracked.filter((it) =>
      it.status === 'approved' && !businessFrance(buildJobProxy(it, jobsByUid))),
    [allTracked, jobsByUid]
  );

  const sentItems = useMemo(
    () =>
      allTracked.filter((it) => inTracking(it.status)),
    [allTracked]
  );

  const sentStages = useMemo(
    () => PIPELINE_STAGES.filter((s) => s.key !== 'manual_submit'),
    []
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
          Sélectionne tes offres en session, prépare les CV et lettres avec Antigravity, vérifie,
          puis lance les envois.
        </p>
        <button type="button" className="btn-accent" onClick={onSignIn}>
          Se connecter avec Google
        </button>
      </div>
    );
  }

  async function handlePrepareSession(onlyQuestions = false) {
    if (selectedItems.length === 0) return;
    const text = onlyQuestions === true && focusItem
      ? formatPrepareOrder([focusItem], jobsByUid, true)
      : formatPrepareOrder(selectedItems, jobsByUid);
    try {
      await navigator.clipboard.writeText(text);
      if (onlyQuestions !== true) setCopiedAction('prepare');
      onNotify?.('Ordre copié — colle-le dans Antigravity');
      setTimeout(() => setCopiedAction((cur) => (cur === 'prepare' ? '' : cur)), 8000);
    } catch {
      onNotify?.('Presse-papiers indisponible sur ce navigateur');
    }
  }

  async function copyPortalOrder(it, job) {
    const order = [
      `Aide-moi à déposer le dossier Business France validé pour ${job.title} chez ${job.company}.`,
      `jobUid : ${it.jobUid} · ${job.url}`,
      'Vérifie mon compte, le statut manual_submit ou approved et la validation du CV et de la lettre (approvedAt).',
      'Vérifie mon historique sur le portail avant tout envoi. En cas de doublon possible, de connexion requise ou de doute, arrête-toi et préviens-moi.',
      'Utilise uniquement les documents validés. Enregistre applied et la date réelle uniquement après confirmation visible du portail. Note la confirmation dans applicationPack.portalNote. Sans preuve, laisse le dossier à vérifier sans répéter l’envoi.',
    ].join('\n');
    try {
      await navigator.clipboard.writeText(order);
      onNotify?.('Consigne copiée. Colle-la dans ton agent pour continuer.');
    } catch {
      onNotify?.('Presse-papiers indisponible sur ce navigateur');
    }
  }

  async function handleSubmitSession() {
    if (approvedItems.length === 0) return;
    if (approvedItems.some(it => !it.applicationPack?.approvedAt || !it.applicationPack.cvHtml || !it.applicationPack.coverLetter?.trim())) {
      onNotify?.('Dossier incomplet ou non validé. Utilise « Revoir » avant de copier la consigne.');
      return;
    }
    const text = formatSubmitOrder(approvedItems, jobsByUid);
    try {
      await navigator.clipboard.writeText(text);
      setCopiedAction('submit');
      onNotify?.('Consigne copiée. Aucun envoi effectué.');
      setTimeout(() => setCopiedAction((cur) => (cur === 'submit' ? '' : cur)), 8000);
    } catch {
      onNotify?.('Presse-papiers indisponible sur ce navigateur');
    }
  }

  async function handleApproveAll() {
    if (reviewItems.length === 0 || !onApproveAllApplications) return;
    if (!window.confirm(`As-tu vérifié le CV et la lettre des ${reviewItems.length} dossiers ? La validation ne les envoie pas.`)) return;
    setApprovingAll(true);
    try {
      await onApproveAllApplications(
        reviewItems.map((it) => ({
          item: it, job: buildJobProxy(it, jobsByUid), coverLetter: letterFor(it),
        }))
      );
    } finally {
      setApprovingAll(false);
    }
  }

  return (
    <div className="pipeline-stack">
      <div className="review-segmented cv-switch" role="group" aria-label="Candidatures">
        <button className={`seg-tab ${page === 'files' ? 'is-active' : ''}`} aria-pressed={page === 'files'}
          onClick={() => setPage('files')}>Dossiers</button>
        <button className={`seg-tab ${page === 'tracking' ? 'is-active' : ''}`} aria-pressed={page === 'tracking'}
          onClick={() => setPage('tracking')}>Suivi ({sentItems.length})</button>
        <button className={`seg-tab ${page === 'questions' ? 'is-active' : ''}`} aria-pressed={page === 'questions'}
          onClick={() => { setFocusUid(''); setPage('questions'); }}>
          Questions CV{questions.pending.length > 0 && ` (${questions.pending.length})`}
        </button>
      </div>
      {page === 'questions' ? <CvQuestions {...questions}
        job={focusItem && buildJobProxy(focusItem, jobsByUid)}
        onAll={() => setFocusUid('')} onAsk={() => handlePrepareSession(true)}
      /> : page === 'files' ? <>
      {manualSubmitItems.length > 0 && (
        <section aria-label="À déposer">
          <div className="sheet">
            <div className="sheet-banner">
              <div className="agent-queue-title-row">
                <ExternalLink size={16} className="accent-icon" />
                <h3 className="agent-queue-title">
                  À déposer ({manualSubmitItems.length})
                </h3>
              </div>
              <p className="sheet-banner-sub">
                Ouvre le portail et joins tes documents. Déclare le dépôt seulement après confirmation.
              </p>
            </div>

            {manualSubmitItems.map((it) => {
              const jobProxy = buildJobProxy(it, jobsByUid);
              const loc = formatLocation(jobProxy.location);
              const pack = it.applicationPack || {};
              return (
                <article key={it.jobUid} className="manual-row">
                  <div className="row-title-block">
                    <button
                      type="button"
                      className="offer-title-btn queue-row-title"
                      onClick={() => onOpenDetail(jobProxy)}
                    >
                      {jobProxy.title}
                    </button>
                    <div className="offer-facts row-facts">
                      <span className="fact-company">{jobProxy.company}</span>
                      {loc && (
                        <>
                          <span className="fact-sep" aria-hidden="true">·</span>
                          <span>{loc}</span>
                        </>
                      )}
                    </div>
                    <p className="sheet-banner-sub">
                      {businessFrance(jobProxy)
                        ? 'Connecte-toi à Business France et vérifie tes candidatures avant tout dépôt pour éviter un doublon.'
                        : pack.portalNote || 'Vérifie le dépôt auprès du recruteur.'}
                    </p>
                  </div>

                  <div className="manual-actions">
                    {jobProxy.url && jobProxy.url !== '#' && (
                      <a
                        className="btn-accent manual-primary-btn"
                        href={jobProxy.url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <ExternalLink size={14} />
                        <span>{businessFrance(jobProxy) ? 'Ouvrir Business France' : 'Ouvrir le formulaire'}</span>
                      </a>
                    )}
                    {businessFrance(jobProxy) && pack.approvedAt && pack.cvHtml && pack.coverLetter && (
                      <button type="button" className="btn-secondary" onClick={() => copyPortalOrder(it, jobProxy)}>
                        <Copy size={14} /> Copier la consigne de dépôt
                      </button>
                    )}
                    <div className="manual-secondary-row">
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
                          onClick={async () => {
                            try {
                              await navigator.clipboard.writeText(pack.coverLetter);
                              onNotify?.('Lettre copiée');
                            } catch {
                              onNotify?.('Presse-papiers indisponible sur ce navigateur');
                            }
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
                        <span>Déclarer le dépôt</span>
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}


      {approvedItems.length > 0 && (
        <section aria-label="Prêts à postuler">
          <div className="agent-queue-head">
            <div className="agent-queue-title-row">
              <Send size={15} className="accent-icon" />
              <h3 className="agent-queue-title">Prêts à postuler</h3>
              <span className="nav-count is-accent">{approvedItems.length}</span>
            </div>
          </div>

          <div className="sheet">
            <div className="session-action-bar">
              <button
                type="button"
                className="btn-accent session-cta-btn"
                onClick={handleSubmitSession}
              >
                {copiedAction === 'submit' ? <Check size={15} /> : <Send size={15} />}
                <span>
                  {copiedAction === 'submit'
                    ? 'Consigne copiée'
                    : `Copier la consigne d’envoi (${approvedItems.length})`}
                </span>
              </button>
              <p className="session-hint">
                Colle la consigne dans ton agent pour lancer le dépôt. La copie seule n’envoie rien.
              </p>
            </div>

            {approvedItems.map((it) => {
              const jobProxy = buildJobProxy(it, jobsByUid);
              const loc = formatLocation(jobProxy.location);
              const pack = it.applicationPack || {};
              return (
                <article key={it.jobUid} className="queue-row">
                  <div className="row-head-line">
                    <div className="row-title-block">
                      <button
                        type="button"
                        className="offer-title-btn queue-row-title"
                        onClick={() => onOpenDetail(jobProxy)}
                      >
                        {jobProxy.title}
                      </button>
                      <div className="offer-facts row-facts">
                        <span className="fact-company">{jobProxy.company}</span>
                        {loc && (
                          <>
                            <span className="fact-sep" aria-hidden="true">·</span>
                            <span>{loc}</span>
                          </>
                        )}
                      </div>
                    </div>
                    <span className="token status-pill status-approved">Validé</span>
                  </div>

                  <div className="queue-bar">
                    <div className="queue-bar-left">
                      {pack.cvHtml && (
                        <button
                          type="button"
                          className="btn-secondary queue-compact-btn"
                          onClick={() => openPrintableHtml(pack.cvHtml)}
                        >
                          <Printer size={14} />
                          <span>CV PDF</span>
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn-secondary queue-compact-btn"
                        onClick={() => onStatusChange(jobProxy, 'review')}
                      >
                        <RotateCcw size={14} />
                        <span>Revoir</span>
                      </button>
                    </div>
                    <div className="queue-bar-right">
                      <button
                        type="button"
                        className="btn-secondary queue-compact-btn"
                        onClick={() => onStatusChange(jobProxy, 'applied')}
                      >
                        <CheckCircle2 size={14} />
                        <span>Déclarer le dépôt</span>
                      </button>
                      <button
                        type="button"
                        className="icon-act-btn is-hide"
                        onClick={() => onStatusChange(jobProxy, 'none')}
                        title="Retirer"
                        aria-label="Retirer"
                      >
                        <X size={16} />
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {/* Step 2: Review prepared CV & Cover letters */}
      {reviewItems.length > 0 && (
        <section aria-label="CV et lettres à vérifier">
          <div className="agent-queue-head">
            <div className="agent-queue-title-row">
              <FileText size={16} className="accent-icon" />
              <h3 className="agent-queue-title">CV &amp; lettres à vérifier</h3>
              <span className="nav-count is-accent">{reviewItems.length}</span>
            </div>
            {reviewItems.length > 1 && (
              <button
                type="button"
                className="btn-secondary queue-brief-btn"
                disabled={approvingAll}
                onClick={handleApproveAll}
              >
                <CheckCircle2 size={14} />
                <span>{approvingAll ? 'Validation…' : 'Tout valider'}</span>
              </button>
            )}
          </div>

          <div className="sheet">
            {reviewItems.map((it) => {
              const jobProxy = buildJobProxy(it, jobsByUid);
              return (
                <ReviewRow
                  key={it.jobUid}
                  item={it}
                  job={jobProxy}
                  onOpenDetail={onOpenDetail}
                  onApprove={onApproveApplication}
                  approvingAll={approvingAll}
                  letterDraft={letterFor(it)}
                  onEditLetter={(value) => setDrafts((prev) => ({
                    ...prev,
                    [it.jobUid]: {
                      value, source: it.applicationPack?.coverLetter,
                      generatedAt: it.applicationPack?.generatedAt,
                    },
                  }))}
                  onRequestRevision={(j) => onStatusChange(j, 'to_apply')}
                  onRemove={(j) => onStatusChange(j, 'none')}
                />
              );
            })}
          </div>
        </section>
      )}

      {/* Step 1: Selected offers -> Prepare CV & Cover Letters */}
      <section aria-label="Offres sélectionnées">
        <div className="agent-queue-head">
          <div className="agent-queue-title-row">
            <Sparkles size={15} className="accent-icon" />
            <h3 className="agent-queue-title">À préparer</h3>
            <span className="nav-count is-accent">{selectedItems.length}</span>
          </div>
        </div>

        {selectedItems.length === 0 ? (
          <div className="state-box state-box-compact">
            <p className="state-title">Aucune offre sélectionnée</p>
            <p className="state-desc">
              Sélectionne les offres qui t’intéressent depuis le catalogue, puis appuie sur «
              Préparer CV &amp; lettres ».
            </p>
            <button type="button" className="btn-secondary" onClick={onSwitchToOffers}>
              Parcourir les offres
            </button>
          </div>
        ) : (
          <div className="sheet">
            <div className="session-action-bar">
              <button
                type="button"
                className="btn-accent session-cta-btn"
                onClick={() => handlePrepareSession()}
              >
                {copiedAction === 'prepare' ? <Check size={15} /> : <Sparkles size={15} />}
                <span>
                  {copiedAction === 'prepare'
                    ? 'Ordre copié — colle-le dans Antigravity'
                    : selectedItems.length === 1
                    ? 'Préparer CV & lettre (1)'
                    : `Préparer CV & lettres (${selectedItems.length})`}
                </span>
              </button>
              {copiedAction === 'prepare' && (
                <p className="session-hint">
                  Colle le message dans Antigravity : tes CV et lettres apparaîtront juste au-dessus.
                </p>
              )}
            </div>

            {selectedItems.map((it) => {
              const jobProxy = buildJobProxy(it, jobsByUid);
              return (
                <SelectedOfferRow
                  questionCount={questions.pending.filter(row => row.jobUids?.includes(it.jobUid)).length}
                  onQuestions={() => {
                    setFocusUid(it.jobUid);
                    setPage('questions');
                    window.scrollTo(0, 0);
                  }}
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

      </> : (
      <section aria-label="Suivi des candidatures">
        <div className="sent-head">
          <h3 className="section-heading">Suivi</h3>
          <span className="meta-note">{sentItems.length}</span>
        </div>

        {sentItems.length > 0 && (
          <p className="meta-note">« Postulé » indique un dépôt déclaré. Vérifie la réception sur le portail ou par e-mail. En cas d’erreur, choisis « À déposer ».</p>
        )}
        {sentItems.length === 0 ? (
          <p className="meta-note" style={{ margin: 0 }}>
            Aucun dépôt enregistré. Les dossiers à déposer sont dans « Dossiers ».
          </p>
        ) : (
          <>
            <div className="controls-bar sent-controls">
              <div className="segmented segmented-scroll">
                <button
                  type="button"
                  className="pill-btn"
                  aria-pressed={stageFilter === 'all'}
                  onClick={() => setStageFilter('all')}
                >
                  Toutes <span className="pill-n">{sentItems.length}</span>
                </button>
                {sentStages.map((stage) => {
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
                <div className="search-field sent-search">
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
                        <div className="sent-row-head">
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
                        <div className="offer-facts row-facts">
                          <span className="fact-company">{jobProxy.company}</span>
                          {loc && (
                            <>
                              <span className="fact-sep" aria-hidden="true">·</span>
                              <span>{loc}</span>
                            </>
                          )}
                          {it.appliedAt && (
                            <>
                              <span className="fact-sep" aria-hidden="true">·</span>
                              <span>{it.appliedAt}</span>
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
                        <select
                          className="status-select"
                          aria-label="Changer de statut"
                          value={it.status}
                          onChange={(e) => onStatusChange(jobProxy, e.target.value)}
                        >
                          <option value="to_apply">Sélectionnée</option>
                          <option value="review">À vérifier</option>
                          <option value="approved">Prêt à postuler</option>
                          <option value="manual_submit">À déposer</option>
                          <option value="applied">Postulé (déclaré)</option>
                          <option value="interview">Entretien</option>
                          <option value="offer">Offre reçue</option>
                          <option value="rejected">Refusé / clos</option>
                          <option value="none">Retirer</option>
                        </select>
                        {pack && (
                          <button
                            type="button"
                            className={`btn-secondary queue-compact-btn ${isExpanded ? 'is-filter-active' : ''}`}
                            aria-expanded={isExpanded}
                            onClick={() =>
                              setExpandedArchiveUid(isExpanded ? '' : it.jobUid)
                            }
                          >
                            <FileText size={14} />
                            <span>CV / LM</span>
                          </button>
                        )}
                        {jobProxy.url && jobProxy.url !== '#' && (
                          <a
                            className="icon-act-btn"
                            href={jobProxy.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            title="Ouvrir l’annonce"
                            aria-label="Ouvrir l’annonce"
                          >
                            <ExternalLink size={16} />
                          </a>
                        )}
                      </div>
                    </div>

                    {isExpanded && pack && (
                      <div className="archive-drawer">
                        {pack.cvFilename && (
                          <p className="archive-filename">{pack.cvFilename}</p>
                        )}
                        <div className="archive-drawer-actions">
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
                        </div>
                        {pack.revisionMemo && (
                          <div className="memo-box archive-memo">
                            <strong className="memo-title">Mémo à réviser</strong>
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
      )}
    </div>
  );
}
