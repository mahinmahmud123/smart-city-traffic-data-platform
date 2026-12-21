# X02 evidence ? Semantic Data Discovery

| File | What it is |
|---|---|
| `index_build.log` | Actual stdout of the final recorded persistent index build |
| `index_manifest.json` | Copy of the generated manifest (sources, hashes, counts, model, schema, vector-cache reuse) |
| `index_resources.json` | Measured build time, RAM/disk around the build, DB/model paths |
| `model_record.json` | Local ONNX model file size and SHA-256 plus tokenizer file list |
| `evaluation.log` | Actual output of the retrieval evaluation CLI |
| `evaluation_report.json` | Copy of the full 36-query evaluation report (semantic vs BM25, filters) |
| `run_102_*.log` | Captured script run logs during finalization/verification |

## Recorded final results

* Documents indexed: **58**; chunks/points: **658**; vector size: **384**. The manifest
  asserts `points_count == chunk_count` (658 points; 58 sources, 650 platform-level chunks
  and 2 chunks per official product).
* Model: `BAAI/bge-small-en-v1.5` via FastEmbed 0.10.0 local ONNX CPU (no PyTorch,
  no remote embedding API); ONNX SHA-256
  `51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431`.
* Qdrant: local persistent mode, collection `sctp_documents_v1`, cosine distance,
  4,014,683-byte database under gitignored `data/extensions/discovery/qdrant_local/`.
* Build history: initial full build (52-doc corpus, 555 chunks) embedded all 555 chunks in
  1,551.28 s; corpus-growth rebuild (58 docs, 651 chunks) embedded 128 and reused 523 in
  79.15 s; clean rebuild after the local-mode stale-point fix reused all 651 vectors in
  25.45 s; documentation-expansion rebuild (58 docs, 657 chunks) embedded 55 and reused 602
  in 62.38 s. The final documentation-freeze rebuild produced 58 docs / 658 chunks with
  4 embedded + 654 reused vectors in 22.86 s; evidence manifest/evaluation copies match the
  generated outputs verbatim and every manifest source SHA-256 matches the file on disk.
* Retrieval evaluation (36 manually defined queries, top-5, final 658-point index):
  * Semantic: Recall@5 **0.5602**, MRR@5 **0.6528**, success@5 **0.8889**, 32/36 queries
    with a hit.
  * BM25 baseline: Recall@5 **0.5972**, MRR@5 **0.5667**, success@5 **0.8889**, 32/36
    queries with a hit.
  * Per-query latency is measured on the host and varies with CPU load; exact recorded
    values are in `evaluation_report.json` and `evaluation.log` (final run semantic mean
    33.972 ms, BM25 mean 2.252 ms).
  * Metadata filter check (category=`product_contract`): 5 results, all match.
* Missed queries (not hidden): semantic misses Q02, Q03, Q05, Q12; BM25 misses Q01, Q07,
  Q18, Q28.

The model file, Qdrant database and incremental vector cache live under
`data/extensions/discovery/` and are gitignored. Local persistent Qdrant permits a single
owner process; stop the API before rebuilding the index.
