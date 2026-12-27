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
  const totalJobs = jobs.length;
  const topMatches = jobs.filter((j) => Number(j.chance_pct || 0) >= 70).length;
  const withSalary = jobs.filter((j) => Boolean(j.compensation && String(j.compensation).trim())).length;
  const avgChance = totalJobs
    ? Math.round(jobs.reduce((acc, j) => acc + Number(j.chance_pct || 0), 0) / totalJobs)
    : 0;

  const trackCounts = ['startups', 'islands', 'vie'].map((key) => ({
    key,
    label: TRACK_CLEAN[key] || key,
    count: jobs.filter((j) => j.track === key).length,
  }));

  const zoneMap = new Map();
  for (const j of jobs) {
    const z = stripLeadingSymbols(j.zone) || 'Autre';
    zoneMap.set(z, (zoneMap.get(z) || 0) + 1);
  }
  const zoneRows = [...zoneMap.entries()]
    .map(([label, count]) => ({ label, count }))
    .sort((a, b) => b.count - a.count);

  const domainRows = DOMAIN_DEFS.map((d) => ({
    label: d.label,
    count: jobs.filter((j) => (j.domain_keys || []).includes(d.key)).length,
  }))
    .filter((d) => d.count > 0)
    .sort((a, b) => b.count - a.count);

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
    <div className="view-stack">
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Offres actives</div>
          <div className="kpi-value">{totalJobs}</div>
          <div className="kpi-sub">France, DOM-TOM &amp; V.I.E</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Top Match (≥ 70 %)</div>
          <div className="kpi-value">{topMatches}</div>
          <div className="kpi-sub">Moyenne : {avgChance} %</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Salaire affiché</div>
          <div className="kpi-value">{withSalary}</div>
          <div className="kpi-sub">
            {totalJobs ? Math.round((withSalary / totalJobs) * 100) : 0} % du catalogue
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Tes avis</div>
          <div className="kpi-value">
            {upVotes.length} / {downVotes.length}
          </div>
          <div className="kpi-sub">Aimées / écartées</div>
        </div>
      </div>

      <div className="two-col">
        <section className="panel-card">
          <h3 className="panel-title">Par zone</h3>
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
          <h3 className="panel-title">Par domaine</h3>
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
          <h3 className="panel-title">Par piste</h3>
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
          <div className="panel-head-row">
            <h3 className="panel-title">Tes avis &amp; motifs</h3>
            {user && upVotes.length + downVotes.length > 0 && (
              <button
                type="button"
                className="btn-secondary"
                disabled={pushingVotes}
                onClick={onPushVotesToWatch}
              >
                <Upload size={14} />
                <span>{pushingVotes ? 'Envoi…' : 'Transmettre'}</span>
              </button>
            )}
          </div>

          {!user ? (
            <div className="panel-head-row">
              <span className="meta-note">Connecte-toi pour voir le bilan de tes avis.</span>
              <button type="button" className="btn-secondary" onClick={onSignIn}>
                Se connecter
              </button>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                <span className="token inline-token">
                  <ThumbsUp size={13} /> {upVotes.length} aimée{upVotes.length > 1 ? 's' : ''}
                </span>
                <span className="token warn inline-token">
                  <ThumbsDown size={13} /> {downVotes.length} écartée
                  {downVotes.length > 1 ? 's' : ''}
                </span>
              </div>

              <div className="bar-list">
                {reasonCounts.map((r) => (
                  <div key={r.code}>
                    <div className="bar-row-head">
                      <span>{r.label}</span>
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
        <div className="panel-head-row">
          <h3 className="panel-title inline-title">
            <Sparkles size={16} />
            <span>Synthèse IA des préférences</span>
          </h3>
          {prefs?.updated_at && (
            <span className="meta-note">Màj {formatDateTime(prefs.updated_at)}</span>
          )}
        </div>

        {!prefs || (!likesPatterns.length && !dislikesPatterns.length && !scoringRules.length) ? (
          <p className="meta-note" style={{ margin: 0 }}>
            Vote sur quelques offres puis transmets tes avis pour afficher ici les règles
            d’affinage apprises par la veille.
          </p>
        ) : (
          <div className="two-col" style={{ marginBottom: 0 }}>
            <div>
              <h4 className="sub-label">Ce qui te correspond</h4>
              {likesPatterns.length ? (
                <ul className="bullet-list">
                  {likesPatterns.map((p, idx) => (
                    <li key={idx}>{p}</li>
                  ))}
                </ul>
              ) : (
                <p className="meta-note">Pas encore assez d’avis positifs.</p>
              )}

              <h4 className="sub-label" style={{ marginTop: 16 }}>
                Ce que tu écartes
              </h4>
              {dislikesPatterns.length ? (
                <ul className="bullet-list">
                  {dislikesPatterns.map((p, idx) => (
                    <li key={idx}>{p}</li>
                  ))}
                </ul>
              ) : (
                <p className="meta-note">Pas encore assez d’avis négatifs.</p>
              )}
            </div>

            <div>
              <h4 className="sub-label">Règles d’affinage actives</h4>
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
