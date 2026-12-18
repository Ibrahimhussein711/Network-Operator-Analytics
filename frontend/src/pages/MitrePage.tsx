import React, { useEffect, useState } from 'react';
import { Shield } from 'lucide-react';
import { api } from '../services/api';
import { MitreMatrixResponse } from '../types';

interface MitrePageProps {
  selectedCampaign?: string;
  selectedRun?: string;
}

export const MitrePage: React.FC<MitrePageProps> = ({
  selectedCampaign,
  selectedRun,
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
    </div>
  );
};
