# Run automated unit and integration tests and store JUnit evidence.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$evidence = Join-Path $ProjectRoot "evidence\_tests"
New-Item -ItemType Directory -Force $evidence | Out-Null

Write-Step "Running unit tests"
Push-Location $ProjectRoot
try {
    Invoke-Host -FilePath $python -Arguments @(
        "-m", "pytest", "tests/unit",
        "--ignore=tests/unit/test_extension_graph.py",
        "--ignore=tests/unit/test_extension_discovery.py",
        "-q",
        "--junitxml", (Join-Path $evidence "unit_tests.xml")
    )
    $unitExit = $LASTEXITCODE
    Write-Step "Running integration artifact tests (skips missing artifacts explicitly)"
    Invoke-Host -FilePath $python -Arguments @(
        "-m", "pytest", "tests/integration",
        "--ignore=tests/integration/test_extension_api.py",
        "--ignore=tests/integration/test_extensions_dashboard.py",
        "-q",
        "--junitxml", (Join-Path $evidence "integration_tests.xml")
    )
} finally {
    Pop-Location
}

$summary = @(
    "SCTP automated test evidence",
    "Recorded: $((Get-Date).ToString('o'))",
    "Unit test JUnit XML: evidence/_tests/unit_tests.xml",
    "Integration test JUnit XML: evidence/_tests/integration_tests.xml"
)
$summary | Set-Content (Join-Path $evidence "README.txt") -Encoding utf8
Write-Note "Test evidence written to evidence/_tests"
