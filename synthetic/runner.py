"""
Standalone CLI tool to run synthetic scenarios against the Project 07 Ingestion API.
Usage:
    python -m synthetic.runner --list
    python -m synthetic.runner --url http://127.0.0.1:8000 --scenario mixed --campaign demo-01 --run run-01 --seed 42
    python -m synthetic.runner --url http://127.0.0.1:8000 --scenario normal --campaign demo-01 --run run-02 --seed 42 --speed 1.5
"""

import argparse
import os
import sys
import time
import httpx

from .scenarios import SCENARIO_BUILDERS, generate_scenario


def run_scenario(
    api_url: str,
    scenario_name: str,
    campaign_id: str,
    run_id: str,
    api_key: str | None = None,
    seed: int | None = None,
    speed: float = 0.0,
) -> None:
    print(
        f"[*] Initializing scenario '{scenario_name}' for Campaign='{campaign_id}', "
        f"Run='{run_id}' (seed={seed}, speed={speed})..."
    )

    try:
        events = generate_scenario(
            scenario_name=scenario_name,
            campaign_id=campaign_id,
            run_id=run_id,
            seed=seed,
        )
    except ValueError as exc:
        print(f"[!] {exc}")
        sys.exit(1)

    headers = {}
    effective_key = api_key or os.getenv("P7_API_KEY")
    if effective_key:
        headers["X-API-Key"] = effective_key

    base_url = api_url.rstrip("/")

    if speed and speed > 0:
        delay_sec = 1.0 / speed
        print(
            f"[*] Streaming {len(events)} events live to {base_url}/api/v1/events "
            f"(speed={speed}x, interval={delay_sec:.2f}s)..."
        )
        accepted = 0
        dedup = 0
        failed = 0
        try:
            for idx, ev in enumerate(events, start=1):
                resp = httpx.post(
                    f"{base_url}/api/v1/events",
                    json=ev,
                    headers=headers,
                    timeout=10.0,
                )
                host_info = ev.get("host", {})
                if resp.status_code in (200, 201):
                    if resp.status_code == 201:
                        accepted += 1
                    else:
                        dedup += 1
                    print(
                        f"  [{idx}/{len(events)}] {ev['source']} | {ev['type']} | "
                        f"{host_info.get('host_id')} ({host_info.get('role')}) -> {resp.status_code}"
                    )
                else:
                    failed += 1
                    print(f"  [{idx}/{len(events)}] FAILED ({resp.status_code}): {resp.text}")

                if idx < len(events):
                    time.sleep(delay_sec)
        except Exception as exc:
            print(f"[!] Error connecting to API: {exc}")
            sys.exit(1)

        print(f"[+] Live stream complete! Accepted: {accepted}, Deduplicated: {dedup}, Failed: {failed}")
        if failed > 0:
            sys.exit(1)
        return

    print(f"[*] Submitting {len(events)} events via batch endpoint to {base_url}...")
    try:
        resp = httpx.post(
            f"{base_url}/api/v1/events/batch",
            json={"events": events},
            headers=headers,
            timeout=10.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            print(
                f"[+] Ingestion complete! Submitted: {data['total_submitted']}, "
                f"Accepted: {data['accepted_count']}, "
                f"Deduplicated: {data['deduplicated_count']}, "
                f"Failed: {data['failed_count']}"
            )
        else:
            print(f"[!] Ingestion failed with status {resp.status_code}: {resp.text}")
            sys.exit(1)
    except Exception as exc:
        print(f"[!] Error connecting to API: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Project 07 Synthetic Scenario Runner")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Base URL of Ingestion API")
    parser.add_argument(
        "--scenario",
        default="normal",
        choices=list(SCENARIO_BUILDERS.keys()),
        help="Scenario to execute",
    )
    parser.add_argument("--campaign", default="campaign-demo-alpha", help="Campaign ID")
    parser.add_argument("--run", default="run-01", help="Run ID")
    parser.add_argument("--seed", type=int, default=None, help="Optional random seed for reproducible runs")
    parser.add_argument(
        "--speed",
        type=float,
        default=0.0,
        help="Live stream speed multiplier (0 = instant batch, 1.0 = 1 event/sec, 2.0 = 2 events/sec)",
    )
    parser.add_argument("--api-key", default=None, help="Optional API Key (or set P7_API_KEY)")
    parser.add_argument("--list", action="store_true", help="List available scenarios and exit")

    args = parser.parse_args()
    if args.list:
        print("Available scenarios:")
        for name in SCENARIO_BUILDERS:
            print(f"  - {name}")
        sys.exit(0)

    run_scenario(
        api_url=args.url,
        scenario_name=args.scenario,
        campaign_id=args.campaign,
        run_id=args.run,
        api_key=args.api_key,
        seed=args.seed,
        speed=args.speed,
    )