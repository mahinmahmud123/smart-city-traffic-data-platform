<#
.SYNOPSIS
    SCTP teacher demonstration launcher (idempotent, resource-guarded).

.DESCRIPTION
    Starts or verifies the existing SCTP services for a university demonstration.
    It never runs the expensive Spark batch, never replays streaming events, and
    never rebuilds the Qdrant discovery index. Heavy profiles (Spark, Kafka/Flink)
    are only started when at least 1.5 GiB host RAM is available, unless
    -ForceHeavy is explicitly supplied.

    The launcher reuses the existing project scripts:
      scripts\20_start_storage.ps1
      scripts\50_start_streaming.ps1
      scripts\104_start_api.ps1
      scripts\90_run_dashboard.ps1
      scripts\99_stop_all.ps1

    All status output is written to evidence\teacher_demo\.

.PARAMETER Action
    menu       Interactive menu (default).
    docker     Start/verify Docker Desktop only.
    storage    Start/verify HDFS storage only.
    spark      Start Spark master + worker (heavy guard).
    streaming  Start Kafka + Flink + submit the existing job (heavy guard).
    app        Start/reuse the REST API and Streamlit dashboard, then run one
               bounded semantic discovery search.
    host       Start/reuse the REST API and Streamlit dashboard without running
               another discovery search.
    verify     Verify everything currently running and write an evidence file.
    open       Open the dashboard in the default browser.
    stop       Stop project containers and the project host API/dashboard.
               Named volumes are preserved.
    status     Print current status and URLs without changing anything.

.PARAMETER ForceHeavy
    Bypass the 1.5 GiB host-RAM guard for Spark/Kafka/Flink. Use only when the
    operator has confirmed enough memory is available.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts\110_start_teacher_demo.ps1

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts\110_start_teacher_demo.ps1 -Action verify
#>
param(
    [ValidateSet("menu", "docker", "storage", "spark", "streaming", "app", "host", "verify", "open", "stop", "status")]
    [string]$Action = "menu",
    [switch]$ForceHeavy
)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$DemoEvidence = Join-Path $ProjectRoot "evidence\teacher_demo"
New-Item -ItemType Directory -Force $DemoEvidence | Out-Null
$script:DemoLog = Join-Path $DemoEvidence ("teacher_demo_{0}.log" -f (Get-Date -Format "yyyyMMdd_HHmmss"))
$script:HeavyGuardGB = 1.5
$script:DemoStartedHeavy = @()
$script:DemoStartedHost = @()

function Write-DemoLog {
    param(
        [string]$Message,
        [ValidateSet("INFO", "WARN", "ERROR", "OK")]
        [string]$Level = "INFO"
    )
    $stamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $line = "[$stamp] [$Level] $Message"
    Add-Content -LiteralPath $script:DemoLog -Value $line -Encoding UTF8
    switch ($Level) {
        "WARN"  { Write-Host $line -ForegroundColor Yellow }
        "ERROR" { Write-Host $line -ForegroundColor Red }
        "OK"    { Write-Host $line -ForegroundColor Green }
        default { Write-Host $line }
    }
}

function Get-AvailableGB {
    try {
        $sample = Get-Counter "\Memory\Available MBytes" -MaxSamples 1 -ErrorAction Stop
        return [math]::Round([double]$sample.CounterSamples[0].CookedValue / 1024, 2)
    } catch {
        $os = Get-CimInstance Win32_OperatingSystem
        return [math]::Round([double]$os.FreePhysicalMemory / 1MB, 2)
    }
}

function Get-TotalRAMGB {
    $os = Get-CimInstance Win32_OperatingSystem
    return [math]::Round([double]$os.TotalVisibleMemorySize / 1MB, 2)
}

function Get-FreeDiskGB {
    return [math]::Round((Get-PSDrive C).Free / 1GB, 2)
}

function Assert-HeavyHeadroom {
    param([string]$What)
    $available = Get-AvailableGB
    if ($available -lt $script:HeavyGuardGB -and -not $ForceHeavy) {
        throw ("Refusing to start {0}: only {1} GiB host RAM is available; the project heavy-work guard requires at least {2} GiB. Close other applications or use -ForceHeavy only after confirming memory is available." -f $What, $available, $script:HeavyGuardGB)
    }
    if ($available -lt $script:HeavyGuardGB) {
        Write-DemoLog ("Starting {0} with -ForceHeavy at {1} GiB available RAM." -f $What, $available) "WARN"
    } else {
        Write-DemoLog ("Heavy-work guard passed for {0}: {1} GiB available." -f $What, $available) "OK"
    }
}

function Test-PortListening {
    param([int]$Port)
    $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
    return [bool]$listener
}

function Test-DockerEngine {
    $version = & docker info --format "{{.ServerVersion}}" 2>$null
    return ($LASTEXITCODE -eq 0 -and $version)
}

function Start-DockerEngine {
    if (Test-DockerEngine) {
        $version = (& docker info --format "{{.ServerVersion}}" 2>$null) -join ""
        Write-DemoLog "Docker engine already ready (server $version)." "OK"
        return
    }

    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\DockerDesktop\Docker Desktop.exe"),
        "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    )
    $exe = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $exe) {
        throw "Docker Desktop executable was not found. Install Docker Desktop or start it manually."
    }

    $running = Get-Process -Name "Docker Desktop" -ErrorAction SilentlyContinue
    if (-not $running) {
        Write-DemoLog "Starting Docker Desktop: $exe"
        Start-Process -FilePath $exe | Out-Null
    } else {
        Write-DemoLog "Docker Desktop process is already running; waiting for the engine."
    }

    $deadline = (Get-Date).AddSeconds(300)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 5
        if (Test-DockerEngine) {
            $version = (& docker info --format "{{.ServerVersion}}" 2>$null) -join ""
            Write-DemoLog "Docker engine ready (server $version)." "OK"
            return
        }
    }
    throw "Docker engine did not become ready within 300 seconds. Check WSL2 and Docker Desktop."
}

function Get-HdfsReport {
    if (-not (Test-DockerEngine)) { return $null }
    $name = (& docker ps --filter "name=sctp-student-namenode-1" --format "{{.Names}}" 2>$null) -join ""
    if ($name -notmatch "sctp-student-namenode-1") { return $null }
    $safe = (& docker exec sctp-student-namenode-1 hdfs dfsadmin -safemode get 2>$null) -join " "
    if ($LASTEXITCODE -ne 0) { return $null }
    $report = (& docker exec sctp-student-namenode-1 hdfs dfsadmin -report 2>$null) -join "`n"
    if ($LASTEXITCODE -ne 0) { return $null }
    $match = [regex]::Match($report, "Live datanodes \((\d+)\)")
    $live = if ($match.Success) { [int]$match.Groups[1].Value } else { 0 }
    return [ordered]@{
        container    = "sctp-student-namenode-1"
        safemode     = $safe.Trim()
        live_datanodes = $live
        report       = $report
    }
}

function Test-HdfsReady {
    $hdfs = Get-HdfsReport
    return ($null -ne $hdfs -and $hdfs.safemode -match "OFF" -and $hdfs.live_datanodes -eq 3)
}

function Start-HdfsStorage {
    if (Test-HdfsReady) {
        Write-DemoLog "HDFS is already healthy (3/3 DataNodes, safemode OFF)." "OK"
        return
    }

    $available = Get-AvailableGB
    if ($available -lt 0.75 -and -not $ForceHeavy) {
        throw ("Refusing to start HDFS: only {0} GiB host RAM is available. HDFS needs roughly 1.4 GB of container memory; close other applications first." -f $available)
    }

    Write-DemoLog "Starting HDFS storage profile (dataset upload and Spark smoke skipped)."
    $output = & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "20_start_storage.ps1") `
        -SkipDatasetUpload -SkipSparkSmoke -EvidenceDir "evidence\teacher_demo\storage" 2>&1
    $code = $LASTEXITCODE
    $output | Tee-Object -FilePath (Join-Path $DemoEvidence "storage_start.log") -Append | Out-Null
    if ($code -ne 0) {
        throw "HDFS startup failed with exit code $code. See evidence\teacher_demo\storage_start.log."
    }
    if (-not (Test-HdfsReady)) {
        throw "HDFS script completed but the cluster is not healthy (expected 3 live DataNodes, safemode OFF)."
    }
    Write-DemoLog "HDFS storage started and verified." "OK"
}

function Get-SparkStatus {
    $master = (& docker ps --filter "name=sctp-student-spark-master-1" --format "{{.Names}}" 2>$null) -join ""
    $worker = (& docker ps --filter "name=sctp-student-spark-worker1-1" --format "{{.Names}}" 2>$null) -join ""
    $alive = 0
    $cores = 0
    if ($master) {
        try {
            $json = Invoke-RestMethod -Uri "http://localhost:18080/json/" -TimeoutSec 5
            $alive = [int]$json.aliveworkers
            $cores = [int]$json.cores
        } catch {
            $alive = 0
        }
    }
    return [ordered]@{
        master_running = [bool]$master
        worker_running = [bool]$worker
        alive_workers  = $alive
        cores          = $cores
        url            = "http://localhost:18080/"
    }
}

function Start-SparkServices {
    if (-not (Test-HdfsReady)) {
        throw "HDFS must be healthy before starting Spark. Run option 2 first."
    }
    $streaming = Get-StreamingStatus
    if ($streaming.kafka_running -or $streaming.jobmanager_running -or $streaming.taskmanager_running) {
        throw "Kafka/Flink containers are running. Only one heavy profile is supported at a time; stop streaming first."
    }
    $spark = Get-SparkStatus
    if ($spark.alive_workers -ge 1) {
        Write-DemoLog "Spark is already running with $($spark.alive_workers) worker(s)." "OK"
        return
    }

    Assert-HeavyHeadroom "Spark master + worker"
    Write-DemoLog "Starting Spark master and worker (batch profile)."
    Invoke-Compose -Arguments @("up", "-d", "spark-master", "spark-worker1") -Profiles @("batch") | Out-Null
    $script:DemoStartedHeavy += "spark"

    $deadline = (Get-Date).AddSeconds(180)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 5
        $spark = Get-SparkStatus
        if ($spark.alive_workers -ge 1) {
            Write-DemoLog "Spark ready: $($spark.alive_workers) worker(s), $($spark.cores) core(s)." "OK"
            return
        }
    }
    throw "Spark master did not register a worker within 180 seconds. See http://localhost:18080/ and docker logs."
}

function Get-StreamingStatus {
    $kafka = (& docker ps --filter "name=sctp-student-kafka-1" --format "{{.Names}}" 2>$null) -join ""
    $jm = (& docker ps --filter "name=sctp-student-flink-jobmanager-1" --format "{{.Names}}" 2>$null) -join ""
    $tm = (& docker ps --filter "name=sctp-student-flink-taskmanager-1" --format "{{.Names}}" 2>$null) -join ""
    $taskmanagers = 0
    if ($jm) {
        try {
            $overview = Invoke-RestMethod -Uri "http://localhost:18083/overview" -TimeoutSec 5
            $taskmanagers = [int]$overview.taskmanagers
        } catch {
            $taskmanagers = 0
        }
    }
    return [ordered]@{
        kafka_running         = [bool]$kafka
        jobmanager_running    = [bool]$jm
        taskmanager_running   = [bool]$tm
        taskmanagers          = $taskmanagers
        flink_url             = "http://localhost:18083/"
    }
}

function Start-StreamingServices {
    if (-not (Test-HdfsReady)) {
        throw "HDFS must be healthy before starting Kafka/Flink. Run option 2 first."
    }
    $spark = Get-SparkStatus
    if ($spark.alive_workers -ge 1) {
        throw "Spark is running. Only one heavy profile is supported at a time; stop Spark first."
    }
    $streaming = Get-StreamingStatus
    if ($streaming.kafka_running -and $streaming.taskmanagers -ge 1) {
        Write-DemoLog "Kafka and Flink are already running ($($streaming.taskmanagers) TaskManager(s))." "OK"
        return
    }

    Assert-HeavyHeadroom "Kafka + Flink"
    Write-DemoLog "Starting Kafka + Flink and submitting the existing streaming job (no replay)."
    $output = & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "50_start_streaming.ps1") 2>&1
    $code = $LASTEXITCODE
    $output | Tee-Object -FilePath (Join-Path $DemoEvidence "streaming_start.log") -Append | Out-Null
    if ($code -ne 0) {
        throw "Streaming startup failed with exit code $code. See evidence\teacher_demo\streaming_start.log."
    }
    $script:DemoStartedHeavy += "streaming"
    $streaming = Get-StreamingStatus
    if (-not ($streaming.kafka_running -and $streaming.taskmanagers -ge 1)) {
        throw "Streaming script completed but Kafka/Flink are not both healthy."
    }
    Write-DemoLog "Kafka and Flink ready ($($streaming.taskmanagers) TaskManager(s))." "OK"
}

function Get-ApiHealth {
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 8
        $status = $null
        if ($health.PSObject.Properties.Name -contains "data") { $status = $health.data.status }
        if (-not $status -and $health.PSObject.Properties.Name -contains "status") { $status = $health.status }
        return [ordered]@{ healthy = ($status -eq "ok"); payload = $health }
    } catch {
        return [ordered]@{ healthy = $false; error = $_.Exception.Message }
    }
}

function Get-DashboardHealth {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:8501/_stcore/health" -UseBasicParsing -TimeoutSec 8
        return [ordered]@{
            healthy     = ($response.StatusCode -eq 200 -and $response.Content -match "ok")
            status_code = [int]$response.StatusCode
            body        = $response.Content
        }
    } catch {
        return [ordered]@{ healthy = $false; error = $_.Exception.Message }
    }
}

function Wait-ForApi {
    param([int]$TimeoutSeconds = 90)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $health = Get-ApiHealth
        if ($health.healthy) { return $health }
        Start-Sleep -Seconds 3
    }
    return (Get-ApiHealth)
}

function Wait-ForDashboard {
    param([int]$TimeoutSeconds = 120)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $health = Get-DashboardHealth
        if ($health.healthy) { return $health }
        Start-Sleep -Seconds 3
    }
    return (Get-DashboardHealth)
}

function Start-HostApp {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"

    if (Test-PortListening -Port 8000) {
        $health = Get-ApiHealth
        if (-not $health.healthy) {
            throw "Port 8000 is already in use but the SCTP API is not healthy. Refusing to start a duplicate process."
        }
        Write-DemoLog "REST API already running and healthy on http://127.0.0.1:8000." "OK"
    } else {
        Write-DemoLog "Starting REST API via scripts\104_start_api.ps1."
        $stdout = Join-Path $DemoEvidence "api_stdout_$stamp.log"
        $stderr = Join-Path $DemoEvidence "api_stderr_$stamp.log"
        $arguments = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ('"{0}"' -f (Join-Path $PSScriptRoot "104_start_api.ps1")))
        $process = Start-Process -FilePath "powershell.exe" -ArgumentList $arguments -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
        $script:DemoStartedHost += [ordered]@{ name = "api"; pid = $process.Id; stdout = $stdout; stderr = $stderr }
        $health = Wait-ForApi -TimeoutSeconds 90
        if (-not $health.healthy) {
            throw "REST API did not become healthy within 90 seconds. See $stderr."
        }
        Write-DemoLog "REST API healthy on http://127.0.0.1:8000." "OK"
    }

    if (Test-PortListening -Port 8501) {
        $health = Get-DashboardHealth
        if (-not $health.healthy) {
            throw "Port 8501 is already in use but the SCTP dashboard is not healthy. Refusing to start a duplicate process."
        }
        Write-DemoLog "Streamlit dashboard already running and healthy on http://127.0.0.1:8501." "OK"
    } else {
        Write-DemoLog "Starting Streamlit dashboard via scripts\90_run_dashboard.ps1."
        $stdout = Join-Path $DemoEvidence "dashboard_stdout_$stamp.log"
        $stderr = Join-Path $DemoEvidence "dashboard_stderr_$stamp.log"
        $arguments = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ('"{0}"' -f (Join-Path $PSScriptRoot "90_run_dashboard.ps1")))
        $process = Start-Process -FilePath "powershell.exe" -ArgumentList $arguments -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
        $script:DemoStartedHost += [ordered]@{ name = "dashboard"; pid = $process.Id; stdout = $stdout; stderr = $stderr }
        $health = Wait-ForDashboard -TimeoutSeconds 120
        if (-not $health.healthy) {
            throw "Streamlit dashboard did not become healthy within 120 seconds. See $stderr."
        }
        Write-DemoLog "Streamlit dashboard healthy on http://127.0.0.1:8501." "OK"
    }
}

function Invoke-BoundedDiscovery {
    $query = "traffic volume by hour"
    $encoded = [uri]::EscapeDataString($query)
    $url = "http://127.0.0.1:8000/api/v1/discovery/search?q=$encoded&top_k=3"
    Write-DemoLog "Running one bounded semantic discovery search (top_k=3)."
    try {
        $result = Invoke-RestMethod -Uri $url -TimeoutSec 180
        Write-Utf8NoBom (Join-Path $DemoEvidence "discovery_search.json") ($result | ConvertTo-Json -Depth 10)
        Write-DemoLog "Discovery search returned $($result.count) result(s) using $($result.embedding_model)." "OK"
        return $result
    } catch {
        Write-DemoLog "Bounded discovery search failed: $($_.Exception.Message)" "ERROR"
        return $null
    }
}

function Get-ProductSummary {
    try {
        $response = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/products" -TimeoutSec 15
        return [ordered]@{
            count = [int]$response.count
            names = @($response.data | ForEach-Object { $_.name })
            rows  = @($response.data | ForEach-Object { $_.row_count })
        }
    } catch {
        return [ordered]@{ count = 0; names = @(); error = $_.Exception.Message }
    }
}

function Get-VolumeSummary {
    $volumes = @(& docker volume ls --format "{{.Name}}" 2>$null | Where-Object { $_ -match "^sctp-student_" })
    return [ordered]@{ count = $volumes.Count; names = $volumes }
}

function Get-ContainerSummary {
    $lines = @(& docker ps -a --filter "name=sctp-student" --format "{{.Names}} | {{.Status}}" 2>$null)
    return $lines
}

function Write-Verification {
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $hdfs = Get-HdfsReport
    $spark = Get-SparkStatus
    $streaming = Get-StreamingStatus
    $api = Get-ApiHealth
    $dashboard = Get-DashboardHealth
    $products = Get-ProductSummary
    $volumes = Get-VolumeSummary
    $discovery = $null
    $discoveryFile = Join-Path $DemoEvidence "discovery_search.json"
    if (Test-Path -LiteralPath $discoveryFile) {
        try { $discovery = Get-Content -LiteralPath $discoveryFile -Raw | ConvertFrom-Json } catch { $discovery = $null }
    }

    $dockerVersion = (& docker info --format "{{.ServerVersion}}" 2>$null) -join ""
    $dockerContext = (& docker context show 2>$null) -join ""

    $summary = [ordered]@{
        generated_at_utc = [DateTime]::UtcNow.ToString("o")
        project_root     = $ProjectRoot
        docker = [ordered]@{
            engine_running = (Test-DockerEngine)
            server_version = $dockerVersion
            context        = $dockerContext
        }
        containers = (Get-ContainerSummary)
        hdfs = [ordered]@{
            healthy        = (Test-HdfsReady)
            safemode       = if ($hdfs) { $hdfs.safemode } else { $null }
            live_datanodes = if ($hdfs) { $hdfs.live_datanodes } else { 0 }
        }
        spark = $spark
        streaming = $streaming
        api = [ordered]@{
            healthy = $api.healthy
            url     = "http://127.0.0.1:8000"
            docs    = "http://127.0.0.1:8000/docs"
            payload = $api.payload
        }
        dashboard = [ordered]@{
            healthy = $dashboard.healthy
            url     = "http://127.0.0.1:8501"
        }
        products = $products
        volumes  = $volumes
        discovery = [ordered]@{
            available   = ($null -ne $discovery)
            query       = if ($discovery) { $discovery.query } else { $null }
            count       = if ($discovery) { $discovery.count } else { 0 }
            model       = if ($discovery) { $discovery.embedding_model } else { $null }
            top_result  = if ($discovery -and $discovery.count -gt 0) { $discovery.results[0] } else { $null }
        }
        resources = [ordered]@{
            ram_total_gib     = (Get-TotalRAMGB)
            ram_available_gib = (Get-AvailableGB)
            disk_free_gib     = (Get-FreeDiskGB)
            heavy_guard_gib   = $script:HeavyGuardGB
        }
        heavy_profiles_started_by_launcher = $script:DemoStartedHeavy
        host_processes_started_by_launcher = $script:DemoStartedHost
        note = "No Spark batch, streaming replay, product rebuild, or Qdrant index rebuild was executed by this launcher."
    }

    $jsonPath = Join-Path $DemoEvidence "verification_$stamp.json"
    $mdPath = Join-Path $DemoEvidence "verification_$stamp.md"
    Write-Utf8NoBom $jsonPath ($summary | ConvertTo-Json -Depth 12)

    $md = @()
    $md += "# SCTP teacher demonstration verification"
    $md += ""
    $md += "- Generated (UTC): $($summary.generated_at_utc)"
    $md += "- Docker engine: $($summary.docker.engine_running) (server $($summary.docker.server_version), context $($summary.docker.context))"
    $md += "- HDFS healthy: $($summary.hdfs.healthy); safemode: $($summary.hdfs.safemode); live DataNodes: $($summary.hdfs.live_datanodes)/3"
    $md += "- Spark: master=$($summary.spark.master_running), worker=$($summary.spark.worker_running), alive workers=$($summary.spark.alive_workers), URL=$($summary.spark.url)"
    $md += "- Kafka running: $($summary.streaming.kafka_running); Flink JobManager: $($summary.streaming.jobmanager_running); TaskManagers: $($summary.streaming.taskmanagers); URL=$($summary.streaming.flink_url)"
    $md += "- REST API healthy: $($summary.api.healthy); URL=$($summary.api.url); docs=$($summary.api.docs)"
    $md += "- Dashboard healthy: $($summary.dashboard.healthy); URL=$($summary.dashboard.url)"
    $md += "- Official products: $($summary.products.count) ($($summary.products.names -join ', '))"
    $md += "- Preserved named volumes: $($summary.volumes.count)"
    $md += "- Discovery search available: $($summary.discovery.available); count=$($summary.discovery.count); model=$($summary.discovery.model)"
    $md += "- RAM total/available GiB: $($summary.resources.ram_total_gib) / $($summary.resources.ram_available_gib)"
    $md += "- Disk C: free GiB: $($summary.resources.disk_free_gib)"
    $md += "- Heavy profiles started by this launcher run: $($summary.heavy_profiles_started_by_launcher -join ', ')"
    $md += ""
    $md += "No expensive pipeline was executed. Named volumes and existing evidence were preserved."
    Write-Utf8NoBom $mdPath ($md -join "`n")

    Write-DemoLog "Verification written to $jsonPath and $mdPath." "OK"
    return $summary
}

function Show-Status {
    $hdfs = Get-HdfsReport
    $spark = Get-SparkStatus
    $streaming = Get-StreamingStatus
    $api = Get-ApiHealth
    $dashboard = Get-DashboardHealth
    $products = Get-ProductSummary
    $volumes = Get-VolumeSummary

    Write-Host ""
    Write-Host "SCTP teacher demonstration status" -ForegroundColor Cyan
    Write-Host ("  Docker engine      : {0}" -f (Test-DockerEngine))
    Write-Host ("  HDFS               : healthy={0}, safemode={1}, DataNodes={2}/3" -f (Test-HdfsReady), $(if ($hdfs) { $hdfs.safemode } else { "n/a" }), $(if ($hdfs) { $hdfs.live_datanodes } else { 0 }))
    Write-Host ("  Spark              : master={0}, worker={1}, alive={2}  http://localhost:18080/" -f $spark.master_running, $spark.worker_running, $spark.alive_workers)
    Write-Host ("  Kafka              : running={0}" -f $streaming.kafka_running)
    Write-Host ("  Flink              : JobManager={0}, TaskManagers={1}  http://localhost:18083/" -f $streaming.jobmanager_running, $streaming.taskmanagers)
    Write-Host ("  REST API           : healthy={0}  http://127.0.0.1:8000/docs" -f $api.healthy)
    Write-Host ("  Dashboard          : healthy={0}  http://127.0.0.1:8501" -f $dashboard.healthy)
    Write-Host ("  Official products  : {0} ({1})" -f $products.count, ($products.names -join ", "))
    Write-Host ("  Named volumes      : {0}" -f $volumes.count)
    Write-Host ("  Host RAM available : {0} GiB of {1} GiB" -f (Get-AvailableGB), (Get-TotalRAMGB))
    Write-Host ("  Disk C free        : {0} GiB" -f (Get-FreeDiskGB))
    Write-Host ""
}

function Open-Dashboard {
    if (-not (Get-DashboardHealth).healthy) {
        throw "Dashboard is not healthy on http://127.0.0.1:8501. Start it with option 6 first."
    }
    Write-DemoLog "Opening http://127.0.0.1:8501 in the default browser."
    Start-Process "http://127.0.0.1:8501" | Out-Null
}

function Stop-Demo {
    Write-DemoLog "Stopping project host API/dashboard processes (only this project's command lines)."
    $escapedRoot = [regex]::Escape($ProjectRoot)
    $hostProcesses = Get-CimInstance Win32_Process | Where-Object {
        $_.Name -eq "python.exe" -and $_.CommandLine -and
        $_.CommandLine -match $escapedRoot -and
        $_.CommandLine -match "uvicorn|streamlit"
    }
    foreach ($process in $hostProcesses) {
        try {
            Stop-Process -Id $process.ProcessId -Force -ErrorAction Stop
            Write-DemoLog "Stopped $($process.Name) PID $($process.ProcessId)."
        } catch {
            Write-DemoLog "Could not stop PID $($process.ProcessId): $($_.Exception.Message)" "WARN"
        }
    }
    if (-not $hostProcesses) {
        Write-DemoLog "No project host API/dashboard process was running."
    }

    Write-DemoLog "Stopping project containers with scripts\99_stop_all.ps1 (volumes preserved)."
    $output = & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "99_stop_all.ps1") 2>&1
    $code = $LASTEXITCODE
    $output | Tee-Object -FilePath (Join-Path $DemoEvidence "stop_all.log") -Append | Out-Null
    if ($code -ne 0) {
        Write-DemoLog "Stop script returned exit code $code; inspect evidence\teacher_demo\stop_all.log." "WARN"
    } else {
        Write-DemoLog "Project containers stopped. Named volumes were NOT removed." "OK"
    }
    Write-DemoLog "Docker Desktop itself was left running so the engine and volumes remain available."
}

function Show-Menu {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host " SCTP teacher demonstration launcher (student 231091015)" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host " 1. Start/verify Docker Desktop"
    Write-Host " 2. Start/verify HDFS storage (3 DataNodes)"
    Write-Host " 3. Verify HDFS, products, and volumes"
    Write-Host " 4. Start Spark demonstration services (RAM guard)"
    Write-Host " 5. Start Kafka/Flink demonstration services (RAM guard)"
    Write-Host " 6. Start API + dashboard + one bounded discovery search"
    Write-Host " 7. Verify all services and save evidence"
    Write-Host " 8. Open the dashboard in the browser"
    Write-Host " 9. Show current status and URLs"
    Write-Host "10. Safe shutdown (containers + host app; volumes preserved)"
    Write-Host " 0. Exit"
    Write-Host ""
}

function Invoke-Action {
    param([string]$Name)
    switch ($Name) {
        "docker"    { Start-DockerEngine }
        "storage"   { Start-DockerEngine; Start-HdfsStorage }
        "spark"     { Start-DockerEngine; Start-HdfsStorage; Start-SparkServices }
        "streaming" { Start-DockerEngine; Start-HdfsStorage; Start-StreamingServices }
        "app"       { Start-DockerEngine; Start-HdfsStorage; Start-HostApp; $null = Invoke-BoundedDiscovery }
        "host"      { Start-DockerEngine; Start-HdfsStorage; Start-HostApp }
        "verify"    { $summary = Write-Verification; Show-Status; return $summary }
        "open"      { Open-Dashboard }
        "stop"      { Stop-Demo }
        "status"    { Show-Status }
        default     { throw "Unknown action: $Name" }
    }
}

try {
    Write-DemoLog "Launcher started (action=$Action, forceHeavy=$ForceHeavy)."
    Write-DemoLog ("Project root: {0}" -f $ProjectRoot)
    Write-DemoLog ("Host RAM: {0} GiB total, {1} GiB available; disk C free: {2} GiB." -f (Get-TotalRAMGB), (Get-AvailableGB), (Get-FreeDiskGB))

    if ($Action -ne "menu") {
        Invoke-Action -Name $Action
        Write-DemoLog "Launcher finished action '$Action'."
        return
    }

    while ($true) {
        Show-Menu
        $choice = Read-Host "Select an option"
        switch ($choice) {
            "1"  { Invoke-Action -Name "docker" }
            "2"  { Invoke-Action -Name "storage" }
            "3"  { Show-Status }
            "4"  { Invoke-Action -Name "spark" }
            "5"  { Invoke-Action -Name "streaming" }
            "6"  { Invoke-Action -Name "app" }
            "7"  { Invoke-Action -Name "verify" | Out-Null }
            "8"  { Invoke-Action -Name "open" }
            "9"  { Invoke-Action -Name "status" }
            "10" { Invoke-Action -Name "stop" }
            "0"  { Write-DemoLog "Exiting launcher."; break }
            default { Write-Host "Invalid option. Enter 0-10." -ForegroundColor Yellow }
        }
        if ($choice -eq "0") { break }
    }
} catch {
    Write-DemoLog $_.Exception.Message "ERROR"
    Write-DemoLog ("Log file: {0}" -f $script:DemoLog) "ERROR"
    exit 1
}
