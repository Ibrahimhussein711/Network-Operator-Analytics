"""
CLI Runner for C2-First Synthetic Scenarios.
Streams raw C2 payloads through POST /api/v1/c2/ingest so synthetic telemetry
exercises the exact same C2 adapter, normalizer, tracker, and WebSocket pipeline
as external telemetry.

Usage:
    python -m synthetic.c2_runner --list
    python -m synthetic.c2_runner --scenario normal_c2_lifecycle --campaign sim-camp-01 --run run-01 --seed 42
    python -m synthetic.c2_runner --scenario shell_lifecycle --pace 0.5
"""

import argparse
import os
import sys
import time
import httpx

from .c2_scenarios import C2_SCENARIOS, generate_c2_scenario_payloads, list_c2_scenarios


def run_c2_scenario_cli(
    api_url: str,
    scenario_id: str,
    campaign_id: str | None = None,
    run_id: str = "run-01",
    seed: int | None = None,
    pace: float = 0.0,
    api_key: str | None = None,
) -> None:
    payloads = generate_c2_scenario_payloads(
        scenario_id=scenario_id,
        campaign_id=campaign_id,
        run_id=run_id,
        seed=seed,
    )
    base_url = api_url.rstrip("/")
    headers = {}
    effective_key = api_key or os.getenv("P7_API_KEY")
    if effective_key:
        headers["X-API-Key"] = effective_key

    print(
        f"[*] Running C2 scenario '{scenario_id}' "
        f"(events={len(payloads)}, campaign={payloads[0]['campaign_id']}, run={run_id}, seed={seed}, pace={pace}s)"
    )

    if pace and pace > 0:
        for idx, item in enumerate(payloads, start=1):
            resp = httpx.post(f"{base_url}/api/v1/c2/ingest", json=item, headers=headers, timeout=10.0)
            if resp.status_code != 200:
                print(f"[!] Event {idx} failed ({resp.status_code}): {resp.text}")
                sys.exit(1)
            print(f"  [{idx}/{len(payloads)}] {item['kind']} -> HTTP {resp.status_code}")
            if idx < len(payloads):
                time.sleep(pace)
    else:
        resp = httpx.post(
            f"{base_url}/api/v1/c2/ingest",
            json={"is_simulated": True, "events": payloads},
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code != 200:
            print(f"[!] Batch C2 ingest failed ({resp.status_code}): {resp.text}")
            sys.exit(1)
        data = resp.json()
        print(
            f"[+] Ingested: submitted={data['total_submitted']}, "
            f"accepted={data['accepted_count']}, deduplicated={data['deduplicated_count']}, failed={data['failed_count']}"
        )

    defn = C2_SCENARIOS[scenario_id]
    if defn.triggers_watchdog:
        print("[*] Waiting 1.2s for beacon timeout and triggering WatchdogEngine...")
        time.sleep(1.2)
        w_resp = httpx.post(
            f"{base_url}/api/v1/watchdogs/trigger",
            params={"campaign_id": payloads[0]["campaign_id"], "run_id": run_id},
            headers=headers,
            timeout=10.0,
        )
        if w_resp.status_code == 200:
            print(f"[+] Watchdog emitted {len(w_resp.json())} alert event(s).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Project 07 C2-First Synthetic Scenario Runner")
    parser.add_argument("--list", action="store_true", help="List available C2 scenarios")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Base URL of Project 07 API")
    parser.add_argument("--scenario", default="normal_c2_lifecycle", help="Scenario ID")
    parser.add_argument("--campaign", default=None, help="Campaign ID")
    parser.add_argument("--run", default="run-01", help="Run ID")
    parser.add_argument("--seed", type=int, default=None, help="Deterministic seed")
    parser.add_argument("--pace", type=float, default=0.0, help="Seconds delay between events")
    parser.add_argument("--api-key", default=None, help="Optional X-API-Key")
    args = parser.parse_args()

    if args.list:
        for sc in list_c2_scenarios():
            print(f"- {sc['scenario_id']}: {sc['name']} -- {sc['description']}")
        sys.exit(0)

    run_c2_scenario_cli(
        api_url=args.url,
        scenario_id=args.scenario,
        campaign_id=args.campaign,
        run_id=args.run,
        seed=args.seed,
        pace=args.pace,
        api_key=args.api_key,
    )
