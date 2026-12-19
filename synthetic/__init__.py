"""
Canonical Synthetic C2 Traffic Package for Project 07 Red Analytics.
Delegates directly to gen_c2_traffic.py as the single canonical synthetic generator.
"""

from gen_c2_traffic import (
    AGENTS,
    PRIMARY_DEMO_RUNS,
    PROFILES,
    build_plan,
    generate_run_events,
)

__all__ = [
    "AGENTS",
    "PRIMARY_DEMO_RUNS",
    "PROFILES",
    "build_plan",
    "generate_run_events",
]
