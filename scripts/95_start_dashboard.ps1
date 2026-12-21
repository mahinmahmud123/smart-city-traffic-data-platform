# Backwards-compatible launcher alias for scripts/90_run_dashboard.ps1.
param(
    [int]$Port = 8501,
    [switch]$PreflightOnly
)
$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "90_run_dashboard.ps1") -Port $Port -PreflightOnly:$PreflightOnly
