"""
Single P4 C2 Interface ingestion route for Project 07 Red Analytics.
Accepts raw C2 server telemetry (including C2-relayed P5 shell and P6 exfil events)
and maps them through the C2 Relay Adapter into canonical CommonEventEnvelope records.
"""

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional, Union
from uuid import uuid4
from fastapi import APIRouter, Depends, Query, Request, Security, status
from fastapi.responses import JSONResponse

from adapters.c2_adapter import c2_payload_to_events
from adapters.normalizer import NormalizationError
from api.config import IngestionSettings
from api.dependencies import (
    get_event_repository,
    get_lifecycle_tracker,
    get_settings,
    get_system_clock,
    get_watchdog_engine,
    verify_api_key,
)
from api.hashing import compute_canonical_payload_hash
from api.responses import BatchIngestionResponse, BatchItemOutcome, ErrorResponse
from api.storage.interface import IEventRepository, IngestionResultStatus
from api.ws import live_stream
from engine.clock import IClock
from engine.tracker import LifecycleTracker
from engine.watchdog import WatchdogEngine
from models.campaign import CampaignRecord, CampaignStatusEnum, RunRecord, RunStatusEnum
from gen_c2_traffic import PRIMARY_DEMO_RUNS, PROFILES, generate_run_events

router = APIRouter(prefix="/c2", tags=["P4 C2 Interface"])


@router.get(
    "/mode",
    summary="Get current operating mode (Synthetic vs Live Ingestion) and provenance config",
)
def get_c2_mode(
    app_settings: IngestionSettings = Depends(get_settings),
) -> Dict[str, Any]:
    trusted = sorted(app_settings.trusted_c2_sources_set)
    return {
        "synthetic_mode": app_settings.SYNTHETIC_MODE,
        "mode": "synthetic" if app_settings.SYNTHETIC_MODE else "live",
        "environment": app_settings.ENVIRONMENT.value,
        "trusted_sources_count": len(trusted),
        "trusted_sources_configured": len(trusted) > 0,
        "c2_ingest_endpoint": "/api/v1/c2/ingest",
    }


@router.get(
    "/scenarios",
    summary="List the two primary C2 demonstration runs (Clean Operations & Hostile Operations)",
)
def get_c2_scenarios(
    app_settings: IngestionSettings = Depends(get_settings),
) -> Dict[str, Any]:
    return {
        "synthetic_mode": app_settings.SYNTHETIC_MODE,
        "scenarios": list(PRIMARY_DEMO_RUNS.values()) if app_settings.SYNTHETIC_MODE else [],
    }


@router.post(
    "/runs/{profile}/execute",
    response_model=None,
    summary="Execute Run 01 (clean) or Run 02 (hostile) via gen_c2_traffic.py and the C2 ingestion pipeline",
)
@router.post(
    "/scenarios/{profile}/run",
    response_model=None,
    summary="Execute a C2 synthetic run profile (clean -> run-01, hostile -> run-02)",
)
async def run_c2_scenario(
    profile: str,
    campaign_id: Optional[str] = Query(None, description="Campaign ID (shared across run-01 and run-02)"),
    run_id: Optional[str] = Query(None, description="Run ID (defaults to run-01 for clean, run-02 for hostile)"),
    run_name: Optional[str] = Query(None, description="Optional human-readable display name"),
    seed: int = Query(42, description="Deterministic seed"),
    speed: float = Query(0.05, ge=0.005, le=1.0, description="Time scale for generated timestamps and timeouts"),
    pace_sec: float = Query(0.0, ge=0.0, le=2.0, description="Optional delay between ingested events in seconds"),
    evaluate_watchdogs: bool = Query(True, description="Run WatchdogEngine after hostile run to detect stalls"),
    _auth: Optional[str] = Security(verify_api_key),
    app_settings: IngestionSettings = Depends(get_settings),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
    clock: IClock = Depends(get_system_clock),
    watchdog: WatchdogEngine = Depends(get_watchdog_engine),
) -> Union[Dict[str, Any], JSONResponse]:
    now = clock.now()
    if not app_settings.SYNTHETIC_MODE:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content=ErrorResponse(
                error="Forbidden",
                message="Synthetic scenario execution is disabled in LIVE INGESTION MODE (P7_SYNTHETIC_MODE=false).",
                timestamp=now,
            ).model_dump(mode="json"),
        )

    if profile not in PROFILES:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=ErrorResponse(
                error="Not Found",
                message=f"Unknown C2 profile '{profile}'. Valid profiles: {', '.join(sorted(PROFILES))}.",
                timestamp=now,
            ).model_dump(mode="json"),
        )

    if not repo.is_healthy():
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ErrorResponse(
                error="Service Unavailable",
                message="Event repository storage is currently unavailable.",
                timestamp=now,
            ).model_dump(mode="json"),
        )

    demo_meta = PRIMARY_DEMO_RUNS.get(profile, {"name": f"{profile.title()} Operations", "run_id": f"run-{uuid4().hex[:6]}"})
    eff_campaign_id = campaign_id.strip() if (campaign_id and campaign_id.strip()) else "c2-demo-campaign"
    eff_run_id = run_id.strip() if (run_id and run_id.strip()) else demo_meta["run_id"]

    # Prevent accidental mixing if the same run_id already completed in this campaign
    existing_run = repo.get_run(eff_run_id, campaign_id=eff_campaign_id)
    if existing_run is not None and len(repo.query_events(campaign_id=eff_campaign_id, run_id=eff_run_id, limit=1)) > 0:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=ErrorResponse(
                error="Conflict",
                message=f"Run '{eff_run_id}' already has events in campaign '{eff_campaign_id}'. Create a new Campaign or specify a fresh run_id to avoid mixing runs.",
                timestamp=now,
            ).model_dump(mode="json"),
        )

    if repo.get_campaign(eff_campaign_id) is None:
        repo.save_campaign(
            CampaignRecord(
                campaign_id=eff_campaign_id,
                name=eff_campaign_id,
                description="Two-Run C2 Demonstration Campaign (Clean vs Hostile)",
                created_at=now,
                updated_at=now,
                status=CampaignStatusEnum.ACTIVE,
            )
        )

    config_snapshot = {
        "generator": "gen_c2_traffic.py",
        "profile": profile,
        "seed": seed,
        "speed": speed,
        "pace_sec": pace_sec,
        "synthetic_mode": app_settings.SYNTHETIC_MODE,
    }
    run_record = RunRecord(
        run_id=eff_run_id,
        campaign_id=eff_campaign_id,
        scenario_id=profile,
        scenario_name=demo_meta["name"],
        run_name=run_name.strip() if (run_name and run_name.strip()) else f"{demo_meta['name']} ({eff_run_id})",
        status=RunStatusEnum.RUNNING,
        started_at=now,
        config_snapshot=config_snapshot,
        final_outcome="RUNNING",
    )
    repo.save_run(run_record)

    try:
        raw_payloads = generate_run_events(
            profile=profile,
            campaign_id=eff_campaign_id,
            run_id=eff_run_id,
            duration=300,
            speed=speed,
            seed=seed,
            base_time=now,
        )
        envelopes = c2_payload_to_events(
            raw_payloads,
            default_campaign_id=eff_campaign_id,
            default_run_id=eff_run_id,
            is_simulated=True,
            trusted_sources=app_settings.trusted_c2_sources_set,
        )

        accepted_count = 0
        deduplicated_count = 0
        failed_count = 0
        for idx, env in enumerate(envelopes):
            event_now = clock.now()
            event = env.model_copy(update={"received_at": event_now})
            payload_hash = compute_canonical_payload_hash(event)
            outcome = repo.save_if_absent(event, payload_hash)
            if outcome.status == IngestionResultStatus.CREATED:
                tracker.process_event(event)
                await live_stream.broadcast_event(event)
                accepted_count += 1
            elif outcome.status == IngestionResultStatus.DUPLICATE:
                deduplicated_count += 1
            else:
                failed_count += 1
            if pace_sec > 0 and idx < len(envelopes) - 1:
                await asyncio.sleep(pace_sec)

        watchdog_events_emitted = 0
        if evaluate_watchdogs and profile in {"hostile", "mixed"}:
            # Wait past scaled timeout deadlines (max scaled timeout is ~4.5s at speed=0.05)
            wait_sec = max(2.2, min(6.0, 90.0 * speed + 0.5))
            if hasattr(clock, "advance"):
                clock.advance(wait_sec)
            else:
                await asyncio.sleep(wait_sec)
            emitted = watchdog.check_watchdogs(campaign_id=eff_campaign_id, run_id=eff_run_id)
            for p7_ev in emitted:
                await live_stream.broadcast_event(p7_ev)
            watchdog_events_emitted = len(emitted)

        final_outcome = "SUCCESS" if profile == "clean" else "HOSTILE / ALERTS_DETECTED"
        repo.save_run(
            run_record.model_copy(
                update={
                    "status": RunStatusEnum.COMPLETED,
                    "completed_at": clock.now(),
                    "final_outcome": final_outcome,
                }
            )
        )
    except Exception:
        repo.save_run(
            run_record.model_copy(
                update={
                    "status": RunStatusEnum.FAILED,
                    "completed_at": clock.now(),
                    "final_outcome": "FAILED",
                }
            )
        )
        raise

    return {
        "status": "success",
        "profile": profile,
        "scenario_id": profile,
        "scenario_name": demo_meta["name"],
        "campaign_id": eff_campaign_id,
        "run_id": eff_run_id,
        "run_name": run_record.run_name,
        "final_outcome": final_outcome,
        "is_simulated": True,
        "provenance": "simulated",
        "watchdog_events_emitted": watchdog_events_emitted,
        "total_submitted": len(envelopes),
        "accepted_count": accepted_count,
        "deduplicated_count": deduplicated_count,
        "failed_count": failed_count,
    }


@router.post(
    "/ingest",
    response_model=BatchIngestionResponse,
    status_code=status.HTTP_200_OK,
    summary="Ingest raw P4 C2 telemetry (single event or batch)",
)
async def ingest_c2_telemetry(
    request: Request,
    _auth: Optional[str] = Security(verify_api_key),
    app_settings: IngestionSettings = Depends(get_settings),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
    clock: IClock = Depends(get_system_clock),
) -> Union[BatchIngestionResponse, JSONResponse]:
    """
    Single C2 interface endpoint: accepts raw P4 C2 Server JSON (single object or batch),
    normalizes C2, Shell, and Exfiltration events with C2 agent lineage, persists idempotently,
    updates the lifecycle tracker, and broadcasts live over WebSocket.
    """
    now = clock.now()

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=ErrorResponse(
                error="Bad Request",
                message="Malformed JSON payload.",
                timestamp=now,
            ).model_dump(mode="json"),
        )

    try:
        envelopes = c2_payload_to_events(
            body,
            trusted_sources=app_settings.trusted_c2_sources_set,
        )
    except NormalizationError as exc:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=ErrorResponse(
                error="Unprocessable Entity",
                message=str(exc),
                timestamp=now,
            ).model_dump(mode="json"),
        )

    if not repo.is_healthy():
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ErrorResponse(
                error="Service Unavailable",
                message="Event repository storage is currently unavailable.",
                timestamp=now,
            ).model_dump(mode="json"),
        )

    accepted_count = 0
    deduplicated_count = 0
    failed_count = 0
    results = []

    for env in envelopes:
        event = env.model_copy(update={"received_at": now})
        payload_hash = compute_canonical_payload_hash(event)
        outcome = repo.save_if_absent(event, payload_hash)

        if outcome.status == IngestionResultStatus.CREATED:
            tracker.process_event(event)
            await live_stream.broadcast_event(event)
            accepted_count += 1
            results.append(
                BatchItemOutcome(
                    event_id=event.event_id,
                    outcome="accepted",
                    http_status=201,
                    received_at=event.received_at,
                )
            )
        elif outcome.status == IngestionResultStatus.DUPLICATE:
            deduplicated_count += 1
            results.append(
                BatchItemOutcome(
                    event_id=outcome.stored_event.event_id,
                    outcome="deduplicated",
                    http_status=200,
                    received_at=outcome.stored_event.received_at,
                )
            )
        else:
            failed_count += 1
            results.append(
                BatchItemOutcome(
                    event_id=event.event_id,
                    outcome="failed",
                    http_status=409,
                    error="Event ID conflict: existing event has different payload hash.",
                )
            )

    return BatchIngestionResponse(
        total_submitted=len(envelopes),
        accepted_count=accepted_count,
        deduplicated_count=deduplicated_count,
        failed_count=failed_count,
        results=results,
    )


@router.post(
    "/reset",
    summary="Reset all demo data (synthetic mode only)",
)
def reset_demo_data(
    _auth: Optional[str] = Security(verify_api_key),
    app_settings: IngestionSettings = Depends(get_settings),
    repo: IEventRepository = Depends(get_event_repository),
    tracker: LifecycleTracker = Depends(get_lifecycle_tracker),
) -> Dict[str, Any]:
    if not app_settings.SYNTHETIC_MODE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo reset is disabled when P7_SYNTHETIC_MODE=false.",
        )
    repo.clear()
    tracker.clear()
    return {
        "status": "reset",
        "synthetic_mode": True,
        "message": "All campaigns, runs, events, entities, and alerts cleared.",
    }