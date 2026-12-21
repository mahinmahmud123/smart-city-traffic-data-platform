# Start only the HDFS storage profile and capture cluster evidence.
#
# -SkipDatasetUpload starts the cluster, creates the zone layout, and runs the
# read/write smoke test without copying the four source datasets. Use it for a
# storage-only verification phase where disk headroom must be preserved.
# -SkipSparkSmoke omits the one-off Spark read/write proof; the default run
# executes it because AC02 requires Spark access evidence.
param(
    [switch]$SkipDatasetUpload,
    [switch]$SkipSparkSmoke,
    [string]$EvidenceDir = ""
)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$evidence = if ($EvidenceDir) {
    if ([System.IO.Path]::IsPathRooted($EvidenceDir)) { $EvidenceDir } else { Join-Path $ProjectRoot $EvidenceDir }
} else {
    Join-Path $ProjectRoot "evidence\AC02"
}
New-Item -ItemType Directory -Force $evidence | Out-Null
$diskBefore = Get-FreeGB

Assert-DiskHeadroom -MinimumGB 8
$vmGB = Get-DockerVmMemoryGB
Write-Note "Docker VM memory: $vmGB GiB"

Write-Step "Starting HDFS NameNode and three DataNodes"
Invoke-Compose -Arguments @("up", "-d", "namenode", "datanode1", "datanode2", "datanode3")

Write-Step "Waiting for the NameNode and exactly three registered DataNodes"
$report = Wait-HdfsReady -TimeoutSeconds 480 -ExpectedDataNodes 3
Write-Utf8NoBom (Join-Path $evidence "hdfs_dfsadmin_report.txt") ($report -join "`n")

$namenode = Get-ContainerName "namenode"

Write-Step "Creating the HDFS zone layout"
foreach ($path in @(
    "/raw", "/bronze", "/silver", "/gold",
    "/raw/uci", "/raw/open_meteo", "/raw/tlc", "/raw/kitti", "/raw/smoke",
    "/gold/products", "/gold/quality", "/gold/analytics", "/benchmark"
)) {
    $null = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-mkdir", "-p", $path)
    if ($script:LastNativeExit -ne 0) { throw "Could not create HDFS path $path" }
}

Write-Step "Uploading Bronze sources to HDFS"
if ($SkipDatasetUpload) {
    Write-Note "Dataset upload skipped: storage-only verification phase."
    Write-Utf8NoBom (Join-Path $evidence "dataset_upload_scope.txt") @"
Dataset upload was intentionally skipped for this run.

Command: scripts/20_start_storage.ps1 -SkipDatasetUpload
Reason : storage-only T02/AC02 verification; the NYC TLC Parquet and the other
         source files must not be uploaded until the batch phase.

The HDFS zone directories were created and a small text fixture was used for the
read/write smoke test instead.
"@
} else {
    $raw = Join-Path $ProjectRoot "data\raw"
    Copy-ToHdfs (Join-Path $raw "uci\Metro_Interstate_Traffic_Volume.csv") "/raw/uci"
    Copy-ToHdfs (Join-Path $raw "open_meteo\open_meteo_hourly.csv") "/raw/open_meteo"
    Copy-ToHdfs (Join-Path $raw "tlc\yellow_tripdata_2024-01.parquet") "/raw/tlc"
    Copy-ToHdfs (Join-Path $raw "kitti\road_image_manifest_source.csv") "/raw/kitti"
}

Write-Step "Running the HDFS read/write smoke test"
$smokeDir = Join-Path $evidence "smoke"
New-Item -ItemType Directory -Force $smokeDir | Out-Null
$fixture = Join-Path $smokeDir "hello_sctp.txt"
$content = "SCTP HDFS smoke test`nstudent_id=231091015`nreplication=3`n"
Write-Utf8NoBom $fixture $content

$hdfsSmoke = "/raw/smoke/hello_sctp.txt"
$copy = Invoke-CapturedNative "docker" @("cp", $fixture, "${namenode}:/tmp/sctp_smoke.txt")
if ($script:LastNativeExit -ne 0) { throw "docker cp to the NameNode failed: $copy" }
$put = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-put", "-f", "/tmp/sctp_smoke.txt", $hdfsSmoke)
if ($script:LastNativeExit -ne 0) { throw "HDFS put failed: $put" }

$readBack = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-get", "-f", $hdfsSmoke, "/tmp/sctp_readback.txt")
if ($script:LastNativeExit -ne 0) { throw "HDFS get failed: $readBack" }
$copied = Invoke-CapturedNative "docker" @("cp", "${namenode}:/tmp/sctp_readback.txt", (Join-Path $smokeDir "readback_hello_sctp.txt"))
if ($script:LastNativeExit -ne 0) { throw "docker cp of the HDFS read-back failed: $copied" }

$originalHash = (Get-FileHash -LiteralPath $fixture -Algorithm SHA256).Hash.ToLower()
$retrievedHash = (Get-FileHash -LiteralPath (Join-Path $smokeDir "readback_hello_sctp.txt") -Algorithm SHA256).Hash.ToLower()
$match = ($originalHash -eq $retrievedHash)

Write-Utf8NoBom (Join-Path $smokeDir "smoke_compare.txt") @"
HDFS read/write smoke test
==========================
source file        : $fixture
HDFS path          : $hdfsSmoke
original bytes     : $((Get-Item -LiteralPath $fixture).Length)
retrieved bytes    : $((Get-Item -LiteralPath (Join-Path $smokeDir "readback_hello_sctp.txt")).Length)
original sha256    : $originalHash
retrieved sha256   : $retrievedHash
content matches    : $match
"@
if (-not $match) { throw "HDFS read-back content does not match the uploaded fixture" }

Write-Step "Verifying Spark read/write against HDFS"
$sparkReadOk = $false
$sparkWriteOk = $false
if ($SkipSparkSmoke) {
    Write-Note "Spark access check skipped by request."
} else {
    $networkJson = Invoke-CapturedNative "docker" @("inspect", "--format", "{{json .NetworkSettings.Networks}}", $namenode)
    if ($script:LastNativeExit -ne 0) { throw "Could not inspect the NameNode network: $networkJson" }
    $network = (($networkJson | ConvertFrom-Json).PSObject.Properties | Select-Object -First 1).Name
    if (-not $network) { throw "The NameNode container is not attached to a Docker network" }

    $hdfsConf = Join-Path $ProjectRoot "deployment\hadoop\conf"
    $normalizedEvidence = [System.IO.Path]::GetFullPath($evidence)
    $normalizedRoot = [System.IO.Path]::GetFullPath($ProjectRoot)
    if (-not $normalizedEvidence.StartsWith($normalizedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "EvidenceDir must be inside the project root so the Spark smoke container can write it."
    }
    $evidenceInContainer = "/opt/project/" + ($normalizedEvidence.Substring($normalizedRoot.Length).TrimStart('\','/') -replace '\\','/')
    $sparkArgs = @(
        "run", "--rm", "--name", "sctp-student-ac02-spark",
        "--network", $network,
        "--memory", "1400m",
        "-v", "${ProjectRoot}:/opt/project",
        "-v", "${hdfsConf}:/opt/hadoop-conf:ro",
        "-e", "HADOOP_CONF_DIR=/opt/hadoop-conf",
        "-e", "HADOOP_USER_NAME=root",
        "-w", "/opt/project",
        "sctp/spark:4.3.0",
        "/opt/spark/bin/spark-submit",
        "--master", "local[2]",
        "--conf", "spark.driver.memory=512m",
        "--conf", "spark.driver.maxResultSize=256m",
        "--conf", "spark.ui.enabled=false",
        "--conf", "spark.hadoop.fs.defaultFS=hdfs://namenode:9000",
        "src/storage/spark_smoke.py",
        "--input", "hdfs://namenode:9000$hdfsSmoke",
        "--output", "hdfs://namenode:9000/silver/_smoke/hello_parquet",
        "--evidence", "$evidenceInContainer/spark_access.json"
    )
    $sparkLog = Invoke-CapturedNative "docker" $sparkArgs
    Write-Utf8NoBom (Join-Path $evidence "spark_access.log") $sparkLog
    if ($script:LastNativeExit -ne 0) { throw "Spark HDFS read/write check failed: $sparkLog" }

    $sparkEvidence = Join-Path $evidence "spark_access.json"
    if (-not (Test-Path $sparkEvidence)) { throw "Spark did not write $sparkEvidence" }
    $sparkResult = Get-Content -LiteralPath $sparkEvidence -Raw | ConvertFrom-Json
    $sparkReadOk = [bool]$sparkResult.spark_read_ok
    $sparkWriteOk = [bool]$sparkResult.spark_write_ok
    if (-not ($sparkReadOk -and $sparkWriteOk)) {
        throw "Spark read/write result is not OK: $($sparkResult | ConvertTo-Json -Compress)"
    }
    Write-Note "Spark $($sparkResult.spark_version) read $($sparkResult.input_line_count) rows and wrote $($sparkResult.output_bytes) bytes of Parquet"
}

Write-Step "Recording cluster, replication, and block evidence"
$health = @(
    (Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfsadmin", "-safemode", "get")),
    (Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfsadmin", "-printTopology"))
)
Write-Utf8NoBom (Join-Path $evidence "namenode_health.txt") ($health -join "`n")

$replication = @(
    (Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "getconf", "-confKey", "dfs.replication")),
    (Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "fsck", $hdfsSmoke, "-files", "-blocks", "-locations"))
)
Write-Utf8NoBom (Join-Path $evidence "replication_config.txt") ($replication -join "`n")

$capacity = @(
    (Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-df", "-h", "/")),
    (Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfsadmin", "-report"))
)
Write-Utf8NoBom (Join-Path $evidence "hdfs_capacity.txt") ($capacity -join "`n")

$fsck = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "fsck", "/", "-files", "-blocks", "-locations")
if ($script:LastNativeExit -ne 0) { throw "HDFS fsck failed: $fsck" }
Write-Utf8NoBom (Join-Path $evidence "hdfs_fsck.txt") $fsck

$listing = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-ls", "-h", "/", "/raw", "/bronze", "/silver", "/gold")
if ($script:LastNativeExit -ne 0) { throw "HDFS listing failed: $listing" }
Write-Utf8NoBom (Join-Path $evidence "hdfs_raw_listing.txt") $listing

$blockDetail = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "fsck", $hdfsSmoke, "-files", "-blocks", "-locations", "-racks")
Write-Utf8NoBom (Join-Path $evidence "hdfs_smoke_block_locations.txt") $blockDetail

if (-not $SkipSparkSmoke) {
    $sparkFsck = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "fsck", "/silver/_smoke/hello_parquet", "-files", "-blocks", "-locations", "-racks")
    Write-Utf8NoBom (Join-Path $evidence "hdfs_spark_output_fsck.txt") $sparkFsck
    $sparkListing = Invoke-CapturedNative "docker" @("exec", $namenode, "hdfs", "dfs", "-ls", "-R", "-h", "/silver")
    Write-Utf8NoBom (Join-Path $evidence "hdfs_spark_output_listing.txt") $sparkListing
}

$composePs = Invoke-CapturedNative "docker" @(
    "compose", "-f", $ComposeFiles[0], "-f", $ComposeFiles[1],
    "ps", "--format", "table {{.Name}}\t{{.Service}}\t{{.Status}}\t{{.Ports}}"
)
Write-Utf8NoBom (Join-Path $evidence "docker_service_status.txt") $composePs

$diskAfter = Get-FreeGB
Write-Utf8NoBom (Join-Path $evidence "disk_usage.txt") @"
Disk free before storage start : $diskBefore GiB
Disk free after verification   : $diskAfter GiB
Dataset upload                 : $(if ($SkipDatasetUpload) { 'skipped (storage-only phase)' } else { 'performed' })
"@

$liveMatch = [regex]::Match(($report -join "`n"), "Live datanodes \((\d+)\)")
$live = if ($liveMatch.Success) { [int]$liveMatch.Groups[1].Value } else { 0 }
$summary = [ordered]@{
    generated_at_utc   = [DateTime]::UtcNow.ToString("o")
    command            = "scripts/20_start_storage.ps1" + $(if ($SkipDatasetUpload) { " -SkipDatasetUpload" } else { "" }) + $(if ($SkipSparkSmoke) { " -SkipSparkSmoke" } else { "" })
    namenode           = $namenode
    live_datanodes     = $live
    expected_datanodes = 3
    replication_factor = 3
    smoke_path         = $hdfsSmoke
    smoke_content_match = $match
    spark_read_ok      = $sparkReadOk
    spark_write_ok     = $sparkWriteOk
    dataset_upload     = if ($SkipDatasetUpload) { "skipped" } else { "performed" }
    disk_before_gib    = $diskBefore
    disk_after_gib     = $diskAfter
}
Write-Utf8NoBom (Join-Path $evidence "verification_summary.json") ($summary | ConvertTo-Json -Depth 4)

Write-Host $listing
Write-Note "Live DataNodes: $live/3; smoke content match: $match"
Write-Note "HDFS evidence written to $evidence"
