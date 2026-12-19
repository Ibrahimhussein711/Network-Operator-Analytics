param(
    [switch]$Seed,
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
Write-Host "[*] Project 07: Red Analytics — Starting Demo Environment (Synthetic Mode)" -ForegroundColor Cyan

if (-not (Test-Path "frontend/dist/index.html")) {
    Write-Host "[*] Building frontend..." -ForegroundColor Yellow
    Push-Location frontend
    npm install
    npm run build
    Pop-Location
}

$env:P7_SYNTHETIC_MODE = "true"
$env:P7_STORAGE_BACKEND = "sqlite"

if ($Seed) {
    Write-Host "[*] Starting server in background to seed run-01 (clean) and run-02 (hostile)..." -ForegroundColor Yellow
    $proc = Start-Process -FilePath "python" -ArgumentList "-m", "uvicorn", "api.app:app", "--host", "127.0.0.1", "--port", "$Port" -PassThru
    Start-Sleep -Seconds 3
    $camp = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/v1/campaigns" -Method Post -ContentType "application/json" -Body '{"name":"Demo Campaign","description":"Seeded via run_demo.ps1"}'
    $cid = $camp.campaign_id
    Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/v1/c2/runs/clean/execute?campaign_id=$cid&run_id=run-01&seed=42" -Method Post | Out-Null
    Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/v1/c2/runs/hostile/execute?campaign_id=$cid&run_id=run-02&seed=42" -Method Post | Out-Null
    Write-Host "[+] Seeded campaign '$cid' with run-01 and run-02. Open http://127.0.0.1:$Port" -ForegroundColor Green
    Wait-Process -Id $proc.Id
} else {
    Write-Host "[+] Open http://127.0.0.1:$Port" -ForegroundColor Green
    python -m uvicorn api.app:app --host 127.0.0.1 --port $Port
}
