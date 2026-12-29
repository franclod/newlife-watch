// WebKit local, entièrement hors ligne. Les données et les appels sont simulés.
const path = require('node:path');
// Depuis webapp, installer les dépendances npm puis exécuter
// npm install --no-save --package-lock=false playwright@1.66.1
// npx playwright install webkit
// node tests/navigation.cjs
const root = path.resolve(__dirname, '..');
const { build } = require('esbuild');
const { webkit, devices } = require('playwright');
const fake = `
const user = { uid: 'test', displayName: 'Test', getIdToken: async () => 'mock' };
export const auth = { currentUser: user },
  db = {};
export const normalizeLocalhostIfNeeded = () => false,
  isEmbeddedPreview = () => false;
export const getStandaloneUrl = () => '',
  signInWithGoogle = async () => user,
  POPUP_FALLBACK_CODES = new Set();
let login;
export function onAuthStateChanged(_, cb) {
  login = cb;
  cb(user);
  return () => {};
}
export function signOutUser() {
  auth.currentUser = null;
  login(null);
}
export const doc = (_, name, id) => ({ name, id }),
  collection = (_, ...parts) => ({name:parts.join('/')}),
  query = (x, ...filters) => ({ ...x, filters }),
  where = (key, op, value) => ({ key, value });
const jobs = ['Alpha', 'Beta', 'Gamma'].map((title, i) => ({
  uid: title,
  title,
  track: 'startups',
  url: i === 0 ? 'https://mon-vie-via.businessfrance.fr/offres/0000' : 'https://example.org/job',
  location: 'Nice',
  company: 'Test',
  chance_pct: [99, 81, 32][i],
  score: 9,
  first_seen: new Date(Date.now() - (3 - i) * 3600000).toISOString(),
}));
window.records = {};
for (const [id, jobUid, status] of [
  ['test_hash', 'Archive', 'applied'],
  ['test_id0', 'Alpha', 'review'],
  ['test_id1', 'Beta', 'review'],
]) {
  window.records[id] = {
    ownerId: 'test',
    jobUid,
    jobTitle: jobUid,
    status,
    jobCompany: 'Test',
    favorite: jobUid === 'Alpha',
    notes: 'Note privée',
    applicationPack: {
      cvHtml: '<h1>CV témoin</h1>',
      coverLetter: 'Version initiale',
      cvFilename: 'exemple.pdf',
    },
  };
}
const snap = (items) => {
  const docs = Object.entries(items).map(([id, x]) => ({ id, data: () => ({ ...x }) }));
  return { docs, forEach: (cb) => docs.forEach(cb) };
};
let listener;
window.fact = {claim:'Utilisation de SimTest en formation', source:'Alpha', jobUids:['Alpha'], decision:'pending', detail:''};
window.mockQueue = status => {
  records.test_id0.status = records.test_id1.status = status;
  listener(snap(records));
};
Object.defineProperty(navigator, 'clipboard', {value:{writeText: async text => {window.copied = text;}}});
let refreshQuestions;
export function onSnapshot(ref, cb, next) {
  if (ref.name === 'userSettings/test/cvQuestions') {
    refreshQuestions = () => next({ metadata:{}, docs:[{ref:{id:'fact'}, data:()=>({...window.fact})}] });
    refreshQuestions();
  }
  if (ref.name === 'jobs') cb(snap(Object.fromEntries(jobs.map((j, i) => ['id' + i, j]))));
  if (ref.name === 'jobInteractions') {
    listener = cb;
    cb(snap(window.records));
  }
  if (ref.name === 'userSettings')
    cb({ exists: () => true, data: () => ({ minMatchThreshold: 0, enabledTracks: ['startups'] }) });
  return () => {};
}
export const getDocsFromServer = async (ref) =>
  snap(
    Object.fromEntries(
      Object.entries(records).filter(([, record]) =>
        ref.filters.every(({ key, value }) => record[key] === value),
      ),
    ),
  );
window.writes = [];
window.mockFavorite = body => {
  const id = body.interactionId || 'test_id2';
  records[id] = { ...records[id], ...body, ownerId: 'test' };
  listener(snap(records));
};
export async function setDoc(ref, data, options) {
  if (window.deny) throw new Error('test');
  if (ref.id === 'fact') {
    Object.assign(window.fact, data);
    return refreshQuestions();
  }
  window.writes.push({ ref, data });
  window.records[ref.id] = { ...(options?.merge ? window.records[ref.id] : {}), ...data };
  listener(snap(window.records));
}
export const updateDoc = (ref, data) => setDoc(ref, data, { merge: true });
`;
(async () => {
  const result = await build({
    absWorkingDir: root,
    entryPoints: ['src/main.jsx'],
    outfile: 'app.js',
    bundle: true,
    write: false,
    define: { 'process.env.NODE_ENV': '"production"' },
    plugins: [
      {
        name: 'offline',
        setup(b) {
          b.onResolve({ filter: /^(\.\.?\/firebase\.js|firebase\/(auth|firestore))$/ }, () => ({
            path: 'offline',
            namespace: 'mock',
          }));
          b.onLoad({ filter: /.*/, namespace: 'mock' }, () => ({ contents: fake }));
        },
      },
    ],
  });
  const browser = await webkit.launch();
  let failures = 0;
  function check(msg, result) {
    console.log(result ? 'OK' : 'ECHEC', msg);
    if (!result) failures++;
  }
  try {
    let dispatch;
    const page = await browser.newPage({ ...devices['iPhone 13'], locale: 'fr-FR' });
    page.setDefaultTimeout(4500);
    page.on('pageerror', (err) => {
      console.error(err.message);
      failures++;
    });
    await page.route('**/*', async (r) => {
      const p = new URL(r.request().url()).pathname;
      if (p === '/')
        return r.fulfill({
          contentType: 'text/html; charset=utf-8',
          body: '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/app.css"><div id="root"></div><script src="/app.js"></script>',
        });
      if (['/app.js', '/app.css'].includes(p))
        return r.fulfill({
          contentType: p.endsWith('js') ? 'application/javascript' : 'text/css',
          body: result.outputFiles.find((f) => f.path.endsWith(p.slice(1))).text,
        });
      if (p === '/api/favorites') {
        if (r.request().method() === 'POST') {
          if (await page.evaluate(() => !!window.deny)) return r.fulfill({status: 409});
          await page.evaluate(body => window.mockFavorite(body), r.request().postDataJSON());
        }
        return r.fulfill({json:{events:[], archived:{}}});
      }
      if (p === '/api/watch/dispatch') dispatch = r.request().postDataJSON();
      if (p.includes('/details')) {
        const first = p.includes('id0');
        if (first) await new Promise((r) => setTimeout(r, 850));
        return r
          .fulfill({
            json: {
              aiBrief: { available: true, pitch_fr: first ? 'Résumé Alpha' : 'Résumé Beta' },
            },
          })
          .catch(() => {});
      }
      return r.fulfill({ json: {} });
    });
    const go = async () => {
      await page.goto('http://localhost/');
      await page.locator('.offer').first().waitFor();
    };
    const click = async (text) => page.locator('.mobile-nav-btn').filter({ hasText: text }).click();
    const width = async (label) =>
      check(label, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await go();
    await width('Offres 390 px');
    await page.locator('.offer-title-btn').last().scrollIntoViewIfNeeded();
    const before = await page.evaluate(() => scrollY);
    await page.locator('.offer-title-btn').last().click();
    await page.locator('.brief-back-btn').click();
    await page.locator('.offer').first().waitFor();
    check('Retour à la position de lecture', await page.evaluate(y=>Math.abs(scrollY-y)<5,before));
    check(
      'Seuil zéro correctement affiché',
      (await page.getByLabel('Seuil de compatibilité').inputValue()) === '0',
    );
    await page.getByRole('button', { name: /Récentes/ }).click();
    await page.getByLabel('Trier par').selectOption('date');
    await page.getByLabel('Trier par').selectOption('chance');
    check(
      'Tri par chances dans Récentes',
      (await page.locator('.offer-title-btn').first().innerText()).includes('Alpha'),
    );
    await page.getByRole('button', { name: /Top Match/ }).click();
    await page.locator('.offer-title-btn').first().click();
    await page.getByLabel('Offre suivante').click();
    await page.waitForTimeout(1100);
    check(
      'Résumé de la bonne offre après navigation rapide',
      (await page.locator('.brief-pitch').innerText()) === 'Résumé Beta',
    );
    await width('Détail 390 px');
    await click('Agent');
    await width('Candidatures 390 px');
    await page.evaluate(() => mockQueue('to_apply'));
    await page.locator('.queue-row').filter({hasText:'Beta'}).locator('.cv-trigger').click();
    await page.getByText('Copier la consigne de vérification').click();
    check('Consigne limitée à Beta', await page.evaluate(() => copied.includes('jobUid : Beta') && !copied.includes('Alpha')));
    await page.getByText('Dossiers', {exact:true}).click();
    await page.locator('.queue-row').filter({hasText:'Alpha'}).locator('.cv-trigger').click();
    await page.getByLabel('Précision facultative').waitFor();
    for (const w of [375, 430, 1366, 390]) {
      await page.setViewportSize({width:w, height:844});
      await width('Questions CV ' + w);
      if (process.env.CV_SCREEN && w === 375) await page.screenshot({scale:'css', path:process.env.CV_SCREEN});
    }
    await page.getByLabel('Précision facultative').fill('Projet étudiant');
    await page.evaluate(() => window.deny = true);
    await page.getByText('Autoriser', {exact:true}).click();
    await page.getByText(/Réponse non enregistrée/).waitFor();
    await page.evaluate(() => window.deny = false);
    await page.getByText('Autoriser', {exact:true}).click();
    await page.getByText('Mes réponses (1)').click();
    check('Mention autorisée avec contexte', await page.evaluate(() =>
      fact.decision === 'accepted' && fact.detail === 'Projet étudiant'));
    await page.getByText('Modifier', {exact:true}).click();
    await page.getByText('Refuser', {exact:true}).click();
    await page.getByText('Refusé', {exact:true}).waitFor();
    check('Refus mémorisé', await page.evaluate(() => fact.decision === 'rejected'));
    await page.evaluate(() => mockQueue('review'));
    await page.getByText('Dossiers', {exact:true}).click();
    const tracking = page.getByRole('button', {name: /^Suivi \(/});
    await tracking.click();
    for (const w of [375, 430, 1366, 390]) {
      await page.setViewportSize({width:w, height:844});
      await width('Suivi ' + w);
    }
    check('Suivi séparé des CV', await page.locator('.status-select').isVisible() &&
      await page.getByText('Tout valider').count() === 0);
    await page.locator('.status-select').selectOption('interview');
    await page.getByText('Dossiers', {exact:true}).click();
    check(
      'Statut archivé sans doublon',
      await page.evaluate(
        () => records.test_hash.status === 'interview' && Object.keys(records).length === 3,
      ),
    );
    check('CV repliés à l’ouverture', await page.locator('.cv-preview-frame').count() === 0);
    await page.getByText('Voir le CV et la lettre').first().click();
    const [popup] = await Promise.all([
      page.waitForEvent('popup'),
      page.getByText('Ouvrir PDF').first().click(),
    ]);
    await popup.waitForTimeout(350);
    check(
      'Aperçu imprimable non vide',
      popup.frames().length > 1 &&
        (await popup.frames()[1].locator('h1').textContent()) === 'CV témoin',
    );
    await popup.close();
    await page.getByRole('tab', { name: 'Lettre' }).first().click();
    await page.locator('.lm-editor').fill('Lettre corrigée');
    await page.getByText('Replier le dossier').click();
    await page.getByText('Voir le CV et la lettre').last().click();
    page.once('dialog', d => d.accept());
    await page.getByText('Tout valider').click();
    check(
      'Validation groupée avec lettre modifiée',
      await page.evaluate(
        () =>
          records.test_id0.applicationPack.coverLetter === 'Lettre corrigée' &&
          records.test_id0.status === 'manual_submit' && !records.test_id0.appliedAt &&
          records.test_id1.status === 'approved',
      ),
    );
    for (const w of [375, 390, 430, 1366]) {
      await page.setViewportSize({width:w, height:844});
      await width('Dépôt ' + w);
      if (process.env.NEWLIFE_PREVIEW) await page.screenshot({scale:'css', path: process.env.NEWLIFE_PREVIEW + w + '.png'});
    }
    await page.setViewportSize({width:390, height:844});
    await page.getByText('Copier la consigne d’envoi', {exact:false}).click();
    check('Business France exclu de la consigne groupée', await page.evaluate(() => copied.includes('Beta') && !copied.includes('Alpha')));
    await page.getByText('Copier la consigne de dépôt').click();
    check('Consigne individuelle sans envoi', await page.evaluate(() => copied.includes('Alpha') && !copied.includes('Beta') && records.test_id0.status === 'manual_submit'));
    const declare = page.locator('.manual-row').getByText('Déclarer le dépôt');
    page.once('dialog', d => d.dismiss());
    await declare.click();
    check('Annulation sans faux dépôt', await page.evaluate(() => records.test_id0.status === 'manual_submit' && !records.test_id0.appliedAt));
    page.once('dialog', d => d.accept());
    await declare.click();
    await tracking.click();
    await page.waitForFunction(() => records.test_id0.status === 'applied' && records.test_id0.appliedAt);
    await page.locator('.sent-row').filter({hasText:'Alpha'}).locator('select').selectOption('manual_submit');
    check('Correction sans perdre le dossier', await page.evaluate(() => !records.test_id0.appliedAt && records.test_id0.applicationPack.coverLetter === 'Lettre corrigée'));
    await go();
    await page.getByLabel('Masquer cette offre').first().click();
    await page.getByRole('button', { name: 'Annuler' }).click();
    await page.waitForFunction(() => records.test_id0.favorite && !records.test_id0.hidden);
    check(
      'Annuler restaure le favori',
      await page.evaluate(() => records.test_id0.favorite && !records.test_id0.hidden),
    );
    await page.locator('.offer-title-btn').first().click();
    await page.getByText('Voir le suivi').click();
    check(
      'Statut conservé au retour dans le suivi',
      await page.evaluate(() => records.test_id0.status === 'review'),
    );
    await click('Offres');
    await page.evaluate(() => (records.test_id0.notes = 'Autre appareil'));
    await page.getByLabel('Retirer des favoris').click();
    await page.waitForFunction(() => !records.test_id0.favorite);
    check(
      'Une étoile ne remplace pas une note distante',
      await page.evaluate(() => records.test_id0.notes === 'Autre appareil'),
    );
    await page.locator('.offer').last().getByLabel('Ajouter aux favoris').click();
    await page.waitForFunction(() => window.records.test_id2?.favorite);
    check(
      'Nouveau favori indépendant',
      await page.evaluate(
        () => records.test_id2.jobUid === 'Gamma' && records.test_id0.notes === 'Autre appareil',
      ),
    );
    await click('Favoris');
    await page.locator('.favorite-tabs').waitFor();
    await width('Favoris 390 px');
    await page.evaluate(() => window.mockFavorite({interactionId:'test_hash',favorite:true, jobUid:'Archive'}));
    await page.getByText(/Hors catalogue/).first().waitFor();
    check('Favori hors catalogue conservé',await page.locator('.offer-title-btn').count()===2);
    await page.getByText('Historique',{exact:true}).click();
    await page.getByText(/date inconnue/).first().waitFor();
    check('Pas de date inventée', await page.getByText(/date inconnue/).count()===2);
    await page.locator('.offer-title-btn').first().click();
    await page.locator('.brief-page').waitFor();
    await page.goBack();
    await page.locator('.favorite-tabs').waitFor();
    check('Retour navigateur vers le même historique',await page.getByText(/date inconnue/).count()===2);
    await click('Stats');
    await page.getByText('Stats & IA', {exact:true}).filter({visible:true}).first().waitFor();
    await width('Stats 390 px');
    await click('Veille');
    await page.locator('#prefMatch').waitFor();
    await width('Veille 390 px');
    const active = page.locator('.pill-btn[aria-pressed=true]').first();
    if (!(await active.isDisabled())) await active.click();
    check(
      'Au moins une piste sélectionnée',
      (await page.locator('.pill-btn[aria-pressed=true]').count()) === 1,
    );
    await page.locator('.panel-disclosure summary').click();
    await page.locator('#watchGhToken').fill('fictif');
    await page.getByText('Lancer maintenant').click();
    await page.waitForFunction(() => document.querySelector('#watchGhToken').value === '');
    check(
      'Veille manuelle sans paramètres obsolètes',
      Object.keys(dispatch.inputs).sort().join(',') === 'domain,dry_run,include_seen',
    );
    await page.setViewportSize({ width: 375, height: 812 });
    await click('Offres');
    await width('Offres 375 px');
    await page.setViewportSize({ width: 1366, height: 850 });
    await width('Offres bureau');
    await page.getByRole('searchbox').fill('Gamma');
    check('Recherche', (await page.locator('.offer').count()) === 1);
    await page.getByRole('searchbox').fill('');
    await page.evaluate(() => (window.deny = true));
    await page.getByLabel('Ajouter aux favoris').first().click();
    await page.waitForTimeout(200);
    check(
      'Erreur de sauvegarde signalée',
      await page
        .locator('.toast')
        .innerText()
        .then((t) => t.includes('Enregistrement impossible')),
    );
    console.log('Echecs', failures);
    process.exitCode = failures ? 1 : 0;
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
