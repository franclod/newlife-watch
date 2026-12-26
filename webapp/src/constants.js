export const DOMAIN_DEFS = [
  { key: 'auto_simulink', label: 'Automatique / Simulink' },
  { key: 'power', label: 'Élec. de puissance' },
  { key: 'embedded', label: 'Embarqué / Firmware' },
  { key: 'modeling', label: 'Modélisation R&D' },
  { key: 'robotics', label: 'Robotique' },
  { key: 'energy', label: 'Énergie / BESS / H2' },
  { key: 'plc_islands', label: 'Automatisme / PLC' },
  { key: 'eu', label: 'UE / CERN / ESA' },
];

export const TRACK_DEFS = [
  { key: 'vie', label: 'V.I.E', desc: 'Business France · Hors Europe & Îles' },
  { key: 'islands', label: 'Îles & ZNI', desc: 'La Réunion, Antilles, Corse, Pacifique' },
  { key: 'eu', label: 'Europe & Recherche', desc: 'CERN, ESA, institutions & recherche UE' },
  { key: 'startups', label: 'Startups Tech', desc: 'Scale-ups R&D contrôle, puissance, robotique' },
];

export const TRACK_CLEAN = {
  vie: 'V.I.E',
  islands: 'Îles & ZNI',
  eu: 'Europe & Recherche',
  startups: 'Startup',
};

export const DOWNVOTE_REASONS = [
  { code: 'domain', label: 'Domaine' },
  { code: 'location', label: 'Lieu' },
  { code: 'level', label: 'Niveau' },
  { code: 'company', label: 'Entreprise' },
];

export const PIPELINE_STAGES = [
  { key: 'to_apply', label: 'À postuler', short: 'À postuler', tone: 'neutral' },
  { key: 'applied', label: 'Postulé', short: 'Postulé', tone: 'accent' },
  { key: 'interview', label: 'Entretien', short: 'Entretien', tone: 'caution' },
  { key: 'offer', label: 'Offre reçue', short: 'Offre', tone: 'success' },
  { key: 'rejected', label: 'Refusé / clos', short: 'Refusé', tone: 'danger' },
];

export const STATUS_LABELS = {
  none: 'Aucun statut',
  to_apply: 'À postuler',
  applied: 'Postulé',
  interview: 'Entretien',
  offer: 'Offre reçue',
  rejected: 'Refusé / clos',
};

const CONTRACT_MAP = {
  full_time: 'Temps plein',
  'full-time': 'Temps plein',
  contract: 'Contrat',
  permanent: 'CDI',
};

export function stripLeadingSymbols(str) {
  return String(str || '')
    .replace(/^[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F✓✔⚠!\s]+/u, '')
    .trim();
}

export function formatContract(raw) {
  if (!raw) return '';
  const key = String(raw).trim().toLowerCase();
  return CONTRACT_MAP[key] || String(raw).trim();
}

export function formatLocation(raw) {
  if (!raw) return '';
  let s = String(raw).trim();
  s = s.replace(/,\s*([a-z]{2})\b/g, (_, cc) => `, ${cc.toUpperCase()}`);
  if (s.length > 5 && s === s.toUpperCase() && /[A-ZÀ-Ÿ]/.test(s)) {
    const keepUpper = new Set(['US', 'UK', 'FR', 'CH', 'CA', 'EU', 'UE', 'NC', 'DE', 'NL', 'ES', 'IT', 'BE']);
    s = s.toLowerCase().replace(/\b[\p{L}]+\b/gu, (w) => {
      const up = w.toUpperCase();
      if (keepUpper.has(up)) return up;
      return w.charAt(0).toUpperCase() + w.slice(1);
    });
  }
  return s;
}

export function daysAgo(iso) {
  if (!iso) return 999;
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return 999;
  return Math.max(0, (Date.now() - ts) / 86400000);
}

export function formatAge(iso) {
  if (!iso) return '';
  const d = daysAgo(iso);
  if (d < 1) return "Aujourd'hui";
  if (d < 2) return 'Hier';
  return `${Math.floor(d)} j`;
}

export function formatDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('fr-FR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function scoreTone(pct) {
  const v = Number(pct || 0);
  if (v >= 70) return 'high';
  if (v >= 55) return 'mid';
  return 'low';
}
