# Cleanup Audit — Smart City Traffic Data Platform (SCTP)

**Audit date:** 2026-12-16 (Asia/Shanghai)  
**Project:** Smart City Traffic Data Platform (**SCTP**) — *A Distributed Big Data Platform for Traffic Analytics and Real-Time Stream Processing.*  
**Student ID:** `231091015`  
**Repository:** `course-bigdata-analytics`  
**Project root:** `C:\Users\surface\Documents\Default Project\course-bigdata-analytics\04-projects\231091015`

This audit records the professionalization and safe-cleanup pass performed for the final university submission. The pass was documentation- and hygiene-focused: no verified AC01–AC07 functionality, four official data product, HDFS dataset, Docker volume, or course/reference material was modified or deleted. T08 and T09 were not started at the time of this 2026-12-16 audit; both were completed in later phases (AC08 in `docs/REPRODUCIBILITY_REPORT.md`, AC09 in `docs/IMPLEMENTATION_LOG.md` section 2026-12-17 and `evidence/AC09/`), and the current acceptance matrix is **9/9 verified**. Historical pending statements below describe only the 2026-12-16 audit snapshot.

## 1. Audit method and safety constraints

1. The parent Git repository was inspected before any edit: root `C:/Users/surface/Documents/Default Project/course-bigdata-analytics`, remote `https://gitee.com/gitconomy/course-bigdata-analytics.git`, HEAD `abe6bd2 Translate CoLab 04 README to English`. `git status --short` showed only `?? 04-projects/231091015/`; there were no tracked modifications and no uncommitted tracked work.
2. Every scoped file under `04-projects/231091015/` was hashed before cleanup. The original inventory (466 files, excluding `.venv/`, `data/raw/`, `__pycache__/`, `.pytest_cache/`) is preserved at `C:\Users\surface\AppData\Local\Temp\opencode\sctp_original_inventory.json`; the post-cleanup inventory (468 files after the four new documentation files) is at `C:\Users\surface\AppData\Local\Temp\opencode\sctp_final_inventory.json`.
3. Each candidate for removal was checked against code, scripts, tests, docs, contract definitions, evidence, and build/run references. Items were classified as A–H: course material (A), reference/unrelated workspace material (B), active source/config/runtime inputs (C), submission documentation (D), evidence/results (E), temporary/empty (F), duplicate (G), or unused generated (H).
4. No destructive command was used. Specifically, none of `git reset --hard`, `git clean -fd`, `docker system prune`, `docker volume prune`, or `docker compose down -v` was run. No Docker volume, HDFS file, or published product was removed. Heavy services were not started, and no commit or push was made.
5. Files outside `04-projects/231091015/` were read-only during this audit. Raw downloads under `data/raw/`, local `.venv/` and caches, and generated `__pycache__` directories were excluded from cleanup counts and left intact.

## 2. Parent workspace items inspected

| Workspace item (actual path) | Category | Observed state | Action |
|---|---|---|---|
| `C:\Users\surface\Documents\Default Project\course-bigdata-analytics` | A course repository + active project container (C/D/E inside `04-projects/231091015/`) | Git repo, remote `gitee.com/gitconomy/course-bigdata-analytics.git`, HEAD `abe6bd2`; 51,027 files / 610.32 MB excluding `.git`; `git status --short` = `?? 04-projects/231091015/` only | Preserved; only edited files inside the untracked student directory. No course files modified. |
| `C:\Users\surface\Documents\Default Project\_course_reference` | B course reference | Same remote and HEAD; clean Git status; 647 files / 61.38 MB | Read-only reference; untouched (mtime 2026-12-14 21:08:08). |
| `C:\Users\surface\Documents\Default Project\presentation_source_pack` | B unrelated reference | YardOS presentation pack, 39 files / 9 MB, 17 top-level Markdown documents; unrelated to SCTP | Preserved untouched (mtime 2026-12-14 08:27:13). |
| `C:\Users\surface\Documents\Default Project\code-dispatch.html` | B unrelated reference | YardOS `DispatchService` HTML snippet; unrelated to SCTP | Preserved untouched (mtime 2026-12-05 09:54:27). |

No external workspace item was copied into the submission, renamed, modified, or deleted.

## 3. File-count reconciliation

Scope for both counts: all files under `04-projects/231091015/`, excluding `.venv/`, `data/raw/`, `__pycache__/`, and `.pytest_cache/`.

| Area | Original files | Final files | Change |
|---|---:|---:|---|
| Root files (`.env.example`, `.gitignore`, `README.md`, `compose.yaml`, `compose.lowmem.yaml`, `requirements.txt`) | 6 | 6 | `README.md` rewritten; 5 others unchanged |
| `configs/` | 1 | 1 | `configs/pipeline.yaml` identity update |
| `contracts/` | 4 | 4 | Unchanged (protected schemas) |
| `data/manifests/` | 5 | 5 | KITTI manifest broken script name fixed; all still present |
| `deployment/` | 11 | 11 | Unchanged |
| `docs/` | 24 | 28 | +4 new docs (`PROJECT_IDENTITY.md`, `CLEANUP_AUDIT.md`, `FILE_NAMING_STANDARD.md`, `PROJECT_STRUCTURE.md`); existing docs updated where noted |
| `evidence/` | 237 | 237 | All preserved; AC09 mapping path fixed; KITTI manifest limitation wording fixed; acceptance matrix regenerated |
| `outputs/` | 101 | 100 | −1 removed duplicate helper; all products, reports, benchmarks, logs, samples preserved |
| `scripts/` | 20 | 20 | Unchanged (all numbered scripts + `_common.ps1`) |
| `sql/` | 5 | 5 | Unchanged |
| `src/` | 39 | 38 | −1 unused package file (`src/analytics/__init__.py`); one KITTI instruction string fixed |
| `tests/` | 13 | 13 | Unchanged |
| **Total** | **466** | **468** | **−2 removed, +4 added, 16 modified, 448 byte-identical unchanged** |

Final reconciliation: `466 − 2 removed + 4 added = 468`. The 16 modified files are listed in Section 6; the 448 unchanged files match their original SHA-256 hashes.

Outside this scoped count, the local ignored tree remains intact: `data/raw/` (7,488 raw/downloaded files), `.venv/` (local host environment), and cache directories. None is part of the Git submission or cleanup count.

## 4. Classification of all project files/folders (A–H)

| Class | Meaning | Final scoped files | Where / notes |
|---|---|---:|---|
| A | Course material | 0 inside submission | Course repository and `_course_reference` live outside `04-projects/231091015/` and were untouched. |
| B | Reference / unrelated workspace material | 0 inside submission | `_course_reference`, `presentation_source_pack`, and `code-dispatch.html` are external, preserved. No reference copy was imported. |
| C | Active source, config, contracts, tests, scripts, deployment, runtime inputs | 97 | `src/` 38, `scripts/` 20, `contracts/` 4, `configs/` 1, `sql/` 5, `tests/` 13, `deployment/` 11, root runtime/config files 5. Also `data/raw/` (7,488 local ignored inputs) preserved outside scoped count. |
| D | Submission documentation | 29 | `README.md` (1) + `docs/` (28 Markdown/JSON docs). |
| E | Evidence, results, and provenance metadata | 342 | `evidence/` 237, `outputs/` 100, `data/manifests/` 5. |
| F | Temporary / empty | 0 files remaining | Removed empty directories `notebooks/`, `data/local/`, `evidence/AC03/samples_run3/` (no files inside). Local temp scripts were written only under `C:\Users\surface\AppData\Local\Temp\opencode\`. |
| G | Duplicate | 1 removed, intentional mirrors preserved | Removed `outputs/logs/verify_hdfs_outputs.py` (see Section 5). 93 intentional duplicate groups / 234 files remain preserved (see Section 7). |
| H | Unused generated | 1 removed | Removed `src/analytics/__init__.py` and its package directory (zero references). Generated samples and caches required or ignored were preserved. |

Original classification for comparison: 98 C + 25 D + 343 E = 466 files, plus 3 empty directories and the two removable G/H files above.

## 5. Removed items (exact paths)

### 5.1 Files removed (2)

| Path | Original size / SHA-256 | Classification | Why proven unnecessary | Verification |
|---|---|---|---|---|
| `outputs/logs/verify_hdfs_outputs.py` | 3,335 bytes; `4dd9b1488a123302d6014ff0918bd6bb5d52a45e7393e01b652368a3a8f758dc` | G duplicate / H unused | Byte-identical duplicate of `evidence/AC03/hdfs_readback_verification.py` (same size and SHA-256); zero references anywhere in code, scripts, tests, docs, or evidence | `grep`/Python scan found 0 references; canonical helper remains at `evidence/AC03/hdfs_readback_verification.py` |
| `src/analytics/__init__.py` | 5 bytes; `f01a374e9c81e3db89b3a42940c4d6a5447684986a1296e42bf13f196eed6295` | H unused generated | Only file in unused package `src/analytics/`; zero imports or references in `src/`, `scripts/`, `tests/`, `docs/`, or `evidence/` | Removed package directory including its `__pycache__`; all imports rechecked |

### 5.2 Directories removed

- `src/analytics/` (package directory left after removing its only source file and generated `__pycache__`).
- `notebooks/` (empty).
- `data/local/` (empty).
- `evidence/AC03/samples_run3/` (empty).

All were confirmed empty or containing only the proven-unused package file before removal. No files were renamed anywhere in the project.

### 5.3 Explicitly preserved candidates (not removed)

- `outputs/products/traffic_hourly_v1_sample.parquet/` and `outputs/products/traffic_features_v1_sample.parquet/` — explicitly copied by `scripts/30_run_batch.ps1` (lines 108–116) as batch sample outputs; they are intentional script-generated samples, not the four official products.
- `outputs/samples/` and `evidence/AC03/samples/` — Spark sample outputs and evidence mirrors.
- `evidence/AC03/hdfs_readback_verification.py` — canonical verification helper retained.
- All evidence mirrors and read-back copies, including `evidence/AC07/readback_copies/` holding actual HDFS-downloaded Parquet copies of the four official products.
- `docs/STREAMING_DESIGN.md` and `docs/STREAMING_ARCHITECTURE.md` — distinct referenced documents.
- All `evidence/AC08/recovery/` files and all four published product directories under HDFS `/gold/products/`.

### 5.4 Preservation reconciliation

| Disposition | Files | Detail |
|---|---:|---|
| Renamed | 0 | No file or directory was renamed. |
| Removed | 2 | `outputs/logs/verify_hdfs_outputs.py`, `src/analytics/__init__.py` (plus 3 empty dirs and the emptied `src/analytics/` dir). |
| Preserved from original | 464 | 448 byte-identical unchanged files + 16 intentionally modified files (Section 6.2). |
| Added | 4 | New documentation files in Section 6.1. |
| **Final total** | **468** | `464 + 4 = 468`; matches the post-cleanup inventory. |

HDFS state was also checked read-only: `/raw/` still contains `kitti`, `open_meteo`, `smoke`, `tlc`, `uci`; `/silver/` still contains `_smoke`, `tlc_trips_clean`, `uci_traffic_clean`, `weather_hourly_clean`; `/gold/staging/streaming/traffic_window_metrics_v1/traffic_window_metrics_v1.parquet` is present at 208,211 bytes and replication 3.

## 6. Modified files and identity/reference fixes

### 6.1 New files added (4)

| Path | Purpose |
|---|---|
| `docs/PROJECT_IDENTITY.md` | Authoritative official identity and protected semantics |
| `docs/CLEANUP_AUDIT.md` | This audit record |
| `docs/FILE_NAMING_STANDARD.md` | Naming conventions and protected exceptions |
| `docs/PROJECT_STRUCTURE.md` | Directory-by-directory submission structure map |

### 6.2 Modified files (16, verified by SHA-256 comparison with original inventory)

| Path | Change |
|---|---|
| `README.md` | Rewritten with official title/subtitle/Student ID and all 21 required sections using verified artifacts only |
| `configs/pipeline.yaml` | Replaced stale `student_id: "PENDING"` with verified `student_id: "231091015"`; added `display_name`, `brand`, `subtitle`, `repository`, `submission_directory`; kept machine-compatible `project.name: smart-city-traffic-data-platform` and `short_name: sctp` |
| `docs/DASHBOARD_GUIDE.md` | Documented official dashboard identity (`Smart City Traffic Data Platform`, `SCTP`, `Distributed Traffic Analytics and Streaming Platform`) and pending T09 truthfully |
| `docs/EVIDENCE_INDEX.md` | Added identity/audit doc links; clarified AC09 source mapping and pending screenshot status |
| `docs/IMPLEMENTATION_LOG.md` | Added historical note about earlier `_student-id-pending` name; appended 2026-12-16 professionalization entry (historical entries preserved) |
| `docs/PROGRESS.md` | Removed duplicate task-list entries; added professionalization/cleanup section; preserved 7 verified / 2 partial / 0 pending state |
| `docs/PROJECT_PLAN.md` | Added official identity header |
| `docs/SUBMISSION_CHECKLIST.md` | Updated student/project identity status and current directory wording without rewriting history |
| `docs/TASK_TRACEABILITY.md` | Added links to identity/cleanup/naming/structure docs; noted documented dashboard identity and pending screenshot |
| `docs/acceptance_matrix.json` | Regenerated by verified `python -m src.quality.acceptance` run; statuses unchanged (7 verified, 2 partial, 0 pending) |
| `evidence/acceptance_matrix.json` | Regenerated mirror of the above; byte-identical to `docs/acceptance_matrix.json` |
| `evidence/AC09/visualisation_sources.md` | Fixed broken reference to `evidence/AC08/recovery/08_duplicate_after_restart.txt` → actual `evidence/AC08/recovery/09_duplicate_resend.txt` |
| `data/manifests/kitti_object_detection.manifest.json` | Replaced nonexistent script instruction `scripts/build_products.py` in `manual_access_steps` with truthful optional-image guidance referencing `docs/DATA_PRODUCTS.md` |
| `evidence/AC01/kitti_object_detection.manifest.json` | Same KITTI wording fix; remains byte-identical to `data/manifests/kitti_object_detection.manifest.json` (both SHA-256 `f1ec556ef3bb4b21162f43474047bea480abbd8a31f686f66a99421a6a960845`) |
| `evidence/AC07/kitti_limitations.json` | Same KITTI wording fix in copied limitation metadata |
| `src/ingestion/kitti.py` | Same KITTI instruction string fix in source manifest builder; no data/processing logic changed |

`src/visualisation/app.py` was **not** modified; T09 dashboard implementation/capture remains pending. `docs/DATA_PRODUCTS.md`, `docs/DATA_PRODUCT_CATALOGUE.md`, contracts, published products, and all product catalogue/read-back artifacts were not modified.

### 6.3 Broken references fixed

1. `evidence/AC09/visualisation_sources.md`: missing `evidence/AC08/recovery/08_duplicate_after_restart.txt` replaced with existing `evidence/AC08/recovery/09_duplicate_resend.txt`.
2. KITTI manifest/limitations/source (`src/ingestion/kitti.py`, `data/manifests/kitti_object_detection.manifest.json`, `evidence/AC01/kitti_object_detection.manifest.json`, `evidence/AC07/kitti_limitations.json`): removed reference to nonexistent `scripts/build_products.py`; no script with that name exists in the submission.
3. Stale identity metadata in `configs/pipeline.yaml` (`student_id: "PENDING"` and "No student ID was supplied...") replaced with verified Student ID `231091015` and submission directory.

## 7. Duplicate analysis

- **Original scoped inventory:** 94 duplicate SHA-256 groups containing 237 files.
- **Final scoped inventory:** 93 duplicate groups containing 234 files.
- **Changes explained:** removal of `outputs/logs/verify_hdfs_outputs.py` dissolved its 2-file duplicate pair (−1 group, −2 files, leaving the canonical AC03 helper as a unique file); removal of the empty `src/analytics/__init__.py` shrank the shared empty-`__init__.py` group from 12 files to 11 (−1 file, group still retained). No other duplicate statuses changed.
- **Decision:** all remaining duplicate groups were deliberately preserved because they are evidence/output mirrors, read-back copies, shared empty package initializers, or script-generated samples required by tests and verified scripts. Removing any of them would risk breaking AC01–AC07 traceability or re-run behavior.

Representative preserved duplicate groups (actual paths):

- 8 copies of `traffic_window_metrics_v1.parquet` across `evidence/AC04/gold_staging/`, `evidence/AC04/hdfs_staging_readback/`, `evidence/AC04/`, `evidence/AC07/readback_copies/traffic_window_metrics_v1/`, and output mirrors.
- 4 copies of `source_inventory.json` at `data/manifests/source_inventory.json`, `evidence/AC01/source_inventory.json`, `evidence/AC03/source_inventory.json`, `outputs/reports/source_inventory.json`.
- 3 copies each of `lineage.json` and `quality_report.json` across `evidence/AC03/`, `evidence/AC05/`, and `outputs/reports/`.
- 15 Spark `_SUCCESS` marker files and 10 `. _SUCCESS.crc` files under `evidence/AC03/samples/` and sample Parquet directories.
- Identical compressor/copy mirrors under `evidence/AC04/recovery/` ↔ `evidence/AC08/recovery/` and contract copies under `evidence/AC07/schemas/`.
- 11 shared empty `__init__.py` package markers under `src/` and `tests/`.

## 8. Verification executed (final state)

All commands below were run from `C:\Users\surface\Documents\Default Project\course-bigdata-analytics\04-projects\231091015` on 2026-12-16 after cleanup and documentation edits. Heavy services were not started.

| Check | Command / method | Result |
|---|---|---|
| Python bytecode compilation | `.\.venv\Scripts\python.exe -m compileall -q src tests` | exit code 0 |
| Python imports | Import every module under `src/` with host `.venv` | 34 modules imported (including Streamlit script counted without runtime launch); 4 expected container-only modules require host-absent `pyspark` (`src.batch.benchmark`, `src.batch.spark_traffic_pipeline`, `src.storage.spark_smoke`) or `pyflink` (`src.streaming.flink_traffic_windows`); 0 unexpected import failures. All are byte-compiled by `compileall` and were exercised in their Docker runtime phases. |
| Script/source path references | Scanned 83 path tokens in `scripts/`, `src/`, `tests/` | 0 real missing targets; only expected pending paths `evidence/AC08/rerun/` and `evidence/AC09/dashboard.png` and regex prefix match on existing `evidence/AC07/publication_log.jsonl` |
| Docker Compose configuration | `docker compose -f compose.yaml -f compose.lowmem.yaml config --quiet` | exit code 0 |
| Unit tests | `.\.venv\Scripts\python.exe -m pytest tests/unit -q -p no:cacheprovider` | **68 passed, 0 skipped** |
| Integration tests | `.\.venv\Scripts\python.exe -m pytest tests/integration -q -p no:cacheprovider` | **31 passed, 0 skipped** |
| Acceptance matrix | `.\.venv\Scripts\python.exe -m src.quality.acceptance` | **7 verified (AC01–AC07), 2 partial (AC08, AC09), 0 pending**; exit 1 is expected because AC08/AC09 are partial. Refreshed identical matrices at `docs/acceptance_matrix.json` and `evidence/acceptance_matrix.json`. |
| Product contract/read-back evidence | Read `outputs/products/contract_validation.json` and `evidence/AC07/product_readback_verification.json` | `all_passed=true`; 4/4 official products passed read-back; 15/15, 19/19, 23/23, 24/24 business checks |
| Four official products present in HDFS | `docker exec sctp-student-namenode-1 hdfs dfs -ls /gold/products` | `traffic_hourly_v1`, `traffic_features_v1`, `road_image_manifest_v1`, `traffic_window_metrics_v1` present; extra `tlc_daily_zone_v1` and `_catalog` intact |
| HDFS product health | `docker exec sctp-student-namenode-1 hdfs fsck /gold/products` | `Status: HEALTHY`; 3 DataNodes; 48 files; 43 blocks; average replication 3.0; 0 missing blocks; 0 corrupt blocks |
| HDFS containers and volumes | `docker ps`; `docker volume ls` | Four existing HDFS containers still running (NameNode healthy + 3 DataNodes); all seven named volumes present (`sctp-student_flink_checkpoints`, `sctp-student_flink_savepoints`, `sctp-student_hdfs_datanode1`, `sctp-student_hdfs_datanode2`, `sctp-student_hdfs_datanode3`, `sctp-student_hdfs_namenode`, `sctp-student_kafka_data`) |
| JSON/YAML/UTF-8 validity | Parsed modified JSON/YAML and read all docs/README as UTF-8 | Valid; no encoding errors; README contains exactly 21 required top-level sections and official identity header |
| Git status | `git -C C:\Users\surface\Documents\Default Project\course-bigdata-analytics status --short` | Still only `?? 04-projects/231091015/`; no tracked course changes; no commit or push |

## 9. Confirmation of intact functionality and pending scope

- **Verified functionality intact:** No code paths for verified AC01–AC07 were changed except the KITTI manifest instruction string in `src/ingestion/kitti.py`; all 68 unit and 31 integration tests passed with 0 skipped, `compileall` exited 0, Compose config validated, and product contract/read-back checks remain `all_passed=true`. The four official products and existing HDFS data remain present and healthy; all seven Docker volumes were preserved.
- **Acceptance status unchanged:** AC01–AC07 verified; AC08 and AC09 remain partial (2 partial, 0 pending). AC08 missing `evidence/AC08/rerun/` and AC09 missing `evidence/AC09/dashboard.png` were disclosed rather than fabricated.
- **T08 not started:** `scripts/58_rerun_idempotency.ps1` and the idempotent ingestion/batch rerun were not executed. Verified streaming recovery evidence remains in `evidence/AC08/recovery/`.
- **T09 not started:** The dashboard was not launched, modified, or captured; its official identity (page title `Smart City Traffic Data Platform`, brand `SCTP`, subtitle `Distributed Traffic Analytics and Streaming Platform`) is documented only in `docs/DASHBOARD_GUIDE.md` and `docs/PROJECT_IDENTITY.md`.
- **External and submission controls:** `_course_reference`, `presentation_source_pack`, `code-dispatch.html`, and all tracked course repository files were untouched. No commit, push, fork, destructive cleanup, volume prune, HDFS delete, or heavy service launch occurred during this pass.
