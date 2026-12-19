#!/usr/bin/env bash
set -euo pipefail

SEED=0
PORT=8000
for arg in "$@"; do
  case "$arg" in
    --seed) SEED=1 ;;
    --port=*) PORT="${arg#*=}" ;;
  esac
done

echo "[*] Project 07: Red Analytics — Starting Demo Environment (Synthetic Mode)"

if [ ! -f "frontend/dist/index.html" ]; then
  echo "[*] Building frontend..."
  (cd frontend && npm install && npm run build)
fi

export P7_SYNTHETIC_MODE=true
export P7_STORAGE_BACKEND=sqlite

if [ "$SEED" -eq 1 ]; then
  python -m uvicorn api.app:app --host 127.0.0.1 --port "$PORT" &
  SERVER_PID=$!
  sleep 3
  CID=$(curl -s -X POST "http://127.0.0.1:$PORT/api/v1/campaigns" \
    -H "Content-Type: application/json" \
    -d '{"name":"Demo Campaign","description":"Seeded via run_demo.sh"}' | python -c "import sys,json; print(json.load(sys.stdin)['campaign_id'])")
  curl -s -X POST "http://127.0.0.1:$PORT/api/v1/c2/runs/clean/execute?campaign_id=$CID&run_id=run-01&seed=42" >/dev/null
  curl -s -X POST "http://127.0.0.1:$PORT/api/v1/c2/runs/hostile/execute?campaign_id=$CID&run_id=run-02&seed=42" >/dev/null
  echo "[+] Seeded campaign '$CID' with run-01 and run-02. Open http://127.0.0.1:$PORT"
  wait "$SERVER_PID"
else
  echo "[+] Open http://127.0.0.1:$PORT"
  exec python -m uvicorn api.app:app --host 127.0.0.1 --port "$PORT"
fi
