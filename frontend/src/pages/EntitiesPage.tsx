import React, { useMemo, useState } from 'react';
import { Boxes, Filter, Search, ArrowUpRight, Server, X } from 'lucide-react';
import { CommonEventEnvelope, EntitySummary } from '../types';

interface EntitiesPageProps {
  entities: EntitySummary[];
  events?: CommonEventEnvelope[];
}

interface HostSummaryItem {
  host_id: string;
  ip: string;
  role: string;
  first_seen: string;
  last_seen: string;
  agents: string[];
  techniques: string[];
  tasks_completed: number;
  tasks_failed: number;
  bytes_exfiltrated: number;
  status: string;
  entities: EntitySummary[];
}

export const EntitiesPage: React.FC<EntitiesPageProps> = ({ entities, events = [] }) => {
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedHost, setSelectedHost] = useState<HostSummaryItem | null>(null);

  const hostSummaries = useMemo<HostSummaryItem[]>(() => {
    const byHost = new Map<
      string,
      {
        host_id: string;
        ip: string;
        roles: Set<string>;
        first_seen: string;
        last_seen: string;
        agents: Set<string>;
        techniques: Set<string>;
        entityIds: Set<string>;
        bytes_exfiltrated: number;
      }
    >();

    for (const ev of events) {
      const hid = ev.host?.host_id;
      if (!hid) continue;
      let rec = byHost.get(hid);
      if (!rec) {
        rec = {
          host_id: hid,
          ip: ev.host.ip || '—',
          roles: new Set<string>(),
          first_seen: ev.ts,
          last_seen: ev.ts,
          agents: new Set<string>(),
          techniques: new Set<string>(),
          entityIds: new Set<string>(),
          bytes_exfiltrated: 0,
        };
        byHost.set(hid, rec);
      }
      if (ev.host.ip && rec.ip === '—') rec.ip = ev.host.ip;
      if (ev.host.role) rec.roles.add(ev.host.role);
      if (ev.ts < rec.first_seen) rec.first_seen = ev.ts;
      if (ev.ts > rec.last_seen) rec.last_seen = ev.ts;
      if (ev.correlation.entity_type === 'agent') rec.agents.add(ev.correlation.entity_id);
      if (ev.correlation.parent_id) rec.agents.add(ev.correlation.parent_id);
      rec.entityIds.add(ev.correlation.entity_id);
      if (ev.technique?.attack_id) rec.techniques.add(ev.technique.attack_id);
      if (ev.bytes_transferred_delta) rec.bytes_exfiltrated += ev.bytes_transferred_delta;
    }

    const entityMap = new Map(entities.map((e) => [e.entity_id, e]));
    return Array.from(byHost.values()).map((rec) => {
      const hostEntities = entities.filter(
        (e) => rec.entityIds.has(e.entity_id) || (e.parent_id ? rec.agents.has(e.parent_id) : false)
      );
      const uniqueHostEntities = Array.from(new Map(hostEntities.map((e) => [e.entity_id, e])).values());
      const tasks = uniqueHostEntities.filter((e) => e.entity_type === 'task');
      const tasks_completed = tasks.filter((t) => t.current_status === 'completed').length;
      const tasks_failed = tasks.filter((t) => ['failed', 'timeout'].includes(t.current_status)).length;
      const agentStates = Array.from(rec.agents).map((aid) => entityMap.get(aid)).filter(Boolean) as EntitySummary[];

      let status = 'completed';
      if (agentStates.some((a) => a.current_status === 'timeout') || uniqueHostEntities.some((e) => e.current_status === 'timeout')) {
        status = 'timeout';
      } else if (agentStates.some((a) => a.current_status === 'stalled' || a.is_stalled) || uniqueHostEntities.some((e) => e.is_stalled)) {
        status = 'stalled';
      } else if (tasks_failed > 0 || agentStates.some((a) => a.current_status === 'failed')) {
        status = 'failed';
      } else if (agentStates.some((a) => a.current_status === 'running')) {
        status = 'running';
      }

      const role = rec.roles.has('pivot') ? 'pivot' : Array.from(rec.roles)[0] || 'target';
      return {
        host_id: rec.host_id,
        ip: rec.ip,
        role,
        first_seen: rec.first_seen,
        last_seen: rec.last_seen,
        agents: Array.from(rec.agents),
        techniques: Array.from(rec.techniques),
        tasks_completed,
        tasks_failed,
        bytes_exfiltrated: rec.bytes_exfiltrated,
        status,
        entities: uniqueHostEntities,
      };
    });
  }, [events, entities]);

  const formatEntityLabel = (e: EntitySummary): string => {
    if (e.current_status === 'running') return 'ACTIVE';
    if (e.current_status === 'stalled') return 'STALLED';
    if (e.current_status === 'timeout') return 'TIMED_OUT';
    if (e.current_status === 'failed') return 'FAILED';
    if (e.current_status === 'completed') {
      if (e.entity_type === 'agent') return 'STOPPED / SUCCESS';
      if (e.entity_type === 'session') return 'CLOSED';
      return 'COMPLETED';
    }
    return e.current_status.toUpperCase();
  };

  const filteredEntities = entities.filter((e) => {
    if (typeFilter !== 'ALL' && e.entity_type !== typeFilter) return false;
    if (statusFilter !== 'ALL' && e.current_status !== statusFilter) return false;
    if (searchTerm) {
      const q = searchTerm.toLowerCase();
      if (!e.entity_id.toLowerCase().includes(q) && !(e.parent_id || '').toLowerCase().includes(q)) {
        return false;
      }
    }
    return true;
  });

  return (
    <div className="page-container">
      <div style={{ marginBottom: '20px' }}>
        <h2 style={{ fontSize: '20px', fontWeight: 800 }}>Agents & Hosts</h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '13px', marginTop: '4px' }}>
          Host inventory, pivot roles, and lifecycle state tracking across Agents, Tasks, Interactive Shells, and Exfiltration Transfers.
        </p>
      </div>

      {/* Host Summary Table */}
      <div className="glass-panel" style={{ padding: '16px', marginBottom: '20px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Server size={16} color="var(--accent-blue)" />
            <h3 style={{ fontSize: '15px', fontWeight: 700, margin: 0 }}>Host Summary ({hostSummaries.length})</h3>
          </div>
          <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Click a host row to open details</span>
        </div>
        {hostSummaries.length === 0 ? (
          <div style={{ padding: '20px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13px' }}>
            No hosts observed yet in this scope.
          </div>
        ) : (
          <div className="table-container">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Host ID</th>
                  <th>IP</th>
                  <th>Role</th>
                  <th>Agents</th>
                  <th>Techniques</th>
                  <th>Tasks (Done / Failed)</th>
                  <th>Bytes Exfiltrated</th>
                  <th>First / Last Seen</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {hostSummaries.map((h) => (
                  <tr
                    key={h.host_id}
                    onClick={() => setSelectedHost(h)}
                    style={{ cursor: 'pointer' }}
                    title="Inspect host details"
                  >
                    <td className="font-mono" style={{ fontWeight: 700, color: '#fff' }}>{h.host_id}</td>
                    <td className="font-mono" style={{ fontSize: '12px' }}>{h.ip}</td>
                    <td>
                      <span className={`badge ${h.role === 'pivot' ? 'warning' : 'info'}`}>{h.role}</span>
                    </td>
                    <td>{h.agents.length}</td>
                    <td className="font-mono" style={{ fontSize: '11px' }}>{h.techniques.join(', ') || '—'}</td>
                    <td>
                      <span style={{ color: 'var(--accent-green)', fontWeight: 700 }}>{h.tasks_completed}</span>
                      {' / '}
                      <span style={{ color: h.tasks_failed > 0 ? 'var(--accent-red)' : 'var(--text-muted)', fontWeight: 700 }}>{h.tasks_failed}</span>
                    </td>
                    <td className="font-mono" style={{ fontSize: '12px' }}>{h.bytes_exfiltrated.toLocaleString()} B</td>
                    <td className="font-mono" style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                      {new Date(h.first_seen).toLocaleTimeString()} – {new Date(h.last_seen).toLocaleTimeString()}
                    </td>
                    <td>
                      <span className={`badge badge-status-${h.status}`}>{h.status.toUpperCase()}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Toolbar */}
      <div
        style={{
          background: 'var(--bg-card)',
          border: '1px solid var(--border)',
          borderRadius: '8px',
          padding: '14px 18px',
          display: 'flex',
          alignItems: 'center',
          gap: '16px',
          marginBottom: '20px',
          flexWrap: 'wrap',
        }}
      >
        <div style={{ position: 'relative', flex: 1, minWidth: '220px' }}>
          <Search size={15} style={{ position: 'absolute', left: '10px', top: '10px', color: 'var(--text-dim)' }} />
          <input
            type="text"
            placeholder="Search entity ID or parent ID..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            style={{
              width: '100%',
              background: 'var(--bg-darker)',
              border: '1px solid var(--border)',
              borderRadius: '6px',
              padding: '8px 12px 8px 34px',
              color: 'var(--text-main)',
              fontSize: '13px',
              outline: 'none',
            }}
          />
        </div>

        {/* Type Filter */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span style={{ fontSize: '12px', color: 'var(--text-dim)', fontWeight: 600 }}>TYPE:</span>
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            style={{
              background: 'var(--bg-darker)',
              color: 'var(--text-main)',
              border: '1px solid var(--border)',
              borderRadius: '6px',
              padding: '6px 10px',
              fontSize: '13px',
              outline: 'none',
            }}
          >
            <option value="ALL">ALL TYPES</option>
            <option value="agent">Agents</option>
            <option value="task">Tasks</option>
            <option value="session">Sessions</option>
            <option value="transfer">Transfers</option>
          </select>
        </div>

        {/* Status Filter */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span style={{ fontSize: '12px', color: 'var(--text-dim)', fontWeight: 600 }}>STATUS:</span>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            style={{
              background: 'var(--bg-darker)',
              color: 'var(--text-main)',
              border: '1px solid var(--border)',
              borderRadius: '6px',
              padding: '6px 10px',
              fontSize: '13px',
              outline: 'none',
            }}
          >
            <option value="ALL">ALL STATUSES</option>
            <option value="running">running</option>
            <option value="stalled">stalled</option>
            <option value="timeout">timeout</option>
            <option value="completed">completed</option>
            <option value="failed">failed</option>
          </select>
        </div>

        <div style={{ fontSize: '13px', color: 'var(--text-dim)', marginLeft: 'auto' }}>
          {filteredEntities.length} tracked entities
        </div>
      </div>

      {/* Entities Table */}
      <div className="table-container">
        <table>
          <thead>
            <tr>
              <th>Entity ID</th>
              <th>Type</th>
              <th>Parent ID</th>
              <th>Campaign / Run</th>
              <th>Status</th>
              <th>Timeout Threshold</th>
              <th>Exfil Volume</th>
              <th>Event Count</th>
              <th>Last Seen</th>
            </tr>
          </thead>
          <tbody>
            {filteredEntities.length === 0 ? (
              <tr>
                <td colSpan={9} style={{ textAlign: 'center', color: 'var(--text-dim)', padding: '40px' }}>
                  No entities found matching filters.
                </td>
              </tr>
            ) : (
              filteredEntities.map((e) => (
                <tr key={e.entity_id}>
                  <td className="font-mono" style={{ fontWeight: 700 }}>
                    {e.entity_id}
                  </td>
                  <td>
                    <span className="badge" style={{ background: 'var(--bg-darker)' }}>
                      {e.entity_type}
                    </span>
                  </td>
                  <td className="font-mono" style={{ fontSize: '12px', color: 'var(--text-dim)' }}>
                    {e.parent_id || '—'}
                  </td>
                  <td className="font-mono" style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                    {e.campaign_id} / {e.run_id}
                  </td>
                  <td>
                    <span className={`badge badge-status-${e.current_status}`}>{formatEntityLabel(e)}</span>
                  </td>
                  <td style={{ fontSize: '12px' }}>
                    {e.timeout_sec !== null ? `${e.timeout_sec}s` : '—'}
                  </td>
                  <td className="font-mono" style={{ fontSize: '12px' }}>
                    {e.bytes_transferred_total > 0 ? `${e.bytes_transferred_total.toLocaleString()} B` : '0 B'}
                  </td>
                  <td>{e.event_count}</td>
                  <td className="font-mono" style={{ fontSize: '12px', color: 'var(--text-dim)' }}>
                    {new Date(e.last_seen_ts).toLocaleTimeString()}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Host Detail Drawer */}
      {selectedHost && (
        <div
          role="dialog"
          aria-label={`Host details for ${selectedHost.host_id}`}
          style={{
            position: 'fixed',
            top: 0,
            right: 0,
            bottom: 0,
            width: 'min(440px, 95vw)',
            background: 'rgba(11, 16, 30, 0.97)',
            borderLeft: '1px solid var(--border-glass-bright)',
            boxShadow: '-12px 0 32px rgba(0,0,0,0.6)',
            zIndex: 1000,
            padding: '22px',
            overflowY: 'auto',
            display: 'flex',
            flexDirection: 'column',
            gap: '16px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Host Detail Drawer</div>
              <h3 className="font-mono" style={{ margin: '2px 0 0', fontSize: '18px', color: '#fff' }}>{selectedHost.host_id}</h3>
            </div>
            <button
              onClick={() => setSelectedHost(null)}
              className="btn btn-outline"
              aria-label="Close host detail drawer"
              style={{ padding: '6px 10px' }}
            >
              <X size={16} />
            </button>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px', fontSize: '12px' }}>
            <div className="glass-panel" style={{ padding: '10px' }}>
              <div style={{ color: 'var(--text-muted)', fontSize: '11px' }}>IP / Role</div>
              <div className="font-mono" style={{ fontWeight: 700, marginTop: '4px' }}>{selectedHost.ip} ({selectedHost.role})</div>
            </div>
            <div className="glass-panel" style={{ padding: '10px' }}>
              <div style={{ color: 'var(--text-muted)', fontSize: '11px' }}>Status</div>
              <div style={{ marginTop: '4px' }}>
                <span className={`badge badge-status-${selectedHost.status}`}>{selectedHost.status.toUpperCase()}</span>
              </div>
            </div>
            <div className="glass-panel" style={{ padding: '10px' }}>
              <div style={{ color: 'var(--text-muted)', fontSize: '11px' }}>Tasks (Done / Failed)</div>
              <div style={{ fontWeight: 700, marginTop: '4px' }}>{selectedHost.tasks_completed} / {selectedHost.tasks_failed}</div>
            </div>
            <div className="glass-panel" style={{ padding: '10px' }}>
              <div style={{ color: 'var(--text-muted)', fontSize: '11px' }}>Bytes Exfiltrated</div>
              <div className="font-mono" style={{ fontWeight: 700, marginTop: '4px' }}>{selectedHost.bytes_exfiltrated.toLocaleString()} B</div>
            </div>
          </div>

          <div style={{ fontSize: '12px' }}>
            <div style={{ color: 'var(--text-muted)', fontWeight: 700, marginBottom: '6px' }}>
              Agents ({selectedHost.agents.length})
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {selectedHost.agents.map((aid) => (
                <span key={aid} className="glass-capsule font-mono">{aid}</span>
              ))}
            </div>
          </div>

          <div style={{ fontSize: '12px' }}>
            <div style={{ color: 'var(--text-muted)', fontWeight: 700, marginBottom: '6px' }}>
              Techniques Observed ({selectedHost.techniques.length})
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {selectedHost.techniques.length > 0 ? selectedHost.techniques.map((t) => (
                <span key={t} className="badge info font-mono">{t}</span>
              )) : <span style={{ color: 'var(--text-muted)' }}>None</span>}
            </div>
          </div>

          <div style={{ fontSize: '12px' }}>
            <div style={{ color: 'var(--text-muted)', fontWeight: 700, marginBottom: '6px' }}>
              Tracked Entities on Host ({selectedHost.entities.length})
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              {selectedHost.entities.map((ent) => (
                <div key={ent.entity_id} style={{ padding: '8px 10px', borderRadius: '6px', background: 'rgba(255,255,255,0.03)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <div className="font-mono" style={{ fontWeight: 700 }}>{ent.entity_id}</div>
                    <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>{ent.entity_type} · {ent.event_count} events</div>
                  </div>
                  <span className={`badge badge-status-${ent.current_status}`}>{ent.current_status}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
