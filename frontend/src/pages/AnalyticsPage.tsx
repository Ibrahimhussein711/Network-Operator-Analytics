import React, { useEffect, useState } from 'react';
import { PieChart, Activity, Zap, Shield, Layers } from 'lucide-react';
import {
  AnalyticsOverviewResponse,
  AttackTopologyResponse,
  EntitySummary,
  MitreMatrixResponse,
} from '../types';
import { api } from '../services/api';
import { TopologyGraph } from '../components/TopologyGraph';

interface AnalyticsPageProps {
  overview: AnalyticsOverviewResponse | null;
  entities: EntitySummary[];
  selectedCampaign?: string;
  selectedRun?: string;
}

const SOURCE_BADGES: Record<string, { label: string; color: string }> = {
  p4_c2: { label: 'P4', color: '#3b82f6' },
  p5_shell: { label: 'P5', color: '#a855f7' },
  p6_exfil: { label: 'P6', color: '#06b6d4' },
};

const STATUS_DOTS: Record<string, string> = {
  running: '#10b981',
  completed: '#3b82f6',
  stalled: '#f59e0b',
  timeout: '#ef4444',
  failed: '#dc2626',
  pending: '#8b5cf6',
  unknown: '#64748b',
};

export const AnalyticsPage: React.FC<AnalyticsPageProps> = ({
  overview,
  entities,
  selectedCampaign,
  selectedRun,
}) => {
  const [mitre, setMitre] = useState<MitreMatrixResponse | null>(null);
  const [topology, setTopology] = useState<AttackTopologyResponse | null>(null);
  const [loadingIntel, setLoadingIntel] = useState(false);

  useEffect(() => {
    let active = true;
    setLoadingIntel(true);
    Promise.allSettled([
      api.getMitreMatrix(selectedCampaign || undefined, selectedRun || undefined),
      api.getTopology(selectedCampaign || undefined, selectedRun || undefined),
    ])
      .then(([mitreRes, topoRes]) => {
        if (!active) return;
        if (mitreRes.status === 'fulfilled') setMitre(mitreRes.value);
        if (topoRes.status === 'fulfilled') setTopology(topoRes.value);
      })
      .finally(() => {
        if (active) setLoadingIntel(false);
      });

    return () => {
      active = false;
    };
  }, [selectedCampaign, selectedRun, overview?.total_events]);

  const totalEvents = overview?.total_events || 0;
  const sources = overview?.events_by_source || {};
  const types = overview?.events_by_type || {};

  const totalExfilBytes = entities.reduce((acc, e) => acc + (e.bytes_transferred_total || 0), 0);

  const statusCounts = entities.reduce<Record<string, number>>((acc, e) => {
    acc[e.current_status] = (acc[e.current_status] || 0) + 1;
    return acc;
  }, {});

  return (
    <div className="page-container">
      <div style={{ marginBottom: '24px' }}>
        <h2 style={{ fontSize: '20px', fontWeight: 800 }}>Operational Analytics & Attack Intelligence</h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '13px', marginTop: '4px' }}>
          MITRE ATT&CK coverage matrix, host pivot topology, telemetry distribution, and entity lifecycle metrics.
        </p>
      </div>

      {/* 1) Attack & Pivot Topology Graph */}
      <TopologyGraph topology={topology} loading={loadingIntel} />

      {/* 2) MITRE ATT&CK Coverage Matrix */}
      <div className="card" style={{ marginBottom: '24px' }}>
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '12px',
            marginBottom: '16px',
          }}
        >
          <div>
            <div style={{ fontWeight: 700, fontSize: '15px', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Shield size={18} color="#a855f7" />
              <span>MITRE ATT&CK Coverage Matrix</span>
            </div>
            <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
              Techniques grouped by tactic across P4 C2, P5 Shell, and P6 Exfiltration feeds with live entity outcomes.
            </div>
          </div>

          {mitre && (
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', fontSize: '12px' }}>
              <span
                className="font-mono"
                style={{
                  padding: '4px 10px',
                  borderRadius: '6px',
                  background: 'var(--bg-darker)',
                  border: '1px solid var(--border)',
                }}
              >
                Tactics: {mitre.unique_tactics_count}
              </span>
              <span
                className="font-mono"
                style={{
                  padding: '4px 10px',
                  borderRadius: '6px',
                  background: 'var(--bg-darker)',
                  border: '1px solid var(--border)',
                }}
              >
                Techniques: {mitre.unique_techniques_count}
              </span>
              <span
                className="font-mono"
                style={{
                  padding: '4px 10px',
                  borderRadius: '6px',
                  background: 'var(--bg-darker)',
                  border: '1px solid var(--border)',
                }}
              >
                Events: {mitre.total_events_analyzed}
              </span>
            </div>
          )}
        </div>

        {!mitre || mitre.tactics.length === 0 ? (
          <div style={{ padding: '30px', textAlign: 'center', color: 'var(--text-dim)', fontSize: '13px' }}>
            No MITRE ATT&CK techniques recorded for the selected scope yet.
          </div>
        ) : (
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(270px, 1fr))',
              gap: '16px',
            }}
          >
            {mitre.tactics.map((tacticGroup) => (
              <div
                key={tacticGroup.tactic}
                style={{
                  background: 'var(--bg-darker)',
                  border: '1px solid var(--border)',
                  borderRadius: '10px',
                  padding: '14px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '10px',
                }}
              >
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    borderBottom: '1px solid var(--border)',
                    paddingBottom: '8px',
                  }}
                >
                  <div style={{ fontWeight: 700, fontSize: '13px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <Layers size={14} color="#c084fc" />
                    <span>{tacticGroup.tactic}</span>
                  </div>
                  <span className="font-mono" style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                    {tacticGroup.technique_count} tech • {tacticGroup.event_count} ev
                  </span>
                </div>

                {tacticGroup.techniques.map((tech) => (
                  <div
                    key={`${tech.tactic}-${tech.attack_id}`}
                    style={{
                      padding: '10px',
                      borderRadius: '8px',
                      background: 'rgba(15, 23, 42, 0.75)',
                      border: '1px solid rgba(148, 163, 184, 0.16)',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                      <span
                        className="font-mono"
                        style={{
                          fontSize: '12px',
                          fontWeight: 700,
                          color: '#38bdf8',
                        }}
                      >
                        {tech.attack_id}
                      </span>
                      <div style={{ display: 'flex', gap: '4px' }}>
                        {tech.sources.map((src) => {
                          const badge = SOURCE_BADGES[src] || { label: src.toUpperCase(), color: '#64748b' };
                          return (
                            <span
                              key={src}
                              className="font-mono"
                              style={{
                                fontSize: '10px',
                                fontWeight: 700,
                                padding: '2px 6px',
                                borderRadius: '4px',
                                background: `${badge.color}22`,
                                color: badge.color,
                                border: `1px solid ${badge.color}55`,
                              }}
                            >
                              {badge.label}
                            </span>
                          );
                        })}
                      </div>
                    </div>

                    <div style={{ fontSize: '12px', fontWeight: 600, marginTop: '4px', color: '#e2e8f0' }}>
                      {tech.attack_name}
                    </div>

                    <div
                      style={{
                        display: 'flex',
                        flexWrap: 'wrap',
                        justifyContent: 'space-between',
                        gap: '6px',
                        marginTop: '8px',
                        fontSize: '11px',
                        color: 'var(--text-muted)',
                      }}
                    >
                      <span className="font-mono">
                        {tech.event_count} events • {tech.entity_count} entities
                      </span>
                      <span className="font-mono">
                        {tech.real_events > 0 && (
                          <span style={{ color: '#34d399' }}>Real: {tech.real_events}</span>
                        )}
                        {tech.real_events > 0 && tech.simulated_events > 0 && ' / '}
                        {tech.simulated_events > 0 && (
                          <span style={{ color: 'var(--text-dim)' }}>Sim: {tech.simulated_events}</span>
                        )}
                      </span>
                    </div>

                    {/* Entity Outcome Status Breakdown */}
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', marginTop: '8px' }}>
                      {Object.entries(tech.status_breakdown).map(([statusKey, count]) => (
                        <span
                          key={statusKey}
                          className="font-mono"
                          style={{
                            fontSize: '10px',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            color: '#cbd5e1',
                          }}
                        >
                          <span
                            style={{
                              width: '7px',
                              height: '7px',
                              borderRadius: '50%',
                              background: STATUS_DOTS[statusKey] || '#64748b',
                            }}
                          />
                          {statusKey}: {count}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Grid: Events by Source & Entity Lifecycles */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px', marginBottom: '24px' }}>
        {/* Events by Source Breakdown */}
        <div className="card">
          <div style={{ fontWeight: 700, fontSize: '14px', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Activity size={16} color="#3b82f6" />
            <span>Telemetry Volume by Source</span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            {[
              { key: 'p4_c2', label: 'P4 C2 Framework', color: '#3b82f6' },
              { key: 'p5_shell', label: 'P5 Interactive Shell', color: '#a855f7' },
              { key: 'p6_exfil', label: 'P6 Covert Exfiltration', color: '#06b6d4' },
              { key: 'p7_analytics', label: 'P7 Analytics Watchdogs', color: '#ef4444' },
            ].map((s) => {
              const count = sources[s.key] || 0;
              const pct = totalEvents > 0 ? Math.round((count / totalEvents) * 100) : 0;
              return (
                <div key={s.key}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', marginBottom: '6px' }}>
                    <span style={{ fontWeight: 600 }}>{s.label}</span>
                    <span className="font-mono">{count} events ({pct}%)</span>
                  </div>
                  <div style={{ height: '8px', background: 'var(--bg-darker)', borderRadius: '4px', overflow: 'hidden' }}>
                    <div style={{ width: `${pct}%`, height: '100%', background: s.color, borderRadius: '4px' }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Entity Lifecycle Status Distribution */}
        <div className="card">
          <div style={{ fontWeight: 700, fontSize: '14px', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <PieChart size={16} color="#10b981" />
            <span>Entity Lifecycle Status Distribution</span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            {[
              { key: 'running', label: 'Running / Active', color: '#10b981' },
              { key: 'completed', label: 'Completed (Clean)', color: '#3b82f6' },
              { key: 'stalled', label: 'Stalled (Grace Active)', color: '#f59e0b' },
              { key: 'timeout', label: 'Timed Out (Failed)', color: '#ef4444' },
              { key: 'failed', label: 'Failed (Explicit)', color: '#dc2626' },
            ].map((st) => {
              const count = statusCounts[st.key] || 0;
              const totalEnts = entities.length;
              const pct = totalEnts > 0 ? Math.round((count / totalEnts) * 100) : 0;
              return (
                <div key={st.key}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', marginBottom: '6px' }}>
                    <span style={{ fontWeight: 600 }}>{st.label}</span>
                    <span className="font-mono">{count} entities ({pct}%)</span>
                  </div>
                  <div style={{ height: '8px', background: 'var(--bg-darker)', borderRadius: '4px', overflow: 'hidden' }}>
                    <div style={{ width: `${pct}%`, height: '100%', background: st.color, borderRadius: '4px' }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Covert Exfiltration Volume */}
        <div className="card">
          <div style={{ fontWeight: 700, fontSize: '14px', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Zap size={16} color="#06b6d4" />
            <span>Covert Channel Throughput</span>
          </div>

          <div style={{ padding: '20px 0', textAlign: 'center' }}>
            <div style={{ fontSize: '32px', fontWeight: 800, color: '#22d3ee', fontFamily: 'JetBrains Mono, monospace' }}>
              {totalExfilBytes.toLocaleString()} B
            </div>
            <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
              Cumulative Exfiltrated Payload Bytes
            </div>
          </div>

          <div style={{ borderTop: '1px solid var(--border)', paddingTop: '14px', fontSize: '12px', color: 'var(--text-dim)' }}>
            Across all chunked covert channels (DNS Tunneling, ICMP Echo, HTTPS Steganography).
          </div>
        </div>
      </div>

      {/* Events by Type Table */}
      <div className="card">
        <div style={{ fontWeight: 700, fontSize: '14px', marginBottom: '16px' }}>
          Ingested Events Ranked by Canonical Event Type
        </div>

        <div className="table-container">
          <table>
            <thead>
              <tr>
                <th>Event Type</th>
                <th>Count</th>
                <th>Proportion</th>
              </tr>
            </thead>
            <tbody>
              {Object.keys(types).length === 0 ? (
                <tr>
                  <td colSpan={3} style={{ textAlign: 'center', color: 'var(--text-dim)', padding: '20px' }}>
                    No events recorded.
                  </td>
                </tr>
              ) : (
                Object.entries(types)
                  .sort((a, b) => b[1] - a[1])
                  .map(([t, count]) => {
                    const pct = totalEvents > 0 ? Math.round((count / totalEvents) * 100) : 0;
                    return (
                      <tr key={t}>
                        <td style={{ fontWeight: 600, fontFamily: 'JetBrains Mono, monospace' }}>{t}</td>
                        <td className="font-mono">{count}</td>
                        <td style={{ width: '40%' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                            <div style={{ flex: 1, height: '6px', background: 'var(--bg-darker)', borderRadius: '3px', overflow: 'hidden' }}>
                              <div style={{ width: `${pct}%`, height: '100%', background: '#3b82f6', borderRadius: '3px' }} />
                            </div>
                            <span style={{ fontSize: '12px', color: 'var(--text-muted)', width: '40px' }}>{pct}%</span>
                          </div>
                        </td>
                      </tr>
                    );
                  })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};