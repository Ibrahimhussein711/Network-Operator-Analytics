import {
  AlertsResponse,
  AnalyticsOverviewResponse,
  AttackTopologyResponse,
  C2ModeResponse,
  C2ScenarioRunResponse,
  C2ScenariosResponse,
  CampaignReportResponse,
  CampaignSummaryItem,
  CommonEventEnvelope,
  EntitySummary,
  HealthResponse,
  MitreMatrixResponse,
  RunDetailResponse,
  RunSummaryItem,
  TimelineResponse,
} from '../types';

const API_BASE = '/api/v1';

async function request<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const url = `${API_BASE}${endpoint}`;
  const res = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });

  if (!res.ok) {
    let errorDetail = `Request failed: ${res.status} ${res.statusText}`;
    try {
      const errJson = await res.json();
      if (errJson.detail) {
        errorDetail = typeof errJson.detail === 'string' ? errJson.detail : JSON.stringify(errJson.detail);
      }
    } catch {
      // ignore
    }
    throw new Error(errorDetail);
  }

  return res.json();
}

export const api = {
  // Probes
  getLiveness: () => request<HealthResponse>('/health/live'),
  getReadiness: () => request<HealthResponse>('/health/ready'),

  // Campaigns & Runs
  getCampaigns: () => request<string[]>('/campaigns'),
  getRuns: (campaignId: string) => request<string[]>(`/campaigns/${encodeURIComponent(campaignId)}/runs`),
  getCampaignDetails: (includeArchived = true) =>
    request<CampaignSummaryItem[]>(`/campaigns/details?include_archived=${includeArchived}`),
  createCampaign: (payload: { name: string; description?: string }) =>
    request<CampaignSummaryItem>('/campaigns', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateCampaign: (
    campaignId: string,
    payload: { name?: string; description?: string; status?: 'ACTIVE' | 'COMPLETED' | 'ARCHIVED' }
  ) =>
    request<CampaignSummaryItem>(`/campaigns/${encodeURIComponent(campaignId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  archiveCampaign: (campaignId: string) =>
    request<CampaignSummaryItem>(`/campaigns/${encodeURIComponent(campaignId)}/archive`, {
      method: 'POST',
    }),
  listRuns: (params?: {
    campaignId?: string | null;
    scenarioId?: string | null;
    status?: string | null;
    search?: string | null;
  }) => {
    const sp = new URLSearchParams();
    if (params?.campaignId) sp.append('campaign_id', params.campaignId);
    if (params?.scenarioId) sp.append('scenario_id', params.scenarioId);
    if (params?.status) sp.append('status', params.status);
    if (params?.search) sp.append('search', params.search);
    const qs = sp.toString();
    return request<RunSummaryItem[]>(`/runs${qs ? `?${qs}` : ''}`);
  },
  getRunDetail: (runId: string, campaignId?: string | null) => {
    const qs = campaignId ? `?campaign_id=${encodeURIComponent(campaignId)}` : '';
    return request<RunDetailResponse>(`/runs/${encodeURIComponent(runId)}${qs}`);
  },

  // Analytics Overview
  getOverview: (campaignId?: string | null, runId?: string | null) => {
    const params = new URLSearchParams();
    if (campaignId) params.append('campaign_id', campaignId);
    if (runId) params.append('run_id', runId);
    const qs = params.toString();
    return request<AnalyticsOverviewResponse>(`/analytics/overview${qs ? `?${qs}` : ''}`);
  },

  // Events
  getEvents: (params?: {
    campaignId?: string | null;
    runId?: string | null;
    source?: string | null;
    type?: string | null;
    limit?: number;
    offset?: number;
  }) => {
    const sp = new URLSearchParams();
    if (params?.campaignId) sp.append('campaign_id', params.campaignId);
    if (params?.runId) sp.append('run_id', params.runId);
    if (params?.source) sp.append('source', params.source);
    if (params?.type) sp.append('type', params.type);
    if (params?.limit) sp.append('limit', params.limit.toString());
    if (params?.offset) sp.append('offset', params.offset.toString());
    const qs = sp.toString();
    return request<CommonEventEnvelope[]>(`/events${qs ? `?${qs}` : ''}`);
  },

  getEventById: (eventId: string) => request<CommonEventEnvelope>(`/events/${encodeURIComponent(eventId)}`),

  // Entities
  getEntities: (campaignId?: string | null, runId?: string | null) => {
    const sp = new URLSearchParams();
    if (campaignId) sp.append('campaign_id', campaignId);
    if (runId) sp.append('run_id', runId);
    const qs = sp.toString();
    return request<EntitySummary[]>(`/analytics/entities${qs ? `?${qs}` : ''}`);
  },

  // Alerts
  getAlerts: (campaignId?: string | null, runId?: string | null, severity?: string | null) => {
    const sp = new URLSearchParams();
    if (campaignId) sp.append('campaign_id', campaignId);
    if (runId) sp.append('run_id', runId);
    if (severity) sp.append('severity', severity);
    const qs = sp.toString();
    return request<AlertsResponse>(`/analytics/alerts${qs ? `?${qs}` : ''}`);
  },

  // Campaign Report & Comparison
  getCampaignReport: (campaignId: string) =>
    request<CampaignReportResponse>(`/analytics/campaigns/${encodeURIComponent(campaignId)}/report`),

  compareRuns: (campaignId: string, runA: string, runB: string) =>
    request<any>(
      `/analytics/campaigns/${encodeURIComponent(campaignId)}/compare?run_a=${encodeURIComponent(runA)}&run_b=${encodeURIComponent(runB)}`
    ),
    
  // Operational Intelligence (MITRE Matrix & Attack Topology)
  getMitreMatrix: (campaignId?: string | null, runId?: string | null) => {
    const sp = new URLSearchParams();
    if (campaignId) sp.append('campaign_id', campaignId);
    if (runId) sp.append('run_id', runId);
    const qs = sp.toString();
    return request<MitreMatrixResponse>(`/analytics/mitre${qs ? `?${qs}` : ''}`);
  },

  getTopology: (campaignId?: string | null, runId?: string | null) => {
    const sp = new URLSearchParams();
    if (campaignId) sp.append('campaign_id', campaignId);
    if (runId) sp.append('run_id', runId);
    const qs = sp.toString();
    return request<AttackTopologyResponse>(`/analytics/topology${qs ? `?${qs}` : ''}`);
  },

  getTimeline: (campaignId?: string | null, runId?: string | null, bucketSec = 5) => {
    const sp = new URLSearchParams();
    if (campaignId) sp.append('campaign_id', campaignId);
    if (runId) sp.append('run_id', runId);
    sp.append('bucket_sec', String(bucketSec));
    const qs = sp.toString();
    return request<TimelineResponse>(`/analytics/timeline?${qs}`);
  },

  // Watchdog Trigger
  triggerWatchdogs: (campaignId?: string | null, runId?: string | null) => {
    const sp = new URLSearchParams();
    if (campaignId) sp.append('campaign_id', campaignId);
    if (runId) sp.append('run_id', runId);
    const qs = sp.toString();
    return request<CommonEventEnvelope[]>(`/watchdogs/trigger${qs ? `?${qs}` : ''}`, {
      method: 'POST',
    });
  },

  // C2 Mode & Synthetic Scenarios
  getC2Mode: () => request<C2ModeResponse>('/c2/mode'),
  getC2Scenarios: () => request<C2ScenariosResponse>('/c2/scenarios'),
  resetDemoData: () =>
    request<{ status: string; synthetic_mode: boolean; message: string }>('/c2/reset', {
      method: 'POST',
    }),
  exportCampaignBundle: (campaignId: string) =>
    request<any>(`/campaigns/${encodeURIComponent(campaignId)}/export`),
  importCampaignBundle: (bundle: any) =>
    request<{ status: string; campaign_id: string; runs_imported: number; events_accepted: number }>(
      '/campaigns/import',
      {
        method: 'POST',
        body: JSON.stringify(bundle),
      }
    ),
  runC2Scenario: (
    profile: string,
    params?: {
      campaignId?: string | null;
      runId?: string | null;
      runName?: string | null;
      seed?: number | null;
      speed?: number | null;
      paceSec?: number | null;
    }
  ) => {
    const sp = new URLSearchParams();
    if (params?.campaignId) sp.append('campaign_id', params.campaignId);
    if (params?.runId) sp.append('run_id', params.runId);
    if (params?.runName) sp.append('run_name', params.runName);
    if (params?.seed !== undefined && params?.seed !== null) sp.append('seed', String(params.seed));
    if (params?.speed !== undefined && params?.speed !== null) sp.append('speed', String(params.speed));
    if (params?.paceSec !== undefined && params?.paceSec !== null) sp.append('pace_sec', String(params.paceSec));
    const qs = sp.toString();
    return request<C2ScenarioRunResponse>(
      `/c2/runs/${encodeURIComponent(profile)}/execute${qs ? `?${qs}` : ''}`,
      { method: 'POST' }
    );
  },
};
