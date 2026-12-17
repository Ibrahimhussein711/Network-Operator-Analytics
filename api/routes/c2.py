"""
Single P4 C2 Interface ingestion route for Project 07 Red Analytics.
Accepts raw C2 server telemetry (including C2-relayed P5 shell and P6 exfil events)
and maps them through the C2 Relay Adapter into canonical CommonEventEnvelope records.
"""

from typing import Optional, Union
from fastapi import APIRouter, Depends, Request, Security, status
from fastapi.responses import JSONResponse

from adapters.c2_adapter import c2_payload_to_events
from adapters.normalizer import NormalizationError
from api.dependencies import (
    get_event_repository,
    get_lifecycle_tracker,
    get_system_clock,
    verify_api_key,
)
from api.hashing import compute_canonical_payload_hash
from api.responses import BatchIngestionResponse, BatchItemOutcome, ErrorResponse
from api.storage.interface import IEventRepository, IngestionResultStatus
from api.ws import live_stream
from engine.clock import IClock
from engine.tracker import LifecycleTracker

router = APIRouter(prefix="/c2", tags=["P4 C2 Interface"])


@router.post(
    "/ingest",
    response_model=BatchIngestionResponse,
    status_code=status.HTTP_200_OK,
    summary="Ingest raw P4 C2 telemetry (single event or batch)",
)
async def ingest_c2_telemetry(
    request: Request,
    _auth: Optional[str] = Security(verify_api_key),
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
        envelopes = c2_payload_to_events(body)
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