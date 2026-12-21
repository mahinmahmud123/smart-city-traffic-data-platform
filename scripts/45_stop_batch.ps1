# Stop the batch profile before starting Kafka/Flink (4 GB Docker VM).
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

Write-Step "Stopping Spark worker and master"
Stop-Profile -Profile "batch"
docker ps --format "{{.Names}}" | Write-Host
Write-Note "Storage services remain running. Start streaming with scripts/50_start_streaming.ps1"
