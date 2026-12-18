"""
P4 C2 Relay Adapter for Project 07.
Single upstream C2 interface adapter that normalizes raw P4 C2 Server telemetry
(including C2-relayed P5 shell tasks and P6 exfiltration tasks) into canonical
CommonEventEnvelope instances with agent/task lineage.
"""

import json
from pathlib import Path
import time
from typing import Any, Dict, Iterable, List, Optional

from models.envelope import CommonEventEnvelope
from .normalizer import NormalizationError, normalize_external_event

_KIND_TO_CANONICAL_TYPE: Dict[str, str] = {
    # P4 C2 native events
    "agent_registered": "agent_registered",
    "register": "agent_registered",
    "beacon_checkin": "beacon_checkin",
    "checkin": "beacon_checkin",
    "beacon": "beacon_checkin",
    # Optional/synthetic agent lifecycle events (not verified P4 protocol)
    "agent_stopped": "agent_stopped",
    "stopped": "agent_stopped",
    "agent_shutdown": "agent_stopped",
    "agent_failed": "agent_failed",
    "agent_error": "agent_failed",
    "task_started": "task_started",
    "task_dispatched": "task_started",
    "task_progress": "task_progress",
    "task_completed": "task_completed",
    "task_result": "task_completed",
    "task_failed": "task_failed",
    # C2-relayed P5 Shell capabilities
    "shell_requested": "connection_requested",
    "connection_requested": "connection_requested",
    "shell_established": "connection_established",
    "connection_established": "connection_established",
    "shell_activity": "session_activity",
    "session_activity": "session_activity",
    "shell_closed": "session_closed",
    "session_closed": "session_closed",
    "shell_failed": "connection_failed",
    "connection_failed": "connection_failed",
    # C2-relayed P6 Exfiltration capabilities
    "exfil_started": "transfer_started",
    "transfer_started": "transfer_started",
    "exfil_progress": "transfer_progress",
    "transfer_progress": "transfer_progress",
    "exfil_completed": "transfer_completed",
    "transfer_completed": "transfer_completed",
    "exfil_failed": "transfer_failed",
    "transfer_failed": "transfer_failed",
}

_SOURCE_BY_CANONICAL_TYPE: Dict[str, str] = {
    "agent_registered": "p4_c2",
    "beacon_checkin": "p4_c2",
    "agent_stopped": "p4_c2",
    "agent_failed": "p4_c2",
    "task_started": "p4_c2",
    "task_progress": "p4_c2",
    "task_completed": "p4_c2",
    "task_failed": "p4_c2",
    "connection_requested": "p5_shell",
    "connection_established": "p5_shell",
    "session_activity": "p5_shell",
    "session_closed": "p5_shell",
    "connection_failed": "p5_shell",
    "transfer_started": "p6_exfil",
    "transfer_progress": "p6_exfil",
    "transfer_completed": "p6_exfil",
    "transfer_failed": "p6_exfil",
}


def c2_record_to_envelope(
    raw: Dict[str, Any],
    default_campaign_id: str = "c2-live-campaign-01",
    default_run_id: str = "run-01",
    is_simulated: bool = False,
    trusted_sources: Optional[Iterable[str]] = None,
) -> CommonEventEnvelope:
    """
    Translates a single raw P4 C2 server payload (including C2-relayed P5/P6 tasks)
    into a validated CommonEventEnvelope.
    """
    if not isinstance(raw, dict):
        raise NormalizationError("C2 payload item must be a JSON object.")

    raw_kind = str(raw.get("kind") or raw.get("event") or raw.get("type") or "").strip().lower()
    canonical_type = _KIND_TO_CANONICAL_TYPE.get(raw_kind)
    if not canonical_type:
        raise NormalizationError(
            f"Unsupported or missing C2 event kind/type: '{raw_kind}'."
        )

    source = _SOURCE_BY_CANONICAL_TYPE[canonical_type]
    agent_id = raw.get("agent_id")

    # Resolve entity_id from C2-friendly identifiers
    if canonical_type in {"agent_registered", "beacon_checkin", "agent_stopped", "agent_failed"}:
        entity_id = raw.get("entity_id") or agent_id
        parent_id = None
    elif source == "p4_c2":
        entity_id = raw.get("entity_id") or raw.get("task_id")
        parent_id = raw.get("parent_id") or agent_id
    elif source == "p5_shell":
        entity_id = raw.get("entity_id") or raw.get("session_id") or raw.get("task_id")
        parent_id = raw.get("parent_id") or agent_id
    else:  # p6_exfil relayed via C2
        entity_id = raw.get("entity_id") or raw.get("transfer_id") or raw.get("task_id")
        parent_id = raw.get("parent_id") or agent_id

    if not entity_id:
        raise NormalizationError(
            f"C2 event '{raw_kind}' requires an entity_id, agent_id, task_id, session_id, or transfer_id."
        )

    # Destination resolution from c2_server / destination / flat fields
    destination = raw.get("destination")
    if not isinstance(destination, dict):
        c2_srv = raw.get("c2_server") if isinstance(raw.get("c2_server"), dict) else {}
        dst_ip = c2_srv.get("ip") or raw.get("c2_ip") or raw.get("dst_ip")
        dst_host = c2_srv.get("hostname") or raw.get("c2_host") or raw.get("dst_host")
        if dst_ip or dst_host:
            proto = str(
                c2_srv.get("protocol")
                or raw.get("protocol")
                or raw.get("channel")
                or "https"
            ).lower()
            if proto == "dns_tunnel":
                proto = "dns"
            elif proto == "icmp_tunnel":
                proto = "icmp"
            elif proto == "https_beacon":
                proto = "https"

            raw_port = c2_srv.get("port") or raw.get("c2_port") or raw.get("dst_port")
            dst_port = None if proto == "icmp" else (int(raw_port) if raw_port is not None else None)
            default_role = (
                "exfil_receiver"
                if source == "p6_exfil"
                else ("operator_listener" if source == "p5_shell" else "c2_server")
            )
            destination = {
                "ip": dst_ip,
                "hostname": dst_host,
                "port": dst_port,
                "protocol": proto,
                "role": c2_srv.get("role") or raw.get("dst_role") or default_role,
            }

    normalized_input: Dict[str, Any] = {
        **raw,
        "campaign_id": raw.get("campaign_id") or default_campaign_id,
        "run_id": raw.get("run_id") or default_run_id,
        "source": source,
        "type": canonical_type,
        "entity_id": str(entity_id),
        "parent_id": str(parent_id) if parent_id else None,
    }
    if destination is not None:
        normalized_input["destination"] = destination

    generator = raw.get("generator") or raw.get("c2_server_id") or "p4-c2-relay"

    return normalize_external_event(
        normalized_input,
        default_campaign_id=default_campaign_id,
        default_run_id=default_run_id,
        default_generator=str(generator),
        is_simulated=is_simulated,
        trusted_sources=trusted_sources,
    )


def c2_payload_to_events(
    payload: Any,
    default_campaign_id: str = "c2-live-campaign-01",
    default_run_id: str = "run-01",
    is_simulated: bool = False,
    trusted_sources: Optional[Iterable[str]] = None,
) -> List[CommonEventEnvelope]:
    """
    Accepts either a single C2 JSON object, a list of C2 objects,
    or an envelope object {'events': [...]} / {'records': [...]}.
    If the top-level object sets 'is_simulated': true, all contained events remain simulated.
    """
    top_simulated = is_simulated
    if isinstance(payload, dict):
        if payload.get("is_simulated") is True:
            top_simulated = True
        if isinstance(payload.get("events"), list):
            items: Iterable[Dict[str, Any]] = payload["events"]
        elif isinstance(payload.get("records"), list):
            items = payload["records"]
        else:
            items = [payload]
    elif isinstance(payload, list):
        items = payload
    else:
        raise NormalizationError("C2 payload must be a JSON object or list of objects.")

    return [
        c2_record_to_envelope(
            item,
            default_campaign_id=default_campaign_id,
            default_run_id=default_run_id,
            is_simulated=top_simulated,
            trusted_sources=trusted_sources,
        )
        for item in items
    ]


def c2_file_to_events(
    file_path: str | Path,
    default_campaign_id: str = "c2-live-campaign-01",
    default_run_id: str = "run-01",
    is_simulated: bool = True,
    trusted_sources: Optional[Iterable[str]] = None,
) -> List[CommonEventEnvelope]:
    """Loads a JSON or JSON-lines file exported from P4 C2 and converts to CommonEventEnvelope."""
    text = Path(file_path).read_text(encoding="utf-8").strip()
    if not text:
        return []
    if text.startswith("{") or text.startswith("["):
        try:
            data = json.loads(text)
            return c2_payload_to_events(
                data,
                default_campaign_id=default_campaign_id,
                default_run_id=default_run_id,
                is_simulated=is_simulated,
                trusted_sources=trusted_sources,
            )
        except json.JSONDecodeError:
            pass

    items = [json.loads(line) for line in text.splitlines() if line.strip()]
    return c2_payload_to_events(
        items,
        default_campaign_id=default_campaign_id,
        default_run_id=default_run_id,
        is_simulated=is_simulated,
        trusted_sources=trusted_sources,
    )


if __name__ == "__main__":
    import argparse
    import os
    import sys
    import httpx

    parser = argparse.ArgumentParser(description="Stream P4 C2 Relay JSON payloads into Project 07")
    parser.add_argument("--file", default="samples/c2_relay_sample.json", help="Path to C2 relay JSON")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Base URL of Project 07 API")
    parser.add_argument("--campaign", default="c2-live-campaign-01", help="Default campaign ID")
    parser.add_argument("--run", default="run-01", help="Default run ID")
    parser.add_argument("--pace", type=float, default=0.0, help="Seconds delay between events (0 = batch)")
    parser.add_argument("--api-key", default=None, help="Optional API key (or P7_API_KEY)")

    args = parser.parse_args()
    raw_text = Path(args.file).read_text(encoding="utf-8").strip()
    raw_obj = json.loads(raw_text)
    raw_items = (
        raw_obj["events"]
        if isinstance(raw_obj, dict) and isinstance(raw_obj.get("events"), list)
        else (raw_obj if isinstance(raw_obj, list) else [raw_obj])
    )

    headers = {}
    key = args.api_key or os.getenv("P7_API_KEY")
    if key:
        headers["X-API-Key"] = key

    base_url = args.url.rstrip("/")

    if args.pace and args.pace > 0:
        print(f"[*] Streaming {len(raw_items)} C2 relay payloads to {base_url}/api/v1/c2/ingest (pace={args.pace}s)...")
        for idx, item in enumerate(raw_items, start=1):
            item_payload = {
                "campaign_id": args.campaign,
                "run_id": args.run,
                **item,
            }
            resp = httpx.post(
                f"{base_url}/api/v1/c2/ingest",
                json=item_payload,
                headers=headers,
                timeout=15.0,
            )
            if resp.status_code == 200:
                res = resp.json()
                print(
                    f"  [{idx}/{len(raw_items)}] kind={item.get('kind')} -> "
                    f"accepted={res['accepted_count']} dedup={res['deduplicated_count']}"
                )
            else:
                print(f"  [{idx}/{len(raw_items)}] FAILED ({resp.status_code}): {resp.text}")
                sys.exit(1)
            if idx < len(raw_items):
                time.sleep(args.pace)
        print("[+] C2 live stream complete!")
    else:
        print(f"[*] Sending {len(raw_items)} C2 relay payloads to {base_url}/api/v1/c2/ingest...")
        patched = [{"campaign_id": args.campaign, "run_id": args.run, **it} for it in raw_items]
        resp = httpx.post(
            f"{base_url}/api/v1/c2/ingest",
            json={"events": patched},
            headers=headers,
            timeout=15.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            print(
                f"[+] Success! Accepted: {data['accepted_count']}, "
                f"Deduplicated: {data['deduplicated_count']}, Failed: {data['failed_count']}"
            )
        else:
            print(f"[!] Failed ({resp.status_code}): {resp.text}")
            sys.exit(1)