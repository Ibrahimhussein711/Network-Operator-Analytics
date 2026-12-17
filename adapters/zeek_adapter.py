"""
Zeek conn.log Adapter for Project 07.
Parses Zeek connection logs (TSV or JSON-lines) and converts network flows
into correlated P4 (C2), P5 (Shell), and P6 (Exfil) CommonEventEnvelope objects.
"""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from models.envelope import CommonEventEnvelope
from .normalizer import normalize_external_event

_SHELL_PORTS = {22, 23, 1337, 2222, 4444, 4445, 9001}
_FAILED_CONN_STATES = {"S0", "REJ", "RSTO", "RSTOS0", "SH"}


def _to_int(val: Any, default: int = 0) -> int:
    if val is None or val in {"-", "(empty)", ""}:
        return default
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _to_float(val: Any, default: float = 0.0) -> float:
    if val is None or val in {"-", "(empty)", ""}:
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _parse_zeek_ts(val: Any) -> datetime:
    if isinstance(val, (int, float)):
        return datetime.fromtimestamp(float(val), tz=timezone.utc)
    if isinstance(val, str):
        try:
            return datetime.fromtimestamp(float(val), tz=timezone.utc)
        except ValueError:
            return datetime.fromisoformat(val.replace("Z", "+00:00"))
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_zeek_lines(lines: List[str]) -> List[Dict[str, Any]]:
    """Parses Zeek conn.log content in either TSV (with #fields) or JSON-lines format."""
    records: List[Dict[str, Any]] = []
    fields: Optional[List[str]] = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("#"):
            if line.startswith("#fields"):
                parts = line.split("\t")
                if len(parts) == 1:
                    parts = line.split()
                fields = parts[1:]
            continue

        if line.startswith("{"):
            records.append(json.loads(line))
            continue

        parts = line.split("\t")
        if fields and len(parts) >= len(fields):
            row = {
                fields[i]: (None if parts[i] in {"-", "(empty)"} else parts[i])
                for i in range(len(fields))
            }
            records.append(row)

    return records


def zeek_records_to_events(
    records: List[Dict[str, Any]],
    campaign_id: str = "zeek-real-campaign-01",
    run_id: str = "run-01",
    pivot_ips: Optional[Iterable[str]] = None,
) -> List[CommonEventEnvelope]:
    """Converts parsed Zeek conn.log records into validated CommonEventEnvelope events."""
    orig_ips: Set[str] = set()
    resp_ips: Set[str] = set()
    for rec in records:
        orig_ip = rec.get("id.orig_h") or rec.get("src_ip")
        resp_ip = rec.get("id.resp_h") or rec.get("dst_ip")
        if orig_ip:
            orig_ips.add(str(orig_ip))
        if resp_ip:
            resp_ips.add(str(resp_ip))

    detected_pivots: Set[str] = (orig_ips & resp_ips) | set(pivot_ips or [])

    events: List[CommonEventEnvelope] = []
    seen_agents: Dict[Tuple[str, str], int] = {}

    for idx, rec in enumerate(records):
        src_ip = rec.get("id.orig_h") or rec.get("src_ip") or "10.0.0.10"
        dst_ip = rec.get("id.resp_h") or rec.get("dst_ip") or "192.168.100.10"
        dst_port = _to_int(rec.get("id.resp_p") or rec.get("dst_port"), 0)
        proto = str(rec.get("proto") or "tcp").lower()
        service = str(rec.get("service") or "").lower()
        duration = max(0.1, _to_float(rec.get("duration"), 0.5))
        orig_bytes = _to_int(rec.get("orig_bytes"), 0)
        resp_bytes = _to_int(rec.get("resp_bytes"), 0)
        conn_state = str(rec.get("conn_state") or "SF").upper()
        uid = str(rec.get("uid") or f"zeek-{idx}")
        base_dt = _parse_zeek_ts(rec.get("ts"))

        host_id = f"host-{src_ip.replace('.', '-')}"
        host_role = rec.get("host_role") or ("pivot" if src_ip in detected_pivots else "target")
        is_failed = conn_state in _FAILED_CONN_STATES

        # 1) Covert Exfiltration heuristic (P6)
        if proto == "icmp" or (service == "dns" and orig_bytes >= 800) or orig_bytes >= 4096:
            xfer_id = f"xfer-zeek-{uid}"
            if proto == "icmp":
                exfil_channel = "icmp_tunnel"
                ev_proto = "icmp"
                attack_id = "T1048"
            elif service == "dns" or dst_port == 53:
                exfil_channel = "dns_tunnel"
                ev_proto = "dns"
                attack_id = "T1048.003"
            else:
                exfil_channel = "https_beacon"
                ev_proto = "https" if dst_port == 443 else proto
                attack_id = "T1041"

            total_size = max(1, orig_bytes)
            events.append(
                normalize_external_event(
                    {
                        "campaign_id": campaign_id,
                        "run_id": run_id,
                        "ts": _iso(base_dt),
                        "source": "p6_exfil",
                        "type": "transfer_started",
                        "entity_id": xfer_id,
                        "host_id": host_id,
                        "host_ip": src_ip,
                        "host_role": host_role,
                        "dst_ip": dst_ip,
                        "dst_port": None if ev_proto == "icmp" else (dst_port or 443),
                        "protocol": ev_proto,
                        "channel": exfil_channel,
                        "payload_id": f"zeek-payload-{uid}",
                        "total_size_bytes": total_size,
                        "chunk_size_bytes": min(1024, total_size),
                        "technique": {"attack_id": attack_id},
                    },
                    default_generator="zeek-conn-adapter",
                    is_simulated=False,
                )
            )
            if is_failed:
                events.append(
                    normalize_external_event(
                        {
                            "campaign_id": campaign_id,
                            "run_id": run_id,
                            "ts": _iso(base_dt + timedelta(seconds=duration)),
                            "source": "p6_exfil",
                            "type": "transfer_failed",
                            "entity_id": xfer_id,
                            "host_id": host_id,
                            "host_ip": src_ip,
                            "host_role": host_role,
                            "dst_ip": dst_ip,
                            "dst_port": None if ev_proto == "icmp" else (dst_port or 443),
                            "protocol": ev_proto,
                            "channel": exfil_channel,
                            "payload_id": f"zeek-payload-{uid}",
                            "failure_reason": f"Zeek conn_state={conn_state}",
                            "technique": {"attack_id": attack_id},
                        },
                        default_generator="zeek-conn-adapter",
                        is_simulated=False,
                    )
                )
            else:
                events.append(
                    normalize_external_event(
                        {
                            "campaign_id": campaign_id,
                            "run_id": run_id,
                            "ts": _iso(base_dt + timedelta(seconds=duration)),
                            "source": "p6_exfil",
                            "type": "transfer_completed",
                            "entity_id": xfer_id,
                            "host_id": host_id,
                            "host_ip": src_ip,
                            "host_role": host_role,
                            "dst_ip": dst_ip,
                            "dst_port": None if ev_proto == "icmp" else (dst_port or 443),
                            "protocol": ev_proto,
                            "channel": exfil_channel,
                            "payload_id": f"zeek-payload-{uid}",
                            "total_size_bytes": total_size,
                            "total_duration_sec": duration,
                            "bytes_transferred_delta": total_size,
                            "technique": {"attack_id": attack_id},
                        },
                        default_generator="zeek-conn-adapter",
                        is_simulated=False,
                    )
                )
            continue

        # 2) Interactive Shell heuristic (P5)
        if proto == "tcp" and (service in {"ssh", "telnet", "shell"} or dst_port in _SHELL_PORTS):
            sess_id = f"sess-zeek-{uid}"
            shell_tech = "https_tunnel" if dst_port == 443 else "tcp_reverse"
            events.append(
                normalize_external_event(
                    {
                        "campaign_id": campaign_id,
                        "run_id": run_id,
                        "ts": _iso(base_dt),
                        "source": "p5_shell",
                        "type": "connection_requested",
                        "entity_id": sess_id,
                        "host_id": host_id,
                        "host_ip": src_ip,
                        "host_role": host_role,
                        "dst_ip": dst_ip,
                        "dst_port": dst_port or 4444,
                        "protocol": "tcp",
                        "shell_technique": shell_tech,
                    },
                    default_generator="zeek-conn-adapter",
                    is_simulated=False,
                )
            )
            if is_failed:
                events.append(
                    normalize_external_event(
                        {
                            "campaign_id": campaign_id,
                            "run_id": run_id,
                            "ts": _iso(base_dt + timedelta(milliseconds=250)),
                            "source": "p5_shell",
                            "type": "connection_failed",
                            "entity_id": sess_id,
                            "host_id": host_id,
                            "host_ip": src_ip,
                            "host_role": host_role,
                            "dst_ip": dst_ip,
                            "dst_port": dst_port or 4444,
                            "protocol": "tcp",
                            "shell_technique": shell_tech,
                            "failure_reason": f"Zeek conn_state={conn_state}",
                        },
                        default_generator="zeek-conn-adapter",
                        is_simulated=False,
                    )
                )
            else:
                events.append(
                    normalize_external_event(
                        {
                            "campaign_id": campaign_id,
                            "run_id": run_id,
                            "ts": _iso(base_dt + timedelta(milliseconds=150)),
                            "source": "p5_shell",
                            "type": "connection_established",
                            "entity_id": sess_id,
                            "host_id": host_id,
                            "host_ip": src_ip,
                            "host_role": host_role,
                            "dst_ip": dst_ip,
                            "dst_port": dst_port or 4444,
                            "protocol": "tcp",
                            "shell_technique": shell_tech,
                        },
                        default_generator="zeek-conn-adapter",
                        is_simulated=False,
                    )
                )
                if conn_state == "SF":
                    events.append(
                        normalize_external_event(
                            {
                                "campaign_id": campaign_id,
                                "run_id": run_id,
                                "ts": _iso(base_dt + timedelta(seconds=duration)),
                                "source": "p5_shell",
                                "type": "session_closed",
                                "entity_id": sess_id,
                                "host_id": host_id,
                                "host_ip": src_ip,
                                "host_role": host_role,
                                "dst_ip": dst_ip,
                                "dst_port": dst_port or 4444,
                                "protocol": "tcp",
                                "shell_technique": shell_tech,
                                "total_duration_sec": max(1, int(duration)),
                            },
                            default_generator="zeek-conn-adapter",
                            is_simulated=False,
                        )
                    )
            continue

        # 3) Default C2 Beaconing heuristic (P4)
        agent_key = (src_ip, dst_ip)
        agent_id = f"agent-{src_ip.replace('.', '-')}"
        if service == "dns" or dst_port == 53:
            c2_channel = "dns"
            ev_proto = "dns"
            attack_id = "T1071.004"
        elif dst_port in {80, 8080} or service == "http":
            c2_channel = "http"
            ev_proto = "http"
            attack_id = "T1071.001"
        else:
            c2_channel = "https"
            ev_proto = "https"
            attack_id = "T1071.001"

        if agent_key not in seen_agents:
            seen_agents[agent_key] = 0
            events.append(
                normalize_external_event(
                    {
                        "campaign_id": campaign_id,
                        "run_id": run_id,
                        "ts": _iso(base_dt),
                        "source": "p4_c2",
                        "type": "agent_registered",
                        "entity_id": agent_id,
                        "host_id": host_id,
                        "host_ip": src_ip,
                        "host_role": host_role,
                        "dst_ip": dst_ip,
                        "dst_port": dst_port or 443,
                        "protocol": ev_proto,
                        "channel": c2_channel,
                        "technique": {"attack_id": attack_id},
                    },
                    default_generator="zeek-conn-adapter",
                    is_simulated=False,
                )
            )
        else:
            seen_agents[agent_key] += 1
            events.append(
                normalize_external_event(
                    {
                        "campaign_id": campaign_id,
                        "run_id": run_id,
                        "ts": _iso(base_dt),
                        "source": "p4_c2",
                        "type": "beacon_checkin",
                        "entity_id": agent_id,
                        "host_id": host_id,
                        "host_ip": src_ip,
                        "host_role": host_role,
                        "dst_ip": dst_ip,
                        "dst_port": dst_port or 443,
                        "protocol": ev_proto,
                        "channel": c2_channel,
                        "beacon_counter": seen_agents[agent_key],
                        "bytes_transferred_delta": orig_bytes + resp_bytes,
                        "technique": {"attack_id": attack_id},
                    },
                    default_generator="zeek-conn-adapter",
                    is_simulated=False,
                )
            )

    return events


def zeek_file_to_events(
    file_path: str | Path,
    campaign_id: str = "zeek-real-campaign-01",
    run_id: str = "run-01",
    pivot_ips: Optional[Iterable[str]] = None,
) -> List[CommonEventEnvelope]:
    """Reads a Zeek conn.log file from disk and converts it to CommonEventEnvelope events."""
    lines = Path(file_path).read_text(encoding="utf-8").splitlines()
    records = parse_zeek_lines(lines)
    return zeek_records_to_events(
        records,
        campaign_id=campaign_id,
        run_id=run_id,
        pivot_ips=pivot_ips,
    )


if __name__ == "__main__":
    import argparse
    import os
    import sys
    import httpx

    parser = argparse.ArgumentParser(description="Ingest a Zeek conn.log file into Project 07")
    parser.add_argument("--file", default="samples/zeek_conn_sample.log", help="Path to Zeek conn.log")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Base URL of Project 07 API")
    parser.add_argument("--campaign", default="zeek-real-campaign-01", help="Campaign ID")
    parser.add_argument("--run", default="run-01", help="Run ID")
    parser.add_argument("--api-key", default=None, help="Optional API key (or P7_API_KEY)")
    parser.add_argument(
        "--pace",
        type=float,
        default=0.0,
        help="Seconds to wait between sending each event individually for live demo streaming (0 = batch mode)",
    )
    parser.add_argument(
        "--pivot-ip",
        action="append",
        default=[],
        help="Optional host IP to explicitly tag as pivot (auto-detected if IP appears as both orig and resp)",
    )

    args = parser.parse_args()
    events = zeek_file_to_events(
        args.file,
        campaign_id=args.campaign,
        run_id=args.run,
        pivot_ips=args.pivot_ip,
    )
    payload = [ev.model_dump(mode="json") for ev in events]

    headers = {}
    key = args.api_key or os.getenv("P7_API_KEY")
    if key:
        headers["X-API-Key"] = key

    base_url = args.url.rstrip("/")

    if args.pace and args.pace > 0:
        print(
            f"[*] Streaming {len(payload)} real telemetry events from '{args.file}' "
            f"to {base_url}/api/v1/events (pace={args.pace}s)..."
        )
        accepted = 0
        dedup = 0
        failed = 0
        for idx, ev in enumerate(payload, start=1):
            resp = httpx.post(
                f"{base_url}/api/v1/events",
                json=ev,
                headers=headers,
                timeout=15.0,
            )
            host_label = ev["host"]["host_id"]
            role_label = ev["host"]["role"]
            if resp.status_code in (200, 201):
                if resp.status_code == 201:
                    accepted += 1
                else:
                    dedup += 1
                print(
                    f"  [{idx}/{len(payload)}] {ev['source']} | {ev['type']} | "
                    f"{host_label} ({role_label}) -> {resp.status_code}"
                )
            else:
                failed += 1
                print(
                    f"  [{idx}/{len(payload)}] FAILED ({resp.status_code}): {resp.text}"
                )
            if idx < len(payload):
                time.sleep(args.pace)

        print(f"[+] Stream complete! Accepted: {accepted}, Deduplicated: {dedup}, Failed: {failed}")
        if failed > 0:
            sys.exit(1)
    else:
        print(f"[*] Parsed {len(payload)} real telemetry events from '{args.file}'. Sending to {base_url}...")
        resp = httpx.post(
            f"{base_url}/api/v1/events/batch",
            json={"events": payload},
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