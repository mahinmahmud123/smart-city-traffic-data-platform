# X05 — Extension Evaluation, Acceptance Matrix and Final Audit Report

**Student ID:** 231091015
**Audit date:** 2026-12-18 (UTC) · **Baseline:** verified AC01–AC09 core (9/9)
**Scope:** X01 Mobility Graph Analytics, X02 Semantic Data Discovery, X03 Independent
Read-Only REST API, X04 Streamlit Pages 6–8, X05 Evaluation / Evidence / Documentation.
**Machine-readable matrix:** `evidence/extensions/extension_acceptance_matrix.json`
**Resource snapshot:** `evidence/extensions/metrics_snapshot.json`

The extensions were added on top of the verified core and evaluated without rerunning the
core Spark / Kafka / Flink pipeline. The four official T07 products, their contracts,
SHA-256 checksums, HDFS paths, lineage and read-back copies are unchanged.

---

## 1. Core baseline comparison

| Dimension | Verified core (AC01–AC09) | Advanced extensions (X01–X04) |
|---|---|---|
| Acceptance | 9/9 verified core criteria, 0 partial, 0 pending | Extension matrix only — does not replace or alter AC01–AC09 |
| Core products | `traffic_hourly_v1` 40,565 rows; `traffic_features_v1` 40,565; `road_image_manifest_v1` 7,481 metadata-only; `traffic_window_metrics_v1` 13,000 | Extension outputs: `zone_mobility_graph_v1` (262 nodes / 26,029 edges) and `sctp_documents_v1` (58 docs / 658 chunks / 658 points) — **not** official products |
| Contracts / checksums / HDFS paths | Unchanged; verified read-back copies under `evidence/AC07/readback_copies/` | Read-only reuse; extensions never write HDFS or modify core artifacts |
| Tests | 85 unit + 52 integration (after extension pages: core test count unchanged; dashboard UI test covers 8 pages) | 10 extension unit + 12 extension integration tests (JUnit XML under `evidence/extensions/tests/`) |
| Dashboard | Original 5 pages + evidence in `evidence/AC09/` (5 real screenshots) | Pages 6–8 added; 3 new real screenshots under `evidence/extensions/X04/` |
| Heavy services | HDFS / Spark / Kafka / Flink evidence preserved from core runs; heavy reruns remain **BLOCKED** by the host RAM guard | No Spark/Kafka/Flink startup; Qdrant local mode (no server); API on `127.0.0.1:8000`, dashboard on `127.0.0.1:8501` |
| Streaming semantics | `at_least_once_kafka_sink`, `historical_source_replay` preserved | Untouched; not referenced by graph/discovery semantics |
| KITTI disclosure | Metadata-only (`image_available=false`, 0 images) preserved | Search corpus indexes contract/report text only; no images |

---

## 2. Extension acceptance criteria

The extension matrix uses three states: **verified**, **partial**, **pending**.

### X01 — Mobility Graph Analytics

| Criterion | Status | Evidence |
|---|---|---|
| Genuine NYC TLC Silver source with provenance/counts | verified | `outputs/extensions/graph/graph_metadata.json`, `evidence/extensions/X01/build_record.json` |
| Directed weighted pickup→dropoff graph, valid zones 1–265, bounded batches | verified | 2,926,120 rows scanned, 152,309 self-loops excluded, 0 invalid/null zones; `graph_summary.json` |
| Preprocessing/include/exclude counts reconciled | verified | 2,773,811 represented trips + 152,309 self-loop rows = 2,926,120 rows |
| In/out/trip-weighted degrees, PageRank, weighted betweenness (`1/log1p(weight)`), Louvain on documented undirected projection | verified | `graph_metadata.json` algorithms/preprocessing; `node_metrics.parquet` |
| No invented zone names/coordinates; not a physical road network | verified | `graph_metadata.json` limitations; dashboard page 6 disclosure; tests |
| Output integrity checks | verified | `evidence/extensions/X01/graph_verification.json` — 10/10 checks true |
| Repeatability test | verified | `tests/unit/test_extension_graph.py` (4 tests passed, includes deterministic rebuild on a genuine 2-file Silver sample) |

### X02 — Semantic Data Discovery

| Criterion | Status | Evidence |
|---|---|---|
| Qdrant Python client + local persistent storage (no server/container) | verified | `outputs/extensions/discovery/index_manifest.json` (`qdrant_mode = local persistent`) |
| Local CPU embedding model `BAAI/bge-small-en-v1.5` via FastEmbed, no PyTorch, no remote API | verified | `evidence/extensions/X02/model_record.json` (ONNX SHA-256, 384 dims); `requirements-extensions.txt` |
| Stable doc IDs, chunks, metadata, sources and hashes | verified | manifest `sources`, `source_hashes`, `schema`; `tests/unit/test_extension_discovery.py` |
| Top-k semantic search + metadata filters (category, product, source path) | verified | manifest filter check; `tests/unit/test_extension_discovery.py`; API/dashboard integration tests |
| ≥25 manually defined queries with manual expected relevant docs; Recall@5, MRR@5, success@5, latency, BM25 baseline | verified | `outputs/extensions/discovery/evaluation_report.json` (36 queries); `evidence/extensions/X02/evaluation.log` |
| Manifest with sources/hashes/counts/model/version; DB/model caches gitignored | verified | manifest + `.gitignore` (`data/extensions/`); `data/extensions/discovery/` |
| No LLM answer generation | verified | source passages only; disclosure on dashboard/docs |
| Single-process DB ownership | verified | local persistent mode lock; `102_build_discovery_index.ps1` refuses to run while port 8000 listens |

### X03 — Independent Read-Only REST API

| Criterion | Status | Evidence |
|---|---|---|
| Separate FastAPI/Pydantic/Uvicorn service on `127.0.0.1:8000` | verified | `src/api/main.py`; `scripts/104_start_api.ps1`; `evidence/extensions/X03/endpoints_smoke.json` |
| 13 documented GET endpoints | verified | `docs/REST_API_REFERENCE.md`; all 13 returned HTTP 200 in smoke run |
| Filtering, pagination, limits, structured errors, versioning, logging, OpenAPI, local CORS | verified | `tests/integration/test_extension_api.py` (9 tests); `endpoints_smoke.json` read-only/CORS checks |
| Read-only boundary (no arbitrary filesystem access) | verified | POST/PUT/DELETE/PATCH return 405 `method_not_allowed`; no path parameters; fixed artifact loader |
| Integration tests against real verified data | verified | `evidence/extensions/X03/api_tests.log` (9 passed) |

### X04 — Dashboard Pages 6–8

| Criterion | Status | Evidence |
|---|---|---|
| Existing 5 pages preserved in order | verified | `tests/integration/test_dashboard_ui.py` (extended to 8 pages; core 52 integration tests re-run) |
| Page 6 Mobility Graph Analytics from real graph outputs | verified | `tests/integration/test_extensions_dashboard.py`; `evidence/extensions/X04/` screenshot |
| Page 7 Semantic Data Discovery (search via API, manifest/evaluation, offline message) | verified | `tests/integration/test_extensions_dashboard.py`; screenshot |
| Page 8 API Explorer using REST API with clear offline message when API stopped | verified | `tests/integration/test_extensions_dashboard.py`; screenshot |
| No fake live information | verified | Offline callouts; recorded-evidence labels; tests assert offline behaviour |

### X05 — Tests, Evidence, Documentation

| Criterion | Status | Evidence |
|---|---|---|
| Required scripts 101–105 (101–104 plus the evidence collector 105) | verified | `scripts/101_build_mobility_graph.ps1`, `102_build_discovery_index.ps1`, `103_test_extensions.ps1`, `104_start_api.ps1`, `105_collect_extension_evidence.py` |
| Required extension docs (6) plus README/DASHBOARD_GUIDE/ARCHITECTURE/source trace updates | verified | `docs/EXTENSIONS_OVERVIEW.md`, `EXTENSIONS_ARCHITECTURE.md`, `GRAPH_ANALYTICS_REPORT.md`, `SEMANTIC_DISCOVERY_REPORT.md`, `REST_API_REFERENCE.md`, `EXTENSION_EVALUATION_REPORT.md`; updated `README.md`, `docs/ARCHITECTURE.md`, `docs/DASHBOARD_GUIDE.md`, `docs/VISUALISATION_SOURCE_TRACE.md` |
| Evidence directories X01/X02/X03/X04 + acceptance matrix | verified | `evidence/extensions/` |
| Core acceptance preserved 9/9 | verified | `python -m src.quality.acceptance` exit 0 after extension work |

---

## 3. Test results

| Suite | Command | Result |
|---|---|---|
| Extension unit tests | `pytest tests/unit/test_extension_graph.py tests/unit/test_extension_discovery.py` | **10 passed** (4 graph + 6 discovery), JUnit `evidence/extensions/tests/unit_extensions.xml` |
| Extension integration tests | `pytest tests/integration/test_extension_api.py tests/integration/test_extensions_dashboard.py` | **12 passed** (9 API + 3 dashboard pages), JUnit `evidence/extensions/tests/integration_extensions.xml` |
| All extension tests via runbook | `scripts/103_test_extensions.ps1` | recorded under `evidence/extensions/tests/` |
| Core unit + integration suite (re-run at final audit) | `scripts/80_run_tests.ps1` | **85 unit + 52 integration passed**, 0 skipped; `evidence/_tests/` |
| Core acceptance | `python -m src.quality.acceptance` | **9/9 verified**, exit 0 |
| Bytecode compilation | `python -m compileall -q src tests` | exit 0 |

Test details:

* API integration tests exercise every endpoint, filters/pagination, validation errors, read-only
  guard (405), CORS allow/deny and OpenAPI paths against the real verified read-back copies and
  extension artifacts.
* Dashboard tests render pages 6–8 with Streamlit `AppTest` (real values for graph/discovery/API
  status) and assert explicit offline behaviour for pages 7–8 when the API is stopped.
* Discovery tests cover deterministic chunking, corpus coverage, a persistent Qdrant build/search/
  filter/rebuild cycle with a deterministic fake embedder, incremental vector reuse, ranking
  metrics, the BM25 baseline, and consistency of the recorded real manifest/evaluation artifacts.
* Graph tests cover the 10/10 verifier checks, counts/aggregation/identifiers, centrality
  definitions, and a deterministic rebuild over a genuine two-file Silver fixture.

---

## 4. Recorded results

### 4.1 X01 mobility graph

| Metric | Value |
|---|---:|
| Zones (nodes) | 262 |
| Unique directed edges | 26,029 |
| Represented trips | 2,773,811 |
| Silver rows scanned | 2,926,120 |
| Self-loop rows excluded | 152,309 |
| Invalid/null zone rows excluded | 0 / 0 |
| Communities (Louvain, seed 42, resolution 1.0) | 4 |
| Modularity | 0.20820184584066725 |
| PageRank sum | 0.9999999999999998 |
| Maximum betweenness | 0.5517462422634837 (zone 132) |
| Top origin / destination | zone 161 (135,929 departing) / zone 236 (125,119 arriving) |
| Strongest edge | 237 → 236, 21,709 trips |
| Build time | 28.17 s (100,000-row batches) |
| Output size | 7,138,528 bytes |

### 4.2 X02 semantic discovery

See `docs/SEMANTIC_DISCOVERY_REPORT.md` and `outputs/extensions/discovery/evaluation_report.json`
for the final measured values after the final-corpus rebuild. The evaluation uses 36 manually
defined queries, manual expected relevant source documents, document-level Recall@5 / MRR@5 /
retrieval-success@5, per-query latency, and a BM25 baseline over the same chunks.

The final recorded evaluation (clean 58-document / 658-chunk / 658-point index) used 36
manually defined queries, manual expected relevant source documents, document-level
Recall@5 / MRR@5 / retrieval-success@5, per-query latency, and a BM25 baseline over the same
chunks: semantic Recall@5 **0.5602**, MRR@5 **0.6528**, success@5 **0.8889** (32/36 queries
with a hit) versus BM25 Recall@5 0.5972, MRR@5 0.5667, success@5 0.8889 (32/36). Latency is
host-load dependent and recorded exactly in `outputs/extensions/discovery/evaluation_report.json`.

The first recorded evaluation (52-document corpus before the extension reports were added to
the corpus, and later found to have been measured against a database with 32 stale points from
a previous local-Qdrant build) measured semantic Recall@5 0.463, MRR@5 0.5509, success@5 0.75
versus BM25 0.4583 / 0.4704 / 0.7778. That run is superseded: the corpus now includes all
extension reports, and the local-Qdrant rebuild clears points in place and asserts
`points_count == chunk_count` (a unit test injects a stale point and verifies the next rebuild
removes it).

Index: **58 project documents, 658 chunks** (658 Qdrant points), 384-dim
`BAAI/bge-small-en-v1.5`, local persistent Qdrant (`sctp_documents_v1`, ~4.0 MB database). The
initial full build (52-doc corpus, 555 chunks) took 1,551.28 s single-thread ONNX on this
memory-constrained host; the corpus-growth rebuild embedded 128 new chunks and reused 523
vectors in 79.15 s, a clean rebuild reusing all 651 cached vectors took 25.45 s, and the
documentation-expansion rebuild (58 docs, 657 chunks) embedded 55 changed/new chunks and
reused 602 vectors in 62.38 s; exact cache-reuse counts for the final freeze rebuild are
recorded in the manifest. The gitignored local `embedding_cache.json` provides vector reuse
for unchanged stable chunk IDs.

### 4.3 X03 REST API

* 13 documented GET endpoints under `/api/v1/` plus `/health`, `/docs`, `/openapi.json`.
* Smoke run: all 15 checked paths returned HTTP 200; write methods returned 405.
* Exact counts: `traffic_hourly_v1` 40,565; `traffic_features_v1` 40,565;
  `road_image_manifest_v1` 7,481; `traffic_window_metrics_v1` 13,000; graph zones 262;
  graph edges 26,029; discovery search returns real passages.
* Cold product sample first call validates SHA-256 + contract (~6.75 s observed for
  `traffic_hourly_v1`; cached afterwards).
* Structured error envelope `{api_version, error:{code,message,details}}` for 404, 405, 422, 500,
  503; success envelope `{api_version, generated_at_utc, source, filters, ...}`.

### 4.4 X04 dashboard pages

* 8 pages total (5 original + 3 extension). Page 6 reads recorded graph artifacts directly;
  page 7 uses `GET /api/v1/discovery/search`; page 8 uses `/health`, `/api/v1/products`,
  `/api/v1/graph/metrics`, `/api/v1/benchmarks`, `/api/v1/quality/summary`, `/openapi.json`.
* Offline handling: pages 7–8 display an explicit **REST API offline** callout with
  `scripts\104_start_api.ps1`; no stale live-status claims.
* Real screenshots captured under `evidence/extensions/X04/` (see that folder's README/capture log).

---

## 5. Resource measurements

Host: Windows 11, 8,109.1 MiB total RAM; disk free around 9.3 GiB at extension start and
~21 GiB at evidence packaging (after container/export cleanup and unrelated host changes — see
`evidence/extensions/metrics_snapshot.json`).

| Stage | Observed RAM / disk | Note |
|---|---|---|
| Graph build (28.17 s) | bounded CPU/memory; free RAM observed low (0.5–1.4 GiB range on host during extension window); disk ~9.3 GiB free | 100,000-row batches; ~7.1 MB output |
| Discovery index initial full build (1,551.28 s, 52 docs / 555 chunks) | host free RAM before 355.8 MiB / after 1,023.3 MiB; disk 9.30 → 9.28 GiB | single-process CPU ONNX, all 555 chunks embedded; DB 3,269,211 bytes; model file 66,465,124 bytes |
| Discovery corpus-growth rebuild (79.15 s, 58 docs / 651 chunks) | free RAM 1.79 → 1.75 GiB; disk 21.1 GiB | 128 new/changed chunks embedded, 523 vectors reused via local cache |
| Discovery clean rebuild after stale-point fix (25.45 s, 58 docs / 651 chunks) | free RAM 0.74 → 0.65 GiB; disk 21.85 → 21.83 GiB | 0 chunks embedded, all 651 vectors reused; DB cleared in place to exactly 651 points (~4.0 MB) |
| Discovery documentation-expansion rebuild (62.38 s, 58 docs / 657 chunks) | free RAM 0.68 GiB ? 1.0 GiB; disk 21.82 ? 21.84 GiB | 55 changed/new chunks embedded, 602 vectors reused; 657 points, ~4.0 MB DB |
| Discovery final documentation-freeze rebuild (58 docs / 658 chunks) | recorded in `evidence/extensions/X02/index_resources.json` | exact embedded/reused counts in `index_manifest.json`; 658 points asserted |
| API service (uvicorn, single process) | lightweight; no Qdrant server | holds local Qdrant owner lock while running |
| Dashboard + API (sequential/light) | peak from snapshot/evidence logs | started only for verification and screenshots, then stopped |
| Core heavy reruns (Spark/Kafka/Flink) | **not attempted** — host free RAM consistently below the 1.5 GiB guard | preserved core evidence remains valid from earlier verified runs |

RAM reported ~8.1 GiB total; free RAM fluctuated between ~0.35 and ~2.2 GiB during the extension
window. All extension stages are single-process and run sequentially; Hadoop/Spark/Kafka/Flink
containers and any Qdrant server were never started alongside the dashboard. Docker volumes and
images were not pruned.

---

## 6. Files created / modified

### Created

* Extension code: `src/extensions/__init__.py`, `src/extensions/graph/__init__.py`,
  `src/extensions/graph/builder.py`, `src/extensions/discovery/__init__.py`,
  `src/extensions/discovery/config.py`, `index.py`, `search.py`, `evaluation.py`,
  `src/api/__init__.py`, `src/api/main.py`, `src/api/models.py`,
  `src/visualisation/data/api_client.py`.
* Tests: `tests/conftest.py` (Windows ONNX import-order bootstrap),
  `tests/unit/test_extension_graph.py`, `tests/unit/test_extension_discovery.py`,
  `tests/integration/test_extension_api.py`, `tests/integration/test_extensions_dashboard.py`.
* Scripts: `scripts/101_build_mobility_graph.ps1`, `102_build_discovery_index.ps1`,
  `103_test_extensions.ps1`, `104_start_api.ps1`, and
  `scripts/105_collect_extension_evidence.py` (packages the acceptance matrix and metrics
  snapshot from recorded artifacts).
* Dependencies: `requirements-extensions.txt`.
* Docs: `docs/EXTENSIONS_OVERVIEW.md`, `docs/EXTENSIONS_ARCHITECTURE.md`,
  `docs/GRAPH_ANALYTICS_REPORT.md`, `docs/SEMANTIC_DISCOVERY_REPORT.md`,
  `docs/REST_API_REFERENCE.md`, `docs/EXTENSION_EVALUATION_REPORT.md`.
* Product/evidence outputs: `outputs/extensions/graph/*`, `outputs/extensions/discovery/*`,
  `evidence/extensions/**` (X01, X02, X03, X04, tests, acceptance matrix, metrics snapshot).
* Gitignored local data: `data/extensions/discovery/qdrant_local/`,
  `data/extensions/discovery/model_cache/`, `data/extensions/discovery/embedding_cache.json`.

### Modified

* `src/visualisation/dashboard.py` (8 pages; pages 1–5 logic unchanged),
  `src/visualisation/data/source_trace.py` (trace entries for pages 6–8),
  `docs/VISUALISATION_SOURCE_TRACE.md` (regenerated, 26 entries),
  `tests/integration/test_dashboard_ui.py` (page list now 8; first five preserved).
* `README.md` (ADVANCED EXTENSIONS section 20, layout counts, limitations, references,
  disclosure), `docs/DASHBOARD_GUIDE.md`, `docs/ARCHITECTURE.md` (extension section),
  `.gitignore` (`data/extensions/`).
* No core AC01–AC09 artifacts, contracts, checksums, HDFS paths, acceptance matrices,
  core pipeline code or core evidence were modified.

---

## 7. Remaining problems and limitations

1. **Heavy core reruns blocked:** host free RAM stayed below 1.5 GiB through much of the
   extension window, so Spark/Kafka/Flink reruns were not executed; core evidence is preserved
   from the verified runs.
2. **HDFS/Docker stopped during final evidence packaging:** the graph was built earlier from a
   genuine read-only Silver export (28.17 s); by evidence packaging Docker Desktop was stopped,
   so graph outputs were re-verified (10/10 checks) rather than rebuilt. `build_record.json`
   records this; `scripts/101_build_mobility_graph.ps1` performs the full export + build when
   HDFS is running.
3. **Graph semantics:** NYC TLC taxi origin–destination mobility, not a physical road network.
   No official zone lookup/geometry was available locally, so only genuine zone IDs are shown
   (no invented names or coordinates). Betweenness uses the explicit `1/log1p(trip_count)`
   distance transform (not travel time). Communities are descriptive undirected Louvain clusters.
4. **Discovery corpus and metrics:** the corpus is project documentation/metadata (not an
   external retrieval benchmark), expected-relevant sets were authored manually, chunking can
   split tables/code blocks, and the BM25 baseline can beat semantic search on some metrics.
   No LLM answer synthesis, reranker or query expansion is used. The local ONNX model was
   placed from an hf-mirror download after a direct huggingface_hub timeout; its SHA-256 is
   recorded in `evidence/extensions/X02/model_record.json`.
5. **Single-owner local Qdrant:** local persistent Qdrant allows one process at a time; the API
   must be stopped before rebuilding the index. This is a demo-scale deployment, not concurrent
   multi-user serving.
6. **REST API scope:** local single-process read-only demo without authentication, TLS, rate
   limiting or multi-worker database sharing; invalid 500 details are intentionally generic.
7. **Dashboard live status:** pages 7–8 depend on the local API being started; offline callouts
   are explicit. First product dataset load validates full data (~6.75 s observed cold).
8. **Incremental index cache:** `data/extensions/discovery/embedding_cache.json` is a local,
   gitignored, model-bound build cache; deleting it simply makes the next rebuild embed all
   chunks again.

---

## 8. Exact start commands per service

Run from `C:\Users\surface\Documents\Default Project\course-bigdata-analytics\04-projects\231091015`.
PowerShell execution policy is handled with `-ExecutionPolicy Bypass`.

```powershell
# 1) X03 read-only REST API (must be started before dashboard pages 7-8 live use)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1
#    equivalent direct command:
#    .\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
#    check: http://127.0.0.1:8000/health , /docs , /openapi.json

# 2) Streamlit dashboard (8 pages, http://127.0.0.1:8501)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1
#    compatibility alias: scripts\95_start_dashboard.ps1
#    health: http://127.0.0.1:8501/_stcore/health

# 3) X01 graph rebuild (requires existing HDFS containers running)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\101_build_mobility_graph.ps1

# 4) X02 discovery index rebuild + evaluation (stop the API first; needs local model cache)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\102_build_discovery_index.ps1

# 5) Extension tests (API/dashboard integration tests open local Qdrant; keep API stopped)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\103_test_extensions.ps1

# 6) Core acceptance re-check (no services needed)
.\.venv\Scripts\python.exe -m src.quality.acceptance
```

Stop the API and dashboard after use; they are local development services. No
Hadoop/Spark/Kafka/Flink/Qdrant-server startup is required for the extension demo. If the API
is stopped, dashboard pages 7–8 display the explicit offline message with the start command.
