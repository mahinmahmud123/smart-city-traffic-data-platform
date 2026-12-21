# Reproducibility and Idempotency Report (T08 / AC08)

**Project:** Smart City Traffic Data Platform (SCTP)  
**Student ID:** `231091015`  
**Submission directory:** `04-projects/231091015/`  
**Verification date:** 2026-12-16 to 2026-12-17 (Asia/Shanghai)  
**Machine-readable summary:** `evidence/AC08/rerun/idempotency_summary.json`

This report records what was actually executed for T08/AC08, what was verified
from preserved evidence, and what was blocked or not executed. It does not treat
configuration or prior runs as new execution.

**Later status note (2026-12-17):** this report is the AC08 phase record. T09/AC09
was subsequently implemented, tested, launched host-side on `127.0.0.1:8501`, and
captured with five real screenshots under `evidence/AC09/` (see
`docs/DASHBOARD_GUIDE.md` and `docs/IMPLEMENTATION_LOG.md`). The current final
acceptance matrix is **9 verified (AC01–AC09), 0 partial, 0 pending**. References
below to AC09 being partial reflect the AC08 phase snapshot only.

## 1. Scope and result

AC08 requires a **recoverable key pipeline** with **rerun and failure/restart
evidence**. The verified result is:

| Area | Result |
|---|---|
| Idempotent ingestion reruns | **2/2 passed** (`run01`, `run02`) |
| Source files re-downloaded | **No**; all four sources reused |
| Four official products preserved | **Yes**, byte-identical to baseline |
| Streaming staging and catalogue | **Unchanged** |
| HDFS health after reruns | **HEALTHY**, 3 live DataNodes, 0 missing/corrupt blocks |
| Publication idempotency | **Passed** read-only; no HDFS writes, no `--replace-existing` |
| Streaming recovery | **Passed** (savepoint, outage, resume, duplicate routing) |
| Deployment shutdown/startup | **2 cycles passed** for HDFS storage |
| Spark/Flink heavy profiles | **BLOCKED** by host RAM guard |
| Acceptance matrix at AC08 completion | **8 verified (AC01–AC08), 1 partial (AC09), 0 pending** |
| Current final acceptance (after 2026-12-17 T09) | **9 verified (AC01–AC09), 0 partial, 0 pending** |

AC08 is marked **COMPLETED / verified** because the rerun evidence, recovery
evidence, and deployment persistence evidence all exist and pass. At AC08
completion AC09 was partial because the dashboard had not yet been implemented or
captured; AC09 was completed separately in the 2026-12-17 T09 phase.

## 2. Response to the 17 requested points

### Point 1 — Work only inside the official project root

All changes and evidence were produced inside
`04-projects/231091015/`. The course reference material, sibling projects,
`presentation_source_pack`, `code-dispatch.html`, and container-yard files were
read-only or untouched. No commit or push was made.

### Point 2 — Preserve prior AC01–AC07 work, products, volumes, and evidence

The four official HDFS products, the seven named Docker volumes, the nine
evidence directories, contracts, configuration, Spark/Kafka/Flink modules,
checkpoints, tests, and documentation were preserved. No cleanup or destructive
command was repeated. No duplicate README was created.

### Point 3 — Respect resource and safety guards

The baseline resource preflight recorded **0.88 GiB host available RAM** and
**18.29 GiB free disk**. The disk guard passed; the host RAM guard for heavy
workloads (1.5 GiB) did not. No Spark/Flink heavy workload was started in this
phase. The forbidden commands (`docker system prune`, `docker volume prune`,
`docker compose down -v`, `git reset --hard`, `git clean -fd`) were not used.

### Point 4 — Capture a complete “before” snapshot

`evidence/AC08/rerun/before/` contains 15 files captured at
`2026-12-16T12:37:42Z`, including:

- Git status and Docker container/volume/image status;
- NameNode health, three DataNodes, replication, `/gold/products` fsck;
- four product listings, exact file hashes, dataset SHA-256, row counts,
  schemas, metadata, Parquet read-back, and contract/business checks;
- source hashes and manifest integrity;
- acceptance matrix and resource preflight.

Baseline products:

| Product | Rows | Files | Dataset SHA-256 | Checks |
|---|---:|---:|---|---|
| `traffic_hourly_v1` | 40,565 | 2 | `58b7cabc009a45bd42605ad856fd8c254e73714658e5c3b7aec41ed45c881748` | 15/15 |
| `traffic_features_v1` | 40,565 | 3 | `45bbdf3d0bfdb31289cfbea604b158da7607c930810b172f6f8b04c8cf556e61` | 19/19 |
| `road_image_manifest_v1` | 7,481 | 2 | `793cd6fa8fc32e9fb1c3ed90e9de66afeb9aac21911bef176545494fd63969e7` | 23/23 |
| `traffic_window_metrics_v1` | 13,000 | 2 | `c5e8855633dee53fab46d2580338c8371edf1539002eba124af6859a67ede44b` | 24/24 |

### Point 5 — Execute the official idempotency workflow

`scripts/58_rerun_idempotency.ps1` was executed twice with the default
resource-light mode. Each run created a separate directory
(`runs/run01`, `runs/run02`) and did not overwrite the baseline.

| Run | Started (UTC) | Finished (UTC) | Exit | Result |
|---|---|---|---:|---|
| `run01` | 2026-12-16T12:41:13Z | 2026-12-16T12:44:09Z | 0 | passed |
| `run02` | 2026-12-16T12:44:25Z | 2026-12-16T12:47:26Z | 0 | passed |

Each run executed real ingestion for `uci,open_meteo,tlc,kitti`, then captured
a read-only HDFS/product snapshot and comparison.

### Point 6 — Prove sources were reused, not re-downloaded

Both runs logged reuse of the UCI ZIP, TLC Parquet, and KITTI label ZIP;
Open-Meteo used the persisted archive with `response_status=reused`; the
optional KITTI development kit was not retried after the prior manifest
recorded `devkit_available=false`.

Source file hashes were identical before and after each run, and across runs.
Evidence: `runs/run01/source_hashes_before.txt`,
`source_hashes_after.txt`, `ingestion_cli_output.log`, and the same files for
`run02`.

### Point 7 — Preserve manifests and provenance semantics

Manifest JSON bytes changed because retrieval/profiling timestamps were
regenerated, which is expected. The stable document fields and every recorded
source file hash were unchanged. The cross-source inventory remained four
sources.

Evidence: `evidence/AC08/rerun/before/manifest_integrity.json`,
`runs/runNN/comparison.json` (`manifests` and `source_inventory_unchanged`).

### Point 8 — Verify deduplication behavior

Existing verified batch evidence reconciles all inputs:

- UCI: `48,204 = 40,565 accepted + 10 invalid + 7,629 duplicate road-hours`;
- TLC: `2,964,624 = 2,926,120 accepted + 38,371 invalid + 133 duplicates`;
- weather: `52,560 = 52,560 valid + 0 invalid`.

Streaming recovery evidence proves savepoint-restored keyed dedupe state: a
re-sent already-processed event was routed to `traffic.events.duplicate`, not
re-emitted. Final streaming accounting remains
`13,009 = 5 invalid + 2 duplicate + 1 late + 13,000 contributing`, plus one
documented open-tail event.

The heavy Spark batch itself was not rerun in this phase; the report labels that
as **BLOCKED**, not as a new execution. Sources:
`outputs/reports/spark_batch_summary.json`,
`evidence/AC08/recovery/recovery_verification.json`.

### Point 9 — Verify the four products after rerun

For both runs, every product matched the baseline on:

- file list and exact file SHA-256;
- dataset content SHA-256;
- record count;
- schema columns/types;
- metadata JSON hash and storage hash;
- independent Parquet read-back;
- contract validation (0 failed rows);
- business checks.

| Product | Run 1 preserved | Run 2 preserved | Checks after |
|---|---|---|---|
| `traffic_hourly_v1` | yes | yes | 15/15 |
| `traffic_features_v1` | yes | yes | 19/19 |
| `road_image_manifest_v1` | yes | yes | 23/23 |
| `traffic_window_metrics_v1` | yes | yes | 24/24 |

### Point 10 — Verify HDFS health and staging integrity

After each rerun, `/gold/products` `fsck` was **HEALTHY**, with 48 files,
average block replication **3.0**, **0 missing** and **0 corrupt** blocks, and
three live DataNodes. The streaming staging Parquet SHA-256 remained
`b94a30c8b280b5e2031f88a37b44d4a761d89470e6c85fe7f2aa5810994594bb`, matching
the expected T04 staging file. Bronze checksums and the product catalogue were
unchanged.

### Point 11 — Verify publication idempotency without mutation

`publication-check` rebuilt `road_image_manifest_v1` locally, compared the
streaming staging Parquet, and exercised the publisher decision logic read-only:

- identical existing/incoming content → `unchanged_existing_identical`;
- differing content without replacement → `PublicationConflictError`;
- explicit replacement was recorded as a decision but **not executed**;
- `hdfs_writes_performed=false`, `replace_existing_used=false`.

Evidence: `evidence/AC08/rerun/publication_idempotency_check.json`.

### Point 12 — Produce a complete idempotency summary

`evidence/AC08/rerun/idempotency_summary.json` aggregates both runs, the
baseline and latest product states, dedup behavior, resource guard, publication
check, deployment verification, acceptance matrix, and before-vs-final
comparison. Key summary fields:

- `run_count=2`;
- `all_runs_passed=true`;
- `source_files_unchanged_across_runs=true`;
- `manifests_stable_fields_unchanged_and_source_hashes_verified=true`;
- `four_products_preserved_byte_identical=true`;
- `publication_idempotency_check_passed=true`;
- `publication_hdfs_writes_performed=false`;
- `replace_existing_used=false`;
- `baseline_vs_final_passed=true`.

### Point 13 — Validate deployment configuration and images

`docker compose -f compose.yaml -f compose.lowmem.yaml --profile batch
--profile streaming --profile dashboard config --quiet` returned exit code 0.
All six runtime images were present locally. Profile and memory-cap semantics
were inspected statically and are labelled **CONFIGURATION VERIFIED ONLY**.

Evidence: `compose_config_check.txt`, `images_present.txt`,
`deployment_verification.json`.

### Point 14 — Execute the first shutdown/startup cycle

`scripts/99_stop_all.ps1` stopped all project containers; all seven named
volumes remained. `scripts/20_start_storage.ps1 -SkipDatasetUpload
-SkipSparkSmoke -EvidenceDir .../cycle1` then started HDFS with **3/3 live
DataNodes** and a byte-identical smoke read-back (exit 0). A read-only snapshot
and baseline comparison passed (`cycle1_comparison.json`).

### Point 15 — Execute the second shutdown/startup cycle and prove persistence

The same shutdown/startup sequence was repeated as `cycle2`. Again all seven
volumes remained, HDFS returned with 3/3 DataNodes, the smoke content matched,
and `cycle2_comparison.json` reported `all_passed=true`. Product hashes, counts,
schemas, metadata, contracts, staging, catalogue, and Bronze checksums were
unchanged across both restarts.

### Point 16 — Record heavy-workflow and out-of-scope status honestly

| Check | Status |
|---|---|
| Compose configuration | **EXECUTED AND VERIFIED** |
| Image availability | **EXECUTED AND VERIFIED** |
| Profile/memory semantics | **CONFIGURATION VERIFIED ONLY** |
| Shutdown/startup cycles 1 and 2 | **EXECUTED AND VERIFIED** |
| Product integrity after each restart | **EXECUTED AND VERIFIED** |
| Volume persistence | **EXECUTED AND VERIFIED** |
| Spark batch profile startup/rerun | **BLOCKED** (host RAM 0.88 GiB < 1.5 GiB) |
| Kafka/Flink streaming profile startup/rerun | **BLOCKED** (same RAM guard) |
| Dashboard profile startup/screenshot | **NOT EXECUTED** in AC08 phase; T09 host-side dashboard **EXECUTED AND VERIFIED** on 2026-12-17 (`evidence/AC09/`), Compose dashboard container remains not executed |
| Full image rebuild | **NOT EXECUTED** (existing images reused) |

`evidence/AC08/rerun/deployment/deployment_verification.json` contains 9
executed-and-verified checks, 1 configuration-only check, 2 blocked checks, and
2 not-executed checks.

### Point 17 — Update tests, acceptance, and documentation to match evidence

At AC08 completion, `python -m src.quality.acceptance` reported **8 verified
(AC01–AC08), 1 partial (AC09), 0 pending**. AC08 verification requires the rerun
summary with at least two passing runs, preserved products, a passing
publication check, and a passing baseline-vs-final comparison. Documentation was
updated to mark AC08 completed and AC09 partial; no T09 work was started in that
phase. After the 2026-12-17 T09 phase, `python -m src.quality.acceptance` reports
**9 verified (AC01–AC09), 0 pending** (exit 0).

## 3. Before-vs-final comparison

`evidence/AC08/rerun/before_vs_final_comparison.json` reports:

- `all_passed=true`;
- `source_files_unchanged=true`;
- all four products `preserved=true`;
- `hdfs_healthy_after=true`.

The final product state is identical to the baseline. No product data file was
rewritten or deleted.

## 4. Recovery evidence (existing, verified)

The AC08 recovery subset was executed during T04 and is preserved under
`evidence/AC08/recovery/` (mirrored from `evidence/AC04/recovery/`):

- savepoint `file:/opt/flink/savepoints/savepoint-c892b1-9092837b660a`;
- initial job cancelled;
- Kafka stopped; producer failed with `NoBrokersAvailable` and exit 1;
- 1,000 genuine backfill events produced while Flink was down;
- resume from savepoint as job `049035e1da3623744202a5f80b108105`;
- re-sent processed event routed to the duplicate topic;
- `recovery_verification.json` `passed=true`.

This recovery evidence was not re-executed in the deployment phase; it is
labelled as preserved prior execution, not new execution.

## 5. Resource and safety record

| Item | Observed |
|---|---|
| Baseline host available RAM | 0.88 GiB |
| Host RAM guard | 1.5 GiB — **not passed** |
| Baseline free disk | 18.29 GiB |
| Disk guard | 8 GiB — passed |
| Docker VM memory | 3.78 GiB |
| Named volumes | 7, preserved across both cycles |
| Destructive commands used | none |
| Product overwrite / `--replace-existing` | none |

The disk free value declined to about 17.06 GiB by cycle 2 but remained well
above the 8 GiB guard.

## 6. Commands actually executed

```powershell
# Idempotent reruns (twice)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/58_rerun_idempotency.ps1

# Acceptance matrix
.\.venv\Scripts\python.exe -m src.quality.acceptance

# Deployment configuration
docker compose -f compose.yaml -f compose.lowmem.yaml `
  --profile batch --profile streaming --profile dashboard config --quiet

# Cycle 1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/99_stop_all.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/20_start_storage.ps1 `
  -SkipDatasetUpload -SkipSparkSmoke `
  -EvidenceDir evidence/AC08/rerun/deployment/cycle1
.\.venv\Scripts\python.exe -m src.quality.rerun_verification snapshot `
  --output-dir evidence/AC08/rerun/deployment/cycle1_after --label deployment-cycle1
.\.venv\Scripts\python.exe -m src.quality.rerun_verification compare `
  --before evidence/AC08/rerun/before/snapshot.json `
  --after evidence/AC08/rerun/deployment/cycle1_after/snapshot.json `
  --output evidence/AC08/rerun/deployment/cycle1_comparison.json

# Cycle 2 repeated with cycle2 paths, then finalize
.\.venv\Scripts\python.exe -m src.quality.rerun_verification finalize `
  --rerun-dir evidence/AC08/rerun
```

## 7. Evidence map

| Evidence | Content |
|---|---|
| `evidence/AC08/rerun/before/` | Complete pre-rerun baseline |
| `evidence/AC08/rerun/runs/run01/` | First rerun logs, hashes, after snapshot, comparison |
| `evidence/AC08/rerun/runs/run02/` | Second rerun logs, hashes, after snapshot, comparison |
| `evidence/AC08/rerun/after/` | Latest read-only product snapshot |
| `evidence/AC08/rerun/before_vs_final_comparison.json` | Baseline vs final equality |
| `evidence/AC08/rerun/publication_idempotency_check.json` | Read-only publication decisions |
| `evidence/AC08/rerun/idempotency_summary.json` | Aggregated AC08 summary |
| `evidence/AC08/rerun/deployment/` | Compose check, images, two cycles, deployment summary |
| `evidence/AC08/recovery/` | Savepoint/outage/resume/duplicate recovery proof |

## 8. Limitations and boundaries

- The heavy Spark batch and Kafka/Flink streaming jobs were not rerun in this
  phase because the host RAM guard failed. Their previously verified evidence
  is preserved, and the report does not claim a new heavy execution.
- At AC08 completion AC09/T09 dashboard execution and screenshot were open;
  they were completed on 2026-12-17 (host-side dashboard, five real screenshots,
  14/14 report checks) and AC09 is now verified.
- KITTI remains metadata-only by design; this is documented in
  `evidence/AC07/kitti_limitations.json`.
- The Kafka sink remains at-least-once; no end-to-end exactly-once claim is made.
- No commit or push was performed.
