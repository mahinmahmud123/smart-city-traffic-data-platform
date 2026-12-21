# Read window metrics and side-topic evidence back from Kafka into staging Parquet,
# upload the staging Parquet to HDFS /gold/staging (never /gold/products), and
# copy the read-back evidence into evidence/AC04.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

Assert-DiskHeadroom -MinimumGB 8
$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$streamingDir = Join-Path $ProjectRoot "outputs\streaming"
$logDir = Join-Path $ProjectRoot "outputs\logs\streaming"
$evidence = Join-Path $ProjectRoot "evidence\AC04"
New-Item -ItemType Directory -Force $streamingDir, $logDir, $evidence | Out-Null

Write-Step "Waiting for final window emissions"
Start-Sleep -Seconds 15

Write-Step "Materializing streaming window metrics from Kafka and staging to HDFS"
$materializeLog = Join-Path $logDir "materialize.log"
Push-Location $ProjectRoot
try {
    $output = Invoke-CapturedNative $python @(
        "-m", "src.streaming.materialize_metrics",
        "--bootstrap", "localhost:29092",
        "--output-dir", $streamingDir,
        "--staging-hdfs", "/gold/staging/streaming/traffic_window_metrics_v1"
    )
    Write-Utf8NoBom $materializeLog $output
    if ($script:LastNativeExit -ne 0) { throw "Materialization failed (exit $($script:LastNativeExit)): $output" }
} finally {
    Pop-Location
}
$output | Write-Host

Write-Step "Copying streaming evidence to evidence/AC04"
$files = @(
    "streaming_evidence.json",
    "traffic_window_metrics_v1.parquet",
    "traffic_window_metrics_v1_sample.csv",
    "traffic_window_metrics.jsonl",
    "invalid_events.jsonl",
    "late_events.jsonl",
    "duplicate_events.jsonl"
)
foreach ($name in $files) {
    $source = Join-Path $streamingDir $name
    if (Test-Path $source) { Copy-Item $source (Join-Path $evidence $name) -Force }
}
$staging = Join-Path $streamingDir "gold_staging"
if (Test-Path $staging) {
    $stagingEvidence = Join-Path $evidence "gold_staging"
    New-Item -ItemType Directory -Force $stagingEvidence | Out-Null
    Copy-Item (Join-Path $staging "*") $stagingEvidence -Force
}
$readback = Join-Path $streamingDir "hdfs_readback"
if (Test-Path $readback) {
    $readbackEvidence = Join-Path $evidence "hdfs_staging_readback"
    New-Item -ItemType Directory -Force $readbackEvidence | Out-Null
    Copy-Item (Join-Path $readback "*") $readbackEvidence -Force
}
Copy-Item $materializeLog (Join-Path $evidence "materialize.log") -Force
Write-ResourceSample -Label "after_materialize"
Write-Note "Streaming evidence copied to evidence/AC04"
