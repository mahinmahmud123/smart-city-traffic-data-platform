# Build the runtime images for HDFS, Spark, Kafka, Flink, and the dashboard.
#
# Docker Hub (registry-1.docker.io) is unreachable from this network, and the
# reachable registry mirrors throttle large blobs to roughly 40-140 KiB/s, so a
# pull-based workflow is not viable. The images are therefore assembled from the
# official Apache binary distributions on top of the locally available
# ubuntu:22.04 image. Upstream versions are unchanged:
#   Hadoop 3.5.0, Spark 4.3.0, Kafka 4.4.0, Flink 1.20.5, PyFlink 1.20.5.
#
# Run: powershell -NoProfile -ExecutionPolicy Bypass -File scripts/05_build_images.ps1
# Optional: -Only flink,dashboard   (build just the named images)
param([string[]]$Only = @())
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$images = @(
    @{ Tag = "sctp/base-jre17:1.0"; Context = "deployment/base"; Label = "base" },
    @{ Tag = "sctp/hadoop:3.5.0"; Context = "deployment/hadoop"; Label = "hadoop" },
    @{ Tag = "sctp/spark:4.3.0"; Context = "deployment/spark"; Label = "spark" },
    @{ Tag = "sctp/kafka:4.4.0"; Context = "deployment/kafka"; Label = "kafka" },
    @{ Tag = "sctp/flink:1.20.5"; Context = "deployment/flink"; Label = "flink" },
    @{ Tag = "sctp/dashboard:1.0"; Context = "deployment/streamlit"; Label = "dashboard" }
)
if ($Only.Count -gt 0) {
    $Only = @($Only | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    $images = @($images | Where-Object { $Only -contains $_.Label })
    if ($images.Count -eq 0) { throw "No matching images for -Only $($Only -join ',')" }
}

$evidence = Join-Path $ProjectRoot "evidence\_environment"
New-Item -ItemType Directory -Force $evidence | Out-Null
$log = Join-Path $evidence "image_build.log"
@(
    "Container image build log",
    "Recorded: $((Get-Date).ToString('o'))",
    "Strategy: official Apache binary distributions on ubuntu:22.04 (Docker Hub unreachable)",
    "Images: $($images.Tag -join ', ')",
    ""
) | Set-Content $log -Encoding utf8

Assert-DiskHeadroom -MinimumGB 10

foreach ($image in $images) {
    $contextPath = Join-Path $ProjectRoot $image.Context
    if (-not (Test-Path (Join-Path $contextPath "Dockerfile"))) {
        throw "Missing Dockerfile for $($image.Tag) at $contextPath"
    }
    Write-Step "Building $($image.Tag) from $($image.Context)"
    $started = Get-Date
    # Invoke-CapturedNative keeps native stderr non-terminating and returns both
    # streams; Set-Content/Add-Content keep the whole log valid UTF-8 (PS 5.1
    # Tee-Object would append UTF-16 into a UTF-8 file).
    $output = Invoke-CapturedNative "docker" @("build", "--progress=plain", "-t", $image.Tag, $contextPath)
    $exitCode = $script:LastNativeExit
    $output | Add-Content $log -Encoding utf8
    $output | Write-Host
    $elapsed = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
    if ($exitCode -ne 0) {
        "BUILD FAILED: $($image.Tag) after ${elapsed}s (exit $exitCode)" | Add-Content $log -Encoding utf8
        throw "docker build failed for $($image.Tag) (exit $exitCode); see $log"
    }
    "BUILD OK: $($image.Tag) in ${elapsed}s" | Add-Content $log -Encoding utf8
}

Write-Step "Local project images"
$summary = docker images --format "{{.Repository}}:{{.Tag}}  {{.Size}}" |
    Where-Object { $_ -match "^sctp/" }
$summary | Add-Content $log -Encoding utf8
$summary | Write-Host
"`nBuild completed: $((Get-Date).ToString('o'))" | Add-Content $log -Encoding utf8
Write-Note "Build evidence: evidence/_environment/image_build.log"
