import React, { useState, useEffect } from 'react';
import { FileText, Download, Shield, Server, Printer, AlertTriangle, Clock, GitCompare } from 'lucide-react';
import { api } from '../services/api';
import {
  AlertsResponse,
  AttackTopologyResponse,
  CampaignReportResponse,
  MitreMatrixResponse,
  RunComparisonResponse,
  TimelineResponse,
} from '../types';

interface ReportsPageProps {
  campaigns: string[];
  selectedCampaign: string;
  onSelectCampaign: (campaign: string) => void;
}

export const ReportsPage: React.FC<ReportsPageProps> = ({
  campaigns,
  selectedCampaign,
  onSelectCampaign,
}) => {
  const [report, setReport] = useState<CampaignReportResponse | null>(null);
  const [mitre, setMitre] = useState<MitreMatrixResponse | null>(null);
  const [topology, setTopology] = useState<AttackTopologyResponse | null>(null);
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);
  const [alerts, setAlerts] = useState<AlertsResponse | null>(null);
  const [comparison, setComparison] = useState<RunComparisonResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchReport = async (camp: string) => {
    if (!camp) return;
    try {
      setLoading(true);
      setError(null);
      const [reportRes, mitreRes, topoRes, tlRes, alertsRes] = await Promise.allSettled([
        api.getCampaignReport(camp),
        api.getMitreMatrix(camp),
        api.getTopology(camp),
        api.getTimeline(camp, undefined, 5),
        api.getAlerts(camp),
      ]);

      if (reportRes.status === 'fulfilled') {
        setReport(reportRes.value);
        const runs = reportRes.value.runs || [];
        const pairA = runs.includes('run-01') ? 'run-01' : runs[0];
        const pairB = runs.includes('run-02') ? 'run-02' : runs.find((r) => r !== pairA);
        if (pairA && pairB) {
          api.compareRuns(camp, pairA, pairB).then(setComparison).catch(() => setComparison(null));
        } else {
          setComparison(null);
        }
      } else {
        throw reportRes.reason;
      }

      setMitre(mitreRes.status === 'fulfilled' ? mitreRes.value : null);
      setTopology(topoRes.status === 'fulfilled' ? topoRes.value : null);
      setTimeline(tlRes.status === 'fulfilled' ? tlRes.value : null);
      setAlerts(alertsRes.status === 'fulfilled' ? alertsRes.value : null);
    } catch (e: any) {
      setError(e?.message || 'Failed to generate campaign report');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedCampaign) {
      fetchReport(selectedCampaign);
    } else {
      setReport(null);
      setMitre(null);
      setTopology(null);
      setTimeline(null);
      setAlerts(null);
      setComparison(null);
    }
  }, [selectedCampaign]);

  const hostAndDestNodes =
    topology?.nodes.filter((n) => n.node_type === 'host' || n.node_type === 'destination') || [];

  const provSummary = report?.provenance_summary ?? {};
  const verifiedCount = provSummary.verified_external ?? 0;
  const unverifiedCount = provSummary.unverified_external ?? 0;
  const simCount = provSummary.simulated ?? topology?.summary.simulated_events ?? 0;

  const exportJSON = () => {
    if (!report) return;
    const bundle = {
      ...report,
      telemetry_provenance: {
        simulated: simCount,
        verified_external: verifiedCount,
        unverified_external: unverifiedCount,
        notice: simCount > 0 ? 'SIMULATED DATA INCLUDED' : 'EXTERNAL DATA',
      },
      mitre_matrix: mitre,
      attack_topology: topology,
      timeline,
      alerts,
      run_comparison: comparison,
    };
    const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `campaign_report_${report.campaign_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const exportCSV = () => {
    if (!report) return;
    const headers = [
      'entity_id',
      'entity_type',
      'parent_id',
      'campaign_id',
      'run_id',
      'current_status',
      'timeout_sec',
      'bytes_transferred_total',
      'event_count',
      'provenance',
    ];
    const rows = report.entities.map((e) => [
      e.entity_id,
      e.entity_type,
      e.parent_id || '',
      e.campaign_id,
      e.run_id,
      e.current_status,
      e.timeout_sec ?? '',
      e.bytes_transferred_total,
      e.event_count,
      e.provenance || (e.is_simulated === false ? 'unverified_external' : 'simulated'),
    ]);
    const csvText = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `entities_${report.campaign_id}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const exportMarkdown = () => {
    if (!report) return;

    const lines: string[] = [
      `# Project 07: Red Analytics — Campaign Report`,
      ``,
      `- **Campaign ID:** \`${report.campaign_id}\``,
      `- **Generated At:** ${new Date(report.generated_at).toISOString()}`,
      `- **Runs Included:** ${report.runs.join(', ') || 'None'}`,
      `- **Telemetry Provenance:** ${simCount} Simulated | ${verifiedCount} Verified External | ${unverifiedCount} Unverified External`,
      ``,
      `## Executive Summary`,
      ``,
      `| Metric | Value |`,
      `| --- | ---: |`,
      `| Total Ingested Events | ${report.total_events} |`,
      `| Operational Runs | ${report.runs.length} |`,
      `| Tracked Agents (P4) | ${report.total_agents} |`,
      `| Tracked Tasks (P4) | ${report.total_tasks} |`,
      `| Shell Sessions (P5) | ${report.total_sessions} |`,
      `| Exfil Transfers (P6) | ${report.total_transfers} |`,
      `| Exfiltrated Payload Bytes | ${report.bytes_transferred_total.toLocaleString()} B |`,
      `| Watchdog Stalls | ${report.stalled_incidents} |`,
      `| Explicit Failures (Task/Agent) | ${report.entities.filter((e) => e.current_status === 'failed').length} |`,
      `| Terminal Timeouts (TIMED_OUT) | ${report.timeout_failures} |`,
      `| Completed / Stopped | ${report.entities.filter((e) => e.current_status === 'completed').length} |`,
      `| Lab Hosts Reached | ${topology?.summary.total_hosts ?? 0} |`,
      `| Pivot Hosts | ${topology?.summary.pivot_hosts.join(', ') || 'None'} |`,
      ``,
      `## Telemetry Sources`,
      ``,
      `| Source | Events |`,
      `| --- | ---: |`,
      ...Object.entries(report.events_by_source).map(([src, cnt]) => `| \`${src}\` | ${cnt} |`),
      ``,
      `## Hosts & Destinations Reached`,
      ``,
    ];

    if (hostAndDestNodes.length === 0) {
      lines.push(`_No host/destination nodes recorded._`);
    } else {
      lines.push(`| Node | Category | Role | IP |`);
      lines.push(`| --- | --- | --- | --- |`);
      hostAndDestNodes.forEach((n) => {
        lines.push(`| ${n.label} | ${n.node_type} | ${n.role || '—'} | ${n.ip || '—'} |`);
      });
    }

    lines.push(``, `## MITRE ATT&CK Coverage`, ``);
    if (!mitre || mitre.techniques.length === 0) {
      lines.push(`_No MITRE ATT&CK techniques recorded._`);
    } else {
      lines.push(`| ATT&CK ID | Technique | Tactic | Sources | Events | Real / Sim |`);
      lines.push(`| --- | --- | --- | --- | ---: | --- |`);
      mitre.techniques.forEach((t) => {
        lines.push(
          `| ${t.attack_id} | ${t.attack_name} | ${t.tactic} | ${t.sources.join(', ')} | ${t.event_count} | ${t.real_events} real / ${t.simulated_events} sim |`
        );
      });
    }

    lines.push(``, `## Timeline Summary`, ``);
    if (!timeline || timeline.buckets.length === 0) {
      lines.push(`_No timeline buckets recorded._`);
    } else {
      lines.push(`- Window: ${timeline.start_ts} → ${timeline.end_ts} (${timeline.effective_bucket_sec}s buckets, ${timeline.total_events} events, ${timeline.alert_markers.length} alert markers)`);
    }

    const allAlerts = [...(alerts?.active || []), ...(alerts?.resolved || []), ...(alerts?.historical || [])];
    lines.push(``, `## Alerts (${allAlerts.length})`, ``);
    if (allAlerts.length === 0) {
      lines.push(`_No alerts raised in this campaign._`);
    } else {
      lines.push(`| Alert Type | Severity | Entity | Run | Status | Message |`);
      lines.push(`| --- | --- | --- | --- | --- | --- |`);
      allAlerts.forEach((a) => {
        lines.push(`| ${a.alert_type} | ${a.severity} | \`${a.entity_id}\` | ${a.run_id} | ${a.current_status} | ${a.message} |`);
      });
    }

    if (comparison) {
      lines.push(
        ``,
        `## Run Comparison (${comparison.run_a.run_id} vs ${comparison.run_b.run_id})`,
        ``,
        `| Metric | ${comparison.run_a.run_id} | ${comparison.run_b.run_id} |`,
        `| --- | ---: | ---: |`,
        `| Total Events | ${comparison.run_a.total_events} | ${comparison.run_b.total_events} |`,
        `| Tasks Completed | ${comparison.run_a.tasks_completed} | ${comparison.run_b.tasks_completed} |`,
        `| Tasks Failed | ${comparison.run_a.tasks_failed} | ${comparison.run_b.tasks_failed} |`,
        `| Total Alerts | ${comparison.run_a.total_alerts} | ${comparison.run_b.total_alerts} |`,
        `| Bytes Transferred | ${comparison.run_a.bytes_transferred} B | ${comparison.run_b.bytes_transferred} B |`
      );
    }

    lines.push(``, `## Entity Final Lifecycles`, ``);
    lines.push(`| Entity ID | Type | Parent ID | Run | Status | Provenance | Bytes | Events |`);
    lines.push(`| --- | --- | --- | --- | --- | --- | ---: | ---: |`);
    report.entities.forEach((e) => {
      const prov = e.provenance || (e.is_simulated === false ? 'unverified_external' : 'simulated');
      lines.push(
        `| \`${e.entity_id}\` | ${e.entity_type} | ${e.parent_id || '—'} | ${e.run_id} | ${e.current_status} | ${prov} | ${e.bytes_transferred_total.toLocaleString()} B | ${e.event_count} |`
      );
    });

    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `campaign_report_${report.campaign_id}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="page-container">
      {/* Header */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          marginBottom: '24px',
          flexWrap: 'wrap',
          gap: '12px',
        }}
      >
        <div>
          <h2 style={{ fontSize: '20px', fontWeight: 800 }}>Executive Campaign Report</h2>
          <p style={{ color: 'var(--text-muted)', fontSize: '13px', marginTop: '4px' }}>
            Consolidated operational review, telemetry provenance, MITRE coverage, and exportable briefing.
          </p>
        </div>

        {report && (
          <div className="no-print" style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
            <button className="btn btn-primary" onClick={exportMarkdown}>
              <Download size={14} />
              <span>Export Markdown (.md)</span>
            </button>
            <button className="btn btn-outline" onClick={exportJSON}>
              <Download size={14} />
              <span>Export JSON</span>
            </button>
            <button className="btn btn-outline" onClick={exportCSV}>
              <Download size={14} />
              <span>Export Entities CSV</span>
            </button>
            <button className="btn btn-outline" onClick={() => window.print()} aria-label="Print report to PDF">
              <Printer size={14} />
              <span>Print / PDF</span>
            </button>
          </div>
        )}
      </div>

      {/* Campaign Selector Banner */}
      <div
        className="no-print"
        style={{
          background: 'var(--bg-card)',
          border: '1px solid var(--border)',
          borderRadius: '8px',
          padding: '16px 20px',
          display: 'flex',
          alignItems: 'center',
          gap: '14px',
          marginBottom: '24px',
          flexWrap: 'wrap',
        }}
      >
        <span style={{ fontSize: '13px', fontWeight: 600, color: 'var(--text-muted)' }}>SELECT CAMPAIGN:</span>
        <select
          value={selectedCampaign}
          onChange={(e) => onSelectCampaign(e.target.value)}
          style={{
            background: 'var(--bg-darker)',
            color: 'var(--text-main)',
            border: '1px solid var(--border)',
            borderRadius: '6px',
            padding: '8px 14px',
            fontSize: '13px',
            fontFamily: 'JetBrains Mono, monospace',
            minWidth: '240px',
            outline: 'none',
          }}
        >
          <option value="">-- Choose Campaign --</option>
          {campaigns.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>

        {selectedCampaign && (
          <button
            className="btn btn-primary"
            onClick={() => fetchReport(selectedCampaign)}
            disabled={loading}
            style={{ fontSize: '12px' }}
          >
            <span>{loading ? 'Generating...' : 'Refresh Report'}</span>
          </button>
        )}
      </div>

      {report && simCount > 0 && (
        <div
          className="glass-panel"
          style={{
            padding: '12px 16px',
            marginBottom: '18px',
            borderColor: 'rgba(245, 158, 11, 0.45)',
            background: 'rgba(245, 158, 11, 0.08)',
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            fontSize: '12px',
            color: '#fde68a',
          }}
        >
          <AlertTriangle size={16} color="#f59e0b" />
          <span>
            <strong>SIMULATED DATA NOTICE:</strong> This report contains {simCount} synthetic/simulated event(s) generated for testing and demonstration ({verifiedCount} verified external, {unverifiedCount} unverified external).
          </span>
        </div>
      )}

      {error && (
        <div
          style={{
            background: 'rgba(239, 68, 68, 0.15)',
            border: '1px solid #ef4444',
            color: '#f87171',
            padding: '14px',
            borderRadius: '6px',
            marginBottom: '20px',
            fontSize: '13px',
          }}
        >
          Error generating report: {error}
        </div>
      )}

      {!report && !loading && (
        <div className="card" style={{ textAlign: 'center', color: 'var(--text-dim)', padding: '60px' }}>
          <FileText size={40} style={{ margin: '0 auto 12px', opacity: 0.5 }} />
          <div>Select an active campaign above to generate its formal executive report.</div>
        </div>
      )}

      {report && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
          {/* Executive KPI Grid */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '14px' }}>
            {[
              { title: 'Total Ingested Events', value: report.total_events, color: '#ffffff' },
              { title: 'Operational Runs', value: report.runs.length, color: '#94a3b8' },
              { title: 'Agents Active', value: report.total_agents, color: '#60a5fa' },
              { title: 'Tasks Executed', value: report.total_tasks, color: '#c084fc' },
              { title: 'Shell Sessions', value: report.total_sessions, color: '#22d3ee' },
              { title: 'Exfiltrated Data', value: `${report.bytes_transferred_total.toLocaleString()} B`, color: '#34d399' },
              { title: 'Watchdog Stalls', value: report.stalled_incidents, color: '#fbbf24' },
              { title: 'Terminal Timeouts', value: report.timeout_failures, color: '#f87171' },
            ].map((kpi) => (
              <div key={kpi.title} className="card" style={{ padding: '14px 16px' }}>
                <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginBottom: '6px' }}>{kpi.title}</div>
                <div className="font-mono" style={{ fontSize: '22px', fontWeight: 800, color: kpi.color }}>
                  {kpi.value}
                </div>
              </div>
            ))}
          </div>

          {/* Report Meta & Telemetry Authenticity Card */}
          <div className="card">
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px', fontSize: '13px' }}>
              <div>
                <span style={{ color: 'var(--text-dim)', fontWeight: 600 }}>CAMPAIGN ID: </span>
                <span className="font-mono" style={{ fontWeight: 700 }}>{report.campaign_id}</span>
              </div>
              <div>
                <span style={{ color: 'var(--text-dim)', fontWeight: 600 }}>REPORT GENERATED: </span>
                <span className="font-mono">{new Date(report.generated_at).toLocaleString()}</span>
              </div>
              <div>
                <span style={{ color: 'var(--text-dim)', fontWeight: 600 }}>RUNS INCLUDED: </span>
                <span className="font-mono">{report.runs.join(', ') || 'None'}</span>
              </div>
              <div>
                <span style={{ color: 'var(--text-dim)', fontWeight: 600 }}>TELEMETRY PROVENANCE: </span>
                <span className="font-mono" style={{ color: '#fbbf24', fontWeight: 700 }}>
                  {simCount} Simulated
                </span>
                <span className="font-mono" style={{ color: '#34d399', fontWeight: 700 }}>
                  {' '}| {verifiedCount} Verified Ext
                </span>
                <span className="font-mono" style={{ color: 'var(--text-muted)' }}>
                  {' '}| {unverifiedCount} Unverified Ext
                </span>
              </div>
            </div>
          </div>

          {/* MITRE ATT&CK & Lab Hosts Summary */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(430px, 1fr))', gap: '20px' }}>
            {/* MITRE Techniques */}
            <div className="card">
              <div style={{ fontWeight: 700, fontSize: '14px', marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Shield size={16} color="#a855f7" />
                <span>MITRE ATT&CK Techniques Used ({mitre?.unique_techniques_count ?? 0})</span>
              </div>
              <div className="table-container" style={{ overflowX: 'auto' }}>
                <table>
                  <thead>
                    <tr>
                      <th>ATT&CK ID</th>
                      <th>Tactic</th>
                      <th>Sources</th>
                      <th>Events</th>
                    </tr>
                  </thead>
                  <tbody>
                    {!mitre || mitre.techniques.length === 0 ? (
                      <tr>
                        <td colSpan={4} style={{ textAlign: 'center', color: 'var(--text-dim)', padding: '18px' }}>
                          No techniques recorded.
                        </td>
                      </tr>
                    ) : (
                      mitre.techniques.map((t) => (
                        <tr key={`${t.tactic}-${t.attack_id}`}>
                          <td className="font-mono" style={{ fontWeight: 700, color: '#38bdf8' }}>{t.attack_id}</td>
                          <td>{t.tactic}</td>
                          <td className="font-mono" style={{ fontSize: '11px' }}>{t.sources.join(', ')}</td>
                          <td className="font-mono">{t.event_count}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Hosts & Destinations */}
            <div className="card">
              <div style={{ fontWeight: 700, fontSize: '14px', marginBottom: '12px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Server size={16} color="#22d3ee" />
                <span>Hosts & Destinations Reached ({hostAndDestNodes.length})</span>
              </div>
              <div className="table-container" style={{ overflowX: 'auto' }}>
                <table>
                  <thead>
                    <tr>
                      <th>Host / Node</th>
                      <th>Category</th>
                      <th>Role</th>
                      <th>IP</th>
                    </tr>
                  </thead>
                  <tbody>
                    {hostAndDestNodes.length === 0 ? (
                      <tr>
                        <td colSpan={4} style={{ textAlign: 'center', color: 'var(--text-dim)', padding: '18px' }}>
                          No host nodes recorded.
                        </td>
                      </tr>
                    ) : (
                      hostAndDestNodes.map((n) => (
                        <tr key={n.id}>
                          <td className="font-mono" style={{ fontWeight: 700 }}>{n.label}</td>
                          <td className="font-mono" style={{ fontSize: '11px' }}>{n.node_type}</td>
                          <td>
                            <span
                              className="badge"
                              style={{
                                background: n.role === 'pivot' ? 'rgba(245, 158, 11, 0.2)' : 'var(--bg-darker)',
                                color: n.role === 'pivot' ? '#fbbf24' : 'inherit',
                              }}
                            >
                              {n.role || '—'}
                            </span>
                          </td>
                          <td className="font-mono">{n.ip || '—'}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Entities Outcome Table */}
          <div className="card">
            <div style={{ fontWeight: 700, fontSize: '15px', marginBottom: '16px' }}>
              Entity Final Lifecycles & Telemetry Outcomes
            </div>

            <div className="table-container" style={{ overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Entity ID</th>
                    <th>Type</th>
                    <th>Parent ID</th>
                    <th>Run</th>
                    <th>Status</th>
                    <th>Timeout Setting</th>
                    <th>Bytes Transferred</th>
                    <th>Recorded Events</th>
                  </tr>
                </thead>
                <tbody>
                  {report.entities.map((e) => (
                    <tr key={e.entity_id}>
                      <td className="font-mono" style={{ fontWeight: 700 }}>{e.entity_id}</td>
                      <td>
                        <span className="badge" style={{ background: 'var(--bg-darker)' }}>
                          {e.entity_type}
                        </span>
                      </td>
                      <td className="font-mono" style={{ color: 'var(--text-dim)' }}>{e.parent_id || '—'}</td>
                      <td className="font-mono">{e.run_id}</td>
                      <td>
                        <span className={`badge badge-status-${e.current_status}`}>{e.current_status}</span>
                      </td>
                      <td>{e.timeout_sec !== null ? `${e.timeout_sec}s` : '—'}</td>
                      <td className="font-mono">{e.bytes_transferred_total.toLocaleString()} B</td>
                      <td>{e.event_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Timeline & Alerts Summary */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '16px' }}>
            <div className="card">
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 700, fontSize: '15px', marginBottom: '10px' }}>
                <Clock size={16} color="var(--accent-blue)" />
                <span>Campaign Timeline Summary</span>
              </div>
              {timeline && timeline.buckets.length > 0 ? (
                <div style={{ fontSize: '12px', color: 'var(--text-muted)', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                  <div>Window: <span className="font-mono">{new Date(timeline.start_ts!).toLocaleTimeString()}</span> → <span className="font-mono">{new Date(timeline.end_ts!).toLocaleTimeString()}</span></div>
                  <div>Buckets: <strong>{timeline.buckets.length}</strong> ({timeline.effective_bucket_sec}s each) · Total Events: <strong>{timeline.total_events}</strong></div>
                  <div>Alert Markers: <strong>{timeline.alert_markers.length}</strong></div>
                </div>
              ) : (
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>No timeline events recorded.</div>
              )}
            </div>

            <div className="card">
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 700, fontSize: '15px', marginBottom: '10px' }}>
                <AlertTriangle size={16} color="var(--accent-amber)" />
                <span>Alerts ({(alerts?.total_active || 0) + (alerts?.total_resolved || 0) + (alerts?.total_historical || 0)})</span>
              </div>
              {alerts ? (
                <div style={{ fontSize: '12px', color: 'var(--text-muted)', display: 'flex', gap: '14px', flexWrap: 'wrap' }}>
                  <span>Active: <strong style={{ color: '#fca5a5' }}>{alerts.total_active}</strong></span>
                  <span>Resolved: <strong style={{ color: '#34d399' }}>{alerts.total_resolved}</strong></span>
                  <span>Historical / Failed: <strong style={{ color: '#fbbf24' }}>{alerts.total_historical}</strong></span>
                </div>
              ) : (
                <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>No alert data available.</div>
              )}
            </div>
          </div>

          {/* Run-01 vs Run-02 Comparison */}
          {comparison && (
            <div className="card">
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 700, fontSize: '15px', marginBottom: '12px' }}>
                <GitCompare size={16} color="var(--accent-purple)" />
                <span>Run Comparison: {comparison.run_a.run_id} vs {comparison.run_b.run_id}</span>
              </div>
              <div className="table-container">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th>{comparison.run_a.run_id}</th>
                      <th>{comparison.run_b.run_id}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr><td>Total Events</td><td>{comparison.run_a.total_events}</td><td>{comparison.run_b.total_events}</td></tr>
                    <tr><td>Tasks Completed</td><td>{comparison.run_a.tasks_completed}</td><td>{comparison.run_b.tasks_completed}</td></tr>
                    <tr><td>Tasks Failed</td><td>{comparison.run_a.tasks_failed}</td><td>{comparison.run_b.tasks_failed}</td></tr>
                    <tr><td>Total Alerts</td><td>{comparison.run_a.total_alerts}</td><td>{comparison.run_b.total_alerts}</td></tr>
                    <tr><td>Bytes Transferred</td><td>{comparison.run_a.bytes_transferred.toLocaleString()} B</td><td>{comparison.run_b.bytes_transferred.toLocaleString()} B</td></tr>
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};