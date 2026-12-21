# Build evidence/AC04/streaming_summary.json from real producer, Kafka, Flink,
# materialization, checkpoint, and recovery artifacts.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$evidence = Join-Path $ProjectRoot "evidence\AC04"
New-Item -ItemType Directory -Force $evidence | Out-Null

Write-Step "Building machine-readable AC04 streaming summary"
Push-Location $ProjectRoot
try {
    Invoke-Host -FilePath $python -Arguments @(
        "-m", "src.streaming.build_streaming_summary",
        "--output", (Join-Path $evidence "streaming_summary.json")
    )
} finally {
    Pop-Location
}
Write-ResourceSample -Label "after_summary"
Write-Note "Summary written to evidence/AC04/streaming_summary.json"
