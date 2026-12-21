# Project Plan — Smart City Traffic Data Platform (SCTP)

> **Smart City Traffic Data Platform (SCTP)** — *A Distributed Big Data Platform
> for Traffic Analytics and Real-Time Stream Processing.* Student ID `231091015`,
> submission directory `04-projects/231091015/`. See `docs/PROJECT_IDENTITY.md`.

## 1. Objective

Deliver a reproducible Smart City Traffic Data Platform that proves distributed
ingestion, storage, batch transformation, streaming event-time processing,
quality handling, performance measurement, data products, recovery, and
visualisation — on an 8 GB Windows laptop whose Docker VM has about 4 GB RAM.

## 2. Assessed scope (T01–T09)

| Task | Deliverable in this project |
|---|---|
| T01 Multi-source ingestion | Four official sources, manifests, hashes, counts, inventory |
| T02 Distributed storage | HDFS NameNode + 3 DataNodes, replication 3, Spark read/write |
| T03 Spark transformation | Typed Silver, quarantine, dedupe, two Gold batch products |
| T04 Streaming | Kafka replay, PyFlink event-time windows, dedupe, late/invalid routing |
| T05 Quality | Versioned rules, reason counts, reconciliation, lineage |
| T06 Performance | CSV vs Parquet and partitioned vs unpartitioned, 3+ runs each |
| T07 Products | Four contract-checked Parquet products with read-back |
| T08 Recovery | Savepoint, cancel, Kafka outage, resume, idempotent rerun |
| T09 Visualisation | Streamlit dashboard sourced only from recorded artifacts |

## 3. Non-goals

- No city-wide traffic network claim: UCI is one I-94 westbound segment.
- No traffic-weather factual join: Open-Meteo is a grid reanalysis series.
- No taxi/sensor fusion: TLC is a different mobility semantic.
- No image model training: only KITTI label metadata is acquired.
- No exactly-once claim: the Kafka sink is at-least-once.
- No push to Gitee and no credential use without the student's approval.

## 4. Milestones

| # | Milestone | Exit condition |
|---|---|---|
| M1 | Environment | Host/Docker facts recorded; low-memory compose validated |
| M2 | Ingestion | Four manifests + inventory; disk safety margin kept |
| M3 | Storage | 3 live DataNodes, fsck clean, Bronze in HDFS |
| M4 | Batch | Reconciliation passes; two Gold products read back |
| M5 | Benchmarks | 4 strategies × 3 measured runs + plans |
| M6 | Streaming | 10,000+ windowed events, test cases routed |
| M7 | Recovery | Savepoint → cancel → outage → resume evidence |
| M8 | Products | 4/4 contracts pass |
| M9 | Dashboard | Screenshot + source mapping |
| M10 | Submission | Student ID applied, docs reviewed, demo rehearsed |

## 5. Working rules

1. Only one heavy Compose profile runs at a time.
2. Keep at least 8 GiB free disk; abort downloads that would breach it.
3. Never drop Docker volumes or prune unrelated images/containers.
4. Every reported number must be traceable to a file under `outputs/` or
   `evidence/`.
5. Injected test records are labelled `is_injected_test_record=true`.
6. Missing capabilities are documented as limitations, never simulated.

## 6. Definition of done

- `evidence/acceptance_matrix.json` reports 9/9 verified.
- `pytest tests/unit tests/integration` passes (integration skips are explicit).
- The dashboard opens and every figure has a source caption.
- The project directory is `04-projects/231091015/` and the fork is pushed by the
  student after review.
