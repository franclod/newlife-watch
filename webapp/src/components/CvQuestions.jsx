import React, { useEffect, useState } from 'react';
import { collection, onSnapshot, updateDoc } from 'firebase/firestore';
import { db } from '../firebase.js';

export function useCvQuestions(uid) {
  const [rows, setRows] = useState([]);
  const [state, setState] = useState('loading');
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (!uid) return;
    setState('loading');
    return onSnapshot(collection(db, 'userSettings', uid, 'cvQuestions'),
      { includeMetadataChanges: true }, snapshot => {
        if (snapshot.metadata.hasPendingWrites) return;
        setRows(snapshot.docs.map(doc => ({ ...doc.data(), ref: doc.ref })));
        setState(snapshot.metadata.fromCache ? 'cached' : 'ready');
      }, () => setState('error'));
  }, [uid, attempt]);
  const answered = row => ['accepted', 'rejected'].includes(row.decision);
  return {
    state, reload: () => retry(n => n + 1),
    pending: rows.filter(row => !answered(row)),
    history: rows.filter(answered),
  };
}

function Question({ row, saved, job }) {
  const [editing, setEditing] = useState(!saved);
  const [detail, setDetail] = useState(row.detail || '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(false);
  async function answer(decision) {
    setSaving(true);
    setError(false);
    try {
      await updateDoc(row.ref, { decision, detail: detail.trim() });
      setEditing(false);
    } catch {
      setError(true);
    } finally {
      setSaving(false);
    }
  }
  return (
    <article className="cv-question">
      <small>{saved ? (row.decision === 'accepted' ? 'Autorisé' : 'Refusé') : 'Puis-je ajouter cette mention au CV ?'}</small>
      <strong>{row.claim}</strong>
      {!job && row.source && <small>{row.source}</small>}
      {editing ? <>
        <label>Précision facultative
          <textarea maxLength={400} rows={2} placeholder="Ex. uniquement en projet étudiant"
            disabled={saving} value={detail} onChange={event => setDetail(event.target.value)} />
        </label>
        <div className="cv-actions">
          <button className="btn-accent" disabled={saving} onClick={() => answer('accepted')}>Autoriser</button>
          <button className="btn-secondary" disabled={saving} onClick={() => answer('rejected')}>Refuser</button>
          {saved && <button className="btn-secondary" disabled={saving}
            onClick={() => answer('pending')}>À revoir</button>}
        </div>
        {saving && <small role="status">Enregistrement en cours…</small>}
        {error && <small role="alert">Réponse non enregistrée. Réessaie.</small>}
      </> : <>
        {row.detail && <span>{row.detail}</span>}
        <button className="btn-secondary" onClick={() => setEditing(true)}>Modifier</button>
      </>}
    </article>
  );
}

export default function CvQuestions({ state, pending, history, reload, job, onAll, onAsk }) {
  if (job) {
    pending = pending.filter(row => row.jobUids?.includes(job.uid));
    history = history.filter(row => row.jobUids?.includes(job.uid));
  }
  if (state === 'loading') return <p role="status">Chargement des questions…</p>;
  if (state === 'error') return <div role="alert">Questions indisponibles.{' '}
    <button className="btn-secondary" onClick={reload}>Réessayer</button></div>;
  return (
    <section className="sheet">
      <div className="cv-question">
        <h3 className="agent-queue-title">{job ? job.title : pending.length ? 'À confirmer' : 'Questions CV'}</h3>
        {job && <>
          <small>{job.company} · {job.location}</small>
          <button className="btn-secondary" onClick={onAll}>Toutes les questions</button>
        </>}
        {state === 'cached' ? <p role="status">Synchronisation en attente. Les réponses affichées peuvent être anciennes.</p>
          : !pending.length && <p role="status">Aucune question en attente.</p>}
        {job && !pending.length && <>
          <small>Colle la consigne dans l’agent pour comparer cette offre à ton profil. Les questions apparaîtront ici.</small>
          <button className="btn-accent" onClick={onAsk}>Copier la consigne de vérification</button>
        </>}
        <small>Tes choix valent pour les prochains CV. Après tes réponses, relance la préparation depuis Dossiers.</small>
      </div>
      {pending.map(row => <Question key={row.ref.id} row={row} job={job} />)}
      {history.length > 0 && <details>
        <summary className="cv-history">Mes réponses ({history.length})</summary>
        {history.map(row => <Question key={row.ref.id + ':' + row.decision + ':' + row.detail} row={row} job={job} saved />)}
      </details>}
    </section>
  );
}
