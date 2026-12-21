# SCTP Advanced Extensions — Overview

**Student ID:** 231091015
**Scope:** X01 Mobility Graph Analytics, X02 Semantic Data Discovery, X03 Independent REST API,
plus dashboard integration and evaluation.
**Core status:** AC01–AC09 remain verified 9/9; the four official T07 products, contracts,
checksums, HDFS paths and read-back evidence are unchanged.

---

## 1. What was added

| Extension | What it does | Primary artifacts | Status |
|---|---|---|---|
| **X01 Graph Analytics** | Builds a directed, weighted NYC TLC zone OD graph and computes degree, PageRank, weighted betweenness and Louvain communities | `outputs/extensions/graph/` (`zone_mobility_graph_v1`) | Verified, 10/10 checks |
| **X02 Semantic Discovery** | Indexes 58 project documents (658 chunks) with a local BGE-small ONNX model into persistent Qdrant and evaluates retrieval | `outputs/extensions/discovery/index_manifest.json`, `evaluation_report.json` | Verified, 36-query evaluation |
| **X03 REST API** | Independent read-only FastAPI service exposing products, analytics, graph and discovery over 13 GET endpoints | `src/api/`, `127.0.0.1:8000` | Verified, 9/9 integration tests |
| **Dashboard integration** | Adds pages 6–8 (Mobility Graph Analytics, Semantic Data Discovery, API Explorer) without changing pages 1–5 | `src/visualisation/dashboard.py` | Verified |
| **Evaluation** | Extension acceptance matrix, tests, evidence and reports | `evidence/extensions/` | Verified |

---

## 2. Results at a glance

### X01

* 262 zones, 26,029 directed edges, 2,773,811 represented trips.
* 2,926,120 Silver rows scanned; 152,309 self-loop rows excluded; 0 invalid/null zones.
* 4 communities, modularity 0.2082; PageRank sums to 1; max betweenness 0.5517.
* Build time 28.17 s with 100,000-row bounded batches.
* No invented zone names or coordinates; the graph is explicitly **not** a physical road
  network.

### X02

* 58 documents, 658 chunks, 384-dimensional vectors (58 sources; 650 platform-level
  chunks and 2 chunks per official product).
* Model `BAAI/bge-small-en-v1.5`, FastEmbed local ONNX CPU; no PyTorch, no remote API.
* Qdrant local persistent mode, 4.0 MB database (4,014,683 bytes in the recorded clean
  rebuild), one point per chunk.
* 36 manually defined queries: semantic Recall@5 0.5602, MRR@5 0.6528, success@5 0.8889;
  BM25 baseline 0.5972 / 0.5667 / 0.8889.
* Metadata filter check passed; no LLM answer generation.

### X03

* 13 documented GET endpoints, API version `v1`, service version `1.0.0`.
* Read-only guard (405 on writes), structured errors, restricted CORS, OpenAPI/Swagger.
* 9 integration tests passed; all endpoints returned 200 in a recorded smoke run.

### Dashboard

* 8 pages: the original 5 in unchanged order, plus 3 extension pages.
* Pages 7–8 use the API and show a clear offline message if it is stopped.
* Page 6 reads the recorded graph outputs directly.
* **SCTP Intelligence Console redesign (2026-12-18):** presentation-only dark
  navy/cyan/teal redesign with centralized tokens, grouped sidebar
  (`PLATFORM / INTELLIGENCE / DEVELOPER`), compact refresh/recorded-snapshot/API
  command bar, premium KPI cards over native `st.metric`, interactive Plotly
  charts, an interactive visual-only force-layout graph view (page 6), ranked
  semantic result cards with honest evaluation misses (page 7), and an
  OpenAPI-driven endpoint catalogue (page 8). All verified values, contracts,
  algorithms, API behaviour and original screenshots are unchanged. New real
  captures for all eight redesigned pages, real API-offline captures and
  verification records (4 viewports, interactions, lazy-open probe, tests) are
  in `evidence/extensions/X04/redesign/`; see `docs/UI_DESIGN_SYSTEM.md` and
  `docs/FRONTEND_REDESIGN_REPORT.md`.

---

## 3. What is intentionally unchanged

* AC01–AC09 implementation, acceptance matrix and evidence.
* The four official products and their row counts:
  `traffic_hourly_v1` 40,565; `traffic_features_v1` 40,565;
  `road_image_manifest_v1` 7,481 (metadata-only); `traffic_window_metrics_v1` 13,000.
* Contracts, SHA-256 checksums, HDFS paths, lineage and read-back copies.
* Core Spark, Kafka and Flink pipeline definitions. **No core pipeline was rerun.**
* The KITTI metadata-only limitation and the streaming at-least-once / historical-replay
  labels.

The graph and discovery products are **extension outputs**, not replacements for the four
official T07 products.

---

## 4. Commands

```powershell
# X01: build the graph (requires HDFS running for a fresh export)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\101_build_mobility_graph.ps1

# X02: build the semantic index and run evaluation (stop the API first)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\102_build_discovery_index.ps1

# X03: start the read-only API
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1

# Extension tests
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\103_test_extensions.ps1

# Dashboard (pages 1–8)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1
```

Python dependencies are pinned in `requirements-extensions.txt` and installed into the
existing `.venv`.

---

## 5. Resource discipline

The host has 8,109.1 MiB total RAM. Extension work was run **sequentially**; Hadoop, Spark,
Kafka, Flink, Qdrant server and the dashboard were never started together. The graph build
is a bounded CPU stage. The initial discovery build (52-doc corpus) was CPU-bound and slow
under memory pressure (1,551 s); later rebuilds reuse unchanged vectors from the local
`embedding_cache.json` and complete in under a minute when only changed/chunks are embedded.
The API and dashboard are lightweight but were started only for integration and
screenshots. Disk stayed above the 8 GiB guard throughout.

At the time of packaging, Docker Desktop / HDFS was stopped. The graph outputs were therefore
re-verified rather than rebuilt; this is recorded honestly in
`evidence/extensions/X01/build_record.json`.

---

## 6. Documentation map

| Document | Contents |
|---|---|
| `docs/EXTENSIONS_ARCHITECTURE.md` | Components, data flow, ports, storage, failure handling |
| `docs/GRAPH_ANALYTICS_REPORT.md` | X01 provenance, algorithms, results, verification, limitations |
| `docs/SEMANTIC_DISCOVERY_REPORT.md` | X02 corpus, chunking, model, index, evaluation, limitations |
| `docs/REST_API_REFERENCE.md` | X03 endpoints, parameters, envelopes, errors, tests |
| `docs/EXTENSION_EVALUATION_REPORT.md` | Acceptance matrix, measured results, remaining problems |
| `docs/DASHBOARD_GUIDE.md` | All 8 dashboard pages and their sources |
| `docs/UI_DESIGN_SYSTEM.md` | Redesigned console tokens, components, chart system and truthfulness rules |
| `docs/FRONTEND_REDESIGN_REPORT.md` | Presentation-only redesign scope, page-by-page changes and verification record |
| `evidence/extensions/X04/redesign/` | New real captures and verification log for all eight redesigned pages |
| `evidence/extensions/extension_acceptance_matrix.json` | Machine-readable acceptance status |
| `evidence/extensions/X01|X02|X03/` | Logs, metrics, manifests, smoke results |

---

## 7. Known limitations

* No official TLC zone lookup was available locally, so the graph has zone IDs only.
* Betweenness uses an explicit inverse-log trip-count transform, not travel time.
* The retrieval corpus is project documentation, and relevance labels were authored
  manually; absolute recall is modest (0.58).
* Local persistent Qdrant allows one owner process, so the API and index rebuild cannot run
  at the same time.
* The REST API is a local single-process demo without authentication or TLS.
* Heavy Spark/Kafka/Flink reruns remain blocked by the host RAM guard and were not repeated
  for the extensions.
