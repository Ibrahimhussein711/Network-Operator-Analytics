# Legacy Implementation Archive

This directory contains components from the pre-C2-first architecture that were archived during the Project 07 C2-first refactor. They are kept for historical reference and are **not** imported or executed by the active runtime, frontend build, or test suite.

## What Was Archived

| Subdirectory | Archived Files | Reason | Replaced By |
| :--- | :--- | :--- | :--- |
| `scenarios/` | `scenarios.py` | Old 7-scenario mixed P4/P5/P6 synthetic generator collection and `/demo/inject` workflow. | `synthetic/c2_scenarios.py` (5 deterministic C2-first scenarios routed through `adapters/c2_adapter.py`). |
| `generators/` | `base.py`, `p4_generator.py`, `p5_generator.py`, `p6_generator.py`, `runner.py` | Standalone per-project synthetic generators and legacy CLI runner that bypassed the C2 relay adapter. | `synthetic/c2_scenarios.py` & `synthetic/c2_runner.py` (C2-first scenario engine & CLI runner). |
| `adapters/` | `zeek_adapter.py`, `zeek_conn_sample.log`, `zeek_pivot_run2.log` | Zeek `conn.log` adapter and sample logs from the pre-C2 multi-adapter phase. | `adapters/c2_adapter.py` & `adapters/normalizer.py` (single upstream P4 C2 interface). |
| `frontend/` | `static_index.html` | Legacy single-file static HTML fallback dashboard (`static/index.html`). | `frontend/` React + TypeScript + Vite SPA built into `frontend/dist/`. |
| `documentation/` | `USABILITY_FEEDBACK.md` | Early v1/v2 usability audit notes for the legacy UI. | Updated `README.md` and `docs/DATA_MODEL.md`. |

## How to Recover

If you need to inspect or temporarily restore any archived file:

1. Copy the desired file back from `archive/legacy/<category>/` or view its git history:
   ```powershell
   git log --follow -- archive/legacy/scenarios/scenarios.py
   ```
2. Do **not** re-enable legacy imports in `api/`, `engine/`, `adapters/`, or `frontend/src/` without routing telemetry through `adapters/c2_adapter.py` and preserving explicit `is_simulated` / provenance semantics.
