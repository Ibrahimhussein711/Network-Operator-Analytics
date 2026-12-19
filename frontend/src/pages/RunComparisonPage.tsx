import React, { useEffect, useState } from 'react';
import { GitCompare, AlertTriangle } from 'lucide-react';
import { api } from '../services/api';
import { RunComparisonResponse, RunSummaryItem } from '../types';

interface RunComparisonPageProps {
  campaigns: string[];
  selectedCampaign: string;
  onSelectCampaign: (campaign: string) => void;
}

export const RunComparisonPage: React.FC<RunComparisonPageProps> = ({
  campaigns,
  selectedCampaign,
  onSelectCampaign,
}) => {
  const [runs, setRuns] = useState<RunSummaryItem[]>([]);
  const [baselineRun, setBaselineRun] = useState('');
  const [targetRun, setTargetRun] = useState('');
  const [comparison, setComparison] = useState<RunComparisonResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedCampaign) {
      setRuns([]);
      setBaselineRun('');
      setTargetRun('');
      setComparison(null);
      return;
    }
    api
      .listRuns({ campaignId: selectedCampaign })
      .then((list) => {
        setRuns(list);
        setComparison(null);
        setError(null);
        if (list.length >= 2) {
          setBaselineRun(list[0].run_id);
          setTargetRun(list[1].run_id);
        } else {
          setBaselineRun(list[0]?.run_id || '');
          setTargetRun('');
        }
      })
      .catch((e) => setError(e?.message || 'Failed to load runs'));
  }, [selectedCampaign]);

  const handleCompare = async () => {
    if (!selectedCampaign || !baselineRun || !targetRun) return;
    if (baselineRun === targetRun) {
      setError('Baseline and Target must be different Runs.');
      return;
    }
    try {
      setLoading(true);
      setError(null);
      const res = await api.compareRuns(selectedCampaign, baselineRun, targetRun);
      setComparison(res);
    } catch (e: any) {
      setError(e?.message || 'Comparison failed');
    } finally {
      setLoading(false);
    }
  };

  const formatDelta = (a?: number | null, b?: number | null, unit = '') => {
    if (a == null || b == null) return { text: 'N/A', color: 'var(--text-muted)' };
    const d = b - a;
    if (d === 0) return { text: `0${unit}`, color: 'var(--text-muted)' };
    const sign = d > 0 ? '+' : '';
    return { text: `${sign}${d.toLocaleString()}${unit}`, color: d > 0 ? '#93c5fd' : '#fca5a5' };
  };

  const rows = comparison
    ? [
        { label: 'Total Events', a: comparison.run_a.total_events, b: comparison.run_b.total_events, delta: formatDelta(comparison.run_a.total_events, comparison.run_b.total_events) },
        { label: 'Unique Agents', a: comparison.run_a.unique_agents ?? 'N/A', b: comparison.run_b.unique_agents ?? 'N/A', delta: formatDelta(comparison.run_a.unique_agents, comparison.run_b.unique_agents) },
        { label: 'Tasks Completed', a: comparison.run_a.tasks_completed ?? 'N/A', b: comparison.run_b.tasks_completed ?? 'N/A', delta: formatDelta(comparison.run_a.tasks_completed, comparison.run_b.tasks_completed) },
        { label: 'Tasks Failed', a: comparison.run_a.tasks_failed ?? 'N/A', b: comparison.run_b.tasks_failed ?? 'N/A', delta: formatDelta(comparison.run_a.tasks_failed, comparison.run_b.tasks_failed) },
        { label: 'Beacon Misses', a: comparison.run_a.beacon_misses ?? 0, b: comparison.run_b.beacon_misses ?? 0, delta: formatDelta(comparison.run_a.beacon_misses ?? 0, comparison.run_b.beacon_misses ?? 0) },
        { label: 'Recoveries', a: comparison.run_a.recovered_count, b: comparison.run_b.recovered_count, delta: formatDelta(comparison.run_a.recovered_count, comparison.run_b.recovered_count) },
        { label: 'Timeouts', a: comparison.run_a.timeouts ?? 0, b: comparison.run_b.timeouts ?? 0, delta: formatDelta(comparison.run_a.timeouts ?? 0, comparison.run_b.timeouts ?? 0) },
        { label: 'Total Alerts', a: comparison.run_a.total_alerts, b: comparison.run_b.total_alerts, delta: formatDelta(comparison.run_a.total_alerts, comparison.run_b.total_alerts) },
        {
          label: 'Mean Time to Recovery',
          a: comparison.run_a.mean_time_to_recovery_sec != null ? `${comparison.run_a.mean_time_to_recovery_sec}s` : `N/A (${comparison.run_a.mttr_note || 'no recoveries'})`,
          b: comparison.run_b.mean_time_to_recovery_sec != null ? `${comparison.run_b.mean_time_to_recovery_sec}s` : `N/A (${comparison.run_b.mttr_note || 'no recoveries'})`,
          delta: formatDelta(comparison.run_a.mean_time_to_recovery_sec, comparison.run_b.mean_time_to_recovery_sec, 's'),
        },
        {
          label: 'Execution Duration',
          a: comparison.run_a.duration_sec != null ? `${comparison.run_a.duration_sec}s` : 'N/A (<2 events)',
          b: comparison.run_b.duration_sec != null ? `${comparison.run_b.duration_sec}s` : 'N/A (<2 events)',
          delta: formatDelta(comparison.run_a.duration_sec, comparison.run_b.duration_sec, 's'),
        },
        { label: 'Unique Hosts', a: comparison.run_a.host_count ?? 'N/A', b: comparison.run_b.host_count ?? 'N/A', delta: formatDelta(comparison.run_a.host_count, comparison.run_b.host_count) },
        { label: 'Bytes Transferred', a: `${comparison.run_a.bytes_transferred.toLocaleString()} B`, b: `${comparison.run_b.bytes_transferred.toLocaleString()} B`, delta: formatDelta(comparison.run_a.bytes_transferred, comparison.run_b.bytes_transferred, ' B') },
      ]
    : [];

  const runOutcomeBadge = (r: { total_alerts: number; failed_entities: number; timeouts?: number }) => {
    if ((r.timeouts ?? 0) > 0 || r.failed_entities > 0 || r.total_alerts > 0) {
      return <span className="badge badge-status-failed">HOSTILE / ALERTS ({r.total_alerts})</span>;
    }
    return <span className="badge badge-status-completed">CLEAN / SUCCESS</span>;
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      <div className="glass-panel" style={{ padding: '18px', display: 'flex', alignItems: 'center', gap: '10px' }}>
        <GitCompare size={20} color="#a855f7" />
        <div>
          <h2 style={{ fontSize: '18px', fontWeight: 700, color: '#fff', margin: 0 }}>Run Comparison</h2>
          <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
            Compare two distinct historical Runs within a Campaign (Baseline vs Target).
          </p>
        </div>
      </div>

      <div className="glass-panel" style={{ padding: '16px', display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' }}>
        <div>
          <label style={{ display: 'block', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '4px' }}>Campaign</label>
          <select value={selectedCampaign} onChange={(e) => onSelectCampaign(e.target.value)} className="glass-input">
            <option value="">Select Campaign...</option>
            {campaigns.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>

        {runs.length >= 2 && (
          <>
            <div>
              <label style={{ display: 'block', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '4px' }}>Baseline Run</label>
              <select value={baselineRun} onChange={(e) => setBaselineRun(e.target.value)} className="glass-input">
                {runs.map((r) => (
                  <option key={r.run_id} value={r.run_id} disabled={r.run_id === targetRun}>
                    {r.run_name || r.run_id} ({r.final_outcome || r.status})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '11px', color: 'var(--text-muted)', marginBottom: '4px' }}>Target Run</label>
              <select value={targetRun} onChange={(e) => setTargetRun(e.target.value)} className="glass-input">
                {runs.map((r) => (
                  <option key={r.run_id} value={r.run_id} disabled={r.run_id === baselineRun}>
                    {r.run_name || r.run_id} ({r.final_outcome || r.status})
                  </option>
                ))}
              </select>
            </div>
            <button
              onClick={handleCompare}
              disabled={loading || !baselineRun || !targetRun || baselineRun === targetRun}
              style={{
                background: 'rgba(114, 9, 183, 0.5)',
                border: '1px solid rgba(168, 85, 247, 0.6)',
                color: '#fff',
                borderRadius: '8px',
                padding: '8px 16px',
                fontSize: '12px',
                fontWeight: 700,
                cursor: 'pointer',
              }}
            >
              {loading ? 'Comparing...' : 'Compare Runs'}
            </button>
          </>
        )}
      </div>

      {selectedCampaign && runs.length < 2 && (
        <div className="glass-panel" style={{ padding: '24px', textAlign: 'center', color: 'var(--text-muted)' }}>
          At least two distinct Runs are required in this Campaign to perform a comparison (currently {runs.length}). Execute another Run in C2 Operations.
        </div>
      )}

      {error && (
        <div className="glass-panel" style={{ padding: '12px 16px', color: '#fca5a5', display: 'flex', alignItems: 'center', gap: '8px' }}>
          <AlertTriangle size={15} />
          <span>{error}</span>
        </div>
      )}

      {comparison && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Outcome Badges + What Changed Summary */}
          <div className="glass-panel" style={{ padding: '16px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '10px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <strong style={{ color: '#fff', fontSize: '13px' }}>Baseline ({comparison.run_a.run_id}):</strong>
                {runOutcomeBadge(comparison.run_a)}
                <span style={{ color: 'var(--text-dim)' }}>vs</span>
                <strong style={{ color: '#fff', fontSize: '13px' }}>Target ({comparison.run_b.run_id}):</strong>
                {runOutcomeBadge(comparison.run_b)}
              </div>
              {comparison.provenance_note && (
                <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{comparison.provenance_note}</span>
              )}
            </div>

            <div style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(255,255,255,0.03)', fontSize: '12px', color: 'var(--text-muted)' }}>
              <strong style={{ color: '#fff' }}>What Changed:</strong>{' '}
              Events delta <strong>{formatDelta(comparison.run_a.total_events, comparison.run_b.total_events).text}</strong> ·{' '}
              Alerts delta <strong>{formatDelta(comparison.run_a.total_alerts, comparison.run_b.total_alerts).text}</strong> ·{' '}
              Failed entities delta <strong>{formatDelta(comparison.run_a.failed_entities, comparison.run_b.failed_entities).text}</strong> ·{' '}
              Stalled entities delta <strong>{formatDelta(comparison.run_a.stalled_entities, comparison.run_b.stalled_entities).text}</strong> ·{' '}
              Bytes delta <strong>{formatDelta(comparison.run_a.bytes_transferred, comparison.run_b.bytes_transferred, ' B').text}</strong>
            </div>

            {/* Side-by-side Bar Comparison */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
              {[
                { label: 'Total Events', a: comparison.run_a.total_events, b: comparison.run_b.total_events },
                { label: 'Tasks Completed', a: comparison.run_a.tasks_completed ?? 0, b: comparison.run_b.tasks_completed ?? 0 },
                { label: 'Failed Entities', a: comparison.run_a.failed_entities, b: comparison.run_b.failed_entities },
                { label: 'Watchdog & Failure Alerts', a: comparison.run_a.total_alerts, b: comparison.run_b.total_alerts },
              ].map((bar) => {
                const maxVal = Math.max(1, bar.a, bar.b);
                return (
                  <div key={bar.label} style={{ padding: '10px', borderRadius: '8px', background: 'rgba(255,255,255,0.02)', border: '1px solid var(--border-glass-bright)' }}>
                    <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-muted)', marginBottom: '6px' }}>{bar.label}</div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px', fontSize: '11px' }}>
                      <span style={{ width: '52px', color: '#93c5fd' }}>{comparison.run_a.run_id}</span>
                      <div style={{ flex: 1, height: '8px', background: 'rgba(255,255,255,0.06)', borderRadius: '4px', overflow: 'hidden' }}>
                        <div style={{ width: `${(bar.a / maxVal) * 100}%`, height: '100%', background: '#3b82f6' }} />
                      </div>
                      <span style={{ width: '32px', textAlign: 'right', fontWeight: 700 }}>{bar.a}</span>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '11px' }}>
                      <span style={{ width: '52px', color: '#c4b5fd' }}>{comparison.run_b.run_id}</span>
                      <div style={{ flex: 1, height: '8px', background: 'rgba(255,255,255,0.06)', borderRadius: '4px', overflow: 'hidden' }}>
                        <div style={{ width: `${(bar.b / maxVal) * 100}%`, height: '100%', background: '#a855f7' }} />
                      </div>
                      <span style={{ width: '32px', textAlign: 'right', fontWeight: 700 }}>{bar.b}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="glass-panel" style={{ padding: '18px', overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>Baseline ({comparison.run_a.run_id})</th>
                  <th>Target ({comparison.run_b.run_id})</th>
                  <th>Delta</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.label}>
                    <td style={{ fontWeight: 600, color: '#fff' }}>{row.label}</td>
                    <td>{row.a}</td>
                    <td>{row.b}</td>
                    <td className="font-mono" style={{ fontWeight: 700, color: row.delta.color }}>{row.delta.text}</td>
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
