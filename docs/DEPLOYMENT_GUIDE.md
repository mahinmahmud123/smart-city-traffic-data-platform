# Deployment and Startup Guide

**Project:** Smart City Traffic Data Platform (SCTP)  
**Student ID:** `231091015`  
**Submission directory:** `04-projects/231091015/`  
**Deployment verification evidence:** `evidence/AC08/rerun/deployment/`

This guide documents the reproducible deployment path from a clean host to the
four published products, and the exact restart/shutdown procedure verified for
AC08. It distinguishes commands that were actually executed from commands that
are documented but were not run under the host resource guard.

**Current state (2026-12-17):** T09/AC09 is also completed and verified; the
dashboard runs host-side via `scripts/90_run_dashboard.ps1` bound to
`127.0.0.1:8501` (no Compose dashboard container was run) with evidence in
`evidence/AC09/`. Overall acceptance is **9/9 verified**. The AC08 phase status
labels in the tables below remain a historical record of what that phase ran.

## 1. Prerequisites

| Requirement | Verified value / guidance |
|---|---|
| Operating system | Windows 11 with Docker Desktop using Linux containers |
| Docker engine | Docker Desktop; Compose v2 available as `docker compose` |
| Python | Python 3.12 in `.venv` at the project root |
| Free disk | At least **8 GiB** (the scripts abort below this guard) |
| Host RAM | Heavy profiles require **≥1.5 GiB host available RAM**; this AC08 phase observed about **0.88 GiB** at baseline, so heavy profiles were blocked |
| Docker VM memory | About **3.78 GiB** on the verified host |
| Network | Required only for initial acquisition/build; idempotent reruns reuse local files and work offline |

All commands below run from the project directory:

```powershell
cd "04-projects\231091015"
```

## 2. Compose topology and profiles

Two Compose files are always applied together:

```powershell
docker compose -f compose.yaml -f compose.lowmem.yaml <command>
```

| Profile | Services | Purpose | AC08 execution status |
|---|---|---|---|
| *(none)* | `namenode`, `datanode1`, `datanode2`, `datanode3` | HDFS storage with replication 3 | **EXECUTED AND VERIFIED** across two restart cycles |
| `batch` | `spark-master`, `spark-worker1` | Spark 4.3.0 standalone batch processing | **BLOCKED** by host RAM guard in this phase; prior full batch evidence is preserved in `evidence/AC03/` |
| `streaming` | `kafka`, `flink-jobmanager`, `flink-taskmanager` | Kafka 4.4.0 and PyFlink 1.20.5 event-time streaming | **BLOCKED** by host RAM guard in this phase; prior recovery evidence is preserved in `evidence/AC04/` and `evidence/AC08/recovery/` |
| `dashboard` | `dashboard` | Streamlit dashboard container (T09) | Compose container **NOT EXECUTED**; T09 instead ran host-side via `scripts/90_run_dashboard.ps1` and is verified in `evidence/AC09/` |

The low-memory override declares explicit caps, including NameNode `512m`,
each DataNode `300m`, Spark master `1200m`, Spark worker `1350m`, Kafka `640m`,
Flink JobManager `750m`, Flink TaskManager `1000m`, and dashboard `512m`.
Heavy profiles are intended to run **sequentially**, never Spark and Flink at
the same time.

Validate the rendered configuration without starting services:

```powershell
docker compose -f compose.yaml -f compose.lowmem.yaml `
  --profile batch --profile streaming --profile dashboard config --quiet
```

This command returned exit code `0`. Evidence:
`evidence/AC08/rerun/deployment/compose_config_check.txt`.

## 3. Images

The six project images are built from the official Apache distributions and a
shared JRE base. They are **not** pulled from Docker Hub at run time:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/05_build_images.ps1
```

Verified local images:

| Image | Size |
|---|---|
| `sctp/base-jre17:1.0` | 470 MB |
| `sctp/hadoop:3.5.0` | 2.41 GB |
| `sctp/spark:4.3.0` | 1.66 GB |
| `sctp/kafka:4.4.0` | 747 MB |
| `sctp/flink:1.20.5` | 2.58 GB |
| `sctp/dashboard:1.0` | 1.28 GB |

The AC08 deployment cycles reused these existing images. A full image rebuild
was **NOT EXECUTED** in this phase. Image presence evidence:
`evidence/AC08/rerun/deployment/images_present.txt`.

## 4. End-to-end run order

The documented production order is:

1. Environment check: `scripts/00_env_check.ps1`
2. Build images (if absent): `scripts/05_build_images.ps1`
3. Acquire sources: `scripts/10_acquire_data.ps1`
4. Start HDFS and upload Bronze: `scripts/20_start_storage.ps1`
5. Upload the batch inputs: `scripts/25_upload_bronze_t03.ps1`
6. Run Spark batch: `scripts/30_run_batch.ps1 -Mode full`
7. Run performance experiments: `scripts/40_run_benchmark.ps1`
8. Stop the batch profile: `scripts/45_stop_batch.ps1`
9. Start streaming: `scripts/50_start_streaming.ps1`
10. Replay events: `scripts/55_replay_streaming.ps1`
11. Recovery test: `scripts/56_recovery_test.ps1`
12. Idempotent rerun verification: `scripts/58_rerun_idempotency.ps1`
13. Materialize streaming metrics: `scripts/60_materialize_streaming.ps1`
14. Build the streaming summary: `scripts/65_build_streaming_summary.ps1`
15. Publish and verify products: `scripts/70_publish_products.ps1`
16. Run tests and collect evidence: `scripts/80_run_tests.ps1`, `scripts/90_collect_evidence.ps1`
17. Start dashboard host-side (T09, completed): `scripts/90_run_dashboard.ps1` (alias `scripts/95_start_dashboard.ps1`); optional capture with `.venv\Scripts\python.exe scripts\92_capture_dashboard.py`
18. Stop all containers, preserving volumes: `scripts/99_stop_all.ps1`

## 5. Storage startup (verified twice)

Start only HDFS, skip dataset upload and the Spark smoke test to stay within the
resource guard, and isolate evidence per cycle:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/20_start_storage.ps1 `
  -SkipDatasetUpload -SkipSparkSmoke `
  -EvidenceDir evidence/AC08/rerun/deployment/cycle1
```

What the command does:

- starts `namenode`, `datanode1`, `datanode2`, `datanode3`;
- waits for the NameNode and exactly three live DataNodes;
- creates the `/raw`, `/bronze`, `/silver`, `/gold` zone layout;
- uploads a small text fixture to `/raw/smoke/hello_sctp.txt` and verifies a
  byte-identical read-back;
- records DFS report, replication configuration, `fsck`, listings, Docker
  status, and disk before/after under the requested evidence directory.

Cycle 1 result: exit code `0`, **3/3 live DataNodes**, smoke content match
`true`. Cycle 2 repeated the same command with
`-EvidenceDir evidence/AC08/rerun/deployment/cycle2` and also passed.

`-SkipSparkSmoke` was necessary because the host RAM guard was not satisfied.
The previously verified Spark access proof remains at
`evidence/AC02/spark_access.json`.

## 6. Shutdown (verified twice)

Stop every project container without deleting data:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/99_stop_all.ps1
```

The script applies all profiles and runs `docker compose ... stop`. It never
runs `down -v`, `docker volume prune`, or `docker system prune`.

After each shutdown, all seven named volumes remained present:

- `sctp-student_hdfs_namenode`
- `sctp-student_hdfs_datanode1`
- `sctp-student_hdfs_datanode2`
- `sctp-student_hdfs_datanode3`
- `sctp-student_kafka_data`
- `sctp-student_flink_checkpoints`
- `sctp-student_flink_savepoints`

Evidence: `cycle1_stop.log`, `cycle1_after_stop_status.txt`,
`cycle2_stop.log`, `cycle2_after_stop_status.txt`, and
`volumes_before_cycles.txt` under `evidence/AC08/rerun/deployment/`.

## 7. Restart persistence verification

After each storage restart, a read-only snapshot downloaded the four official
products from HDFS, verified Parquet readability and contracts, and compared
the result with the AC08 baseline:

```powershell
.\.venv\Scripts\python.exe -m src.quality.rerun_verification snapshot `
  --output-dir evidence/AC08/rerun/deployment/cycle1_after `
  --label deployment-cycle1

.\.venv\Scripts\python.exe -m src.quality.rerun_verification compare `
  --before evidence/AC08/rerun/before/snapshot.json `
  --after evidence/AC08/rerun/deployment/cycle1_after/snapshot.json `
  --output evidence/AC08/rerun/deployment/cycle1_comparison.json
```

Cycle 2 uses `cycle2_after` and `cycle2_comparison.json`. Both comparisons
require:

- all four product file lists, dataset SHA-256 values, row counts, schemas,
  metadata, and contract checks equal to the baseline;
- unchanged streaming staging SHA-256;
- unchanged product catalogue;
- unchanged Bronze checksums;
- HDFS `HEALTHY` with three live DataNodes and no missing/corrupt blocks;
- the same seven named volumes.

## 8. Batch, streaming, and dashboard boundaries

The following commands are documented and supported by existing evidence, but
were **not executed in this AC08 phase** because of the resource guard:

```powershell
# Spark batch (requires ≥1.5 GiB host available RAM)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/30_run_batch.ps1 -Mode full

# Kafka/Flink streaming (requires ≥1.5 GiB host available RAM)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/50_start_streaming.ps1

# Host-side dashboard (T09; completed 2026-12-17, not part of the AC08 phase)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/90_run_dashboard.ps1
```

Status labels used in this project:

| Label | Meaning |
|---|---|
| **EXECUTED AND VERIFIED** | The command ran and its artifacts prove the claimed behavior. |
| **CONFIGURATION VERIFIED ONLY** | Static configuration renders or is inspectable, but the runtime behavior was not exercised. |
| **NOT EXECUTED** | The step is outside this phase or intentionally skipped; no success is claimed. |
| **BLOCKED** | A real resource or technical guard prevented execution. |

In this phase:

- Compose configuration, image presence, two storage shutdowns, two storage
  startups, volume persistence, and post-restart product equality are
  **EXECUTED AND VERIFIED**.
- Profile/memory-cap semantics are **CONFIGURATION VERIFIED ONLY**.
- Spark batch and Kafka/Flink streaming profile startups are **BLOCKED** by the
  host RAM guard.
- In the AC08 phase, Dashboard execution and full image rebuild were **NOT
  EXECUTED**. The T09 host-side dashboard was executed separately on 2026-12-17
  and is verified in `evidence/AC09/`; the Compose dashboard container remains
  not executed.

## 9. Resource-safe operation

- Keep at least **8 GiB** free disk; acquisition and heavy jobs check this.
- Do not start Spark and Flink/Kafka together on this host.
- Do not start heavy profiles when host available RAM is below **1.5 GiB**.
- Do not run `docker system prune`, `docker volume prune`, `docker compose down -v`,
  `git reset --hard`, or `git clean -fd`.
- Do not use `--replace-existing` on the product publisher without an explicit
  review and archive decision; AC08 publication checks were read-only.
- Preserve `data/raw/`, HDFS volumes, the four product directories, and all
  evidence directories.

## 10. Verified AC08 deployment evidence map

| Artifact | What it proves |
|---|---|
| `evidence/AC08/rerun/deployment/compose_config_check.txt` | Compose config renders with all profiles, exit 0 |
| `images_present.txt` | Six runtime images exist locally |
| `volumes_before_cycles.txt` | Seven named volumes before restart cycles |
| `cycle1_stop.log`, `cycle1_after_stop_status.txt` | First clean shutdown, volumes preserved |
| `cycle1_start.log`, `cycle1/verification_summary.json` | First HDFS restart, 3/3 DataNodes, smoke read/write match |
| `cycle1_comparison.json` | Four products preserved after first restart |
| `cycle2_stop.log`, `cycle2_after_stop_status.txt` | Second clean shutdown, volumes preserved |
| `cycle2_start.log`, `cycle2/verification_summary.json` | Second HDFS restart, 3/3 DataNodes, smoke read/write match |
| `cycle2_comparison.json` | Four products preserved after second restart |
| `deployment_verification.json` | Consolidated status labels, commands, evidence paths, blockers |

## 11. Troubleshooting

| Symptom | Action |
|---|---|
| NameNode not ready | Inspect `docker compose ... logs namenode`; wait up to 480 s; check free RAM/disk. |
| Fewer than three DataNodes | Check `docker compose ... ps`; inspect DataNode logs; do not delete volumes. |
| `fsck` reports missing blocks | Stop and inspect; do not run destructive prune commands. |
| Product hash drift | Treat as a failure; compare against `evidence/AC08/rerun/before/snapshot.json`. |
| Host RAM below 1.5 GiB | Do not start Spark/Flink; record **BLOCKED** and preserve existing evidence. |
| Dashboard startup | Host-side only: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1`; open `http://127.0.0.1:8501`; see `docs/DASHBOARD_GUIDE.md`. No cluster service is needed. |
