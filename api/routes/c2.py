"""
Single P4 C2 Interface ingestion route for Project 07 Red Analytics.
Accepts raw C2 server telemetry (including C2-relayed P5 shell and P6 exfil events)
and maps them through the C2 Relay Adapter into canonical CommonEventEnvelope records.
"""

import asyncio
from typing import Any, Dict, List, Literal, Optional, Union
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
from synthetic.c2_scenarios import (
    C2_SCENARIOS,
    build_beacon_recovery_event,
    generate_c2_scenario_payloads,
    list_c2_scenarios,
)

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
    summary="List C2-first synthetic scenarios",
)
def get_c2_scenarios(
    app_settings: IngestionSettings = Depends(get_settings),
) -> Dict[str, Any]:
    return {
        "synthetic_mode": app_settings.SYNTHETIC_MODE,
        "scenarios": list_c2_scenarios() if app_settings.SYNTHETIC_MODE else [],
    }


@router.post(
    "/scenarios/{scenario_id}/run",
    response_model=None,
    summary="Run a C2-first synthetic scenario through the C2 ingestion pipeline",
)
async def run_c2_scenario(
    scenario_id: str,
    campaign_id: Optional[str] = Query(None, description="Optional campaign ID"),
    run_id: str = Query("run-01", description="Run ID"),
    seed: Optional[int] = Query(None, description="Optional deterministic seed"),
    pace_sec: float = Query(0.0, ge=0.0, le=5.0, description="Optional delay between events in seconds"),
    path: Optional[Literal["recovery", "timeout"]] = Query(
        None,
        description="Optional execution path for beacon_lost_agent_stall: 'recovery' (Path A) or 'timeout' (Path B)",
    ),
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

    if scenario_id not in C2_SCENARIOS:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=ErrorResponse(
                error="Not Found",
                message=f"Unknown C2 scenario '{scenario_id}'.",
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

    raw_payloads = generate_c2_scenario_payloads(
        scenario_id=scenario_id,
        campaign_id=campaign_id,
        run_id=run_id,
        seed=seed,
    )
    envelopes = c2_payload_to_events(
        raw_payloads,
        default_campaign_id=raw_payloads[0]["campaign_id"],
        default_run_id=run_id,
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

    # Deterministic Scenario 5 paths when explicitly requested by dashboard/CLI
    watchdog_events_emitted = 0
    if scenario_id == "beacon_lost_agent_stall" and path in {"recovery", "timeout"}:
        eff_camp = raw_payloads[0]["campaign_id"]
        agent_id = raw_payloads[0]["agent_id"]

        # Step 1: Wait past 1s stall deadline (or advance VirtualClock in tests) and evaluate Watchdog -> STALLED
        if hasattr(clock, "advance"):
            clock.advance(1.2)
        else:
            await asyncio.sleep(1.2)
        emitted_stall = watchdog.check_watchdogs(campaign_id=eff_camp, run_id=run_id)
        for p7_ev in emitted_stall:
            await live_stream.broadcast_event(p7_ev)
        watchdog_events_emitted += len(emitted_stall)

        if path == "recovery":
            # Step 2 (Path A): Fresh valid beacon before grace expiry -> ACTIVE & alert RESOLVED
            if hasattr(clock, "advance"):
                clock.advance(0.2)
            else:
                await asyncio.sleep(0.2)
            rec_raw = build_beacon_recovery_event(
                campaign_id=eff_camp,
                run_id=run_id,
                agent_id=agent_id,
                ts=clock.now(),
                seed=seed,
            )
            rec_env = c2_payload_to_events(
                rec_raw,
                default_campaign_id=eff_camp,
                default_run_id=run_id,
                is_simulated=True,
                trusted_sources=app_settings.trusted_c2_sources_set,
            )[0]
            rec_event = rec_env.model_copy(update={"received_at": clock.now()})
            rec_outcome = repo.save_if_absent(rec_event, compute_canonical_payload_hash(rec_event))
            if rec_outcome.status == IngestionResultStatus.CREATED:
                tracker.process_event(rec_event)
                await live_stream.broadcast_event(rec_event)
                accepted_count += 1
        elif path == "timeout":
            # Step 2 (Path B): Wait past 1s grace period and evaluate Watchdog -> TIMED_OUT
            if hasattr(clock, "advance"):
                clock.advance(1.2)
            else:
                await asyncio.sleep(1.2)
            emitted_to = watchdog.check_watchdogs(campaign_id=eff_camp, run_id=run_id)
            for p7_ev in emitted_to:
                await live_stream.broadcast_event(p7_ev)
            watchdog_events_emitted += len(emitted_to)

    defn = C2_SCENARIOS[scenario_id]
    return {
        "status": "success",
        "scenario_id": scenario_id,
        "scenario_name": defn.name,
        "campaign_id": raw_payloads[0]["campaign_id"],
        "run_id": run_id,
        "path": path,
        "is_simulated": True,
        "provenance": "simulated",
        "triggers_watchdog": defn.triggers_watchdog,
        "watchdog_events_emitted": watchdog_events_emitted,
        "total_submitted": len(envelopes) + (1 if (scenario_id == "beacon_lost_agent_stall" and path == "recovery") else 0),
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