import React, { useEffect, useState, useCallback, useRef } from 'react';
import { Sidebar, PageId } from './components/Sidebar';
import { Header, WsConnectionStatus } from './components/Header';
import { EventModal } from './components/EventModal';
import { OverviewPage } from './pages/OverviewPage';
import { C2OperationsPage } from './pages/C2OperationsPage';
import { CampaignManagerPage } from './pages/CampaignManagerPage';
import { RunExplorerPage } from './pages/RunExplorerPage';
import { RunComparisonPage } from './pages/RunComparisonPage';
import { EventsPage } from './pages/EventsPage';
import { EntitiesPage } from './pages/EntitiesPage';
import { TopologyPage } from './pages/TopologyPage';
import { MitrePage } from './pages/MitrePage';
import { AlertsPage } from './pages/AlertsPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { ReportsPage } from './pages/ReportsPage';
import { api } from './services/api';
import {
  AlertsResponse,
  AnalyticsOverviewResponse,
  C2ModeResponse,
  CommonEventEnvelope,
  EntitySummary,
} from './types';

export const App: React.FC = () => {
  const [currentPage, setCurrentPage] = useState<PageId>('overview');

  // Health & Mode
  const [isLive, setIsLive] = useState(false);
  const [isReady, setIsReady] = useState(false);
  const [c2Mode, setC2Mode] = useState<C2ModeResponse | null>(null);

  // Scopes
  const [campaigns, setCampaigns] = useState<string[]>([]);
  const [runs, setRuns] = useState<string[]>([]);
  const [selectedCampaign, setSelectedCampaign] = useState<string>('');
  const [selectedRun, setSelectedRun] = useState<string>('');

  // Telemetry data
  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(null);
  const [events, setEvents] = useState<CommonEventEnvelope[]>([]);
  const [entities, setEntities] = useState<EntitySummary[]>([]);
  const [alertsData, setAlertsData] = useState<AlertsResponse | null>(null);

  // Active modal
  const [selectedEventModal, setSelectedEventModal] = useState<CommonEventEnvelope | null>(null);
  const [showGuideModal, setShowGuideModal] = useState(false);

  // Toasts & newly arrived event highlights
  const [toasts, setToasts] = useState<Array<{ id: string; text: string; tone: 'info' | 'warning' | 'error' }>>([]);
  const [newEventIds, setNewEventIds] = useState<Set<string>>(new Set());
  const seenAlertIdsRef = useRef<Set<string>>(new Set());

  const pushToast = useCallback((text: string, tone: 'info' | 'warning' | 'error' = 'info') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev.slice(-3), { id, text, tone }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 5000);
  }, []);

  // Auto-polling & WebSocket live stream
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [wsConnected, setWsConnected] = useState(false);
  const [wsStatus, setWsStatus] = useState<WsConnectionStatus>('disconnected');
  const wsRefreshTimerRef = useRef<number | null>(null);
  const seenEventIdsRef = useRef<Set<string>>(new Set());

  // Fetch campaigns
  const fetchCampaigns = useCallback(async () => {
    try {
      const cList = await api.getCampaigns();
      setCampaigns(cList);
    } catch (e) {
      console.error('Error fetching campaigns:', e);
    }
  }, []);

  // Fetch runs when campaign changes
  useEffect(() => {
    if (selectedCampaign) {
      api.getRuns(selectedCampaign)
        .then((rList) => setRuns(rList))
        .catch(() => setRuns([]));
    } else {
      setRuns([]);
      setSelectedRun('');
    }
  }, [selectedCampaign]);

  // Main data polling
  const refreshAllData = useCallback(async () => {
    try {
      // 1. Health & C2 Mode
      const [liveRes, readyRes, modeRes] = await Promise.allSettled([
        api.getLiveness(),
        api.getReadiness(),
        api.getC2Mode(),
      ]);
      setIsLive(liveRes.status === 'fulfilled' && liveRes.value.status === 'live');
      setIsReady(readyRes.status === 'fulfilled' && readyRes.value.status === 'ready');
      if (modeRes.status === 'fulfilled') setC2Mode(modeRes.value);

      // 2. Telemetry
      const [ovRes, evRes, entRes, altRes] = await Promise.allSettled([
        api.getOverview(selectedCampaign || undefined, selectedRun || undefined),
        api.getEvents({
          campaignId: selectedCampaign || undefined,
          runId: selectedRun || undefined,
          limit: 100,
        }),
        api.getEntities(selectedCampaign || undefined, selectedRun || undefined),
        api.getAlerts(selectedCampaign || undefined, selectedRun || undefined),
      ]);

      if (ovRes.status === 'fulfilled') setOverview(ovRes.value);
      if (evRes.status === 'fulfilled') {
        seenEventIdsRef.current = new Set(evRes.value.map((e) => e.event_id));
        setEvents(evRes.value);
      }
      if (entRes.status === 'fulfilled') setEntities(entRes.value);
      if (altRes.status === 'fulfilled') {
        const nextAlerts = altRes.value;
        const allIncoming = [...nextAlerts.active, ...nextAlerts.historical];
        if (seenAlertIdsRef.current.size > 0) {
          allIncoming.forEach((a) => {
            if (!seenAlertIdsRef.current.has(a.alert_id)) {
              pushToast(`Alert: ${a.alert_type} on ${a.entity_id}`, a.severity === 'critical' ? 'error' : 'warning');
            }
          });
        }
        seenAlertIdsRef.current = new Set(allIncoming.map((a) => a.alert_id));
        setAlertsData(nextAlerts);
      } else {
        pushToast('Failed to refresh alerts telemetry.', 'error');
      }

      // Refresh campaigns list periodically
      fetchCampaigns();
    } catch (e) {
      console.error('Data polling error:', e);
    }
  }, [selectedCampaign, selectedRun, fetchCampaigns]);

  // Initial load
  useEffect(() => {
    refreshAllData();
  }, [refreshAllData]);

  // Auto refresh interval (slower heartbeat when WebSocket is connected)
  useEffect(() => {
    if (!autoRefresh) return;
    const interval = setInterval(refreshAllData, wsConnected ? 15000 : 3000);
    return () => clearInterval(interval);
  }, [autoRefresh, wsConnected, refreshAllData]);

  // Real-time WebSocket stream
  useEffect(() => {
    if (!autoRefresh) {
      setWsConnected(false);
      setWsStatus('disconnected');
      return;
    }

    let cancelled = false;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;

    const connect = () => {
      if (cancelled) return;
      setWsStatus('reconnecting');
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const qs = new URLSearchParams();
      if (selectedCampaign) qs.append('campaign_id', selectedCampaign);
      if (selectedRun) qs.append('run_id', selectedRun);
      const queryStr = qs.toString();
      const wsUrl = `${proto}//${window.location.host}/api/v1/ws/live${queryStr ? `?${queryStr}` : ''}`;

      ws = new WebSocket(wsUrl);

      ws.onopen = () => {
        if (cancelled) return;
        setWsConnected(true);
        setWsStatus('connected');
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send('ping');
          }
        }, 25000);
      };

      ws.onmessage = (evt) => {
        if (cancelled) return;
        try {
          const msg = JSON.parse(evt.data);
          if (msg.kind === 'telemetry_event' && msg.event) {
            const incoming = msg.event as CommonEventEnvelope;
            if (seenEventIdsRef.current.has(incoming.event_id)) {
              return;
            }
            seenEventIdsRef.current.add(incoming.event_id);
            setNewEventIds((prev) => {
              const next = new Set(prev);
              next.add(incoming.event_id);
              return next;
            });
            window.setTimeout(() => {
              setNewEventIds((prev) => {
                const next = new Set(prev);
                next.delete(incoming.event_id);
                return next;
              });
            }, 3000);
            setEvents((prev) => {
              if (prev.some((e) => e.event_id === incoming.event_id)) {
                return prev;
              }
              return [...prev, incoming].slice(-100);
            });

            if (wsRefreshTimerRef.current !== null) {
              window.clearTimeout(wsRefreshTimerRef.current);
            }
            wsRefreshTimerRef.current = window.setTimeout(() => {
              refreshAllData();
            }, 150);
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        if (pingTimer !== null) {
          window.clearInterval(pingTimer);
          pingTimer = null;
        }
        if (!cancelled) {
          setWsConnected(false);
          setWsStatus('reconnecting');
          reconnectTimer = window.setTimeout(connect, 3000);
        }
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();

    return () => {
      cancelled = true;
      setWsConnected(false);
      setWsStatus('disconnected');
      if (pingTimer !== null) window.clearInterval(pingTimer);
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (wsRefreshTimerRef.current !== null) {
        window.clearTimeout(wsRefreshTimerRef.current);
        wsRefreshTimerRef.current = null;
      }
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        ws.close();
      }
    };
  }, [autoRefresh, selectedCampaign, selectedRun, refreshAllData]);

  // Trigger Watchdogs
  const handleTriggerWatchdogs = async () => {
    await api.triggerWatchdogs(selectedCampaign || undefined, selectedRun || undefined);
    await refreshAllData();
  };

  return (
    <div className="app-container">
      <Sidebar
        currentPage={currentPage}
        onSelectPage={setCurrentPage}
        activeAlertCount={alertsData?.total_active || 0}
      />

      <div className="main-content">
        <Header
          campaigns={campaigns}
          runs={runs}
          selectedCampaign={selectedCampaign}
          selectedRun={selectedRun}
          onSelectCampaign={setSelectedCampaign}
          onSelectRun={setSelectedRun}
          isLive={isLive}
          isReady={isReady}
          wsStatus={wsStatus}
          c2Mode={c2Mode}
          onTriggerWatchdogs={handleTriggerWatchdogs}
          onRefresh={refreshAllData}
          onOpenGuide={() => setShowGuideModal(true)}
        />

        <main>
          {currentPage === 'overview' && (
            <OverviewPage
              overview={overview}
              recentEvents={events}
              activeAlerts={alertsData?.active || []}
              selectedCampaign={selectedCampaign}
              selectedRun={selectedRun}
              onSelectEvent={setSelectedEventModal}
              onNavigate={setCurrentPage}
            />
          )}

          {currentPage === 'c2_ops' && (
            <C2OperationsPage
              c2Mode={c2Mode}
              campaigns={campaigns}
              runs={runs}
              selectedCampaign={selectedCampaign}
              selectedRun={selectedRun}
              onSelectCampaign={setSelectedCampaign}
              onSelectRun={setSelectedRun}
              overview={overview}
              events={events}
              entities={entities}
              alertsData={alertsData}
              onSelectEvent={setSelectedEventModal}
              onRefresh={refreshAllData}
            />
          )}

          {currentPage === 'campaigns' && (
            <CampaignManagerPage
              selectedCampaign={selectedCampaign}
              onSelectCampaign={setSelectedCampaign}
              onNavigate={setCurrentPage}
              onRefresh={refreshAllData}
            />
          )}

          {currentPage === 'runs' && (
            <RunExplorerPage
              campaigns={campaigns}
              selectedCampaign={selectedCampaign}
              liveEventCount={overview?.total_events ?? 0}
              onSelectRunScope={(camp, run) => {
                setSelectedCampaign(camp);
                setSelectedRun(run);
              }}
            />
          )}

          {currentPage === 'comparison' && (
            <RunComparisonPage
              campaigns={campaigns}
              selectedCampaign={selectedCampaign}
              onSelectCampaign={setSelectedCampaign}
            />
          )}

          {currentPage === 'events' && (
            <EventsPage
              events={events}
              newEventIds={newEventIds}
              onSelectEvent={setSelectedEventModal}
              onRefresh={refreshAllData}
              autoRefresh={autoRefresh}
              onToggleAutoRefresh={setAutoRefresh}
            />
          )}

          {currentPage === 'entities' && <EntitiesPage entities={entities} events={events} />}

          {currentPage === 'topology' && (
            <TopologyPage
              selectedCampaign={selectedCampaign}
              selectedRun={selectedRun}
            />
          )}

          {currentPage === 'mitre' && (
            <MitrePage
              selectedCampaign={selectedCampaign}
              selectedRun={selectedRun}
              events={events}
              entities={entities}
            />
          )}

          {currentPage === 'alerts' && (
            <AlertsPage alertsData={alertsData} onRefresh={refreshAllData} />
          )}

          {currentPage === 'analytics' && (
            <AnalyticsPage
              overview={overview}
              entities={entities}
              alertsData={alertsData}
              selectedCampaign={selectedCampaign}
              selectedRun={selectedRun}
            />
          )}

          {currentPage === 'reports' && (
            <ReportsPage
              campaigns={campaigns}
              selectedCampaign={selectedCampaign}
              onSelectCampaign={setSelectedCampaign}
            />
          )}
        </main>
      </div>

      <EventModal
        event={selectedEventModal}
        onClose={() => setSelectedEventModal(null)}
      />

      {showGuideModal && (
        <div className="modal-overlay" role="dialog" aria-label="Two-Run Demo Guide" onClick={() => setShowGuideModal(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '580px' }}>
            <div className="modal-header">
              <strong style={{ fontSize: '16px', color: '#fff' }}>Project 07 — Two-Run Demo Guide</strong>
              <button className="btn btn-outline" onClick={() => setShowGuideModal(false)} aria-label="Close guide">
                Close
              </button>
            </div>
            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '10px', color: 'var(--text-muted)' }}>
              <div><strong style={{ color: '#fff' }}>1. Create or Select a Campaign:</strong> Open <em>C2 Operations</em> or <em>Campaign Manager</em> and pick a shared Campaign ID.</div>
              <div><strong style={{ color: '#fff' }}>2. Run 01 — Clean Operations:</strong> Click <em>Start Run</em> on Clean Operations (<code>run-01</code>). Three agents beacon normally, complete tasks, shells, and exfiltration, and stop cleanly with 0 alerts.</div>
              <div><strong style={{ color: '#fff' }}>3. Run 02 — Hostile Operations:</strong> Under the same Campaign, click <em>Start Run</em> on Hostile Operations (<code>run-02</code>) to observe task/shell/exfil failures, silent beacon drop, and Watchdog stall/timeout alerts.</div>
              <div><strong style={{ color: '#fff' }}>4. Analyze & Export:</strong> Inspect <em>Topology</em>, <em>MITRE ATT&amp;CK</em>, <em>Run Explorer</em> swimlanes, <em>Run Comparison</em> (<code>run-01</code> vs <code>run-02</code>), and export the Campaign Report (Markdown, JSON, CSV, or Print/PDF).</div>
            </div>
          </div>
        </div>
      )}

      {toasts.length > 0 && (
        <div className="toast-container" aria-live="polite">
          {toasts.map((t) => (
            <div key={t.id} className={`toast ${t.tone}`}>
              <span>{t.text}</span>
              <button
                onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
                aria-label="Dismiss notification"
                style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', fontWeight: 700 }}
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
export default App;
