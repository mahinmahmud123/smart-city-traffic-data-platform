# Acquire the four official sources and record provenance manifests.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Virtual environment missing. Create it with: python -m venv .venv" }

Assert-DiskHeadroom -MinimumGB 8

$evidence = Join-Path $ProjectRoot "evidence\AC01"
New-Item -ItemType Directory -Force $evidence | Out-Null
Write-Step "Acquiring UCI, Open-Meteo, NYC TLC, and KITTI metadata"
Push-Location $ProjectRoot
try {
    $output = Invoke-CapturedNative $python @("-m", "src.ingestion.run_ingestion", "--sources", "uci,open_meteo,tlc,kitti")
    $code = $script:LastNativeExit
    $output | Set-Content (Join-Path $evidence "acquisition.log") -Encoding utf8
    $output | Write-Host
    if ($code -ne 0) { throw "Ingestion failed with exit code $code; see evidence/AC01/acquisition.log" }
} finally {
    Pop-Location
}

Copy-Item (Join-Path $ProjectRoot "data\manifests\source_inventory.json") $evidence -ErrorAction SilentlyContinue
Get-ChildItem (Join-Path $ProjectRoot "data\manifests") -Filter "*.manifest.json" |
    ForEach-Object { Copy-Item $_.FullName $evidence }

Write-Step "Source acquisition summary"
$inventory = Get-Content (Join-Path $ProjectRoot "data\manifests\source_inventory.json") -Raw | ConvertFrom-Json
$inventory.sources | Select-Object source_id, acquisition_status, acquisition_pattern, row_count |
    Format-Table -AutoSize
Write-Note "Manifests and acquisition log copied to evidence/AC01"
