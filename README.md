# Project 07: Red – Network Operator Analytics (C2-First Architecture)

**Project 07: Network Operator Analytics** (CYBER-N201) is a centralized, real-time cyber operations analytics platform built around a **C2-first architecture**. All telemetry—whether generated in **Synthetic Mode** or received in **Live Ingestion Mode**—flows through a single C2 ingestion, normalization, correlation, persistence, and real-time streaming pipeline.

> **Important Integration Notice:** No genuine Project 04 (P4) C2 server output has been provided or verified yet. `samples/c2_relay_sample.json` is a manually authored synthetic fixture (`is_simulated: true`) and does **not** represent a verified P4 production payload contract.

---

## 1. C2-First Architecture

```
  [Synthetic Mode: P7_SYNTHETIC_MODE=true]        [Live Mode: P7_SYNTHETIC_MODE=false]
   5 C2 Scenarios (synthetic/c2_scenarios.py)      External P4 C2 Server Telemetry
                      \                                       /
                       v                                     v
                     POST /api/v1/c2/ingest  (api/routes/c2.py)
                                         |
                                         v
                   adapters/c2_adapter.py -> adapters/normalizer.py
                                         |
                                         v
                       CommonEventEnvelope (models/envelope.py)
                                         |
          +------------------------------+------------------------------+
          v                              v                              v
   SQLite WAL Storage           LifecycleTracker &             WebSocket Broadcaster
   (api/storage/sqlite.py)      WatchdogEngine                 (/api/v1/ws/live)
```

Both operating modes use the **exact same** normalization, validation, lifecycle correlation, watchdog evaluation, SQLite storage, WebSocket delivery, and React dashboard pipeline.

---

## 2. Repository Structure

```
Project07_Red_Analytics/
├── adapters/
│   ├── c2_adapter.py        # P4 C2 Relay Adapter (C2 + relayed P5 shell / P6 exfil)
│   └── normalizer.py        # Canonical CommonEventEnvelope normalizer + provenance
├── api/
│   ├── app.py               # FastAPI factory, SQLite startup replay, watchdog worker, SPA
│   ├── config.py            # IngestionSettings (P7_SYNTHETIC_MODE, P7_TRUSTED_C2_SOURCES, etc.)
│   ├── ws.py                # WebSocket live stream (/api/v1/ws/live)
│   ├── routes/
│   │   ├── c2.py            # /api/v1/c2/ingest, /mode, /scenarios, /scenarios/{id}/run
│   │   ├── events.py        # /api/v1/events, /events/batch, GET /events
│   │   ├── analytics.py     # Overview, Entities, Alerts, MITRE, Topology, Compare, Reports
│   │   └── health.py        # /api/v1/health/live & /ready
│   └── storage/             # SQLite WAL persistence + in-memory test repository
├── engine/
│   ├── tracker.py           # LifecycleTracker (agents, tasks, sessions, transfers, alerts)
│   ├── watchdog.py          # WatchdogEngine (stall & grace-period timeout detection)
│   └── intelligence.py      # MITRE ATT&CK matrix & Attack Topology graph builder
├── models/                  # Pydantic v2 CommonEventEnvelope, enums, provenance resolver
├── synthetic/
│   ├── c2_scenarios.py      # 5 C2-first defensive simulation scenarios
│   └── c2_runner.py         # CLI runner streaming C2 scenarios to /api/v1/c2/ingest
├── samples/
│   └── c2_relay_sample.json # Manually created synthetic C2 fixture (is_simulated=true)
├── frontend/                # React + TypeScript + Vite console (built to frontend/dist/)
├── docs/
│   └── DATA_MODEL.md        # Data model, provenance, and C2 interface specification
├── scripts/
│   └── verify_e2e.py        # Automated 12-step end-to-end verification script
├── tests/                   # Automated pytest suite
└── archive/legacy/          # Archived pre-C2 scenarios, generators, Zeek adapter, and docs
```

---

## 3. Installation & Running Locally

### Prerequisites
- Python 3.10+
- Node.js 18+ (only required if rebuilding the frontend)

### Install & Launch
```powershell
pip install -r requirements.txt
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser. FastAPI serves both the API (`/api/v1/*`, `/docs`) and the built React dashboard (`frontend/dist/`).

### Rebuild Frontend (if editing `frontend/src/`)
```powershell
cd frontend
npm install
npm run build
```

---

## 4. Environment Configuration & Operating Modes

Settings are loaded from environment variables or `.env` with the `P7_` prefix (see `.env.example`):

| Variable | Default | Description |
|---|---|---|
| `P7_SYNTHETIC_MODE` | `true` | `true` = **SYNTHETIC MODE** (enables C2 synthetic scenarios). `false` = **LIVE INGESTION MODE** (disables synthetic execution, waits for external telemetry). |
| `P7_TRUSTED_C2_SOURCES` | `""` | Comma-separated list of trusted C2 `generator` / `c2_server_id` identifiers for `verified_external` provenance. |
| `P7_STORAGE_TYPE` | `sqlite` | `sqlite` or `memory`. |
| `P7_SQLITE_DB_PATH` | `data/p7_analytics.db` | SQLite WAL database path. |
| `P7_API_KEY_REQUIRED` | `false` | Require `X-API-Key` header (mandatory in `production`). |
| `P7_WATCHDOG_AUTO_EVALUATE` | `true` | Run background `WatchdogEngine` checks every `P7_WATCHDOG_INTERVAL_SEC`. |
| `P7_DEFAULT_INTERNAL_TIMEOUT_SEC` | `30` | Internal timeout policy applied when an external initiation event omits `timeout_sec` (`timeout_origin="internal_policy"`). |

### Synthetic Mode (`P7_SYNTHETIC_MODE=true`)
- Enables `/api/v1/c2/scenarios` and `/api/v1/c2/scenarios/{scenario_id}/run` as well as `python -m synthetic.c2_runner`.
- Every generated event is marked `is_simulated=true` and `provenance="simulated"`.
- The dashboard displays a **SYNTHETIC MODE** badge and allows running the 5 C2 scenarios from **C2 Operations**.

### Live Ingestion Mode (`P7_SYNTHETIC_MODE=false`)
- Synthetic scenario execution is disabled (API returns HTTP `403 Forbidden`, dashboard hides scenario buttons and shows a waiting state).
- Accepts external C2 telemetry at `POST /api/v1/c2/ingest`.
- Preserves explicit `is_simulated=true` flags and classifies external payloads as `verified_external` (only if the generator is listed in `P7_TRUSTED_C2_SOURCES`) or `unverified_external`.

---

## 5. Five C2 Synthetic Scenarios

All 5 scenarios emit raw C2 payloads routed through `adapters/c2_adapter.py` and `adapters/normalizer.py`:

| Scenario ID | Name | Simulated Flow | Expected Outcome |
|---|---|---|---|
| `normal_c2_lifecycle` | 1. Normal C2 Lifecycle | `agent_registered` -> `beacon_checkin` -> `task_started` -> `task_progress` -> `task_completed` -> `agent_stopped` | Task & Agent both reach `COMPLETED`/`STOPPED` cleanly with 0 stall alerts. (`agent_stopped` is a synthetic/optional lifecycle event.) |
| `multi_agent_host_correlation` | 2. Multi-Agent Host Correlation | Primary target agent + lateral pivot host agent + tasks + DNS exfiltration | Correlated multi-host topology with pivot host identified. |
| `shell_lifecycle` | 3. Shell Lifecycle | `agent_registered` -> `shell_requested` -> `shell_established` -> `shell_activity` -> `shell_closed` | All shell events correlated to parent C2 agent. |
| `exfiltration_lifecycle` | 4. Exfiltration Lifecycle | `agent_registered` -> `exfil_started` -> `exfil_progress` -> `exfil_completed` | Complete transfer lifecycle and byte-volume metrics. |
| `beacon_lost_agent_stall` | 5. Beacon Lost / Agent Stall | `agent_registered` -> `beacon_checkin` (`timeout_sec=1`) -> beacon interruption | `WatchdogEngine` emits `beacon_missed` alert. |

### Running Scenarios via CLI
```powershell
python -m synthetic.c2_runner --list
python -m synthetic.c2_runner --scenario normal_c2_lifecycle --campaign sim-camp-01 --run run-01 --seed 42
python -m synthetic.c2_runner --scenario beacon_lost_agent_stall --campaign sim-stall-01 --run run-01
```

### Running Scenarios via Dashboard
Open **C2 Operations** in the sidebar, optionally set a Campaign ID, Run ID, and Seed, and click **Run Scenario** on any of the 5 scenarios.

---

## 6. Using the Dashboard

- **Overview:** High-level KPIs, active alerts, and recent telemetry.
- **C2 Operations:** Operating mode, provenance counters, scenario runner (in Synthetic Mode) or external listener status (in Live Mode), and live event stream.
- **Events:** Filterable event table with JSON envelope inspection modal.
- **Agents & Hosts:** Tracked `agent`, `task`, `session`, and `transfer` lifecycles with parent-child correlation.
- **Topology:** Interactive graph of entities, target/pivot hosts, and C2/exfiltration destinations.
- **MITRE ATT&CK:** Tactic/technique coverage matrix with simulated vs external counts.
- **Alerts:** Active, resolved, and historical alerts (`beacon_missed`, `task_stalled`, `task_failed`, `timeout_expired`).
- **Analytics:** Source/status breakdowns and side-by-side run comparison.
- **Reports:** Exportable Markdown, JSON, and CSV campaign reports with explicit provenance (`simulated`, `verified_external`, `unverified_external`).

---

## 7. Real-Time WebSocket & Polling Architecture

- **Primary stream:** `/api/v1/ws/live` with `campaign_id` and `run_id` filtering, automatic reconnection, and `WS Connected` / `WS Reconnecting` / `WS Disconnected` status indicator.
- **Fallback & reconciliation:** 15-second polling when WebSocket is connected; 3-second polling when disconnected.
- **Deduplication:** Incoming WebSocket events are deduplicated by `event_id`.

---

## 8. C2 API Endpoint & Payload Contract

- **Endpoint:** `POST /api/v1/c2/ingest`
- **Accepted shapes:** Single JSON object, JSON array, or `{"events": [...]}` / `{"records": [...]}` (with optional top-level `"is_simulated": true`).
- **Required fields per item:** `kind` (or `event` / `type`), plus an entity identifier (`agent_id`, `task_id`, `session_id`, `transfer_id`, or `entity_id`).
- **Unsupported/malformed payloads:** Return HTTP `400` (invalid JSON) or `422` (unsupported `kind` or missing required identifiers).

---

## 9. Testing

```powershell
# Run full pytest suite
python -m pytest -q

# Run 12-step end-to-end verification script
python scripts/verify_e2e.py
```

---

## 10. Current Integration Limitations

- **Pending Real P4 Payload Verification:** `adapters/c2_adapter.py` is designed to be easily updated once genuine P4 C2 server output is available. Until then, no real P4 compatibility is claimed.
- **Legacy Archive:** Pre-C2 scenarios, per-project generators, and the Zeek adapter are preserved in `archive/legacy/` and excluded from the active runtime.
