# Project 07 — Official Brief Compliance Matrix (`CYBER-N201`)

**Source of Truth for Requirements:** *Network Security — Team Projects Brief · CYBER-N201*, Section **07. Red — Network Operator Analytics** (Pages 7–8).  
**Source of Truth for Implementation:** This repository (`c:\Project07_Red_Analytics`).

> **Documented Deviation (Pending Written Confirmation):** Per verbal instructor guidance, integration with live external output from Projects 04, 05, and 06 is not mandatory for the current milestone, and a canonical synthetic C2 generator (`gen_c2_traffic.py`) is acceptable. This deviation has **not** yet been confirmed in writing (**human task – not done**). All synthetic/demo telemetry is strictly labeled `is_simulated=true` (`provenance="simulated"`) and is **never** presented as real exercise data.

---

## 1. Weekly Milestones (Weeks 1–12)

| Week | Exact Milestone Text (Brief) | Implementation (Files / Components) | Verification & Testing | Status |
|---|---|---|---|---|
| **Wk 1–3** | Design the data model | `schemas/event.schema.json`, `models/envelope.py`, `models/campaign.py`, `models/details/*.py`, `api/storage/sqlite.py`, `docs/DATA_MODEL.md` | Verified via `tests/test_pydantic_models.py`, `tests/test_json_schema.py`, `tests/test_schema_parity.py`, `tests/api/test_sqlite_repository.py` (within `161` passing pytest tests) | **COMPLETED** |
| **Wk 4–6** | Build the dashboard against Project 4's C2 data with real-time updates | `POST /api/v1/c2/ingest` (`api/routes/c2.py`), `adapters/c2_adapter.py`, `adapters/c2_field_mapping.json`, `api/ws.py` (`/api/v1/ws/live`), `frontend/src/App.tsx`, `frontend/src/pages/OverviewPage.tsx`, `frontend/src/pages/C2OperationsPage.tsx` | Verified via `tests/test_c2_adapter.py`, `tests/api/test_websocket_live.py`, `scripts/verify_e2e.py` (Steps 3–4), `frontend/src/test/Dashboard.test.tsx` (`4` Vitest tests). **Note:** Tested against synthetic/fixture C2 payloads, not real P4 server output. | **PARTIAL** *(real P4 output not verified; synthetic/fixture verified)* |
| **Wk 7–8** | Integrate Projects 5 and 6's shell/exfil data alongside Project 4's | C2-relayed P5 (`p5_shell`) and P6 (`p6_exfil`) mapping in `adapters/c2_adapter.py`, `adapters/c2_field_mapping.json`, `models/details/p5_shell.py`, `models/details/p6_exfil.py`, `engine/tracker.py` | Verified via `tests/test_c2_adapter.py`, `scripts/verify_e2e.py` (Steps 5–6), and `gen_c2_traffic.py`. **Note:** Tested with C2-relayed synthetic fixtures only; real P5/P6 output not verified. | **PARTIAL** *(real P5/P6 output not verified; synthetic/fixture verified)* |
| **Wk 9** | Add alerting for a stalled or failed technique | `engine/watchdog.py` (`beacon_missed`, `task_stalled`, `transfer_stalled`, `timeout_expired`), `engine/tracker.py` (`task_failed`, `agent_failed`, `connection_failed`, `transfer_failed`), `frontend/src/pages/AlertsPage.tsx` | Verified via `tests/engine/test_watchdog_*.py`, `tests/test_lifecycle_invariants.py`, `tests/test_lifecycle_recovery_and_isolation.py`, `scripts/verify_e2e.py` (Step 10) | **COMPLETED** |
| **Wk 10** | Add historical comparison across more than one exercise run | `GET /api/v1/analytics/campaigns/{campaign_id}/compare` (`api/routes/analytics.py`), `frontend/src/pages/RunComparisonPage.tsx`, `frontend/src/pages/RunExplorerPage.tsx` | Verified via `tests/test_campaign_run_management.py`, `tests/test_run_comparison_and_scenarios.py`, live HTTP check (`run-01` vs `run-02`), `npm run build` | **COMPLETED** |
| **Wk 11** | Run it during a supervised lab exercise | Operational readiness: `scripts/run_demo.ps1`, `scripts/run_demo.sh`, `Dockerfile`, `docker-compose.yml`, `docs/DEMO_SCRIPT.md` | **Human task – not done:** No supervised multi-team lab exercise has been executed yet. | **NOT DONE** *(human task – not done)* |
| **Wk 12** | Publish a campaign report from real exercise data | `GET /api/v1/analytics/campaigns/{campaign_id}/report`, `frontend/src/pages/ReportsPage.tsx` (Markdown, JSON, CSV, Print/PDF, SIMULATED DATA NOTICE) | Report pipeline verified via `scripts/verify_e2e.py` (Step 12) and `npm run build` on **simulated** data only; no real multi-project exercise report exists. | **PARTIAL** *(verified on simulated data only; real exercise data not done)* |

---

## 2. Final Deliverables (Brief Page 8)

| # | Exact Deliverable Text (Brief) | Implementation (Files / Components) | Verification & Testing | Status |
|---|---|---|---|---|
| **1** | A working dashboard (git repo + README) integrated with all three of Projects 4-6's real output data, updating in real time | `api/app.py`, `api/routes/c2.py`, `api/ws.py`, `adapters/c2_adapter.py`, `adapters/c2_field_mapping.json`, `frontend/src/*`, `README.md` | Dashboard build (`npm run build`), Vitest (`4` tests), `pytest` (`161` tests), `verify_e2e.py` (`12/12`), Docker container running. Real P4/P5/P6 output integration is **not** verified (deviation per instructor verbal guidance, pending written confirmation). | **PARTIAL** *(real P4–P6 output not verified; synthetic pipeline verified)* |
| **2** | A documented data model: hosts, tasks, timeline, and how they relate | `docs/DATA_MODEL.md` (with Mermaid ER & lifecycle diagram), `schemas/event.schema.json`, `models/envelope.py`, `docs/C2_INGEST_CONTRACT.md` | Schema parity & Pydantic validation tested in `tests/test_schema_parity.py`, `tests/test_json_schema.py`, `tests/test_pydantic_models.py` | **COMPLETED** |
| **3** | Alerting when a technique stalls or fails to reach its target | `engine/watchdog.py`, `engine/tracker.py`, `api/routes/analytics.py` (`/analytics/alerts`), `frontend/src/pages/AlertsPage.tsx`, toast notifications in `frontend/src/App.tsx` | Verified by `tests/test_lifecycle_invariants.py`, `tests/engine/test_watchdog_*.py`, `scripts/verify_e2e.py` Step 10 (`task_failed`, `connection_failed`, `transfer_failed`, `timeout_expired`) | **COMPLETED** |
| **4** | Historical comparison across at least two separate exercise runs | `api/routes/analytics.py` (`/compare`), `api/routes/campaigns.py`, `frontend/src/pages/RunComparisonPage.tsx` | Verified by `tests/test_campaign_run_management.py`, `tests/test_run_comparison_and_scenarios.py`, and live `run-01` vs `run-02` comparison | **COMPLETED** |
| **5** | A generated campaign report built from a real, multi-project lab exercise — not synthetic dashboard data | `frontend/src/pages/ReportsPage.tsx`, `api/routes/analytics.py` (`/report`) | Exported reports work on simulated data and display **SIMULATED DATA NOTICE**. No real multi-project lab exercise report has been generated. | **NOT DONE** *(only simulated data tested; human/lab exercise required)* |
| **6** | A usability pass: a teammate outside the project uses the dashboard cold and gives written feedback you act on | Blank template prepared at `docs/USABILITY_TEST_TEMPLATE.md` | **Human task – not done:** No external teammate has completed the cold usability pass or provided written feedback yet. | **NOT DONE** *(human task – not done)* |
| **7** | A live demo during a real (lab-only) exercise | 5-minute demo script prepared at `docs/DEMO_SCRIPT.md`, plus `scripts/run_demo.ps1`, `scripts/run_demo.sh`, `docker-compose.yml` | **Human task – not done:** Local/Docker synthetic demo verified; live lab-only exercise demo has not yet been performed. | **NOT DONE** *(human task – not done)* |

---

## 3. Core Project Description & Governance Items

| Requirement | Implementation (Files / Components) | Verification & Testing | Status |
|---|---|---|---|
| **Track which lab hosts were reached** | Host Summary table + Detail Drawer (`frontend/src/pages/EntitiesPage.tsx`), `engine/intelligence.py` (`build_attack_topology`) | `tests/test_intelligence.py`, `frontend/src/test/Dashboard.test.tsx`, `npm run build` | **COMPLETED** |
| **Track which technique was used** | MITRE ATT&CK matrix + Per-Technique Summary (`frontend/src/pages/MitrePage.tsx`, `engine/intelligence.py`) | `tests/test_intelligence.py`, `npm run build` | **COMPLETED** |
| **Real-time timeline of the exercise** | `GET /api/v1/analytics/timeline` (`api/routes/analytics.py`), SVG timeline (`OverviewPage.tsx`), Entity swimlanes (`RunExplorerPage.tsx`), WS updates (`api/ws.py`) | `tests/test_intelligence.py` (`test_timeline_endpoint_buckets_and_alert_markers`), `tests/api/test_websocket_live.py`, `npm run build` | **COMPLETED** |
| **Instructor written approval for synthetic C2 deviation** | Documented in `README.md` and this matrix | **Human task – not done:** Verbal guidance only; written sign-off still required. | **NOT DONE** *(human task – not done)* |
