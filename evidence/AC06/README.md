# AC06 — Reproducible performance comparison

## What to open

| File | Shows |
|---|---|
| `benchmark_report.json` | Dataset, method, inputs, statistics, all measurements |
| `performance_runs.csv` | One row per warm-up/measured run |
| `plans/*.txt` | Physical plans for each strategy |
| `../../docs/PERFORMANCE_REPORT.md` | Method, results, validity threats |

## Acceptance points

- Experiment A: CSV vs Parquet with identical rows, columns, and query.
- Experiment B: unpartitioned vs date-partitioned Parquet with the same selective
  predicate.
- Four strategies total, at least three **measured** runs each.
- One warm-up per strategy is recorded but excluded from statistics.
- Input bytes/files are captured via the Hadoop FS API.

## Honest caveats

- HDFS/OS page cache is not explicitly dropped between runs.
- One worker and a 3-day subset keep the experiment feasible on a 4 GB VM.
- Ratios and plans matter more than absolute seconds.
