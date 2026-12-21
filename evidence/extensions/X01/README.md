# X01 evidence — Mobility Graph Analytics

| File | What it is |
|---|---|
| `graph_summary.json` | Copy of the generated graph summary (counts, checks, top zones/edges, communities) |
| `graph_metadata.json` | Copy of the generated methodology/lineage metadata |
| `graph_verification.json` | Actual output of `verify_graph_outputs()` re-run on 2026-12-18 |
| `graph_verification.log` | Human-readable transcript of the same verification command |
| `build_record.json` | Recorded build facts, original command, elapsed time and provenance |
| `silver_sample/` | Two genuine Silver TLC Parquet files used by the repeatability unit test |

## Status

* All 10 verifier checks passed.
* Graph: 262 nodes, 26,029 directed edges, 2,773,811 represented trips,
  2,926,120 Silver rows scanned, 152,309 self-loop rows excluded, 4 communities,
  modularity 0.20820184584066725.
* Unit tests: `tests/unit/test_extension_graph.py` — 4 passed.

## Provenance note

The full graph was built on 2026-12-17 from a read-only HDFS export of
`/silver/tlc_trips_clean` (248 Parquet files, 87,155,881 bytes, 2,926,120 rows)
in 28.17 s with 100,000-row batches. By the time evidence was packaged,
Docker Desktop / HDFS had been stopped and the temporary export had been
removed, so the outputs were re-read and re-verified rather than rebuilt.
No values were edited. `scripts/101_build_mobility_graph.ps1` performs the
full export + build when HDFS is running; `-SkipHdfsCheck` only reuses an
existing genuine export and never fabricates input.

The graph is a NYC TLC origin–destination mobility graph, not a physical road
network. Zone IDs are genuine; no names or coordinates are invented.
