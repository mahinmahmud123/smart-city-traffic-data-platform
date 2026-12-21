# Shared helpers for the SCTP operator scripts.
# Dot-source from a script in the same directory:  . "$PSScriptRoot\_common.ps1"

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ComposeFiles = @(
    (Join-Path $ProjectRoot "compose.yaml"),
    (Join-Path $ProjectRoot "compose.lowmem.yaml")
)
$script:ComposePrefix = @("compose") + ($ComposeFiles | ForEach-Object { @("-f", $_) })

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Write-Note {
    param([string]$Message)
    Write-Host "    $Message" -ForegroundColor DarkGray
}

function Write-Utf8NoBom {
    # Windows PowerShell 5.1 Set-Content -Encoding utf8 writes a BOM, which
    # Python's json.load(..., encoding="utf-8") rejects. Emit plain UTF-8.
    param([string]$Path, [string]$Text)
    $encoding = New-Object System.Text.UTF8Encoding($false)
    $full = [System.IO.Path]::GetFullPath($Path)
    $dir = [System.IO.Path]::GetDirectoryName($full)
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null }
    [System.IO.File]::WriteAllText($full, $Text, $encoding)
}

function Invoke-Compose {
    param(
        [string[]]$Arguments,
        [string[]]$Profiles = @()
    )
    $command = @("docker") + $script:ComposePrefix
    foreach ($profile in $Profiles) { $command += @("--profile", $profile) }
    $command += $Arguments
    & $command[0] $command[1..($command.Length - 1)]
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose failed with exit code $LASTEXITCODE"
    }
}

function Invoke-Host {
    param([string]$FilePath, [string[]]$Arguments = @())
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$FilePath failed with exit code $LASTEXITCODE"
    }
}

function Invoke-CapturedNative {
    param([string]$FilePath, [string[]]$Arguments = @())
    # Windows PowerShell 5.1 turns redirected native stderr into terminating
    # errors when $ErrorActionPreference is Stop. Capture both streams with a
    # temporary Continue preference and expose the exit code separately.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = & $FilePath @Arguments 2>&1 | ForEach-Object { "$_" }
        $script:LastNativeExit = $LASTEXITCODE
        return ($output | Out-String).TrimEnd()
    } finally {
        $ErrorActionPreference = $previous
    }
}

function Get-FreeGB {
    $drive = Get-PSDrive C
    return [math]::Round($drive.Free / 1GB, 2)
}

function Assert-DiskHeadroom {
    param([double]$MinimumGB = 8.0)
    $free = Get-FreeGB
    if ($free -lt $MinimumGB) {
        throw "Only $free GiB free on C:; refusing to continue below the ${MinimumGB} GiB safety margin."
    }
    Write-Note "Free disk on C:: $free GiB"
}

function Get-DockerVmMemoryGB {
    $raw = Invoke-CapturedNative "docker" @("info", "--format", "{{.MemTotal}}")
    if ($script:LastNativeExit -ne 0 -or -not $raw) { return 0 }
    return [math]::Round([double]$raw / 1GB, 2)
}

function Wait-HdfsReady {
    param([int]$TimeoutSeconds = 420, [int]$ExpectedDataNodes = 3)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    $namenode = Get-ContainerName "namenode"
    $lastLive = -1
    while ((Get-Date) -lt $deadline) {
        $active = $false
        try {
            $jmx = Invoke-RestMethod -Uri "http://localhost:9870/jmx?qry=Hadoop:service=NameNode,name=NameNodeStatus" -TimeoutSec 5
            $active = ($jmx.beans[0].State -eq "active")
        } catch {
            $active = $false
        }
        if ($active) {
            $report = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfsadmin", "-report")
            if ($script:LastNativeExit -eq 0 -and $report -match "Live datanodes") {
                $match = [regex]::Match($report, "Live datanodes \((\d+)\)")
                $live = if ($match.Success) { [int]$match.Groups[1].Value } else { 0 }
                if ($live -ne $lastLive) {
                    Write-Note "HDFS NameNode active; live DataNodes: $live/$ExpectedDataNodes"
                    $lastLive = $live
                }
                if ($live -eq $ExpectedDataNodes) {
                    return ($report -split "`r?`n")
                }
            }
        }
        Start-Sleep -Seconds 6
    }
    throw "HDFS did not reach $ExpectedDataNodes live DataNodes within $TimeoutSeconds seconds (last seen: $lastLive)"
}

function Get-ContainerName {
    param([string]$Service)
    $output = Invoke-CapturedNative "docker" @(
        "compose", "-f", $ComposeFiles[0], "-f", $ComposeFiles[1],
        "ps", "--format", "{{.Name}}", $Service
    )
    if ($script:LastNativeExit -ne 0 -or -not $output.Trim()) {
        return "sctp-student-$Service-1"
    }
    return (($output -split "`r?`n") | Where-Object { $_.Trim() } | Select-Object -First 1).Trim()
}

function Invoke-SparkSubmit {
    param([string[]]$JobArguments, [string]$LogPath = "")
    $master = Get-ContainerName "spark-master"
    $command = @(
        "exec", "-T", "spark-master",
        "/opt/spark/bin/spark-submit",
        "--master", "spark://spark-master:7077",
        "--deploy-mode", "client",
        "--conf", "spark.driver.memory=512m",
        "--conf", "spark.driver.maxResultSize=256m",
        "--conf", "spark.executor.memory=750m",
        "--conf", "spark.executor.cores=2",
        "--conf", "spark.sql.shuffle.partitions=8",
        "--conf", "spark.hadoop.fs.defaultFS=hdfs://namenode:9000"
    ) + $JobArguments
    if ($LogPath) {
        $dockerArgs = $script:ComposePrefix + @("--profile", "batch") + $command
        $output = Invoke-CapturedNative "docker" $dockerArgs
        Write-Utf8NoBom $LogPath $output
        if ($script:LastNativeExit -ne 0) {
            throw "spark-submit failed with exit code $($script:LastNativeExit); see $LogPath"
        }
    } else {
        Invoke-Compose -Arguments $command -Profiles @("batch")
    }
}

function Ensure-HdfsDir {
    param([string]$Path)
    Invoke-CapturedNative "docker" @("exec", (Get-ContainerName "namenode"), "hdfs", "dfs", "-mkdir", "-p", $Path) | Out-Null
}

function Copy-ToHdfs {
    param([string]$LocalPath, [string]$HdfsPath)
    if (-not (Test-Path $LocalPath)) { throw "Local path does not exist: $LocalPath" }
    $container = Get-ContainerName "namenode"
    Invoke-CapturedNative "docker" @("exec", $container, "hdfs", "dfs", "-mkdir", "-p", $HdfsPath) | Out-Null
    docker cp $LocalPath "${container}:/tmp/sctp_upload" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "docker cp failed for $LocalPath" }
    docker exec $container hdfs dfs -put -f "/tmp/sctp_upload" "$HdfsPath/$([System.IO.Path]::GetFileName($LocalPath))"
    if ($LASTEXITCODE -ne 0) { throw "HDFS upload failed for $LocalPath" }
    Write-Note "Uploaded $([System.IO.Path]::GetFileName($LocalPath)) -> $HdfsPath"
}

function Write-ResourceSample {
    param(
        [string]$Label,
        [string]$EvidenceDir = (Join-Path $ProjectRoot "evidence\AC04")
    )
    New-Item -ItemType Directory -Force $EvidenceDir | Out-Null
    $path = Join-Path $EvidenceDir "resource_samples.csv"
    $encoding = New-Object System.Text.UTF8Encoding($false)
    if (-not (Test-Path $path)) {
        [System.IO.File]::WriteAllText(
            $path,
            "timestamp_utc,label,host_free_ram_gb,disk_free_gb,container,mem_usage,mem_percent,cpu_percent`n",
            $encoding
        )
    }
    $os = Get-CimInstance Win32_OperatingSystem
    $freeRam = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
    $disk = Get-FreeGB
    $stamp = (Get-Date).ToUniversalTime().ToString("o")
    $stats = Invoke-CapturedNative "docker" @(
        "stats", "--no-stream", "--format", "{{.Name}}|{{.MemUsage}}|{{.MemPerc}}|{{.CPUPerc}}"
    )
    foreach ($line in ($stats -split "`r?`n")) {
        if (-not $line.Trim()) { continue }
        $parts = $line -split "\|"
        if ($parts.Count -lt 4) { continue }
        $mem = $parts[1] -replace '"', "'"
        $row = "$stamp,$Label,$freeRam,$disk,$($parts[0]),`"$mem`",$($parts[2]),$($parts[3])"
        [System.IO.File]::AppendAllText($path, $row + "`n", $encoding)
    }
    Write-Note "Resource sample '$Label' appended (host free RAM ${freeRam} GB, disk free ${disk} GB)"
}

function Stop-Profile {
    param([string]$Profile)
    $services = switch ($Profile) {
        "batch" { @("spark-worker1", "spark-master") }
        "streaming" { @("flink-taskmanager", "flink-jobmanager", "kafka") }
        default { @() }
    }
    if ($services.Count -gt 0) {
        Invoke-Compose -Arguments (@("stop") + $services) -Profiles @($Profile)
    }
}

Write-Verbose "SCTP helpers loaded; project root: $ProjectRoot"
