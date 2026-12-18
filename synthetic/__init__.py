"""
C2-First Synthetic Scenario Package for Project 07 Red Analytics.
"""

from .c2_scenarios import (
    C2_SCENARIOS,
    C2ScenarioDefinition,
    build_beacon_recovery_event,
    generate_c2_scenario_envelopes,
    generate_c2_scenario_payloads,
    list_c2_scenarios,
)

__all__ = [
    "C2_SCENARIOS",
    "C2ScenarioDefinition",
    "build_beacon_recovery_event",
    "list_c2_scenarios",
    "generate_c2_scenario_payloads",
    "generate_c2_scenario_envelopes",
]
