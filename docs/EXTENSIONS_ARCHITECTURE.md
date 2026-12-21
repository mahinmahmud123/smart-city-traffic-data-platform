# SCTP Advanced Extensions — Architecture

**Student ID:** 231091015

This document describes the extension layer added on top of the verified AC01–AC09 platform.
It does not modify the core batch/streaming architecture documented in `docs/ARCHITECTURE.md`.

---

## 1. Component diagram

```text
                    +-------------------------------------------+
                    |        Verified core artifacts            |
                    |  Silver/Gold HDFS, read-back copies,      |
                    |  contracts, reports, benchmarks, evidence |
                    +---------------------+---------------------+
                                          |
             +----------------------------+----------------------------+
             |                            |                            |
             v                            v                            v
  +----------------------+     +----------------------+     +----------------------+
  | X01 Graph builder    |     | X02 Discovery index  |     | X03 FastAPI service  |
  | src/extensions/      |     | src/extensions/      |     | src/api/main.py      |
  | graph/builder.py     |     | discovery/*.py       |     | models.py            |
  |                      |     |                      |     |                      |
  | NetworkX 3.7         |     | FastEmbed ONNX CPU   |     | Pydantic v2          |
  | bounded Parquet      |     | BGE-small-en-v1.5    |     | Uvicorn              |
  | batches              |     | Qdrant local mode    |     | read-only GET        |
  +----------+-----------+     +----------+-----------+     +----------+-----------+
             |                            |                            ^
             v                            v                            |
  outputs/extensions/graph/     data/extensions/discovery/             |
  nodes/edges/metrics/graphml   qdrant_local + model_cache             |
  summary + metadata            outputs/.../index_manifest.json        |
             |                            |                            |
             +----------------------------+----------------------------+
                                          |
                                          v
                              +---------------------------+
                              | Streamlit dashboard       |
                              | pages 1–5: core artifacts |
                              | page 6: graph outputs     |
                              | pages 7–8: REST API       |
                              | 127.0.0.1:8501            |
                              +---------------------------+
```

---

## 2. Boundaries

| Boundary | Rule |
|---|---|
| Core products | Read-only. Extensions never rewrite the four official products or their contracts. |
| HDFS | X01 reads `/silver/tlc_trips_clean` via a temporary read-only export. No HDFS writes. |
| Core pipeline | No Spark/Kafka/Flink job is started or changed by any extension. |
| Qdrant | Local persistent mode only; no server or container. One owner process at a time. |
| REST API | Binds `127.0.0.1:8000`; GET/HEAD/OPTIONS only; no path parameters that touch the filesystem. |
| Dashboard | Pages 1–5 remain offline-only. Pages 7–8 degrade to an explicit offline message. |
| Generated data | `data/extensions/` is gitignored; generated graph/discovery outputs live under `outputs/extensions/`. |

---

## 3. Data flows

### 3.1 X01 graph build

1. `scripts/101_build_mobility_graph.ps1` checks disk headroom and (unless
   `-SkipHdfsCheck`) verifies HDFS `/silver/tlc_trips_clean`.
2. If no genuine export exists, it exports the Silver directory read-only to a temporary
   folder.
3. `src.extensions.graph.builder` streams Parquet in bounded batches (default 100,000 rows),
   reads only `pickup_location_id`, `dropoff_location_id`, `trip_distance`, `fare_amount`,
   `total_amount`, and accumulates directed edge sums.
4. It excludes null/out-of-range zones and self-loops, builds a NetworkX `DiGraph`, computes
   degree, PageRank, weighted betweenness and Louvain communities, and writes:
   `nodes.parquet`, `edges.parquet`, `node_metrics.parquet`, `mobility_graph.graphml`,
   `graph_summary.json`, `graph_metadata.json`.
5. `verify_graph_outputs()` re-reads the files and asserts 10 consistency checks.

### 3.2 X02 index build

1. `src.extensions.discovery.index` discovers a fixed set of repository documents and
   extracts text.
2. Text is chunked (≤1,300 chars, 180-char overlap) and each chunk gets a stable `doc_id`
   and source SHA-256.
3. `get_embedder()` loads `BAAI/bge-small-en-v1.5` from the local FastEmbed ONNX cache
   (no network, no PyTorch) and embeds chunks on CPU.
4. `QdrantClient(path=...)` opens the persistent collection `sctp_documents_v1`
   (384-d, cosine), clears existing points in place (a workaround for qdrant-client
   1.20.1 local-mode stale segments on delete/recreate), reuses cached vectors for
   unchanged chunk IDs from the gitignored `embedding_cache.json`, embeds only new or
   changed chunks, and upserts one point per current chunk (658 on the final corpus;
   650 platform-level and 2 per official product) with full metadata payloads. The
   manifest asserts `points_count == chunk_count`.
5. The manifest records sources, hashes, counts, model, dimension, schema, embedding
   cache reuse counts and reproduction.
6. `src.extensions.discovery.evaluation` reopens the index, runs 36 queries, compares with a
   BM25 baseline and writes the evaluation report.

### 3.3 X03 request flow

1. A client (dashboard page 7/8 or curl) sends a GET request to `127.0.0.1:8000`.
2. Middleware logs the request, rejects non-read methods with a 405 envelope, and applies
   CORS for the local dashboard origins.
3. The endpoint validates parameters with FastAPI/Pydantic.
4. Product endpoints use the existing verified read-back loader
   (`src.visualisation.data.repository.load_product_dataset`), which checks SHA-256 and the
   JSON Schema contract before serving rows.
5. Graph endpoints read the generated Parquet/JSON artifacts.
6. The discovery endpoint opens the local Qdrant index lazily and embeds the query with the
   same local model.
7. Responses use a consistent `api_version` + `generated_at_utc` + `source` envelope; errors
   use a structured `error` object.

### 3.4 Dashboard pages 6–8

* Page 6 reads graph JSON/Parquet directly (no API required).
* Page 7 reads the manifest and evaluation report directly, then calls
  `GET /api/v1/discovery/search` for live queries.
* Page 8 calls `/health`, `/api/v1/products`, `/api/v1/graph/metrics`,
  `/api/v1/benchmarks`, `/api/v1/quality/summary` and `/openapi.json`.
* If the API is stopped, pages 7–8 render an explicit "REST API offline" callout with the
  start command. They never show stale or fabricated live status.

---

## 4. Ports and processes

| Process | Address | Required for |
|---|---|---|
| Streamlit dashboard | `127.0.0.1:8501` | Pages 1–8 |
| FastAPI | `127.0.0.1:8000` | Pages 7–8 live data; external API use |
| Qdrant | none (embedded local path) | X02 only |
| HDFS / Spark / Kafka / Flink | existing core topology | Not used by the extension runtime |

Start order for the extension demo: API first, then dashboard. Stop the API before rebuilding
the index.

---

## 5. Failure handling

| Failure | Behaviour |
|---|---|
| Graph outputs missing | Page 6 and `/api/v1/graph/*` return a clear error/503; no synthetic graph |
| Discovery manifest missing | Page 7 shows manifest error; `/api/v1/discovery/search` returns 503 |
| Qdrant DB locked | API returns 503 with a message to stop the other owner process |
| API stopped | Pages 7–8 show an offline callout with `scripts\104_start_api.ps1` |
| Invalid parameter | 422 structured validation error |
| Unknown product | 404 with the valid product list |
| Write method | 405 `method_not_allowed` |
| Artifact corrupt | Product loader raises; API returns 503 rather than partial data |

---

## 6. Storage

| Path | Size (observed) | Git |
|---|---:|---|
| `outputs/extensions/graph/` | 7,138,528 bytes | committed project output (small) |
| `outputs/extensions/discovery/index_manifest.json` | ~30 KB (current size in `evidence/extensions/metrics_snapshot.json`) | committed project output |
| `outputs/extensions/discovery/evaluation_report.json` | ~55 KB | committed project output |
| `data/extensions/discovery/qdrant_local/` | ~4.0 MB (4,014,683 bytes recorded) | **gitignored** |
| `data/extensions/discovery/embedding_cache.json` | ~7.0 MB (local vector build cache) | **gitignored** |
| `data/extensions/discovery/model_cache/` | 66,465,124-byte ONNX + tokenizer | **gitignored** |

The generated local database, vector cache and model cache are intentionally excluded from
version control; they are reproducible from the scripts and the documented model placement
(deleting `embedding_cache.json` only means the next rebuild re-embeds every chunk).

---

## 7. Why these design choices

* **NetworkX** is sufficient for 262 nodes / 26k edges and keeps the graph stage transparent
  and testable; no distributed graph engine is needed.
* **Inverse-log distance** makes betweenness meaningful for weighted strengths without
  pretending trip counts are travel costs.
* **BGE-small + FastEmbed ONNX** provides real semantic embeddings on CPU with no PyTorch and
  no remote API, matching the host memory constraint.
* **Qdrant local mode** avoids running a server while still using a genuine vector database
  and payload filters.
* **A separate FastAPI service** demonstrates a real service boundary and lets the dashboard
  consume data over HTTP instead of importing extension code.
* **Read-only, local-only, explicit failure** keeps the extension honest and safe.

---

## 8. References

See `docs/GRAPH_ANALYTICS_REPORT.md`, `docs/SEMANTIC_DISCOVERY_REPORT.md` and
`docs/REST_API_REFERENCE.md` for technology citations (NetworkX, Louvain, PageRank,
Brandes betweenness, BGE/C-Pack, Qdrant, FastEmbed, FastAPI, Pydantic, Uvicorn).
