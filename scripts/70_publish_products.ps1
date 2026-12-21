# Publish and independently read back the four official T07 data products.
# Uses only host Python/PyArrow and lightweight HDFS CLI calls; it never starts
# Spark, Kafka, or Flink and never prunes/removes Docker volumes.
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$PublisherArgs = @()
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
Assert-DiskHeadroom -MinimumGB 8.0
$os = Get-CimInstance Win32_OperatingSystem
$freeRam = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
Write-Step "Publishing and verifying the four T07 products (host free RAM: $freeRam GiB; no Spark/Kafka/Flink started)"
$evidence = Join-Path $ProjectRoot "evidence\AC07"
New-Item -ItemType Directory -Force $evidence | Out-Null

$arguments = @("-m", "src.products.publish") + $PublisherArgs
Push-Location $ProjectRoot
try {
    # Capture both streams so Python logging on stderr is recorded cleanly
    # rather than becoming a terminating PowerShell NativeCommandError.
    $output = Invoke-CapturedNative $python $arguments
    $publishExit = $script:LastNativeExit
} finally {
    Pop-Location
}
$runLog = Join-Path $evidence "publish_cli_output.log"
Write-Utf8NoBom $runLog ($output + "`n")
if ($output) { Write-Host $output }
if ($publishExit -ne 0) {
    throw "python -m src.products.publish failed with exit code $publishExit; see $runLog"
}

$log = Join-Path $ProjectRoot "outputs\logs\publish.log"
if (Test-Path $log) {
    Copy-Item $log (Join-Path $evidence "publish.log") -Force
}
Write-Note "Publication logs, catalogue, per-product reports, and independent read-back evidence are in evidence/AC07"
exit 0
