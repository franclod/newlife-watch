// Only check known recruitment hosts from the public feed, never a URL from a user.
const hosts = new Set([
  'apply.workable.com', 'careers.exotrail.com', 'careers.maia-space.com',
  'delair.teamtailor.com', 'jobs.ashbyhq.com', 'jobs.lever.co',
  'mon-vie-via.businessfrance.fr', 'taleez.com', 'www.adzuna.fr',
  'www.welcometothejungle.com', 'boards.greenhouse.io', 'job-boards.greenhouse.io',
]);

export function classify(status, html, previous = {}, now = Date.now()) {
  const checkedAt = new Date(now).toISOString();
  const expired = reason => ({ checkedAt, expired: true, reason });
  if (status === 410) return expired('Annonce retirée par la source');
  if (status === 404) {
    const missingSince = previous.missingSince || checkedAt;
    if (now - Date.parse(missingSince) >= 6 * 3600000) {
      return { ...expired('Lien introuvable à plusieurs reprises'), missingSince };
    }
    return { checkedAt, missingSince, expired: !!previous.expired, reason: previous.reason || '' };
  }
  if (status !== 200) return { ...previous, checkedAt };
  const date = /"@type"\s*:\s*"JobPosting"/i.test(html) && html.match(/"validThrough"\s*:\s*"(\d{4}-\d\d-\d\d(?:T[^"]+)?)"/i)?.[1];
  const end = date?.length === 10 ? date + 'T23:59:59Z' : date;
  if (Date.parse(end) < now) return expired('Date limite dépassée');
  const text = html.replace(/<(script|style)\b[^>]*>[\s\S]*?<\/\1>/gi, ' ')
    .replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
  if (/this (?:job|position|job posting) (?:has (?:expired|been filled|been closed)|is no longer (?:available|open))|no longer accepting applications for this (?:job|position)|cette (?:offre|annonce) (?:a expiré|n['’]est plus (?:disponible|en ligne))|ce poste a (?:déjà )?été pourvu/i.test(text)) {
    return expired('Clôture annoncée par le recruteur');
  }
  if (previous.expired && !(/"@type"\s*:\s*"JobPosting"/i.test(html) || Date.parse(end) > now)) {
    return { ...previous, checkedAt };
  }
  return { checkedAt, expired: false, reason: '' };
}

async function probe(snap) {
  const { url, availability = {} } = snap.data();
  let next;
  try {
    const link = new URL(url);
    if (link.protocol !== 'https:' || link.port || !hosts.has(link.hostname)) return;
    const resp = await fetch(link, { redirect: 'manual', signal: AbortSignal.timeout(4500) });
    let text = '';
    if (resp.status === 200) {
      const decoder = new TextDecoder();
      for await (const chunk of resp.body) {
        text += decoder.decode(chunk, { stream: true });
        if (text.length > 1500000) break;
      }
    } else await resp.body?.cancel();
    next = classify(resp.status, text, availability);
  } catch {
    next = classify(0, '', availability);
  }
  await snap.ref.update({ availability: next }, { lastUpdateTime: snap.updateTime });
}

export async function inspectOldest(docs, limit = 8) {
  const due = docs.filter(d => d.exists && d.data().url)
    .sort((a,b) => (a.data().availability?.checkedAt || '').localeCompare(b.data().availability?.checkedAt || ''))
    .filter(d => {
      const t = Date.parse(d.data().availability?.checkedAt);
      try {
        return hosts.has(new URL(d.data().url).hostname) && (!t || Date.now() - t > 6 * 3600000);
      } catch { return false; }
    });
  await Promise.allSettled(due.slice(0, limit).map(probe));
}

export function registerFavorites(app, db, auth, jobDocId) {
  const events = uid => db.collection('favoriteHistory').doc(uid).collection('events');
  app.post('/api/favorites', auth, async (req, res) => {
    const { jobUid, favorite, hidden, interactionId } = req.body || {};
    const uid = req.user.uid;
    if (typeof jobUid !== 'string' || !jobUid || jobUid.length > 200 ||
        typeof favorite !== 'boolean' || (hidden !== undefined && typeof hidden !== 'boolean') ||
        (interactionId !== undefined && (typeof interactionId !== 'string' || interactionId.includes('/') ||
          !interactionId.startsWith(uid + '_') || interactionId.length > 200))) {
      return res.status(400).json({ error: 'Favori invalide' });
    }
    const key = jobDocId(jobUid);
    const ref = db.collection('jobInteractions').doc(interactionId || uid + '_' + key);
    try {
      await db.runTransaction(async tx => {
        const snap = await tx.get(ref);
        let row = snap.data();
        if (snap.exists) {
          if (row.ownerId !== uid || row.jobUid !== jobUid) throw Error('Mismatch');
          if (row.favorite === favorite && (hidden === undefined || hidden === row.hidden)) return;
        } else {
          const job = (await tx.get(db.collection('jobs').doc(key))).data();
          if (!job || job.uid !== jobUid || ref.id !== uid + '_' + key) throw Error('Missing');
          row = { ownerId: uid, jobUid, jobTitle: job.title, jobCompany: job.company,
            jobLocation: job.location, jobUrl: job.url, jobZone: job.zone, jobTrack: job.track,
            jobChancePct: job.chance_pct, vote: '', voteReason: '', favorite: false,
            hidden: false, status: 'none', notes: '', appliedAt: '' };
        }
        const updatedAt = new Date().toISOString();
        const patch = { favorite, updatedAt };
        if (hidden !== undefined) patch.hidden = hidden;
        if (snap.exists) tx.update(ref, patch);
        else tx.set(ref, { ...row, ...patch });
        if (row.favorite !== favorite) {
          tx.create(events(uid).doc(), {
            jobUid, title: row.jobTitle, company: row.jobCompany, location: row.jobLocation,
            url: row.jobUrl, favorite, at: updatedAt,
          });
        }
      });
      res.json({ ok: true });
    } catch { res.status(409).json({ error: 'Favori non enregistré' }); }
  });

  app.get('/api/favorites', auth, async (req, res) => {
    res.set('Cache-Control', 'private, no-store');
    try {
      const uid = req.user.uid;
      const [log, rows] = await Promise.all([
        events(uid).orderBy('at','desc').get(),
        db.collection('jobInteractions').where('ownerId','==',uid).select('favorite','jobUid').get(),
      ]);
      const list = rows.docs.filter(d => d.data().favorite).map(d => jobDocId(d.data().jobUid));
      const archived = {};
      for (let i=0; i<list.length; i+=100) {
        const refs = list.slice(i,i+100).map(id => db.collection('jobArchive').doc(id));
        const docs = await db.getAll(...refs);
        const active = await db.getAll(...list.slice(i,i+100).map(id => db.collection('jobs').doc(id)),
          { fieldMask: ['url', 'availability'] });
        if (!req.query?.log) {
          await inspectOldest([...active, ...docs.filter((_, n) => !active[n].exists)], 6);
        }
        const refreshed = !req.query?.log && docs.some(d => d.exists) ? await db.getAll(...refs) : docs;
        for (const d of refreshed) {
          if (d.exists) archived[d.data().uid] = d.data().availability || null;
        }
      }
      const history = log.docs.map(d => ({ id: d.id, ...d.data() }));
      const earliest = new Map(history.map(event => [event.jobUid, event]));
      for (const event of earliest.values()) {
        if (!event.favorite) history.push({ ...event, id: 'initial-' + event.id, favorite: true, at: null });
      }
      res.json({ events: history, archived });
    } catch { res.status(500).json({ error: 'Historique indisponible' }); }
  });
}
