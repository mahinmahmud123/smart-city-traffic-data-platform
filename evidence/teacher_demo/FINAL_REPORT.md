# SCTP teacher demonstration deployment report

Generated: 2026-12-21 (UTC+08:00)
Project: `C:\Users\surface\Documents\Default Project\course-bigdata-analytics\04-projects\231091015`

## Startup and active services
- Docker Desktop started from `C:\Users\surface\AppData\Local\Programs\DockerDesktop\Docker Desktop.exe` and became ready in 24.7 s.
- Docker server 29.9.3, context `docker-desktop`, 8 CPUs, VM memory 4,063,924,224 bytes (~3.78 GiB).
- Running containers: `sctp-student-namenode-1` (healthy), `sctp-student-datanode1-1`, `sctp-student-datanode2-1`, `sctp-student-datanode3-1`.
- HDFS: safemode OFF, replication 3, 3/3 live DataNodes, `/gold/products` fsck HEALTHY.
- Official products read back via REST sample endpoints with contract validation passed: `traffic_hourly_v1` (40,565 rows), `traffic_features_v1` (40,565), `road_image_manifest_v1` (7,481), `traffic_window_metrics_v1` (13,000).
- Preserved named volumes: 7 (`hdfs_namenode`, `hdfs_datanode1..3`, `kafka_data`, `flink_checkpoints`, `flink_savepoints`); nothing pruned or deleted.
- REST API: `http://127.0.0.1:8000` PID 15164, `/health` 200 `status=ok`, `read_only=true`, `official_products=4`, `graph_available=true`, `discovery_open=true`; `/docs` and `/openapi.json` 200.
- Streamlit dashboard: `http://127.0.0.1:8501` PID 22224, `/_stcore/health` 200 `ok`.
- All 8 dashboard pages loaded through the Playwright probe with `topbarClear=true`, zero horizontal overflow, zero clipped cards, zero offscreen elements, zero overflowing tables.
- Bounded semantic discovery on the active API: query `traffic volume by hour`, `top_k=3`, 3 results, model `BAAI/bge-small-en-v1.5`, top score 0.7714873052729003. No Qdrant rebuild.

## Heavy profiles (NOT started)
- Spark master/worker: not running (`alive_workers=0`). `scripts\110_start_teacher_demo.ps1 -Action spark` refused at 0.63 GiB available RAM because of the 1.5 GiB heavy-work guard.
- Kafka: not running. Flink JobManager/TaskManager: not running.
- Existing AC03 and AC04 evidence was not modified or rerun; no Spark batch, streaming replay, product rebuild, or Qdrant rebuild was executed.

## Final resources
- RAM total: 7.92 GiB; free physical: 0.66 GiB; available: 0.71 GiB.
- Disk C: free 14.68 GiB of 237.49 GiB. Docker/WSL runtime grew during startup; named volumes total ~1.825 GB and are intact.

## Teacher demo launcher
- Created idempotent, menu-driven `scripts\110_start_teacher_demo.ps1`.
- Run: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\110_start_teacher_demo.ps1`
- Non-interactive actions: `-Action status|docker|storage|spark|streaming|app|host|verify|open|stop`
- Evidence/logs: `evidence\teacher_demo\`; latest verification: `verification_20261221_104155.json` / `.md`.

## Safe shutdown
- Launcher option 10 (`-Action stop`) stops project containers and project host API/dashboard, preserving named volumes.
- Existing script: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\99_stop_all.ps1` (stops project containers, preserves volumes).
