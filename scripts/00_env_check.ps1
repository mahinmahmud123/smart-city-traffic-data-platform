# Records host, Python, and Docker environment facts as verifiable evidence.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$docs = Join-Path $ProjectRoot "docs"
$evidence = Join-Path $ProjectRoot "evidence\_environment"
New-Item -ItemType Directory -Force $docs, $evidence | Out-Null

Write-Step "Host information"
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$computer = Get-CimInstance Win32_ComputerSystem
$dockerVersion = Invoke-CapturedNative "docker" @("version", "--format", "{{.Server.Version}}")
$dockerInfoRaw = Invoke-CapturedNative "docker" @("info", "--format", "{{json .}}")
$dockerInfo = if ($dockerInfoRaw) { $dockerInfoRaw | ConvertFrom-Json } else { $null }
$freeGB = Get-FreeGB

$environment = [ordered]@{
    recorded_at_local = (Get-Date).ToString("o")
    host = [ordered]@{
        os_name = $os.Caption
        os_version = $os.Version
        build = $os.BuildNumber
        cpu = $cpu.Name.Trim()
        logical_processors = $cpu.NumberOfLogicalProcessors
        physical_memory_gb = [math]::Round($computer.TotalPhysicalMemory / 1GB, 2)
        free_disk_gb = $freeGB
    }
    python = (Invoke-CapturedNative "python" @("--version"))
    docker = [ordered]@{
        server_version = $dockerVersion
        driver = if ($dockerInfo) { $dockerInfo.Driver } else { $null }
        vm_cpus = if ($dockerInfo) { $dockerInfo.NCPU } else { $null }
        vm_memory_gb = if ($dockerInfo) { [math]::Round($dockerInfo.MemTotal / 1GB, 2) } else { $null }
        images = @(docker image ls --format "{{.Repository}}:{{.Tag}} ({{.Size}})")
        running_containers = @(docker ps --format "{{.Names}} ({{.Image}})")
    }
    resource_policy = [ordered]@{
        max_simultaneous_heavy_profiles = 1
        safety_disk_margin_gb = 8
        storage_always_on = $true
        note = "The Docker VM is smaller than the 8 GB host; batch and streaming are started sequentially."
    }
}

$json = $environment | ConvertTo-Json -Depth 8
Write-Utf8NoBom (Join-Path $docs "environment.json") $json
Write-Utf8NoBom (Join-Path $evidence "environment.json") $json

$lines = @(
    "SCTP environment evidence",
    "Recorded: $($environment.recorded_at_local)",
    "OS: $($os.Caption) $($os.Version) build $($os.BuildNumber)",
    "CPU: $($cpu.Name.Trim()) ($($cpu.NumberOfLogicalProcessors) logical processors)",
    "Physical memory: $([math]::Round($computer.TotalPhysicalMemory / 1GB, 2)) GiB",
    "Free disk C:: $freeGB GiB",
    "Python: $($environment.python)",
    "Docker server: $dockerVersion",
    "Docker VM CPUs: $($environment.docker.vm_cpus)",
    "Docker VM memory: $($environment.docker.vm_memory_gb) GiB",
    "",
    "Docker images:",
    ($environment.docker.images -join "`n"),
    "",
    "Running containers:",
    (($environment.docker.running_containers | ForEach-Object { "  $_" }) -join "`n")
)
$lines | Set-Content (Join-Path $evidence "environment.txt") -Encoding utf8

Write-Note "Wrote docs/environment.json and evidence/_environment/environment.{json,txt}"
Write-Host ($lines -join "`n")
