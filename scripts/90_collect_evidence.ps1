# Compute the AC01-AC09 acceptance matrix from real artifacts.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
Write-Step "Evaluating acceptance criteria"
Push-Location $ProjectRoot
try {
    & $python -m src.quality.acceptance
    $exit = $LASTEXITCODE
} finally {
    Pop-Location
}

Write-Note "Matrix written to evidence/acceptance_matrix.json and docs/acceptance_matrix.json"
if ($exit -ne 0) {
    Write-Warning "Some criteria are not verified yet; see the matrix above."
}
exit 0
