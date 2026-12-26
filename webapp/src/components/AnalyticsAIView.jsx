import React from 'react';
import { Sparkles, ThumbsDown, ThumbsUp, Upload } from 'lucide-react';
import {
  DOMAIN_DEFS,
  DOWNVOTE_REASONS,
  TRACK_CLEAN,
  formatDateTime,
  stripLeadingSymbols,
} from '../constants.js';

export default function AnalyticsAIView({
  jobs,
  meta,
  interactions,
  user,
  onSignIn,
  onPushVotesToWatch,
  pushingVotes,
}) {
  const activeJobs = jobs;
  const totalJobs = activeJobs.length;
  const topMatches = activeJobs.filter((j) => Number(j.chance_pct || 0) >= 70).length;
  const remoteJobs = activeJobs.filter((j) => j.remote).length;
  const avgChance = totalJobs
    ? Math.round(activeJobs.reduce((acc, j) => acc + Number(j.chance_pct || 0), 0) / totalJobs)
    : 0;

  // By track
  const trackCounts = ['vie', 'islands', 'eu', 'startups'].map((key) => ({
    key,
    label: TRACK_CLEAN[key] || key,
    count: activeJobs.filter((j) => j.track === key).length,
  }));

  // By zone
  const zoneMap = new Map();
  for (const j of activeJobs) {
    const z = stripLeadingSymbols(j.zone) || 'Autre';
    zoneMap.set(z, (zoneMap.get(z) || 0) + 1);
  }
  const zoneRows = [...zoneMap.entries()]
    .map(([label, count]) => ({ label, count }))
    .sort((a, b) => b.count - a.count);

  // By domain
  const domainRows = DOMAIN_DEFS.map((d) => ({
    label: d.label,
    count: activeJobs.filter((j) => (j.domain_keys || []).includes(d.key)).length,
  }))
    .filter((d) => d.count > 0)
    .sort((a, b) => b.count - a.count);

  // User votes breakdown
  const allInteractions = Object.values(interactions);
  const upVotes = allInteractions.filter((it) => it.vote === 'up');
  const downVotes = allInteractions.filter((it) => it.vote === 'down');
  const reasonCounts = DOWNVOTE_REASONS.map((r) => ({
    ...r,
    count: downVotes.filter((it) => it.voteReason === r.code).length,
  }));

  const prefs = meta?.preferencesProfile || null;
  const likesPatterns = Array.isArray(prefs?.likes_patterns) ? prefs.likes_patterns : [];
  const dislikesPatterns = Array.isArray(prefs?.dislikes_patterns) ? prefs.dislikes_patterns : [];
  const scoringRules = Array.isArray(prefs?.scoring_rules) ? prefs.scoring_rules : [];

  const maxZone = Math.max(1, ...zoneRows.map((z) => z.count));
  const maxDomain = Math.max(1, ...domainRows.map((d) => d.count));
  const maxTrack = Math.max(1, ...trackCounts.map((t) => t.count));

  return (
    <div>
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Offres actives</div>
          <div className="kpi-value">{totalJobs}</div>
          <div className="kpi-sub">Hors Senior · 4 pistes</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Top Match (≥ 70 %)</div>
          <div className="kpi-value">{topMatches}</div>
          <div className="kpi-sub">Moyenne globale : {avgChance} %</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Télétravail ouvert</div>
          <div className="kpi-value">{remoteJobs}</div>
          <div className="kpi-sub">
            {totalJobs ? Math.round((remoteJobs / totalJobs) * 100) : 0} % du catalogue
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Tes avis enregistrés</div>
          <div className="kpi-value">
            {upVotes.length} / {downVotes.length}
          </div>
          <div className="kpi-sub">👍 aimées · 👎 écartées</div>
        </div>
      </div>

      <div className="two-col">
        <section className="panel-card">
          <h3 className="panel-title">Répartition par zone géographique</h3>
          <p className="panel-desc">Volume d'offres actives retenues par grande région.</p>
          <div className="bar-list">
            {zoneRows.map((row) => (
              <div key={row.label}>
                <div className="bar-row-head">
                  <span>{row.label}</span>
                  <strong>{row.count}</strong>
                </div>
                <div className="bar-track">
                  <div
                    className="bar-fill"
                    style={{ width: `${Math.round((row.count / maxZone) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="panel-card">
          <h3 className="panel-title">Répartition par domaine technique</h3>
          <p className="panel-desc">
            Séparation stricte entre Automatique / Commande R&amp;D et Automatisme PLC.
          </p>
          <div className="bar-list">
            {domainRows.map((row) => (
              <div key={row.label}>
                <div className="bar-row-head">
                  <span>{row.label}</span>
                  <strong>{row.count}</strong>
                </div>
                <div className="bar-track">
                  <div
                    className="bar-fill"
                    style={{ width: `${Math.round((row.count / maxDomain) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <div className="two-col">
        <section className="panel-card">
          <h3 className="panel-title">Volume par piste de veille</h3>
          <p className="panel-desc">Équilibre des 4 connecteurs quotidiens.</p>
          <div className="bar-list">
            {trackCounts.map((row) => (
              <div key={row.key}>
                <div className="bar-row-head">
                  <span>{row.label}</span>
                  <strong>{row.count}</strong>
                </div>
                <div className="bar-track">
                  <div
                    className="bar-fill caution"
                    style={{ width: `${Math.round((row.count / maxTrack) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="panel-card">
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'flex-start',
              gap: 10,
            }}
          >
            <div>
              <h3 className="panel-title">Tes avis & motifs de rejet</h3>
              <p className="panel-desc">
                Utilisés par l'analyse IA pour affiner les notes des prochaines veilles.
              </p>
            </div>
            {user && upVotes.length + downVotes.length > 0 && (
              <button
                type="button"
                className="btn-secondary"
                disabled={pushingVotes}
                onClick={onPushVotesToWatch}
              >
                <Upload size={14} />
                <span>{pushingVotes ? 'Envoi…' : 'Transmettre à la veille'}</span>
              </button>
            )}
          </div>

          {!user ? (
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
              <span className="meta-note">Connecte-toi pour voir le bilan de tes avis.</span>
              <button type="button" className="btn-secondary" onClick={onSignIn}>
                Se connecter
              </button>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
                <span className="token" style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                  <ThumbsUp size={13} /> {upVotes.length} aimée{upVotes.length > 1 ? 's' : ''}
                </span>
                <span className="token warn" style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                  <ThumbsDown size={13} /> {downVotes.length} écartée{downVotes.length > 1 ? 's' : ''}
                </span>
              </div>

              <div className="bar-list">
                {reasonCounts.map((r) => (
                  <div key={r.code}>
                    <div className="bar-row-head">
                      <span>Motif : {r.label}</span>
                      <strong>{r.count}</strong>
                    </div>
                    <div className="bar-track">
                      <div
                        className="bar-fill danger"
                        style={{
                          width: `${
                            downVotes.length ? Math.round((r.count / downVotes.length) * 100) : 0
                          }%`,
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>

      <section className="panel-card">
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 12,
            flexWrap: 'wrap',
            marginBottom: 8,
          }}
        >
          <h3 className="panel-title" style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
            <Sparkles size={17} />
            <span>Synthèse IA des préférences</span>
          </h3>
          {prefs?.updated_at && (
            <span className="meta-note">Mise à jour : {formatDateTime(prefs.updated_at)}</span>
          )}
        </div>

        {!prefs || (!likesPatterns.length && !dislikesPatterns.length && !scoringRules.length) ? (
          <p className="panel-desc" style={{ marginBottom: 0 }}>
            Aucune synthèse IA n'a encore été générée : vote 👍 / 👎 sur plusieurs offres puis
            transmets tes avis à la veille quotidienne pour que les règles d'affinage apparaissent ici.
          </p>
        ) : (
          <div className="two-col" style={{ marginBottom: 0 }}>
            <div>
              <h4 className="drawer-section-title">Ce qui te correspond (👍)</h4>
              {likesPatterns.length ? (
                <ul className="bullet-list">
                  {likesPatterns.map((p, idx) => (
                    <li key={idx}>{p}</li>
                  ))}
                </ul>
              ) : (
                <p className="meta-note">Pas encore assez de 👍.</p>
              )}

              <h4 className="drawer-section-title" style={{ marginTop: 16 }}>
                Ce que tu écartes (👎)
              </h4>
              {dislikesPatterns.length ? (
                <ul className="bullet-list">
                  {dislikesPatterns.map((p, idx) => (
                    <li key={idx}>{p}</li>
                  ))}
                </ul>
              ) : (
                <p className="meta-note">Pas encore assez de 👎.</p>
              )}
            </div>

            <div>
              <h4 className="drawer-section-title">Règles d'affinage injectées dans le scoring</h4>
              {scoringRules.length ? (
                <ul className="bullet-list">
                  {scoringRules.map((rule, idx) => (
                    <li key={idx}>{rule}</li>
                  ))}
                </ul>
              ) : (
                <p className="meta-note">Aucune règle enregistrée.</p>
              )}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
