import copy
from datetime import datetime, timezone
import threading
from typing import Dict, List, Optional, Tuple
from uuid import UUID
from models.campaign import CampaignRecord, CampaignStatusEnum, RunRecord, RunStatusEnum
from models.envelope import CommonEventEnvelope
from .interface import IEventRepository, IngestionOutcome, IngestionResultStatus

class ThreadSafeInMemoryEventRepository(IEventRepository):
    """
    Thread-safe in-memory implementation of IEventRepository.
    Enforces atomic idempotency and full deep-copy data isolation.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._events: Dict[UUID, CommonEventEnvelope] = {}
        self._hashes: Dict[UUID, str] = {}
        self._ordered_ids: List[UUID] = []
        self._campaigns: Dict[str, CampaignRecord] = {}
        self._runs: Dict[Tuple[str, str], RunRecord] = {}
        self._healthy: bool = True

    def save_if_absent(self, event: CommonEventEnvelope, payload_hash: str) -> IngestionOutcome:
        with self._lock:
            event_id = event.event_id
            if event_id in self._events:
                stored_hash = self._hashes[event_id]
                original_event = copy.deepcopy(self._events[event_id])
                if stored_hash == payload_hash:
                    return IngestionOutcome(
                        status=IngestionResultStatus.DUPLICATE,
                        stored_event=original_event
                    )
                else:
                    return IngestionOutcome(
                        status=IngestionResultStatus.CONFLICT,
                        stored_event=original_event
                    )

            # Newly seen event: store deep copy to isolate internal state from external callers
            event_to_store = copy.deepcopy(event)
            self._events[event_id] = event_to_store
            self._hashes[event_id] = payload_hash
            self._ordered_ids.append(event_id)
            self._ensure_campaign_and_run_unlocked(event.campaign_id, event.run_id, is_legacy=False)

            return IngestionOutcome(
                status=IngestionResultStatus.CREATED,
                stored_event=copy.deepcopy(event_to_store)
            )

    def get_by_id(self, event_id: UUID) -> Optional[CommonEventEnvelope]:
        with self._lock:
            event = self._events.get(event_id)
            if event is None:
                return None
            return copy.deepcopy(event)

    def count(self) -> int:
        with self._lock:
            return len(self._events)

    def is_healthy(self) -> bool:
        with self._lock:
            return self._healthy

    def set_healthy(self, healthy: bool) -> None:
        """Helper for testing readiness probe failure conditions."""
        with self._lock:
            self._healthy = healthy

    def query_events(
        self,
        campaign_id: Optional[str] = None,
        run_id: Optional[str] = None,
        source: Optional[str] = None,
        event_type: Optional[str] = None,
        entity_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[CommonEventEnvelope]:
        with self._lock:
            results: List[CommonEventEnvelope] = []
            for eid in self._ordered_ids:
                ev = self._events[eid]
                if campaign_id is not None and ev.campaign_id != campaign_id:
                    continue
                if run_id is not None and ev.run_id != run_id:
                    continue
                if source is not None and ev.source != source:
                    continue
                if event_type is not None and ev.type != event_type:
                    continue
                if entity_id is not None and ev.correlation.entity_id != entity_id:
                    continue
                event_time = ev.received_at or ev.ts
                if start_time is not None and event_time < start_time:
                    continue
                if end_time is not None and event_time > end_time:
                    continue
                results.append(ev)

            # Deterministic ordering by (received_at or ts, ts, event_id)
            results.sort(key=lambda x: (x.received_at or x.ts, x.ts, str(x.event_id)))
            sliced = results[offset : offset + limit]
            return [copy.deepcopy(e) for e in sliced]

    def get_campaigns(self) -> List[str]:
        with self._lock:
            campaigns = set(self._campaigns.keys()) | {ev.campaign_id for ev in self._events.values()}
            return sorted(list(campaigns))

    def get_runs(self, campaign_id: str) -> List[str]:
        with self._lock:
            runs = {
                r.run_id for (c_id, _), r in self._runs.items() if c_id == campaign_id
            } | {
                ev.run_id for ev in self._events.values() if ev.campaign_id == campaign_id
            }
            return sorted(list(runs))

    def _ensure_campaign_and_run_unlocked(self, campaign_id: str, run_id: str, is_legacy: bool = False) -> None:
        if not isinstance(campaign_id, str) or not isinstance(run_id, str):
            return
        now = datetime.now(timezone.utc)
        if campaign_id not in self._campaigns:
            self._campaigns[campaign_id] = CampaignRecord(
                campaign_id=campaign_id,
                name=campaign_id,
                description="Auto-registered from ingested telemetry" if not is_legacy else "Migrated legacy campaign",
                created_at=now,
                updated_at=now,
                status=CampaignStatusEnum.ACTIVE,
                is_legacy=is_legacy,
            )
        if (campaign_id, run_id) not in self._runs:
            self._runs[(campaign_id, run_id)] = RunRecord(
                run_id=run_id,
                campaign_id=campaign_id,
                run_name=run_id,
                status=RunStatusEnum.COMPLETED if is_legacy else RunStatusEnum.RUNNING,
                started_at=now,
                final_outcome="LEGACY" if is_legacy else None,
                is_legacy=is_legacy,
            )

    def ensure_campaign_and_run(self, campaign_id: str, run_id: str, is_legacy: bool = False) -> None:
        with self._lock:
            self._ensure_campaign_and_run_unlocked(campaign_id, run_id, is_legacy=is_legacy)

    def save_campaign(self, campaign: CampaignRecord) -> CampaignRecord:
        with self._lock:
            stored = copy.deepcopy(campaign)
            self._campaigns[stored.campaign_id] = stored
            return copy.deepcopy(stored)

    def get_campaign(self, campaign_id: str) -> Optional[CampaignRecord]:
        with self._lock:
            c = self._campaigns.get(campaign_id)
            return copy.deepcopy(c) if c else None

    def list_campaigns(self, include_archived: bool = True) -> List[CampaignRecord]:
        with self._lock:
            items = [
                copy.deepcopy(c)
                for c in self._campaigns.values()
                if include_archived or c.status != CampaignStatusEnum.ARCHIVED
            ]
            items.sort(key=lambda c: c.created_at, reverse=True)
            return items

    def save_run(self, run: RunRecord) -> RunRecord:
        with self._lock:
            self._ensure_campaign_and_run_unlocked(run.campaign_id, run.run_id, is_legacy=run.is_legacy)
            stored = copy.deepcopy(run)
            self._runs[(stored.campaign_id, stored.run_id)] = stored
            return copy.deepcopy(stored)

    def get_run(self, run_id: str, campaign_id: Optional[str] = None) -> Optional[RunRecord]:
        with self._lock:
            if campaign_id is not None:
                r = self._runs.get((campaign_id, run_id))
                return copy.deepcopy(r) if r else None
            for (_, r_id), r in self._runs.items():
                if r_id == run_id:
                    return copy.deepcopy(r)
            return None

    def list_runs(
        self,
        campaign_id: Optional[str] = None,
        scenario_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[RunRecord]:
        with self._lock:
            items = []
            for r in self._runs.values():
                if campaign_id is not None and r.campaign_id != campaign_id:
                    continue
                if scenario_id is not None and r.scenario_id != scenario_id:
                    continue
                if status is not None and r.status.value != status:
                    continue
                items.append(copy.deepcopy(r))
            items.sort(key=lambda r: r.started_at, reverse=True)
            return items

    def clear(self) -> None:
        """Helper for test isolation."""
        with self._lock:
            self._events.clear()
            self._hashes.clear()
            self._ordered_ids.clear()
            self._campaigns.clear()
            self._runs.clear()

