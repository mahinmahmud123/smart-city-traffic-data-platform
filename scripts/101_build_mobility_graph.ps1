# X01: Build the genuine NYC TLC zone mobility graph from read-only Silver HDFS data.
# No Spark/Kafka/Flink service is started and no HDFS data is modified.
param(
    [string]$InputExport = (Join-Path $env:TEMP "sctp_ext_tlc_silver"),
    [switch]$KeepExport,
    # Skip the live HDFS reachability check when a previously exported, genuine
    # Silver copy is already present (e.g. Docker Desktop is stopped but the
    # recorded evidence must be regenerated from the same bytes).
    [switch]$SkipHdfsCheck
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Project Python not found: $python" }
$evidence = Join-Path $ProjectRoot "evidence\extensions\X01"
New-Item -ItemType Directory -Force $evidence | Out-Null

Assert-DiskHeadroom 8.0
$os = Get-CimInstance Win32_OperatingSystem
$freeRamGiB = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
Write-Note "Host available RAM: $freeRamGiB GiB (informational; graph build is a bounded CPU/memory stage)"

$scriptCreatedExport = $false
Push-Location $ProjectRoot
try {
    $nested = Join-Path $InputExport "tlc_trips_clean"
    $hasExport = (Test-Path $nested) -or (Test-Path (Join-Path $InputExport "_SUCCESS")) -or (Test-Path (Join-Path $InputExport "pickup_date=2024-01-01"))

    if (-not $SkipHdfsCheck) {
        $namenode = Get-ContainerName "namenode"
        $exists = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-test", "-d", "/silver/tlc_trips_clean")
        if ($script:LastNativeExit -ne 0) {
            throw "HDFS /silver/tlc_trips_clean is not reachable in container '$namenode'. Start existing HDFS containers first, or use -SkipHdfsCheck with a genuine existing export."
        }
    } else {
        Write-Note "Skipping live HDFS reachability check (-SkipHdfsCheck)"
    }

    if (-not $hasExport) {
        if ($SkipHdfsCheck) {
            throw "No genuine Silver export found at $InputExport and -SkipHdfsCheck was set. Start HDFS or provide -InputExport."
        }
        Write-Step "Exporting /silver/tlc_trips_clean read-only from HDFS to temporary folder"
        if (Test-Path $InputExport) { Remove-Item -Recurse -Force $InputExport }
        $containerTmp = "/tmp/sctp_ext_tlc_silver_export"
        Invoke-CapturedNative "docker" @("exec", $namenode, "bash", "-lc", "rm -rf $containerTmp && hdfs dfs -get /silver/tlc_trips_clean $containerTmp") | Out-Null
        if ($script:LastNativeExit -ne 0) { throw "HDFS export failed" }
        docker cp "${namenode}:$containerTmp" $InputExport | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "docker cp export failed" }
        $scriptCreatedExport = $true
        Invoke-CapturedNative "docker" @("exec", $namenode, "bash", "-lc", "rm -rf $containerTmp") | Out-Null
    } else {
        Write-Note "Reusing existing temporary export: $InputExport"
    }
    $silverDir = if (Test-Path $nested) { $nested } else { $InputExport }
    if (-not (Test-Path $silverDir)) { throw "Exported Silver directory missing: $silverDir" }

    Write-Step "Building zone_mobility_graph_v1 (bounded Parquet batches, NetworkX)"
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $log = Invoke-CapturedNative $python @(
        "-m", "src.extensions.graph.builder",
        "--input", $silverDir,
        "--output", (Join-Path $ProjectRoot "outputs\extensions\graph"),
        "--batch-size", "100000"
    )
    $exitCode = $script:LastNativeExit
    $sw.Stop()
    Write-Utf8NoBom (Join-Path $evidence "graph_build.log") $log
    if ($exitCode -ne 0) { throw "Graph builder failed with exit code $exitCode; see evidence/extensions/X01/graph_build.log" }
    Write-Host $log

    Write-Step "Verifying graph outputs against summary/metadata"
    $verify = Invoke-CapturedNative $python @("-c", @"
import json
from src.extensions.graph.builder import verify_graph_outputs
r = verify_graph_outputs()
print(json.dumps({'passed': r['passed'], 'checks': r['checks'], 'node_count': r['summary']['node_count'], 'edge_count': r['summary']['edge_count'], 'represented_trips': r['summary']['represented_trips']}, indent=2))
raise SystemExit(0 if r['passed'] else 1)
"@)
    $verifyExit = $script:LastNativeExit
    Write-Utf8NoBom (Join-Path $evidence "graph_verification.json") $verify
    Write-Host $verify
    if ($verifyExit -ne 0) { throw "Graph output verification failed" }

    $sample = [ordered]@{
        timestamp_utc = (Get-Date).ToUniversalTime().ToString("o")
        host_free_ram_gib_before = $freeRamGiB
        elapsed_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)
        disk_free_gib_after = Get-FreeGB
        input_export = $silverDir
        output_dir = "outputs/extensions/graph"
    }
    Write-Utf8NoBom (Join-Path $evidence "build_resources.json") (($sample | ConvertTo-Json) + "`n")
} finally {
    if ($scriptCreatedExport -and -not $KeepExport -and (Test-Path $InputExport)) {
        # Remove only the temporary HDFS export created by this script.
        Remove-Item -Recurse -Force $InputExport -ErrorAction SilentlyContinue
    }
    Pop-Location
}
Write-Step "X01 mobility graph build complete"
