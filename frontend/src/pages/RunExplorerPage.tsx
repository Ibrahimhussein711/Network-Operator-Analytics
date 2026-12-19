import React, { useEffect, useState } from 'react';
import { History, Search, Eye } from 'lucide-react';
import { api } from '../services/api';
import { RunDetailResponse, RunSummaryItem } from '../types';

interface RunExplorerPageProps {
  campaigns: string[];
  selectedCampaign: string;
  liveEventCount?: number;
  onSelectRunScope: (campaignId: string, runId: string) => void;
}

const SWIMLANE_COLORS: Record<string, string> = {
  running: '#10b981',
  completed: '#3b82f6',
  failed: '#ef4444',
  stalled: '#f59e0b',
  timeout: '#dc2626',
  pending: '#8b5cf6',
};

export const RunExplorerPage: React.FC<RunExplorerPageProps> = ({
  campaigns,
  selectedCampaign,
  liveEventCount = 0,
  onSelectRunScope,
}) => {
  const [runs, setRuns] = useState<RunSummaryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [campaignFilter, setCampaignFilter] = useState(selectedCampaign || '');
  const [scenarioFilter, setScenarioFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [search, setSearch] = useState('');

  const [selectedDetail, setSelectedDetail] = useState<RunDetailResponse | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [hoveredLaneId, setHoveredLaneId] = useState<string | null>(null);

  const loadRuns = async () => {
    try {
      setLoading(true);
      const list = await api.listRuns({
        campaignId: campaignFilter || undefined,
        scenarioId: scenarioFilter || undefined,
        status: statusFilter || undefined,
        search: search.trim() || undefined,
      });
      setRuns(list);
    } catch (e) {
      console.error('Failed to load runs:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRuns();
  }, [campaignFilter, scenarioFilter, statusFilter, search, liveEventCount]);

  useEffect(() => {
    if (!selectedDetail) return;
    api
      .getRunDetail(selectedDetail.run.run_id, selectedDetail.run.campaign_id)
      .then((detail) => setSelectedDetail(detail))
      .catch(() => {});
  }, [liveEventCount]);

  const inspectRun = async (r: RunSummaryItem) => {
    try {
      setLoadingDetail(true);
      const detail = await api.getRunDetail(r.run_id, r.campaign_id);
      setSelectedDetail(detail);
      onSelectRunScope(r.campaign_id, r.run_id);
    } catch (e) {
      console.error('Failed to load run detail:', e);
    } finally {
      setLoadingDetail(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      <div className="glass-panel" style={{ padding: '18px', display: 'flex', alignItems: 'center', gap: '10px' }}>
        <History size={20} color="#3b82f6" />
        <div>
          <h2 style={{ fontSize: '18px', fontWeight: 700, color: '#fff', margin: 0 }}>Run Explorer</h2>
          <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
            Browse historical executions, inspect configuration snapshots, event timelines, and final outcomes.
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="glass-panel" style={{ padding: '14px', display: 'flex', flexWrap: 'wrap', gap: '10px', alignItems: 'center' }}>
        <div style={{ position: 'relative', flex: '1 1 200px' }}>
          <Search size={14} style={{ position: 'absolute', left: '10px', top: '10px', color: 'var(--text-dim)' }} />
          <input
            type="text"
            placeholder="Search by Run ID or name..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="glass-input"
            style={{ width: '100%', paddingLeft: '30px' }}
          />
        </div>
        <select value={campaignFilter} onChange={(e) => setCampaignFilter(e.target.value)} className="glass-input">
          <option value="">All Campaigns</option>
          {campaigns.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select value={scenarioFilter} onChange={(e) => setScenarioFilter(e.target.value)} className="glass-input">
          <option value="">All Profiles</option>
          <option value="clean">Clean Operations (run-01)</option>
          <option value="hostile">Hostile Operations (run-02)</option>
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="glass-input">
          <option value="">All Statuses</option>
          <option value="COMPLETED">COMPLETED</option>
          <option value="RUNNING">RUNNING</option>
          <option value="FAILED">FAILED</option>
          <option value="CREATED">CREATED</option>
        </select>
      </div>

      {/* Runs Table */}
      <div className="glass-panel" style={{ padding: '16px', overflowX: 'auto' }}>
        {loading && runs.length === 0 ? (
          <div style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>Loading runs...</div>
        ) : runs.length === 0 ? (
          <div style={{ padding: '28px', textAlign: 'center', color: 'var(--text-muted)' }}>
            No Runs match the current filters. Execute a scenario in C2 Operations to create a unique Run.
          </div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Run ID</th>
                <th>Name</th>
                <th>Campaign</th>
                <th>Scenario</th>
                <th>Status</th>
                <th>Outcome</th>
                <th>Events</th>
                <th>Agents</th>
                <th>Started</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={`${r.campaign_id}:${r.run_id}`}>
                  <td className="font-mono" style={{ fontWeight: 700, color: '#fff' }}>{r.run_id}</td>
                  <td>{r.run_name || '—'}</td>
                  <td className="font-mono" style={{ fontSize: '12px' }}>{r.campaign_id}</td>
                  <td style={{ fontSize: '12px' }}>{r.scenario_name || r.scenario_id || 'External / Legacy'}</td>
                  <td>{r.status}</td>
                  <td style={{ fontWeight: 700, color: r.final_outcome?.includes('SUCCESS') ? '#34d399' : r.final_outcome?.includes('TIMEOUT') ? '#fca5a5' : '#cbd5e1' }}>
                    {r.final_outcome || '—'}
                  </td>
                  <td>{r.event_count}</td>
                  <td>{r.agent_count}</td>
                  <td style={{ fontSize: '11px', color: 'var(--text-muted)' }}>{new Date(r.started_at).toLocaleString()}</td>
                  <td>
                    <button
                      onClick={() => inspectRun(r)}
                      className="glass-capsule"
                      style={{ cursor: 'pointer', fontSize: '11px' }}
                    >
                      <Eye size={12} /> Inspect
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Selected Run Inspector */}
      {loadingDetail && (
        <div className="glass-panel" style={{ padding: '20px', textAlign: 'center', color: 'var(--text-muted)' }}>
          Loading Run details...
        </div>
      )}
      {selectedDetail && !loadingDetail && (
        <div className="glass-panel" style={{ padding: '20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
            <div>
              <h3 style={{ margin: 0, fontSize: '16px', color: '#fff' }}>
                Run Detail: <span className="font-mono">{selectedDetail.run.run_id}</span>
              </h3>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
                Campaign: <code>{selectedDetail.run.campaign_id}</code> | Outcome: <strong>{selectedDetail.run.final_outcome || selectedDetail.run.status}</strong>
              </div>
            </div>
            <div style={{ fontSize: '11px', color: 'var(--text-dim)' }}>
              Config: <code>{JSON.stringify(selectedDetail.run.config_snapshot)}</code>
            </div>
          </div>

          {/* Entity Swimlane Timeline */}
          {selectedDetail.entities.length > 0 && (() => {
            const ents = selectedDetail.entities;
            const minMs = Math.min(...ents.map((e) => new Date(e.first_seen_ts).getTime()));
            const maxMs = Math.max(minMs + 1000, ...ents.map((e) => new Date(e.last_seen_ts).getTime()));
            const spanMs = Math.max(1000, maxMs - minMs);

            const agents = ents.filter((e) => e.entity_type === 'agent');
            const agentIds = new Set(agents.map((a) => a.entity_id));
            const grouped: Array<{ entity: (typeof ents)[number]; isChild: boolean }> = [];
            agents.forEach((ag) => {
              grouped.push({ entity: ag, isChild: false });
              ents
                .filter((c) => c.entity_type !== 'agent' && c.parent_id === ag.entity_id)
                .sort((a, b) => new Date(a.first_seen_ts).getTime() - new Date(b.first_seen_ts).getTime())
                .forEach((child) => grouped.push({ entity: child, isChild: true }));
            });
            ents
              .filter((e) => e.entity_type !== 'agent' && (!e.parent_id || !agentIds.has(e.parent_id)))
              .forEach((orphan) => grouped.push({ entity: orphan, isChild: false }));

            const hoveredEnt = hoveredLaneId ? ents.find((e) => e.entity_id === hoveredLaneId) : null;

            return (
              <div style={{ padding: '14px', borderRadius: '10px', background: 'rgba(255,255,255,0.02)', border: '1px solid var(--border-glass-bright)', position: 'relative' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '10px' }}>
                  <div style={{ fontSize: '12px', fontWeight: 700, color: '#fff' }}>
                    Entity Swimlane Timeline ({ents.length} entities · {(spanMs / 1000).toFixed(1)}s span)
                  </div>
                  <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', fontSize: '11px' }}>
                    {(['running', 'completed', 'failed', 'stalled', 'timeout'] as const).map((st) => (
                      <span key={st} style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', color: 'var(--text-muted)' }}>
                        <span style={{ width: '8px', height: '8px', borderRadius: '2px', background: SWIMLANE_COLORS[st] }} />
                        {st}
                      </span>
                    ))}
                  </div>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                  {grouped.map(({ entity: e, isChild }) => {
                    const startPct = ((new Date(e.first_seen_ts).getTime() - minMs) / spanMs) * 100;
                    const endPct = ((new Date(e.last_seen_ts).getTime() - minMs) / spanMs) * 100;
                    const widthPct = Math.max(2.5, endPct - startPct);
                    const color = SWIMLANE_COLORS[e.current_status] || '#64748b';
                    return (
                      <div
                        key={e.entity_id}
                        onMouseEnter={() => setHoveredLaneId(e.entity_id)}
                        onMouseLeave={() => setHoveredLaneId(null)}
                        style={{ display: 'grid', gridTemplateColumns: 'minmax(160px, 220px) 1fr 80px', alignItems: 'center', gap: '10px', fontSize: '11px' }}
                      >
                        <div style={{ paddingLeft: isChild ? '16px' : '0px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: isChild ? 'var(--text-muted)' : '#fff', fontWeight: isChild ? 400 : 700 }} className="font-mono">
                          {isChild ? '↳ ' : ''}{e.entity_id}
                        </div>
                        <div style={{ position: 'relative', height: '14px', borderRadius: '4px', background: 'rgba(255,255,255,0.04)' }}>
                          <div
                            style={{
                              position: 'absolute',
                              left: `${Math.min(97.5, startPct)}%`,
                              width: `${Math.min(100 - Math.min(97.5, startPct), widthPct)}%`,
                              top: '2px',
                              bottom: '2px',
                              borderRadius: '3px',
                              background: color,
                            }}
                          />
                        </div>
                        <span style={{ color, fontWeight: 700, textTransform: 'uppercase', textAlign: 'right' }}>{e.current_status}</span>
                      </div>
                    );
                  })}
                </div>
                {hoveredEnt && (
                  <div style={{ marginTop: '10px', padding: '8px 12px', borderRadius: '8px', background: 'rgba(15,23,42,0.9)', border: '1px solid var(--border-glass-bright)', fontSize: '11px', color: 'var(--text-muted)' }}>
                    <strong style={{ color: '#fff' }}>{hoveredEnt.entity_id}</strong> ({hoveredEnt.entity_type}) · Status: <strong>{hoveredEnt.current_status.toUpperCase()}</strong> · Start: {new Date(hoveredEnt.first_seen_ts).toLocaleTimeString()} · End: {new Date(hoveredEnt.last_seen_ts).toLocaleTimeString()} · Events: {hoveredEnt.event_count} · Bytes: {hoveredEnt.bytes_transferred_total}
                  </div>
                )}
              </div>
            );
          })()}

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '12px' }}>
            <div>
              <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--text-muted)', marginBottom: '6px' }}>
                Entities ({selectedDetail.entities.length})
              </div>
              {selectedDetail.entities.map((e) => (
                <div key={e.entity_id} style={{ fontSize: '12px', padding: '6px 10px', borderRadius: '6px', background: 'rgba(255,255,255,0.03)', marginBottom: '4px' }}>
                  <code>{e.entity_id}</code> ({e.entity_type}) — <strong>{e.current_status.toUpperCase()}</strong>
                </div>
              ))}
            </div>
            <div>
              <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--text-muted)', marginBottom: '6px' }}>
                Event Timeline ({selectedDetail.events.length})
              </div>
              {selectedDetail.events.map((ev) => (
                <div key={ev.event_id} style={{ fontSize: '12px', padding: '6px 10px', borderRadius: '6px', background: 'rgba(255,255,255,0.03)', marginBottom: '4px' }}>
                  <span style={{ color: 'var(--text-dim)' }}>{new Date(ev.ts).toLocaleTimeString()}</span>{' '}
                  <strong>{ev.type}</strong> → <code>{ev.correlation.entity_id}</code> ({ev.status})
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
