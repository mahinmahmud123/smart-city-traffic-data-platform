# Start Kafka + Flink (streaming profile), create topics, and submit the PyFlink job.
# Reuses the already built sctp/flink:1.20.5 image; rebuilds only when it is absent.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

Assert-DiskHeadroom -MinimumGB 8
$evidence = Join-Path $ProjectRoot "evidence\AC04"
New-Item -ItemType Directory -Force $evidence | Out-Null

Write-Step "Checking the PyFlink image (Flink 1.20.5 + Kafka connector 3.4.0-1.20)"
$imageId = Invoke-CapturedNative "docker" @("image", "inspect", "sctp/flink:1.20.5", "--format", "{{.Id}}")
if ($script:LastNativeExit -ne 0 -or -not $imageId.Trim()) {
    Write-Step "Image missing; building the PyFlink image"
    Invoke-Compose -Arguments @("build", "flink-jobmanager") -Profiles @("streaming")
} else {
    Write-Note "Reusing existing image sctp/flink:1.20.5 ($($imageId.Trim().Substring(0,12)))"
}

Write-Step "Starting Kafka and the Flink cluster (no rebuild)"
Invoke-Compose -Arguments @(
    "up", "-d", "--no-build", "kafka", "flink-jobmanager", "flink-taskmanager"
) -Profiles @("streaming")
Write-ResourceSample -Label "after_compose_up"

Write-Step "Waiting for Kafka"
$deadline = (Get-Date).AddSeconds(180)
$ready = $false
while ((Get-Date) -lt $deadline) {
    Invoke-CapturedNative "docker" @(
        "exec", (Get-ContainerName "kafka"),
        "/opt/kafka/bin/kafka-topics.sh", "--bootstrap-server", "localhost:9092", "--list"
    ) | Out-Null
    if ($script:LastNativeExit -eq 0) { $ready = $true; break }
    Start-Sleep -Seconds 6
}
if (-not $ready) { throw "Kafka did not become ready within 180 seconds" }

Write-Step "Creating the assessed topics"
$topics = @(
    "traffic.events",
    "traffic.window.metrics",
    "traffic.events.invalid",
    "traffic.events.late",
    "traffic.events.duplicate"
)
foreach ($topic in $topics) {
    $created = Invoke-CapturedNative "docker" @(
        "exec", (Get-ContainerName "kafka"), "/opt/kafka/bin/kafka-topics.sh",
        "--bootstrap-server", "localhost:9092", "--create", "--if-not-exists",
        "--topic", $topic, "--partitions", "3", "--replication-factor", "1",
        "--config", "retention.ms=-1"
    )
    if ($script:LastNativeExit -ne 0) { throw "Could not create topic ${topic}: $created" }
    # Flink's Kafka sink stamps output records with historical event time, so
    # time-based log retention must be disabled or Kafka would delete genuine
    # window rows. Re-apply the setting idempotently to existing topics too.
    $altered = Invoke-CapturedNative "docker" @(
        "exec", (Get-ContainerName "kafka"), "/opt/kafka/bin/kafka-configs.sh",
        "--bootstrap-server", "localhost:9092", "--alter",
        "--entity-type", "topics", "--entity-name", $topic,
        "--add-config", "retention.ms=-1"
    )
    if ($script:LastNativeExit -ne 0) { throw "Could not set retention on ${topic}: $altered" }
}
$describe = Invoke-CapturedNative "docker" @(
    "exec", (Get-ContainerName "kafka"), "/opt/kafka/bin/kafka-topics.sh",
    "--bootstrap-server", "localhost:9092", "--describe"
)
$describe | Set-Content (Join-Path $evidence "kafka_topics.txt") -Encoding utf8
$describe | Write-Host
$topicConfigs = @()
foreach ($topic in $topics) {
    $topicConfigs += "== $topic =="
    $topicConfigs += Invoke-CapturedNative "docker" @(
        "exec", (Get-ContainerName "kafka"), "/opt/kafka/bin/kafka-configs.sh",
        "--bootstrap-server", "localhost:9092", "--describe",
        "--entity-type", "topics", "--entity-name", $topic
    )
}
$topicConfigs | Set-Content (Join-Path $evidence "kafka_topic_configs.txt") -Encoding utf8

Write-Step "Waiting for the Flink TaskManager"
$deadline = (Get-Date).AddSeconds(240)
$flinkReady = $false
while ((Get-Date) -lt $deadline) {
    try {
        $overview = Invoke-RestMethod -Uri "http://localhost:18083/overview" -TimeoutSec 5
        if ($overview.taskmanagers -ge 1) {
            $flinkReady = $true
            Write-Note "Flink TaskManagers: $($overview.taskmanagers), slots: $($overview.'slots-total')"
            Write-Utf8NoBom (Join-Path $evidence "flink_cluster_overview.json") ($overview | ConvertTo-Json -Depth 6)
            break
        }
    } catch {
        Write-Verbose "Flink REST not ready yet"
    }
    Start-Sleep -Seconds 6
}
if (-not $flinkReady) { throw "Flink TaskManager did not register within 240 seconds" }

Write-Step "Submitting the PyFlink event-time job (detached)"
$submitOutput = Invoke-CapturedNative "docker" @(
    "exec", (Get-ContainerName "flink-jobmanager"),
    "/opt/flink/bin/flink", "run", "-d",
    "--python", "/opt/project/src/streaming/flink_traffic_windows.py"
)
$submitOutput | Set-Content (Join-Path $evidence "flink_submit.txt") -Encoding utf8
$submitOutput | Write-Host
if ($script:LastNativeExit -ne 0) { throw "Flink job submission failed: $submitOutput" }
$submitMatch = [regex]::Match($submitOutput, "Job has been submitted with JobID ([0-9a-f]{32})")
if ($submitMatch.Success) {
    Write-Utf8NoBom (Join-Path $evidence "flink_job_id.txt") $submitMatch.Groups[1].Value
    Write-Note "Submitted job id: $($submitMatch.Groups[1].Value)"
} else {
    Write-Note "Could not parse job id from submission output; will read flink list -r"
}

Start-Sleep -Seconds 10
$jobs = Invoke-CapturedNative "docker" @("exec", (Get-ContainerName "flink-jobmanager"), "/opt/flink/bin/flink", "list", "-r")
$jobs | Set-Content (Join-Path $evidence "flink_job_list.txt") -Encoding utf8
$jobs | Write-Host
if ($script:LastNativeExit -ne 0) { throw "Could not list Flink jobs: $jobs" }
if (-not [regex]::IsMatch($jobs, "[0-9a-f]{32}")) { throw "No running Flink job found after submission: $jobs" }
Write-ResourceSample -Label "after_job_submit"
Write-Note "Streaming stack ready. Replay events with scripts/55_replay_streaming.ps1"
