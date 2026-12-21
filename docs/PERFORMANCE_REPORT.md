# Performance Report

> Results are populated **only** from `outputs/benchmarks/benchmark_report.json`,
> which is produced by `src/batch/benchmark.py`. One warm-up execution per
> strategy is recorded but excluded from statistics. No numbers are estimated.

## 1. Questions

- **A.** For identical rows, columns, and query logic, how does CSV compare with
  Parquet?
- **B.** For a selective date predicate, how does unpartitioned Parquet compare
  with date-partitioned Parquet?

## 2. Controlled design

| Factor | A: CSV vs Parquet | B: partition pruning |
|---|---|---|
| Source | NYC TLC 2024-01 Parquet | same |
| Rows | subset 2024-01-01 → 2024-01-04 (exclusive) | same |
| Columns | 8 trip columns + `pickup_date` | same |
| Query A | group by `PULocationID`, count, avg distance | — |
| Query B | same aggregate with `pickup_date = 2024-01-02` | same |
| Spark | 4.3.0 standalone, 1 worker, 8 shuffle partitions | same |
| Storage | HDFS `/benchmark/<run>/...` | same |
| Warm-up | 1 run per strategy, excluded | same |
| Measured | 3 runs per strategy | same |
| Cache | Spark DataFrame cache cleared; HDFS/OS page cache not explicitly dropped | same |

The benchmark materialises the subset three ways in HDFS:

```
/benchmark/<run>/tlc_csv/             (header CSV, 4 files)
/benchmark/<run>/tlc_parquet_unpartitioned/
/benchmark/<run>/tlc_parquet_by_date/ (pickup_date partitions)
```

Row-equivalence among the three inputs is asserted before measurement.

## 3. Results

Recorded run: `bench-20261216T003223Z` (Spark 4.3.0 standalone,
application `app-20261216003309-0004`, **238,959 rows** in the 3-day subset,
5.16–20.47 MB inputs).

| Experiment | Strategy | Runs (s) | Median (s) | Min (s) | Max (s) | Input bytes | Files |
|---|---|---|---|---|---|---|---|
| A | csv | 0.479, 0.311, 0.488 | **0.479** | 0.311 | 0.488 | 20,465,042 | 5 |
| A | parquet | 0.375, 0.205, 0.199 | **0.205** | 0.199 | 0.375 | 5,158,966 | 5 |
| B | unpartitioned_parquet | 0.206, 0.302, 0.201 | **0.206** | 0.201 | 0.302 | 5,158,966 | 5 |
| B | partitioned_parquet | 0.229, 0.203, 0.198 | **0.203** | 0.198 | 0.229 | 5,172,922 | 13 |

Speed-ups (median of 3 measured runs):

- **CSV → Parquet:** 0.479 / 0.205 = **2.34× faster**, while the Parquet input
  is **3.97× smaller** (20.47 MB vs 5.16 MB, a 74.8% reduction).
- **Unpartitioned → partitioned Parquet:** 0.206 / 0.203 = **1.015×** (about 1.5%
  faster; the difference is small and overlaps the run-to-run range, so this run
  does not claim a large pruning speed-up at this data size). The plans confirm
  the mechanism: for partitioned Parquet the date predicate is pushed into
  `PartitionFilters` (with empty `DataFilters`), while for unpartitioned Parquet
  the same predicate appears in `DataFilters`/`PushedFilters`. The 3-day subset
  has only 3 date partitions, so the absolute I/O saving is small at this size.

Plans: `outputs/benchmarks/plans/*.txt` and `evidence/AC06/plans/*.txt`
(physical plans captured per strategy). All 16 runs (4 warm-ups + 12 measured)
are in `outputs/benchmarks/performance_runs.csv`.

## 4. Interpretation rules

- Report the **median of three measured runs**; include min/max to expose noise.
- Do not compare runs from different subsets or different Spark configurations.
- CSV is expected to be larger and slower because every value is parsed; Parquet
  is columnar, compressed, and typed.
- Partition pruning helps only when the predicate matches the partition column;
  the plan should show fewer files scanned.
- HDFS/OS page cache is shared across repetitions, so this is a realistic
  workload comparison, not a cold-cache micro-benchmark.
- Absolute seconds on a 4 GB Docker VM are not comparable to a cluster; the
  ratios and plans are the transferable observations.

## 5. Threats to validity

- Small subset (≈3 days, 238,959 rows) keeps runtime bounded on constrained
  hardware, so absolute query times are sub-second.
- One worker limits parallelism, so I/O differences may be understated.
- Warm OS page cache can reduce the second strategy's advantage.
- Results are single-machine; no network shuffle bottleneck is exercised.

## 6. Reproduction

```powershell
.\scripts\20_start_storage.ps1
.\scripts\30_run_batch.ps1        # ensures Spark is up
.\scripts\40_run_benchmark.ps1    # writes outputs/benchmarks + evidence/AC06
```
