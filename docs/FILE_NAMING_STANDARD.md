# File and Naming Standard — Smart City Traffic Data Platform (SCTP)

This standard records the naming conventions used in the submission directory
`04-projects/231091015/` and the protected names that must not be renamed. It
describes current practice and preserved exceptions; no filenames were renamed
during the 2026-12-16 professionalization pass.

## 1. Core principles

1. Names are descriptive, lowercase for code and artifacts, and avoid
   duplicate alternative names for the same concept.
2. Public identity terms are **Smart City Traffic Data Platform** and **SCTP**;
   machine identifiers use the existing lowercase `sctp` /
   `smart-city-traffic-data-platform` forms for compatibility.
3. Existing protected names (contracts, evidence directories, numbered scripts,
   published products) take precedence over stylistic normalization.
4. Renaming is never done casually: update every reference, test, and evidence
   link in the same change, and preserve historical directories referenced by
   earlier records.

## 2. Directory naming

| Location | Convention | Examples |
|---|---|---|
| Source packages | lowercase `snake_case` | `src/common/`, `src/ingestion/`, `src/batch/`, `src/streaming/`, `src/quality/`, `src/products/`, `src/storage/`, `src/visualisation/` |
| Config/contracts/deployment | lowercase fixed names | `configs/`, `contracts/`, `deployment/hadoop/conf/`, `sql/`, `tests/unit/`, `tests/integration/` |
| Documentation | uppercase descriptive Markdown names | `docs/PROJECT_IDENTITY.md`, `docs/CLEANUP_AUDIT.md`, `docs/DATA_PRODUCTS.md` |
| Evidence | protected uppercase `AC` + two-digit number | `evidence/AC01/` … `evidence/AC09/` |
| Outputs | lowercase functional area | `outputs/reports/`, `outputs/benchmarks/`, `outputs/products/`, `outputs/streaming/`, `outputs/logs/`, `outputs/samples/` |

## 3. Python naming

- Modules, packages, functions, variables, and JSON/YAML keys use
  `snake_case`: `spark_traffic_pipeline.py`, `materialize_metrics.py`,
  `check_products`, `event_count`, `window_start_utc`.
- Classes use `PascalCase`: `Config`, `PublicationConflictError`, and test
  classes such as `PublishedProductTests`.
- Constants use `UPPER_SNAKE_CASE`: `PROJECT_ROOT`, `OFFICIAL_PRODUCTS`.
- Private helpers use a leading underscore where already established.
- Test modules follow `tests/unit/test_<area>.py` and
  `tests/integration/test_<area>.py` (for example `test_quality_rules.py`,
  `test_published_products.py`).
- New Python files must use `snake_case`; no alternative or duplicate module
  names for the same responsibility.

## 4. PowerShell runbook naming

Operator scripts keep the numbered two-digit execution sequence:

```text
scripts/
  _common.ps1
  00_env_check.ps1
  05_build_images.ps1
  10_acquire_data.ps1
  20_start_storage.ps1
  25_upload_bronze_t03.ps1
  30_run_batch.ps1
  40_run_benchmark.ps1
  45_stop_batch.ps1
  50_start_streaming.ps1
  55_replay_streaming.ps1
  56_recovery_test.ps1
  58_rerun_idempotency.ps1
  60_materialize_streaming.ps1
  65_build_streaming_summary.ps1
  70_publish_products.ps1
  80_run_tests.ps1
  90_collect_evidence.ps1
  95_start_dashboard.ps1
  99_stop_all.ps1
```

Rules:

- Keep the numeric prefix; it defines documented run order and is referenced in
  docs and tests.
- Use `NN_verb_object.ps1` in lowercase `snake_case` after the prefix.
- `_common.ps1` is the shared helper loaded by the numbered scripts; keep the
  leading underscore and name.
- Do not renumber scripts during documentation or cleanup changes.

## 5. Contracts, products, and schemas (protected)

The four official product names and contract files are fixed:

| Product name | Contract file | HDFS location |
|---|---|---|
| `traffic_hourly_v1` | `contracts/traffic_hourly_v1.schema.json` | `/gold/products/traffic_hourly_v1` |
| `traffic_features_v1` | `contracts/traffic_features_v1.schema.json` | `/gold/products/traffic_features_v1` |
| `road_image_manifest_v1` | `contracts/road_image_manifest_v1.schema.json` | `/gold/products/road_image_manifest_v1` |
| `traffic_window_metrics_v1` | `contracts/traffic_window_metrics_v1.schema.json` | `/gold/products/traffic_window_metrics_v1` |

Rules:

- Preserve `_v1` version suffixes and exact contract names; never rename a
  published product or create a parallel alias.
- `tlc_daily_zone_v1` is a separately catalogued additional analytical dataset,
  not a fifth mandatory product.
- JSON schema files use `<product>.schema.json`; evidence copies under
  `evidence/AC07/schemas/` must remain byte-identical to `contracts/`.
- Snapshot/metadata JSON keys use `snake_case` and UTC ISO-8601 timestamps.

## 6. Evidence and artifact naming

- Evidence directories are **protected**: `evidence/AC01/` through
  `evidence/AC09/` (uppercase `AC`, two digits). Do not lowercase or rename.
- Evidence filenames use `snake_case`, with numeric step prefixes where they
  record an ordered procedure: `evidence/AC08/recovery/01_job_before_savepoint.txt`,
  `02_savepoint.txt`, `04_kafka_outage.txt`, `06_resume_from_savepoint.txt`,
  `07_job_after_resume.txt`, `09_duplicate_resend.txt`.
- Evidence mirrors and read-back copies are intentional (for example
  `evidence/AC03/` ↔ `outputs/reports/`, `evidence/AC04/` ↔ `outputs/streaming/`,
  `evidence/AC04/recovery/` ↔ `evidence/AC08/recovery/`,
  `evidence/AC07/readback_copies/` holding actual HDFS-downloaded Parquet).
  Keep them synchronized and byte-identical when present.
- Generated JSON reports use descriptive `snake_case` names such as
  `product_readback_verification.json`, `streaming_summary.json`,
  `benchmark_report.json`, `acceptance_matrix.json`.
- Markdown documentation names are uppercase descriptive words joined with
  underscores: `PROJECT_IDENTITY.md`, `CLEANUP_AUDIT.md`,
  `FILE_NAMING_STANDARD.md`, `PROJECT_STRUCTURE.md`, `DATA_CONTRACTS.md`.
  Do not introduce lowercase aliases of existing documents.

## 7. Preserved exceptions and superseded artifacts

These existing names are retained deliberately; they are not renamed by the
professionalization pass:

| Path / pattern | Reason preserved |
|---|---|
| `course-bigdata-analytics`, `04-projects/231091015/` | Required repository and student submission directory names |
| `compose.yaml`, `compose.lowmem.yaml` | Existing Compose entry points and documented commands |
| `.env.example`, `requirements.txt`, `.gitignore` | Standard fixed names |
| `outputs/products/traffic_hourly_v1_sample.parquet/`, `outputs/products/traffic_features_v1_sample.parquet/` | Sample directories copied by `scripts/30_run_batch.ps1` into `outputs/products/`; verified outputs/samples duplicates, preserved to avoid changing AC03 script behavior |
| `outputs/samples/*_sample.parquet/`, `evidence/AC03/samples/*` | Spark-generated local samples and evidence mirrors; preserved |
| `outputs/streaming/traffic_window_metrics_v1_sample.csv` | Produced by `materialize_metrics.py` and documented in AC04 evidence |
| `evidence/AC03/hdfs_readback_verification.py` | Canonical verification helper preserved as evidence |
| `src/common/io_utils.py` etc. | Existing `snake_case` modules with documented imports; no renames |
| `docs/STREAMING_DESIGN.md` and `docs/STREAMING_ARCHITECTURE.md` | Distinct design and architecture documents both referenced; preserved rather than merged or renamed |

Historical entries in `docs/IMPLEMENTATION_LOG.md` that mention the earlier
temporary directory `_student-id-pending` describe the pre-2026-12-15 state;
they are historical record, not current identity. No current configuration or
documentation uses a pending student ID.

## 8. Rename or removal protocol

Before removing or renaming any file:

1. Inspect repository status and record the existing file inventory and hashes.
2. Search code, scripts, tests, docs, and evidence for references; determine
   whether the item is active source (C), submission documentation (D),
   evidence (E), temporary (F), duplicate (G), or unused generated (H).
3. Preserve anything questionable or required by tests, contracts, evidence
   mirrors, or verified products.
4. Update all references and tests in the same change if a rename is proven
   necessary; never leave broken links.
5. Never use destructive Git/Docker commands or remove persistent volumes/HDFS
   data. Record removals and verification in `docs/CLEANUP_AUDIT.md`.
