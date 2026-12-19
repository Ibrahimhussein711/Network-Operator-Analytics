"""
Analytics and campaign discovery endpoints for Project 07 Red Analytics.
Provides high-level operational statistics, entity inspectors, and campaign summaries.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict

from api.dependencies import (
    get_event_repository,
    get_lifecycle_tracker,
    get_system_clock,
    get_watchdog_engine,
)
from api.storage.interface import IEventRepository
from engine.clock import IClock
from engine.tracker import LifecycleTracker, EntityState
from engine.watchdog import WatchdogEngine
from engine.intelligence import build_attack_topology, build_mitre_matrix
from models.base import resolve_event_provenance
from models.envelope import CommonEventEnvelope
from api.ws import live_stream

router = APIRouter(prefix="", tags=["Analytics & Reporting"])


class EntitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str
    entity_type: str
    parent_id: Optional[str]
    campaign_id: str
    run_id: str
    current_status: str
    is_terminal: bool
    is_stalled: bool
    is_established: bool
    timeout_sec: Optional[float]
    first_seen_ts: datetime
    last_seen_ts: datetime
    last_received_at: datetime
    bytes_transferred_total: int
    event_count: int
    is_simulated: bool = True
    provenance: str = "simulated"


class AnalyticsOverviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    timestamp: datetime
    campaign_id: Optional[str] = None
    run_id: Optional[str] = None
    total_events: int
    events_by_source: Dict[str, int]
    events_by_type: Dict[str, int]
    entities: Dict[str, int]
    stalled_count: int
    timeout_count: int
    provenance_summary: Dict[str, int] = {}


class AlertItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alert_id: str
    alert_type: str
    severity: str
    campaign_id: str
    run_id: str
    entity_id: str
    entity_type: str
    event_id: str
    first_detected_at: datetime
    last_updated_at: datetime
    current_status: str
    is_recovered: bool
    recovered_at: Optional[datetime]
    is_timeout: bool
    timeout_at: Optional[datetime]
    message: str
    is_simulated: bool = True
    provenance: str = "simulated"


class AlertsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: List[AlertItem]
    resolved: List[AlertItem]
    historical: List[AlertItem]
    total_active: int
    total_resolved: int
    total_historical: int


class RunMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    total_events: int
    events_by_source: Dict[str, int]
    events_by_type: Dict[str, int]
    unique_entities: int
    entities_by_type: Dict[str, int]
    technique_ids: List[str]
    completed_entities: int
    failed_entities: int
    stalled_entities: int
    recovered_count: int
    total_alerts: int
    bytes_transferred: int
    duration_sec: Optional[float]
    provenance_summary: Dict[str, int] = {}
    unique_agents: int = 0
    tasks_completed: int = 0
    tasks_failed: int = 0
    agent_outcomes: Dict[str, int] = {}
    beacon_misses: int = 0
    timeouts: int = 0
    mean_time_to_recovery_sec: Optional[float] = None
    mttr_note: str = "N/A (no recovered alerts in this run)"
    host_count: int = 0


class RunComparisonResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    campaign_id: str
    run_a: RunMetrics
    run_b: RunMetrics
    differences: Dict[str, Any]
    generated_at: datetime
    provenance_compatible: bool = True
    provenance_note: str = ""


class CampaignReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    campaign_id: str
    generated_at: datetime
    runs: List[str]
    total_events: int
    events_by_source: Dict[str, int]
    events_by_type: Dict[str, int]
    total_agents: int
    total_tasks: int
    total_sessions: int
    total_transfers: int
    bytes_transferred_total: int
    stalled_incidents: int
    timeout_failures: int
    provenance_summary: Dict[str, int] = {}
    entities: List[EntitySummary]


def _summarize_provenance(events: List[CommonEventEnvelope]) -> Dict[str, int]:
    counts = {"simulated": 0, "verified_external": 0, "unverified_external": 0}
    for ev in events:
        prov = resolve_event_provenance(
            is_simulated=ev.metadata.is_simulated,
            generator=ev.metadata.generator,
            explicit_provenance=ev.metadata.provenance,
        ).value
        counts[prov] = counts.get(prov, 0) + 1
    return counts


# ==============================================================================
# CAMPAIGN AND RUN DISCOVERY
# ==============================================================================

@router.get("/campaigns", response_model=List[str], summary="List distinct campaigns")
def list_campaigns(
    repo: IEventRepository = Depends(get_event_repository),
) -> List[str]:
    """Returns all campaign IDs present in event storage."""
    return repo.get_campaigns()


@router.get(
    "/campaigns/{campaign_id}/runs",
    response_model=List[str],
    summary="List runs for campaign",
)
def list_runs(
    campaign_id: str,
    repo: IEventRepository = Depends(get_event_repository),
) -> List[str]:
    """Returns all run IDs for the specified campaign."""
    return repo.get_runs(campaign_id)


# ==============================================================================
# ANALYTICS OVERVIEW
# ==============================================================================

@router.get(
    "/analytics/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Get operational overview analytics",
)
def get_analytics_overview(
    campaign_id: Optional[str] = Query(None, description="Optional campaign scope"),
    run_id: Optional[str] = Query(None, description="Optional run scope"),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> AnalyticsOverviewResponse:
    """Calculates operational metrics across sources, types, and entity lifecycles."""
    events = repo.query_events(
        campaign_id=campaign_id,
        run_id=run_id,
        limit=10000,
    )

    source_counter = Counter(ev.source for ev in events)
    type_counter = Counter(ev.type for ev in events)

    entities = tracker.get_all_entities(campaign_id=campaign_id, run_id=run_id)

    stalled_count = sum(1 for e in entities if e.is_stalled)
    timeout_count = sum(1 for e in entities if e.current_status == "timeout")

    active_agents = sum(1 for e in entities if e.entity_type == "agent" and not e.is_terminal)
    active_tasks = sum(1 for e in entities if e.entity_type == "task" and not e.is_terminal)
    active_sessions = sum(1 for e in entities if e.entity_type == "session" and not e.is_terminal)
    active_transfers = sum(1 for e in entities if e.entity_type == "transfer" and not e.is_terminal)

    return AnalyticsOverviewResponse(
        timestamp=datetime.now(timezone.utc),
        campaign_id=campaign_id,
        run_id=run_id,
        total_events=len(events),
        events_by_source=dict(source_counter),
        events_by_type=dict(type_counter),
        entities={
            "total": len(entities),
            "active_agents": active_agents,
            "active_tasks": active_tasks,
            "active_sessions": active_sessions,
            "active_transfers": active_transfers,
        },
        stalled_count=stalled_count,
        timeout_count=timeout_count,
        provenance_summary=_summarize_provenance(events),
    )


# ==============================================================================
# ENTITY STATE INSPECTOR
# ==============================================================================

@router.get(
    "/analytics/entities",
    response_model=List[EntitySummary],
    summary="Inspect tracked entity states",
)
def get_entities(
    campaign_id: Optional[str] = Query(None),
    run_id: Optional[str] = Query(None),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> List[EntitySummary]:
    """Returns detailed state summaries of tracked entities."""
    entities = tracker.get_all_entities(campaign_id=campaign_id, run_id=run_id)
    return [
        EntitySummary(
            entity_id=e.entity_id,
            entity_type=e.entity_type,
            parent_id=e.parent_id,
            campaign_id=e.campaign_id,
            run_id=e.run_id,
            current_status=e.current_status,
            is_terminal=e.is_terminal,
            is_stalled=e.is_stalled,
            is_established=e.is_established,
            timeout_sec=e.timeout_sec,
            first_seen_ts=e.first_seen_ts,
            last_seen_ts=e.last_seen_ts,
            last_received_at=e.last_received_at,
            bytes_transferred_total=e.bytes_transferred_total,
            event_count=len(e.history_event_ids),
            is_simulated=e.is_simulated,
            provenance=e.provenance,
        )
        for e in entities
    ]


# ==============================================================================
# CAMPAIGN REPORT
# ==============================================================================

@router.get(
    "/analytics/campaigns/{campaign_id}/report",
    response_model=CampaignReportResponse,
    summary="Generate comprehensive campaign report",
)
def get_campaign_report(
    campaign_id: str,
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> CampaignReportResponse:
    """Generates an executive campaign report summarizing events, entities, and outcomes."""
    runs = repo.get_runs(campaign_id)
    events = repo.query_events(campaign_id=campaign_id, limit=10000)
    entities = tracker.get_all_entities(campaign_id=campaign_id)

    source_counter = Counter(ev.source for ev in events)
    type_counter = Counter(ev.type for ev in events)

    total_agents = sum(1 for e in entities if e.entity_type == "agent")
    total_tasks = sum(1 for e in entities if e.entity_type == "task")
    total_sessions = sum(1 for e in entities if e.entity_type == "session")
    total_transfers = sum(1 for e in entities if e.entity_type == "transfer")
    bytes_transferred = sum(e.bytes_transferred_total for e in entities)

    stalled_incidents = sum(1 for e in entities if e.is_stalled)
    timeout_failures = sum(1 for e in entities if e.current_status == "timeout")

    entity_summaries = [
        EntitySummary(
            entity_id=e.entity_id,
            entity_type=e.entity_type,
            parent_id=e.parent_id,
            campaign_id=e.campaign_id,
            run_id=e.run_id,
            current_status=e.current_status,
            is_terminal=e.is_terminal,
            is_stalled=e.is_stalled,
            is_established=e.is_established,
            timeout_sec=e.timeout_sec,
            first_seen_ts=e.first_seen_ts,
            last_seen_ts=e.last_seen_ts,
            last_received_at=e.last_received_at,
            bytes_transferred_total=e.bytes_transferred_total,
            event_count=len(e.history_event_ids),
            is_simulated=e.is_simulated,
            provenance=e.provenance,
        )
        for e in entities
    ]

    return CampaignReportResponse(
        campaign_id=campaign_id,
        generated_at=datetime.now(timezone.utc),
        runs=runs,
        total_events=len(events),
        events_by_source=dict(source_counter),
        events_by_type=dict(type_counter),
        total_agents=total_agents,
        total_tasks=total_tasks,
        total_sessions=total_sessions,
        total_transfers=total_transfers,
        bytes_transferred_total=bytes_transferred,
        stalled_incidents=stalled_incidents,
        timeout_failures=timeout_failures,
        provenance_summary=_summarize_provenance(events),
        entities=entity_summaries,
    )


# ==============================================================================
# ALERTS CENTER
# ==============================================================================

@router.get(
    "/analytics/alerts",
    response_model=AlertsResponse,
    summary="Get categorized alerts (active, resolved, historical)",
)
def get_alerts(
    campaign_id: Optional[str] = Query(None, description="Optional campaign filter"),
    run_id: Optional[str] = Query(None, description="Optional run filter"),
    severity: Optional[str] = Query(None, description="Optional severity filter (warning, critical)"),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> AlertsResponse:
    """Returns active, resolved, and historical alerts across entities."""
    raw_alerts = tracker.get_alerts(
        campaign_id=campaign_id,
        run_id=run_id,
        severity=severity,
    )

    alert_items = [
        AlertItem(
            alert_id=a.alert_id,
            alert_type=a.alert_type,
            severity=a.severity,
            campaign_id=a.campaign_id,
            run_id=a.run_id,
            entity_id=a.entity_id,
            entity_type=a.entity_type,
            event_id=a.event_id,
            first_detected_at=a.first_detected_at,
            last_updated_at=a.last_updated_at,
            current_status=a.current_status,
            is_recovered=a.is_recovered,
            recovered_at=a.recovered_at,
            is_timeout=a.is_timeout,
            timeout_at=a.timeout_at,
            message=a.message,
            is_simulated=a.is_simulated,
            provenance=a.provenance,
        )
        for a in raw_alerts
    ]

    active = [a for a in alert_items if a.current_status == "active"]
    resolved = [a for a in alert_items if a.current_status == "resolved"]
    historical = [a for a in alert_items if a.current_status in ("timed_out", "completed", "failed")]

    return AlertsResponse(
        active=active,
        resolved=resolved,
        historical=historical,
        total_active=len(active),
        total_resolved=len(resolved),
        total_historical=len(historical),
    )


# ==============================================================================
# WATCHDOG EVALUATION TRIGGER
# ==============================================================================

@router.post(
    "/watchdogs/trigger",
    response_model=List[CommonEventEnvelope],
    summary="Trigger watchdog evaluation cycle",
)
def trigger_watchdogs(
    campaign_id: Optional[str] = Query(None, description="Optional campaign scope"),
    run_id: Optional[str] = Query(None, description="Optional run scope"),
    engine: WatchdogEngine = Depends(get_watchdog_engine),
) -> List[CommonEventEnvelope]:
    """Manually triggers a watchdog evaluation cycle and returns newly emitted P7 events."""
    emitted = engine.check_watchdogs(campaign_id=campaign_id, run_id=run_id)
    for ev in emitted:
        live_stream.publish_event_sync(ev)
    return emitted


# ==============================================================================
# RUN COMPARISON ENDPOINT
# ==============================================================================

@router.get(
    "/campaigns/{campaign_id}/compare",
    response_model=RunComparisonResponse,
    summary="Compare two exercise runs within a campaign",
)
@router.get(
    "/analytics/campaigns/{campaign_id}/compare",
    response_model=RunComparisonResponse,
    include_in_schema=False,
)
def compare_runs(
    campaign_id: str,
    run_a: str = Query(..., description="First run ID to compare (Baseline)"),
    run_b: str = Query(..., description="Second run ID to compare (Target)"),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> RunComparisonResponse:
    """Computes comparative telemetry, entity outcomes, and technique coverage between two distinct runs."""
    if run_a == run_b:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Baseline and Target runs must be different; cannot compare a run with itself.",
        )

    def _calc_run_metrics(rid: str) -> RunMetrics:
        events = repo.query_events(campaign_id=campaign_id, run_id=rid, limit=10000)
        entities = tracker.get_entities_for_run(campaign_id, rid)
        alerts = tracker.get_alerts(campaign_id=campaign_id, run_id=rid)

        source_counter = Counter(ev.source for ev in events)
        type_counter = Counter(ev.type for ev in events)
        ent_type_counter = Counter(e.entity_type for e in entities)
        tech_ids = sorted(list({ev.technique.id for ev in events if ev.technique and ev.technique.id}))

        completed = sum(1 for e in entities if e.current_status == "completed")
        failed = sum(1 for e in entities if e.current_status in ("failed", "timeout"))
        stalled = sum(1 for e in entities if e.is_stalled)
        recovered_alerts = [a for a in alerts if a.is_recovered and a.recovered_at is not None]
        recovered = len(recovered_alerts)
        bytes_total = sum(e.bytes_transferred_total for e in entities)

        agents = [e for e in entities if e.entity_type == "agent"]
        tasks = [e for e in entities if e.entity_type == "task"]
        agent_outcomes = dict(Counter(a.current_status for a in agents))
        tasks_completed = sum(1 for t in tasks if t.current_status == "completed")
        tasks_failed = sum(1 for t in tasks if t.current_status == "failed")
        beacon_misses = type_counter.get("beacon_missed", 0)
        timeouts = type_counter.get("timeout_expired", 0)
        host_count = len({str(ev.host.ip) if ev.host.ip else ev.host.host_id for ev in events})

        mttr: Optional[float] = None
        mttr_note = "N/A (no recovered alerts in this run)"
        if recovered_alerts:
            durations = [
                max(0.0, (a.recovered_at - a.first_detected_at).total_seconds())
                for a in recovered_alerts
                if a.recovered_at is not None
            ]
            if durations:
                mttr = round(sum(durations) / len(durations), 2)
                mttr_note = f"Mean across {len(durations)} recovered alert(s)"

        duration = None
        if len(events) >= 2:
            duration = round((max(ev.ts for ev in events) - min(ev.ts for ev in events)).total_seconds(), 2)

        return RunMetrics(
            run_id=rid,
            total_events=len(events),
            events_by_source=dict(source_counter),
            events_by_type=dict(type_counter),
            unique_entities=len(entities),
            entities_by_type=dict(ent_type_counter),
            technique_ids=tech_ids,
            completed_entities=completed,
            failed_entities=failed,
            stalled_entities=stalled,
            recovered_count=recovered,
            total_alerts=len(alerts),
            bytes_transferred=bytes_total,
            duration_sec=duration,
            provenance_summary=_summarize_provenance(events),
            unique_agents=len(agents),
            tasks_completed=tasks_completed,
            tasks_failed=tasks_failed,
            agent_outcomes=agent_outcomes,
            beacon_misses=beacon_misses,
            timeouts=timeouts,
            mean_time_to_recovery_sec=mttr,
            mttr_note=mttr_note,
            host_count=host_count,
        )

    metrics_a = _calc_run_metrics(run_a)
    metrics_b = _calc_run_metrics(run_b)

    diffs = {
        "event_count_delta": metrics_b.total_events - metrics_a.total_events,
        "unique_entities_delta": metrics_b.unique_entities - metrics_a.unique_entities,
        "completed_entities_delta": metrics_b.completed_entities - metrics_a.completed_entities,
        "failed_entities_delta": metrics_b.failed_entities - metrics_a.failed_entities,
        "stalled_entities_delta": metrics_b.stalled_entities - metrics_a.stalled_entities,
        "alerts_delta": metrics_b.total_alerts - metrics_a.total_alerts,
        "bytes_transferred_delta": metrics_b.bytes_transferred - metrics_a.bytes_transferred,
        "new_techniques_in_run_b": [t for t in metrics_b.technique_ids if t not in metrics_a.technique_ids],
    }

    def _dominant_prov(summary: Dict[str, int]) -> str:
        active = [k for k, v in summary.items() if v > 0]
        if not active:
            return "empty"
        if len(active) > 1:
            return "mixed"
        return active[0]

    prov_a = _dominant_prov(metrics_a.provenance_summary)
    prov_b = _dominant_prov(metrics_b.provenance_summary)
    compatible = prov_a == prov_b or prov_a == "empty" or prov_b == "empty"
    prov_note = (
        f"Both runs share provenance '{prov_a}'."
        if compatible
        else f"Mixed provenance comparison: {run_a} is '{prov_a}', {run_b} is '{prov_b}'."
    )

    return RunComparisonResponse(
        campaign_id=campaign_id,
        run_a=metrics_a,
        run_b=metrics_b,
        differences=diffs,
        generated_at=datetime.now(timezone.utc),
        provenance_compatible=compatible,
        provenance_note=prov_note,
    )

@router.get(
    "/analytics/mitre",
    summary="Get MITRE ATT&CK coverage matrix",
)
def get_mitre_matrix(
    campaign_id: Optional[str] = Query(None, description="Optional campaign scope"),
    run_id: Optional[str] = Query(None, description="Optional run scope"),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> Dict[str, Any]:
    events = repo.query_events(campaign_id=campaign_id, run_id=run_id, limit=10000)
    entities = tracker.get_all_entities(campaign_id=campaign_id, run_id=run_id)
    return build_mitre_matrix(
        events=events,
        entities=entities,
        campaign_id=campaign_id,
        run_id=run_id,
    )


@router.get(
    "/analytics/topology",
    summary="Get Host, Destination, and Entity pivot topology graph",
)
def get_attack_topology(
    campaign_id: Optional[str] = Query(None, description="Optional campaign scope"),
    run_id: Optional[str] = Query(None, description="Optional run scope"),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> Dict[str, Any]:
    events = repo.query_events(campaign_id=campaign_id, run_id=run_id, limit=10000)
    entities = tracker.get_all_entities(campaign_id=campaign_id, run_id=run_id)
    return build_attack_topology(
        events=events,
        entities=entities,
        campaign_id=campaign_id,
        run_id=run_id,
    )


class TimelineBucket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bucket_index: int
    start_ts: datetime
    end_ts: datetime
    label: str
    total: int
    p4_c2: int = 0
    p5_shell: int = 0
    p6_exfil: int = 0
    p7_analytics: int = 0


class TimelineAlertMarker(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alert_id: str
    alert_type: str
    severity: str
    entity_id: str
    entity_type: str
    current_status: str
    ts: datetime
    bucket_index: int
    message: str


class TimelineResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    campaign_id: Optional[str] = None
    run_id: Optional[str] = None
    bucket_sec: int
    effective_bucket_sec: int
    start_ts: Optional[datetime] = None
    end_ts: Optional[datetime] = None
    total_events: int
    buckets: List[TimelineBucket]
    alert_markers: List[TimelineAlertMarker]


@router.get(
    "/analytics/timeline",
    response_model=TimelineResponse,
    summary="Get time-bucketed event timeline split by source with alert markers",
)
def get_analytics_timeline(
    campaign_id: Optional[str] = Query(None, description="Optional campaign scope"),
    run_id: Optional[str] = Query(None, description="Optional run scope"),
    bucket_sec: int = Query(5, ge=1, le=3600, description="Requested bucket width in seconds"),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> TimelineResponse:
    events = repo.query_events(campaign_id=campaign_id, run_id=run_id, limit=10000)
    alerts = tracker.get_alerts(campaign_id=campaign_id, run_id=run_id)

    if not events:
        return TimelineResponse(
            campaign_id=campaign_id,
            run_id=run_id,
            bucket_sec=bucket_sec,
            effective_bucket_sec=bucket_sec,
            start_ts=None,
            end_ts=None,
            total_events=0,
            buckets=[],
            alert_markers=[],
        )

    sorted_events = sorted(events, key=lambda e: e.ts)
    min_ts = sorted_events[0].ts
    max_ts = sorted_events[-1].ts
    span_sec = max(1.0, (max_ts - min_ts).total_seconds())

    effective_bucket_sec = bucket_sec
    if span_sec / effective_bucket_sec > 48:
        effective_bucket_sec = max(bucket_sec, int(span_sec // 48) + 1)

    num_buckets = max(1, int(span_sec // effective_bucket_sec) + 1)
    bucket_counts: List[Dict[str, int]] = [
        {"total": 0, "p4_c2": 0, "p5_shell": 0, "p6_exfil": 0, "p7_analytics": 0}
        for _ in range(num_buckets)
    ]

    for ev in sorted_events:
        idx = min(num_buckets - 1, max(0, int((ev.ts - min_ts).total_seconds() // effective_bucket_sec)))
        src = ev.source.value if hasattr(ev.source, "value") else str(ev.source)
        bucket_counts[idx]["total"] += 1
        if src in bucket_counts[idx]:
            bucket_counts[idx][src] += 1

    buckets: List[TimelineBucket] = []
    for i, counts in enumerate(bucket_counts):
        b_start = min_ts + timedelta(seconds=i * effective_bucket_sec)
        b_end = b_start + timedelta(seconds=effective_bucket_sec)
        buckets.append(
            TimelineBucket(
                bucket_index=i,
                start_ts=b_start,
                end_ts=b_end,
                label=b_start.strftime("%H:%M:%S"),
                total=counts["total"],
                p4_c2=counts["p4_c2"],
                p5_shell=counts["p5_shell"],
                p6_exfil=counts["p6_exfil"],
                p7_analytics=counts["p7_analytics"],
            )
        )

    markers: List[TimelineAlertMarker] = []
    for a in sorted(alerts, key=lambda al: al.first_detected_at):
        idx = min(
            num_buckets - 1,
            max(0, int((a.first_detected_at - min_ts).total_seconds() // effective_bucket_sec)),
        )
        markers.append(
            TimelineAlertMarker(
                alert_id=a.alert_id,
                alert_type=a.alert_type,
                severity=a.severity,
                entity_id=a.entity_id,
                entity_type=a.entity_type,
                current_status=a.current_status,
                ts=a.first_detected_at,
                bucket_index=idx,
                message=a.message,
            )
        )

    return TimelineResponse(
        campaign_id=campaign_id,
        run_id=run_id,
        bucket_sec=bucket_sec,
        effective_bucket_sec=effective_bucket_sec,
        start_ts=min_ts,
        end_ts=max_ts,
        total_events=len(sorted_events),
        buckets=buckets,
        alert_markers=markers,
    )