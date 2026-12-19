import React, { useEffect, useState } from 'react';
import {
  BarChart3,
  Monitor,
  ClipboardCheck,
  Share2,
  ArrowLeftRight,
  AlertTriangle,
  XCircle,
  ArrowRight,
  TrendingUp,
  CheckCircle2,
  Activity,
  Play,
} from 'lucide-react';
import { AnalyticsOverviewResponse, CommonEventEnvelope, AlertItem, TimelineResponse } from '../types';
import { api } from '../services/api';

interface OverviewPageProps {
  overview: AnalyticsOverviewResponse | null;
  recentEvents: CommonEventEnvelope[];
  activeAlerts: AlertItem[];
  selectedCampaign?: string;
  selectedRun?: string;
  onSelectEvent: (event: CommonEventEnvelope) => void;
  onNavigate: (page: any) => void;
}

export const OverviewPage: React.FC<OverviewPageProps> = ({
  overview,
  recentEvents,
  activeAlerts,
  selectedCampaign,
  selectedRun,
  onSelectEvent,
  onNavigate,
}) => {
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);
  const [hoveredBucket, setHoveredBucket] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getTimeline(selectedCampaign || undefined, selectedRun || undefined, 5)
      .then((res) => {
        if (active) setTimeline(res);
      })
      .catch(() => {
        if (active) setTimeline(null);
      });
    return () => {
      active = false;
    };
  }, [selectedCampaign, selectedRun, overview?.total_events, activeAlerts.length]);
  // Real live telemetry values from backend (defaults to 0 when starting fresh)
  const totalEvents = overview?.total_events ?? 0;
  const activeAgents = overview?.entities.active_agents ?? 0;
  const activeTasks = overview?.entities.active_tasks ?? 0;
  const activeSessions = overview?.entities.active_sessions ?? 0;
  const activeTransfers = overview?.entities.active_transfers ?? 0;
  const stalledCount = overview?.stalled_count ?? 0;
  const timeoutCount = overview?.timeout_count ?? 0;

  const kpis = [
    {
      title: 'Total Events',
      value: totalEvents,
      icon: BarChart3,
      trend: totalEvents > 0 ? '+100%' : '0%',
      trendUp: totalEvents > 0,
      iconBg: 'rgba(58, 134, 255, 0.15)',
      iconColor: '#3a86ff',
      glow: 'rgba(58, 134, 255, 0.3)',
    },
    {
      title: 'Active Agents',
      value: activeAgents,
      icon: Monitor,
      trend: activeAgents > 0 ? '+Active' : 'Idle',
      trendUp: activeAgents > 0,
      iconBg: 'rgba(16, 185, 129, 0.15)',
      iconColor: '#10b981',
      glow: 'rgba(16, 185, 129, 0.3)',
    },
    {
      title: 'Active Tasks',
      value: activeTasks,
      icon: ClipboardCheck,
      trend: activeTasks > 0 ? '+Active' : 'Idle',
      trendUp: activeTasks > 0,
      iconBg: 'rgba(255, 183, 3, 0.15)',
      iconColor: '#ffb703',
      glow: 'rgba(255, 183, 3, 0.3)',
    },
    {
      title: 'Active Sessions',
      value: activeSessions,
      icon: Share2,
      trend: activeSessions > 0 ? '+Active' : 'Idle',
      trendUp: activeSessions > 0,
      iconBg: 'rgba(168, 85, 247, 0.15)',
      iconColor: '#a855f7',
      glow: 'rgba(168, 85, 247, 0.3)',
    },
    {
      title: 'Active Transfers',
      value: activeTransfers,
      icon: ArrowLeftRight,
      trend: activeTransfers > 0 ? '+Active' : 'Idle',
      trendUp: activeTransfers > 0,
      iconBg: 'rgba(0, 245, 212, 0.15)',
      iconColor: '#00f5d4',
      glow: 'rgba(0, 245, 212, 0.3)',
    },
    {
      title: 'Stalled Entities',
      value: stalledCount,
      icon: AlertTriangle,
      trend: stalledCount > 0 ? `Alert` : 'Normal',
      trendUp: false,
      iconBg: 'rgba(255, 183, 3, 0.18)',
      iconColor: '#fbbf24',
      glow: 'rgba(255, 183, 3, 0.4)',
    },
    {
      title: 'Timeout Failures',
      value: timeoutCount,
      icon: XCircle,
      trend: timeoutCount > 0 ? `Failed` : 'Normal',
      trendUp: false,
      iconBg: 'rgba(239, 35, 60, 0.2)',
      iconColor: '#ef233c',
      glow: 'rgba(239, 35, 60, 0.4)',
    },
  ];

  // Real source distribution
  const sources = overview?.events_by_source || {};
  const p4Count = sources['p4_c2'] || 0;
  const p5Count = sources['p5_shell'] || 0;
  const p6Count = sources['p6_exfil'] || 0;
  const sumSources = p4Count + p5Count + p6Count;

  const p4Pct = sumSources > 0 ? Math.round((p4Count / sumSources) * 100) : 0;
  const p5Pct = sumSources > 0 ? Math.round((p5Count / sumSources) * 100) : 0;
  const p6Pct = sumSources > 0 ? Math.max(0, 100 - p4Pct - p5Pct) : 0;

  // Format Total display for Donut
  const formattedDonutTotal =
    totalEvents >= 1000 ? `${(totalEvents / 1000).toFixed(1)}K` : totalEvents.toString();

  // Compute dynamic timeline buckets from recentEvents (or default smooth guide when active)
  const hasEvents = recentEvents.length > 0;

  return (
    <div className="page-container">
      {/* 1. TOP ROW OF 7 FROSTED GLASS KPI CARDS (OPTION 2 EXACT) */}
      <div className="kpi-row-7">
        {kpis.map((k, i) => {
          const Icon = k.icon;
          return (
            <div key={i} className="kpi-glass-card">
              <div className="kpi-card-header">
                <div
                  className="kpi-icon-container"
                  style={{
                    backgroundColor: k.iconBg,
                    boxShadow: `0 0 12px ${k.glow}`,
                  }}
                >
                  <Icon size={17} color={k.iconColor} />
                </div>
                <div className="kpi-meta">
                  <span className="kpi-title-text">{k.title}</span>
                  <span className="kpi-value-text">{k.value.toLocaleString()}</span>
                </div>
              </div>
              <div className={`kpi-trend ${k.trendUp ? '' : 'kpi-trend-neutral'}`}>
                {k.trendUp && <TrendingUp size={12} />}
                <span>{k.trend}</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* 2. OPTION 2 MIDDLE SECTION: 3 FROSTED PANELS */}
      <div className="overview-panels-grid">
        {/* PANEL 1: REAL TIME-BUCKETED TELEMETRY TIMELINE */}
        <div className="glass-card" style={{ display: 'flex', flexDirection: 'column' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '8px',
              marginBottom: '12px',
            }}
          >
            <div>
              <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#ffffff' }}>
                Telemetry Timeline
              </h3>
              {timeline && timeline.buckets.length > 0 && (
                <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                  {timeline.effective_bucket_sec}s buckets · {timeline.total_events} events · {timeline.alert_markers.length} alert markers
                </div>
              )}
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', fontSize: '11px', fontWeight: 600, flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#3a86ff' }} />
                <span style={{ color: 'var(--text-muted)' }}>P4 C2</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#b5179e' }} />
                <span style={{ color: 'var(--text-muted)' }}>P5 Shell</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#00f5d4' }} />
                <span style={{ color: 'var(--text-muted)' }}>P6 Exfil</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#f59e0b' }} />
                <span style={{ color: 'var(--text-muted)' }}>P7</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                <span style={{ width: '8px', height: '8px', transform: 'rotate(45deg)', background: '#ef4444' }} />
                <span style={{ color: 'var(--text-muted)' }}>Alert</span>
              </div>
            </div>
          </div>

          <div style={{ position: 'relative', width: '100%', height: '220px', marginTop: '6px' }}>
            {!hasEvents || !timeline || timeline.buckets.length === 0 ? (
              <div
                style={{
                  height: '100%',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                  color: 'var(--text-dim)',
                  gap: '8px',
                }}
              >
                <Activity size={28} style={{ opacity: 0.4 }} />
                <div style={{ fontSize: '13px', fontWeight: 500 }}>No telemetry stream recorded yet.</div>
                <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                  Navigate to C2 Operations to start Clean Operations or Hostile Operations.
                </div>
              </div>
            ) : (() => {
              const buckets = timeline.buckets;
              const maxY = Math.max(
                4,
                ...buckets.map((b) => Math.max(b.p4_c2, b.p5_shell, b.p6_exfil, b.p7_analytics, b.total))
              );
              const leftX = 38;
              const rightX = 524;
              const topY = 18;
              const bottomY = 152;
              const plotW = rightX - leftX;
              const plotH = bottomY - topY;
              const getX = (idx: number) =>
                buckets.length === 1 ? leftX + plotW / 2 : leftX + (idx / (buckets.length - 1)) * plotW;
              const getY = (val: number) => bottomY - (val / maxY) * plotH;

              const buildPoints = (key: 'p4_c2' | 'p5_shell' | 'p6_exfil' | 'p7_analytics') =>
                buckets.map((b, i) => `${getX(i).toFixed(1)},${getY(b[key]).toFixed(1)}`).join(' ');

              const yTicks = [maxY, Math.round(maxY * 0.66), Math.round(maxY * 0.33), 0];
              const xTickIndices =
                buckets.length <= 5
                  ? buckets.map((_, i) => i)
                  : [0, Math.floor((buckets.length - 1) * 0.25), Math.floor((buckets.length - 1) * 0.5), Math.floor((buckets.length - 1) * 0.75), buckets.length - 1];

              const hovered = hoveredBucket !== null ? buckets[hoveredBucket] : null;
              const hoveredAlerts = hoveredBucket !== null ? timeline.alert_markers.filter((m) => m.bucket_index === hoveredBucket) : [];

              return (
                <>
                  <svg viewBox="0 0 540 180" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
                    {yTicks.map((val, idx) => {
                      const y = getY(val);
                      return (
                        <g key={idx}>
                          <text x="30" y={y + 3} fill="#64748b" fontSize="10" fontFamily="JetBrains Mono, monospace" textAnchor="end">
                            {val}
                          </text>
                          <line x1={leftX} y1={y} x2={rightX} y2={y} stroke="rgba(255, 255, 255, 0.06)" strokeDasharray="4 4" />
                        </g>
                      );
                    })}

                    {xTickIndices.map((idx) => (
                      <text
                        key={idx}
                        x={getX(idx)}
                        y="172"
                        fill="#64748b"
                        fontSize="9"
                        fontFamily="JetBrains Mono, monospace"
                        textAnchor="middle"
                      >
                        {buckets[idx].label}
                      </text>
                    ))}

                    <polyline fill="none" stroke="#3a86ff" strokeWidth="2.2" points={buildPoints('p4_c2')} />
                    <polyline fill="none" stroke="#b5179e" strokeWidth="2.2" points={buildPoints('p5_shell')} />
                    <polyline fill="none" stroke="#00f5d4" strokeWidth="2.2" points={buildPoints('p6_exfil')} />
                    <polyline fill="none" stroke="#f59e0b" strokeWidth="1.8" strokeDasharray="3 2" points={buildPoints('p7_analytics')} />

                    {buckets.map((b, i) => (
                      <g key={b.bucket_index}>
                        <circle cx={getX(i)} cy={getY(b.p4_c2)} r={hoveredBucket === i ? 4 : 2.2} fill="#3a86ff" />
                        <circle cx={getX(i)} cy={getY(b.p5_shell)} r={hoveredBucket === i ? 4 : 2.2} fill="#b5179e" />
                        <circle cx={getX(i)} cy={getY(b.p6_exfil)} r={hoveredBucket === i ? 4 : 2.2} fill="#00f5d4" />
                        <rect
                          x={getX(i) - Math.max(8, plotW / Math.max(buckets.length, 2) / 2)}
                          y={topY}
                          width={Math.max(16, plotW / Math.max(buckets.length, 2))}
                          height={plotH}
                          fill="transparent"
                          style={{ cursor: 'crosshair' }}
                          onMouseEnter={() => setHoveredBucket(i)}
                          onMouseLeave={() => setHoveredBucket(null)}
                        />
                      </g>
                    ))}

                    {timeline.alert_markers.map((m, idx) => {
                      const mx = getX(m.bucket_index);
                      const my = topY + 6 + (idx % 3) * 10;
                      const color = m.severity === 'critical' ? '#ef4444' : '#f59e0b';
                      return (
                        <g key={m.alert_id}>
                          <line x1={mx} y1={topY} x2={mx} y2={bottomY} stroke={color} strokeOpacity="0.35" strokeDasharray="2 2" />
                          <polygon points={`${mx},${my - 5} ${mx + 5},${my} ${mx},${my + 5} ${mx - 5},${my}`} fill={color} stroke="#0f172a" strokeWidth="1" />
                        </g>
                      );
                    })}
                  </svg>
                  {hovered && (
                    <div
                      style={{
                        position: 'absolute',
                        top: 4,
                        right: 8,
                        background: 'rgba(15, 23, 42, 0.92)',
                        border: '1px solid var(--border-glass-bright)',
                        borderRadius: '8px',
                        padding: '6px 10px',
                        fontSize: '11px',
                        pointerEvents: 'none',
                      }}
                    >
                      <div style={{ fontWeight: 700, color: '#fff' }}>{hovered.label} ({hovered.total} events)</div>
                      <div style={{ color: 'var(--text-muted)' }}>
                        P4: {hovered.p4_c2} · P5: {hovered.p5_shell} · P6: {hovered.p6_exfil} · P7: {hovered.p7_analytics}
                      </div>
                      {hoveredAlerts.length > 0 && (
                        <div style={{ color: '#fca5a5', marginTop: '2px' }}>
                          Alerts: {hoveredAlerts.map((a) => `${a.alert_type} (${a.entity_id})`).join(', ')}
                        </div>
                      )}
                    </div>
                  )}
                </>
              );
            })()}
          </div>
        </div>

        {/* PANEL 2: EVENT SOURCES (CONCENTRIC GLOWING DONUT CHART) */}
        <div className="glass-card" style={{ display: 'flex', flexDirection: 'column' }}>
          <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#ffffff', marginBottom: '16px' }}>
            Event Sources
          </h3>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-around',
              flex: 1,
            }}
          >
            {/* SVG Donut */}
            <div style={{ position: 'relative', width: '130px', height: '130px' }}>
              <svg viewBox="0 0 100 100" style={{ transform: 'rotate(-90deg)', width: '100%', height: '100%' }}>
                {/* Background Ring */}
                <circle
                  cx="50"
                  cy="50"
                  r="38"
                  fill="transparent"
                  stroke="rgba(255, 255, 255, 0.05)"
                  strokeWidth="12"
                />
                {sumSources > 0 && (
                  <>
                    {/* P4 Segment */}
                    <circle
                      cx="50"
                      cy="50"
                      r="38"
                      fill="transparent"
                      stroke="#ffb703"
                      strokeWidth="12"
                      strokeDasharray={`${p4Pct * 2.38} 238`}
                      strokeDashoffset="0"
                    />
                    {/* P5 Segment */}
                    <circle
                      cx="50"
                      cy="50"
                      r="38"
                      fill="transparent"
                      stroke="#b5179e"
                      strokeWidth="12"
                      strokeDasharray={`${p5Pct * 2.38} 238`}
                      strokeDashoffset={`-${p4Pct * 2.38}`}
                    />
                    {/* P6 Segment */}
                    <circle
                      cx="50"
                      cy="50"
                      r="38"
                      fill="transparent"
                      stroke="#00f5d4"
                      strokeWidth="12"
                      strokeDasharray={`${p6Pct * 2.38} 238`}
                      strokeDashoffset={`-${(p4Pct + p5Pct) * 2.38}`}
                    />
                  </>
                )}
              </svg>
              {/* Donut Center Text */}
              <div
                style={{
                  position: 'absolute',
                  inset: 0,
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <div style={{ fontSize: '18px', fontWeight: 800, color: '#ffffff', fontFamily: 'JetBrains Mono, monospace' }}>
                  {formattedDonutTotal}
                </div>
                <div style={{ fontSize: '10px', color: 'var(--text-muted)', fontWeight: 600 }}>
                  Total
                </div>
              </div>
            </div>

            {/* Legend on Right Side */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#ffb703' }} />
                <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-main)', width: '22px' }}>P4</span>
                <span style={{ fontSize: '12px', fontFamily: 'JetBrains Mono', color: 'var(--text-muted)' }}>
                  {p4Pct}%
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#b5179e' }} />
                <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-main)', width: '22px' }}>P5</span>
                <span style={{ fontSize: '12px', fontFamily: 'JetBrains Mono', color: 'var(--text-muted)' }}>
                  {p5Pct}%
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#00f5d4' }} />
                <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-main)', width: '22px' }}>P6</span>
                <span style={{ fontSize: '12px', fontFamily: 'JetBrains Mono', color: 'var(--text-muted)' }}>
                  {p6Pct}%
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* PANEL 3: RECENT ALERTS (100% REAL LIVE DATA) */}
        <div className="glass-card" style={{ display: 'flex', flexDirection: 'column' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              marginBottom: '16px',
            }}
          >
            <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#ffffff' }}>
              Recent Alerts
            </h3>
            <button
              onClick={() => onNavigate('alerts')}
              style={{
                background: 'transparent',
                border: 'none',
                color: '#60a5fa',
                fontSize: '11px',
                fontWeight: 600,
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '4px',
              }}
            >
              <span>View All</span>
              <ArrowRight size={12} />
            </button>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', flex: 1, justifyContent: 'center' }}>
            {activeAlerts.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '24px 12px', color: 'var(--text-muted)' }}>
                <CheckCircle2 size={30} color="#10b981" style={{ margin: '0 auto 8px' }} />
                <div style={{ fontWeight: 600, color: '#f8fafc', fontSize: '13px' }}>No Active Alerts</div>
                <div style={{ fontSize: '11px', color: 'var(--text-dim)', marginTop: '4px' }}>
                  All entity heartbeats and sessions operating normally.
                </div>
              </div>
            ) : (
              activeAlerts.slice(0, 3).map((a, idx) => {
                const isCrit = a.severity === 'critical';
                const isMed = a.severity === 'warning';
                const badgeClass = isCrit
                  ? 'glass-badge-critical'
                  : isMed
                  ? 'glass-badge-medium'
                  : 'glass-badge-info';
                const badgeLabel = isCrit ? 'Critical' : isMed ? 'Medium' : 'Info';
                const dotColor = isCrit ? '#ef233c' : isMed ? '#ffb703' : '#3a86ff';

                return (
                  <div
                    key={idx}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      padding: '10px 12px',
                      borderRadius: '10px',
                      background: 'rgba(255, 255, 255, 0.03)',
                      border: '1px solid rgba(255, 255, 255, 0.05)',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                      <span
                        style={{
                          width: '7px',
                          height: '7px',
                          borderRadius: '50%',
                          backgroundColor: dotColor,
                          boxShadow: `0 0 6px ${dotColor}`,
                        }}
                      />
                      <div>
                        <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-main)' }}>
                          {a.message || `${a.alert_type} - ${a.entity_id}`}
                        </div>
                        <div style={{ fontSize: '10px', color: 'var(--text-dim)', marginTop: '2px' }}>
                          {new Date(a.last_updated_at).toLocaleTimeString()}
                        </div>
                      </div>
                    </div>

                    <span className={`glass-badge ${badgeClass}`}>{badgeLabel}</span>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* 3. RECENT EVENTS STREAM (FILTERABLE LIVE TABLE) */}
      <div className="glass-card" style={{ marginTop: '20px' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            marginBottom: '16px',
          }}
        >
          <div>
            <h3 style={{ fontSize: '15px', fontWeight: 700, color: '#ffffff' }}>
              Operational Event Stream
            </h3>
            <p style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
              Canonical normalized events correlated across C2, Shell, and Covert Channels. Click any event to inspect.
            </p>
          </div>
          <button
            className="btn btn-outline"
            style={{ fontSize: '11px', padding: '6px 12px' }}
            onClick={() => onNavigate('events')}
          >
            <span>Open Live Event Explorer</span>
            <ArrowRight size={13} />
          </button>
        </div>

        <div className="table-container">
          <table>
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Source</th>
                <th>Event Type</th>
                <th>Status</th>
                <th>Entity ID</th>
                <th>Technique</th>
                <th>Campaign</th>
                <th>Run</th>
              </tr>
            </thead>
            <tbody>
              {recentEvents.length === 0 ? (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', color: 'var(--text-dim)', padding: '36px' }}>
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px' }}>
                      <Activity size={24} style={{ opacity: 0.5 }} />
                      <div>No events captured in this scope.</div>
                      <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                        Navigate to C2 Operations to run Clean Operations or Hostile Operations.
                      </div>
                    </div>
                  </td>
                </tr>
              ) : (
                recentEvents.slice(0, 10).map((ev) => (
                  <tr
                    key={ev.event_id}
                    onClick={() => onSelectEvent(ev)}
                    style={{ cursor: 'pointer' }}
                    title="Click to view canonical payload"
                  >
                    <td className="font-mono" style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                      {new Date(ev.ts).toLocaleTimeString()}
                    </td>
                    <td>
                      <span className={`badge badge-${ev.source.split('_')[0]}`}>
                        {ev.source.split('_')[0].toUpperCase()}
                      </span>
                    </td>
                    <td style={{ fontWeight: 600 }}>{ev.type}</td>
                    <td>
                      <span className={`badge badge-status-${ev.status}`}>{ev.status}</span>
                    </td>
                    <td className="font-mono" style={{ fontSize: '11px' }}>
                      {ev.correlation.entity_id}
                    </td>
                    <td style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                      {ev.technique.attack_id}
                    </td>
                    <td className="font-mono" style={{ fontSize: '11px' }}>
                      {ev.campaign_id}
                    </td>
                    <td className="font-mono" style={{ fontSize: '11px' }}>
                      {ev.run_id}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
