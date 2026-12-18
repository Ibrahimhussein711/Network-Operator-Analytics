import React, { useEffect, useState, useCallback, useRef } from 'react';
import { Sidebar, PageId } from './components/Sidebar';
import { Header, WsConnectionStatus } from './components/Header';
import { EventModal } from './components/EventModal';
import { OverviewPage } from './pages/OverviewPage';
import { C2OperationsPage } from './pages/C2OperationsPage';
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
      if (altRes.status === 'fulfilled') setAlertsData(altRes.value);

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
        />

        <main>
          {currentPage === 'overview' && (
            <OverviewPage
              overview={overview}
              recentEvents={events}
              activeAlerts={alertsData?.active || []}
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

          {currentPage === 'events' && (
            <EventsPage
              events={events}
              onSelectEvent={setSelectedEventModal}
              onRefresh={refreshAllData}
              autoRefresh={autoRefresh}
              onToggleAutoRefresh={setAutoRefresh}
            />
          )}

          {currentPage === 'entities' && <EntitiesPage entities={entities} />}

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
            />
          )}

          {currentPage === 'alerts' && (
            <AlertsPage alertsData={alertsData} onRefresh={refreshAllData} />
          )}

          {currentPage === 'analytics' && (
            <AnalyticsPage
              overview={overview}
              entities={entities}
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
    </div>
  );
};
export default App;
