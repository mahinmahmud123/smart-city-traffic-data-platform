# Rerun the pipeline idempotently and record the evidence (AC08).
#
# The default run is resource-light: it re-runs multi-source ingestion on host
# Python (all sources must be reused, not re-downloaded), captures a complete
# read-only baseline/after snapshot of HDFS products and manifests, verifies
# before/after equality and Parquet contracts, and checks publication idempotency
# without writing to HDFS or using --replace-existing.
#
# -Full additionally re-runs the Spark batch in t03 mode only when the host RAM
# and disk guards pass; its evidence is isolated under the run directory and the
# Spark profile is stopped afterwards. It never overwrites official products.
param(
    [switch]$Full,
    [string]$RunLabel = ""
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"

$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$evidence = Join-Path $ProjectRoot "evidence\AC08\rerun"
New-Item -ItemType Directory -Force $evidence | Out-Null
$baselineDir = Join-Path $evidence "before"

function Get-ManifestHashes {
    Get-ChildItem (Join-Path $ProjectRoot "data\manifests") -Filter "*.json" |
        Sort-Object Name |
        ForEach-Object { "$($_.Name)  $((Get-FileHash $_.FullName -Algorithm SHA256).Hash)" }
}

function Get-SourceHashes {
    Get-ChildItem (Join-Path $ProjectRoot "data\raw") -Recurse -File |
        Where-Object { $_.Extension -in ".csv", ".parquet", ".zip", ".json" } |
        Sort-Object FullName |
        ForEach-Object { "$($_.FullName.Substring($ProjectRoot.Length+1))  $((Get-FileHash $_.FullName -Algorithm SHA256).Hash)" }
}

Assert-DiskHeadroom -MinimumGB 8
$osInfo = Get-CimInstance Win32_OperatingSystem
$hostFreeRam = [math]::Round($osInfo.FreePhysicalMemory / 1MB, 2)
Write-Note "Host free physical RAM: $hostFreeRam GiB; Docker VM: $(Get-DockerVmMemoryGB) GiB"

if ($Full) {
    if ($hostFreeRam -lt 1.5) {
        $guardRecord = [ordered]@{
            generated_at_utc = [DateTime]::UtcNow.ToString("o")
            requested          = "scripts/58_rerun_idempotency.ps1 -Full"
            status             = "BLOCKED"
            reason             = "Host free physical RAM below the 1.5 GiB resource guard; Spark/Flink workloads must not be started."
            host_free_ram_gib  = $hostFreeRam
            host_ram_guard_gib = 1.5
        }
        Write-Utf8NoBom (Join-Path $evidence "full_rerun_guard.json") ($guardRecord | ConvertTo-Json -Depth 5)
        throw "Resource guard blocked -Full: host free RAM $hostFreeRam GiB is below 1.5 GiB."
    }
    $sparkRunning = Invoke-CapturedNative "docker" @("ps", "--filter", "name=sctp-student-spark", "--format", "{{.Names}}")
    if ($sparkRunning.Trim()) {
        throw "Spark containers are already running; stop other heavy workloads before -Full."
    }
    $flinkRunning = Invoke-CapturedNative "docker" @("ps", "--filter", "name=sctp-student-flink", "--format", "{{.Names}}")
    $kafkaRunning = Invoke-CapturedNative "docker" @("ps", "--filter", "name=sctp-student-kafka", "--format", "{{.Names}}")
    if ($flinkRunning.Trim() -or $kafkaRunning.Trim()) {
        throw "Streaming containers are already running; stop them before -Full."
    }
}

if (-not (Test-Path (Join-Path $baselineDir "snapshot.json"))) {
    Write-Step "Capturing complete baseline snapshot before the rerun"
    Invoke-Host -FilePath $python -Arguments @(
        "-m", "src.quality.rerun_verification", "snapshot",
        "--output-dir", $baselineDir, "--label", "before"
    )
} else {
    Write-Note "Preserving existing baseline snapshot at evidence/AC08/rerun/before"
}

$runsRoot = Join-Path $evidence "runs"
New-Item -ItemType Directory -Force $runsRoot | Out-Null
if ($RunLabel) {
    $runName = $RunLabel
    if (Test-Path (Join-Path $runsRoot $runName)) {
        throw "Run label '$runName' already exists; refusing to overwrite prior evidence."
    }
} else {
    $nextIndex = 1
    while ($true) {
        $candidate = "run{0:D2}" -f $nextIndex
        if (-not (Test-Path (Join-Path $runsRoot $candidate))) { $runName = $candidate; break }
        $nextIndex++
    }
}
$runDir = Join-Path $runsRoot $runName
New-Item -ItemType Directory -Force $runDir | Out-Null
Write-Step "Starting AC08 idempotent rerun $runName"

$startedAt = [DateTime]::UtcNow.ToString("o")
$diskStart = Get-FreeGB
$runError = $null
$manifestBefore = @()
$manifestAfter = @()
$sourceBefore = @()
$sourceAfter = @()
$sourceChanged = $true
$manifestChanged = $true
$ingestionExit = -1
$ingestionOutputLog = Join-Path $runDir "ingestion_cli_output.log"
$ingestionOutputLogHash = $null
$ingestionLogHash = $null
$reuseConfirmed = $false
$reuseEvidence = $null
$compareExit = -1
$pubExit = -1
$afterDir = Join-Path $runDir "after"
$comparisonPath = Join-Path $runDir "comparison.json"
$pubCheckPath = Join-Path $runDir "publication_idempotency_check.json"

try {
    Write-Step "Recording source and manifest hashes before rerun"
    $manifestBefore = @(Get-ManifestHashes)
    $sourceBefore = @(Get-SourceHashes)
    Write-Utf8NoBom (Join-Path $runDir "hashes_before.txt") (($manifestBefore -join "`n") + "`n")
    Write-Utf8NoBom (Join-Path $runDir "source_hashes_before.txt") (($sourceBefore -join "`n") + "`n")

    Write-Step "Re-running ingestion (must reuse existing files)"
    Push-Location $ProjectRoot
    try {
        $ingestionOutput = Invoke-CapturedNative $python @(
            "-m", "src.ingestion.run_ingestion",
            "--sources", "uci,open_meteo,tlc,kitti"
        )
        $ingestionExit = $script:LastNativeExit
    } finally {
        Pop-Location
    }
    Write-Utf8NoBom $ingestionOutputLog (($ingestionOutput -replace "`r`n", "`n") + "`n")
    $ingestionOutputLogHash = (Get-FileHash $ingestionOutputLog -Algorithm SHA256).Hash.ToLower()
    $ingestionLogPath = Join-Path $ProjectRoot "outputs\logs\ingestion.log"
    if (Test-Path $ingestionLogPath) {
        $ingestionLogHash = (Get-FileHash $ingestionLogPath -Algorithm SHA256).Hash.ToLower()
        Copy-Item $ingestionLogPath (Join-Path $runDir "ingestion_log_tail_snapshot.log") -Force
    }
    if ($ingestionOutput) { Write-Host $ingestionOutput }

    $manifestAfter = @(Get-ManifestHashes)
    $sourceAfter = @(Get-SourceHashes)
    Write-Utf8NoBom (Join-Path $runDir "hashes_after.txt") (($manifestAfter -join "`n") + "`n")
    Write-Utf8NoBom (Join-Path $runDir "source_hashes_after.txt") (($sourceAfter -join "`n") + "`n")

    $sourceChanged = (@(Compare-Object -ReferenceObject $sourceBefore -DifferenceObject $sourceAfter).Count -gt 0)
    $manifestChanged = (@(Compare-Object -ReferenceObject $manifestBefore -DifferenceObject $manifestAfter).Count -gt 0)

    $reuseText = (($ingestionOutput -split "`r?`n") | Where-Object { $_ -match '"message": "reusing existing file"' }) -join "`n"
    $openMeteoManifestPath = Join-Path $ProjectRoot "data\manifests\open_meteo_archive.manifest.json"
    $openMeteoReused = $false
    if (Test-Path $openMeteoManifestPath) {
        $openMeteoManifest = Get-Content $openMeteoManifestPath -Raw | ConvertFrom-Json
        $openMeteoReused = ($openMeteoManifest.response_status -eq "reused")
    }
    $uciReused = [bool]($reuseText -match 'metro_interstate_traffic_volume\.zip')
    $tlcReused = [bool]($reuseText -match 'yellow_tripdata_2024-01\.parquet')
    $kittiLabelsReused = [bool]($reuseText -match 'data_object_label_2\.zip')
    $kittiDevkitNotRetried = [bool]($ingestionOutput -match 'optional KITTI development kit not retried')
    $reuseConfirmed = $uciReused -and $tlcReused -and $kittiLabelsReused -and $openMeteoReused -and $kittiDevkitNotRetried
    $reuseEvidence = [ordered]@{
        uci_zip_reused                  = $uciReused
        open_meteo_response_reused      = $openMeteoReused
        tlc_parquet_reused              = $tlcReused
        kitti_labels_zip_reused         = $kittiLabelsReused
        kitti_optional_devkit_not_retried = $kittiDevkitNotRetried
        reusing_existing_file_log_events = @(($reuseText -split "`n") | Where-Object { $_.Trim() }).Count
    }

    if ($ingestionExit -ne 0) {
        throw "Ingestion rerun failed with exit code $ingestionExit (see runs/$runName/ingestion_cli_output.log)."
    }
    if ($sourceChanged) {
        throw "Source bytes changed during the ingestion rerun; idempotency is broken (see evidence/AC08/rerun)."
    }
    if (-not $reuseConfirmed) {
        throw "Source reuse evidence is incomplete for $runName; see source_reuse_evidence."
    }

    Write-Step "Capturing read-only after snapshot and verifying four HDFS products"
    Invoke-Host -FilePath $python -Arguments @(
        "-m", "src.quality.rerun_verification", "snapshot",
        "--output-dir", $afterDir, "--label", "$runName-after"
    )
    $latestAfter = Join-Path $evidence "after"
    New-Item -ItemType Directory -Force $latestAfter | Out-Null
    Get-ChildItem -LiteralPath $afterDir -File | Copy-Item -Destination $latestAfter -Force

    Write-Step "Comparing baseline and after snapshots"
    $compareArgs = @(
        "-m", "src.quality.rerun_verification", "compare",
        "--before", (Join-Path $baselineDir "snapshot.json"),
        "--after", (Join-Path $afterDir "snapshot.json"),
        "--output", $comparisonPath
    )
    if ($Full) { $compareArgs += "--full-mode" }
    $compareOutput = Invoke-CapturedNative $python $compareArgs
    $compareExit = $script:LastNativeExit
    Write-Utf8NoBom (Join-Path $runDir "comparison_cli_output.log") (($compareOutput -replace "`r`n", "`n") + "`n")
    if ($compareOutput) { Write-Host $compareOutput }
    if ($compareExit -ne 0) {
        throw "Before/after snapshot comparison failed (see runs/$runName/comparison.json)."
    }

    Write-Step "Checking publication idempotency read-only (no --replace-existing, no HDFS writes)"
    $pubOutput = Invoke-CapturedNative $python @(
        "-m", "src.quality.rerun_verification", "publication-check",
        "--snapshot", (Join-Path $afterDir "snapshot.json"),
        "--output", $pubCheckPath
    )
    $pubExit = $script:LastNativeExit
    Write-Utf8NoBom (Join-Path $runDir "publication_check_cli_output.log") (($pubOutput -replace "`r`n", "`n") + "`n")
    if ($pubOutput) { Write-Host $pubOutput }
    if ($pubExit -ne 0) {
        throw "Read-only publication idempotency check failed (see runs/$runName/publication_idempotency_check.json)."
    }
    Copy-Item $pubCheckPath (Join-Path $evidence "publication_idempotency_check.json") -Force

    if ($Full) {
        Write-Step "Full rerun requested: re-running Spark batch in isolated t03 mode"
        $batchEvidence = Join-Path $runDir "batch"
        try {
            & (Join-Path $PSScriptRoot "30_run_batch.ps1") -Mode t03 -EvidenceDir $batchEvidence
            Copy-Item (Join-Path $ProjectRoot "outputs\reports\spark_batch_summary.json") `
                (Join-Path $runDir "batch_rerun_summary.json") -Force
        } finally {
            & (Join-Path $PSScriptRoot "45_stop_batch.ps1")
        }
    }
} catch {
    $runError = $_.Exception.Message
} finally {
    $manifestChangedNow = $manifestChanged
    $sourceChangedNow = $sourceChanged
    $sourceChanged = $sourceChangedNow
    if ($manifestBefore.Count -gt 0) {
        Write-Utf8NoBom (Join-Path $evidence "hashes_before.txt") (($manifestBefore -join "`n") + "`n")
        Write-Utf8NoBom (Join-Path $evidence "source_hashes_before.txt") (($sourceBefore -join "`n") + "`n")
    }
    if ($manifestAfter.Count -gt 0) {
        Write-Utf8NoBom (Join-Path $evidence "hashes_after.txt") (($manifestAfter -join "`n") + "`n")
        Write-Utf8NoBom (Join-Path $evidence "source_hashes_after.txt") (($sourceAfter -join "`n") + "`n")
    }
    $comparisonSummary = @(
        "Idempotent ingestion rerun ($runName)",
        "Recorded: $([DateTime]::UtcNow.ToString('o'))",
        "",
        "Ingestion exit code: $ingestionExit",
        "Source bytes changed: $(if ($sourceChangedNow) { 'YES (FAIL)' } else { 'NO' })",
        "Source reuse confirmed: $reuseConfirmed",
        "Manifest hashes changed: $(if ($manifestChangedNow) { 'YES - expected: manifests are regenerated with fresh retrieval/profiling timestamps; the recorded source hashes inside them are unchanged' } else { 'NO' })",
        "Before/after snapshot comparison exit code: $compareExit",
        "Read-only publication idempotency check exit code: $pubExit",
        "Run error: $(if ($runError) { $runError } else { 'none' })",
        "Spark batch writes use mode('overwrite') for Silver/Gold paths; official four products are never overwritten by this workflow."
    )
    Write-Utf8NoBom (Join-Path $evidence "ingestion_rerun.txt") (($comparisonSummary -join "`n") + "`n")
    Write-Utf8NoBom (Join-Path $runDir "ingestion_rerun.txt") (($comparisonSummary -join "`n") + "`n")

    $finishedAt = [DateTime]::UtcNow.ToString("o")
    $runRecord = [ordered]@{
        run_id                        = $runName
        started_at_utc                = $startedAt
        finished_at_utc               = $finishedAt
        command                       = "powershell -NoProfile -ExecutionPolicy Bypass -File scripts/58_rerun_idempotency.ps1" + $(if ($Full) { " -Full" } else { "" })
        full_mode                     = [bool]$Full
        host_free_ram_gib_start       = $hostFreeRam
        disk_free_gib_start           = $diskStart
        disk_free_gib_end             = Get-FreeGB
        ingestion_sources             = "uci,open_meteo,tlc,kitti"
        ingestion_exit_code           = $ingestionExit
        ingestion_output_log          = "runs/$runName/ingestion_cli_output.log"
        ingestion_output_log_sha256   = $ingestionOutputLogHash
        ingestion_log_sha256          = $ingestionLogHash
        source_hashes_changed         = $sourceChangedNow
        manifest_bytes_changed        = $manifestChangedNow
        source_reuse_confirmed        = $reuseConfirmed
        source_reuse_evidence         = $reuseEvidence
        after_snapshot_directory      = "runs/$runName/after"
        comparison_file               = "runs/$runName/comparison.json"
        comparison_cli_exit_code      = $compareExit
        publication_idempotency_check_file = "runs/$runName/publication_idempotency_check.json"
        publication_check_exit_code   = $pubExit
        exit_code                     = if ($runError) { 1 } else { 0 }
        error                         = $runError
        all_passed                    = (-not $runError) -and (-not $sourceChangedNow) -and ($compareExit -eq 0) -and ($pubExit -eq 0)
    }
    Write-Utf8NoBom (Join-Path $runDir "run.json") ($runRecord | ConvertTo-Json -Depth 8)
    $comparisonSummary | Write-Host
}

if ($runError) {
    throw $runError
}

Write-Step "Finalizing AC08 summary"
Invoke-Host -FilePath $python -Arguments @(
    "-m", "src.quality.rerun_verification", "finalize",
    "--rerun-dir", $evidence
)
Write-Note "Rerun evidence written to evidence/AC08/rerun (run $runName)"
