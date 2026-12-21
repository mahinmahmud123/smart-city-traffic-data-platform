# T03 Bronze upload: start HDFS storage and copy the batch sources once.
#
# This script deliberately does not touch evidence/AC02. The T02 verification
# there was produced by 20_start_storage.ps1 and must stay byte-identical.
# Uploads are idempotent: a source already present in HDFS with the expected
# SHA-256 is skipped instead of being copied again.
param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$evidence = Join-Path $ProjectRoot "evidence\AC03"
New-Item -ItemType Directory -Force $evidence | Out-Null
$diskBefore = Get-FreeGB
Assert-DiskHeadroom -MinimumGB 8
Write-Note "Docker VM memory: $(Get-DockerVmMemoryGB) GiB"

Write-Step "Starting HDFS NameNode and three DataNodes"
Invoke-Compose -Arguments @("up", "-d", "namenode", "datanode1", "datanode2", "datanode3")
$report = Wait-HdfsReady -TimeoutSeconds 480 -ExpectedDataNodes 3
Write-Utf8NoBom (Join-Path $evidence "storage_start_dfsadmin_report.txt") ($report -join "`n")

$namenode = Get-ContainerName "namenode"
$sources = @(
    @{ Local = "data\raw\uci\Metro_Interstate_Traffic_Volume.csv"; Hdfs = "/raw/uci" },
    @{ Local = "data\raw\open_meteo\open_meteo_hourly.csv"; Hdfs = "/raw/open_meteo" },
    @{ Local = "data\raw\tlc\yellow_tripdata_2024-01.parquet"; Hdfs = "/raw/tlc" },
    @{ Local = "data\raw\kitti\road_image_manifest_source.csv"; Hdfs = "/raw/kitti" }
)

Write-Step "Uploading Bronze sources to HDFS (idempotent)"
$rows = @()
foreach ($source in $sources) {
    $local = Join-Path $ProjectRoot $source.Local
    if (-not (Test-Path $local)) { throw "Missing local source: $local" }
    $name = Split-Path $local -Leaf
    $hdfsPath = "$($source.Hdfs)/$name"
    $localHash = (Get-FileHash -LiteralPath $local -Algorithm SHA256).Hash.ToLower()

    $existing = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-test", "-e", $hdfsPath)
    $exists = ($script:LastNativeExit -eq 0)
    $remoteHash = ""
    if ($exists -and -not $Force) {
        $remoteHash = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-checksum", $hdfsPath)
        $remoteHash = (($remoteHash -split "\s+") | Select-Object -First 1)
    }
    if ($exists -and -not $Force -and $remoteHash -eq $localHash) {
        Write-Note "Present, checksum match: $hdfsPath"
        $action = "skipped_checksum_match"
    } else {
        Copy-ToHdfs $local $source.Hdfs
        $action = if ($exists) { "replaced" } else { "uploaded" }
    }
    $rows += [ordered]@{
        local_path     = $source.Local
        hdfs_path      = $hdfsPath
        size_bytes     = (Get-Item -LiteralPath $local).Length
        sha256         = $localHash
        remote_sha256  = $remoteHash
        action         = $action
    }
}

Write-Step "Recording HDFS Bronze listing and checksums"
$listing = Invoke-CapturedNative "docker" @(
    "exec", $namenode, "hdfs", "dfs", "-ls", "-h", "/raw/uci", "/raw/open_meteo", "/raw/tlc", "/raw/kitti"
)
if ($script:LastNativeExit -ne 0) { throw "HDFS listing failed: $listing" }
Write-Utf8NoBom (Join-Path $evidence "hdfs_bronze_listing.txt") $listing

$checksums = Invoke-CapturedNative "docker" @(
    "exec", $namenode, "hdfs", "dfs", "-checksum",
    "/raw/uci/Metro_Interstate_Traffic_Volume.csv",
    "/raw/open_meteo/open_meteo_hourly.csv",
    "/raw/tlc/yellow_tripdata_2024-01.parquet",
    "/raw/kitti/road_image_manifest_source.csv"
)
Write-Utf8NoBom (Join-Path $evidence "hdfs_bronze_checksums.txt") $checksums

$fsck = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "fsck", "/raw", "-files", "-blocks")
Write-Utf8NoBom (Join-Path $evidence "hdfs_bronze_fsck.txt") $fsck

$diskAfter = Get-FreeGB
$summary = [ordered]@{
    generated_at_utc = [DateTime]::UtcNow.ToString("o")
    command          = "scripts/25_upload_bronze_t03.ps1" + $(if ($Force) { " -Force" } else { "" })
    namenode         = $namenode
    replication      = 3
    sources          = $rows
    disk_before_gib  = $diskBefore
    disk_after_gib   = $diskAfter
}
Write-Utf8NoBom (Join-Path $evidence "bronze_upload_summary.json") ($summary | ConvertTo-Json -Depth 6)

Write-Host $listing
Write-Note "Bronze upload summary: evidence/AC03/bronze_upload_summary.json"
