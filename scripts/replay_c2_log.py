#!/usr/bin/env python3
"""
Replay a JSON or NDJSON C2 log file into POST /api/v1/c2/ingest,
preserving relative event timing scaled by --speed.
"""

import argparse
import json
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_c2_records(path: Path) -> List[Dict[str, Any]]:
    raw_text = path.read_text(encoding="utf-8").strip()
    if not raw_text:
        return []
    try:
        parsed = json.loads(raw_text)
        if isinstance(parsed, list):
            return [r for r in parsed if isinstance(r, dict)]
        if isinstance(parsed, dict) and isinstance(parsed.get("events"), list):
            return [r for r in parsed["events"] if isinstance(r, dict)]
        if isinstance(parsed, dict):
            return [parsed]
    except json.JSONDecodeError:
        pass

    records: List[Dict[str, Any]] = []
    for line in raw_text.splitlines():
        line = line.strip()
        if not line:
            continue
        item = json.loads(line)
        if isinstance(item, dict):
            records.append(item)
    return records


def _parse_ts(val: Optional[str]) -> Optional[float]:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def replay_records(
    records: List[Dict[str, Any]],
    url: str,
    speed: float = 1.0,
    api_key: Optional[str] = None,
    is_simulated: bool = False,
    campaign_override: Optional[str] = None,
    run_override: Optional[str] = None,
) -> Dict[str, int]:
    prev_ts: Optional[float] = None
    sent = 0
    failed = 0

    for rec in records:
        ev = dict(rec)
        if campaign_override:
            ev["campaign_id"] = campaign_override
        if run_override:
            ev["run_id"] = run_override

        cur_ts = _parse_ts(ev.get("ts"))
        if prev_ts is not None and cur_ts is not None and cur_ts > prev_ts and speed > 0:
            time.sleep(min(10.0, (cur_ts - prev_ts) / speed))
        if cur_ts is not None:
            prev_ts = cur_ts

        body = json.dumps({"is_simulated": is_simulated, "events": [ev]}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["X-API-Key"] = api_key

        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if 200 <= resp.status < 300:
                    sent += 1
                else:
                    failed += 1
        except urllib.error.HTTPError as err:
            print(f"[!] HTTP {err.code} for event: {err.read().decode('utf-8', errors='replace')}")
            failed += 1
        except Exception as exc:
            print(f"[!] Error sending event: {exc}")
            failed += 1

    return {"total": len(records), "sent": sent, "failed": failed}


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay JSON/NDJSON C2 telemetry logs into Project 07.")
    parser.add_argument("file", type=Path, help="Path to JSON array, {events:[...]}, or NDJSON log file")
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/v1/c2/ingest", help="Target C2 ingest URL")
    parser.add_argument("--speed", type=float, default=1.0, help="Replay speed multiplier (0 = no sleep)")
    parser.add_argument("--api-key", default=None, help="Optional X-API-Key header")
    parser.add_argument("--simulated", action="store_true", help="Mark replayed events as simulated")
    parser.add_argument("--campaign", default=None, help="Override campaign_id")
    parser.add_argument("--run", default=None, help="Override run_id")
    args = parser.parse_args()

    records = load_c2_records(args.file)
    summary = replay_records(
        records=records,
        url=args.url,
        speed=args.speed,
        api_key=args.api_key,
        is_simulated=args.simulated,
        campaign_override=args.campaign,
        run_override=args.run,
    )
    print(f"Replay complete: {summary}")
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
