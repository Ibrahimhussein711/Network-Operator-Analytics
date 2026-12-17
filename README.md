# Project 07: Red – Network Operator Analytics
## Real-Time Campaign Telemetry, Single C2 Interface & Verification Manual

### Overview
**Project 07: Network Operator Analytics** (CYBER-N201) is a centralized, real-time cyber operations analytics platform tracking Red Team exercises across **Project 04 (C2)**, **Project 05 (Interactive Shells)**, and **Project 06 (Covert Exfiltration)** with automated **Project 07 Watchdog** stall/failure alerting.

- **Single Upstream C2 Interface (`POST /api/v1/c2/ingest` + `adapters/c2_adapter.py`):** Receives raw P4 C2 server telemetry (including C2-relayed P5 shell and P6 exfiltration tasks) and correlates every operation back to its spawning C2 agent (`parent_id`).
- **Real Telemetry Adapter (`adapters/zeek_adapter.py`):** Converts real Zeek `conn.log` captures into canonical `CommonEventEnvelope` records with automatic multi-hop **Pivot Host** detection and `--pace` live demo streaming.
- **Persistence & Real-Time Streaming:** SQLite WAL-mode storage (`data/p7_analytics.db`) with startup replay into `LifecycleTracker`, plus live WebSocket updates (`/api/v1/ws/live`) with automatic polling fallback.
- **Operational Intelligence:** MITRE ATT&CK Coverage Matrix (`/api/v1/analytics/mitre`), 3-column interactive Attack Topology Graph (`/api/v1/analytics/topology`), side-by-side Run Comparison (`/api/v1/analytics/campaigns/{id}/compare`), and exportable reports (Markdown / JSON / CSV) with **Real vs Simulated** provenance.

---

## 1. Key Repository Structure

Network-operator-analytics-main/
├── adapters/
│ ├── normalizer.py # External payload -> CommonEventEnvelope normalizer
│ ├── c2_adapter.py # Single P4 C2 Relay Adapter (C2 + relayed P5/P6 tasks)
│ └── zeek_adapter.py # Real Zeek conn.log adapter (--pace + pivot detection)
├── api/
│ ├── app.py # FastAPI factory, lifespan replay, watchdog scheduler, SPA mount
│ ├── config.py # IngestionSettings (API_KEY_REQUIRED, SQLite/Memory, Watchdog)
│ ├── ws.py # WebSocket live event broadcaster (/api/v1/ws/live)
│ ├── routes/
│ │ ├── health.py # GET /api/v1/health/live & /ready
│ │ ├── events.py # POST /api/v1/events, /batch, GET /events
│ │ ├── c2.py # POST /api/v1/c2/ingest (Single P4 C2 Interface)
│ │ └── analytics.py # Overview, MITRE, Topology, Campaigns, Alerts, Reports, Watchdogs
│ └── storage/
│ ├── sqlite.py # SQLite WAL persistence + startup replay
│ └── memory.py # Thread-safe in-memory store (testing)
├── engine/
│ ├── tracker.py # Lifecycle correlation, recovery, & AlertRecord tracking
│ ├── watchdog.py # WatchdogEngine (stall & grace-period timeout detection)
│ └── intelligence.py # MITRE ATT&CK matrix & Attack Topology graph builder
├── models/ # Strict Pydantic v2 CommonEventEnvelope & sub-models
├── samples/
│ ├── c2_relay_sample.json # Sample P4 C2 server stream (agents, tasks, shells, exfil)
│ ├── zeek_conn_sample.log # Real Zeek sample (run-01 baseline)
│ └── zeek_pivot_run2.log # Real Zeek sample (run-02 with lateral Pivot Host)
├── synthetic/
│ ├── scenarios.py # Reproducible scenarios (distinct run-01 vs run-02)
│ └── runner.py # CLI runner with --seed and --speed live streaming
├── frontend/ # React + TypeScript + Vite console (built in frontend/dist)
├── docs/
│ ├── DATA_MODEL.md # Documented hosts, tasks, timeline & C2 interface contract
│ └── USABILITY_FEEDBACK.md # Cold usability pass feedback & actions taken
├── scripts/
│ └── verify_e2e.py # Automated 12-step end-to-end verification
├── tests/ # 135 automated tests (including Watchdog evaluation & C2 adapter)
└── .github/workflows/ci.yml # CI pipeline (pytest + verify_e2e + frontend build)


---

## 2. Setup & Running Locally

### Backend + Built Dashboard (Single Port `8000`)
```powershell
pip install -r requirements.txt
python -m uvicorn api.app:app --host 127.0.0.1 --port 8000 --reload

Open http://127.0.0.1:8000 in your browser.