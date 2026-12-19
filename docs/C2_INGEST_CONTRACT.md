# Project 07: C2 Ingestion Contract (`POST /api/v1/c2/ingest`)

> **Important Integration Notice:** No real P4 C2 server output has been provided or verified against this contract yet. The current payload shapes and `adapters/c2_field_mapping.json` mappings are derived from synthetic fixtures (`samples/c2_relay_sample.json` and `gen_c2_traffic.py`).

## 1. Endpoint & Authentication

- **Method & Path:** `POST /api/v1/c2/ingest`
- **Content-Type:** `application/json`
- **Max Request Size:** `5 MiB` (`5,242,880` bytes). Oversized requests return `413 Payload Too Large`.
- **Authentication:** Optional in development (`P7_API_KEY` unset); required in production via the `X-API-Key` HTTP header (`401 Unauthorized` when missing/invalid).

## 2. Top-Level Payload Shape

```json
{
  "campaign_id": "camp-demo-01",
  "run_id": "run-01",
  "is_simulated": false,
  "events": [
    {
      "kind": "agent_registered",
      "agent_id": "agent-01",
      "host_id": "srv-01",
      "host_ip": "10.0.10.15",
      "host_role": "target",
      "ts": "2026-12-19T10:00:00Z"
    }
  ]
}
```

You may also submit a bare single event object `{ "kind": "...", ... }` or a JSON array `[ { ... } ]`.

## 3. Supported Event Kinds (`adapters/c2_field_mapping.json`)

| `kind` (and aliases) | Canonical Type | Source | Required Identifiers | Optional Fields |
| --- | --- | --- | --- | --- |
| `agent_registered`, `register` | `agent_registered` | `p4_c2` | `agent_id` (or `entity_id`), `host_id` / `host_ip` | `timeout_sec`, `beacon_interval_sec`, `incarnation_id`, `host_role` |
| `beacon_checkin`, `checkin`, `beacon` | `beacon_checkin` | `p4_c2` | `agent_id` (or `entity_id`) | `latency_ms`, `beacon_counter`, `sequence_number` |
| `agent_stopped`, `stopped`, `agent_shutdown` | `agent_stopped` | `p4_c2` | `agent_id` (or `entity_id`) | `reason` |
| `agent_failed`, `agent_error` | `agent_failed` | `p4_c2` | `agent_id` (or `entity_id`) | `reason`, `error_code` |
| `task_started`, `task_dispatched`, `task_progress`, `task_completed`, `task_result`, `task_failed` | `task_*` | `p4_c2` | `task_id` (or `entity_id`), `agent_id` (`parent_id`) | `command`, `progress_percent`, `exit_code`, `reason`, `timeout_sec` |
| `shell_requested`, `shell_established`, `shell_activity`, `shell_closed`, `shell_failed` | `connection_requested`, `connection_established`, `session_activity`, `session_closed`, `connection_failed` | `p5_shell` | `session_id` (or `entity_id`), `agent_id` (`parent_id`) | `c2_ip`, `c2_port`, `protocol`, `bytes_transferred_delta`, `reason` |
| `exfil_started`, `exfil_progress`, `exfil_completed`, `exfil_failed` | `transfer_started`, `transfer_progress`, `transfer_completed`, `transfer_failed` | `p6_exfil` | `transfer_id` (or `entity_id`), `agent_id` (`parent_id`) | `c2_ip`, `c2_port`, `protocol`, `total_size_bytes`, `bytes_transferred_delta`, `chunk_index`, `chunks_total`, `reason` |

## 4. Provenance Assignment Rules

1. `is_simulated=true` (or `P7_SYNTHETIC_MODE=true` for synthetic runs) **always** assigns `provenance="simulated"`. Simulated data is never promoted to external.
2. When `is_simulated=false`, the server checks `metadata.generator` against `P7_TRUSTED_C2_SOURCES`:
   - Match → `provenance="verified_external"` (note: allowlist-based source identity check, not cryptographic signature verification).
   - No match / unknown → `provenance="unverified_external"`.

## 5. Idempotency & Conflict Detection

- Each canonical event is hashed via SHA-256 (`compute_canonical_payload_hash`).
- Re-sending an identical `event_id` + payload returns `200 OK` with `deduplicated_count += 1` (idempotent).
- Re-sending the same `event_id` with a different payload returns `409 Conflict` (or marks the batch item `conflict`).

## 6. `curl` Examples

```bash
curl -X POST http://127.0.0.1:8000/api/v1/c2/ingest \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-secret-key" \
  -d '{
    "campaign_id": "live-camp-01",
    "run_id": "run-01",
    "is_simulated": false,
    "events": [
      {
        "kind": "agent_registered",
        "agent_id": "c2-ag-01",
        "host_id": "target-01",
        "host_ip": "10.0.20.11",
        "host_role": "target",
        "ts": "2026-12-19T10:00:00Z"
      }
    ]
  }'
```

## 7. HTTP Error Codes

| Status | Meaning |
| --- | --- |
| `400 Bad Request` | Malformed JSON body or invalid `Content-Length` header |
| `401 Unauthorized` | Missing or invalid `X-API-Key` when `P7_API_KEY` is configured |
| `409 Conflict` | Same `event_id` submitted with conflicting payload |
| `413 Payload Too Large` | Request exceeds 5 MiB limit |
| `422 Unprocessable Entity` | Unsupported `kind`, missing required identifier, or schema validation failure |
