import React, { useEffect, useState } from 'react';
import { Network } from 'lucide-react';
import { api } from '../services/api';
import { AttackTopologyResponse } from '../types';
import { TopologyGraph } from '../components/TopologyGraph';

interface TopologyPageProps {
  selectedCampaign?: string;
  selectedRun?: string;
}

export const TopologyPage: React.FC<TopologyPageProps> = ({
  selectedCampaign,
  selectedRun,
}) => {
  const [topology, setTopology] = useState<AttackTopologyResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    api
      .getTopology(selectedCampaign || undefined, selectedRun || undefined)
      .then((res) => {
        if (active) setTopology(res);
      })
      .catch((e) => {
        if (active) setError(e?.message || 'Failed to load topology');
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
          <Network size={20} color="#a855f7" />
          <div>
            <h2 style={{ fontSize: '18px', fontWeight: 700, color: '#fff', margin: 0 }}>
              Attack & C2 Correlation Topology
            </h2>
            <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
              Entities, target/pivot hosts, and C2/exfiltration destinations for the active scope.
            </p>
          </div>
        </div>
        {topology && (
          <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', fontSize: '12px' }}>
            <span className="glass-capsule">Hosts: <strong>{topology.summary.total_hosts}</strong></span>
            <span className="glass-capsule">Pivots: <strong>{topology.summary.pivot_hosts.length}</strong></span>
            <span className="glass-capsule">Entities: <strong>{topology.summary.total_entities}</strong></span>
            <span className="glass-capsule">Simulated: <strong>{topology.summary.simulated_events}</strong></span>
          </div>
        )}
      </div>

      {error && (
        <div className="glass-panel" style={{ padding: '16px', color: '#fca5a5' }}>{error}</div>
      )}

      {loading && !topology ? (
        <div className="glass-panel" style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)' }}>
          Loading topology graph...
        </div>
      ) : topology && topology.nodes.length > 0 ? (
        <div className="glass-panel" style={{ padding: '18px' }}>
          <TopologyGraph topology={topology} />
        </div>
      ) : (
        <div className="glass-panel" style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)' }}>
          No topology nodes available for the selected scope.
        </div>
      )}
    </div>
  );
};
