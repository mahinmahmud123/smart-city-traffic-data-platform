# X02: Build the persistent local Qdrant semantic index and evaluate retrieval.
# Requires the local FastEmbed ONNX model in data/extensions/discovery/model_cache/bge-small-en-v1.5.
# Do not run while the REST API service is holding the local Qdrant database lock.
param(
    [switch]$SkipEvaluation
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Project Python not found: $python" }
$evidence = Join-Path $ProjectRoot "evidence\extensions\X02"
New-Item -ItemType Directory -Force $evidence | Out-Null
Assert-DiskHeadroom 8.0

$modelDir = Join-Path $ProjectRoot "data\extensions\discovery\model_cache\bge-small-en-v1.5"
$modelFile = Join-Path $modelDir "model_optimized.onnx"
if (-not (Test-Path $modelFile)) {
    throw "Local BGE-small ONNX model not found at $modelFile. See docs/SEMANTIC_DISCOVERY_REPORT.md for the offline model placement instructions."
}

$apiListener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($apiListener) {
    throw "Port 8000 is listening (PID $($apiListener.OwningProcess)). Stop the REST API before rebuilding the index because local persistent Qdrant allows only one owner process."
}

Push-Location $ProjectRoot
try {
    $os = Get-CimInstance Win32_OperatingSystem
    Write-Note "Host available RAM before index build: $([math]::Round($os.FreePhysicalMemory / 1MB, 2)) GiB; free disk: $(Get-FreeGB) GiB"

    Write-Step "Building semantic index (FastEmbed ONNX CPU + local persistent Qdrant)"
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $log = Invoke-CapturedNative $python @(
        "-m", "src.extensions.discovery.index", "build",
        "--output", (Join-Path $ProjectRoot "outputs\extensions\discovery\index_manifest.json"),
        "--batch-size", "8"
    )
    $exitCode = $script:LastNativeExit
    $sw.Stop()
    Write-Utf8NoBom (Join-Path $evidence "index_build.log") $log
    if ($exitCode -ne 0) { throw "Discovery index build failed with exit code $exitCode; see evidence/extensions/X02/index_build.log" }
    Write-Host $log

    if (-not $SkipEvaluation) {
        Write-Step "Running retrieval evaluation (semantic vs keyword baseline)"
        $evalLog = Invoke-CapturedNative $python @(
            "-m", "src.extensions.discovery.evaluation",
            "--manifest", (Join-Path $ProjectRoot "outputs\extensions\discovery\index_manifest.json"),
            "--output", (Join-Path $ProjectRoot "outputs\extensions\discovery\evaluation_report.json")
        )
        $evalExit = $script:LastNativeExit
        Write-Utf8NoBom (Join-Path $evidence "evaluation.log") $evalLog
        if ($evalExit -ne 0) { throw "Discovery evaluation failed with exit code $evalExit; see evidence/extensions/X02/evaluation.log" }
        Write-Host $evalLog
    }

    # Keep evidence copies in sync with the generated artifacts.
    if (Test-Path (Join-Path $ProjectRoot "outputs\extensions\discovery\index_manifest.json")) {
        Copy-Item -Force (Join-Path $ProjectRoot "outputs\extensions\discovery\index_manifest.json") (Join-Path $evidence "index_manifest.json")
    }
    if (Test-Path (Join-Path $ProjectRoot "outputs\extensions\discovery\evaluation_report.json")) {
        Copy-Item -Force (Join-Path $ProjectRoot "outputs\extensions\discovery\evaluation_report.json") (Join-Path $evidence "evaluation_report.json")
    }

    $resources = [ordered]@{
        timestamp_utc = (Get-Date).ToUniversalTime().ToString("o")
        elapsed_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)
        host_free_ram_gib = [math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB, 2)
        disk_free_gib = Get-FreeGB
        embedding_model = "BAAI/bge-small-en-v1.5"
        db_path = "data/extensions/discovery/qdrant_local"
        manifest = "outputs/extensions/discovery/index_manifest.json"
    }
    Write-Utf8NoBom (Join-Path $evidence "index_resources.json") (($resources | ConvertTo-Json) + "`n")
} finally {
    Pop-Location
}
Write-Step "X02 semantic discovery index complete"
