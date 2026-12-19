from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import List, Optional
from uuid import UUID

from models.campaign import CampaignRecord, CampaignStatusEnum, RunRecord, RunStatusEnum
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
            self._conn.execute("PRAGMA foreign_keys=ON;")

            with self._conn:
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS campaigns (
                        campaign_id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        description TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'ACTIVE',
                        is_legacy INTEGER NOT NULL DEFAULT 0,
                        metadata_json TEXT NOT NULL DEFAULT '{}'
                    );
                    """
                )
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_campaigns_status ON campaigns (status);"
                )
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS runs (
                        run_id TEXT NOT NULL,
                        campaign_id TEXT NOT NULL,
                        scenario_id TEXT,
                        scenario_name TEXT,
                        run_name TEXT,
                        status TEXT NOT NULL DEFAULT 'CREATED',
                        started_at TEXT NOT NULL,
                        completed_at TEXT,
                        config_snapshot_json TEXT NOT NULL DEFAULT '{}',
                        final_outcome TEXT,
                        is_legacy INTEGER NOT NULL DEFAULT 0,
                        metadata_json TEXT NOT NULL DEFAULT '{}',
                        PRIMARY KEY (campaign_id, run_id),
                        FOREIGN KEY (campaign_id) REFERENCES campaigns (campaign_id) ON DELETE RESTRICT
                    );
                    """
                )
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_runs_run_id ON runs (run_id);"
                )
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_runs_campaign_status ON runs (campaign_id, status);"
                )
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_runs_scenario ON runs (scenario_id);"
                )
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_runs_started_at ON runs (started_at);"
                )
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
                self._migrate_legacy_events_unlocked()

    def _migrate_legacy_events_unlocked(self) -> None:
        """
        Idempotent migration: backfills persistent Campaign and Run records for any
        pre-existing events that do not yet have corresponding Campaign/Run rows.
        Marks them is_legacy=1 without modifying or deleting any event rows.
        """
        rows = self._conn.execute(
            """
            SELECT campaign_id, run_id, MIN(ts) AS min_ts, MAX(ts) AS max_ts
            FROM events
            GROUP BY campaign_id, run_id;
            """
        ).fetchall()
        now_iso = datetime.now(timezone.utc).isoformat()
        for r in rows:
            cid = r["campaign_id"]
            rid = r["run_id"]
            min_ts = r["min_ts"] or now_iso
            max_ts = r["max_ts"] or now_iso
            self._conn.execute(
                """
                INSERT OR IGNORE INTO campaigns (
                    campaign_id, name, description, created_at, updated_at, status, is_legacy, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, 1, '{}');
                """,
                (cid, cid, "Migrated from legacy event records", min_ts, max_ts, CampaignStatusEnum.ACTIVE.value),
            )
            self._conn.execute(
                """
                INSERT OR IGNORE INTO runs (
                    run_id, campaign_id, run_name, status, started_at, completed_at,
                    config_snapshot_json, final_outcome, is_legacy, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, '{}', 'LEGACY', 1, '{}');
                """,
                (rid, cid, rid, RunStatusEnum.COMPLETED.value, min_ts, max_ts),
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

                self._ensure_campaign_and_run_unlocked(event.campaign_id, event.run_id, is_legacy=False)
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
                """
                SELECT campaign_id FROM campaigns
                UNION
                SELECT DISTINCT campaign_id FROM events
                ORDER BY campaign_id ASC;
                """
            ).fetchall()
            return [row["campaign_id"] for row in rows]

    def get_runs(self, campaign_id: str) -> List[str]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT run_id FROM runs WHERE campaign_id = ?
                UNION
                SELECT DISTINCT run_id FROM events WHERE campaign_id = ?
                ORDER BY run_id ASC;
                """,
                (campaign_id, campaign_id),
            ).fetchall()
            return [row["run_id"] for row in rows]

    def _ensure_campaign_and_run_unlocked(
        self,
        campaign_id: str,
        run_id: str,
        is_legacy: bool = False,
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        desc = "Migrated from legacy event records" if is_legacy else "Auto-registered from ingested telemetry"
        self._conn.execute(
            """
            INSERT OR IGNORE INTO campaigns (
                campaign_id, name, description, created_at, updated_at, status, is_legacy, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, '{}');
            """,
            (campaign_id, campaign_id, desc, now_iso, now_iso, CampaignStatusEnum.ACTIVE.value, 1 if is_legacy else 0),
        )
        self._conn.execute(
            """
            INSERT OR IGNORE INTO runs (
                run_id, campaign_id, run_name, status, started_at, config_snapshot_json,
                final_outcome, is_legacy, metadata_json
            ) VALUES (?, ?, ?, ?, ?, '{}', ?, ?, '{}');
            """,
            (
                run_id,
                campaign_id,
                run_id,
                RunStatusEnum.COMPLETED.value if is_legacy else RunStatusEnum.RUNNING.value,
                now_iso,
                "LEGACY" if is_legacy else None,
                1 if is_legacy else 0,
            ),
        )

    def ensure_campaign_and_run(self, campaign_id: str, run_id: str, is_legacy: bool = False) -> None:
        with self._lock:
            with self._conn:
                self._ensure_campaign_and_run_unlocked(campaign_id, run_id, is_legacy=is_legacy)

    @staticmethod
    def _row_to_campaign(row: sqlite3.Row) -> CampaignRecord:
        return CampaignRecord(
            campaign_id=row["campaign_id"],
            name=row["name"],
            description=row["description"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            status=CampaignStatusEnum(row["status"]),
            is_legacy=bool(row["is_legacy"]),
            metadata=json.loads(row["metadata_json"] or "{}"),
        )

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> RunRecord:
        return RunRecord(
            run_id=row["run_id"],
            campaign_id=row["campaign_id"],
            scenario_id=row["scenario_id"],
            scenario_name=row["scenario_name"],
            run_name=row["run_name"],
            status=RunStatusEnum(row["status"]),
            started_at=datetime.fromisoformat(row["started_at"]),
            completed_at=datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None,
            config_snapshot=json.loads(row["config_snapshot_json"] or "{}"),
            final_outcome=row["final_outcome"],
            is_legacy=bool(row["is_legacy"]),
            metadata=json.loads(row["metadata_json"] or "{}"),
        )

    def save_campaign(self, campaign: CampaignRecord) -> CampaignRecord:
        with self._lock:
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO campaigns (
                        campaign_id, name, description, created_at, updated_at, status, is_legacy, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(campaign_id) DO UPDATE SET
                        name = excluded.name,
                        description = excluded.description,
                        updated_at = excluded.updated_at,
                        status = excluded.status,
                        is_legacy = excluded.is_legacy,
                        metadata_json = excluded.metadata_json;
                    """,
                    (
                        campaign.campaign_id,
                        campaign.name,
                        campaign.description,
                        campaign.created_at.isoformat(),
                        campaign.updated_at.isoformat(),
                        campaign.status.value,
                        1 if campaign.is_legacy else 0,
                        json.dumps(campaign.metadata),
                    ),
                )
        return self.get_campaign(campaign.campaign_id) or campaign

    def get_campaign(self, campaign_id: str) -> Optional[CampaignRecord]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM campaigns WHERE campaign_id = ?;",
                (campaign_id,),
            ).fetchone()
            return self._row_to_campaign(row) if row else None

    def list_campaigns(self, include_archived: bool = True) -> List[CampaignRecord]:
        with self._lock:
            if include_archived:
                rows = self._conn.execute(
                    "SELECT * FROM campaigns ORDER BY created_at DESC;"
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM campaigns WHERE status != 'ARCHIVED' ORDER BY created_at DESC;"
                ).fetchall()
            return [self._row_to_campaign(r) for r in rows]

    def save_run(self, run: RunRecord) -> RunRecord:
        with self._lock:
            with self._conn:
                now_iso = datetime.now(timezone.utc).isoformat()
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO campaigns (
                        campaign_id, name, description, created_at, updated_at, status, is_legacy, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, 'ACTIVE', 0, '{}');
                    """,
                    (run.campaign_id, run.campaign_id, "Auto-registered campaign", now_iso, now_iso),
                )
                self._conn.execute(
                    """
                    INSERT INTO runs (
                        run_id, campaign_id, scenario_id, scenario_name, run_name, status,
                        started_at, completed_at, config_snapshot_json, final_outcome, is_legacy, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(campaign_id, run_id) DO UPDATE SET
                        scenario_id = excluded.scenario_id,
                        scenario_name = excluded.scenario_name,
                        run_name = excluded.run_name,
                        status = excluded.status,
                        completed_at = excluded.completed_at,
                        config_snapshot_json = excluded.config_snapshot_json,
                        final_outcome = excluded.final_outcome,
                        is_legacy = excluded.is_legacy,
                        metadata_json = excluded.metadata_json;
                    """,
                    (
                        run.run_id,
                        run.campaign_id,
                        run.scenario_id,
                        run.scenario_name,
                        run.run_name,
                        run.status.value,
                        run.started_at.isoformat(),
                        run.completed_at.isoformat() if run.completed_at else None,
                        json.dumps(run.config_snapshot),
                        run.final_outcome,
                        1 if run.is_legacy else 0,
                        json.dumps(run.metadata),
                    ),
                )
        return self.get_run(run.run_id, campaign_id=run.campaign_id) or run

    def get_run(self, run_id: str, campaign_id: Optional[str] = None) -> Optional[RunRecord]:
        with self._lock:
            if campaign_id is not None:
                row = self._conn.execute(
                    "SELECT * FROM runs WHERE campaign_id = ? AND run_id = ?;",
                    (campaign_id, run_id),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM runs WHERE run_id = ? ORDER BY started_at DESC LIMIT 1;",
                    (run_id,),
                ).fetchone()
            return self._row_to_run(row) if row else None

    def list_runs(
        self,
        campaign_id: Optional[str] = None,
        scenario_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[RunRecord]:
        clauses = []
        params: List[str] = []
        if campaign_id is not None:
            clauses.append("campaign_id = ?")
            params.append(campaign_id)
        if scenario_id is not None:
            clauses.append("scenario_id = ?")
            params.append(scenario_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM runs {where_sql} ORDER BY started_at DESC;",
                params,
            ).fetchall()
            return [self._row_to_run(r) for r in rows]

    def clear(self) -> None:
        """Helper for test isolation."""
        with self._lock:
            with self._conn:
                self._conn.execute("DELETE FROM events;")
                self._conn.execute("DELETE FROM runs;")
                self._conn.execute("DELETE FROM campaigns;")

    def close(self) -> None:
        """Closes the underlying SQLite connection cleanly."""
        with self._lock:
            self._conn.close()