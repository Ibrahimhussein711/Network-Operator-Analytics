"""
Unit tests for C2-First Synthetic Scenarios (5 deterministic scenarios).
Verifies strict schema compliance, simulated provenance flags, and deterministic seeding.
"""

from synthetic import (
    C2_SCENARIOS,
    generate_c2_scenario_envelopes,
    generate_c2_scenario_payloads,
    list_c2_scenarios,
)


def test_five_c2_scenarios_registered():
    scenarios = list_c2_scenarios()
    assert len(scenarios) == 5
    ids = {s["scenario_id"] for s in scenarios}
    assert ids == {
        "normal_c2_lifecycle",
        "multi_agent_host_correlation",
        "shell_lifecycle",
        "exfiltration_lifecycle",
        "beacon_lost_agent_stall",
    }


def test_all_c2_scenarios_produce_valid_simulated_envelopes():
    for scenario_id in C2_SCENARIOS:
        envelopes = generate_c2_scenario_envelopes(
            scenario_id=scenario_id,
            campaign_id=f"test-{scenario_id}",
            run_id="run-01",
            seed=42,
        )
        assert len(envelopes) >= 2
        assert all(ev.metadata.is_simulated is True for ev in envelopes)
        assert all(ev.metadata.provenance.value == "simulated" for ev in envelopes)


def test_c2_scenarios_are_deterministic_with_seed():
    for scenario_id in C2_SCENARIOS:
        p1 = generate_c2_scenario_payloads(scenario_id, campaign_id="det-camp", run_id="run-01", seed=123)
        p2 = generate_c2_scenario_payloads(scenario_id, campaign_id="det-camp", run_id="run-01", seed=123)
        assert p1 == p2
