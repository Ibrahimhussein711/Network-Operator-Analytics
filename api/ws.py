"""
Real-time WebSocket stream manager for Project 07 Red Analytics.
Broadcasts newly ingested telemetry events and P7 watchdog alerts to connected dashboards.
"""

import asyncio
import logging
from typing import Dict, Optional, Tuple
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from models.envelope import CommonEventEnvelope

logger = logging.getLogger("p7.ws")

router = APIRouter(tags=["Live Stream"])


class LiveStreamManager:
    """Manages active WebSocket subscribers and broadcasts canonical events."""

    def __init__(self) -> None:
        # Maps WebSocket -> (campaign_id filter, run_id filter)
        self._connections: Dict[WebSocket, Tuple[Optional[str], Optional[str]]] = {}
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(
        self,
        websocket: WebSocket,
        campaign_id: Optional[str] = None,
        run_id: Optional[str] = None,
    ) -> None:
        await websocket.accept()
        self._loop = asyncio.get_running_loop()
        self._connections[websocket] = (campaign_id or None, run_id or None)

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.pop(websocket, None)

    def _matches_filter(
        self,
        flt: Tuple[Optional[str], Optional[str]],
        event: CommonEventEnvelope,
    ) -> bool:
        cid, rid = flt
        if cid and event.campaign_id != cid:
            return False
        if rid and event.run_id != rid:
            return False
        return True

    async def broadcast_event(self, event: CommonEventEnvelope) -> None:
        if not self._connections:
            return

        message = {
            "kind": "telemetry_event",
            "campaign_id": event.campaign_id,
            "run_id": event.run_id,
            "event": event.model_dump(mode="json"),
        }

        stale: list[WebSocket] = []
        for ws, flt in list(self._connections.items()):
            if not self._matches_filter(flt, event):
                continue
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)

        for ws in stale:
            self.disconnect(ws)

    def publish_event_sync(self, event: CommonEventEnvelope) -> None:
        """Thread-safe bridge to broadcast events from synchronous route handlers."""
        if not self._connections:
            return

        try:
            running_loop = asyncio.get_running_loop()
            running_loop.create_task(self.broadcast_event(event))
            return
        except RuntimeError:
            pass

        if self._loop and self._loop.is_running():
            try:
                asyncio.run_coroutine_threadsafe(self.broadcast_event(event), self._loop)
            except Exception:
                logger.debug("Failed to schedule WebSocket broadcast", exc_info=True)


live_stream = LiveStreamManager()


@router.websocket("/ws/live")
async def websocket_live_stream(
    websocket: WebSocket,
    campaign_id: Optional[str] = Query(None),
    run_id: Optional[str] = Query(None),
) -> None:
    """Streams newly ingested P4/P5/P6 events and P7 watchdog events in real time."""
    await live_stream.connect(websocket, campaign_id=campaign_id, run_id=run_id)
    try:
        await websocket.send_json(
            {
                "kind": "connected",
                "campaign_id": campaign_id,
                "run_id": run_id,
            }
        )
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"kind": "pong"})
    except WebSocketDisconnect:
        live_stream.disconnect(websocket)
    except Exception:
        live_stream.disconnect(websocket)