# AC02 — Verifiable distributed storage readable by Spark

Verified on 2026-12-15 with `scripts/20_start_storage.ps1 -SkipDatasetUpload`.
The source datasets (including the NYC TLC Parquet) were deliberately **not**
uploaded in this storage-only phase; the batch phase owns that step. Zone
directories and a tiny text fixture prove the storage path end to end.

## Cluster and configuration

| File | Shows |
|---|---|
| `preflight.txt` | Disk, containers, volumes, Docker disk usage, host memory before start |
| `hdfs_dfsadmin_report.txt` | `Live datanodes (3)`, per-node capacity/remaining, block pool |
| `hdfs_capacity.txt` | `dfs -df -h /` (2.9 T total) plus the full DFS report |
| `namenode_health.txt` | Safe mode OFF and `-printTopology` |
| `replication_config.txt` | `dfs.replication` = 3 and `fsck` of the smoke file |
| `hdfs_smoke_block_locations.txt` | `Live_repl=3` with three rack locations |
| `docker_service_status.txt` | The four storage containers and their status |
| `disk_usage.txt` | Free disk before/after (8.84 GiB → 8.84 GiB) |
| `dataset_upload_scope.txt` | Why the datasets were not uploaded |

Concrete configuration lives in `deployment/hadoop/conf/hdfs-site.xml`
(`dfs.replication=3`, name/data dirs) and `compose.yaml` + `compose.lowmem.yaml`
(one NameNode, three DataNodes, memory caps).

## Read/write proof

| File | Shows |
|---|---|
| `smoke/smoke_compare.txt` | SHA-256 match for the text fixture after `hdfs dfs -get` |
| `smoke/original_hello_sctp.txt` / `smoke/readback_hello_sctp.txt` | Byte-identical 56-byte files |
| `spark_access.json` | Spark 4.3.0 read 3 lines and wrote/read back 1 Parquet row |
| `spark_access.log` | `spark-submit` output for the one-off `local[2]` job |
| `hdfs_spark_output_listing.txt` | Parquet object under `/silver/_smoke/hello_parquet` |
| `hdfs_spark_output_fsck.txt` | Both Parquet blocks `Live_repl=3`, HEALTHY |
| `hdfs_fsck.txt` | Whole-filesystem fsck after the Spark write |
| `hdfs_raw_listing.txt` | `/`, `/raw`, `/bronze`, `/silver`, `/gold` layout |
| `verification_summary.json` | Machine-readable summary of the run |

The Spark proof runs `src/storage/spark_smoke.py` inside `sctp/spark:4.3.0` on
the Compose network with `spark.hadoop.fs.defaultFS=hdfs://namenode:9000`. It is
separate from the batch pipeline and touches only the smoke fixture.

## What a reviewer should check

- Exactly three live DataNodes and no dead/under-replicated blocks.
- `fsck` status is HEALTHY with `Average block replication: 3.0`.
- `/raw /bronze /silver /gold` exist; only `/raw/smoke` and `/silver/_smoke`
  contain data in this phase.
- `spark_access.json` has `spark_read_ok=true`, `spark_write_ok=true`, and
  `payload_round_trip_match=true`.

## Restart

```powershell
docker compose -f compose.yaml -f compose.lowmem.yaml up -d namenode datanode1 datanode2 datanode3
.\scripts\20_start_storage.ps1 -SkipDatasetUpload
```
