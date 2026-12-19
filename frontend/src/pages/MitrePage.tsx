import React, { useEffect, useMemo, useState } from 'react';
import { Shield } from 'lucide-react';
import { api } from '../services/api';
import { CommonEventEnvelope, EntitySummary, MitreMatrixResponse } from '../types';

interface MitrePageProps {
  selectedCampaign?: string;
  selectedRun?: string;
  events?: CommonEventEnvelope[];
  entities?: EntitySummary[];
}

export const MitrePage: React.FC<MitrePageProps> = ({
  selectedCampaign,
  selectedRun,
  events = [],
  entities = [],
}) => {
  const [mitre, setMitre] = useState<MitreMatrixResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    api
      .getMitreMatrix(selectedCampaign || undefined, selectedRun || undefined)
      .then((res) => {
        if (active) setMitre(res);
      })
      .catch((e) => {
        if (active) setError(e?.message || 'Failed to load MITRE ATT&CK matrix');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedCampaign, selectedRun]);

  const techniqueSummary = useMemo(() => {
    const entityMap = new Map(entities.map((e) => [e.entity_id, e]));
    const byTech = new Map<
      string,
      {
        attack_id: string;
        attack_name: string;
        tactic: string;
        count: number;
        entityIds: Set<string>;
        hosts: Set<string>;
      }
    >();

    for (const ev of events) {
      const aid = ev.technique?.attack_id;
      if (!aid) continue;
      let rec = byTech.get(aid);
      if (!rec) {
        rec = {
          attack_id: aid,
          attack_name: ev.technique.attack_name || ev.technique.internal_name,
          tactic: ev.technique.tactic || 'Unknown',
          count: 0,
          entityIds: new Set<string>(),
          hosts: new Set<string>(),
        };
        byTech.set(aid, rec);
      }
      rec.count += 1;
      rec.entityIds.add(ev.correlation.entity_id);
      if (ev.host?.host_id) rec.hosts.add(ev.host.host_id);
    }

    return Array.from(byTech.values())
      .map((rec) => {
        let success = 0;
        let failed = 0;
        let stalled = 0;
        rec.entityIds.forEach((eid) => {
          const st = entityMap.get(eid);
          if (!st) return;
          if (st.current_status === 'completed' || st.current_status === 'running') success += 1;
          else if (st.current_status === 'failed') failed += 1;
          else if (st.current_status === 'stalled' || st.current_status === 'timeout' || st.is_stalled) stalled += 1;
        });
        return {
          attack_id: rec.attack_id,
          attack_name: rec.attack_name,
          tactic: rec.tactic,
          count: rec.count,
          success,
          failed,
          stalled,
          hosts: Array.from(rec.hosts),
        };
      })
      .sort((a, b) => b.count - a.count);
  }, [events, entities]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      <div className="glass-panel" style={{ padding: '18px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <Shield size={20} color="#3b82f6" />
          <div>
            <h2 style={{ fontSize: '18px', fontWeight: 700, color: '#fff', margin: 0 }}>
              MITRE ATT&CK Coverage Matrix
            </h2>
            <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
              Observed tactics and techniques across C2, shell, and exfiltration telemetry with provenance counts.
            </p>
          </div>
        </div>
        {mitre && (
          <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', fontSize: '12px' }}>
            <span className="glass-capsule">Tactics: <strong>{mitre.unique_tactics_count}</strong></span>
            <span className="glass-capsule">Techniques: <strong>{mitre.unique_techniques_count}</strong></span>
            <span className="glass-capsule">Events: <strong>{mitre.total_events_analyzed}</strong></span>
          </div>
        )}
      </div>

      {error && (
        <div className="glass-panel" style={{ padding: '16px', color: '#fca5a5' }}>{error}</div>
      )}

      {loading && !mitre ? (
        <div className="glass-panel" style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)' }}>
          Loading MITRE ATT&CK coverage...
        </div>
      ) : mitre && mitre.tactics.length > 0 ? (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '14px' }}>
          {mitre.tactics.map((tac) => (
            <div key={tac.tactic} className="glass-panel" style={{ padding: '16px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
                <strong style={{ color: '#fff', fontSize: '14px' }}>{tac.tactic}</strong>
                <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>{tac.event_count} events</span>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                {tac.techniques.map((tech) => (
                  <div
                    key={tech.attack_id}
                    style={{
                      padding: '10px',
                      borderRadius: '8px',
                      background: 'rgba(255, 255, 255, 0.03)',
                      border: '1px solid var(--border-glass-bright)',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', fontWeight: 700, color: '#93c5fd' }}>
                      <span>{tech.attack_id}</span>
                      <span>{tech.event_count}x</span>
                    </div>
                    <div style={{ fontSize: '12px', color: '#fff', marginTop: '3px' }}>{tech.attack_name}</div>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginTop: '4px' }}>
                      Simulated: {tech.simulated_events} | External: {tech.real_events}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="glass-panel" style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)' }}>
          No MITRE ATT&CK techniques recorded for the selected scope.
        </div>
      )}

      {techniqueSummary.length > 0 && (
        <div className="glass-panel" style={{ padding: '16px' }}>
          <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#fff', margin: '0 0 12px 0' }}>
            Per-Technique Operational Summary
          </h3>
          <div className="table-container">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Technique ID</th>
                  <th>Name</th>
                  <th>Tactic</th>
                  <th>Events</th>
                  <th>Success</th>
                  <th>Failed</th>
                  <th>Stalled / Timeout</th>
                  <th>Hosts Affected</th>
                </tr>
              </thead>
              <tbody>
                {techniqueSummary.map((t) => (
                  <tr key={t.attack_id}>
                    <td className="font-mono" style={{ fontWeight: 700, color: '#93c5fd' }}>{t.attack_id}</td>
                    <td>{t.attack_name}</td>
                    <td><span className="badge info">{t.tactic}</span></td>
                    <td>{t.count}</td>
                    <td style={{ color: 'var(--accent-green)', fontWeight: 700 }}>{t.success}</td>
                    <td style={{ color: t.failed > 0 ? 'var(--accent-red)' : 'var(--text-muted)', fontWeight: 700 }}>{t.failed}</td>
                    <td style={{ color: t.stalled > 0 ? 'var(--accent-amber)' : 'var(--text-muted)', fontWeight: 700 }}>{t.stalled}</td>
                    <td className="font-mono" style={{ fontSize: '11px' }}>
                      {t.hosts.length} ({t.hosts.join(', ')})
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
