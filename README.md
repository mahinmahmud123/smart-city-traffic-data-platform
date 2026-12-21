# Smart City Traffic Data Platform

**SCTP** — A Distributed Big Data Platform for Traffic Analytics and Real-Time Stream Processing.

**Student ID:** `231091015`  
**Repository directory:** `course-bigdata-analytics`  
**Submission directory:** `04-projects/231091015/`  
**Final audit date:** 2026-12-18 (Asia/Shanghai; core audit 2026-12-17, extensions 2026-12-18)

> Smart City Traffic Data Platform (SCTP) is a reproducible, low-memory,
> distributed batch and streaming platform built for the *Big Data Technology
> and Application* final project (T01–T09). It runs real HDFS, PySpark/Spark SQL,
> Kafka, PyFlink, Parquet, Docker Compose, and a host-side Streamlit/Plotly
> dashboard. All nine acceptance criteria (AC01–AC09) are implemented and
> verified by execution evidence.

## 1. Overview

SCTP ingests four official data sources into a three-node HDFS cluster, builds
typed Silver and Gold layers with PySpark, replays genuine historical traffic
events through Kafka and PyFlink with event-time semantics, runs controlled
storage/query performance experiments, and publishes four contract-checked
Parquet data products with independent HDFS read-back.

Everything reported as a result is traceable to an artifact under `outputs/` or
`evidence/`. The implementation status is audited in `docs/PROGRESS.md`, the
acceptance matrix is in `docs/acceptance_matrix.json` (mirrored at
`evidence/acceptance_matrix.json`), and the submission identity is recorded in
`docs/PROJECT_IDENTITY.md`.

**Current verified state (2026-12-17):**

- Acceptance matrix: **9 verified (AC01–AC09), 0 partial, 0 pending**.
- Automated tests: **85 unit + 52 integration passed, 0 skipped** (including 17
  dashboard unit tests and 21 dashboard integration/UI tests).
- Four official products are published under HDFS `/gold/products/` and read back
  independently with 4/4 full-row contract validation passing.
- The SCTP Streamlit dashboard was launched locally on `127.0.0.1:8501`, verified
  by health check and AppTest, and captured in five real screenshots under
  `evidence/AC09/`; the **SCTP Intelligence Console** frontend redesign
  (2026-12-18) adds real redesigned captures for all eight pages under
  `evidence/extensions/X04/redesign/` (see section 14 and
  `docs/FRONTEND_REDESIGN_REPORT.md`).
- HDFS containers remain running and healthy; all seven named Docker volumes are
  preserved. No commit or push has been made.

## 2. Problem Statement

Urban traffic analytics requires more than a single-machine notebook: raw
multi-source data must be ingested repeatably, stored durably across failure
domains, cleaned and reconciled with observable quality outcomes, processed both
historically and as an event-time stream, benchmarked under controlled
conditions, and exposed as trustworthy, contract-defined data products.

The project is constrained by an 8 GB Windows host whose Docker VM has about
3.78 GiB RAM. The platform must therefore prove real distributed processing
without hiding resource limits: heavy Compose profiles run sequentially, small
JVM heaps and bounded replays are used, and the dashboard runs on the host.
Semantically different sources — a single I-94 sensor, a gridded weather
reanalysis, NYC taxi trips, and KITTI label metadata — must never be blended
into misleading traffic claims.

## 3. Objectives

1. Acquire and document four official sources with manifests, hashes, row
   counts, licenses, and a cross-source inventory.
2. Run distributed storage on HDFS with one NameNode and three DataNodes,
   replication factor 3, and Spark read/write verification.
3. Build auditable Bronze, Silver, and Gold batch layers with validation,
   quarantine, deduplication, reconciliation, reproducible SQL analyses, and
   leakage-safe features.
4. Implement a real event-time streaming pipeline with Kafka replay, PyFlink
   five-minute windows, deduplication, invalid/late routing, checkpointing, and
   savepoint recovery.
5. Enforce versioned data quality rules and lineage, with counts derived from
   actual pipeline runs.
6. Run controlled CSV-vs-Parquet and partition-pruning experiments with warm-up
   runs plus three measured repetitions per strategy.
7. Publish four official Parquet data products that pass JSON Schema contracts,
   business-rule checks, and independent fresh-download HDFS read-back.
8. Deliver a traceable, locally runnable Streamlit dashboard using only verified
   project artifacts, with real screenshots, tests, and field-level source trace
   completing T09/AC09.
9. Produce a clean, auditable submission package with standardized identity,
   naming, structure, and cleanup evidence.

## 4. Key Features

- **Real distributed storage:** HDFS 3.5.0 with 3 live DataNodes, replication 3,
  128 MiB blocks, and `fsck` health checks.
- **Distributed batch processing:** Spark 4.3.0 standalone with one worker,
  eight shuffle partitions, and explicit memory caps.
- **Historical event-time streaming:** Kafka 4.4.0 (KRaft) + PyFlink 1.20.5
  with five-minute tumbling windows, 60 s out-of-orderness, 120 s allowed
  lateness, keyed deduplication, side-topic routing, checkpoints, and savepoints.
- **Recovery proven from state restoration:** savepoint → cancel → Kafka outage
  → backfill while Flink is down → resume from savepoint → duplicate re-send
  routed to the duplicate topic.
- **Quality and governance:** row-level disposition model, reconciliation
  assertions, versioned contracts, lineage, manifests, and honest limitations.
- **Four official products:** `traffic_hourly_v1`, `traffic_features_v1`,
  `road_image_manifest_v1`, and `traffic_window_metrics_v1`, published under
  `/gold/products/` and independently read back.
- **Controlled performance evidence:** four strategies with one excluded warm-up
  and three measured runs each, preserved query plans, and full measurement CSV.
- **Traceable dashboard:** modular Streamlit/Plotly app with **eight pages**:
  the original five (Overview; Traffic Analytics; Streaming Analytics; Data
  Products; Quality & Performance) reading only verified local read-back products
  and recorded reports, plus three advanced-extension pages (Mobility Graph
  Analytics; Semantic Data Discovery; API Explorer — see section 20). Each page
  shows source attribution and a traceability panel; streaming is labelled
  **Historical Kafka/Flink Event Replay** with an **at-least-once** boundary, and
  KITTI is disclosed as metadata-only.

## 5. Technology Stack

| Layer | Technology / version | Notes |
|---|---|---|
| Host | Windows 11, Python 3.12.6 venv, Git 2.45.1 | 8 logical CPUs, 7.92 GiB RAM |
| Container runtime | Docker Desktop 4.100.1, Engine 29.9.3, Compose v5.7.1 | Docker VM ≈ 3.78 GiB RAM, 8 CPUs |
| Distributed storage | Apache Hadoop HDFS 3.5.0 (`sctp/hadoop:3.5.0`) | NameNode + 3 DataNodes, replication 3 |
| Batch engine | Apache Spark 4.3.0 / Scala 2.13 (`sctp/spark:4.3.0`) | Standalone, 1 worker, 8 shuffle partitions |
| Stream broker | Apache Kafka 4.4.0 (`sctp/kafka:4.4.0`) | Single KRaft broker, 5 topics, 3 partitions each |
| Stream processor | Apache Flink 1.20.5 / PyFlink (`sctp/flink:1.20.5`) | Kafka connector 3.4.0-1.20 |
| Shared runtime | OpenJDK 17.0.21.1 (`sctp/base-jre17:1.0`) | Python 3.10.12 inside engine images |
| Data formats | Apache Parquet (Snappy), CSV, JSON, JSONL | HDFS default FS `hdfs://namenode:9000` |
| Python libraries | pandas 2.2.3, pyarrow 18.1.0, PyYAML 6.0.2, requests 2.32.3, kafka-python-ng 2.2.3 | Pinned in `requirements.txt` |
| Dashboard | Streamlit 1.41.1, Plotly 5.24.1, pandas 2.2.3, PyArrow 18.1.0 | Host-side, bound to `http://127.0.0.1:8501`; no new packages installed |
| Tests | pytest 8.3.4 / unittest modules | 9 unit modules, 4 integration modules |

Engine images are built from official Apache binary distributions on
`ubuntu:22.04` because Docker Hub was unreachable from the project network; the
versions and topology remain comparable to the course stack. See
`docs/ENVIRONMENT_REPORT.md` and `docs/DECISIONS.md`.

## 6. Architecture

```text
Windows 11 host (8 GB RAM)
  Streamlit dashboard on host .venv (~430 MiB private memory) -> reads verified local artifacts only
  Docker Desktop VM (~3.78 GiB RAM, 8 CPUs)
    storage profile (always on)
      NameNode:9870/9000 + DataNode x3, replication=3
      HDFS: /raw  /silver  /gold  /benchmark
    batch profile (one at a time, stopped before streaming)
      Spark master:8080/7077 + one worker (8 shuffle partitions)
    streaming profile (one at a time, stopped before batch/benchmark)
      Kafka 4.4.0 (KRaft) + Flink JobManager/TaskManager (UI 18083 -> 8081)
      checkpoints/savepoints on persistent named volumes
```

**Batch flow:** official downloads → `data/raw/` → HDFS `/raw/*` → Spark
validation/quarantine/dedupe → `/silver/*` → Gold products, SQL analytics,
quality/lineage reports and benchmark datasets.

**Streaming flow:** HDFS `/silver/uci_traffic_clean` export → replay producer →
Kafka `traffic.events` → PyFlink validate/dedupe/event-time window → Kafka
`traffic.window.metrics` plus invalid/late/duplicate side topics → read-back
materialization → HDFS staging → byte-identical publication of
`traffic_window_metrics_v1`.

The detailed topology, data flow, and failure boundaries are in
`docs/ARCHITECTURE.md`. Streaming design and measured execution are in
`docs/STREAMING_DESIGN.md`, `docs/STREAMING_ARCHITECTURE.md`,
`docs/STREAMING_PROCESSING_REPORT.md`, and `docs/STREAMING_RECOVERY_REPORT.md`.

## 7. Data Sources

| Source | Official page / acquisition | Acquired volume | License / boundary |
|---|---|---|---|
| UCI Metro Interstate Traffic Volume | <https://archive.ics.uci.edu/dataset/492/metro+interstate+traffic+volume> — ZIP CSV; citation: Hogue, J. (2019), DOI `10.24432/C5X60B` | **48,204 rows**; I-94 westbound, ATR station 301, 2012-10-02 to 2018-09-30 local CST | CC BY 4.0; fixed UTC−06:00 interpretation, original timestamp retained |
| Open-Meteo Historical Weather API | <https://open-meteo.com/en/docs/historical-weather-api> — archive API, Minneapolis reference point, 2012-10-02 to 2018-09-30 | **52,560 hourly rows** | Open-Meteo current terms; reanalysis grid series, not a station measurement |
| NYC TLC Yellow Taxi Trip Records | <https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page> — `yellow_tripdata_2024-01.parquet` | **2,964,624 rows**, 19 columns | NYC TLC terms of use, no accuracy warranty; taxi trips are a separate mobility semantic |
| KITTI Object Detection | <https://www.cvlibs.net/datasets/kitti/eval_object.php> — official label archive; metadata-only | **7,481 label files**, 51,865 objects; 0 images downloaded | Research use; image download requires registration + ~12 GB; only label metadata is redistributed |

Manifests with acquisition timestamps, hashes, row counts, schemas, and known
limitations are in `data/manifests/` and mirrored in `evidence/AC01/`. Raw
downloads under `data/raw/` are local and ignored by Git. Sources are never
summed across incompatible grains: taxi trips are not road-sensor counts, and
KITTI label rows are not images.

## 8. Bronze, Silver, and Gold Layers

| Layer | HDFS location | Producer | Contents / observed volume |
|---|---|---|---|
| Bronze | `/raw/uci`, `/raw/open_meteo`, `/raw/tlc`, `/raw/kitti` | Ingestion + `scripts/25_upload_bronze_t03.ps1` | Byte-identical source copies with replication 3: UCI CSV 48,204 rows; weather CSV 52,560; TLC Parquet 2,964,624; KITTI metadata CSV |
| Silver | `/silver/uci_traffic_clean` | Spark batch | Typed, valid, deduplicated UCI traffic: **40,565 rows** |
| Silver | `/silver/weather_hourly_clean` | Spark batch | Typed weather partitioned by year: **52,560 rows** |
| Silver | `/silver/tlc_trips_clean` | Spark batch | Valid distinct taxi trips partitioned by pickup date: **2,926,120 rows** |
| Gold products | `/gold/products/traffic_hourly_v1`, `/gold/products/traffic_features_v1` | Spark batch | Batch analytics products: **40,565 rows each** |
| Gold products | `/gold/products/road_image_manifest_v1`, `/gold/products/traffic_window_metrics_v1` | T07 publisher | Metadata-only KITTI manifest **7,481 rows**; streaming window metrics **13,000 rows** |
| Gold staging | `/gold/staging/streaming/traffic_window_metrics_v1/` | T04 materializer | Verified 208,211-byte staging Parquet, preserved as publication source |
| Extra dataset | `/gold/products/tlc_daily_zone_v1` | Spark batch | Additional analytical dataset **6,947 rows**; not a substitute for any official product |
| Analytics / quality | `/gold/analytics`, `/gold/quality` | Spark batch | SQL analysis outputs and quarantine/duplicate samples (with local copies under `outputs/reports/` and `evidence/`) |

HDFS runs with replication factor 3. `evidence/AC02/` records the DFS report
(3 live DataNodes), replication configuration, `fsck`, raw listing, byte-identical
round trip, and Spark read/write proof. `evidence/AC07/hdfs_gold_products_fsck.txt`
records a healthy `/gold/products` tree.

## 9. Spark Batch Processing

The full product-mode batch is implemented in
`src/batch/spark_traffic_pipeline.py` and launched by
`scripts/30_run_batch.ps1 -Mode full`. The verified run on 2026-12-16 completed
with exit code 0 as application `app-20261216003712-0005` in **877.782 s**.

Reconciliation results (from `outputs/reports/spark_batch_summary.json` and
`evidence/AC03/`):

| Source | Input | Accepted | Quarantined | Duplicates | Reconciliation |
|---|---:|---:|---:|---:|---|
| UCI traffic | 48,204 | 40,565 | 10 (`invalid_temperature`) | 7,629 | passed: `48,204 = 40,565 + 10 + 7,629` |
| Open-Meteo weather | 52,560 | 52,560 | 0 | 0 | passed: `52,560 = 52,560` |
| NYC TLC trips | 2,964,624 | 2,926,120 | 38,371 | 133 | passed: `2,964,624 = 2,926,120 + 38,371 + 133` |

TLC quarantine reasons: `invalid_fare_amount` 37,454, `nonpositive_duration`
870, `invalid_trip_distance` 25, `pickup_outside_period` 18, and
`implausible_duration` 16. Distinct business records are 2,926,120, meeting the
1M+ scale target. Hourly and feature products both have 40,565 rows; the
temporal split cutoff is `2017-10-13T14:00:00+00:00` (chronological, never
random). Independent Spark read-back verified **14/14** HDFS Parquet output
paths with exact counts, and all checked `fsck` paths were HEALTHY with average
replication 3.0.

Detailed transformations, units, time semantics, and leakage controls are in
`docs/DATA_TRANSFORMATION_REPORT.md` and `docs/SPARK_BATCH_PROCESSING.md`.

## 10. Kafka and Flink Streaming

Streaming uses real containers: Apache Kafka 4.4.0 and PyFlink 1.20.5 on the
existing Compose topology. No traffic values are fabricated by Python; eight
labelled edge-case records are injected explicitly and distinguished from
genuine Silver events.

- **Topics:** `traffic.events`, `traffic.window.metrics`,
  `traffic.events.invalid`, `traffic.events.late`, and
  `traffic.events.duplicate`; each has 3 partitions and replication factor 1
  (single broker), with retention configured so historical event-time output is
  not expired by wall-clock retention.
- **Event-time processing:** 5-minute tumbling windows, 60 s bounded
  out-of-orderness, 120 s allowed lateness, keyed deduplication by `event_id`,
  and expired-late routing to `traffic.events.late`.
- **Recorded replay and outcome accounting:** the initial replay acked **12,008**
  records (12,000 genuine historical Silver events + 8 labelled injections) with
  0 failed; the recovery test added 1,000 genuine backfill events while Flink
  was down. Final accounting is **13,009 = 5 invalid + 2 duplicate + 1 late +
  13,000 contributing + 1 open-tail buffered**. The materialized product has
  **13,000 distinct window rows**, sum of `event_count` = 13,000, and sum of
  `traffic_count_total` = 42,529,890.
- **Recovery:** the savepoint/outage/resume test passed: savepoint
  `file:/opt/flink/savepoints/savepoint-c892b1-9092837b660a`, job cancel, Kafka
  outage (producer exit 1), Kafka restart, 1,000-event backfill while Flink was
  down, resume from savepoint (new job ID `049035e1da3623744202a5f80b108105`),
  metrics growth beyond the pre-resume offset, and a re-sent event routed to the
  duplicate topic.
- **Delivery boundary:** the Kafka sink is **at-least-once**
  (`at_least_once_kafka_sink`). No end-to-end exactly-once claim is made. One
  accepted open-tail event at `2014-06-08T04:00:00Z` remains buffered in Flink
  window state and is intentionally excluded from the 13,000 materialized rows.

Evidence is in `evidence/AC04/` (`streaming_summary.json` has
`status=verified`), with the mirrored recovery evidence in
`evidence/AC08/recovery/`. Reports are in `docs/STREAMING_ARCHITECTURE.md`,
`docs/STREAMING_PROCESSING_REPORT.md`, and `docs/STREAMING_RECOVERY_REPORT.md`.
The separate T08 idempotent ingestion rerun (`scripts/58_rerun_idempotency.ps1`,
`evidence/AC08/rerun/`) was executed twice and passed; AC08 is verified. The
heavy Spark/Flink profiles were blocked by the host RAM guard and are recorded
honestly as **BLOCKED**, not as new execution.

## 11. Data Quality and Governance

The quality model assigns every input row exactly one disposition: **accepted**,
**quarantined** (one or more rules violated, all reasons retained), or
**duplicate** (valid but not the first row for the business key). A reconciliation
assertion `raw = accepted + quarantined + duplicates` must hold or the job
aborts. Rule definitions are in `src/quality/rules.py` and implemented as Spark
column rules; boundary behavior is covered by `tests/unit/test_quality_rules.py`.

Observed quality outcomes are recorded in `outputs/reports/quality_report.json`
and `evidence/AC03/quality_report.json` (also mirrored in `evidence/AC05/`),
with lineage in `outputs/reports/lineage.json` (9 nodes). Both UCI and TLC
reconciliation checks passed. Contracts in `contracts/*.schema.json` define
types, required fields, formats (including RFC 3339 `date-time`), and product
semantics; publication validates all rows and records business-rule checks.

Governance practices include source manifests with SHA-256 hashes and licenses,
explicit semantic separation between sources, no fabricated or synthetic
evidence, preservation of raw data locally under an ignored directory, and
honest disclosure of every limitation and blocked heavy rerun. See
`docs/DATA_QUALITY_REPORT.md`, `docs/DATA_CONTRACTS.md`, and
`docs/DATA_PRODUCT_CATALOGUE.md`.

## 12. Four Official Data Products

Exactly four mandatory Gold products are assessed for T07/AC07. All are Apache
Parquet (Snappy) under HDFS `/gold/products/`, version `1.0.0`, and were
independently read back from a fresh HDFS download and validated by PyArrow and
the JSON contracts with full-row checks:

| Product | Engine / layer | Records | Grain / business key | Contract validation |
|---|---|---:|---|---|
| `traffic_hourly_v1` | PySpark 4.3.0 / Gold | 40,565 | one row per `road_id` and UTC hour (I94-WB westbound) — key `(road_id, window_start_utc)` | passed: 40,565 rows checked, 0 failed; business checks 15/15 |
| `traffic_features_v1` | PySpark 4.3.0 / Gold | 40,565 | one row per `road_id` and UTC hour; chronological `temporal_split` train/test — key `(road_id, window_start_utc)` | passed: 40,565 rows checked, 0 failed; business checks 19/19 |
| `road_image_manifest_v1` | PyArrow / Gold | 7,481 | one row per KITTI training image ID, metadata-only (no image pixels) — key `image_id` | passed: 7,481 rows checked, 0 failed; business checks 23/23 |
| `traffic_window_metrics_v1` | PyFlink 1.20.5 + Kafka / Gold | 13,000 | one row per `road_id` and five-minute event-time window — key `(road_id, window_start_utc)` | passed: 13,000 rows checked, 0 failed; business checks 24/24 |

`evidence/AC07/product_readback_verification.json` records **4/4 passed**
(`all_passed=true`) from independent HDFS read-back; `outputs/products/product_catalog.json`
and `docs/DATA_PRODUCTS.md` / `docs/DATA_PRODUCT_CATALOGUE.md` document full
SHA-256 hashes and consumer notes. Re-running publication with identical
artifacts records `unchanged_existing_identical` without overwriting; differing
products are refused unless `--replace-existing` archives them under
`/gold/products/_archive/` first. `tlc_daily_zone_v1` is retained as an
additional analytical dataset in `additional_datasets` and is never counted as
one of the four mandatory products.

Key honest product notes: `average_speed_kmh` is null in every
`traffic_hourly_v1` row because UCI has no speed field; KITTI rows have
`image_available=false`, null `file_size_bytes`, and null `sha256` by design;
`traffic_window_metrics_v1` is a byte-identical publication of the preserved
T04 staging Parquet and inherits the at-least-once boundary. See
`docs/DATA_PRODUCTS.md` for per-product limitations and consumption guidance.

## 13. SQL Analytics and Performance

**SQL analyses (T03):** five Spark SQL queries run against the Gold/batch data
and are stored as SQL, CSV, and physical/execution plan files under
`outputs/reports/sql/` and `evidence/AC03/sql/`:

| Query | Purpose | Output rows |
|---|---|---:|
| `q1_hourly_volume_profile` | Average traffic volume by UTC hour | 24 |
| `q2_weekday_weekend` | Weekday vs weekend traffic profile | 2 |
| `q3_monthly_traffic_distribution` | Monthly traffic distribution | 64 |
| `q4_tlc_daily_trips` | Daily NYC TLC trip counts (separate semantic) | 31 |
| `q5_tlc_weekday_weekend` | TLC weekday vs weekend comparison | 2 |

**Performance experiments (T06):** `scripts/40_run_benchmark.ps1` executed
four strategies on the 238,959-row TLC subset (`2024-01-01` inclusive to
`2024-01-04` exclusive), with one warm-up per strategy excluded from statistics
and three measured uncached runs per strategy:

| Experiment / strategy | Median (s) | Min–Max (s) |
|---|---:|---:|
| A: CSV full aggregation | 0.479 | 0.311–0.488 |
| A: Parquet full aggregation | 0.205 | 0.199–0.375 |
| B: unpartitioned Parquet date filter | 0.206 | 0.201–0.302 |
| B: partitioned Parquet date filter | 0.203 | 0.198–0.229 |

Input sizes were 20,465,042 bytes CSV, 5,158,966 bytes Parquet, and 5,172,922
bytes partitioned Parquet. Spark DataFrame cache was cleared between runs, but
OS/HDFS page cache was not explicitly dropped; this and other validity threats
are documented in `docs/PERFORMANCE_REPORT.md`. Raw evidence is in
`outputs/benchmarks/` (`benchmark_report.json`, `performance_runs.csv`,
`plans/`) and `evidence/AC06/`.

## 14. Dashboard and Visualisation

The official dashboard identity for SCTP is:

| Element | Value |
|---|---|
| Page title | `Smart City Traffic Data Platform` |
| Brand | `SCTP` |
| Subtitle | `Distributed Traffic Analytics and Streaming Platform` |

The dashboard is implemented in `src/visualisation/dashboard.py` (with
`src/visualisation/app.py` as a compatibility wrapper), modules under
`src/visualisation/components/` and `src/visualisation/data/`, and the launcher
`scripts/90_run_dashboard.ps1` (compatibility alias `scripts/95_start_dashboard.ps1`).
It has **eight pages**: the original five verified pages plus three extension pages
(see section 20).

**Frontend redesign — SCTP Intelligence Console (2026-12-18):** the presentation
layer now uses a centralized dark navy/cyan/teal design system
(`src/visualisation/components/theme.py`, `layout.py`, `charts.py`, and the matching
`.streamlit/config.toml`), a grouped **PLATFORM / INTELLIGENCE / DEVELOPER** sidebar
over the single native radio widget, a compact command bar separating session
refresh clock, verified recorded snapshot and live API `/health`, premium KPI cards
(native `st.metric` retained), interactive Plotly chart styling, explicit historical
replay and offline states, and an OpenAPI-driven API catalogue. Page semantics,
verified data values, contracts, tests, graph/vector/API behaviour and all older
screenshots are unchanged. Design rules are in `docs/UI_DESIGN_SYSTEM.md`; changes
and verification results are in `docs/FRONTEND_REDESIGN_REPORT.md`; redesigned
screenshots and verification records are in `evidence/extensions/X04/redesign/`.
Final-code verification: 85 core unit + 52 core integration + 10 extension unit
+ 12 targeted UI tests passed; headless browser checks passed for all 8 pages at
1920×1080, 1600×900, 1366×768 and 1280×720; real API-offline captures were taken
with the API stopped, then the API was restarted and its lazy `discovery_open`
transition was verified by a live semantic search.

1. **Overview** — identity, recorded-run KPI cards, source inventory, exactly
   four official products, acceptance matrix and last verified run status
   (explicitly not live service status).
2. **Traffic Analytics** — `traffic_hourly_v1` and `traffic_features_v1` with
   filters on actual fields, hourly/monthly profiles, distributions, weekday vs
   weekend, and the chronological 32,128 train / 8,437 test split without model
   training or leakage.
3. **Streaming Analytics** — `traffic_window_metrics_v1` labelled **Historical
   Kafka/Flink Event Replay**, at-least-once sink (never exactly-once), recorded
   last-verified recovery/run information, side-topic routing and the savepoint →
   Kafka outage → resume → duplicate-resend evidence case.
4. **Data Products** — exactly `traffic_hourly_v1`, `traffic_features_v1`,
   `road_image_manifest_v1`, `traffic_window_metrics_v1` with catalog/schema/
   contract verification and samples; KITTI metadata-only disclosure (7,481
   labels, `image_available=false`, unavailable image sizes/SHA-256, no
   fictional previews); `tlc_daily_zone_v1` separated as additional analytics.
5. **Quality & Performance** — UCI/TLC/weather reconciliation, executable rules,
   provenance/lineage, Spark SQL Q1–Q5 outputs (TLC semantically separate), and
   measured benchmark values (CSV median 0.479 s vs Parquet 0.205 s, ≈2.34×
   faster, ≈3.97× smaller; partitioned 0.203 s vs unpartitioned 0.206 s with
   little measured speed improvement).
6. **Mobility Graph Analytics** (X01) — NYC TLC zone OD graph: 262 zones,
   26,029 directed edges, 2,773,811 trips, weighted degree, PageRank, weighted
   betweenness (`1/log1p(trip_count)` distance) and 4 Louvain communities;
   explicitly labelled OD mobility, not a physical road network, with no invented
   zone names or coordinates.
7. **Semantic Data Discovery** (X02) — local BGE-small/FastEmbed + persistent
   Qdrant search over 58 project documents (658 chunks), metadata filters,
   recorded 36-query evaluation, and an explicit offline message if the REST API
   is stopped; no LLM-generated answers.
8. **API Explorer** (X03) — live read-only REST API health, endpoint catalogue,
   products, graph metrics, benchmarks, quality summary and OpenAPI link; clear
   offline message with the start command when the API is not running.

Product charts load the verified local read-back copies under
`evidence/AC07/readback_copies/<product>/`, verify file SHA-256 against
`outputs/products/product_catalog.json`, compare row counts, and validate the
schema and every row against `contracts/<product>.schema.json`; missing or
invalid sources render an explicit error panel. Every page shows source
attribution and a **Data source & traceability** panel backed by
`src/visualisation/data/source_trace.py` and
`docs/VISUALISATION_SOURCE_TRACE.md` (26 field-level entries covering page,
product/report, file/HDFS path, fields, transformations, units, filters and
limitations, including the four extension-page entries).

The dashboard was launched with `scripts/90_run_dashboard.ps1` on
`http://127.0.0.1:8501`; `/_stcore/health` returned HTTP 200 `ok`. Real captures
and the test report are in `evidence/AC09/`: `dashboard.png`,
`page_traffic_analytics.png`, `page_streaming_analytics.png`,
`page_data_products.png`, `page_quality_performance.png`,
`dashboard_test_report.json` (14/14 checks true), and `dashboard_startup.log`.
See `docs/DASHBOARD_GUIDE.md` for architecture, run, test and re-capture
instructions.

## 15. Deployment and Operations

Deployment uses Docker Compose with two files (`compose.yaml` and
`compose.lowmem.yaml`) and sequential profiles:

| Profile | Containers | Approximate memory caps |
|---|---|---:|
| `storage` (always on) | NameNode 512m + 3 × DataNode 300m | ~1.4 GB |
| `batch` | Spark master 1200m + one worker 1350m | ~2.55 GB |
| `streaming` | Kafka 640m + Flink JobManager 750m + TaskManager 1000m | ~2.4 GB |

Rule: never run `batch` and `streaming` simultaneously. HDFS owns the persistent
data volumes; checkpoints/savepoints and other named volumes are likewise
preserved. Destructive operations (`git reset --hard`, `git clean -fd`,
`docker system prune`, `docker volume prune`, `docker compose down -v`) are
prohibited, and no Docker volume or HDFS data was removed during cleanup. The
dashboard runs on the host venv to save VM memory. Images are defined under
`deployment/{base,hadoop,spark,kafka,flink,streamlit}/` and built by
`scripts/05_build_images.ps1`. Service UIs when running: NameNode
`http://localhost:9870`, Spark master/UI `http://localhost:8080`, Flink UI
`http://localhost:18083` (mapped to container 8081 by the low-memory overlay),
and dashboard `http://localhost:8501`. After verification, heavy profiles are
stopped; `scripts/99_stop_all.ps1` stops services without deleting data. See
`docs/ARCHITECTURE.md`, `docs/ENVIRONMENT_REPORT.md`, and the detailed runbook
in `scripts/`.

## 16. Testing and Verification

Automated testing and final verification are run with the project virtual
environment:

```powershell
.\.venv\Scripts\python.exe -m compileall -q src tests
.\scripts\80_run_tests.ps1
.\scripts\90_collect_evidence.ps1
```

Recorded results from the 2026-12-17 final state:

| Check | Result |
|---|---|
| Unit tests | **85 passed, 0 skipped** (`evidence/_tests/unit_tests.xml`) |
| Integration tests | **52 passed, 0 skipped** (`evidence/_tests/integration_tests.xml`) |
| `compileall` | exit code 0 (Python bytecode compilation of `src`, `tests`, `scripts`) |
| Docker Compose configuration | `docker compose -f compose.yaml -f compose.lowmem.yaml config --quiet` exit code 0 |
| Acceptance matrix | **9 verified (AC01–AC09), 0 partial, 0 pending** (`acceptance.py` exit 0) |
| Product read-back | **4/4 passed**, full-row contract validation 0 failed rows |
| Dashboard live check | `http://127.0.0.1:8501/_stcore/health` HTTP 200 `ok`; five AppTest pages rendered without exceptions; five real screenshots captured |
| HDFS product safety | Four official products present, `/gold/products` HEALTHY, 0 missing/corrupt blocks |
| Extension tests (X01–X04) | graph/discovery unit tests + API/dashboard-extension integration tests, JUnit XML under `evidence/extensions/tests/` (`scripts/103_test_extensions.ps1`) |
| Extension evaluation | `evidence/extensions/extension_acceptance_matrix.json` — all extension criteria verified |

Integration tests include ingestion artifacts, batch reconciliation and SQL
outputs, streaming/recovery evidence, benchmark method checks, product
publication, PyArrow read-back of the HDFS-downloaded product copies, dashboard
artifact/source validation, historical replay and KITTI disclosures, and
Streamlit AppTest rendering of all five dashboard pages. AC08 is verified by two
idempotent reruns and two deployment restart cycles; AC09 is verified by the
dashboard evidence, traceability document, and passing tests in
`evidence/AC09/`. Full cleanup details are in `docs/CLEANUP_AUDIT.md`.

## 17. Reproducibility

**Prerequisites:** Windows 11 with Docker Desktop (Linux containers), Python
3.12 with `.venv`, Git, at least 8 GiB free disk (downloads abort below that
guard), and network access to the official data sources and local image build
inputs. Raw data are downloaded into ignored `data/raw/`; no credentials or
secrets are required.

**End-to-end command sequence (PowerShell, from the project directory
`04-projects/231091015/`):**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

.\scripts\00_env_check.ps1            # host/Docker evidence
.\scripts\05_build_images.ps1         # build local engine images
.\scripts\10_acquire_data.ps1         # UCI, Open-Meteo, TLC, KITTI labels
.\scripts\20_start_storage.ps1        # HDFS topology
.\scripts\25_upload_bronze_t03.ps1    # upload verified Bronze sources when needed
.\scripts\30_run_batch.ps1 -Mode full # Spark batch, Silver/Gold, SQL, quality
.\scripts\40_run_benchmark.ps1        # CSV/Parquet and partition experiments
.\scripts\45_stop_batch.ps1           # free VM memory before streaming
.\scripts\50_start_streaming.ps1      # Kafka + Flink + job
.\scripts\55_replay_streaming.ps1     # historical replay + labelled injections
.\scripts\56_recovery_test.ps1        # savepoint/outage/resume test
.\scripts\58_rerun_idempotency.ps1     # idempotent ingestion rerun + AC08 evidence
.\scripts\60_materialize_streaming.ps1
.\scripts\65_build_streaming_summary.ps1
.\scripts\70_publish_products.ps1     # publish + independent HDFS read-back
.\scripts\80_run_tests.ps1
.\scripts\90_collect_evidence.ps1
.\scripts\90_run_dashboard.ps1         # preflight + local dashboard on 127.0.0.1:8501
.\.venv\Scripts\python.exe scripts\92_capture_dashboard.py  # optional real screenshot capture while running
.\scripts\99_stop_all.ps1             # stop containers; never deletes volumes

# --- Optional advanced extensions (X01–X05), sequential only ---
.\.venv\Scripts\python.exe -m pip install -r requirements-extensions.txt
.\scripts\101_build_mobility_graph.ps1      # X01 graph from Silver (requires HDFS)
.\scripts\102_build_discovery_index.ps1     # X02 local index + 36-query evaluation (API stopped)
.\scripts\104_start_api.ps1                 # X03 read-only API on 127.0.0.1:8000
.\scripts\103_test_extensions.ps1           # extension tests + JUnit evidence
```

Heavy profiles are strictly sequential and resumable in stages; HDFS data and
named Docker volumes persist across stops. Actual observed numbers, application
IDs, timestamps, and logs are preserved under `outputs/` and `evidence/` rather
than retyped here. Environment caveats and mitigations are in
`docs/ENVIRONMENT_REPORT.md`, method notes in
`docs/SPARK_BATCH_PROCESSING.md`, `docs/STREAMING_ARCHITECTURE.md`, and
`docs/PERFORMANCE_REPORT.md`, and decisions in `docs/DECISIONS.md`.

## 18. Screenshots and Results

**Redesigned screenshots (2026-12-19 UTC):** Real 1920×1080 viewport captures
of the **SCTP Intelligence Console** redesign for all eight pages are stored
under `evidence/extensions/X04/redesign/`: `overview.png`,
`traffic_analytics.png`, `streaming_analytics.png`, `data_products.png`,
`quality_performance.png`, `mobility_graph_analytics.png`,
`semantic_data_discovery.png`, `api_explorer.png`, with `capture_log.json`,
`browser_verification.json`, `interaction_verification.json`,
`api_lazy_open_probe.json` and test logs/JUnit XML alongside. Real
API-offline captures are `api_explorer_offline.png` and
`semantic_data_discovery_offline.png`. The original AC09 and X04 screenshots are
preserved unchanged.

**Screenshots:** Real captures from the running dashboard are stored under
`evidence/AC09/`: `dashboard.png` (Overview, 1600×1250) and
`page_traffic_analytics.png`, `page_streaming_analytics.png`,
`page_data_products.png`, `page_quality_performance.png`. They were captured via
headless Chrome DevTools after Streamlit rendered the expected page content.
No placeholder or simulated screenshot is presented as evidence.

**Recorded results available for the demo/review:**

1. **AC01 ingestion:** 4 official sources, manifests + inventory in
   `evidence/AC01/` and `data/manifests/` (UCI 48,204; Open-Meteo 52,560; TLC
   2,964,624; KITTI 7,481 labels/51,865 objects metadata-only).
2. **AC02 storage:** 3 live DataNodes, replication 3, HEALTHY `fsck`, Spark
   read/write proof in `evidence/AC02/`.
3. **AC03 batch:** full batch application `app-20261216003712-0005`, balanced
   reconciliation, 14/14 independent HDFS read-back paths, 5 SQL analyses in
   `evidence/AC03/` and `outputs/reports/`.
4. **AC04 streaming:** 13,000 contributing events, 5 invalid, 1 late, 2
   duplicate, 1 open-tail buffered, savepoint recovery passed; evidence in
   `evidence/AC04/` and reports in `docs/STREAMING_*_REPORT.md`.
5. **AC05 quality:** UCI/TLC reconciliation passed; quality report and lineage
   in `outputs/reports/`, `evidence/AC03/`, `evidence/AC05/`.
6. **AC06 performance:** 4 strategies × 3 measured runs + warm-up, plans and
   measurements in `evidence/AC06/` and `outputs/benchmarks/`.
7. **AC07 products:** four official products published and independently read
   back from HDFS, 4/4 passed, 0 contract failures; evidence in `evidence/AC07/`,
   catalogue in `outputs/products/product_catalog.json` and
   `docs/DATA_PRODUCT_CATALOGUE.md`.
8. **AC08 recovery and rerun:** savepoint/cancel/Kafka outage/backfill/resume/
   duplicate resend evidence in `evidence/AC08/recovery/` (passed); two
   idempotent ingestion reruns and two deployment restart cycles in
   `evidence/AC08/rerun/` passed with all four products preserved, so AC08 is
   verified.
9. **AC09 visualisation:** five-page dashboard with verified-artifact loading,
   source trace (`docs/VISUALISATION_SOURCE_TRACE.md`, 26 entries), historical
   replay and KITTI disclosures, 38 dashboard tests, real run and five PNG
   captures under `evidence/AC09/`; `dashboard_test_report.json` 14/14 checks
   true; AC09 verified (9/9 acceptance criteria).
10. **Extension screenshots (X04):** real captures of the three new pages
    (`Mobility Graph Analytics`, `Semantic Data Discovery`, `API Explorer`) are
    stored under `evidence/extensions/X04/` with a capture log; see section 20.
11. **Extension evidence (X01–X03):** graph verification/build record
    (`evidence/extensions/X01/`), discovery index manifest/evaluation/model record
    (`evidence/extensions/X02/`), API test and endpoint smoke results
    (`evidence/extensions/X03/`), and the extension acceptance matrix
    (`evidence/extensions/extension_acceptance_matrix.json`).

## 19. Limitations and Known Gaps

- **T08/AC08 completed; heavy reruns blocked:** the separate idempotent
  ingestion rerun (`scripts/58_rerun_idempotency.ps1`, `evidence/AC08/rerun/`)
  was executed twice and passed, and two storage restart cycles preserved all
  four products. The heavy Spark batch and Kafka/Flink profiles were not rerun
  because host available RAM was below the 1.5 GiB guard; they are recorded as
  **BLOCKED**, not as new execution.
- **Dashboard scope:** the dashboard reads preserved local artifacts and is not
  a live cluster monitor; Ops/status cards are explicitly last-verified recorded
  values while Spark/Kafka/Flink containers are stopped. KITTI previews are
  absent by design because only label metadata is available. Product data is
  restricted to the single I-94 segment (except separate NYC TLC analyses).
- **KITTI is metadata-only:** images require registration and ~12 GB; only label
  metadata is acquired. `road_image_manifest_v1` truthfully records
  `image_available=false` and null size/sha256 for every row; this is
  contract-compliant and documented in `evidence/AC07/kitti_limitations.json`,
  not treated as a hidden gap.
- **Single-road traffic scope:** UCI covers one I-94 westbound segment
  (I94-WB), not a city-wide network. Traffic volumes are not joined to weather;
  Open-Meteo is an independent reanalysis series.
- **Taxi semantics:** NYC TLC trips measure taxi activity, not road-sensor
  counts, and are never joined to I-94 traffic.
- **Time interpretation:** UCI local CST timestamps use a fixed UTC−06:00
  interpretation without full DST reconstruction; original timestamp text is
  retained.
- **Delivery guarantee:** the Kafka sink is at-least-once
  (`at_least_once_kafka_sink`), never exactly-once; the materialized product
  has 13,000 distinct window rows and excludes the one accepted open-tail event.
- **Resource constraints:** the Docker VM has ~3.78 GiB RAM; batch and streaming
  profiles cannot run concurrently, the dashboard runs on the host, and page
  cache was not explicitly dropped in the benchmark.
- **No speed field:** `average_speed_kmh` is null for every `traffic_hourly_v1`
  row because the source does not publish speed.
- **Submission mechanics:** no commit or push has been made from this session;
  creating/pushing the personal Gitee fork remains a human student step.
- **Extensions are additive, not official core products:** `zone_mobility_graph_v1` and
  the discovery index are extension outputs; the four official T07 products, contracts,
  checksums and HDFS paths are unchanged.
- **Graph semantics:** the graph is NYC TLC taxi origin–destination mobility, not a
  physical road network; no official zone lookup/geometry was available locally, so only
  genuine zone IDs are shown. Betweenness uses the documented `1/log1p(trip_count)`
  distance transform (not travel time). Communities are a descriptive undirected
  projection.
- **Discovery semantics:** the 58-document corpus is project documentation; the 36-query
  relevance set was authored manually, so absolute retrieval scores are modest
  (Recall@5 0.5602, MRR@5 0.6528 vs BM25 0.5972 / 0.5667; success@5 0.8889 for both).
  Local persistent Qdrant permits one owner process only. The local ONNX model was obtained via
  a mirror after the canonical download timed out (SHA-256 recorded). No LLM answers are
  generated.
- **REST API scope:** local single-process read-only service on `127.0.0.1:8000`, no
  authentication/TLS, first sample call per product validates checksums and is slow
  (~6.8 s observed).
- **HDFS unavailable during final packaging:** Docker Desktop/HDFS was stopped before the
  final evidence pass; graph outputs were re-verified (not rebuilt) and this is recorded
  in `evidence/extensions/X01/build_record.json`.

## 20. Advanced Extensions (X01–X05)

The extensions are additive and were evaluated without rerunning the core Spark/Kafka/Flink
pipeline. Core acceptance remains **9/9 verified** (AC01–AC09).

| Extension | Deliverable | Key recorded result | Evidence |
|---|---|---|---|
| **X01 Graph Analytics** | `outputs/extensions/graph/` (`zone_mobility_graph_v1`) | 262 zones, 26,029 directed edges, 2,773,811 trips, 4 communities (modularity 0.2082), 10/10 verification checks, 28.17 s build | `evidence/extensions/X01/` |
| **X02 Semantic Discovery** | persistent Qdrant + manifest/evaluation under `outputs/extensions/discovery/` | 58 docs, 658 chunks, 384-d BGE-small ONNX; 36 queries: Recall@5 0.5602, MRR@5 0.6528, success@5 0.8889 vs BM25 0.5972/0.5667/0.8889 | `evidence/extensions/X02/` |
| **X03 REST API** | `src/api/` FastAPI on `127.0.0.1:8000`, 13 GET endpoints | 9/9 integration tests passed; all endpoints HTTP 200; writes 405; CORS restricted to local dashboard origins | `evidence/extensions/X03/` |
| **X04 Dashboard integration** | pages 6-8 in `src/visualisation/dashboard.py`; all 8 pages restyled as the SCTP Intelligence Console (2026-12-18/19) | 8 pages; original 5 data/results preserved; real API-offline captures on pages 7-8; redesigned 1920×1080 captures and verification for all 8 pages at 4 viewports | `evidence/extensions/X04/` (`redesign/` for the 2026-12-18/19 screenshots and verification) |
| **X05 Evaluation & docs** | extension tests, 6 extension docs, acceptance matrix | see `docs/EXTENSION_EVALUATION_REPORT.md` | `evidence/extensions/` |

**Extension documents:** `docs/EXTENSIONS_OVERVIEW.md`,
`docs/EXTENSIONS_ARCHITECTURE.md`, `docs/GRAPH_ANALYTICS_REPORT.md`,
`docs/SEMANTIC_DISCOVERY_REPORT.md`, `docs/REST_API_REFERENCE.md`,
`docs/EXTENSION_EVALUATION_REPORT.md`.

**Extension commands:**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\101_build_mobility_graph.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\102_build_discovery_index.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\103_test_extensions.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1
```

**Extension technologies and citations:** NetworkX 3.7 (Hagberg et al., 2008), Louvain
(Blondel et al., 2008), PageRank (Page et al., 1999), betweenness (Brandes, 2001),
FastEmbed / `BAAI/bge-small-en-v1.5` (Xiao et al., 2023, C-Pack), Qdrant local mode, BM25
(Robertson & Zaragoza, 2009), FastAPI, Pydantic v2, Uvicorn. Pinned versions are in
`requirements-extensions.txt`. All citations are repeated in the extension reports.

## 21. References

**Official data sources and licenses**

- Hogue, J. (2019). *Metro Interstate Traffic Volume* [Dataset]. UCI Machine
  Learning Repository. DOI: <https://doi.org/10.24432/C5X60B> — CC BY 4.0.
  <https://archive.ics.uci.edu/dataset/492/metro+interstate+traffic+volume>
- Open-Meteo Historical Weather API documentation.
  <https://open-meteo.com/en/docs/historical-weather-api>
- NYC Taxi & Limousine Commission. *TLC Trip Record Data*.
  <https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page>
- KITTI Vision Benchmark Suite. *Object Detection Evaluation*.
  <https://www.cvlibs.net/datasets/kitti/eval_object.php>

**Technology references**

- Apache Hadoop 3.5.0, Apache Spark 4.3.0, Apache Kafka 4.4.0, Apache Flink
  1.20.5, Apache Parquet, Docker Compose, Streamlit, Plotly, and PyArrow
  documentation as used in the pinned stack in `requirements.txt` and
  `deployment/`.

**Project documentation**

- `docs/PROJECT_IDENTITY.md` — official identity, naming, dashboard identity
- `docs/CLEANUP_AUDIT.md` — project/workspace audit, cleanup inventory,
  verification record
- `docs/FILE_NAMING_STANDARD.md` — naming rules and preserved exceptions
- `docs/PROJECT_STRUCTURE.md` — directory-by-directory structure
- `docs/PROGRESS.md` — audited implementation status and remaining gaps
- `docs/TASK_TRACEABILITY.md` — T01–T09 → implementation → evidence
- `docs/EVIDENCE_INDEX.md` — AC01–AC09 evidence map
- `docs/PROJECT_PLAN.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`,
  `docs/RISK_REGISTER.md`, `docs/ENVIRONMENT_REPORT.md`
- `docs/DATA_CONTRACTS.md`, `docs/DATA_PRODUCTS.md`,
  `docs/DATA_PRODUCT_CATALOGUE.md`, `docs/DATA_QUALITY_REPORT.md`,
  `docs/DATA_TRANSFORMATION_REPORT.md`
- `docs/SPARK_BATCH_PROCESSING.md`, `docs/STREAMING_DESIGN.md`,
  `docs/STREAMING_ARCHITECTURE.md`, `docs/STREAMING_PROCESSING_REPORT.md`,
  `docs/STREAMING_RECOVERY_REPORT.md`, `docs/PERFORMANCE_REPORT.md`,
  `docs/DASHBOARD_GUIDE.md`, `docs/SUBMISSION_CHECKLIST.md`,
  `docs/IMPLEMENTATION_LOG.md`
- `docs/REPRODUCIBILITY_REPORT.md` — T08/AC08 idempotency, recovery, and
  before/after evidence report
- `docs/DEPLOYMENT_GUIDE.md` — deployment topology, startup/shutdown commands,
  verified restart cycles, and status labels

## 22. Generative-AI Disclosure

Generative AI (an AI coding and documentation assistant) was used during this
project for code assistance, PowerShell runbook drafting, test and documentation
preparation, the final professionalization/cleanup audit, and the X01–X05
extensions (graph builder, FastEmbed/Qdrant discovery code and local model
placement, FastAPI service, dashboard pages 6–8, tests, evidence packaging and
extension reports). AI assistance did
not replace execution or independent verification: every recorded measurement,
count, hash, and pass/fail statement in this README comes from commands actually
run and artifacts preserved under `outputs/` or `evidence/`; no synthetic data
or simulated evidence was created to fill a gap; all nine criteria are verified and the
heavy Spark/Flink reruns blocked by the RAM guard are labelled **BLOCKED**. The student (ID `231091015`)
remains responsible for reviewing, understanding, and confirming the final
submission and any course-specific disclosure requirements.
