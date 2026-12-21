# X01-X03: Run extension unit/integration tests and write JUnit evidence.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Project Python not found: $python" }
$evidence = Join-Path $ProjectRoot "evidence\extensions\tests"
New-Item -ItemType Directory -Force $evidence | Out-Null

$apiListener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($apiListener) {
    Write-Note "WARNING: port 8000 is listening; API integration tests open the local Qdrant index directly and may fail if the API holds it."
}

Push-Location $ProjectRoot
try {
    Write-Step "Running extension unit tests"
    Invoke-Host -FilePath $python -Arguments @(
        "-m", "pytest",
        "tests/unit/test_extension_graph.py",
        "tests/unit/test_extension_discovery.py",
        "-q", "--junitxml", (Join-Path $evidence "unit_extensions.xml")
    )
    $unitExit = $LASTEXITCODE

    Write-Step "Running extension integration tests (API + dashboard extension pages)"
    Invoke-Host -FilePath $python -Arguments @(
        "-m", "pytest",
        "tests/integration/test_extension_api.py",
        "tests/integration/test_extensions_dashboard.py",
        "-q", "--junitxml", (Join-Path $evidence "integration_extensions.xml")
    )
    $integrationExit = $LASTEXITCODE
} finally {
    Pop-Location
}

$summary = @(
    "SCTP extension test evidence",
    "Recorded: $((Get-Date).ToString('o'))",
    "Unit extension JUnit XML: evidence/extensions/tests/unit_extensions.xml",
    "Integration extension JUnit XML: evidence/extensions/tests/integration_extensions.xml",
    "Unit exit code: $unitExit",
    "Integration exit code: $integrationExit"
)
Write-Utf8NoBom (Join-Path $evidence "README.txt") (($summary -join "`n") + "`n")
if ($unitExit -ne 0 -or $integrationExit -ne 0) { throw "Extension tests failed" }
Write-Step "Extension tests passed"
