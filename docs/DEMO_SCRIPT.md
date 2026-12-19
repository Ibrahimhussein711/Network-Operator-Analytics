# Project 07 — 5-Minute Live Demo Script

> **Pre-Demo Note:** This script demonstrates the platform in **Synthetic Mode** (`P7_SYNTHETIC_MODE=true`) using `gen_c2_traffic.py`. All generated telemetry is explicitly labeled `SIMULATED`.

---

## Preparation (Before Presenting)

1. Start the application via Docker Compose:
   ```powershell
   docker compose up --build -d
   ```
   Or locally: `.\scripts\run_demo.ps1`
2. Open **http://127.0.0.1:8000** in your browser.
3. Confirm the top header shows **`WS Connected`** and **`SYNTHETIC MODE`**.
4. *(Optional)* If old data is present, open **C2 Operations** → click **Reset Demo Data** → **Confirm Reset**.

---

## Step 1 — Create Campaign & Run Clean Operations (`0:00 – 1:15`)

- **Action:** Navigate to **C2 Operations**. Enter a new campaign name (e.g., `Graduation Demo`) or select `c2-demo-campaign`. Click **Start Run** on **Clean Operations (`run-01`)**.
- **Expected Result:**
  - `run-01` executes (`status: success`, `final_outcome: SUCCESS`, `0` alerts).
  - Three agents (`target` + `pivot`) register, execute tasks, shells, and exfiltration, and stop cleanly (`agent_stopped`).
  - Header and KPI counters update live over WebSocket.

---

## Step 2 — Run Hostile Operations (`1:15 – 2:30`)

- **Action:** Under the **same** Campaign, click **Start Run** on **Hostile Operations (`run-02`)**.
- **Expected Result:**
  - `run-02` executes and triggers explicit failures (`task_failed`, `connection_failed`, `transfer_failed`) plus Watchdog stall/timeout detections (`beacon_missed`, `task_stalled`, `transfer_stalled`, `timeout_expired`).
  - Toast notifications appear for new alerts, and the sidebar **Alerts** badge increments.

---

## Step 3 — Inspect Alerts & Overview Timeline (`2:30 – 3:15`)

- **Action:** Open **Alerts**, then **Overview** and **Run Explorer** (click **Inspect** on `run-02`).
- **Expected Result:**
  - **Alerts** lists critical failures (`task_failed`, `connection_failed`, `transfer_failed`) and Watchdog `timeout_expired` / `stalled` alerts scoped to `run-02`.
  - **Overview** shows the time-bucketed telemetry timeline split by `P4 C2`, `P5 Shell`, `P6 Exfil`, and `P7`, with red/amber alert markers.
  - **Run Explorer** displays per-entity swimlanes grouped under their parent agents.

---

## Step 4 — Compare `run-01` vs `run-02` (`3:15 – 4:00`)

- **Action:** Open **Run Comparison**, select the demo Campaign, set Baseline = `run-01` and Target = `run-02`, and click **Compare Runs**.
- **Expected Result:**
  - `run-01` shows `CLEAN / SUCCESS` (`0` alerts); `run-02` shows `HOSTILE / ALERTS`.
  - Side-by-side bar charts, metric deltas, and the **What Changed** summary highlight the difference in alerts, failed entities, and transferred bytes.

---

## Step 5 — Topology, Hosts, MITRE & Campaign Report (`4:00 – 5:00`)

- **Action:**
  1. Open **Topology** (click a `pivot` host or entity node to inspect; toggle filters).
  2. Open **Agents & Hosts** (click a host row to open the Host Detail Drawer) and **MITRE ATT&CK** (scroll to Per-Technique Operational Summary).
  3. Open **Reports**, verify the **SIMULATED DATA NOTICE** banner, and click **Export Markdown (.md)** or **Print / PDF**.
- **Expected Result:**
  - Topology clearly shows agents → hosts (`target`/`pivot`) → C2 destinations with `Sim` provenance counts.
  - Campaign Report includes executive metrics, hosts reached, MITRE coverage, timeline summary, alerts, `run-01` vs `run-02` comparison, and honest simulated provenance.
