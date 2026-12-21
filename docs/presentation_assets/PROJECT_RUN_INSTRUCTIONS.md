# SCTP Project Run Instructions

**Project:** Smart City Traffic Data Platform (SCTP)  
**Student ID:** `231091015`  
**Project root:** `C:\Users\surface\Documents\Default Project\course-bigdata-analytics\04-projects\231091015`  
**Compiled:** 2026-12-21 for the final presentation asset export; presentation screenshots were captured 2026-12-20. No application, source, product, contract, or existing evidence was modified.

These instructions cover the 14 required demonstration topics using the **existing scripts and verified commands** only. Every command is for **Windows PowerShell 5.1** and is run from the project root unless a section says otherwise.

**Important script note:** `scripts\110_start_teacher_demo.ps1` **does not exist**. It was checked on 2026-12-21; the `scripts\` directory contains 25 `.ps1` scripts and no combined teacher-demo launcher. Use the separate commands documented below; do not look for or invent a single startup script.

## Resource and verification boundary

- **Lightweight host-only work:** environment/dependency checks, the read-only REST API, and the Streamlit dashboard. These run in host Python (`.venv`) and start **no** Hadoop, Spark, Kafka, or Flink container. The dashboard is intentionally started on the host to save Docker VM memory; the Compose `dashboard` container was never verified and is not used here.
- **Heavy distributed work:** Docker storage (HDFS), Spark batch, and Kafka/Flink streaming. The Docker VM has ~3.78 GiB RAM and 8 CPUs. Project policy requires **at least 1.5 GiB free host RAM** before heavy work and **at least 8 GiB free disk** (10 GiB for image builds; scripts abort below their guards). Never run the `batch` and `streaming` profiles at the same time.
- **Verification status in this asset export:** the current host REST API and Streamlit dashboard were healthy; heavy profiles were **not started and not rerun**. Heavy commands below are the existing scripts with results from preserved evidence (`evidence/AC03`, `AC04`, `AC05`, `AC07`, `AC08`, `evidence/extensions/`). Host RAM was below/near the heavy-work guard during the export, and Docker Desktop was not running. Do not treat preserved results as a new heavy execution.
- **External credentials:** none are required for local runtime or any demo step. No `.env` secrets, cloud keys, or paid APIs are needed. Initial acquisition/build uses public network sources; normal demos reuse local files and verified images.
- **Datasets:** already-present local inputs live under `data/raw/` (UCI traffic CSV, Open-Meteo weather CSV, NYC TLC January 2024 Parquet, KITTI label/manifest CSV). KITTI **images are not available** (registration and ~12 GB download); only the genuine metadata/label manifest is used and must never be replaced with fake images. The discovery ONNX model must already exist at `data\extensions\discovery\model_cache\bge-small-en-v1.5\model_optimized.onnx`; no remote embedding API is used.

**Status labels used below:** `VERIFIED EVIDENCE` = result preserved in existing evidence; `CURRENT` = observed live during this export (2026-12-20 capture; final health checks 2026-12-21); `NOT RERUN` = command not executed during asset export; `BLOCKED BY GUARD` = previously blocked by resource policy/guard and not claimed as rerun.

---

## 1. Windows / Python environment

- **Working directory:** `C:\Users\surface\Documents\Default Project\course-bigdata-analytics\04-projects\231091015`
- **Prerequisites:** Windows 11, Windows PowerShell 5.1, Python 3.12 available as `python` (for venv creation), `.venv` present at project root, Docker Desktop only if you want Docker facts recorded. Verified versions: Windows 11 Home build 26200, Python 3.12.6, 8 logical processors, 7.92 GiB physical RAM.
- **Exact commands:**
  ```powershell
  Set-Location "C:\Users\surface\Documents\Default Project\course-bigdata-analytics\04-projects\231091015"
  python --version
  .\.venv\Scripts\python.exe --version
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\00_env_check.ps1
  ```
- **Expected result:** Python reports 3.12.6; `00_env_check.ps1` records host, Python, Docker, and resource-policy facts to `docs\environment.json` and `evidence\_environment\` and exits 0 when the environment is available. It does not start project containers.
- **RAM impact:** negligible host-only process; no Docker containers are started by this check. Disk impact negligible.
- **Credentials / datasets:** no credentials; no external dataset. Network not required. Docker Desktop may be stopped, but Docker version/VM facts will then be blank/unavailable in the refreshed environment report.
- **Status:** `VERIFIED EVIDENCE` (recorded 2026-12-15); `NOT RERUN` during this asset export.

## 2. Host Python dependency installation

- **Working directory:** project root above.
- **Prerequisites:** Python 3.12 on PATH; local `requirements.txt` and optional `requirements-extensions.txt`; network access only if packages are not already available/cached. A `.venv` at the project root (already present).
- **Exact commands:**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  .\.venv\Scripts\python.exe -m pip install -r requirements-extensions.txt
  ```
- **Expected result:** exit 0 for each command; the venv contains pinned core packages (pandas, PyArrow, Streamlit, Plotly, pytest) and extension packages (NetworkX, SciPy, FastAPI, Pydantic, Uvicorn, HTTPX, qdrant-client, FastEmbed, ONNX Runtime). `requirements-extensions.txt` is required only for graph/discovery/API/dashboard extension pages.
- **RAM impact:** host-only; installation is transient work on the host. The complete `.venv` is about 400 MB on disk (plus installed packages). No Docker containers.
- **Credentials / datasets:** no credentials and no external datasets; network is needed only to download missing Python packages. Already-installed environments can run offline.
- **Status:** `VERIFIED EVIDENCE` (environment report/venv); `NOT RERUN` during this asset export.

## 3. Docker prerequisites and local images

- **Working directory:** project root.
- **Prerequisites:** Docker Desktop running with Linux containers, Compose v2 (`docker compose`), and enough disk for builds (>=10 GiB guard for `05_build_images.ps1`; >=8 GiB for normal scripts). Local project images should already exist; `sctp/flink:1.20.5` includes PyFlink and the Kafka connector. Docker Hub is not required/unreachable in the verified environment; images are built locally from official Apache distributions on `ubuntu:22.04`.
- **Exact commands:**
  ```powershell
  docker version
  docker compose -f compose.yaml -f compose.lowmem.yaml --profile batch --profile streaming --profile dashboard config --quiet
  # Only when the six local images are absent (disk/CPU heavy):
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\05_build_images.ps1
  docker images | Select-String '^sctp/'
  ```
- **Expected result:** Docker CLI/engine responds; Compose config validation exits 0 silently (verified in `evidence\AC08\rerun\deployment\compose_config_check.txt`). Verified local images: `sctp/base-jre17:1.0` (~470 MB), `sctp/hadoop:3.5.0` (~2.41 GB), `sctp/spark:4.3.0` (~1.66 GB), `sctp/kafka:4.4.0` (~747 MB), `sctp/flink:1.20.5` (~2.58 GB), `sctp/dashboard:1.0` (~1.28 GB); total ~9.1 GB. This config check starts no services.
- **RAM impact:** Docker Desktop's VM is configured at ~3.78 GiB RAM / 8 CPUs and itself consumes host memory when running; image building is CPU/disk intensive. No project containers are started by the `config --quiet` command.
- **Credentials / datasets:** no credentials. No dataset is downloaded here; network is required only if images must be built/fetched. Docker Desktop was not running during this asset export; the local images/config were not rechecked live.
- **Status:** `VERIFIED EVIDENCE` (Compose config, image presence, image build history); `NOT RERUN` during this asset export.

## 4. HDFS (storage profile) startup

- **Working directory:** project root.
- **Prerequisites:** Docker Desktop and local `sctp/hadoop:3.5.0` image; >=8 GiB free disk; no conflicting project containers. For byte uploads, local `data\raw\` files must exist. HDFS runs NameNode + 3 DataNodes with replication factor 3 and owns `/raw`, `/bronze`, `/silver`, `/gold`, `/benchmark` and the persistent named volumes.
- **Exact command (storage-only verified path):**
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\20_start_storage.ps1 -SkipDatasetUpload -SkipSparkSmoke -EvidenceDir evidence\AC08\rerun\deployment\cycle1
  ```
  Then upload the Bronze sources idempotently once before Spark batch:
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\25_upload_bronze_t03.ps1
  ```
  The default `scripts\20_start_storage.ps1` (without the two skip switches) starts the same cluster, uploads the four raw sources, creates the layout, runs the HDFS smoke round-trip, and runs a one-off Spark read/write smoke driver. Use that default only when you intend higher resource use; the storage-only command above was the verified AC08 path because it avoids the Spark smoke driver.
- **Expected result:** HDFS starts NameNode + exactly 3 live DataNodes (NameNode UI `http://localhost:9870`); zone directories exist; smoke test read-back is byte-identical; HDFS is HEALTHY with 3/3 live DataNodes. `25_upload_bronze_t03.ps1` uploads the four sources to `/raw/uci`, `/raw/open_meteo`, `/raw/tlc`, `/raw/kitti`, skipping files whose SHA-256 already matches, and writes AC03 evidence without touching `evidence\AC02`.
- **RAM impact:** container caps ~1.4 GiB total (NameNode 512m + three DataNodes at 300m each); measured resident ~211 MiB for NameNode and ~154–161 MiB per DataNode (~686 MiB inside the VM). This profile remains running while batch or streaming is active. With default Spark smoke, add a one-off driver peak of ~700 MiB. Disk guard 8 GiB; HDFS data later grows to ~1–2 GB for Silver/Gold/benchmarks.
- **Credentials / datasets:** no credentials and no network required for storage-only or upload from existing `data\raw\`. Actual upload requires the genuine local raw files; if absent, acquire them first (public data, see section 13). No external dataset is downloaded by `20_start_storage.ps1` itself.
- **Status:** storage-only startup verified twice with 3/3 DataNodes and byte-identical smoke read-back (`evidence\AC08\rerun\deployment\cycle1*`, `cycle2*`); default/full storage upload was verified in earlier core evidence (`evidence\AC02`, `AC03`). `NOT RERUN` during this asset export.

## 5. Spark batch processing (Bronze → Silver → Gold)

- **Working directory:** project root.
- **Prerequisites:** HDFS storage running and Bronze uploaded (`scripts\25_upload_bronze_t03.ps1`); local `sctp/spark:4.3.0` image; >=8 GiB free disk; **at least 1.5 GiB free host RAM** for the heavy profile and ~3.78 GiB Docker VM; **streaming profile stopped** (never run Spark and Kafka/Flink together). Local raw sources must be present for Bronze upload.
- **Exact commands:**
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\25_upload_bronze_t03.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\30_run_batch.ps1 -Mode full
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\40_run_benchmark.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\45_stop_batch.ps1
  ```
  `-Mode full` is required to produce and publish the official product paths under `/gold/products` and Silver/Gold analytics as well as quality/lineage evidence in `evidence\AC05`. Without `-Mode full`, the default `t03` mode keeps derived tables under `/gold/t03_analytics` and publishes no official product. `40_run_benchmark.ps1` is optional for a short demo; it reuses the running Spark master and runs 3 measured repetitions per strategy plus one warm-up.
- **Expected result:** Spark master reports 1 alive worker; the full batch exits 0 (verified product-mode run: application `app-20261216003712-0005`, 877.782 s). Reconciliation: UCI `48,204 = 40,565 accepted + 10 quarantined + 7,629 duplicates`; weather `52,560` accepted; TLC `2,964,624 = 2,926,120 accepted + 38,371 quarantined + 133 duplicates`. Silver tables: `uci_traffic_clean` 40,565 rows, `weather_hourly_clean` 52,560 rows, `tlc_trips_clean` 2,926,120 rows; extra `tlc_daily_zone_v1` 6,947 rows; SQL/quality/lineage reports under `outputs\reports\` and evidence under `evidence\AC03\`/`AC05\`. `45_stop_batch.ps1` stops Spark master/worker while leaving HDFS storage running.
- **RAM impact:** Spark batch profile caps ~2.55 GiB total (master 1200m + worker 1350m) **plus** storage profile (~1.4 GiB caps); measured peak sampled container memory: Spark worker ~1,296 MiB, Spark master ~799 MiB, NameNode ~314 MiB, DataNodes ~224–251 MiB each. Host guard requires >=1.5 GiB free before heavy work; the AC08 rerun was **blocked** when only 0.88 GiB was free. Disk guard 8 GiB.
- **Credentials / datasets:** no external credentials. Requires the genuine local UCI/Open-Meteo/TLC Bronze files (KITTI manifest optional for its metadata table; KITTI images are unavailable and not required). No network needed once local data exists.
- **Status:** `VERIFIED EVIDENCE` (batch reconciliation, products, benchmark, tests); the full Spark rerun in AC08 was `BLOCKED BY GUARD`. `NOT RERUN` during this asset export.

## 6. Kafka / Flink streaming (historical event replay)

- **Working directory:** project root.
- **Prerequisites:** HDFS storage running with Silver `/silver/uci_traffic_clean`; Spark batch profile **stopped**; local `sctp/kafka:4.4.0` and `sctp/flink:1.20.5` images; >=8 GiB disk; **at least 1.5 GiB free host RAM** (project heavy-work guard). Docker VM ~3.78 GiB. Simpler: stop Spark with `scripts\45_stop_batch.ps1` first.
- **Exact commands:**
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\45_stop_batch.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\50_start_streaming.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\55_replay_streaming.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\60_materialize_streaming.ps1
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\65_build_streaming_summary.ps1
  ```
- **Expected result:** `50_start_streaming.ps1` starts Kafka (KRaft, host `localhost:29092`), Flink JobManager/TaskManager (Flink UI `http://localhost:18083` mapped from container 8081), creates topics `traffic.events`, `traffic.window.metrics`, `traffic.events.invalid`, `traffic.events.late`, `traffic.events.duplicate` with 3 partitions, replication factor 1 and `retention.ms=-1`, and submits the PyFlink job. `55_replay_streaming.ps1` produces 12,000 genuine Silver events plus 8 explicitly labelled injected test records = **12,008 initial acked events, 0 failed, 0 retries**. Final streaming accounting: **13,009 = 5 invalid + 2 duplicate + 1 late + 13,000 contributing + 1 open-tail accepted buffered**; window product has **13,000 rows**, `sum_event_count = 13,000`, `sum_traffic_count_total = 42,529,890`, and Flink checkpoint/recovery is verified. `60_materialize_streaming.ps1` reads window/side-topic evidence and stages the genuine Parquet to HDFS `/gold/staging/streaming/traffic_window_metrics_v1` (not `/gold/products`); `65_build_streaming_summary.ps1` writes `evidence\AC04\streaming_summary.json` with status `verified`.
- **RAM impact:** streaming profile caps ~2.4 GiB total (Kafka 640m + Flink JobManager 750m + TaskManager 1000m) plus storage profile (~1.4 GiB caps). Measured peak sampled: Kafka ~469 MiB, JobManager ~347 MiB, TaskManager ~638 MiB, NameNode ~325 MiB, DataNodes ~215–221 MiB each. Host free RAM was observed dipping to ~0.14 GiB after the 12k replay drain; use the 1.5 GiB guard and never co-run Spark. Disk guard 8 GiB.
- **Credentials / datasets:** no credentials. Replay reads genuine UCI Silver rows from HDFS and writes explicit labelled edge-case events; KITTI images are not involved. No network needed.
- **Status:** `VERIFIED EVIDENCE` (AC04 streaming tests, replay/materialization, summary, recovery); AC08 streaming rerun `BLOCKED BY GUARD`. `NOT RERUN` during this asset export.

## 7. Recovery demonstration

- **Working directory:** project root.
- **Prerequisites:** HDFS storage and the Kafka/Flink streaming profile running, with the initial replay completed (sections 4 and 6); clean baseline data/checkpoints from `50`/`55`; Flink container and Kafka container reachable; Spark batch stopped. For the optional storage-persistence cycle, Docker CLI and local images must be available.
- **Exact command (streaming savepoint / outage / resume demonstration):**
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\56_recovery_test.ps1
  ```
  Optional non-destructive verification variant:
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\56_recovery_test.ps1 -BackfillEvents 1000 -EvidenceDir evidence\AC04\recovery
  ```
  Resource-light idempotency audit (default mode only; do not pass `-Full` under low RAM):
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\58_rerun_idempotency.ps1
  ```
  AC08 storage-restart persistence check (verified cycle, only if you intentionally demonstrate container restart): run `scripts\20_start_storage.ps1` with `-SkipDatasetUpload -SkipSparkSmoke -EvidenceDir evidence\AC08\rerun\deployment\cycle2` as in section 4, then compare snapshots with `python -m src.quality.rerun_verification`.
- **Expected result:** `56_recovery_test.ps1` proves the sequence **checkpoint → savepoint → cancel job → Kafka outage → restart Kafka while Flink stays down → 1,000-event backfill → resume from savepoint → read-back post-recovery window output → re-sent duplicate routed to duplicate topic**. `evidence\AC04\recovery\recovery_verification.json` (and mirrored `evidence\AC08\recovery\...`) shows `metrics_growth_confirmed=true`, `new_distinct_window_rows_after_resume=1000`, `new_metrics_messages_after_resume=1000`, `new_duplicate_messages_after_resume=1`, `duplicate_routing_confirmed=true`; throughput is at-least-once Kafka sink, not exactly-once. `58_rerun_idempotency.ps1` default mode previously passed 2/2 runs with unchanged product/HDFS/manifests hashes and read-only publication idempotency; `-Full` is heavier and only runs Spark `t03` when resource guards pass.
- **RAM impact:** reuses the running streaming profile (~2.4 GiB container caps + storage ~1.4 GiB caps) and host Python; Kafka/Flink restart and 1,000-event backfill occur while containers remain allocated. Host memory can be tight; DC/OS resource guard applies and replay peak left ~0.14 GiB free in preserved measurements. `58` default is host-Python/resource-light; `-Full` requires >=1.5 GiB free host RAM and stops Spark afterward. Disk guard 8 GiB; recovery evidence/checkpoints are small; named checkpoint/savepoint volumes are persistent.
- **Credentials / datasets:** no credentials. Requires the existing genuine Silver/HDFS streaming baseline and local Docker images; no KITTI images or external downloads.
- **Status:** `VERIFIED EVIDENCE` (`evidence\AC04\recovery`, `AC08\recovery`, `recovery_verification.json`, idempotency reruns); AC08 heavy reruns `BLOCKED BY GUARD`. `NOT RERUN` during this asset export.

## 8. Product publication and read-back

- **Working directory:** project root.
- **Prerequisites:** HDFS storage running (`namenode` container available); verified `/gold/products` inputs, four authoritative JSON Schemas in `contracts\`, and verified read-back metadata; host Python `.venv` with PyArrow/pandas; >=8 GiB free disk. No Spark, Kafka, or Flink container is needed or started by this script.
- **Exact command:**
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\70_publish_products.ps1
  ```
- **Expected result:** publishes and independently reads back the four official T07 products with SHA-256/contract validation: `traffic_hourly_v1` (40,565 rows), `traffic_features_v1` (40,565 rows), `road_image_manifest_v1` (7,481 metadata rows), `traffic_window_metrics_v1` (13,000 rows). Contract-failed rows = 0; business checks all pass; `traffic_window_metrics_v1` staging source is byte-consistent; product catalogue/checksums/publication log go under `evidence\AC07\` and `outputs\products\`. The script never starts Spark/Kafka/Flink and never removes Docker volumes.
- **RAM impact:** host-only Python/PyArrow plus lightweight `hdfs dfs` CLI execs; no container is launched. Moderate transient host memory for Parquet read-back (small product files, lowest of the heavy-data operations); HDFS storage (~686 MiB resident) must remain running. Disk guard 8 GiB.
- **Credentials / datasets:** no credentials and no network. Requires the verified official product source data and contracts produced by prior batch/streaming stages; KITTI manifest is metadata-only and available in `data\raw\kitti`.
- **Status:** `VERIFIED EVIDENCE` (`evidence\AC07` 4/4 read-back, contracts, checksums, counts); `NOT RERUN` during this asset export.

## 9. Graph analytics (X01)

- **Working directory:** project root.
- **Prerequisites:** host `.venv` with `requirements-extensions.txt`; >=8 GiB free disk; either (a) HDFS storage running with `/silver/tlc_trips_clean` reachable, or (b) a previously exported **genuine** Silver export path passed with `-SkipHdfsCheck -InputExport <path>`. Never pass `-SkipHdfsCheck` unless a real Silver export already exists; no synthetic graph inputs. Port 8000 is not required to be stopped for the graph build, but the graph script itself starts no Spark/Kafka/Flink.
- **Exact command:**
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\101_build_mobility_graph.ps1
  ```
  Optional genuine-export reuse (only when you have an existing export):
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\101_build_mobility_graph.ps1 -SkipHdfsCheck -InputExport "<path-to-genuine-tlc_trips_clean-export>"
  ```
- **Expected result:** verifies HDFS reachability (unless `-SkipHdfsCheck` with real export), exports `/silver/tlc_trips_clean` read-only if needed, builds NetworkX directed weighted graph in 100,000-row batches, writes `outputs\extensions\graph\` (`nodes.parquet`, `edges.parquet`, `node_metrics.parquet`, `mobility_graph.graphml`, `graph_summary.json`, `graph_metadata.json`) and X01 evidence (`graph_build.log`, `graph_verification.json`, `build_resources.json`). Verified results: **262 nodes, 26,029 directed edges, 2,773,811 represented trips, 2,926,120 Silver rows scanned, 152,309 self-loops excluded, 0 invalid/NULL zones, 4 communities, modularity 0.2082, 10/10 verification checks passed**; original full build 28.17 s. The graph is a NYC TLC zone origin–destination mobility graph, not a physical road network; no zone names/coordinates are invented.
- **RAM impact:** bounded host-only CPU/memory build (NetworkX + PyArrow), no Spark/Kafka/Flink container started; original build was 28.17 s with free host RAM observed between ~0.5 and 1.4 GiB during extension work (informational note in script). Default path also needs HDFS storage running (~686 MiB resident, ~1.4 GiB cap). Disk guard 8 GiB; Silver export is read-only/temporary and about 87 MB.
- **Credentials / datasets:** no credentials; no network. Requires genuine NYC TLC Silver trip data (local HDFS or existing genuine export). No KITTI images or other external dataset.
- **Status:** `VERIFIED EVIDENCE` (`evidence\extensions\X01`, `outputs\extensions\graph`; graph outputs re-read and re-verified when Docker was stopped); `NOT RERUN` during this asset export.

## 10. Semantic discovery index (X02)

- **Working directory:** project root.
- **Prerequisites:** host `.venv` with `requirements-extensions.txt`; local ONNX model present at `data\extensions\discovery\model_cache\bge-small-en-v1.5\model_optimized.onnx` (verified 66,465,124 bytes; no PyTorch, no remote embedding service); >=8 GiB free disk; **port 8000 must NOT be listening** because local persistent Qdrant allows one owner process. The script refuses to run if the REST API is running; stop it first with Ctrl+C only in its own terminal if you intentionally need a rebuild.
- **Exact command:**
  ```powershell
  # Stop the REST API first if it is running (port 8000 must be free).
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\102_build_discovery_index.ps1
  ```
  Optional faster manifest-only build without evaluation: add `-SkipEvaluation`.
- **Expected result:** starts no Spark/Kafka/Flink/Qdrant server; verifies the local model and port 8000 free; rebuilds the persistent local Qdrant collection `sctp_documents_v1` (384-d, cosine) and writes `outputs\extensions\discovery\index_manifest.json` + `evaluation_report.json`, syncing copies to `evidence\extensions\X02\` and writing `index_build.log`, `evaluation.log`, `index_resources.json`. Final verified index: **58 documents, 658 chunks/points, 384-d**, database ~4.0 MB; final freeze rebuild finished in **22.86 s** (4 embedded + 654 reused vectors). 36-query evaluation: semantic Recall@5 **0.5602**, MRR@5 **0.6528**, success@5 **0.8889**; BM25 baseline Recall@5 0.5972, MRR@5 0.5667; metadata filter check passes. Local API `/health` shows discovery open when API is started later.
- **RAM impact:** host-only CPU embedding/index build (FastEmbed ONNX + local Qdrant); no Docker containers. Final recorded build: 22.86 s, host free RAM 1.6 GiB before build, disk free ~21.79 GiB; disk guard 8 GiB; small outputs (DB ~4 MB, embedding cache ~7 MB, model ~66 MB). Embedding is CPU-bound, not a heavy cluster profile, but avoid running concurrently with other RAM-intensive work.
- **Credentials / datasets:** no credentials and no network/remote API; requires the local ONNX model cache and repository documents (project `docs/`, contracts, reports). If the model is missing, the script fails clearly; do not fabricate embeddings or download an unverified replacement.
- **Status:** `VERIFIED EVIDENCE` (`evidence\extensions\X02`, 58 docs/658 chunks, evaluation); current port 8000 is occupied by the running REST API, so a rebuild would refuse until that API is intentionally stopped. `NOT RERUN` during this asset export.

## 11. REST API startup (X03)

- **Working directory:** project root.
- **Prerequisites:** host `.venv` with `requirements-extensions.txt`; generated graph outputs (`outputs\extensions\graph\graph_summary.json`) and discovery manifest (`outputs\extensions\discovery\index_manifest.json`); four official verified product artifacts/contracts; port 8000 free (stop the index build if running). No Spark/Kafka/Flink or Docker container is required. This service binds only `127.0.0.1:8000`.
- **Exact commands:**
  ```powershell
  # Preflight only (no server):
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1 -CheckOnly
  # Long-running foreground server:
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1
  ```
  Optional equivalent direct launch:
  ```powershell
  .\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --log-level info
  ```
  Verify while running:
  ```powershell
  Invoke-RestMethod http://127.0.0.1:8000/health | ConvertTo-Json -Depth 5
  ```
- **Expected result:** preflight prints that graph outputs and discovery manifest are present and exits 0; the server logs Uvicorn running on `http://127.0.0.1:8000`. `GET /health` returns 200 JSON with `status: ok`, `read_only: true`, `official_products: 4`, `graph_available: true`, `discovery_manifest_present: true`, `discovery_open: true` (when the local Qdrant index is openable). Swagger UI: `http://127.0.0.1:8000/docs`; OpenAPI: `/openapi.json`. Only read-only GET (plus HEAD/OPTIONS) endpoints are served; writes return 405; CORS allows local dashboard origins only. Verified integration tests: 9 passed against real verified data.
- **RAM impact:** lightweight host-only process; starts no Docker containers and no Qdrant server. At the 2026-12-21 export check the API process had ~20 MiB working set and ~536 MiB private commit while healthy. Disk negligible. Does not require the 1.5 GiB heavy guard.
- **Credentials / datasets:** no credentials, no network, no external dataset. Requires local verified products/graphs/discovery outputs and `.venv` packages. Current status during export: REST API already running and healthy on 127.0.0.1:8000; do not launch a duplicate unless you intentionally stop the existing process.
- **Status:** `CURRENT` (live `/health` 200 at the 2026-12-21 export check; healthy during extension work 2026-12-18); `NOT RESTARTED` during this asset export.

## 12. Dashboard startup (host Streamlit, lightweight)

- **Working directory:** project root.
- **Prerequisites:** host `.venv` with `requirements.txt` installed (Streamlit/Plotly); verified local artifacts under `outputs\reports`, `outputs\products`, `outputs\benchmarks`, graph outputs, discovery outputs, and contracts; port 8501 free. Start the REST API first if you want live pages 7–8; if API is stopped, pages 7–8 show an explicit offline callout with the start command. **No Docker containers are started by this script.**
- **Exact commands:**
  ```powershell
  # Optional preflight only:
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1 -PreflightOnly
  # Long-running foreground server on 127.0.0.1:8501:
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1
  ```
  `scripts\95_start_dashboard.ps1` is a compatibility alias that forwards to `90_run_dashboard.ps1`. Verify while running:
  ```powershell
  (Invoke-WebRequest http://127.0.0.1:8501/_stcore/health -UseBasicParsing).Content
  ```
- **Expected result:** data preflight passes (missing/corrupt artifacts would fail clearly); Streamlit starts on `http://127.0.0.1:8501`; health endpoint returns HTTP 200 body `ok`. The dashboard shows **8 pages**: Overview, Traffic Analytics, Streaming Analytics, Data Products, Quality & Performance, Mobility Graph Analytics, Semantic Data Discovery, API Explorer. Pages 1–5 read local verified artifacts; page 6 reads graph artifacts directly; pages 7–8 call the local REST API. No fabricated live cluster status is shown.
- **RAM impact:** lightweight host-only Streamlit process; no Hadoop/Spark/Kafka/Flink container started. Verified docs cite roughly ~300–430 MiB private memory; at the 2026-12-21 export check the host process had ~90 MiB working set and ~529 MiB private commit. This is the preferred lightweight alternative to the never-verified Compose `dashboard` container. Disk negligible.
- **Credentials / datasets:** no credentials; no network needed; reads local verified artifacts only. No external dataset is downloaded. Current status during export: dashboard already running at 127.0.0.1:8501 with `/health` `ok`; do not start a second instance on the same port.
- **Status:** `CURRENT` (live `/_stcore/health` 200 `ok` at export; T09/AC09 preserved evidence); `NOT RESTARTED` during this asset export.

## 13. Full teacher demonstration

- **Working directory:** project root.
- **Prerequisites:** sections 1–12. For lightweight mode only: API + dashboard host processes and existing verified artifacts. For the full distributed pipeline: Docker Desktop running, local six images present (or network for local build with >=10 GiB free), raw datasets present (or public network for `10_acquire_data.ps1`), **>=1.5 GiB free host RAM before each heavy step**, >=8 GiB free disk (10 GiB for image build), and strict sequential profiles (stop Spark before starting streaming; never co-run). No credentials.
- **No combined launcher exists:** `scripts\110_start_teacher_demo.ps1` is absent. Use the existing separate commands below. Do not invent a launcher.

### 13A. Lightweight teacher demo (host-only; recommended with current resource constraints)

Use this when you want to show the verified platform and all 8 pages quickly without starting Docker heavy profiles. Existing artifacts are read-only evidence; live extension pages use the existing API. If the API/dashboard from the export are already running (as observed on 2026-12-20 and rechecked healthy on 2026-12-21), just verify and open the browser instead of starting duplicates.

- **Exact commands (lightweight, host-only):**

```powershell
# Terminal/process 1 (long-running API; stop only if a duplicate is needed):
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1

# Terminal/process 2 (long-running host dashboard; no Docker):
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1

# From a third PowerShell window, verify both:
Invoke-RestMethod http://127.0.0.1:8000/health | ConvertTo-Json -Depth 5
(Invoke-WebRequest http://127.0.0.1:8501/_stcore/health -UseBasicParsing).Content
Start-Process "http://127.0.0.1:8501/"
```

- **Expected result:** `/health` returns 200 with `status: ok`, `official_products: 4`, `graph_available: true`, `discovery_open: true`; dashboard health returns 200 `ok`; browser shows all 8 current Option C pages and pages 7–8 can query the live read-only API. No heavy Spark/Kafka/Flink job is running.
- **RAM impact / credentials / datasets:** host-only ~1.1 GiB private commit across both Python processes observed; no extra Docker containers; disk negligible. No credentials/network/external datasets; uses preserved verified local artifacts.

### 13B. Full distributed pipeline demonstration (heavy; only when resource guards pass)

Run sequentially in one PowerShell window except the API/dashboard at the end (foreground servers need separate windows). Expected outcomes are those in sections 4–12. **Not rerun during this asset export** because host RAM was below/near the 1.5 GiB heavy guard and Docker was not started.

- **Exact commands (full distributed pipeline):**

```powershell
# 0. Environment and dependencies (only if .venv/packages are missing):
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-extensions.txt
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\00_env_check.ps1

# 1. Docker config check; build local images only if absent (needs >=10 GiB disk and network):
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\00_env_check.ps1
docker compose -f compose.yaml -f compose.lowmem.yaml --profile batch --profile streaming --profile dashboard config --quiet
# powershell -NoProfile -ExecutionPolicy Bypass -File scripts\05_build_images.ps1

# 2. Public-source acquisition only if data\raw is missing (needs public network; KITTI is metadata-only):
# powershell -NoProfile -ExecutionPolicy Bypass -File scripts\10_acquire_data.ps1

# 3. HDFS storage-only start, Bronze upload, Spark batch, benchmark, then FREE Spark memory:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\20_start_storage.ps1 -SkipDatasetUpload -SkipSparkSmoke -EvidenceDir evidence\AC08\rerun\deployment\cycle1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\25_upload_bronze_t03.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\30_run_batch.ps1 -Mode full
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\40_run_benchmark.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\45_stop_batch.ps1

# 4. Streaming profile start, genuine replay, recovery, idempotency audit, materialize, summary:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\50_start_streaming.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\55_replay_streaming.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\56_recovery_test.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\58_rerun_idempotency.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\60_materialize_streaming.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\65_build_streaming_summary.ps1

# 5. Publish and independently read back the four official products:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\70_publish_products.ps1

# 6. Core tests and evidence:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\80_run_tests.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_collect_evidence.ps1

# 7. Optional additive extensions (stop API before discovery rebuild; graph needs HDFS or genuine export):
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\101_build_mobility_graph.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\102_build_discovery_index.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\103_test_extensions.ps1

# 8. Start API then host dashboard in separate PowerShell windows (leave running for demo):
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1

# 9. When finished, stop containers while preserving all data/volumes:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\99_stop_all.ps1
```

- **Expected result:** each heavy step finishes with documented evidence and exit 0; batch reconciliation totals in section 5; streaming accounting/recovery in sections 6–7; 4/4 product read-back in section 8; graph 262/26,029/4 communities/10-of-10 verification in section 9; discovery 58 docs/658 chunks/36-query evaluation in section 10; API `/health` 200 in section 11; 8-page dashboard with health `ok` in section 12. Core tests preserved: 85 unit + 52 integration passed; extension tests preserved: 10 unit + 12 integration passed. Then `99_stop_all.ps1` stops containers with 7 named volumes preserved.
- **RAM impact:** storage caps ~1.4 GiB; Spark batch adds ~2.55 GiB caps (measured total around ~3 GiB inside the ~3.78 GiB VM); streaming adds ~2.4 GiB caps; host replay peak was very tight (~0.14 GiB free observed). Never co-run Spark and streaming. Disk guards 8 GiB (10 GiB for image build); local images ~9.1 GB plus HDFS ~1–2 GB if building all. `58_rerun_idempotency.ps1` must use default mode under low host RAM (never `-Full` unless >=1.5 GiB free).
- **Credentials / datasets:** no external credentials; UCI/Open-Meteo/TLC/KITTI-labelled raw data must exist locally (or public network for acquisition; KITTI images intentionally unavailable and not faked); local ONNX model required for discovery; no remote embedding/LLM API.
- **Status:** all per-step evidence is `VERIFIED EVIDENCE`; AC08 heavy reruns are `BLOCKED BY GUARD`; entire sequence `NOT RERUN` during this asset export. `scripts\110_start_teacher_demo.ps1` does not exist.

## 14. Graceful shutdown

- **Working directory:** project root.
- **Prerequisites:** Docker Desktop/engine running and project containers started under the project's compose files; any foreground host API/dashboard running in its own terminal (stopped separately with `Ctrl+C`). This command stops project containers only; it never deletes volumes.
- **Exact command:**
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\99_stop_all.ps1
  ```
  To stop the host REST API or Streamlit dashboard, press `Ctrl+C` in the terminal where each foreground process was started (or intentionally stop only those processes). `99_stop_all.ps1` does not stop host Python processes.
- **Expected result:** applies `--profile batch --profile streaming --profile dashboard` and runs `docker compose ... stop`; no project containers remain running; all **seven named volumes remain present**: `sctp-student_hdfs_namenode`, `sctp-student_hdfs_datanode1`, `sctp-student_hdfs_datanode2`, `sctp-student_hdfs_datanode3`, `sctp-student_kafka_data`, `sctp-student_flink_checkpoints`, `sctp-student_flink_savepoints`. Verified across cycle1/cycle2 stop evidence. Never use `docker compose down -v`, `docker volume prune`, `docker system prune`, `git reset --hard`, or `git clean -fd`.
- **RAM impact:** frees project container memory (storage ~1.4 GiB caps or active batch/streaming profile ~2.4–2.55 GiB caps) back to Docker/host; host foreground API/dashboard stop separately. Disk data/volumes are intentionally preserved (HDFS Silver/Gold, Kafka data, Flink checkpoints/savepoints).
- **Credentials / datasets:** no credentials and no external datasets/network needed. Shutdown deliberately preserves all data and Docker volumes.
- **Status:** `VERIFIED EVIDENCE` (two shutdown cycles with all seven volumes preserved, `evidence\AC08\rerun\deployment\cycle1_stop.log`, `cycle2_stop.log`, `volumes_before_cycles.txt`); `NOT RERUN` during this asset export. The currently running host dashboard/API were intentionally left running untouched during asset capture.
