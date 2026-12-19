export type EventSource = 'p4_c2' | 'p5_shell' | 'p6_exfil' | 'p7_analytics';
export type EventStatus = 'running' | 'completed' | 'failed' | 'timeout' | 'stalled' | 'pending';
export type EntityType = 'agent' | 'task' | 'session' | 'transfer';
export type Severity = 'warning' | 'critical' | 'info';
export type ProvenanceType = 'simulated' | 'verified_external' | 'unverified_external';

export interface ProvenanceSummary {
  simulated?: number;
  verified_external?: number;
  unverified_external?: number;
}

export interface C2ModeResponse {
  synthetic_mode: boolean;
  mode: 'synthetic' | 'live';
  environment: string;
  trusted_sources_count: number;
  trusted_sources_configured: boolean;
  c2_ingest_endpoint: string;
}

export interface C2ScenarioItem {
  profile: 'clean' | 'hostile' | string;
  run_id: string;
  name: string;
  description: string;
  scenario_id?: string;
  expected_outcome?: string;
}

export interface C2ScenariosResponse {
  synthetic_mode: boolean;
  scenarios: C2ScenarioItem[];
}

export interface C2ScenarioRunResponse {
  status: string;
  profile: string;
  scenario_id: string;
  scenario_name: string;
  campaign_id: string;
  run_id: string;
  run_name?: string | null;
  final_outcome?: string | null;
  is_simulated: boolean;
  provenance: ProvenanceType;
  watchdog_events_emitted?: number;
  total_submitted: number;
  accepted_count: number;
  deduplicated_count: number;
  failed_count: number;
}

export type CampaignStatus = 'ACTIVE' | 'COMPLETED' | 'ARCHIVED';
export type RunStatus = 'CREATED' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';

export interface CampaignSummaryItem {
  campaign_id: string;
  name: string;
  description?: string | null;
  created_at: string;
  updated_at: string;
  status: CampaignStatus;
  is_legacy: boolean;
  run_count: number;
  event_count: number;
  agent_count: number;
  active_alerts: number;
  completed_runs: number;
  failed_runs: number;
  metadata: Record<string, any>;
}

export interface RunSummaryItem {
  run_id: string;
  campaign_id: string;
  scenario_id?: string | null;
  scenario_name?: string | null;
  run_name?: string | null;
  status: RunStatus;
  started_at: string;
  completed_at?: string | null;
  config_snapshot: Record<string, any>;
  final_outcome?: string | null;
  is_legacy: boolean;
  event_count: number;
  agent_count: number;
  task_count: number;
  alert_count: number;
  metadata: Record<string, any>;
}

export interface RunDetailResponse {
  run: RunSummaryItem;
  events: CommonEventEnvelope[];
  entities: Array<{
    entity_id: string;
    entity_type: string;
    parent_id?: string | null;
    current_status: string;
    is_terminal: boolean;
    is_stalled: boolean;
    bytes_transferred_total: number;
    event_count: number;
    first_seen_ts: string;
    last_seen_ts: string;
  }>;
  alerts: Array<{
    alert_id: string;
    alert_type: string;
    severity: string;
    entity_id: string;
    current_status: string;
    is_recovered: boolean;
    is_timeout: boolean;
    first_detected_at: string;
    recovered_at?: string | null;
    timeout_at?: string | null;
    message: string;
  }>;
}

export interface HostInfo {
  host_id: string;
  ip: string;
  hostname?: string;
  role: string;
}

export interface DestinationInfo {
  ip: string;
  hostname?: string;
  port?: number;
  protocol?: string;
  role?: string;
}

export interface TechniqueInfo {
  id: string;
  internal_name: string;
  attack_id: string;
  attack_name: string;
  tactic: string;
}

export interface CorrelationInfo {
  entity_id: string;
  entity_type: EntityType;
  parent_id?: string | null;
}

export interface CommonEventEnvelope {
  event_id: string;
  schema_version: string;
  campaign_id: string;
  run_id: string;
  ts: string;
  received_at?: string | null;
  source: EventSource;
  type: string;
  status: EventStatus;
  host: HostInfo;
  destination?: DestinationInfo | null;
  technique: TechniqueInfo;
  correlation: CorrelationInfo;
  timeout_sec?: number | null;
  bytes_transferred_delta?: number | null;
  details: Record<string, any>;
  metadata: {
    is_simulated: boolean;
    generator: string;
    inferred: boolean;
    provenance?: ProvenanceType | null;
  };
}

export interface EntitySummary {
  entity_id: string;
  entity_type: EntityType;
  parent_id: string | null;
  campaign_id: string;
  run_id: string;
  current_status: EventStatus;
  is_terminal: boolean;
  is_stalled: boolean;
  is_established: boolean;
  timeout_sec: number | null;
  first_seen_ts: string;
  last_seen_ts: string;
  last_received_at: string;
  bytes_transferred_total: number;
  event_count: number;
  is_simulated?: boolean;
  provenance?: ProvenanceType;
}

export interface AnalyticsOverviewResponse {
  timestamp: string;
  campaign_id?: string | null;
  run_id?: string | null;
  total_events: number;
  events_by_source: Record<string, number>;
  events_by_type: Record<string, number>;
  entities: {
    total: number;
    active_agents: number;
    active_tasks: number;
    active_sessions: number;
    active_transfers: number;
  };
  stalled_count: number;
  timeout_count: number;
  provenance_summary?: ProvenanceSummary;
}

export interface AlertItem {
  alert_id: string;
  alert_type: string;
  severity: Severity;
  campaign_id: string;
  run_id: string;
  entity_id: string;
  entity_type: string;
  event_id: string;
  first_detected_at: string;
  last_updated_at: string;
  current_status: 'active' | 'resolved' | 'timed_out';
  is_recovered: boolean;
  recovered_at?: string | null;
  is_timeout: boolean;
  timeout_at?: string | null;
  message: string;
  is_simulated?: boolean;
  provenance?: ProvenanceType;
}

export interface AlertsResponse {
  active: AlertItem[];
  resolved: AlertItem[];
  historical: AlertItem[];
  total_active: number;
  total_resolved: number;
  total_historical: number;
}

export interface CampaignReportResponse {
  campaign_id: string;
  generated_at: string;
  runs: string[];
  total_events: number;
  events_by_source: Record<string, number>;
  events_by_type: Record<string, number>;
  total_agents: number;
  total_tasks: number;
  total_sessions: number;
  total_transfers: number;
  bytes_transferred_total: number;
  stalled_incidents: number;
  timeout_failures: number;
  provenance_summary?: ProvenanceSummary;
  entities: EntitySummary[];
}

export interface HealthResponse {
  status: string;
  timestamp: string;
  storage?: {
    type: string;
    connected: boolean;
    event_count: number;
  };
}

export interface RunMetrics {
  run_id: string;
  total_events: number;
  events_by_source: Record<string, number>;
  events_by_type: Record<string, number>;
  unique_entities: number;
  entities_by_type: Record<string, number>;
  technique_ids: string[];
  completed_entities: number;
  failed_entities: number;
  stalled_entities: number;
  recovered_count: number;
  total_alerts: number;
  bytes_transferred: number;
  duration_sec?: number | null;
  provenance_summary?: ProvenanceSummary;
  unique_agents?: number;
  tasks_completed?: number;
  tasks_failed?: number;
  agent_outcomes?: Record<string, number>;
  beacon_misses?: number;
  timeouts?: number;
  mean_time_to_recovery_sec?: number | null;
  mttr_note?: string;
  host_count?: number;
}

export interface RunComparisonResponse {
  campaign_id: string;
  run_a: RunMetrics;
  run_b: RunMetrics;
  differences: {
    event_count_delta: number;
    unique_entities_delta: number;
    completed_entities_delta: number;
    failed_entities_delta: number;
    stalled_entities_delta: number;
    alerts_delta: number;
    bytes_transferred_delta: number;
    new_techniques_in_run_b: string[];
  };
  generated_at: string;
  provenance_compatible?: boolean;
  provenance_note?: string;
}

export interface MitreTechniqueEntry {
  tactic: string;
  attack_id: string;
  attack_name: string;
  internal_names: string[];
  sources: string[];
  event_count: number;
  entity_count: number;
  real_events: number;
  simulated_events: number;
  status_breakdown: Record<string, number>;
}

export interface MitreTacticGroup {
  tactic: string;
  technique_count: number;
  event_count: number;
  techniques: MitreTechniqueEntry[];
}

export interface MitreMatrixResponse {
  campaign_id?: string | null;
  run_id?: string | null;
  total_events_analyzed: number;
  unique_tactics_count: number;
  unique_techniques_count: number;
  tactics: MitreTacticGroup[];
  techniques: MitreTechniqueEntry[];
}

export interface TopologyNode {
  id: string;
  node_type: 'host' | 'destination' | 'entity';
  label: string;
  host_id?: string;
  ip?: string | null;
  hostname?: string | null;
  role?: string;
  roles_observed?: string[];
  entity_id?: string;
  entity_type?: string;
  parent_id?: string | null;
  status?: EventStatus | string;
  is_stalled?: boolean;
  is_terminal?: boolean;
  bytes_transferred_total?: number;
}

export interface TopologyEdge {
  source: string;
  target: string;
  edge_type: 'runs_on' | 'spawned' | 'network_flow';
  protocols?: string[];
  ports?: number[];
  sources?: string[];
  attack_ids?: string[];
  event_count?: number;
  bytes_transferred?: number;
}

export interface AttackTopologyResponse {
  campaign_id?: string | null;
  run_id?: string | null;
  summary: {
    total_nodes: number;
    total_hosts: number;
    pivot_hosts: string[];
    total_entities: number;
    total_edges: number;
    real_telemetry_events: number;
    simulated_events: number;
  };
  nodes: TopologyNode[];
  edges: TopologyEdge[];
}

export interface TimelineBucket {
  bucket_index: number;
  start_ts: string;
  end_ts: string;
  label: string;
  total: number;
  p4_c2: number;
  p5_shell: number;
  p6_exfil: number;
  p7_analytics: number;
}

export interface TimelineAlertMarker {
  alert_id: string;
  alert_type: string;
  severity: string;
  entity_id: string;
  entity_type: string;
  current_status: string;
  ts: string;
  bucket_index: number;
  message: string;
}

export interface TimelineResponse {
  campaign_id?: string | null;
  run_id?: string | null;
  bucket_sec: number;
  effective_bucket_sec: number;
  start_ts?: string | null;
  end_ts?: string | null;
  total_events: number;
  buckets: TimelineBucket[];
  alert_markers: TimelineAlertMarker[];
}