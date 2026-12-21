# Launch the SCTP Streamlit dashboard on the host (127.0.0.1 only, no extra Docker memory).
param(
    [int]$Port = 8501,
    [switch]$PreflightOnly
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$pythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $pythonExe)) { throw "Project Python not found: $pythonExe" }
& $pythonExe -c "import streamlit" 2>$null
if ($LASTEXITCODE -ne 0) { throw "Streamlit is not installed in .venv; run pip install -r requirements.txt" }

$evidence = Join-Path $ProjectRoot "evidence\AC09"
New-Item -ItemType Directory -Force $evidence | Out-Null

Write-Step "Running dashboard data preflight (artifacts and contracts)"
Push-Location $ProjectRoot
try {
    & $pythonExe -m src.visualisation.data.preflight_cli --preflight
    if ($LASTEXITCODE -ne 0) { throw "Dashboard data preflight failed; see missing artifacts above." }
    if ($PreflightOnly) { return }

    $url = "http://127.0.0.1:$Port"
    Write-Step "Starting SCTP dashboard at $url"
    Write-Note "Read-only local dashboard. Press Ctrl+C to stop. No cluster service is started."
    & $pythonExe -m streamlit run "src/visualisation/dashboard.py" `
        "--server.address=127.0.0.1" `
        "--server.port=$Port" `
        "--server.headless=true" `
        "--browser.gatherUsageStats=false"
} finally {
    Pop-Location
}
