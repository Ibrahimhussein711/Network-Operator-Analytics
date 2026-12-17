from datetime import datetime
from pathlib import Path
import sqlite3
import threading
from typing import List, Optional
from uuid import UUID

from models.envelope import CommonEventEnvelope
from .interface import IEventRepository, IngestionOutcome, IngestionResultStatus


class SQLiteEventRepository(IEventRepository):
    """
    Thread-safe SQLite implementation of IEventRepository.
    Enforces atomic idempotency, deep-copy isolation via JSON round-trip,
    and persistence across server restarts.
    """

    def __init__(self, db_path: str = "data/p7_analytics.db"):
        self._db_path = db_path
        self._lock = threading.Lock()
        self._healthy = True

        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(
            db_path,
            check_same_thread=False,
            timeout=30.0,
        )
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            if self._db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL;")
                self._conn.execute("PRAGMA synchronous=NORMAL;")

            with self._conn:
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS events (
                        event_id TEXT PRIMARY KEY,
                        campaign_id TEXT NOT NULL,
                        run_id TEXT NOT NULL,
                        source TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        entity_id TEXT NOT NULL,
                        ts TEXT NOT NULL,
                        received_at TEXT,
                        payload_hash TEXT NOT NULL,
                        payload_json TEXT NOT NULL
                    );
                    """
                )
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_events_campaign_run ON events (campaign_id, run_id);"
                )
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_events_entity ON events (entity_id);"
                )
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_events_source_type ON events (source, event_type);"
                )

    @staticmethod
    def _enum_or_str(val) -> str:
        return val.value if hasattr(val, "value") else str(val)

    def save_if_absent(self, event: CommonEventEnvelope, payload_hash: str) -> IngestionOutcome:
        event_id_str = str(event.event_id)
        payload_json = event.model_dump_json()

        with self._lock:
            with self._conn:
                row = self._conn.execute(
                    "SELECT payload_hash, payload_json FROM events WHERE event_id = ?;",
                    (event_id_str,),
                ).fetchone()

                if row is not None:
                    stored_hash = row["payload_hash"]
                    original_event = CommonEventEnvelope.model_validate_json(row["payload_json"])
                    if stored_hash == payload_hash:
                        return IngestionOutcome(
                            status=IngestionResultStatus.DUPLICATE,
                            stored_event=original_event,
                        )
                    return IngestionOutcome(
                        status=IngestionResultStatus.CONFLICT,
                        stored_event=original_event,
                    )

                self._conn.execute(
                    """
                    INSERT INTO events (
                        event_id,
                        campaign_id,
                        run_id,
                        source,
                        event_type,
                        entity_id,
                        ts,
                        received_at,
                        payload_hash,
                        payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        event_id_str,
                        event.campaign_id,
                        event.run_id,
                        self._enum_or_str(event.source),
                        self._enum_or_str(event.type),
                        event.correlation.entity_id,
                        event.ts.isoformat(),
                        event.received_at.isoformat() if event.received_at else None,
                        payload_hash,
                        payload_json,
                    ),
                )

                return IngestionOutcome(
                    status=IngestionResultStatus.CREATED,
                    stored_event=CommonEventEnvelope.model_validate_json(payload_json),
                )

    def get_by_id(self, event_id: UUID) -> Optional[CommonEventEnvelope]:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM events WHERE event_id = ?;",
                (str(event_id),),
            ).fetchone()
            if row is None:
                return None
            return CommonEventEnvelope.model_validate_json(row["payload_json"])

    def count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS cnt FROM events;").fetchone()
            return int(row["cnt"]) if row else 0

    def is_healthy(self) -> bool:
        with self._lock:
            if not self._healthy:
                return False
            try:
                self._conn.execute("SELECT 1;").fetchone()
                return True
            except sqlite3.Error:
                return False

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
        clauses = []
        params: List[str] = []

        if campaign_id is not None:
            clauses.append("campaign_id = ?")
            params.append(campaign_id)
        if run_id is not None:
            clauses.append("run_id = ?")
            params.append(run_id)
        if source is not None:
            clauses.append("source = ?")
            params.append(self._enum_or_str(source))
        if event_type is not None:
            clauses.append("event_type = ?")
            params.append(self._enum_or_str(event_type))
        if entity_id is not None:
            clauses.append("entity_id = ?")
            params.append(entity_id)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT payload_json FROM events {where_sql};"

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()

        results: List[CommonEventEnvelope] = []
        for row in rows:
            ev = CommonEventEnvelope.model_validate_json(row["payload_json"])
            event_time = ev.received_at or ev.ts
            if start_time is not None and event_time < start_time:
                continue
            if end_time is not None and event_time > end_time:
                continue
            results.append(ev)

        # Deterministic ordering identical to ThreadSafeInMemoryEventRepository
        results.sort(key=lambda x: (x.received_at or x.ts, x.ts, str(x.event_id)))
        return results[offset : offset + limit]

    def get_campaigns(self) -> List[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT campaign_id FROM events ORDER BY campaign_id ASC;"
            ).fetchall()
            return [row["campaign_id"] for row in rows]

    def get_runs(self, campaign_id: str) -> List[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT run_id FROM events WHERE campaign_id = ? ORDER BY run_id ASC;",
                (campaign_id,),
            ).fetchall()
            return [row["run_id"] for row in rows]

    def clear(self) -> None:
        """Helper for test isolation."""
        with self._lock:
            with self._conn:
                self._conn.execute("DELETE FROM events;")

    def close(self) -> None:
        """Closes the underlying SQLite connection cleanly."""
        with self._lock:
            self._conn.close()