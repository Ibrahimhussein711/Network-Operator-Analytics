"""
Campaign & Run Management routes for Project 07 Red Analytics.
Provides persistent Campaign CRUD/archiving and Run Explorer endpoints.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field

from api.dependencies import (
    get_event_repository,
    get_lifecycle_tracker,
)
from api.hashing import compute_canonical_payload_hash
from api.storage.interface import IEventRepository, IngestionResultStatus
from engine.tracker import LifecycleTracker
from models.campaign import CampaignRecord, CampaignStatusEnum, RunRecord, RunStatusEnum
from models.envelope import CommonEventEnvelope

router = APIRouter(prefix="", tags=["Campaign & Run Management"])


class CreateCampaignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=1, max_length=120)
    description: Optional[str] = Field(None, max_length=1000)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class UpdateCampaignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    description: Optional[str] = Field(None, max_length=1000)
    status: Optional[CampaignStatusEnum] = None
    metadata: Optional[Dict[str, Any]] = None


class CreateRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_name: Optional[str] = Field(None, max_length=120)
    scenario_id: Optional[str] = None
    scenario_name: Optional[str] = None
    config_snapshot: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CampaignSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    campaign_id: str
    name: str
    description: Optional[str]
    created_at: datetime
    updated_at: datetime
    status: CampaignStatusEnum
    is_legacy: bool
    run_count: int
    event_count: int
    agent_count: int
    active_alerts: int
    completed_runs: int
    failed_runs: int
    metadata: Dict[str, Any]


class RunSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    campaign_id: str
    scenario_id: Optional[str]
    scenario_name: Optional[str]
    run_name: Optional[str]
    status: RunStatusEnum
    started_at: datetime
    completed_at: Optional[datetime]
    config_snapshot: Dict[str, Any]
    final_outcome: Optional[str]
    is_legacy: bool
    event_count: int
    agent_count: int
    task_count: int
    alert_count: int
    metadata: Dict[str, Any]


def _enrich_campaign(
    c: CampaignRecord,
    repo: IEventRepository,
    tracker: LifecycleTracker,
) -> CampaignSummaryResponse:
    runs = repo.list_runs(campaign_id=c.campaign_id)
    events = repo.query_events(campaign_id=c.campaign_id, limit=10000)
    entities = tracker.get_all_entities(campaign_id=c.campaign_id)
    alerts = tracker.get_alerts(campaign_id=c.campaign_id)
    return CampaignSummaryResponse(
        campaign_id=c.campaign_id,
        name=c.name,
        description=c.description,
        created_at=c.created_at,
        updated_at=c.updated_at,
        status=c.status,
        is_legacy=c.is_legacy,
        run_count=len(runs),
        event_count=len(events),
        agent_count=sum(1 for e in entities if e.entity_type == "agent"),
        active_alerts=sum(1 for a in alerts if a.current_status == "active"),
        completed_runs=sum(1 for r in runs if r.status == RunStatusEnum.COMPLETED),
        failed_runs=sum(1 for r in runs if r.status == RunStatusEnum.FAILED),
        metadata=c.metadata,
    )


def _enrich_run(
    r: RunRecord,
    repo: IEventRepository,
    tracker: LifecycleTracker,
) -> RunSummaryResponse:
    events = repo.query_events(campaign_id=r.campaign_id, run_id=r.run_id, limit=10000)
    entities = tracker.get_entities_for_run(r.campaign_id, r.run_id)
    alerts = tracker.get_alerts(campaign_id=r.campaign_id, run_id=r.run_id)
    return RunSummaryResponse(
        run_id=r.run_id,
        campaign_id=r.campaign_id,
        scenario_id=r.scenario_id,
        scenario_name=r.scenario_name,
        run_name=r.run_name,
        status=r.status,
        started_at=r.started_at,
        completed_at=r.completed_at,
        config_snapshot=r.config_snapshot,
        final_outcome=r.final_outcome,
        is_legacy=r.is_legacy,
        event_count=len(events),
        agent_count=sum(1 for e in entities if e.entity_type == "agent"),
        task_count=sum(1 for e in entities if e.entity_type == "task"),
        alert_count=len(alerts),
        metadata=r.metadata,
    )


@router.post(
    "/campaigns",
    response_model=CampaignSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new persistent Campaign",
)
def create_campaign(
    body: CreateCampaignRequest,
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> CampaignSummaryResponse:
    now = datetime.now(timezone.utc)
    campaign_id = f"camp-{uuid4().hex[:8]}"
    record = CampaignRecord(
        campaign_id=campaign_id,
        name=body.name.strip(),
        description=body.description.strip() if body.description else None,
        created_at=now,
        updated_at=now,
        status=CampaignStatusEnum.ACTIVE,
        is_legacy=False,
        metadata=body.metadata,
    )
    saved = repo.save_campaign(record)
    return _enrich_campaign(saved, repo, tracker)


@router.get(
    "/campaigns/details",
    response_model=List[CampaignSummaryResponse],
    summary="List all Campaigns with aggregate statistics",
)
def list_campaign_details(
    include_archived: bool = Query(True, description="Include archived campaigns"),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> List[CampaignSummaryResponse]:
    campaigns = repo.list_campaigns(include_archived=include_archived)
    return [_enrich_campaign(c, repo, tracker) for c in campaigns]


@router.get(
    "/campaigns/{campaign_id}",
    summary="Get Campaign details, associated Runs, and aggregate statistics",
)
def get_campaign_detail(
    campaign_id: str,
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> Dict[str, Any]:
    campaign = repo.get_campaign(campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found.")
    summary = _enrich_campaign(campaign, repo, tracker)
    runs = [_enrich_run(r, repo, tracker).model_dump(mode="json") for r in repo.list_runs(campaign_id=campaign_id)]
    return {
        "campaign": summary.model_dump(mode="json"),
        "runs": runs,
    }


@router.patch(
    "/campaigns/{campaign_id}",
    response_model=CampaignSummaryResponse,
    summary="Rename, update description, or change status of a Campaign",
)
def update_campaign(
    campaign_id: str,
    body: UpdateCampaignRequest,
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> CampaignSummaryResponse:
    campaign = repo.get_campaign(campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found.")
    updated = campaign.model_copy(
        update={
            "name": body.name.strip() if body.name is not None else campaign.name,
            "description": body.description.strip() if body.description is not None else campaign.description,
            "status": body.status if body.status is not None else campaign.status,
            "metadata": body.metadata if body.metadata is not None else campaign.metadata,
            "updated_at": datetime.now(timezone.utc),
        }
    )
    saved = repo.save_campaign(updated)
    return _enrich_campaign(saved, repo, tracker)


@router.post(
    "/campaigns/{campaign_id}/archive",
    response_model=CampaignSummaryResponse,
    summary="Safely archive a Campaign without deleting historical data",
)
def archive_campaign(
    campaign_id: str,
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> CampaignSummaryResponse:
    campaign = repo.get_campaign(campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found.")
    updated = campaign.model_copy(
        update={
            "status": CampaignStatusEnum.ARCHIVED,
            "updated_at": datetime.now(timezone.utc),
        }
    )
    saved = repo.save_campaign(updated)
    return _enrich_campaign(saved, repo, tracker)


@router.post(
    "/campaigns/{campaign_id}/runs",
    response_model=RunSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Run under a Campaign with an auto-generated unique Run ID",
)
def create_run(
    campaign_id: str,
    body: CreateRunRequest,
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> RunSummaryResponse:
    campaign = repo.get_campaign(campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found.")
    run_id = f"run-{uuid4().hex[:8]}"
    record = RunRecord(
        run_id=run_id,
        campaign_id=campaign_id,
        scenario_id=body.scenario_id,
        scenario_name=body.scenario_name,
        run_name=body.run_name.strip() if body.run_name else None,
        status=RunStatusEnum.CREATED,
        started_at=datetime.now(timezone.utc),
        config_snapshot=body.config_snapshot,
        metadata=body.metadata,
    )
    saved = repo.save_run(record)
    return _enrich_run(saved, repo, tracker)


@router.get(
    "/runs",
    response_model=List[RunSummaryResponse],
    summary="List Runs with optional filtering by campaign, scenario, status, search, and date",
)
def list_runs_explorer(
    campaign_id: Optional[str] = Query(None),
    scenario_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> List[RunSummaryResponse]:
    runs = repo.list_runs(campaign_id=campaign_id, scenario_id=scenario_id, status=status_filter)
    filtered: List[RunRecord] = []
    q = (search or "").strip().lower()
    for r in runs:
        if q:
            hay = f"{r.run_id} {r.run_name or ''} {r.scenario_name or ''} {r.campaign_id}".lower()
            if q not in hay:
                continue
        if start_date is not None and r.started_at < start_date:
            continue
        if end_date is not None and r.started_at > end_date:
            continue
        filtered.append(r)
    return [_enrich_run(r, repo, tracker) for r in filtered]


@router.get(
    "/runs/{run_id}",
    summary="Get detailed Run record, event timeline, entity states, and alerts",
)
def get_run_detail(
    run_id: str,
    campaign_id: Optional[str] = Query(None),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> Dict[str, Any]:
    run = repo.get_run(run_id, campaign_id=campaign_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
    summary = _enrich_run(run, repo, tracker)
    events = [
        ev.model_dump(mode="json")
        for ev in repo.query_events(campaign_id=run.campaign_id, run_id=run.run_id, limit=1000)
    ]
    entities = [
        {
            "entity_id": e.entity_id,
            "entity_type": e.entity_type,
            "parent_id": e.parent_id,
            "current_status": e.current_status,
            "is_terminal": e.is_terminal,
            "is_stalled": e.is_stalled,
            "bytes_transferred_total": e.bytes_transferred_total,
            "event_count": len(e.history_event_ids),
            "first_seen_ts": e.first_seen_ts.isoformat(),
            "last_seen_ts": e.last_seen_ts.isoformat(),
        }
        for e in tracker.get_entities_for_run(run.campaign_id, run.run_id)
    ]
    alerts = [
        {
            "alert_id": a.alert_id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "entity_id": a.entity_id,
            "current_status": a.current_status,
            "is_recovered": a.is_recovered,
            "is_timeout": a.is_timeout,
            "first_detected_at": a.first_detected_at.isoformat(),
            "recovered_at": a.recovered_at.isoformat() if a.recovered_at else None,
            "timeout_at": a.timeout_at.isoformat() if a.timeout_at else None,
            "message": a.message,
        }
        for a in tracker.get_alerts(campaign_id=run.campaign_id, run_id=run.run_id)
    ]
    return {
        "run": summary.model_dump(mode="json"),
        "events": events,
        "entities": entities,
        "alerts": alerts,
    }


@router.get(
    "/campaigns/{campaign_id}/export",
    summary="Export a campaign, its runs, and its events as a JSON bundle",
)
def export_campaign_bundle(
    campaign_id: str,
    repo: IEventRepository = Depends(get_event_repository),
) -> Dict[str, Any]:
    camp = repo.get_campaign(campaign_id)
    if not camp:
        raise HTTPException(status_code=404, detail=f"Campaign '{campaign_id}' not found.")
    runs = [r.model_dump(mode="json") for r in repo.list_runs(campaign_id=campaign_id)]
    events = [ev.model_dump(mode="json") for ev in repo.query_events(campaign_id=campaign_id, limit=50000)]
    return {
        "bundle_version": "1.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "campaign": camp.model_dump(mode="json"),
        "runs": runs,
        "events": events,
    }


@router.post(
    "/campaigns/import",
    status_code=status.HTTP_201_CREATED,
    summary="Import a previously exported campaign JSON bundle",
)
def import_campaign_bundle(
    bundle: Dict[str, Any],
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> Dict[str, Any]:
    camp_raw = bundle.get("campaign")
    if not isinstance(camp_raw, dict) or not camp_raw.get("campaign_id"):
        raise HTTPException(status_code=422, detail="Bundle must contain a valid 'campaign' object with 'campaign_id'.")

    camp_record = CampaignRecord.model_validate(camp_raw)
    repo.save_campaign(camp_record)

    runs_imported = 0
    for r_raw in bundle.get("runs") or []:
        if isinstance(r_raw, dict):
            run_rec = RunRecord.model_validate(r_raw)
            repo.save_run(run_rec)
            runs_imported += 1

    accepted = 0
    deduplicated = 0
    for ev_raw in bundle.get("events") or []:
        ev = CommonEventEnvelope.model_validate(ev_raw)
        payload_hash = compute_canonical_payload_hash(ev)
        outcome = repo.save_if_absent(ev, payload_hash)
        if outcome.status == IngestionResultStatus.CREATED:
            tracker.process_event(ev)
            accepted += 1
        elif outcome.status == IngestionResultStatus.DUPLICATE:
            deduplicated += 1

    return {
        "status": "imported",
        "campaign_id": camp_record.campaign_id,
        "runs_imported": runs_imported,
        "events_accepted": accepted,
        "events_deduplicated": deduplicated,
    }
