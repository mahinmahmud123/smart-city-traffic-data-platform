# X02 — Semantic Data Discovery and Vector Retrieval Report

**Student ID:** 231091015
**Index:** local persistent Qdrant collection `sctp_documents_v1`
**Manifest:** `outputs/extensions/discovery/index_manifest.json`
**Evaluation:** `outputs/extensions/discovery/evaluation_report.json`
**Code:** `src/extensions/discovery/{config,index,search,evaluation}.py`
**Operator script:** `scripts/102_build_discovery_index.ps1`
**Status:** verified — 58 documents / 651 chunks indexed (651 points), 36-query
evaluation recorded on a clean persistent index.

---

## 1. Purpose

X02 adds **semantic discovery over the project's own verified artifacts**: documentation,
product contracts, quality and lineage reports, benchmark results, SQL outputs, streaming
evidence and the extension reports themselves. A user can ask a natural-language question
and receive the most relevant source passages with their file, category, product and chunk
metadata.

The extension deliberately does **not** generate answers. There is no LLM and no remote
inference. Retrieval returns source text so every result remains traceable to a repository
file.

---

## 2. Corpus and extraction

The indexer walks a fixed, explicit set of project paths (never arbitrary filesystem
locations) and extracts text from:

* Markdown documentation under `docs/` and the repository root (`README.md`);
* JSON product contracts under `contracts/`;
* the product catalogue, quality report, lineage, source inventory, Spark summary and
  benchmark reports under `outputs/`;
* SQL result CSVs under `outputs/reports/sql/`;
* streaming and recovery evidence under `outputs/` and `evidence/`;
* extension metadata and reports (`graph_metadata.json`, `graph_summary.json`,
  `EXTENSIONS_OVERVIEW.md`, `EXTENSIONS_ARCHITECTURE.md`, `EXTENSION_EVALUATION_REPORT.md`,
  `REST_API_REFERENCE.md`, `GRAPH_ANALYTICS_REPORT.md`, `SEMANTIC_DISCOVERY_REPORT.md`).

Generated local data (`data/extensions/`), the virtual environment, caches and the raw
licensed datasets are excluded.

### Indexed size

| Item | Value |
|---|---:|
| Source documents | **58** |
| Text chunks (points) | **658** |
| Total chunk text characters (with provenance prefix) | 780,524 |
| Largest chunk | 1,548 characters (including `Source:`/`Category:`/`Product:` prefix) |
| Chunk size limit | 1,300 characters |
| Chunk overlap | 180 characters |

### Chunks by category

| Category | Chunks |
|---|---:|
| api | 12 |
| architecture | 22 |
| dashboard | 43 |
| data_dictionary | 9 |
| data_quality | 6 |
| dataset_description | 62 |
| deployment | 14 |
| discovery | 17 |
| documentation | 141 |
| evidence | 6 |
| extensions | 32 |
| graph | 74 |
| lineage | 13 |
| performance | 16 |
| product_catalogue | 73 |
| product_contract | 8 |
| project_governance | 38 |
| source_inventory | 5 |
| sql_analysis | 16 |
| streaming | 51 |
| **Total** | **658** |

`product_name` is assigned from the source filename where a product is identifiable; 650
chunks are platform-level and 2 chunks belong to each of the four official products.

---

## 3. Chunking and stable identifiers

* Text is normalised (line endings, repeated blank lines) and split on paragraph
  boundaries into windows of at most 1,300 characters with 180 characters of overlap.
* Every chunk carries a **stable `doc_id`** derived from the relative source path,
  chunk index and a SHA-256 prefix of the chunk text; rebuilding an unchanged corpus
  produces the same identifiers and the same Qdrant point UUIDs.
* Every source document records its SHA-256, byte size, category, product and version.
* Each chunk text is prefixed with `Source: <path>` so the embedding sees provenance.

The manifest stores all source hashes, so a rebuild can be compared directly against the
previous index and against the files on disk.

---

## 4. Embedding model

| Item | Value |
|---|---|
| Model | **`BAAI/bge-small-en-v1.5`** |
| Dimension | **384** |
| Runtime | FastEmbed 0.10.0, ONNX Runtime 1.32.0 CPU |
| PyTorch | **not installed / not used** |
| Remote embedding API | **none** |
| Model file | `model_optimized.onnx`, 66,465,124 bytes |
| Model SHA-256 | `51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431` |
| Tokenizer files | `config.json`, `tokenizer.json`, `tokenizer_config.json`, `special_tokens_map.json` |
| Threads | 1 (CPU-only, memory-constrained host) |

BGE-small is a compact retrieval model (33M parameters) chosen because it runs on CPU
without PyTorch and fits the host's memory budget. The local model directory is passed via
FastEmbed's `specific_model_path`, so no network access is required at query time.

**Offline placement note:** the direct `huggingface_hub` download timed out on this host.
The ONNX and tokenizer files were downloaded from the `hf-mirror.com` mirror of
`Qdrant/bge-small-en-v1.5-onnx-Q` and placed in
`data/extensions/discovery/model_cache/bge-small-en-v1.5/`. The ONNX SHA-256 matches the
published LFS object id. The directory is gitignored.

---

## 5. Vector store

| Item | Value |
|---|---|
| Client | `qdrant-client 1.20.1` |
| Mode | **local persistent** (`QdrantClient(path=...)`), no server, no container |
| Path | `data/extensions/discovery/qdrant_local` (gitignored) |
| Collection | `sctp_documents_v1` |
| Points | **658** (one per chunk; manifest `points_count == chunk_count`) |
| Distance | cosine |
| Vector size | 384 |
| DB size on disk | 4,014,683 bytes (~4.0 MB) in the recorded clean rebuild |
| Concurrency | single owner process (local mode lock) |

Local persistent mode was chosen to avoid running a Qdrant server under the host RAM guard.
The trade-off is that only one process may own the database at a time: the API holds it while
running, and `scripts/102_build_discovery_index.ps1` refuses to rebuild while port 8000 is
listening.

Rebuilds clear the collection **in place** with an explicit delete-all-points filter rather
than deleting and recreating the collection. During verification it was found that
qdrant-client 1.20.1 local mode can retain stale segments from an earlier corpus when a
collection with the same name is deleted and recreated, which had left 32 obsolete points in
the database after a corpus-growth rebuild. The explicit clear plus the
`points_count == chunk_count` assertion in the manifest prevents that class of error; a unit
test now injects a stale point and asserts the next rebuild removes it.

### Incremental vector reuse

Unchanged chunk IDs reuse their vectors from the gitignored local
`data/extensions/discovery/embedding_cache.json` (model name, dimension and vectors keyed by
`doc_id`), or from the existing local collection when present. A rebuild after editing a
few documents therefore embeds only changed/new chunks:

* initial full build (52-doc corpus, 555 chunks): 555 chunks embedded, 1,551.28 s;
* corpus-growth rebuild (58 docs, 651 chunks; 6 new docs): 128 new chunks embedded, 523
  reused, 79.15 s;
* clean rebuild after the stale-point fix (unchanged 58-doc corpus): 0 embedded, 651
  reused, 25.45 s;
* documentation-expansion rebuild (58 docs, 657 chunks): 55 changed/new chunks embedded
  and 602 reused, 62.38 s;
* final documentation-freeze rebuild: only changed/new chunks were embedded and cached
  vectors were reused; exact counts and elapsed seconds are in the manifest and
  `evidence/extensions/X02/index_resources.json`;
* deleting the cache file forces every chunk to be re-embedded on the next build.

### Payload fields

`doc_id`, `text`, `source_filename`, `source_path`, `document_category`, `product_name`,
`schema_fields`, `version`, `source_sha256`, `chunk_index`, `chunk_count`,
`embedding_model`, `created_at_utc`.

Metadata filters are exact-match on `document_category` and `product_name`; `source_path`
is also supported by the search class.

---

## 6. Search

`DiscoveryIndex.search(query, top_k=5, category=None, product=None, source_path=None)`

1. validates a non-empty query and `1 <= top_k <= 20`;
2. embeds the query with the same local model;
3. runs Qdrant cosine search with an optional payload filter;
4. returns ranked results with score, source path, category, product, chunk index/count,
   source hash and model name.

The REST endpoint `GET /api/v1/discovery/search` exposes this, and dashboard page 7 calls it.

---

## 7. Retrieval evaluation

### 7.1 Method

* **36 queries** were written manually before measuring, each with one or more manually
  chosen expected relevant source documents (for example “Which report explains quarantined
  TLC rows and data quality checks?” → `docs/DATA_QUALITY_REPORT.md` and
  `outputs/reports/quality_report.json`).
* Relevance is judged at the **source-document** level, not the chunk level, so multiple
  chunks from the same file count once.
* Metrics at k=5:
  * **Recall@5** = mean fraction of expected documents retrieved;
  * **MRR@5** = mean reciprocal rank of the first relevant document;
  * **Retrieval success@5** = fraction of queries with at least one relevant document;
  * latency measured per query around the search call.
* The **baseline is BM25** over the same 658 chunks (k1=1.5, b=0.75), deduplicated to
  distinct source documents. It is a real lexical baseline, not a strawman.

### 7.2 Results (final-corpus rebuild, 58 documents / 658 chunks)

| Metric | Semantic (BGE-small + Qdrant) | BM25 baseline |
|---|---:|---:|
| Queries | 36 | 36 |
| Recall@5 | 0.5602 | **0.5972** |
| MRR@5 | **0.6528** | 0.5667 |
| Retrieval success@5 | 0.8889 | 0.8889 |
| Queries with any hit in top 5 | 32 | 32 |
| Mean latency | tens of ms (host-load dependent; exact value in report) | few ms |
| Median latency | tens of ms (host-load dependent) | few ms |
| p95 latency | tens of ms (host-load dependent) | ? |

Latency is measured on this shared, memory-constrained host and varies with CPU load
between runs; exact recorded values for the final run are in
`outputs/extensions/discovery/evaluation_report.json` and
`evidence/extensions/X02/evaluation.log`. Quality metrics are deterministic for a fixed
corpus and ranking.

Metadata filter check (`document_category = product_contract`): 5 results returned, **all
matched the filter** (`all_results_match_filter = true`), drawn from the four contract files.

Missed queries (reported in `per_query`, not hidden): semantic misses Q02, Q03, Q05 and Q12;
BM25 misses Q01, Q07, Q18 and Q28.

### 7.3 Interpretation (honest)

* Semantic retrieval improves **MRR@5 by 0.0861 absolute** (0.6528 vs 0.5667, ~15.2%
  relative): it ranks the right document higher far more often.
* BM25 has a marginally higher **Recall@5** (0.5972 vs 0.5602, +0.0231) while both methods
  have the same **success@5** (32/36 queries with at least one hit). Lexical matching
  rescues some queries and misses others.
* BM25 is roughly one to two orders of magnitude faster because it is an in-process lexical
  scan; semantic latency (tens of milliseconds on the local host) is still interactive.
* Absolute recall (~0.56) reflects a deliberately hard, manually labelled corpus with many
  near-duplicate project documents; it is not evidence of state-of-the-art retrieval.
* The earlier 52-document evaluation (before the extension reports were added to the
  corpus, and measured against a database that still contained stale points from a previous
  build) recorded semantic Recall@5 0.463, MRR@5 0.5509, success@5 0.75; it is superseded by
  the final-corpus numbers above.

---

## 8. Build cost and resources

| Item | Value |
|---|---:|
| Initial full build (52 docs / 555 chunks) | **1,551.28 s** (~25.9 min), 555 embedded, free RAM 355.8 → 1,023.3 MiB, disk 9.30 → 9.28 GiB |
| Corpus-growth rebuild (58 docs / 651 chunks) | 79.15 s, 128 embedded + 523 reused, free RAM 1.79 → 1.75 GiB, disk 21.1 GiB |
| Clean rebuild after stale-point fix (58 docs / 651 chunks) | 25.45 s, 0 embedded + 651 reused, free RAM 0.74 → 0.65 GiB, disk 21.85 → 21.83 GiB |
| Documentation-expansion rebuild (58 docs / 657 chunks) | 62.38 s, 55 embedded + 602 reused, free RAM 0.68 ? 1.0 GiB, disk 21.82 ? 21.84 GiB |
| Documents / chunks | 58 / 658 |
| Qdrant DB size | ~4.0 MB (4,014,683 bytes in the recorded rebuild; current bytes in `evidence/extensions/metrics_snapshot.json`) |
| Embedding cache size (gitignored) | ~7.1 MB local vector cache (current bytes in `evidence/extensions/metrics_snapshot.json`) |
| Model size | 66,465,124 bytes |

The full build is CPU-bound on a single thread under memory pressure; this is why the
initial build took far longer than a typical server build. It is a one-off step and is not
part of the query path. Later rebuilds reuse vectors and take seconds to a minute.

---

## 9. Reproducibility

```powershell
# Stop the REST API first: local persistent Qdrant allows one owner process.
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\102_build_discovery_index.ps1
```

The script checks disk headroom, verifies the local model exists, refuses to run while port
8000 is listening, rebuilds the index, writes the manifest, and runs the evaluation.

Python entry points:

```text
python -m src.extensions.discovery.index build --output outputs/extensions/discovery/index_manifest.json
python -m src.extensions.discovery.index search "quarantined TLC rows" --top-k 5
python -m src.extensions.discovery.evaluation --output outputs/extensions/discovery/evaluation_report.json
```

Generated artifacts are gitignored: `data/extensions/discovery/qdrant_local/`,
`data/extensions/discovery/model_cache/` and
`data/extensions/discovery/embedding_cache.json`.

---

## 10. Limitations

1. The corpus is project documentation, not an external retrieval benchmark.
2. Expected-relevant sets were defined manually by the project author; another annotator
   could choose different documents.
3. Chunking at 1,300 characters can split a table or code block; overlap mitigates but does
   not eliminate this.
4. Relevance is source-document level, so a hit anywhere in a long file counts even if the
   best passage is not first.
5. The index covers only repository text. It does not index Parquet product rows, images or
   HDFS contents.
6. Local persistent Qdrant is single-process; it is not a multi-user service.
7. qdrant-client 1.20.1 local mode required an explicit in-place point purge because
   delete/recreate could leave stale points; the manifest count assertion guards this.
8. No LLM answer synthesis, no reranker, no query expansion.
9. The embedding model was obtained through a mirror after the primary download timed out;
   its hash is recorded but the download path is not the canonical Hugging Face endpoint.

---

## 11. Citations

* BAAI. *BGE-small-en-v1.5* embedding model.
  <https://huggingface.co/BAAI/bge-small-en-v1.5>
* Xiao, S., Liu, Z., Zhang, P., Muennighoff, N. (2023). *C-Pack: Packed Resources For
  General Chinese Embedding Benchmark*. arXiv:2309.07597.
* Qdrant. *Local mode / Python client documentation*.
  <https://qdrant.tech/documentation/>
* FastEmbed. *ONNX text embedding documentation*.
  <https://github.com/qdrant/fastembed>
* Robertson, S., Zaragoza, H. (2009). *The Probabilistic Relevance Framework: BM25 and
  Beyond*. Foundations and Trends in Information Retrieval.
