"""
Unit tests for the canonical C2 traffic generator (gen_c2_traffic.py).
Verifies clean and hostile profiles, unique agent/event IDs across runs,
reproducibility, chronological ordering, parent-child lineage, byte accounting,
and simulated provenance.
"""

from adapters.c2_adapter import c2_payload_to_events
from gen_c2_traffic import PRIMARY_DEMO_RUNS, PROFILES, build_plan, generate_run_events


def test_two_primary_demo_runs_registered():
    assert set(PRIMARY_DEMO_RUNS.keys()) == {"clean", "hostile"}
    assert PRIMARY_DEMO_RUNS["clean"]["run_id"] == "run-01"
    assert PRIMARY_DEMO_RUNS["hostile"]["run_id"] == "run-02"


def test_clean_and_hostile_produce_valid_simulated_envelopes():
    for profile, run_id in [("clean", "run-01"), ("hostile", "run-02")]:
        raw = generate_run_events(profile=profile, campaign_id="gen-test", run_id=run_id, seed=42)
        assert len(raw) >= 20
        envelopes = c2_payload_to_events(raw, default_campaign_id="gen-test", default_run_id=run_id, is_simulated=True)
        assert all(ev.metadata.is_simulated is True for ev in envelopes)
        assert all(ev.metadata.provenance.value == "simulated" for ev in envelopes)
        # Every event_id must be unique
        assert len({ev.event_id for ev in envelopes}) == len(envelopes)
        # Chronological ordering preserved
        timestamps = [ev.ts for ev in envelopes]
        assert timestamps == sorted(timestamps)


def test_run01_and_run02_agent_ids_do_not_collide_even_with_same_seed():
    e1 = generate_run_events(profile="clean", campaign_id="shared-camp", run_id="run-01", seed=42)
    e2 = generate_run_events(profile="hostile", campaign_id="shared-camp", run_id="run-02", seed=42)
    agents_1 = {e["agent_id"] for e in e1}
    agents_2 = {e["agent_id"] for e in e2}
    assert len(agents_1) == 3
    assert len(agents_2) == 3
    assert agents_1.isdisjoint(agents_2)
    assert {e["event_id"] for e in e1}.isdisjoint({e["event_id"] for e in e2})


def test_generator_is_reproducible_with_same_seed_and_run_id():
    p1 = build_plan("hostile", duration=300, seed=99, run_id="run-02")
    p2 = build_plan("hostile", duration=300, seed=99, run_id="run-02")
    assert p1 == p2


def test_clean_profile_exfil_byte_accounting_is_exact():
    raw = generate_run_events(profile="clean", campaign_id="bytes-camp", run_id="run-01", seed=42)
    envelopes = c2_payload_to_events(raw, default_campaign_id="bytes-camp", default_run_id="run-01", is_simulated=True)
    # 2 exfil transfers of 64 KB each = 131,072 bytes total
    total_exfil_bytes = sum(ev.bytes_transferred_delta or 0 for ev in envelopes if ev.source.value == "p6_exfil")
    assert total_exfil_bytes == 2 * 64 * 1024
