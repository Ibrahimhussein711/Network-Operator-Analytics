import concurrent.futures
import copy
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import pytest

from api.app import create_app
from api.config import EnvironmentEnum, IngestionSettings
from api.dependencies import get_event_repository, get_lifecycle_tracker
from api.storage.interface import IngestionResultStatus
from api.storage.sqlite import SQLiteEventRepository
from engine.tracker import LifecycleTracker
from models.envelope import CommonEventEnvelope


@pytest.fixture
def sqlite_db_path(tmp_path):
    return str(tmp_path / "test_p7_analytics.db")


@pytest.fixture
def sqlite_repo(sqlite_db_path):
    repo = SQLiteEventRepository(db_path=sqlite_db_path)
    yield repo
    repo.close()


@pytest.fixture
def sample_event(canonical_events):
    raw = copy.deepcopy(canonical_events["agent_registered"])
    raw["received_at"] = datetime.now(timezone.utc)
    return CommonEventEnvelope.model_validate(raw)


def test_sqlite_save_duplicate_conflict_and_isolation(sqlite_repo, sample_event):
    """Verifies CREATED, DUPLICATE, CONFLICT, and deep-copy isolation in SQLite."""
    outcome1 = sqlite_repo.save_if_absent(sample_event, "hash-aaa-111")
    assert outcome1.status == IngestionResultStatus.CREATED
    assert sqlite_repo.count() == 1

    # Duplicate with same hash
    outcome2 = sqlite_repo.save_if_absent(sample_event, "hash-aaa-111")
    assert outcome2.status == IngestionResultStatus.DUPLICATE
    assert sqlite_repo.count() == 1

    # Conflict with different hash
    outcome3 = sqlite_repo.save_if_absent(sample_event, "hash-mutated-conflict")
    assert outcome3.status == IngestionResultStatus.CONFLICT
    assert sqlite_repo.count() == 1

    # Mutating returned object must not affect stored record
    returned = sqlite_repo.get_by_id(sample_event.event_id)
    assert returned is not None
    returned.campaign_id = "mutated-locally"
    fresh = sqlite_repo.get_by_id(sample_event.event_id)
    assert fresh is not None
    assert fresh.campaign_id == sample_event.campaign_id


def test_sqlite_persists_across_reopen(sqlite_db_path, sample_event):
    """Verifies events survive closing the database connection and reopening from disk."""
    repo1 = SQLiteEventRepository(db_path=sqlite_db_path)
    outcome = repo1.save_if_absent(sample_event, "persist-hash-1")
    assert outcome.status == IngestionResultStatus.CREATED
    assert repo1.count() == 1
    repo1.close()

    # Reopen from the exact same SQLite file on disk
    repo2 = SQLiteEventRepository(db_path=sqlite_db_path)
    try:
        assert repo2.count() == 1
        restored = repo2.get_by_id(sample_event.event_id)
        assert restored is not None
        assert restored.event_id == sample_event.event_id
        assert restored.campaign_id == sample_event.campaign_id
        assert repo2.get_campaigns() == [sample_event.campaign_id]
        assert repo2.get_runs(sample_event.campaign_id) == [sample_event.run_id]
    finally:
        repo2.close()


def test_sqlite_query_filters_and_health(sqlite_repo, canonical_events):
    """Verifies query filtering and health check reporting on SQLite."""
    assert sqlite_repo.is_healthy() is True

    raw1 = copy.deepcopy(canonical_events["agent_registered"])
    raw1["received_at"] = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    ev1 = CommonEventEnvelope.model_validate(raw1)

    raw2 = copy.deepcopy(canonical_events["transfer_started"])
    raw2["received_at"] = raw1["received_at"] + timedelta(seconds=5)
    ev2 = CommonEventEnvelope.model_validate(raw2)

    sqlite_repo.save_if_absent(ev1, "h1")
    sqlite_repo.save_if_absent(ev2, "h2")

    all_events = sqlite_repo.query_events()
    assert len(all_events) == 2
    assert all_events[0].event_id == ev1.event_id
    assert all_events[1].event_id == ev2.event_id

    only_p6 = sqlite_repo.query_events(source="p6_exfil")
    assert len(only_p6) == 1
    assert only_p6[0].event_id == ev2.event_id

    sqlite_repo.set_healthy(False)
    assert sqlite_repo.is_healthy() is False


def test_sqlite_concurrent_identical_submissions(sqlite_repo, sample_event):
    """10 threads submitting the same event concurrently produce 1 CREATED and 9 DUPLICATE."""
    results = []

    def submit():
        cloned = copy.deepcopy(sample_event)
        return sqlite_repo.save_if_absent(cloned, "concurrent-sqlite-hash").status

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(submit) for _ in range(10)]
        for f in concurrent.futures.as_completed(futures):
            results.append(f.result())

    assert results.count(IngestionResultStatus.CREATED) == 1
    assert results.count(IngestionResultStatus.DUPLICATE) == 9
    assert sqlite_repo.count() == 1


def test_startup_lifespan_replays_persisted_events_into_tracker(sqlite_db_path, canonical_events):
    """Verifies app startup restores persisted SQLite events into a fresh LifecycleTracker."""
    raw1 = copy.deepcopy(canonical_events["agent_registered"])
    raw1["received_at"] = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    ev1 = CommonEventEnvelope.model_validate(raw1)

    raw2 = copy.deepcopy(canonical_events["transfer_started"])
    raw2["received_at"] = raw1["received_at"] + timedelta(seconds=3)
    ev2 = CommonEventEnvelope.model_validate(raw2)

    repo1 = SQLiteEventRepository(db_path=sqlite_db_path)
    repo1.save_if_absent(ev1, "replay-h1")
    repo1.save_if_absent(ev2, "replay-h2")
    repo1.close()

    # Simulate a server restart with a reopened SQLite repo and an empty tracker
    reopened_repo = SQLiteEventRepository(db_path=sqlite_db_path)
    fresh_tracker = LifecycleTracker()
    test_settings = IngestionSettings(
        ENVIRONMENT=EnvironmentEnum.TESTING,
        WATCHDOG_AUTO_EVALUATE=False,
    )
    app = create_app(test_settings)
    app.dependency_overrides[get_event_repository] = lambda: reopened_repo
    app.dependency_overrides[get_lifecycle_tracker] = lambda: fresh_tracker

    try:
        with TestClient(app) as client:
            res = client.get("/api/v1/health/ready")
            assert res.status_code == 200
            assert reopened_repo.count() == 2

        entities = fresh_tracker.get_all_entities()
        assert len(entities) == 2
        assert fresh_tracker.get_entity(ev1.campaign_id, ev1.run_id, ev1.correlation.entity_id) is not None
        assert fresh_tracker.get_entity(ev2.campaign_id, ev2.run_id, ev2.correlation.entity_id) is not None
    finally:
        reopened_repo.close()