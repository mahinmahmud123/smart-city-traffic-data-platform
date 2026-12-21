# Start the Spark standalone cluster, then run the T03 batch pipeline on HDFS.
#
# -Mode t03 (default) keeps every derived table under /gold/t03_analytics and
# publishes no T07 product. -Mode full restores the original product paths and
# also copies quality artefacts to evidence/AC05.
param(
    [ValidateSet("t03", "full")]
    [string]$Mode = "t03",
    [string]$EvidenceDir = ""
)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$evidence = if ($EvidenceDir) {
    if ([System.IO.Path]::IsPathRooted($EvidenceDir)) { $EvidenceDir } else { Join-Path $ProjectRoot $EvidenceDir }
} else {
    Join-Path $ProjectRoot "evidence\AC03"
}
New-Item -ItemType Directory -Force $evidence | Out-Null
$diskBefore = Get-FreeGB
Assert-DiskHeadroom -MinimumGB 8
$vmGB = Get-DockerVmMemoryGB
Write-Note "Docker VM memory: $vmGB GiB; free disk: $diskBefore GiB"
if ($vmGB -gt 0 -and $vmGB -lt 3.5) {
    Write-Warning "Docker VM reports only $vmGB GiB; batch may fail. Stop other workloads first."
}

Write-Step "Verifying HDFS storage is running"
$namenode = Get-ContainerName "namenode"
$null = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-test", "-d", "/raw/tlc")
if ($script:LastNativeExit -ne 0) {
    throw "HDFS storage is not ready or Bronze is missing. Run scripts/25_upload_bronze_t03.ps1 first."
}

Write-Step "Starting Spark master and one worker"
Invoke-Compose -Arguments @("up", "-d", "spark-master", "spark-worker1") -Profiles @("batch")

$reportDir = Join-Path $ProjectRoot "outputs\reports"
$sampleDir = Join-Path $ProjectRoot "outputs\samples"
New-Item -ItemType Directory -Force $reportDir, $sampleDir | Out-Null

Write-Step "Waiting for the worker to register"
$deadline = (Get-Date).AddSeconds(180)
$registered = $false
while ((Get-Date) -lt $deadline) {
    try {
        $json = Invoke-RestMethod -Uri "http://localhost:18080/json/" -TimeoutSec 5
        if ($json.aliveworkers -ge 1) {
            $registered = $true
            Write-Note "Master reports $($json.aliveworkers) alive worker(s), $($json.cores) cores"
            $text = $json | ConvertTo-Json -Depth 6
            Write-Utf8NoBom (Join-Path $reportDir "spark_master_status.json") $text
            break
        }
    } catch {
        Write-Verbose "Master UI not ready yet"
    }
    Start-Sleep -Seconds 5
}
if (-not $registered) { throw "No Spark worker registered within 180 seconds" }

# Sample container memory during the run so the report can state a measured
# peak instead of only the configured caps.
$sampleFile = Join-Path $evidence "resource_samples.csv"
if (Test-Path $sampleFile) { Remove-Item $sampleFile -Force }
$monitor = Start-Job -ScriptBlock {
    param($Path)
    "timestamp_utc,container,mem_used_mib" | Set-Content -LiteralPath $Path -Encoding ascii
    while ($true) {
        $stamp = [DateTime]::UtcNow.ToString("o")
        $stats = & docker stats --no-stream --format "{{.Name}};{{.MemUsage}}" 2>$null
        foreach ($line in $stats) {
            $parts = $line -split ";"
            if ($parts.Count -ne 2) { continue }
            $used = $parts[1].Split("/")[0].Trim()
            $mib = 0.0
            if ($used -match "([\d.]+)\s*GiB") { $mib = [double]$Matches[1] * 1024 }
            elseif ($used -match "([\d.]+)\s*MiB") { $mib = [double]$Matches[1] }
            elseif ($used -match "([\d.]+)\s*KiB") { $mib = [double]$Matches[1] / 1024 }
            "$stamp,$($parts[0]),$([math]::Round($mib,1))" | Add-Content -LiteralPath $Path -Encoding ascii
        }
        Start-Sleep -Seconds 15
    }
} -ArgumentList $sampleFile

try {
    Write-Step "Submitting the PySpark batch pipeline (mode=$Mode, reads HDFS Bronze)"
    $job = @(
        "/opt/project/src/batch/spark_traffic_pipeline.py",
        "--app-name", "sctp-batch-t03",
        "--mode", $Mode,
        "--uci-csv", "hdfs://namenode:9000/raw/uci/Metro_Interstate_Traffic_Volume.csv",
        "--uci-manifest", "/opt/project/data/manifests/uci_metro_traffic.manifest.json",
        "--weather-csv", "hdfs://namenode:9000/raw/open_meteo/open_meteo_hourly.csv",
        "--tlc-parquet", "hdfs://namenode:9000/raw/tlc/yellow_tripdata_2024-01.parquet",
        "--tlc-business-keys", "tpep_pickup_datetime,tpep_dropoff_datetime,PULocationID,DOLocationID",
        "--silver-uri", "hdfs://namenode:9000/silver",
        "--gold-uri", "hdfs://namenode:9000/gold",
        "--report-dir", "/opt/project/outputs/reports",
        # Explicit file:// scheme: the Spark defaultFS is HDFS, so an
        # unqualified path would write local samples into HDFS by accident.
        "--sample-dir", "file:///opt/project/outputs/samples",
        "--shuffle-partitions", "8",
        "--timezone", "UTC"
    )
    Invoke-SparkSubmit -JobArguments $job -LogPath (Join-Path $evidence "spark_submit.log")
} finally {
    Stop-Job $monitor -ErrorAction SilentlyContinue
    Remove-Job $monitor -Force -ErrorAction SilentlyContinue
}

if ($Mode -eq "full") {
    Write-Step "Copying published product samples into outputs/products"
    $productsDir = Join-Path $ProjectRoot "outputs\products"
    New-Item -ItemType Directory -Force $productsDir | Out-Null
    Copy-Item (Join-Path $sampleDir "traffic_hourly_sample.parquet") `
        (Join-Path $productsDir "traffic_hourly_v1_sample.parquet") -Recurse -Force
    Copy-Item (Join-Path $sampleDir "traffic_features_sample.parquet") `
        (Join-Path $productsDir "traffic_features_v1_sample.parquet") -Recurse -Force
}

Write-Step "Capturing batch acceptance evidence"
Get-ChildItem $reportDir -File | Copy-Item -Destination $evidence -Force
$sqlDir = Join-Path $reportDir "sql"
if (Test-Path $sqlDir) { Copy-Item $sqlDir -Destination $evidence -Recurse -Force }
Copy-Item $sampleDir -Destination $evidence -Recurse -Force -ErrorAction SilentlyContinue

if ($Mode -eq "full") {
    $qualityEvidence = Join-Path $ProjectRoot "evidence\AC05"
    New-Item -ItemType Directory -Force $qualityEvidence | Out-Null
    Copy-Item (Join-Path $reportDir "quality_report.json") $qualityEvidence -Force
    Copy-Item (Join-Path $reportDir "lineage.json") $qualityEvidence -Force
}

Write-Step "Recording HDFS output layout and byte counts"
$derivedRoot = if ($Mode -eq "t03") { "/gold/t03_analytics" } else { "/gold/products" }
$hourlyPath = if ($Mode -eq "t03") { "$derivedRoot/traffic_hourly" } else { "$derivedRoot/traffic_hourly_v1" }
$featuresPath = if ($Mode -eq "t03") { "$derivedRoot/traffic_features" } else { "$derivedRoot/traffic_features_v1" }
$tlcDailyPath = if ($Mode -eq "t03") { "$derivedRoot/tlc_daily_zone" } else { "$derivedRoot/tlc_daily_zone_v1" }
$listing = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-ls", "-h", "-R", "/silver", $derivedRoot)
if ($script:LastNativeExit -ne 0) { throw "HDFS output listing failed: $listing" }
Write-Utf8NoBom (Join-Path $evidence "hdfs_output_listing.txt") $listing

$sizes = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-du", "-s", "-h",
    "/silver/uci_traffic_clean", "/silver/weather_hourly_clean", "/silver/tlc_trips_clean",
    $hourlyPath, $featuresPath, $tlcDailyPath)
if ($script:LastNativeExit -ne 0) { throw "HDFS output size listing failed: $sizes" }
Write-Utf8NoBom (Join-Path $evidence "hdfs_output_sizes.txt") $sizes

$fsckLines = @()
foreach ($fsckPath in @("/silver", $derivedRoot)) {
    $fsckLines += "===== hdfs fsck $fsckPath -files -blocks ====="
    $fsckOut = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "fsck", $fsckPath, "-files", "-blocks")
    if ($script:LastNativeExit -ne 0) { throw "HDFS fsck failed for ${fsckPath}: $fsckOut" }
    $fsckLines += ($fsckOut -split "`r?`n")
    $fsckLines += ""
}
Write-Utf8NoBom (Join-Path $evidence "hdfs_output_fsck.txt") ($fsckLines -join "`n")

$summary = Get-Content (Join-Path $reportDir "spark_batch_summary.json") -Raw | ConvertFrom-Json
Write-Host ""
Write-Host "UCI input: $($summary.uci.input_rows)  accepted: $($summary.uci.accepted_rows)  quarantined: $($summary.uci.quarantined_rows)"
Write-Host "TLC input: $($summary.tlc.input_rows)  distinct: $($summary.tlc.distinct_business_records)  threshold met: $($summary.tlc.distinct_target_reached)"
Write-Host "Weather rows: $($summary.weather.rows)"
Write-Host "Hourly rows: $($summary.uci.hourly_rows)  feature rows: $($summary.uci.feature_rows)"
Write-Host "Elapsed seconds: $($summary.elapsed_seconds)"

$diskAfter = Get-FreeGB
$run = [ordered]@{
    generated_at_utc = [DateTime]::UtcNow.ToString("o")
    command          = "scripts/30_run_batch.ps1 -Mode $Mode"
    mode             = $Mode
    spark_version    = $summary.spark_version
    spark_master     = $summary.spark_master
    app_id           = $summary.app_id
    elapsed_seconds  = $summary.elapsed_seconds
    disk_before_gib  = $diskBefore
    disk_after_gib   = $diskAfter
    derived_root     = $derivedRoot
    reconciliation   = $summary.reconciliation
}
Write-Utf8NoBom (Join-Path $evidence "batch_run_summary.json") ($run | ConvertTo-Json -Depth 6)
Write-Note "Batch summaries copied to evidence/AC03"
