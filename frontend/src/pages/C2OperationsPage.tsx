import React, { useEffect, useState } from 'react';
import {
  Radio,
  Play,
  ShieldAlert,
  Server,
  Activity,
  Cpu,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  Database,
} from 'lucide-react';
import { api } from '../services/api';
import {
  AlertsResponse,
  AnalyticsOverviewResponse,
  C2ModeResponse,
  C2ScenarioItem,
  C2ScenarioRunResponse,
  CommonEventEnvelope,
  EntitySummary,
} from '../types';

interface C2OperationsPageProps {
  c2Mode: C2ModeResponse | null;
  campaigns: string[];
  runs: string[];
  selectedCampaign: string;
  selectedRun: string;
  onSelectCampaign: (campaign: string) => void;
  onSelectRun: (run: string) => void;
  overview: AnalyticsOverviewResponse | null;
  events: CommonEventEnvelope[];
  entities: EntitySummary[];
  alertsData: AlertsResponse | null;
  onSelectEvent: (ev: CommonEventEnvelope) => void;
  onRefresh: () => void;
}

export const C2OperationsPage: React.FC<C2OperationsPageProps> = ({
  c2Mode,
  campaigns,
  runs,
  selectedCampaign,
  selectedRun,
  onSelectCampaign,
  onSelectRun,
  overview,
  events,
  entities,
  alertsData,
  onSelectEvent,
  onRefresh,
}) => {
  const [scenarios, setScenarios] = useState<C2ScenarioItem[]>([]);
  const [loadingScenarios, setLoadingScenarios] = useState(false);
  const [runningScenarioId, setRunningScenarioId] = useState<string | null>(null);
  const [executionStatus, setExecutionStatus] = useState<C2ScenarioRunResponse | null>(null);
  const [execError, setExecError] = useState<string | null>(null);

  const [targetCampaign, setTargetCampaign] = useState<string>('');
  const [targetRun, setTargetRun] = useState<string>('run-01');
  const [seedInput, setSeedInput] = useState<string>('');

  const isSyntheticMode = c2Mode?.synthetic_mode ?? false;

  useEffect(() => {
    if (!isSyntheticMode) {
      setScenarios([]);
      return;
    }
    setLoadingScenarios(true);
    api
      .getC2Scenarios()
      .then((res) => setScenarios(res.scenarios || []))
      .catch((e) => setExecError(e?.message || 'Failed to load C2 scenarios'))
      .finally(() => setLoadingScenarios(false));
  }, [isSyntheticMode]);

  const handleRunScenario = async (scenarioId: string, path?: 'recovery' | 'timeout') => {
    try {
      setRunningScenarioId(path ? `${scenarioId}:${path}` : scenarioId);
      setExecError(null);
      const parsedSeed = seedInput.trim() ? Number(seedInput.trim()) : undefined;
      const res = await api.runC2Scenario(scenarioId, {
        campaignId: targetCampaign.trim() || selectedCampaign || undefined,
        runId: targetRun.trim() || selectedRun || 'run-01',
        seed: Number.isFinite(parsedSeed) ? parsedSeed : undefined,
        path,
      });
      setExecutionStatus(res);
      onSelectCampaign(res.campaign_id);
      onSelectRun(res.run_id);
      onRefresh();
    } catch (e: any) {
      setExecError(e?.message || 'Scenario execution failed');
    } finally {
      setRunningScenarioId(null);
    }
  };

  // Counters
  const eventsReceived = overview?.total_events ?? events.length;
  const agentsDiscovered = entities.filter((e) => e.entity_type === 'agent').length;
  const hostsDiscovered = new Set(events.map((ev) => ev.host.host_id)).size;
  const alertsGenerated =
    (alertsData?.total_active ?? 0) +
    (alertsData?.total_resolved ?? 0) +
    (alertsData?.total_historical ?? 0);

  const provSummary = overview?.provenance_summary ?? {};
  const simCount = provSummary.simulated ?? events.filter((e) => e.metadata.is_simulated).length;
  const verifiedCount = provSummary.verified_external ?? 0;
  const unverifiedCount = provSummary.unverified_external ?? 0;

  const recentEvents = [...events].reverse().slice(0, 12);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Top Banner: Mode & Provenance */}
      <div className="glass-panel" style={{ padding: '20px', display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '16px' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <Radio size={20} color={isSyntheticMode ? '#fbbf24' : '#34d399'} />
            <h2 style={{ fontSize: '18px', fontWeight: 700, color: '#fff', margin: 0 }}>
              C2 Operations Console
            </h2>
            <span
              style={{
                padding: '3px 10px',
                borderRadius: '12px',
                fontSize: '11px',
                fontWeight: 700,
                background: isSyntheticMode ? 'rgba(245, 158, 11, 0.18)' : 'rgba(16, 185, 129, 0.18)',
                color: isSyntheticMode ? '#fbbf24' : '#34d399',
                border: `1px solid ${isSyntheticMode ? 'rgba(245, 158, 11, 0.4)' : 'rgba(16, 185, 129, 0.4)'}`,
              }}
            >
              {isSyntheticMode ? 'SYNTHETIC MODE' : 'LIVE INGESTION MODE'}
            </span>
          </div>
          <p style={{ fontSize: '13px', color: 'var(--text-muted)', marginTop: '6px' }}>
            {isSyntheticMode
              ? 'Synthetic C2 telemetry enabled. Every generated event is routed through /api/v1/c2/adapter and marked is_simulated=true.'
              : `Listening for external P4 C2 telemetry on ${c2Mode?.c2_ingest_endpoint || '/api/v1/c2/ingest'}. Synthetic execution is disabled.`}
          </p>
        </div>

        {/* Provenance Summary */}
        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
          <div className="glass-capsule" style={{ fontSize: '12px' }}>
            <span style={{ color: '#fbbf24', fontWeight: 600 }}>Simulated:</span>
            <span style={{ color: '#fff', fontWeight: 700 }}>{simCount}</span>
          </div>
          <div className="glass-capsule" style={{ fontSize: '12px' }}>
            <span style={{ color: '#34d399', fontWeight: 600 }}>Verified External:</span>
            <span style={{ color: '#fff', fontWeight: 700 }}>{verifiedCount}</span>
          </div>
          <div className="glass-capsule" style={{ fontSize: '12px' }}>
            <span style={{ color: '#94a3b8', fontWeight: 600 }}>Unverified External:</span>
            <span style={{ color: '#fff', fontWeight: 700 }}>{unverifiedCount}</span>
          </div>
        </div>
      </div>

      {/* Scope Selectors + KPI Counters */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '14px' }}>
        <div className="glass-panel" style={{ padding: '16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-muted)', fontSize: '12px' }}>
            <span>Events Received</span>
            <Activity size={16} color="#a855f7" />
          </div>
          <div style={{ fontSize: '26px', fontWeight: 800, color: '#fff', marginTop: '6px' }}>{eventsReceived}</div>
        </div>
        <div className="glass-panel" style={{ padding: '16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-muted)', fontSize: '12px' }}>
            <span>Agents Discovered</span>
            <Cpu size={16} color="#3b82f6" />
          </div>
          <div style={{ fontSize: '26px', fontWeight: 800, color: '#fff', marginTop: '6px' }}>{agentsDiscovered}</div>
        </div>
        <div className="glass-panel" style={{ padding: '16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-muted)', fontSize: '12px' }}>
            <span>Hosts Discovered</span>
            <Server size={16} color="#06b6d4" />
          </div>
          <div style={{ fontSize: '26px', fontWeight: 800, color: '#fff', marginTop: '6px' }}>{hostsDiscovered}</div>
        </div>
        <div className="glass-panel" style={{ padding: '16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-muted)', fontSize: '12px' }}>
            <span>Alerts Generated</span>
            <ShieldAlert size={16} color="#f59e0b" />
          </div>
          <div style={{ fontSize: '26px', fontWeight: 800, color: '#fff', marginTop: '6px' }}>{alertsGenerated}</div>
        </div>
      </div>

      {/* Campaign & Run Filter Bar */}
      <div className="glass-panel" style={{ padding: '14px 18px', display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'center' }}>
        <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-muted)' }}>Active Scope:</span>
        <select
          value={selectedCampaign}
          onChange={(e) => onSelectCampaign(e.target.value)}
          className="glass-input"
          style={{ minWidth: '190px' }}
        >
          <option value="">All Campaigns</option>
          {campaigns.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select
          value={selectedRun}
          onChange={(e) => onSelectRun(e.target.value)}
          className="glass-input"
          style={{ minWidth: '140px' }}
        >
          <option value="">All Runs</option>
          {runs.map((r) => (
            <option key={r} value={r}>{r}</option>
          ))}
        </select>
      </div>

      {/* Mode-Specific Panel */}
      {isSyntheticMode ? (
        <div className="glass-panel" style={{ padding: '20px' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '12px', marginBottom: '16px' }}>
            <div>
              <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#fff', margin: 0 }}>
                C2 Synthetic Scenarios (5 Defensive Simulation Workflows)
              </h3>
              <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
                All scenarios emit raw C2-format payloads through the C2 adapter and normalizer with is_simulated=true.
              </p>
            </div>
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
              <input
                type="text"
                placeholder="Campaign ID (optional)"
                value={targetCampaign}
                onChange={(e) => setTargetCampaign(e.target.value)}
                className="glass-input"
                style={{ width: '160px', fontSize: '12px' }}
              />
              <input
                type="text"
                placeholder="Run ID"
                value={targetRun}
                onChange={(e) => setTargetRun(e.target.value)}
                className="glass-input"
                style={{ width: '90px', fontSize: '12px' }}
              />
              <input
                type="number"
                placeholder="Seed"
                value={seedInput}
                onChange={(e) => setSeedInput(e.target.value)}
                className="glass-input"
                style={{ width: '75px', fontSize: '12px' }}
              />
            </div>
          </div>

          {execError && (
            <div style={{ padding: '10px 14px', borderRadius: '8px', background: 'rgba(239, 68, 68, 0.15)', border: '1px solid rgba(239, 68, 68, 0.4)', color: '#fca5a5', fontSize: '12px', marginBottom: '14px', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <AlertTriangle size={15} />
              <span>{execError}</span>
            </div>
          )}

          {executionStatus && (
            <div style={{ padding: '10px 14px', borderRadius: '8px', background: 'rgba(16, 185, 129, 0.14)', border: '1px solid rgba(16, 185, 129, 0.35)', color: '#6ee7b7', fontSize: '12px', marginBottom: '14px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <CheckCircle2 size={15} />
                <span>
                  Executed <strong>{executionStatus.scenario_name}</strong>
                  {executionStatus.path ? ` (Path ${executionStatus.path === 'recovery' ? 'A: Recovery' : 'B: Permanent Timeout'})` : ''}
                  {' '}({executionStatus.campaign_id} / {executionStatus.run_id}) — Accepted: {executionStatus.accepted_count}, Deduplicated: {executionStatus.deduplicated_count}
                  {executionStatus.watchdog_events_emitted ? `, Watchdog Events: ${executionStatus.watchdog_events_emitted}` : ''}
                  {' '}[Provenance: {executionStatus.provenance}]
                </span>
              </div>
            </div>
          )}

          {loadingScenarios ? (
            <div style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
              Loading C2 scenarios...
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '12px' }}>
              {scenarios.map((sc) => {
                const isStallScenario = sc.scenario_id === 'beacon_lost_agent_stall';
                const isRunning = runningScenarioId === sc.scenario_id;
                const isRunningRec = runningScenarioId === `${sc.scenario_id}:recovery`;
                const isRunningTo = runningScenarioId === `${sc.scenario_id}:timeout`;
                return (
                  <div
                    key={sc.scenario_id}
                    style={{
                      padding: '14px',
                      borderRadius: '10px',
                      background: 'rgba(255, 255, 255, 0.03)',
                      border: '1px solid var(--border-glass-bright)',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      gap: '10px',
                    }}
                  >
                    <div>
                      <div style={{ fontSize: '14px', fontWeight: 700, color: '#fff' }}>{sc.name}</div>
                      <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px', lineHeight: 1.4 }}>
                        {sc.description}
                      </p>
                      <div style={{ fontSize: '11px', color: '#c4b5fd', marginTop: '6px' }}>
                        Expected: {sc.expected_outcome}
                      </div>
                    </div>
                    {isStallScenario ? (
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                        <button
                          onClick={() => handleRunScenario(sc.scenario_id, 'recovery')}
                          disabled={runningScenarioId !== null}
                          style={{
                            background: 'rgba(16, 185, 129, 0.25)',
                            border: '1px solid rgba(16, 185, 129, 0.5)',
                            color: '#6ee7b7',
                            borderRadius: '8px',
                            padding: '8px 10px',
                            fontSize: '11px',
                            fontWeight: 700,
                            cursor: runningScenarioId !== null ? 'not-allowed' : 'pointer',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            gap: '5px',
                          }}
                        >
                          {isRunningRec ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
                          <span>{isRunningRec ? 'Running...' : 'Path A: Recovery'}</span>
                        </button>
                        <button
                          onClick={() => handleRunScenario(sc.scenario_id, 'timeout')}
                          disabled={runningScenarioId !== null}
                          style={{
                            background: 'rgba(239, 68, 68, 0.25)',
                            border: '1px solid rgba(239, 68, 68, 0.5)',
                            color: '#fca5a5',
                            borderRadius: '8px',
                            padding: '8px 10px',
                            fontSize: '11px',
                            fontWeight: 700,
                            cursor: runningScenarioId !== null ? 'not-allowed' : 'pointer',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            gap: '5px',
                          }}
                        >
                          {isRunningTo ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
                          <span>{isRunningTo ? 'Running...' : 'Path B: Timeout'}</span>
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => handleRunScenario(sc.scenario_id)}
                        disabled={runningScenarioId !== null}
                        style={{
                          background: 'rgba(114, 9, 183, 0.45)',
                          border: '1px solid rgba(168, 85, 247, 0.5)',
                          color: '#fff',
                          borderRadius: '8px',
                          padding: '8px 12px',
                          fontSize: '12px',
                          fontWeight: 600,
                          cursor: runningScenarioId !== null ? 'not-allowed' : 'pointer',
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          gap: '6px',
                        }}
                      >
                        {isRunning ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
                        <span>{isRunning ? 'Running...' : 'Run Scenario'}</span>
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        <div className="glass-panel" style={{ padding: '24px', textAlign: 'center' }}>
          <Database size={28} color="#34d399" style={{ margin: '0 auto 10px' }} />
          <h3 style={{ fontSize: '16px', fontWeight: 700, color: '#fff', margin: 0 }}>
            Waiting for External C2 Telemetry
          </h3>
          <p style={{ fontSize: '13px', color: 'var(--text-muted)', maxWidth: '600px', margin: '8px auto 0' }}>
            P7_SYNTHETIC_MODE is disabled. Synthetic scenario execution is hidden. Send external P4 C2 payloads to{' '}
            <code>POST {c2Mode?.c2_ingest_endpoint || '/api/v1/c2/ingest'}</code>.
            {c2Mode?.trusted_sources_configured
              ? ` (${c2Mode.trusted_sources_count} trusted C2 source(s) configured)`
              : ' No trusted C2 sources configured — incoming external payloads will be classified as unverified_external unless marked simulated.'}
          </p>
        </div>
      )}

      {/* Recent Event Stream */}
      <div className="glass-panel" style={{ padding: '18px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
          <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#fff', margin: 0 }}>
            Recent C2 Event Stream
          </h3>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
            Showing latest {recentEvents.length} event(s)
          </span>
        </div>

        {recentEvents.length === 0 ? (
          <div style={{ padding: '28px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13px' }}>
            No telemetry events received yet for this scope.
            {isSyntheticMode
              ? ' Run one of the 5 C2 scenarios above to generate simulated telemetry.'
              : ' Waiting for external payloads via POST /api/v1/c2/ingest.'}
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Source</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Entity</th>
                  <th>Host</th>
                  <th>Provenance</th>
                </tr>
              </thead>
              <tbody>
                {recentEvents.map((ev) => (
                  <tr
                    key={ev.event_id}
                    onClick={() => onSelectEvent(ev)}
                    style={{ cursor: 'pointer' }}
                  >
                    <td style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                      {new Date(ev.ts).toLocaleTimeString()}
                    </td>
                    <td><code>{ev.source}</code></td>
                    <td style={{ fontWeight: 600, color: '#fff' }}>{ev.type}</td>
                    <td>{ev.status}</td>
                    <td><code>{ev.correlation.entity_id}</code></td>
                    <td>{ev.host.host_id} ({ev.host.role})</td>
                    <td>
                      <span
                        style={{
                          fontSize: '11px',
                          padding: '2px 8px',
                          borderRadius: '10px',
                          background: ev.metadata.is_simulated
                            ? 'rgba(245, 158, 11, 0.16)'
                            : ev.metadata.provenance === 'verified_external'
                            ? 'rgba(16, 185, 129, 0.16)'
                            : 'rgba(148, 163, 184, 0.16)',
                          color: ev.metadata.is_simulated
                            ? '#fbbf24'
                            : ev.metadata.provenance === 'verified_external'
                            ? '#34d399'
                            : '#cbd5e1',
                        }}
                      >
                        {ev.metadata.provenance || (ev.metadata.is_simulated ? 'simulated' : 'unverified_external')}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
