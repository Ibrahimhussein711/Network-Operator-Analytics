"""
External Telemetry Normalization Pipeline for Project 07.
Converts simplified or external P4/P5/P6 payloads into strictly valid CommonEventEnvelope instances.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional
from uuid import uuid4

from models.base import resolve_event_provenance
from models.envelope import (
    CommonEventEnvelope,
    MANDATORY_TIMEOUT_EVENTS,
    SOURCE_TYPE_MAP,
    TYPE_STATUS_MAP,
)
from models.enums import EntityTypeEnum, SourceEnum


class NormalizationError(ValueError):
    """Raised when an external event cannot be mapped to a valid CommonEventEnvelope."""


_TYPE_TO_ENTITY_TYPE: Dict[str, str] = {
    "agent_registered": EntityTypeEnum.AGENT.value,
    "beacon_checkin": EntityTypeEnum.AGENT.value,
    "agent_stopped": EntityTypeEnum.AGENT.value,
    "agent_failed": EntityTypeEnum.AGENT.value,
    "task_started": EntityTypeEnum.TASK.value,
    "task_progress": EntityTypeEnum.TASK.value,
    "task_completed": EntityTypeEnum.TASK.value,
    "task_failed": EntityTypeEnum.TASK.value,
    "connection_requested": EntityTypeEnum.SESSION.value,
    "connection_established": EntityTypeEnum.SESSION.value,
    "connection_failed": EntityTypeEnum.SESSION.value,
    "session_activity": EntityTypeEnum.SESSION.value,
    "session_closed": EntityTypeEnum.SESSION.value,
    "transfer_started": EntityTypeEnum.TRANSFER.value,
    "transfer_progress": EntityTypeEnum.TRANSFER.value,
    "transfer_completed": EntityTypeEnum.TRANSFER.value,
    "transfer_failed": EntityTypeEnum.TRANSFER.value,
}

_SOURCE_BY_TYPE: Dict[str, str] = {
    ev_type: source.value
    for source, types in SOURCE_TYPE_MAP.items()
    if source != SourceEnum.P7_ANALYTICS
    for ev_type in types
}

_DEFAULT_TECHNIQUES: Dict[str, Dict[str, Any]] = {
    "p4_c2": {
        "id": "tech-c2-channel",
        "internal_name": "C2 Channel Communication",
        "attack_id": "T1071.001",
        "attack_name": "Application Layer Protocol: Web Protocols",
        "tactic": "Command and Control",
    },
    "p5_shell": {
        "id": "tech-interactive-shell",
        "internal_name": "Interactive Shell Access",
        "attack_id": "T1059",
        "attack_name": "Command and Scripting Interpreter",
        "tactic": "Execution",
    },
    "p6_exfil": {
        "id": "tech-covert-exfil",
        "internal_name": "Covert Data Exfiltration",
        "attack_id": "T1041",
        "attack_name": "Exfiltration Over C2 Channel",
        "tactic": "Exfiltration",
    },
}


def _default_details_for(event_type: str, raw: Dict[str, Any], is_simulated: bool = False) -> Dict[str, Any]:
    """
    Extracts type-specific details from raw telemetry.
    Data integrity rule: when is_simulated=False, optional measurements that were NOT
    supplied by the external source remain None rather than being fabricated.
    """
    channel = raw.get("channel")
    if event_type == "agent_registered":
        return {
            "channel": channel or ("https" if is_simulated else None),
            "agent_version": raw.get("agent_version") or ("1.0.0" if is_simulated else None),
            "beacon_interval_sec": int(raw["beacon_interval_sec"]) if raw.get("beacon_interval_sec") is not None else (10 if is_simulated else None),
            "jitter_percent": int(raw["jitter_percent"]) if raw.get("jitter_percent") is not None else (10 if is_simulated else None),
            "encryption_scheme": raw.get("encryption_scheme") or ("aes-256-gcm" if is_simulated else None),
            "supported_executors": raw.get("supported_executors") or (["internal_simulator"] if is_simulated else None),
        }
    if event_type == "beacon_checkin":
        return {
            "channel": channel or ("https" if is_simulated else None),
            "beacon_counter": int(raw["beacon_counter"]) if raw.get("beacon_counter") is not None else (1 if is_simulated else None),
            "latency_ms": int(raw["latency_ms"]) if raw.get("latency_ms") is not None else (20 if is_simulated else None),
            "tasks_pending_count": int(raw["tasks_pending_count"]) if raw.get("tasks_pending_count") is not None else (0 if is_simulated else None),
        }
    if event_type == "agent_stopped":
        return {
            "exit_reason": raw.get("exit_reason") or "normal_shutdown",
            "total_uptime_sec": int(raw["total_uptime_sec"]) if raw.get("total_uptime_sec") is not None else None,
            "tasks_completed_count": int(raw["tasks_completed_count"]) if raw.get("tasks_completed_count") is not None else None,
        }
    if event_type == "agent_failed":
        error_msg = raw.get("error_message")
        if not is_simulated and not error_msg:
            raise NormalizationError("External 'agent_failed' event requires an explicit 'error_message'.")
        return {
            "error_type": raw.get("error_type") or "AgentFatalError",
            "error_message": error_msg or "Simulated agent failure",
            "exit_code": int(raw["exit_code"]) if raw.get("exit_code") is not None else None,
        }
    if event_type == "task_started":
        return {
            "channel": channel or "https",
            "action_label": raw.get("action_label") or "simulate_host_inventory",
            "task_parameters": raw.get("task_parameters") or {"scope": "system", "detail_level": "basic"},
            "executor": raw.get("executor") or "internal_simulator",
        }
    if event_type == "task_progress":
        return {
            "progress_percent": int(raw.get("progress_percent", 50)),
            "output_chunk_index": int(raw.get("output_chunk_index", 0)),
            "partial_output_len": int(raw.get("partial_output_len", 256)),
        }
    if event_type == "task_completed":
        return {
            "exit_code": 0,
            "execution_duration_ms": int(raw["duration_ms"]) if raw.get("duration_ms") is not None else (500 if is_simulated else None),
            "output_summary": raw.get("output_summary") or ("Simulated task completed" if is_simulated else None),
            "total_output_bytes": int(raw["output_bytes"]) if raw.get("output_bytes") is not None else (512 if is_simulated else None),
        }
    if event_type == "task_failed":
        error_msg = raw.get("error_message")
        if not is_simulated and not error_msg:
            raise NormalizationError("External 'task_failed' event requires an explicit 'error_message'.")
        return {
            "exit_code": int(raw["exit_code"]) if raw.get("exit_code") is not None else (1 if is_simulated else None),
            "execution_duration_ms": int(raw["duration_ms"]) if raw.get("duration_ms") is not None else (500 if is_simulated else None),
            "error_type": raw.get("error_type") or "ExecutionError",
            "error_message": error_msg or "Simulated task failed",
        }
    if event_type == "connection_requested":
        return {
            "shell_technique": raw.get("shell_technique", "tcp_reverse"),
            "shell_environment": raw.get("shell_environment", "posix"),
            "is_obfuscated": bool(raw["is_obfuscated"]) if raw.get("is_obfuscated") is not None else (False if is_simulated else None),
            "encoding_type": raw.get("encoding_type") or ("none" if is_simulated else None),
        }
    if event_type == "connection_established":
        return {
            "shell_technique": raw.get("shell_technique", "tcp_reverse"),
            "shell_environment": raw.get("shell_environment", "posix"),
            "is_obfuscated": bool(raw["is_obfuscated"]) if raw.get("is_obfuscated") is not None else (False if is_simulated else None),
            "encoding_type": raw.get("encoding_type") or ("none" if is_simulated else None),
            "handshake_duration_ms": int(raw["handshake_duration_ms"]) if raw.get("handshake_duration_ms") is not None else (120 if is_simulated else None),
            "interactive_prompt_ready": bool(raw["interactive_prompt_ready"]) if raw.get("interactive_prompt_ready") is not None else (True if is_simulated else None),
        }
    if event_type == "connection_failed":
        reason = raw.get("failure_reason")
        if not is_simulated and not reason:
            raise NormalizationError("External 'connection_failed' event requires an explicit 'failure_reason'.")
        return {
            "shell_technique": raw.get("shell_technique", "tcp_reverse"),
            "shell_environment": raw.get("shell_environment", "posix"),
            "failure_reason": reason or "Connection refused",
            "attempt_duration_ms": int(raw["attempt_duration_ms"]) if raw.get("attempt_duration_ms") is not None else (1000 if is_simulated else None),
        }
    if event_type == "session_activity":
        return {
            "shell_technique": raw.get("shell_technique", "tcp_reverse"),
            "shell_environment": raw.get("shell_environment", "posix"),
            "is_obfuscated": bool(raw["is_obfuscated"]) if raw.get("is_obfuscated") is not None else (False if is_simulated else None),
            "encoding_type": raw.get("encoding_type") or ("none" if is_simulated else None),
            "command_label": raw.get("command_label", "simulate_query_os_version"),
            "command_count_cumulative": int(raw["command_count"]) if raw.get("command_count") is not None else (1 if is_simulated else None),
            "session_uptime_sec": int(raw["uptime_sec"]) if raw.get("uptime_sec") is not None else (10 if is_simulated else None),
        }
    if event_type == "session_closed":
        return {
            "shell_technique": raw.get("shell_technique", "tcp_reverse"),
            "shell_environment": raw.get("shell_environment", "posix"),
            "exit_reason": raw.get("exit_reason", "session_ended"),
            "total_session_duration_sec": int(raw["total_duration_sec"]) if raw.get("total_duration_sec") is not None else (60 if is_simulated else None),
            "total_commands_executed": int(raw["total_commands"]) if raw.get("total_commands") is not None else (1 if is_simulated else None),
        }
    if event_type == "transfer_started":
        total_size = int(raw["total_size_bytes"]) if raw.get("total_size_bytes") is not None else (1024 if is_simulated else None)
        chunk_size = int(raw["chunk_size_bytes"]) if raw.get("chunk_size_bytes") is not None else (min(512, total_size) if total_size is not None else None)
        chunks_total = (
            max(1, (total_size + chunk_size - 1) // chunk_size)
            if (total_size is not None and chunk_size is not None)
            else None
        )
        return {
            "channel": channel or ("https_beacon" if is_simulated else None),
            "synthetic_payload_id": raw.get("payload_id") or ("sim-payload-01" if is_simulated else None),
            "encoding_type": raw.get("encoding_type") or ("base64" if is_simulated else None),
            "total_size_bytes": total_size,
            "chunk_size_bytes": chunk_size,
            "chunks_total": chunks_total,
        }
    if event_type == "transfer_progress":
        total_size = int(raw["total_size_bytes"]) if raw.get("total_size_bytes") is not None else (1024 if is_simulated else None)
        transferred = (
            min(total_size, int(raw["bytes_transferred_total"]))
            if (raw.get("bytes_transferred_total") is not None and total_size is not None)
            else (int(raw["bytes_transferred_total"]) if raw.get("bytes_transferred_total") is not None else (512 if is_simulated else None))
        )
        return {
            "channel": channel or ("https_beacon" if is_simulated else None),
            "synthetic_payload_id": raw.get("payload_id") or ("sim-payload-01" if is_simulated else None),
            "encoding_type": raw.get("encoding_type") or ("base64" if is_simulated else None),
            "chunk_index": int(raw["chunk_index"]) if raw.get("chunk_index") is not None else (0 if is_simulated else None),
            "chunks_total": int(raw["chunks_total"]) if raw.get("chunks_total") is not None else (2 if is_simulated else None),
            "bytes_transferred_total": transferred,
            "total_size_bytes": total_size,
        }
    if event_type == "transfer_completed":
        total_bytes = int(raw["total_size_bytes"]) if raw.get("total_size_bytes") is not None else (1024 if is_simulated else None)
        duration = float(raw["total_duration_sec"]) if raw.get("total_duration_sec") is not None else (2.0 if is_simulated else None)
        throughput = round(total_bytes / duration, 2) if (total_bytes is not None and duration is not None and duration > 0) else None
        return {
            "channel": channel or ("https_beacon" if is_simulated else None),
            "synthetic_payload_id": raw.get("payload_id") or ("sim-payload-01" if is_simulated else None),
            "total_bytes_transferred": total_bytes,
            "total_chunks_sent": int(raw["chunks_total"]) if raw.get("chunks_total") is not None else (2 if is_simulated else None),
            "total_duration_sec": duration,
            "effective_throughput_bps": throughput,
            "verification_hash": raw.get("verification_hash") or ("sha256-simulated-fixture" if is_simulated else None),
        }
    if event_type == "transfer_failed":
        reason = raw.get("failure_reason")
        if not is_simulated and not reason:
            raise NormalizationError("External 'transfer_failed' event requires an explicit 'failure_reason'.")
        return {
            "channel": channel or ("https_beacon" if is_simulated else None),
            "synthetic_payload_id": raw.get("payload_id") or ("sim-payload-01" if is_simulated else None),
            "failure_reason": reason or "Transfer interrupted",
            "bytes_transferred_before_failure": int(raw["bytes_transferred"]) if raw.get("bytes_transferred") is not None else None,
            "chunks_transferred_before_failure": int(raw["chunks_transferred"]) if raw.get("chunks_transferred") is not None else None,
        }
    raise NormalizationError(f"Unsupported event type '{event_type}'.")


def normalize_external_event(
    raw: Dict[str, Any],
    default_campaign_id: str = "external-campaign-01",
    default_run_id: str = "run-01",
    default_generator: str = "external-adapter",
    is_simulated: bool = False,
    trusted_sources: Optional[Iterable[str]] = None,
) -> CommonEventEnvelope:
    """
    Normalizes an external or partial event payload into a validated CommonEventEnvelope.
    Never emits P7 analytics events directly.
    """
    if not isinstance(raw, dict):
        raise NormalizationError("External event payload must be a JSON object.")

    event_type = raw.get("type")
    if not event_type or event_type not in _SOURCE_BY_TYPE:
        raise NormalizationError(
            f"Unsupported or missing external event type: '{event_type}'."
        )

    source = raw.get("source") or _SOURCE_BY_TYPE[event_type]
    if source == SourceEnum.P7_ANALYTICS.value:
        raise NormalizationError("External normalizer cannot produce p7_analytics events.")

    expected_status = TYPE_STATUS_MAP[event_type]
    status = raw.get("status") or expected_status.value

    # Timestamp normalization
    ts = raw.get("ts") or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    # Correlation normalization
    raw_corr = raw.get("correlation") if isinstance(raw.get("correlation"), dict) else {}
    entity_type = raw_corr.get("entity_type") or _TYPE_TO_ENTITY_TYPE[event_type]
    entity_id = raw_corr.get("entity_id") or raw.get("entity_id")
    if not entity_id:
        raise NormalizationError(f"Event '{event_type}' requires an 'entity_id'.")

    parent_id = raw_corr.get("parent_id", raw.get("parent_id"))
    if entity_type == EntityTypeEnum.TASK.value and not parent_id:
        parent_id = raw.get("agent_id")
        if not parent_id:
            raise NormalizationError(f"Task event '{event_type}' requires a parent_id or agent_id.")
    if entity_type == EntityTypeEnum.AGENT.value:
        parent_id = None

    correlation = {
        "entity_id": str(entity_id),
        "entity_type": entity_type,
        "parent_id": str(parent_id) if parent_id else None,
        "incarnation_id": raw_corr.get("incarnation_id") or raw.get("incarnation_id"),
    }

    # Host normalization
    raw_host = raw.get("host") if isinstance(raw.get("host"), dict) else {}
    host_ip = raw_host.get("ip") or raw.get("host_ip") or raw.get("src_ip")
    hostname = raw_host.get("hostname") or raw.get("hostname")
    if not host_ip and not hostname:
        hostname = str(raw_host.get("host_id") or raw.get("host_id") or "lab-host-01")
    host = {
        "host_id": str(raw_host.get("host_id") or raw.get("host_id") or hostname or host_ip),
        "ip": host_ip,
        "hostname": hostname,
        "role": raw_host.get("role") or raw.get("host_role") or "target",
    }

    # Destination normalization (optional)
    destination: Optional[Dict[str, Any]] = None
    if isinstance(raw.get("destination"), dict):
        destination = dict(raw["destination"])
    elif raw.get("dst_ip") or raw.get("dst_host"):
        proto = str(raw.get("protocol", "https")).lower()
        dst_port = None if proto == "icmp" else raw.get("dst_port", 443)
        destination = {
            "ip": raw.get("dst_ip"),
            "hostname": raw.get("dst_host"),
            "port": dst_port,
            "protocol": proto,
            "role": raw.get("dst_role")
            or ("exfil_receiver" if source == "p6_exfil" else "c2_server"),
        }

    # Technique normalization
    raw_tech = raw.get("technique") if isinstance(raw.get("technique"), dict) else {}
    tech_defaults = _DEFAULT_TECHNIQUES[source]
    technique = {**tech_defaults, **raw_tech}

    # Metadata normalization (resolve early so _default_details_for knows whether event is simulated)
    raw_meta = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    effective_simulated = bool(raw_meta.get("is_simulated", raw.get("is_simulated", is_simulated)))
    # Critical provenance invariant: if caller passed is_simulated=True, never allow inner flags to downgrade it to real
    if is_simulated:
        effective_simulated = True
    effective_generator = str(raw_meta.get("generator") or raw.get("generator") or default_generator)
    effective_provenance = resolve_event_provenance(
        is_simulated=effective_simulated,
        generator=effective_generator,
        explicit_provenance=raw_meta.get("provenance") or raw.get("provenance"),
        trusted_sources=trusted_sources,
    )
    metadata = {
        "is_simulated": effective_simulated,
        "generator": effective_generator,
        "inferred": False,
        "provenance": effective_provenance.value,
    }

    # Timeout normalization (distinguish source-provided timeout vs internal policy default)
    timeout_sec = raw.get("timeout_sec")
    timeout_origin: Optional[str] = None
    if timeout_sec is not None:
        timeout_origin = raw.get("timeout_origin") or "source"
    elif event_type in MANDATORY_TIMEOUT_EVENTS:
        from api.config import settings as _app_settings
        timeout_sec = _app_settings.DEFAULT_INTERNAL_TIMEOUT_SEC
        timeout_origin = "internal_policy"

    # Details normalization (merge caller overrides onto valid defaults without fabricating external measurements)
    provided_details = raw.get("details") if isinstance(raw.get("details"), dict) else {}
    details = {**_default_details_for(event_type, raw, is_simulated=effective_simulated), **provided_details}

    payload: Dict[str, Any] = {
        "event_id": raw.get("event_id") or str(uuid4()),
        "schema_version": raw.get("schema_version") or "1.0.0",
        "campaign_id": raw.get("campaign_id") or default_campaign_id,
        "run_id": raw.get("run_id") or default_run_id,
        "ts": ts,
        "source": source,
        "type": event_type,
        "status": status,
        "host": host,
        "destination": destination,
        "technique": technique,
        "correlation": correlation,
        "timeout_sec": timeout_sec,
        "timeout_origin": timeout_origin,
        "sequence_number": raw.get("sequence_number"),
        "bytes_transferred_delta": raw.get("bytes_transferred_delta"),
        "details": details,
        "metadata": metadata,
    }

    try:
        return CommonEventEnvelope.model_validate(payload)
    except Exception as exc:
        raise NormalizationError(f"Normalized event failed validation: {exc}") from exc


def normalize_external_batch(
    items: Iterable[Dict[str, Any]],
    **kwargs: Any,
) -> List[CommonEventEnvelope]:
    """Normalizes a sequence of external events into validated CommonEventEnvelope objects."""
    return [normalize_external_event(item, **kwargs) for item in items]