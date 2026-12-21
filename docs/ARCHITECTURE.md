# Architecture

## 1. Topology

```
                        Windows 11 host (8 GB RAM)
┌──────────────────────────────────────────────────────────────────────┐
│  Streamlit dashboard (host .venv, ~300 MB)                           │
│      reads outputs/reports, outputs/products, outputs/benchmarks     │
│                                                                      │
│  Docker Desktop VM (~4 GB RAM, 8 CPUs)                               │
│  ┌──────────────────────── storage profile (always on) ───────────┐  │
│  │  namenode:9870/9000   datanode1   datanode2   datanode3        │  │
│  │  replication=3        /raw /silver /gold /benchmark            │  │
│  └────────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  ┌──────────────── batch profile (one at a time) ─────────────────┐  │
│  │  spark-master:8080/7077  ──  spark-worker1 (2 cores, 1000m)    │  │
│  │  driver: spark-submit client, 512m                             │  │
│  └────────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  ┌────────────── streaming profile (after batch stops) ───────────┐  │
│  │  kafka:29092 (host) / kafka:9092 (containers), KRaft, 3 parts  │  │
│  │  flink-jobmanager:8083  ──  flink-taskmanager (1 slot)         │  │
│  │  checkpoints + savepoints on named volumes                     │  │
│  └────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────┘
```

## 2. Why sequential profiles

The Docker VM reports about **4.06 GB** total memory. Storage alone uses roughly
1.2–1.4 GB. Starting Spark and Kafka/Flink together would exceed the VM and
invite OOM kills. The compose files therefore use profiles and the runbook stops
Spark before streaming. This is an explicit environment constraint, not a
shortcut: every required engine still runs as a real service.

## 3. Data flow

### Batch

```
UCI ZIP ──► data/raw/uci ──► HDFS /raw/uci ──┐
Open-Meteo API ──► data/raw/open_meteo ──────┤
NYC TLC Parquet ──► data/raw/tlc ────────────┼─► Spark (HDFS read)
KITTI labels ──► data/raw/kitti ─────────────┘
                                              │
              ┌───────────────────────────────┴─────────────────────┐
              ▼                                                     ▼
   Silver: uci_traffic_clean, weather_hourly_clean,        Quality: quarantined rows,
           tlc_trips_clean                                duplicates, reasons
              │                                                     │
              ▼                                                     ▼
   Gold: traffic_hourly_v1, traffic_features_v1,       quality_report.json, lineage.json
         tlc_daily_zone_v1, SQL analytics
```

### Streaming

```
data/raw/uci CSV ──► replay_producer ──► Kafka traffic.events (3 partitions)
                                   │              │
                                   │              ▼
                                   │     PyFlink: validate → dedupe(event_id)
                                   │              │ keyed state in checkpoints
                                   │              ▼
                                   │     watermark(event time, 60s OOO)
                                   │              ▼
                                   │     5-minute tumbling windows, 120s lateness
                                   │        │            │           │
                                   │        ▼            ▼           ▼
                                   │   window.metrics  .invalid    .late
                                   │        │                        │
                                   │        └──── at-least-once ─────┘
                                   ▼
                          materialize_metrics.py ──► traffic_window_metrics_v1.parquet
```

## 4. HDFS layout

| Path | Content | Producer |
|---|---|---|
| `/raw/uci` | Original UCI CSV | ingestion upload |
| `/raw/open_meteo` | Normalized hourly weather CSV | ingestion upload |
| `/raw/tlc` | Official monthly Parquet | ingestion upload |
| `/raw/kitti` | Metadata-only label manifest CSV | ingestion upload |
| `/silver/uci_traffic_clean` | Typed, valid, deduplicated traffic | Spark |
| `/silver/weather_hourly_clean` | Typed weather, partitioned by year | Spark |
| `/silver/tlc_trips_clean` | Valid distinct trips, partitioned by pickup date | Spark |
| `/gold/products/traffic_hourly_v1` | Road-hour product | Spark |
| `/gold/products/traffic_features_v1` | Feature product | Spark |
| `/gold/products/tlc_daily_zone_v1` | TLC daily zone aggregate | Spark |
| `/gold/quality` | Quarantine and duplicate samples | Spark |
| `/gold/analytics` | SQL analysis outputs | Spark |
| `/benchmark/<run>` | CSV, Parquet, partitioned Parquet | benchmark |

Replication factor is 3. Spark reads and writes through `hdfs://namenode:9000`.

## 5. Key design choices

- **Schema-first contracts.** Products are validated against JSON Schema files,
  not only against Spark types.
- **Explicit reconciliation.** `raw = accepted + quarantined + duplicates` is an
  assertion, not a comment.
- **Time-safe features.** Only the previous hour's volume is used; the split is
  chronological 80/20, never random.
- **Honest KITTI metadata.** `image_available=false` and a documented manual
  access path instead of shipping unlicensed images.
- **Bounded memory.** One Spark worker, 8 shuffle partitions, small heaps,
  serialised profiles, host-side dashboard.
- **Verified delivery boundary.** Kafka sink is at-least-once; duplicate
  emissions are collapsed on `(road_id, window_start_utc)` and counted.

## 6. Failure and recovery boundaries

| Failure | Handling |
|---|---|
| Spark task failure | Spark retries tasks; batch is deterministic and overwrites outputs |
| Spark driver exit | Re-run `scripts/30_run_batch.ps1`; HDFS outputs are overwritten |
| Kafka broker stop | Producer raises; Flink source pauses; broker restart resumes |
| Flink task failure | Checkpoint (10s) restores keyed dedupe state and offsets |
| Flink job cancel | Savepoint retains state; resume with `flink run -s <savepoint>` |
| Malformed event | Routed to `traffic.events.invalid`, never crashes the job |
| Too-late event | Routed to `traffic.events.late`, not counted back |
| Duplicate event | Keyed state suppresses aggregation; routed to `.duplicate` |

## 7. Security and licensing

- No credentials are stored. Kafka uses PLAINTEXT on a local bridge network only.
- Download URLs are official HTTPS endpoints; files are hashed and manifested.
- KITTI images are not redistributed; the manifest carries the licence note.
- `.env` is ignored; `.env.example` contains no secrets.

## 8. Advanced extensions (X01–X04, optional and additive)

The optional extension layer sits **on top of** the verified AC01–AC09 platform and
does not modify the core pipeline, products, contracts, checksums, HDFS paths or
acceptance evidence. Full detail is in `docs/EXTENSIONS_ARCHITECTURE.md`.

```text
 verified core artifacts                     local extension outputs
 (HDFS /silver, read-back copies,   +---------------------------------------+
  contracts, reports, benchmarks,   | X01 graph builder  -> outputs/extensions/graph/
  evidence)                         | X02 discovery      -> persistent local Qdrant
        |                           | X03 FastAPI (127.0.0.1:8000) <- extension pages
        +---------------------------+---------------------------------------+
                                    |
                                    v
             Streamlit dashboard (127.0.0.1:8501): pages 1-5 core,
             page 6 graph artifacts, pages 7-8 via REST API
```

| Extension | Component | Storage / port | Boundary |
|---|---|---|---|
| X01 Graph Analytics | `src/extensions/graph/builder.py` (NetworkX 3.7) | `outputs/extensions/graph/` (`zone_mobility_graph_v1`) | Reads a read-only export of `/silver/tlc_trips_clean` in bounded Parquet batches; no HDFS writes, no Spark job |
| X02 Semantic Discovery | `src/extensions/discovery/{config,index,search,evaluation}.py` (FastEmbed ONNX CPU + qdrant-client local mode) | `data/extensions/discovery/qdrant_local` + local model cache (gitignored); manifest/evaluation in `outputs/extensions/discovery/` | No Qdrant server/container, no PyTorch, no remote embedding API; single owner process |
| X03 REST API | `src/api/{main,models}.py` (FastAPI, Pydantic v2, Uvicorn) | `127.0.0.1:8000`, local only | Read-only GET/HEAD/OPTIONS; fixed artifact paths; CORS limited to local dashboard origins |
| X04 Dashboard integration | `src/visualisation/dashboard.py`, `src/visualisation/data/api_client.py` | `127.0.0.1:8501` | Pages 1–5 unchanged; pages 7–8 show an explicit offline message when the API is stopped |

Extension outputs are **not** official T07 products. No heavy service is started
concurrently with another in the extension workflow; the discovery index rebuild
requires the REST API to be stopped (local persistent Qdrant single-owner lock).
