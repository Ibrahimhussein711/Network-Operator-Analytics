# Project 07: Cold Usability Pass & Action Log

## Test Session Metadata
- **Evaluator Role:** External CYBER-N201 classmate (outside Project 07 team, zero prior onboarding)
- **Task Given Cold:**
  1. Open the dashboard and identify which lab hosts were compromised and whether any host acted as a pivot.
  2. Spot any stalled or failed technique and understand why it stalled.
  3. Compare `run-01` vs `run-02` and export a campaign report distinguishing real vs simulated telemetry.

---

## Feedback Collected & Actions Taken

### 1. Live Stream Visibility vs Silent Polling
- **Feedback:** *"When I first opened the dashboard before running a demo, I wasn't sure whether the UI updates automatically or if I have to press refresh after each C2 event."*
- **Action Taken:** Integrated a live WebSocket stream (`api/ws.py` -> `/api/v1/ws/live`) in `frontend/src/App.tsx` with automatic reconnection and fallback polling, plus live connection status feedback so operators immediately see incoming events without manual refresh.

### 2. Distinguishing Pivot Hosts in Topology
- **Feedback:** *"In multi-host runs, the event table shows IPs, but it takes effort to tell which compromised machine is just a target and which one is pivoting deeper into the lab."*
- **Action Taken:** Added the 3-column interactive `TopologyGraph.tsx` (`Entities -> Hosts/Pivots -> Destinations`) backed by `GET /api/v1/analytics/topology`, explicitly highlighting `pivot` hosts and `spawned` lineage edges from C2 agents to P5 shells and P6 transfers.

### 3. Comparing Two Exercise Runs Quickly
- **Feedback:** *"Switching back and forth between run-01 and run-02 in dropdowns makes it hard to compare bytes exfiltrated and failed techniques."*
- **Action Taken:** Added side-by-side Run Comparison in `CampaignsPage.tsx` (backed by `GET /api/v1/analytics/campaigns/{campaign_id}/compare`) and updated `synthetic/scenarios.py` + `samples/zeek_pivot_run2.log` so `run-01` and `run-02` demonstrate concrete operational differences.

### 4. Real vs Simulated Provenance in Reports
- **Feedback:** *"For grading/incident reconstruction, the exported report should clearly show whether the numbers came from real network/C2 data or synthetic test runs."*
- **Action Taken:** Added explicit **Real vs Simulated** provenance counters in `engine/intelligence.py` and `ReportsPage.tsx`, with one-click export in **Markdown, JSON, and CSV**.