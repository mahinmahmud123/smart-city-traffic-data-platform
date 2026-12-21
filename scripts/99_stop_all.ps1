# Stop project containers. Volumes and data are preserved.
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

Write-Step "Stopping all SCTP containers (volumes preserved)"
Invoke-Compose -Arguments @("--profile", "batch", "--profile", "streaming", "--profile", "dashboard", "stop")

Write-Step "Remaining project containers"
docker ps -a --filter "name=sctp-student" --format "{{.Names}}  {{.Status}}"
Write-Note "Named volumes hdfs_*, kafka_data, flink_* were NOT removed."
Write-Note "Restart storage with scripts/20_start_storage.ps1"
