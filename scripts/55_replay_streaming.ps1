# Replay genuine historical UCI Silver events from HDFS plus labelled test cases.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

Assert-DiskHeadroom -MinimumGB 8
$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$streamingDir = Join-Path $ProjectRoot "outputs\streaming"
$logDir = Join-Path $ProjectRoot "outputs\logs\streaming"
$evidence = Join-Path $ProjectRoot "evidence\AC04"
New-Item -ItemType Directory -Force $streamingDir, $logDir, $evidence | Out-Null
$summary = Join-Path $streamingDir "replay_summary.json"
$logFile = Join-Path $logDir "replay_producer.log"

Write-Step "Producing 12,000 genuine HDFS Silver events + 8 labelled test records to Kafka"
Push-Location $ProjectRoot
try {
    Invoke-Host -FilePath $python -Arguments @(
        "-m", "src.streaming.replay_producer",
        "--silver-hdfs", "/silver/uci_traffic_clean",
        "--workdir", (Join-Path $streamingDir "silver_uci_export"),
        "--bootstrap", "localhost:29092",
        "--topic", "traffic.events",
        "--limit", "12000",
        "--start-offset", "0",
        "--rate", "1000",
        "--summary", $summary,
        "--log-file", $logFile
    )
} finally {
    Pop-Location
}
Write-ResourceSample -Label "after_replay_produce"

Write-Step "Waiting for Flink to drain the replay"
Start-Sleep -Seconds 45

$jm = Get-ContainerName "flink-jobmanager"
$topics = @(
    "traffic.events",
    "traffic.window.metrics",
    "traffic.events.invalid",
    "traffic.events.late",
    "traffic.events.duplicate"
)
# Use the host Kafka client for offset read-back instead of spawning another
# JVM inside the 640MB Kafka container (which can stall while the broker is
# under replay load).
$offsetJson = Join-Path $evidence "traffic_offsets_snapshot.json"
Push-Location $ProjectRoot
try {
    $snapshotOutput = Invoke-CapturedNative $python @(
        "-m", "src.streaming.verify_recovery", "snapshot",
        "--bootstrap", "localhost:29092",
        "--topics", ($topics -join ","),
        "--output", $offsetJson
    )
    if ($script:LastNativeExit -ne 0) { throw "Offset snapshot failed: $snapshotOutput" }
} finally {
    Pop-Location
}
$offsetLines = @()
$snap = Get-Content $offsetJson -Raw | ConvertFrom-Json
foreach ($topic in $topics) {
    $offsetLines += "== $topic =="
    $parts = $snap.topics.$topic.partitions
    foreach ($prop in $parts.PSObject.Properties) {
        $offsetLines += ("{0}:{1}:{2}" -f $topic, $prop.Name, $prop.Value)
    }
}
$offsetLines | Set-Content (Join-Path $evidence "traffic_events_offsets.txt") -Encoding utf8
$offsetLines | Write-Host

$jobs = Invoke-CapturedNative "docker" @("exec", $jm, "/opt/flink/bin/flink", "list", "-r")
$jobs | Set-Content (Join-Path $evidence "flink_job_list_after_replay.txt") -Encoding utf8
$jobs | Write-Host
if ($script:LastNativeExit -ne 0 -or -not [regex]::IsMatch($jobs, "[0-9a-f]{32}")) {
    throw "Flink job is not running after replay: $jobs"
}

if (Test-Path $summary) {
    Copy-Item $summary (Join-Path $evidence "replay_summary.json") -Force
    Write-Host ""
    Write-Host "Replay summary:"
    Get-Content $summary -Raw | Write-Host
}
if (Test-Path $logFile) {
    Copy-Item $logFile (Join-Path $evidence "replay_producer.log") -Force
}
Write-ResourceSample -Label "after_replay_drain"
Write-Note "Replay evidence copied to evidence/AC04"
