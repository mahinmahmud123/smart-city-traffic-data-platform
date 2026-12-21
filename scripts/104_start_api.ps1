# X03: Start the independent read-only SCTP REST API on 127.0.0.1:8000.
param(
    [int]$Port = 8000,
    [switch]$CheckOnly
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Project Python not found: $python" }
foreach ($pkg in @("fastapi", "uvicorn", "pydantic", "qdrant_client", "fastembed", "networkx")) {
    & $python -c "import $pkg" 2>$null
    if ($LASTEXITCODE -ne 0) { throw "Python package '$pkg' is not installed in .venv; run pip install -r requirements-extensions.txt" }
}

$manifest = Join-Path $ProjectRoot "outputs\extensions\discovery\index_manifest.json"
$graphSummary = Join-Path $ProjectRoot "outputs\extensions\graph\graph_summary.json"
if (-not (Test-Path $manifest)) { throw "Discovery index manifest missing. Run scripts\102_build_discovery_index.ps1 first." }
if (-not (Test-Path $graphSummary)) { throw "Graph outputs missing. Run scripts\101_build_mobility_graph.ps1 first." }
if ($CheckOnly) {
    Write-Step "REST API preflight passed (graph outputs and discovery manifest present)"
    return
}

$url = "http://127.0.0.1:$Port"
Write-Step "Starting SCTP REST API at $url"
Write-Note "Read-only GET API. Docs: $url/docs ; OpenAPI: $url/openapi.json. Press Ctrl+C to stop."
Push-Location $ProjectRoot
try {
    & $python -m uvicorn "src.api.main:app" --host "127.0.0.1" --port $Port --log-level info
} finally {
    Pop-Location
}
