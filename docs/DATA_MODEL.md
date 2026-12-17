# Project 07: Data Model & Single C2 Interface Specification

## 1. Architectural Principle: Single Upstream C2 Interface
Project 07 (Network Operator Analytics) does **not** connect directly to individual implants, reverse shells, or exfiltration receivers on lab hosts. All operational telemetry enters through a unified ingestion contract (`CommonEventEnvelope`):
- **Primary P4 C2 Relay Interface (`POST /api/v1/c2/ingest` + `adapters/c2_adapter.py`):** Accepts raw P4 C2 server payloads (agent registrations, beacon check-ins, C2 tasks, and C2-relayed P5 shell / P6 exfiltration tasks) and automatically binds child operations to their spawning C2 agent via `correlation.parent_id`.
- **Canonical Ingestion API (`POST /api/v1/events`, `POST /api/v1/events/batch`):** Accepts pre-normalized `CommonEventEnvelope` payloads.
- **Real Network Telemetry Adapter (`adapters/zeek_adapter.py`):** Converts real Zeek `conn.log` captures (TSV / JSONL) into the exact same `CommonEventEnvelope` contract with automatic multi-hop pivot host detection.

---

## 2. Core Entity: `CommonEventEnvelope`
Every event stored in SQLite (`data/p7_analytics.db`) and replayed into `LifecycleTracker` strictly conforms to `models/envelope.py` (`extra="forbid"`):

| Field | Type | Description |
|---|---|---|
| `event_id` | `UUID` | Globally unique event identifier (used for SHA-256 idempotency & conflict detection). |
| `schema_version` | `str` | Semantic schema version (`1.x.x`). |
| `campaign_id` | `str` | Exercise/campaign identifier for multi-campaign isolation. |
| `run_id` | `str` | Exercise run identifier (e.g., `run-01`, `run-02`) for historical comparison. |
| `ts` | `datetime` | Source event timestamp (UTC ISO-8601). |
| `received_at` | `datetime?` | Authoritative server receipt timestamp assigned on ingestion (used by WatchdogEngine). |
| `source` | `SourceEnum` | `p4_c2`, `p5_shell`, `p6_exfil`, or internal `p7_analytics`. |
| `type` | `str` | Canonical event type (20 strict types mapped 1:1 to `source` and `status`). |
| `status` | `StatusEnum` | `pending`, `running`, `completed`, `failed`, `stalled`, or `timeout`. |
| `host` | `HostEndpoint` | Originating lab host (`host_id`, `ip`, `hostname`, `role`). |
| `destination` | `DestinationEndpoint?` | Target/C2/listener/receiver endpoint (`ip`, `hostname`, `port`, `protocol`, `role`). |
| `technique` | `Technique` | Internal capability + MITRE ATT&CK mapping (`id`, `internal_name`, `attack_id`, `attack_name`, `tactic`). |
| `correlation` | `Correlation` | Entity identity & lineage (`entity_id`, `entity_type`, `parent_id`). |
| `timeout_sec` | `int?` | Positive watchdog deadline (mandatory on initiation events, forbidden on `p7_analytics` events). |
| `bytes_transferred_delta` | `int?` | Incremental bytes transferred in this event (aggregated per entity). |
| `details` | `EventDetailsUnion` | Type-specific discriminated payload (`models/details/`). |
| `metadata` | `Metadata` | Provenance (`is_simulated`, `generator`, `inferred`). |

---

## 3. Hosts, Tasks, Entities & Relationships

+-------------------+ runs_on +--------------------+
| Entity: AGENT | -----------------------> | HostEndpoint |
| (p4_c2) | | role: target|pivot |
+-------------------+ +--------------------+
| | | |
| | +--- spawned (parent_id) ---+ | network_flow
| | | | (protocol, port, bytes)
v v v v
+--------------+ +----------------+ +--------------------+ +---------------------+
| Entity: TASK | | Entity: SESSION| | Entity: TRANSFER | | DestinationEndpoint |
| (p4_c2) | | (p5_shell) | | (p6_exfil) | | c2_server / |
+--------------+ +----------------+ +--------------------+ | operator_listener / |
| exfil_receiver |
+---------------------+

- **Hosts (`HostEndpoint`):** Identified by `host_id` + `ip`/`hostname`. `role` is `target` or `pivot` (auto-detected in `zeek_adapter.py` when a host appears as both `id.resp_h` and `id.orig_h`, or explicitly flagged via C2 payload).
- **Tasks / Sessions / Transfers (`Correlation`):**
  - `agent`: Root C2 implant (`parent_id == None`).
  - `task`: Command/discovery unit executed by an agent (`parent_id == agent_id`).
  - `session`: Interactive shell (`p5_shell`); when triggered via C2, `parent_id == agent_id`.
  - `transfer`: Covert data exfiltration (`p6_exfil`); when triggered via C2, `parent_id == agent_id`.

---

## 4. Timeline & Lifecycle State Machine

1. **Initiation (`pending` / `running`):** Sets `timeout_sec` and records `last_received_at`.
2. **Progress (`running`):** Updates `last_received_at`, accumulates `bytes_transferred_delta`, and inherits `timeout_sec` if omitted.
3. **Watchdog Stall (`stalled` — `p7_analytics`, `inferred=True`):**
   - Triggered when `(now - last_received_at) >= timeout_sec` (`beacon_missed`, `task_stalled`, `session_stalled`, `transfer_stalled`).
   - Exception: Unestablished `session` (`connection_requested` only) transitions directly to `timeout_expired` (`handshake_timeout`, `grace_period_sec = 0`).
4. **Recovery (`stalled -> running`):** Any fresh `running` telemetry before `grace_period` expires clears `is_stalled` and resolves the active alert.
5. **Terminal States (`completed` / `failed` / `timeout`):** Immutable once reached (`is_terminal = True`). Late events still append to `history_event_ids` for forensic timeline reconstruction without rolling back terminal state.