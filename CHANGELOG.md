# Changelog

## Work Packages Summary (WP1 – WP9)

### WP1 — Real Time-Based Timeline
- Added `GET /api/v1/analytics/timeline` (`api/routes/analytics.py`) returning time-bucketed event counts split by source (`p4_c2`, `p5_shell`, `p6_exfil`, `p7_analytics`) with `alert_markers`.
- Replaced the decorative chart in `frontend/src/pages/OverviewPage.tsx` with an interactive time-bucketed SVG timeline + hover details and live WebSocket updates.
- Added per-entity swimlane timeline grouped under parent agents in `frontend/src/pages/RunExplorerPage.tsx`.

### WP2 — Complete Failure Alerting
- Extended `LifecycleTracker._handle_failure_alert` (`engine/tracker.py`) to raise critical, deduplicated, run-scoped alerts for `connection_failed` (session failure) and `transfer_failed` (exfiltration failure) alongside `task_failed` and `agent_failed`.
- Added unit test in `tests/test_lifecycle_invariants.py` and extended `scripts/verify_e2e.py` Step 10.

### WP3 — Hosts and Techniques Views
- Added Host Summary table and interactive Host Detail Drawer in `frontend/src/pages/EntitiesPage.tsx`.
- Added Per-Technique Operational Summary table (events, success, failed, stalled/timeout, hosts affected) in `frontend/src/pages/MitrePage.tsx`.

### WP4 — Run Comparison and Campaign Report
- Enhanced `frontend/src/pages/RunComparisonPage.tsx` with outcome badges, metric deltas, side-by-side bar charts, and a "What Changed" summary.
- Enhanced `frontend/src/pages/ReportsPage.tsx` with timeline summary, alerts summary, embedded `run-01` vs `run-02` comparison, visible **SIMULATED DATA NOTICE**, and a Print / PDF action with `@media print` styling.

### WP5 — Visual Polish and UX
- Added toast notifications for new alerts/errors, newly arrived event row flash highlights, keyboard focus-visible rings, ARIA labels, loading skeletons, topology node-type filter toggles (`Agents/Tasks`, `Hosts`, `Destinations`), and an in-app **Two-Run Demo Guide** modal (`Header.tsx`, `App.tsx`, `index.css`).

### WP6 — Integration Readiness
- Externalized P4 C2 kind/source mappings to `adapters/c2_field_mapping.json` loaded by `adapters/c2_adapter.py`.
- Added `docs/C2_INGEST_CONTRACT.md` with payload shapes, `curl` examples, error codes, idempotency, and provenance rules.
- Added `scripts/replay_c2_log.py` for JSON/NDJSON replay with `--speed`.
- Added 5 MiB request size limit middleware (`413 Payload Too Large`) in `api/app.py` and unit tests in `tests/test_c2_adapter.py`.

### WP7 — Demo and Operations
- Added `POST /api/v1/c2/reset` (synthetic mode only) with confirmation dialog in `C2OperationsPage.tsx`.
- Added `GET /api/v1/campaigns/{campaign_id}/export` and `POST /api/v1/campaigns/import` JSON bundle endpoints with UI controls in `CampaignManagerPage.tsx`.
- Added `scripts/run_demo.ps1`, `scripts/run_demo.sh`, `Dockerfile`, `docker-compose.yml`, and `docs/DEMO_SCRIPT.md` (5-minute live demo script).

### WP8 — Tests and CI
- Added Vitest + React Testing Library test suite (`frontend/src/test/Dashboard.test.tsx`) covering live WS indicators, empty states, host summary drawer, and topology empty state.
- Updated `.github/workflows/ci.yml` to run `npm test` before `npm run build`.

### WP9 — Documentation Cleanup & Brief Compliance
- Rewrote `README.md` to reflect the canonical two-run `gen_c2_traffic.py` architecture, documented the synthetic-C2 deviation (pending written instructor confirmation), and removed obsolete references.
- Updated `docs/DATA_MODEL.md` with entity/timeline relationships and Mermaid diagram.
- Created `docs/BRIEF_COMPLIANCE.md` (full CYBER-N201 Project 07 milestone & deliverable compliance matrix), `docs/USABILITY_TEST_TEMPLATE.md` (empty fields only), and `CHANGELOG.md`.
