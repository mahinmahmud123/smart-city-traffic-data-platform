# Run the controlled CSV/Parquet and partitioning experiments.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

Assert-DiskHeadroom -MinimumGB 8
$vmGB = Get-DockerVmMemoryGB
Write-Note "Docker VM memory: $vmGB GiB"

$master = Get-ContainerName "spark-master"
$running = docker ps --format "{{.Names}}" | Where-Object { $_ -eq $master }
if (-not $running) { throw "Spark master is not running. Start it with scripts/30_run_batch.ps1 or docker compose --profile batch up -d" }

$reportDir = Join-Path $ProjectRoot "outputs\benchmarks"
New-Item -ItemType Directory -Force $reportDir | Out-Null
$runId = "bench-" + (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")

Write-Step "Submitting benchmark run $runId (3 measured runs per strategy, 1 warm-up)"
$job = @(
    "/opt/project/src/batch/benchmark.py",
    "--tlc-parquet", "hdfs://namenode:9000/raw/tlc/yellow_tripdata_2024-01.parquet",
    "--bench-uri", "hdfs://namenode:9000/benchmark",
    "--report-dir", "/opt/project/outputs/benchmarks",
    "--start-date", "2024-01-01",
    "--end-date", "2024-01-04",
    "--repetitions", "3",
    "--shuffle-partitions", "8",
    "--run-id", $runId
)
Invoke-SparkSubmit -JobArguments $job

$evidence = Join-Path $ProjectRoot "evidence\AC06"
New-Item -ItemType Directory -Force $evidence | Out-Null
Get-ChildItem $reportDir -File | Copy-Item -Destination $evidence
if (Test-Path (Join-Path $reportDir "plans")) {
    Copy-Item (Join-Path $reportDir "plans") -Destination $evidence -Recurse -Force
}

$report = Get-Content (Join-Path $reportDir "benchmark_report.json") -Raw | ConvertFrom-Json
Write-Host ""
$report.statistics.PSObject.Properties | ForEach-Object {
    $stats = $_.Value
    Write-Host ("{0}: runs={1} median={2}s" -f $_.Name, ($stats.runs -join ", "), $stats.median_seconds)
}
Write-Note "Benchmark evidence copied to evidence/AC06"
