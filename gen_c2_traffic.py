#!/usr/bin/env python3
"""
gen_c2_traffic.py - Canonical synthetic C2-relay traffic generator for Project 07.

Produces raw P4 C2 payload events for POST /api/v1/c2/ingest with:
  * 3 agents (2 targets + 1 pivot) beaconing with jitter
  * tasks, shell sessions, and exfil transfers correlated to their parent agent
  * deterministic outcomes: success, failure, stall (goes silent), silent beacon drop
  * two primary operational profiles:
      - clean   (run-01): normal C2 operations, all lifecycles succeed, agents stop cleanly
      - hostile (run-02): task/shell/exfil failures, stalls, and silent beacon drop

All generated events are explicitly marked is_simulated=true.
Nothing here represents verified real P4 C2 server output.

Examples:
  python gen_c2_traffic.py --profile clean   --run run-01 --speed 0.1 --out run01.json
  python gen_c2_traffic.py --profile hostile --run run-02 --speed 0.1 --out run02.json
  python gen_c2_traffic.py --profile hostile --run run-02 --speed 0.1 --post http://127.0.0.1:8000
"""
import argparse
import json
import random
import sys
import time
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

# Outcome pools are consumed in order, so each profile is deterministic:
# "ok" = completes, "fail" = *_failed event, "stall" = goes silent mid-way.
PROFILES: Dict[str, Dict[str, Any]] = {
    "clean": dict(
        tasks=["ok"] * 9,
        shells=["ok", "ok"],
        exfils=["ok", "ok"],
        silent_drop=False,
        exfil_kb=64,
    ),
    "mixed": dict(
        tasks=["ok", "ok", "fail", "ok", "ok", "stall", "ok", "ok", "ok"],
        shells=["ok", "fail"],
        exfils=["ok", "fail"],
        silent_drop=False,
        exfil_kb=128,
    ),
    "hostile": dict(
        tasks=["fail", "ok", "stall", "fail", "ok", "fail", "ok", "stall", "fail"],
        shells=["fail", "stall"],
        exfils=["fail", "stall"],
        silent_drop=True,
        exfil_kb=256,
    ),
}

PRIMARY_DEMO_RUNS: Dict[str, Dict[str, str]] = {
    "clean": {
        "profile": "clean",
        "run_id": "run-01",
        "name": "Clean Operations",
        "description": (
            "Normal C2 operations across 3 agents (2 targets + 1 pivot): regular beacons, "
            "9 completed tasks, 2 closed shell sessions, 2 completed exfiltration transfers, "
            "and clean agent shutdown."
        ),
    },
    "hostile": {
        "profile": "hostile",
        "run_id": "run-02",
        "name": "Hostile Operations",
        "description": (
            "Abnormal and hostile C2 operations: task failures, stalled tasks, failed/stalled "
            "shell sessions and exfiltration transfers, plus a silent beacon drop triggering "
            "Project 07 Watchdog alerts."
        ),
    },
}

AGENTS = [
    dict(name="ws-01", ip="10.30.10.15", role="target", channel="https"),
    dict(name="srv-01", ip="10.30.20.10", role="target", channel="https"),
    dict(name="pivot-01", ip="10.30.30.55", role="pivot", channel="dns"),
]
EXFIL_CHANNELS = [("dns", "dns_tunnel"), ("icmp", "icmp_tunnel"), ("https", "https_beacon")]
ERRORS = [
    ("PermissionDenied", "Access denied while enumerating protected path"),
    ("ExecutionTimeout", "Command did not return within the allowed window"),
    ("ModuleLoadError", "Required module could not be loaded on target"),
]


def _det_uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def build_plan(
    profile: str,
    duration: int = 300,
    seed: int = 42,
    run_id: str = "run-01",
) -> List[Tuple[float, Dict[str, Any]]]:
    """
    Return a time-ordered list of (offset_sec, event_dict) in SIMULATED seconds.
    Scoped by (seed, profile, run_id) so run-01 and run-02 never collide on agent_id or entity IDs.
    """
    if profile not in PROFILES:
        raise ValueError(f"Unknown profile '{profile}'. Valid profiles: {', '.join(sorted(PROFILES))}")

    rng = random.Random(f"{seed}:{profile}:{run_id}")
    cfg = PROFILES[profile]
    tag = f"{rng.getrandbits(24):06x}"
    ev: List[Tuple[float, Dict[str, Any]]] = []

    def base(agent: Dict[str, Any], kind: str, **extra: Any) -> Dict[str, Any]:
        return dict(
            kind=kind,
            c2_server_id="lab-c2-01",
            agent_id=agent["id"],
            host_id=agent["name"],
            host_ip=agent["ip"],
            host_role=agent["role"],
            c2_ip="198.51.100.10",
            c2_port=443,
            is_simulated=True,
            **extra,
        )

    agents = [dict(a, id=f"c2-agent-{a['name']}-{tag}") for a in AGENTS]
    interval = 30
    drop_agent = agents[1] if cfg["silent_drop"] else None
    end_at = {a["id"]: float(duration) for a in agents}
    if drop_agent:
        end_at[drop_agent["id"]] = float(max(60, int(duration * 0.45)))

    # --- agents + jittered beacons -------------------------------------
    agent_start: Dict[str, float] = {}
    for i, a in enumerate(agents):
        t0 = float(i * 4)
        agent_start[a["id"]] = t0
        ev.append((
            t0,
            base(
                a,
                "agent_registered",
                channel=a["channel"],
                beacon_interval_sec=interval,
                timeout_sec=interval * 3,
            ),
        ))
        t, n = t0, 0
        while True:
            t += interval * rng.uniform(0.8, 1.2)
            if t >= end_at[a["id"]]:
                break
            n += 1
            ev.append((
                t,
                base(
                    a,
                    "beacon_checkin",
                    channel=a["channel"],
                    beacon_counter=n,
                    latency_ms=rng.randint(15, 140),
                    timeout_sec=interval * 3,
                ),
            ))

    def window(agent: Dict[str, Any], length: float) -> float:
        earliest = agent_start[agent["id"]] + 5.0
        latest = max(earliest + 1.0, end_at[agent["id"]] - length - 5.0)
        return rng.uniform(earliest, latest)

    # --- tasks -----------------------------------------------------------
    for k, outcome in enumerate(cfg["tasks"]):
        a = agents[k % len(agents)]
        t = window(a, 28.0)
        tid = f"c2-task-{tag}-{k:02d}"
        ev.append((t, base(a, "task_started", task_id=tid, channel=a["channel"], timeout_sec=60)))
        if outcome == "stall":
            continue
        ev.append((
            t + 10.0,
            base(
                a,
                "task_progress",
                task_id=tid,
                progress_percent=50,
                output_chunk_index=0,
                partial_output_len=rng.randint(200, 900),
            ),
        ))
        if outcome == "ok":
            ev.append((
                t + 25.0,
                base(
                    a,
                    "task_completed",
                    task_id=tid,
                    duration_ms=rng.randint(900, 4000),
                    output_summary="Task completed cleanly",
                    output_bytes=rng.randint(512, 8192),
                ),
            ))
        else:
            et, em = rng.choice(ERRORS)
            ev.append((
                t + 18.0,
                base(
                    a,
                    "task_failed",
                    task_id=tid,
                    exit_code=1,
                    error_type=et,
                    error_message=em,
                ),
            ))

    # --- shell sessions (on the two targets) -----------------------------
    for k, outcome in enumerate(cfg["shells"]):
        a = agents[k % 2]
        t = window(a, 42.0)
        sid = f"c2-shell-{tag}-{k:02d}"
        sh = dict(session_id=sid, protocol="tcp", shell_technique="tcp_reverse")
        ev.append((t, base(a, "shell_requested", timeout_sec=60, **sh)))
        if outcome == "stall":
            continue
        if outcome == "fail":
            ev.append((t + 6.0, base(a, "shell_failed", failure_reason="connection_refused", **sh)))
            continue
        ev.append((t + 5.0, base(a, "shell_established", timeout_sec=90, **sh)))
        ev.append((
            t + 20.0,
            base(a, "shell_activity", command_count=rng.randint(2, 9), uptime_sec=15, **sh),
        ))
        ev.append((t + 40.0, base(a, "shell_closed", exit_reason="operator_closed", **sh)))

    # --- exfil transfers (pivot first, then a target) ----------------------
    total = cfg["exfil_kb"] * 1024
    for k, outcome in enumerate(cfg["exfils"]):
        a = agents[2] if k == 0 else agents[0]
        proto, chan = EXFIL_CHANNELS[k % len(EXFIL_CHANNELS)]
        chunks = 8
        csz = total // chunks
        t = window(a, 70.0)
        xid = f"c2-exfil-{tag}-{k:02d}"
        ex = dict(transfer_id=xid, protocol=proto, channel=chan)
        ev.append((
            t,
            base(
                a,
                "exfil_started",
                total_size_bytes=total,
                chunk_size_bytes=csz,
                chunks_total=chunks,
                timeout_sec=90,
                **ex,
            ),
        ))
        stop_after = {"ok": chunks - 1, "fail": 3, "stall": 4}[outcome]
        sent = 0
        for c in range(stop_after):
            sent += csz
            ev.append((
                t + 6.0 + c * 8.0,
                base(
                    a,
                    "exfil_progress",
                    chunk_index=c,
                    chunks_total=chunks,
                    total_size_bytes=total,
                    bytes_transferred_total=sent,
                    bytes_transferred_delta=csz,
                    **ex,
                ),
            ))
        tend = t + 6.0 + stop_after * 8.0
        if outcome == "ok":
            ev.append((
                tend,
                base(
                    a,
                    "exfil_completed",
                    total_size_bytes=total,
                    chunks_total=chunks,
                    total_duration_sec=float(tend - t),
                    bytes_transferred_delta=csz,
                    **ex,
                ),
            ))
        elif outcome == "fail":
            ev.append((
                tend,
                base(
                    a,
                    "exfil_failed",
                    failure_reason="receiver_unreachable",
                    bytes_transferred_before_failure=sent,
                    **ex,
                ),
            ))

    # Emit explicit agent_stopped strictly after all child operations for non-dropped agents
    for a in agents:
        if a is not drop_agent:
            ev.append((float(duration), base(a, "agent_stopped", exit_reason="normal_shutdown")))

    ev.sort(key=lambda x: x[0])
    return ev


def generate_run_events(
    profile: str,
    campaign_id: str = "lab-exercise",
    run_id: Optional[str] = None,
    duration: int = 300,
    speed: float = 0.05,
    seed: int = 42,
    base_time: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """
    Generates deterministic, time-ordered C2 payload events for a given profile and run_id.
    Suitable for direct invocation by the backend API or CLI.
    """
    eff_run_id = run_id or ("run-01" if profile == "clean" else "run-02")
    plan = build_plan(profile=profile, duration=duration, seed=seed, run_id=eff_run_id)
    id_rng = random.Random(f"ids:{seed}:{profile}:{campaign_id}:{eff_run_id}")
    scale = speed if speed > 0 else 0.05
    start_dt = (base_time or datetime.now(timezone.utc)) - timedelta(seconds=duration * scale)

    events: List[Dict[str, Any]] = []
    for off, raw in plan:
        e = dict(raw)
        e["campaign_id"] = campaign_id
        e["run_id"] = eff_run_id
        e["event_id"] = _det_uuid(id_rng)
        e["ts"] = (start_dt + timedelta(seconds=off * scale)).isoformat().replace("+00:00", "Z")
        for k in ("timeout_sec", "beacon_interval_sec"):
            if k in e:
                e[k] = max(2, int(round(e[k] * scale)))
        events.append(e)
    return events


def post(url: str, api_key: Optional[str], payload: Dict[str, Any]) -> Dict[str, Any]:
    req = urllib.request.Request(
        url.rstrip("/") + "/api/v1/c2/ingest",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **({"X-API-Key": api_key} if api_key else {})},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--profile", choices=sorted(PROFILES), default="clean")
    p.add_argument("--campaign", default="lab-exercise")
    p.add_argument("--run", default=None)
    p.add_argument("--duration", type=int, default=300, help="simulated seconds (default 300)")
    p.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="time scale: 0.1 = 10x faster (timeouts shrink too). Default 1.0",
    )
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", help="write a JSON file you can POST later")
    p.add_argument("--post", metavar="URL", help="stream live to the dashboard, e.g. http://127.0.0.1:8000")
    p.add_argument("--api-key")
    a = p.parse_args()

    eff_run = a.run or ("run-01" if a.profile == "clean" else "run-02")

    if a.post:
        plan = build_plan(a.profile, a.duration, a.seed, run_id=eff_run)
        id_rng = random.Random(f"ids:{a.seed}:{a.profile}:{a.campaign}:{eff_run}")
        s = a.speed
        print(f"[*] streaming {len(plan)} events ({a.profile}) to {a.post}  campaign={a.campaign} run={eff_run}")
        prev, ok, bad = 0.0, 0, 0
        for off, raw in plan:
            time.sleep(max(0.0, (off - prev) * s))
            prev = off
            e = dict(raw, campaign_id=a.campaign, run_id=eff_run, event_id=_det_uuid(id_rng))
            for k in ("timeout_sec", "beacon_interval_sec"):
                if k in e:
                    e[k] = max(2, int(round(e[k] * s)))
            e["ts"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            try:
                r = post(a.post, a.api_key, {"is_simulated": True, "events": [e]})
                ok += r["accepted_count"]
                bad += r["failed_count"]
                if r["failed_count"]:
                    print("   REJECTED:", e["kind"], [x["error"] for x in r["results"] if x["error"]])
            except Exception as ex:
                bad += 1
                print("   ERROR:", e["kind"], ex)
        print(f"[+] done: accepted={ok} failed={bad}")
        return 0 if bad == 0 else 1

    events = generate_run_events(
        profile=a.profile,
        campaign_id=a.campaign,
        run_id=eff_run,
        duration=a.duration,
        speed=a.speed,
        seed=a.seed,
    )
    path = a.out or f"c2_traffic_{eff_run}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(
            {
                "is_simulated": True,
                "fixture_note": f"Synthetic generated traffic, profile={a.profile}. Not real C2 output.",
                "events": events,
            },
            fh,
            indent=1,
        )
    print(f"[+] wrote {len(events)} events -> {path}   (profile={a.profile}, run={eff_run})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
