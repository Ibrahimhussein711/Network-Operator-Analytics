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
  ShieldCheck,
  Skull,
  Trash2,
} from 'lucide-react';
import { api } from '../services/api';
import {
  AlertsResponse,
  AnalyticsOverviewResponse,
  C2ModeResponse,
  C2ScenarioRunResponse,
  CommonEventEnvelope,
  EntitySummary,
  RunDetailResponse,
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
  const [runningProfile, setRunningProfile] = useState<'clean' | 'hostile' | null>(null);
  const [showResetConfirm, setShowResetConfirm] = useState(false);
  const [resetting, setResetting] = useState(false);

  const handleResetDemo = async () => {
    try {
      setResetting(true);
      setExecError(null);
      await api.resetDemoData();
      setExecutionStatus(null);
      setRun1Detail(null);
      setRun2Detail(null);
      onSelectCampaign('');
      onSelectRun('');
      setShowResetConfirm(false);
      onRefresh();
    } catch (e: any) {
      setExecError(e?.message || 'Failed to reset demo data');
    } finally {
      setResetting(false);
    }
  };
  const [executionStatus, setExecutionStatus] = useState<C2ScenarioRunResponse | null>(null);
  const [execError, setExecError] = useState<string | null>(null);

  const [demoCampaign, setDemoCampaign] = useState<string>(selectedCampaign || 'c2-demo-campaign');
  const [newCampaignName, setNewCampaignName] = useState<string>('');
  const [seedInput, setSeedInput] = useState<string>('42');

  const [run1Detail, setRun1Detail] = useState<RunDetailResponse | null>(null);
  const [run2Detail, setRun2Detail] = useState<RunDetailResponse | null>(null);

  const isSyntheticMode = c2Mode?.synthetic_mode ?? false;

  useEffect(() => {
    if (selectedCampaign) {
      setDemoCampaign(selectedCampaign);
    }
  }, [selectedCampaign]);

  const loadTwoRunSummaries = async (campId: string) => {
    if (!campId) {
      setRun1Detail(null);
      setRun2Detail(null);
      return;
    }
    const [r1, r2] = await Promise.allSettled([
      api.getRunDetail('run-01', campId),
      api.getRunDetail('run-02', campId),
    ]);
    setRun1Detail(r1.status === 'fulfilled' ? r1.value : null);
    setRun2Detail(r2.status === 'fulfilled' ? r2.value : null);
  };

  useEffect(() => {
    loadTwoRunSummaries(demoCampaign);
  }, [demoCampaign, events.length]);

  const handleStartRun = async (profile: 'clean' | 'hostile') => {
    const runId = profile === 'clean' ? 'run-01' : 'run-02';
    try {
      setRunningProfile(profile);
      setExecError(null);

      let campId = demoCampaign.trim();
      if (!campId && newCampaignName.trim()) {
        const created = await api.createCampaign({ name: newCampaignName.trim() });
        campId = created.campaign_id;
        setNewCampaignName('');
      }
      if (!campId) {
        campId = 'c2-demo-campaign';
      }

      const parsedSeed = seedInput.trim() ? Number(seedInput.trim()) : 42;
      const res = await api.runC2Scenario(profile, {
        campaignId: campId,
        runId,
        seed: Number.isFinite(parsedSeed) ? parsedSeed : 42,
        speed: 0.03,
      });

      setExecutionStatus(res);
      setDemoCampaign(res.campaign_id);
      onSelectCampaign(res.campaign_id);
      onSelectRun(res.run_id);
      await loadTwoRunSummaries(res.campaign_id);
      onRefresh();
    } catch (e: any) {
      setExecError(e?.message || `Failed to execute ${profile} (${runId})`);
    } finally {
      setRunningProfile(null);
    }
  };

  // Compute live metrics for Card 1 (run-01) and Card 2 (run-02) from actual persisted backend details
  const r1Entities = run1Detail?.entities ?? [];
  const r1Events = run1Detail?.events ?? [];
  const r1ActiveAgents = r1Entities.filter((e) => e.entity_type === 'agent' && e.current_status === 'running').length;
  const r1StoppedAgents = r1Entities.filter((e) => e.entity_type === 'agent' && e.current_status === 'completed').length;
  const r1CompletedTasks = r1Entities.filter((e) => e.entity_type === 'task' && e.current_status === 'completed').length;
  const r1ShellsOk = r1Entities.filter((e) => e.entity_type === 'session' && e.current_status === 'completed').length;
  const r1ExfilsOk = r1Entities.filter((e) => e.entity_type === 'transfer' && e.current_status === 'completed').length;

  const r2Entities = run2Detail?.entities ?? [];
  const r2Events = run2Detail?.events ?? [];
  const r2Alerts = run2Detail?.alerts ?? [];
  const r2FailedTasks = r2Entities.filter((e) => e.entity_type === 'task' && e.current_status === 'failed').length;
  const r2StalledEntities = r2Entities.filter((e) => e.is_stalled || e.current_status === 'stalled').length;
  const r2BadSessions = r2Entities.filter(
    (e) => e.entity_type === 'session' && (e.current_status === 'failed' || e.current_status === 'stalled' || e.is_stalled)
  ).length;
  const r2BadExfils = r2Entities.filter(
    (e) => e.entity_type === 'transfer' && (e.current_status === 'failed' || e.current_status === 'stalled' || e.is_stalled)
  ).length;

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

  const recentEvents = [...events].reverse().slice(0, 15);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Top Banner */}
      <div className="glass-panel" style={{ padding: '20px', display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '16px' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <Radio size={20} color={isSyntheticMode ? '#fbbf24' : '#34d399'} />
            <h2 style={{ fontSize: '18px', fontWeight: 700, color: '#fff', margin: 0 }}>
              C2 Operations Console — Two-Run Demo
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
              ? 'Canonical synthetic generator: gen_c2_traffic.py -> /api/v1/c2/ingest -> Normalizer -> LifecycleTracker -> WatchdogEngine.'
              : `Listening for external P4 C2 telemetry on ${c2Mode?.c2_ingest_endpoint || '/api/v1/c2/ingest'}. Synthetic execution is disabled.`}
          </p>
        </div>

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

      {/* Global KPI Counters */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '14px' }}>
        <div className="glass-panel" style={{ padding: '16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-muted)', fontSize: '12px' }}>
            <span>Events Received (Scope)</span>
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
            <span>Watchdog Alerts</span>
            <ShieldAlert size={16} color="#f59e0b" />
          </div>
          <div style={{ fontSize: '26px', fontWeight: 800, color: '#fff', marginTop: '6px' }}>{alertsGenerated}</div>
        </div>
      </div>

      {/* Mode-Specific Panel */}
      {isSyntheticMode ? (
        <div className="glass-panel" style={{ padding: '20px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '12px' }}>
            <div>
              <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#fff', margin: 0 }}>
                Primary Demonstration Runs (Shared Campaign)
              </h3>
              <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
                Execute Clean Operations (<code>run-01</code>) and Hostile Operations (<code>run-02</code>) under the same Campaign, then compare them in Run Comparison.
              </p>
            </div>
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
              <select
                value={demoCampaign}
                onChange={(e) => {
                  setDemoCampaign(e.target.value);
                  onSelectCampaign(e.target.value);
                }}
                className="glass-input"
                style={{ minWidth: '185px', fontSize: '12px' }}
              >
                <option value="c2-demo-campaign">c2-demo-campaign (Default)</option>
                {campaigns
                  .filter((c) => c !== 'c2-demo-campaign')
                  .map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
              </select>
              <input
                type="text"
                placeholder="Or new Campaign name..."
                value={newCampaignName}
                onChange={(e) => {
                  setNewCampaignName(e.target.value);
                  if (e.target.value.trim()) setDemoCampaign('');
                }}
                className="glass-input"
                style={{ width: '175px', fontSize: '12px' }}
              />
              <input
                type="number"
                placeholder="Seed"
                value={seedInput}
                onChange={(e) => setSeedInput(e.target.value)}
                className="glass-input"
                style={{ width: '75px', fontSize: '12px' }}
                title="Deterministic seed"
              />
              <button
                type="button"
                onClick={() => setShowResetConfirm(true)}
                className="btn btn-outline"
                aria-label="Reset demo data"
                style={{ padding: '6px 12px', fontSize: '12px', color: '#fca5a5', borderColor: 'rgba(239, 68, 68, 0.4)' }}
              >
                <Trash2 size={13} />
                <span>Reset Demo Data</span>
              </button>
            </div>
          </div>

          {showResetConfirm && (
            <div className="modal-overlay" role="dialog" aria-label="Confirm demo data reset" onClick={() => setShowResetConfirm(false)}>
              <div className="modal-content" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '440px' }}>
                <div className="modal-header">
                  <strong style={{ color: '#fca5a5' }}>Reset All Demo Data?</strong>
                </div>
                <div className="modal-body" style={{ color: 'var(--text-muted)' }}>
                  This will clear all persisted campaigns, runs, events, entities, and alerts in Synthetic Mode. This action cannot be undone.
                </div>
                <div className="modal-footer" style={{ gap: '8px' }}>
                  <button className="btn btn-outline" onClick={() => setShowResetConfirm(false)}>
                    Cancel
                  </button>
                  <button className="btn btn-primary" onClick={handleResetDemo} disabled={resetting} style={{ background: '#dc2626' }}>
                    {resetting ? 'Resetting...' : 'Confirm Reset'}
                  </button>
                </div>
              </div>
            </div>
          )}

          {execError && (
            <div style={{ padding: '10px 14px', borderRadius: '8px', background: 'rgba(239, 68, 68, 0.15)', border: '1px solid rgba(239, 68, 68, 0.4)', color: '#fca5a5', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <AlertTriangle size={15} />
              <span>{execError}</span>
            </div>
          )}

          {executionStatus && (
            <div style={{ padding: '10px 14px', borderRadius: '8px', background: 'rgba(16, 185, 129, 0.14)', border: '1px solid rgba(16, 185, 129, 0.35)', color: '#6ee7b7', fontSize: '12px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <CheckCircle2 size={15} />
                <span>
                  Executed <strong>{executionStatus.scenario_name}</strong> — Campaign: <code>{executionStatus.campaign_id}</code> | Run: <code>{executionStatus.run_id}</code> | Outcome: <strong>{executionStatus.final_outcome}</strong> | Accepted: {executionStatus.accepted_count}
                  {executionStatus.watchdog_events_emitted ? ` | Watchdog Detections: ${executionStatus.watchdog_events_emitted}` : ''}
                </span>
              </div>
            </div>
          )}

          {/* TWO PRIMARY SCENARIO CARDS */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '16px' }}>
            {/* Card 1: Clean Operations */}
            <div
              style={{
                padding: '18px',
                borderRadius: '12px',
                background: 'rgba(16, 185, 129, 0.05)',
                border: '1px solid rgba(16, 185, 129, 0.35)',
                display: 'flex',
                flexDirection: 'column',
                gap: '12px',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <ShieldCheck size={20} color="#34d399" />
                  <h4 style={{ margin: 0, fontSize: '16px', fontWeight: 700, color: '#fff' }}>
                    Clean Operations
                  </h4>
                </div>
                <span className="glass-capsule" style={{ fontSize: '11px', color: '#6ee7b7' }}>
                  <code>run-01</code> • profile: <code>clean</code>
                </span>
              </div>
              <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: 0, lineHeight: 1.45 }}>
                Normal C2 operations across 3 agents (2 targets + 1 pivot): regular beacons, 9 completed tasks, 2 closed shell sessions, 2 completed exfiltration transfers, and clean agent shutdown.
              </p>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px', fontSize: '11px' }}>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Status</span>
                  <strong>{run1Detail ? run1Detail.run.status : 'READY'}</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Events</span>
                  <strong>{r1Events.length}</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Agents</span>
                  <strong>{r1ActiveAgents} active / {r1StoppedAgents} stopped</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Tasks OK</span>
                  <strong>{r1CompletedTasks}</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Shells OK</span>
                  <strong>{r1ShellsOk}</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Exfils OK</span>
                  <strong>{r1ExfilsOk}</strong>
                </div>
              </div>

              <button
                onClick={() => handleStartRun('clean')}
                disabled={runningProfile !== null}
                style={{
                  background: 'rgba(16, 185, 129, 0.25)',
                  border: '1px solid rgba(16, 185, 129, 0.55)',
                  color: '#6ee7b7',
                  borderRadius: '8px',
                  padding: '10px 14px',
                  fontSize: '13px',
                  fontWeight: 700,
                  cursor: runningProfile !== null ? 'not-allowed' : 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '6px',
                  marginTop: 'auto',
                }}
              >
                {runningProfile === 'clean' ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
                <span>{runningProfile === 'clean' ? 'Executing run-01...' : 'Start Run (Clean Operations)'}</span>
              </button>
            </div>

            {/* Card 2: Hostile Operations */}
            <div
              style={{
                padding: '18px',
                borderRadius: '12px',
                background: 'rgba(239, 68, 68, 0.06)',
                border: '1px solid rgba(239, 68, 68, 0.38)',
                display: 'flex',
                flexDirection: 'column',
                gap: '12px',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <Skull size={20} color="#f87171" />
                  <h4 style={{ margin: 0, fontSize: '16px', fontWeight: 700, color: '#fff' }}>
                    Hostile Operations
                  </h4>
                </div>
                <span className="glass-capsule" style={{ fontSize: '11px', color: '#fca5a5' }}>
                  <code>run-02</code> • profile: <code>hostile</code>
                </span>
              </div>
              <p style={{ fontSize: '12px', color: 'var(--text-muted)', margin: 0, lineHeight: 1.45 }}>
                Abnormal and hostile C2 operations: task failures, stalled tasks, failed/stalled shell sessions and exfiltration transfers, plus a silent beacon drop triggering Project 07 Watchdog alerts.
              </p>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px', fontSize: '11px' }}>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Status</span>
                  <strong>{run2Detail ? run2Detail.run.status : 'READY'}</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Events</span>
                  <strong>{r2Events.length}</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Failed Tasks</span>
                  <strong style={{ color: '#fca5a5' }}>{r2FailedTasks}</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Stalled</span>
                  <strong style={{ color: '#fbbf24' }}>{r2StalledEntities}</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>Bad Shells/Exfil</span>
                  <strong style={{ color: '#fca5a5' }}>{r2BadSessions}/{r2BadExfils}</strong>
                </div>
                <div className="glass-capsule" style={{ justifyContent: 'space-between' }}>
                  <span>WD Alerts</span>
                  <strong style={{ color: '#fbbf24' }}>{r2Alerts.length}</strong>
                </div>
              </div>

              <button
                onClick={() => handleStartRun('hostile')}
                disabled={runningProfile !== null}
                style={{
                  background: 'rgba(239, 68, 68, 0.25)',
                  border: '1px solid rgba(239, 68, 68, 0.55)',
                  color: '#fca5a5',
                  borderRadius: '8px',
                  padding: '10px 14px',
                  fontSize: '13px',
                  fontWeight: 700,
                  cursor: runningProfile !== null ? 'not-allowed' : 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '6px',
                  marginTop: 'auto',
                }}
              >
                {runningProfile === 'hostile' ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
                <span>{runningProfile === 'hostile' ? 'Executing run-02 & Watchdog...' : 'Start Run (Hostile Operations)'}</span>
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div className="glass-panel" style={{ padding: '24px', textAlign: 'center' }}>
          <Database size={28} color="#34d399" style={{ margin: '0 auto 10px' }} />
          <h3 style={{ fontSize: '16px', fontWeight: 700, color: '#fff', margin: 0 }}>
            Waiting for External C2 Telemetry
          </h3>
          <p style={{ fontSize: '13px', color: 'var(--text-muted)', maxWidth: '600px', margin: '8px auto 0' }}>
            P7_SYNTHETIC_MODE is disabled. Synthetic execution is hidden. Send external P4 C2 payloads to{' '}
            <code>POST {c2Mode?.c2_ingest_endpoint || '/api/v1/c2/ingest'}</code>.
          </p>
        </div>
      )}

      {/* Recent Event Stream */}
      <div className="glass-panel" style={{ padding: '18px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
          <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#fff', margin: 0 }}>
            Recent C2 Event Stream {selectedRun ? `(${selectedRun})` : ''}
          </h3>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
            Showing latest {recentEvents.length} event(s)
          </span>
        </div>

        {recentEvents.length === 0 ? (
          <div style={{ padding: '28px', textAlign: 'center', color: 'var(--text-muted)', fontSize: '13px' }}>
            No telemetry events received yet for this scope.
            {isSyntheticMode
              ? ' Click Start Run on Clean Operations (run-01) or Hostile Operations (run-02) above.'
              : ' Waiting for external payloads via POST /api/v1/c2/ingest.'}
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Run</th>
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
                    <td><code>{ev.run_id}</code></td>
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
