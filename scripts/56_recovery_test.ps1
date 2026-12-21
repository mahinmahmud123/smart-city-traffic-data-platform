# Controlled streaming recovery test for T04/AC04:
# checkpoint proof -> savepoint -> cancel -> Kafka outage -> restart ->
# backfill while Flink is down -> snapshot offsets -> resume from savepoint ->
# post-recovery window output read-back -> re-sent event id duplicate routing.
param(
    [string]$EvidenceDir = "",
    [int]$BackfillEvents = 1000
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not $EvidenceDir) { $EvidenceDir = Join-Path $ProjectRoot "evidence\AC04\recovery" }
$evidence = $EvidenceDir
New-Item -ItemType Directory -Force $evidence | Out-Null
$logDir = Join-Path $ProjectRoot "outputs\logs\streaming\recovery"
New-Item -ItemType Directory -Force $logDir | Out-Null
$workdir = Join-Path $ProjectRoot "outputs\streaming\silver_uci_export"
$jm = Get-ContainerName "flink-jobmanager"
$kafka = Get-ContainerName "kafka"
$env:PYTHONPATH = $ProjectRoot
$startedAt = (Get-Date).ToUniversalTime().ToString("o")

function Save-Evidence {
    param([string]$Name, [string]$Text)
    $full = Join-Path $evidence $Name
    Write-Utf8NoBom $full $Text
    Write-Host $Text
}

Write-Step "Recording job, checkpoint, and savepoint evidence directory: $evidence"
$jobOutput = Invoke-CapturedNative "docker" @("exec", $jm, "/opt/flink/bin/flink", "list", "-r")
Save-Evidence "01_job_before_savepoint.txt" $jobOutput
$match = [regex]::Match($jobOutput, "([0-9a-f]{32})")
if (-not $match.Success) { throw "No running Flink job id was found; run scripts/50_start_streaming.ps1 first" }
$jobId = $match.Groups[1].Value
Write-Note "Job id before recovery: $jobId"

Write-Step "Proving checkpoint creation in persistent storage before savepoint"
$ckptDeadline = (Get-Date).AddSeconds(90)
$ckptJson = $null
$completedCheckpoints = 0
while ((Get-Date) -lt $ckptDeadline) {
    try {
        $ckpt = Invoke-RestMethod -Uri "http://localhost:18083/jobs/$jobId/checkpoints" -TimeoutSec 10
        $ckptJson = $ckpt | ConvertTo-Json -Depth 12
        $completedCheckpoints = [int]$ckpt.counts.completed
        if ($completedCheckpoints -ge 1) { break }
    } catch {
        Write-Verbose "Checkpoint REST not ready yet"
    }
    Start-Sleep -Seconds 5
}
if (-not $ckptJson) { throw "Could not read checkpoint status for job $jobId" }
Save-Evidence "checkpoint_status.json" $ckptJson
if ($completedCheckpoints -lt 1) { throw "No completed checkpoint observed for job $jobId" }
Write-Note "Completed checkpoints before recovery: $completedCheckpoints"

$checkpointFiles = Invoke-CapturedNative "docker" @(
    "exec", $jm, "bash", "-lc", "find /opt/flink/checkpoints -maxdepth 4 -type f | sort | head -60 && echo '--- dirs ---' && find /opt/flink/checkpoints -maxdepth 3 -type d | sort | head -40"
)
Save-Evidence "checkpoint_files_before_savepoint.txt" $checkpointFiles
$volumeMatch = (Invoke-CapturedNative "docker" @("volume", "ls", "--format", "{{.Name}}")) -split "`r?`n" |
    Where-Object { $_ -match "flink_checkpoints" } | Select-Object -First 1
$volumeName = if ($volumeMatch) { $volumeMatch.Trim() } else { "" }
if ($volumeName) {
    $volumeJson = Invoke-CapturedNative "docker" @("volume", "inspect", $volumeName)
    Save-Evidence "checkpoint_volume.json" $volumeJson
} else {
    Save-Evidence "checkpoint_volume.json" '{"error":"no named flink_checkpoints volume found"}'
}
Write-ResourceSample -Label "before_savepoint"

Write-Step "Triggering a savepoint"
$savepointDir = "file:///opt/flink/savepoints"
$savepointOutput = Invoke-CapturedNative "docker" @(
    "exec", $jm, "/opt/flink/bin/flink", "savepoint", $jobId, $savepointDir
)
Save-Evidence "02_savepoint.txt" $savepointOutput
$pathMatch = [regex]::Match($savepointOutput, "Savepoint completed[^\r\n]*?(file:\S+)")
if (-not $pathMatch.Success) { throw "Savepoint did not complete: $savepointOutput" }
$savepointPath = $pathMatch.Groups[1].Value.TrimEnd('.')
Write-Note "Savepoint: $savepointPath"

Write-Step "Cancelling the job (savepoint retained on named volume)"
$cancelOutput = Invoke-CapturedNative "docker" @("exec", $jm, "/opt/flink/bin/flink", "cancel", $jobId)
Save-Evidence "03_cancel.txt" $cancelOutput
Start-Sleep -Seconds 5
$afterCancel = Invoke-CapturedNative "docker" @("exec", $jm, "/opt/flink/bin/flink", "list", "-r")
Save-Evidence "03b_job_list_after_cancel.txt" $afterCancel
if ($afterCancel -match [regex]::Escape($jobId)) { throw "Job $jobId is still listed after cancel" }

Write-Step "Testing Kafka interruption and producer error handling"
docker stop $kafka | Out-Null
Start-Sleep -Seconds 3
Push-Location $ProjectRoot
try {
    $failure = Invoke-CapturedNative $python @(
        "-m", "src.streaming.replay_producer",
        "--silver-hdfs", "/silver/uci_traffic_clean",
        "--workdir", $workdir,
        "--bootstrap", "localhost:29092",
        "--limit", "100", "--start-offset", "13000",
        "--allow-small", "--skip-tests",
        "--summary", (Join-Path $logDir "outage_attempt_summary.json"),
        "--log-file", (Join-Path $logDir "outage_producer.log")
    )
    $producerExit = $script:LastNativeExit
} finally {
    Pop-Location
}
if ($producerExit -eq 0) {
    Save-Evidence "04_kafka_outage.txt" "UNEXPECTED: producer succeeded while Kafka was stopped"
    throw "Producer unexpectedly succeeded while Kafka was stopped"
}
$outageText = @(
    "Expected producer failure while Kafka is stopped.",
    "exit_code=$producerExit",
    "",
    $failure
) -join "`n"
Save-Evidence "04_kafka_outage.txt" $outageText
if (Test-Path (Join-Path $logDir "outage_producer.log")) {
    Copy-Item (Join-Path $logDir "outage_producer.log") (Join-Path $evidence "outage_producer.log") -Force
}

Write-Step "Restarting Kafka"
docker start $kafka | Out-Null
$deadline = (Get-Date).AddSeconds(180)
$kafkaReady = $false
while ((Get-Date) -lt $deadline) {
    Invoke-CapturedNative "docker" @(
        "exec", $kafka, "/opt/kafka/bin/kafka-topics.sh",
        "--bootstrap-server", "localhost:9092", "--list"
    ) | Out-Null
    if ($script:LastNativeExit -eq 0) { $kafkaReady = $true; break }
    Start-Sleep -Seconds 5
}
if (-not $kafkaReady) { throw "Kafka did not become ready within 180 seconds after restart" }
Start-Sleep -Seconds 5

Write-Step "Snapshotting pre-resume Kafka end offsets (Flink is still down)"
Push-Location $ProjectRoot
try {
    $snapshotOutput = Invoke-CapturedNative $python @(
        "-m", "src.streaming.verify_recovery", "snapshot",
        "--bootstrap", "localhost:29092",
        "--topics", "traffic.window.metrics,traffic.events.duplicate",
        "--output", (Join-Path $evidence "pre_resume_offsets.json")
    )
    if ($script:LastNativeExit -ne 0) { throw "Offset snapshot failed: $snapshotOutput" }
} finally {
    Pop-Location
}
$preOffsets = Get-Content (Join-Path $evidence "pre_resume_offsets.json") -Raw | ConvertFrom-Json
$preMetricsTotal = [int64]$preOffsets.topics.'traffic.window.metrics'.total_end_offset
$preDuplicateTotal = [int64]$preOffsets.topics.'traffic.events.duplicate'.total_end_offset
Write-Note "Pre-resume metrics end offset=$preMetricsTotal, duplicate end offset=$preDuplicateTotal"

Write-Step "Producing $BackfillEvents new genuine Silver events while Flink is down"
$backfillSummary = Join-Path $evidence "backfill_summary.json"
Push-Location $ProjectRoot
try {
    $backfillOutput = Invoke-CapturedNative $python @(
        "-m", "src.streaming.replay_producer",
        "--silver-hdfs", "/silver/uci_traffic_clean",
        "--workdir", $workdir,
        "--bootstrap", "localhost:29092",
        "--limit", "$BackfillEvents", "--start-offset", "12000",
        "--rate", "1000", "--allow-small", "--skip-tests",
        "--summary", $backfillSummary,
        "--log-file", (Join-Path $logDir "backfill_producer.log")
    )
    $backfillExit = $script:LastNativeExit
} finally {
    Pop-Location
}
if ($backfillExit -ne 0) { throw "Backfill producer failed (exit $backfillExit): $backfillOutput" }
Save-Evidence "backfill_while_down.txt" $backfillOutput
Copy-Item (Join-Path $logDir "backfill_producer.log") (Join-Path $evidence "backfill_producer.log") -Force
Write-ResourceSample -Label "after_backfill_while_down"

Write-Step "Resuming from the savepoint"
$resumeOutput = Invoke-CapturedNative "docker" @(
    "exec", $jm, "/opt/flink/bin/flink", "run", "-d", "-s", $savepointPath,
    "--python", "/opt/project/src/streaming/flink_traffic_windows.py"
)
Save-Evidence "06_resume_from_savepoint.txt" $resumeOutput
if ($script:LastNativeExit -ne 0) { throw "Resume from savepoint failed: $resumeOutput" }
Start-Sleep -Seconds 8
$after = Invoke-CapturedNative "docker" @("exec", $jm, "/opt/flink/bin/flink", "list", "-r")
Save-Evidence "07_job_after_resume.txt" $after
$newJobMatch = [regex]::Match($after, "([0-9a-f]{32})")
if (-not $newJobMatch.Success) { throw "No running job after resume: $after" }
$newJobId = $newJobMatch.Groups[1].Value
Write-Note "Resumed job id: $newJobId"

Write-Step "Waiting for resumed job to process the backlog and emit new window metrics"
$deadline = (Get-Date).AddSeconds(180)
$metricsGrew = $false
while ((Get-Date) -lt $deadline) {
    Push-Location $ProjectRoot
    try {
        $probe = Join-Path $logDir "post_resume_probe.json"
        $probeOutput = Invoke-CapturedNative $python @(
            "-m", "src.streaming.verify_recovery", "snapshot",
            "--bootstrap", "localhost:29092",
            "--topics", "traffic.window.metrics",
            "--output", $probe
        )
        if ($script:LastNativeExit -eq 0) {
            $probeDoc = Get-Content $probe -Raw | ConvertFrom-Json
            $currentTotal = [int64]$probeDoc.topics.'traffic.window.metrics'.total_end_offset
            if ($currentTotal -gt $preMetricsTotal) {
                $metricsGrew = $true
                Write-Note "Metrics topic grew from $preMetricsTotal to $currentTotal after resume"
                break
            }
        }
    } finally {
        Pop-Location
    }
    Start-Sleep -Seconds 5
}
if (-not $metricsGrew) { throw "No new window metrics appeared after savepoint resume within 180 seconds" }
Start-Sleep -Seconds 10
Write-ResourceSample -Label "after_resume"

Write-Step "Re-sending an event id processed before the savepoint (genuine event at Silver offset 0)"
$duplicateSummary = Join-Path $evidence "duplicate_resend_summary.json"
Push-Location $ProjectRoot
try {
    $duplicateOutput = Invoke-CapturedNative $python @(
        "-m", "src.streaming.replay_producer",
        "--silver-hdfs", "/silver/uci_traffic_clean",
        "--workdir", $workdir,
        "--bootstrap", "localhost:29092",
        "--limit", "1", "--start-offset", "0",
        "--allow-small", "--skip-tests",
        "--summary", $duplicateSummary,
        "--log-file", (Join-Path $logDir "duplicate_resend.log")
    )
    $duplicateExit = $script:LastNativeExit
} finally {
    Pop-Location
}
if ($duplicateExit -ne 0) { throw "Duplicate re-send producer failed (exit $duplicateExit): $duplicateOutput" }
Save-Evidence "09_duplicate_resend.txt" $duplicateOutput
Copy-Item (Join-Path $logDir "duplicate_resend.log") (Join-Path $evidence "duplicate_resend.log") -Force

Write-Step "Waiting for the re-sent event id to route to the duplicate topic"
$dupDeadline = (Get-Date).AddSeconds(120)
$dupGrew = $false
while ((Get-Date) -lt $dupDeadline) {
    Push-Location $ProjectRoot
    try {
        $dupProbe = Join-Path $logDir "duplicate_probe.json"
        $dupProbeOutput = Invoke-CapturedNative $python @(
            "-m", "src.streaming.verify_recovery", "snapshot",
            "--bootstrap", "localhost:29092",
            "--topics", "traffic.events.duplicate",
            "--output", $dupProbe
        )
        if ($script:LastNativeExit -eq 0) {
            $dupDoc = Get-Content $dupProbe -Raw | ConvertFrom-Json
            $currentDup = [int64]$dupDoc.topics.'traffic.events.duplicate'.total_end_offset
            if ($currentDup -gt $preDuplicateTotal) {
                $dupGrew = $true
                Write-Note "Duplicate topic grew from $preDuplicateTotal to $currentDup"
                break
            }
        }
    } finally {
        Pop-Location
    }
    Start-Sleep -Seconds 5
}
if (-not $dupGrew) { throw "Re-sent event was not routed to the duplicate topic within 120 seconds" }

Write-Step "Verifying post-recovery window output and duplicate routing from Kafka"
Push-Location $ProjectRoot
try {
    $verifyOutput = Invoke-CapturedNative $python @(
        "-m", "src.streaming.verify_recovery", "verify",
        "--bootstrap", "localhost:29092",
        "--pre-offsets", (Join-Path $evidence "pre_resume_offsets.json"),
        "--backfill-summary", $backfillSummary,
        "--duplicate-summary", $duplicateSummary,
        "--output", (Join-Path $evidence "recovery_verification.json")
    )
    $verifyExit = $script:LastNativeExit
} finally {
    Pop-Location
}
Save-Evidence "recovery_verification.txt" $verifyOutput
if ($verifyExit -ne 0) { throw "Post-recovery verification failed: $verifyOutput" }

Write-Step "Reading the duplicate side topic back"
$dupTopic = Invoke-CapturedNative "docker" @(
    "exec", $kafka, "/opt/kafka/bin/kafka-console-consumer.sh",
    "--bootstrap-server", "localhost:9092",
    "--topic", "traffic.events.duplicate",
    "--from-beginning", "--max-messages", "10", "--timeout-ms", "15000"
)
Save-Evidence "duplicate_topic_readback.txt" $dupTopic

$finishedAt = (Get-Date).ToUniversalTime().ToString("o")
$context = [ordered]@{
    started_at_utc = $startedAt
    finished_at_utc = $finishedAt
    job_id_before_savepoint = $jobId
    job_id_after_resume = $newJobId
    completed_checkpoints_before_savepoint = $completedCheckpoints
    savepoint_path = $savepointPath
    checkpoint_volume = $volumeName
    kafka_outage_producer_exit_code = $producerExit
    backfill_events = $BackfillEvents
    backfill_source_offsets = @(12000, (12000 + $BackfillEvents))
    pre_resume_metrics_end_offset = $preMetricsTotal
    pre_resume_duplicate_end_offset = $preDuplicateTotal
    duplicate_resend_source_offset = 0
    recovery_verification_passed = $true
    evidence_dir = $evidence
}
Save-Evidence "recovery_context.json" ($context | ConvertTo-Json -Depth 8)

Write-Step "Mirroring recovery evidence to the legacy scripts/56 path evidence/AC08/recovery"
$legacy = Join-Path $ProjectRoot "evidence\AC08\recovery"
New-Item -ItemType Directory -Force $legacy | Out-Null
Copy-Item (Join-Path $evidence "*") $legacy -Recurse -Force
Write-ResourceSample -Label "after_recovery_test"
Write-Note "Recovery evidence written under evidence/AC04/recovery (mirrored to evidence/AC08/recovery)"
