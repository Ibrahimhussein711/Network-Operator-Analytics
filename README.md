# Project 07: Red — Network Operator Analytics (C2-First)

**Project 07 (CYBER-N201)** is a C2-first operational analytics, entity lifecycle tracking, and watchdog monitoring platform built with FastAPI, Pydantic v2, SQLite (WAL), WebSockets, and a React + TypeScript + Vite dashboard.

> **Honest Integration Status:** No real P4 C2 server payload has been provided or verified yet. All bundled demo data (`gen_c2_traffic.py` and `samples/c2_relay_sample.json`) is **synthetic (`is_simulated=true`, `provenance="simulated"`)**.

---

## 1. Architecture Overview

All telemetry — whether generated in Synthetic Mode or submitted externally in Live Ingestion Mode — passes through the **same** canonical pipeline:

```text
gen_c2_traffic.py (Synthetic Mode) ──┐
                                     ▼
External C2 Server (Live Mode) ──► POST /api/v1/c2/ingest
                                     │
                                     ▼
                     adapters/c2_adapter.py + c2_field_mapping.json
                                     │
                                     ▼
                     adapters/normalizer.py -> CommonEventEnvelope
                                     │
                     ┌───────────────┴───────────────┐
                     ▼                               ▼
           SQLite (WAL) Storage             LifecycleTracker + WatchdogEngine
                     │                               │
                     └───────────────┬───────────────┘
                                     ▼
                     WebSocket (/api/v1/ws/live) + REST API
                                     │
                                     ▼
                     React / TypeScript / Vite Dashboard
```

---

## 2. Operating Modes

| Mode | `P7_SYNTHETIC_MODE` | Behavior |
|---|---|---|
| **Synthetic Mode** | `true` | Enables the two-run demo in **C2 Operations** (`clean` → `run-01`, `hostile` → `run-02`) and `/api/v1/c2/reset`. Every generated event is marked `is_simulated=true` (`provenance="simulated"`). |
| **Live Ingestion Mode** | `false` | Disables synthetic run execution and `/api/v1/c2/reset`. Accepts external telemetry on `POST /api/v1/c2/ingest` and classifies provenance as `verified_external` (allowlisted `P7_TRUSTED_C2_SOURCES`) or `unverified_external`. |

---

## 3. Two-Run Demonstration (`gen_c2_traffic.py`)

`gen_c2_traffic.py` is the single canonical synthetic generator, producing two contrasting runs under a shared Campaign ID:

1. **Run 01 — Clean Operations (`profile="clean"`, `run_id="run-01"`):**
   - Three agents (`target` + `pivot` roles) beacon normally, complete tasks, interactive shell sessions, and exfiltration transfers, and terminate explicitly (`agent_stopped` → `STOPPED / SUCCESS`) with **0 alerts**.
2. **Run 02 — Hostile Operations (`profile="hostile"`, `run_id="run-02"`):**
   - Introduces `task_failed`, `shell_failed` (`connection_failed`), `exfil_failed` (`transfer_failed`), stalled tasks/transfers, and a silent beacon drop detected independently by `WatchdogEngine` (`beacon_missed`, `timeout_expired`).

---

## 4. Repository Structure

```text
├── adapters/                  # C2 adapter, normalizer, and c2_field_mapping.json
├── api/                       # FastAPI app, routes, config, hashing, WebSocket, SQLite/memory storage
├── archive/legacy/            # Archived legacy scenarios/generators (outside active runtime)
├── docs/                      # DATA_MODEL.md, C2_INGEST_CONTRACT.md, USABILITY_TEST_TEMPLATE.md
├── engine/                    # LifecycleTracker, WatchdogEngine, intelligence (MITRE & topology), clock
├── frontend/                  # React + TypeScript + Vite dashboard + Vitest tests (built to frontend/dist)
├── models/                    # Pydantic v2 CommonEventEnvelope, Campaign/Run, and detail models
├── samples/                   # Synthetic C2 fixture (samples/c2_relay_sample.json)
├── schemas/                   # Canonical JSON Schema (schemas/event.schema.json)
├── scripts/                   # verify_e2e.py, replay_c2_log.py, run_demo.ps1, run_demo.sh
├── tests/                     # Pytest backend & integration test suite
├── gen_c2_traffic.py          # Single canonical synthetic C2 traffic generator
├── Dockerfile                 # Multi-stage container build
└── docker-compose.yml         # Container runtime with persistent ./data volume
```

---

## 5. Quick Start

### Option A: One-Command Demo Script
**Windows PowerShell:**
```powershell
.\scripts\run_demo.ps1 -Seed
```
**Linux / macOS:**
```bash
./scripts/run_demo.sh --seed
```

### Option B: Manual Start
```powershell
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Build frontend (if modifying frontend/src)
cd frontend; npm install; npm run build; cd ..

# 3. Start FastAPI server in Synthetic Mode
$env:P7_SYNTHETIC_MODE = "true"
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

### Option C: Replay a C2 Log File
```bash
python scripts/replay_c2_log.py samples/c2_relay_sample.json --speed 2.0 --simulated
```

---

## 6. Testing Commands

```powershell
# Backend test suite (pytest)
python -m pytest -q

# 12-step End-to-End verification
python scripts/verify_e2e.py

# Frontend unit/component tests (Vitest)
cd frontend; npm test

# Frontend production build
cd frontend; npm run build
```

---

## 7. Current Limitations & Documented Brief Deviation

- **Documented Deviation from Brief (Pending Written Confirmation):** The CYBER-N201 brief specifies integration with real output from Projects 04, 05, and 06 (`07. Red — Network Operator Analytics`). Per verbal instructor guidance, live integration with external P4/P5/P6 teams is not mandatory for the current milestone and `gen_c2_traffic.py` is accepted as the canonical synthetic C2 generator (**to be confirmed in writing** — tracked in [BRIEF_COMPLIANCE.md](docs/BRIEF_COMPLIANCE.md)).
- **Pending Real P4/P5/P6 Integration:** No real P4 C2 server output has been tested yet. `adapters/c2_field_mapping.json` can be updated when a real P4 schema is received.
- **Allowlist Provenance:** `P7_TRUSTED_C2_SOURCES` validates a caller-supplied source string alongside optional `X-API-Key` authentication; cryptographic mTLS/HMAC payload signing is not yet implemented.
- **Human Verification Pending:** Cold usability testing by an external teammate (`docs/USABILITY_TEST_TEMPLATE.md`) and a supervised lab-only exercise have not yet been conducted.
