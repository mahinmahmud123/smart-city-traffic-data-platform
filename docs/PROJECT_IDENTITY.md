# Project Identity — Smart City Traffic Data Platform (SCTP)

This document is the authoritative identity record for the final university
submission. It defines the official names, paths, dashboard identity, and
identity-preservation rules used across the repository. It does not change or
extend verified AC01–AC07 functionality.

## 1. Official identity

| Field | Official value |
|---|---|
| Project name | **Smart City Traffic Data Platform** |
| Short name / brand | **SCTP** |
| Subtitle | **A Distributed Big Data Platform for Traffic Analytics and Real-Time Stream Processing.** |
| Student ID | **231091015** |
| Repository directory | `course-bigdata-analytics` |
| Submission directory | `04-projects/231091015/` |
| Version | `1.0.0` |
| Course | Big Data Technology and Application — final project (T01–T09) |
| Final audit date | 2026-12-16 (Asia/Shanghai) |

`course-bigdata-analytics` is the preserved repository directory name and
`04-projects/231091015/` is the preserved student submission directory. Neither
directory is renamed by this professionalization pass.

## 2. Configuration and machine identifiers

`configs/pipeline.yaml` records the identity in the `project` block:

| Key | Value | Purpose |
|---|---|---|
| `project.name` | `smart-city-traffic-data-platform` | Stable lowercase machine slug used in published product metadata; retained for compatibility with the existing catalogue |
| `project.display_name` | `Smart City Traffic Data Platform` | Human-readable official project name |
| `project.short_name` | `sctp` | Lowercase machine short name used for images/services/config keys |
| `project.brand` | `SCTP` | Official display short name / brand |
| `project.subtitle` | `A Distributed Big Data Platform for Traffic Analytics and Real-Time Stream Processing.` | Official subtitle |
| `project.student_id` | `231091015` | Verified student ID (no longer pending) |
| `project.student_id_status` | `Verified: submission directory 04-projects/231091015` | Current verification state |
| `project.repository` | `course-bigdata-analytics` | Repository directory |
| `project.submission_directory` | `04-projects/231091015` | Submission path |

Container/service names retain the `sctp-*` prefix (for example
`sctp-student-namenode-1`, `sctp/hadoop:3.5.0`, `sctp-batch-t03`,
`sctp-flink-windows`). Contract names and evidence directory names are
protected and unchanged:

- Contracts: `traffic_hourly_v1`, `traffic_features_v1`,
  `road_image_manifest_v1`, `traffic_window_metrics_v1`.
- Evidence directories: `evidence/AC01/` through `evidence/AC09/`.
- Data-product catalogue: project slug `smart-city-traffic-data-platform`,
  student ID `231091015` (see `outputs/products/product_catalog.json` and
  `evidence/AC07/product_catalog.json`).

## 3. Dashboard identity (implemented and captured; T09/AC09 completed)

The official dashboard identity is presented by the running dashboard and
captured in `evidence/AC09/dashboard.png` and the four `page_*.png` screenshots:

| Element | Official value |
|---|---|
| Page title | `Smart City Traffic Data Platform` |
| Brand | `SCTP` |
| Subtitle | `Distributed Traffic Analytics and Streaming Platform` |

The dashboard is implemented in `src/visualisation/dashboard.py` (compatibility
wrapper `src/visualisation/app.py`), renders five pages from verified artifacts
only, and shows the identity in the browser tab, sidebar brand and hero header.
It was launched via `scripts/90_run_dashboard.ps1` on `127.0.0.1:8501` and
verified on 2026-12-17. See `docs/DASHBOARD_GUIDE.md` and
`docs/VISUALISATION_SOURCE_TRACE.md`.

## 4. Where identity is propagated

| Location | Identity content |
|---|---|
| `README.md` | Starts with project name, `SCTP` subtitle, and Student ID `231091015`; covers all 21 required sections |
| `configs/pipeline.yaml` | Official display identity, subtitle, student ID, repository, and submission directory |
| `docs/PROJECT_IDENTITY.md` | This authoritative identity record |
| `docs/PROJECT_STRUCTURE.md` | Directory-level map of the submission package |
| `docs/FILE_NAMING_STANDARD.md` | Naming rules, protected names, and preserved legacy names |
| `docs/CLEANUP_AUDIT.md` | Audit inventory, cleanup decisions, and verification record |
| `docs/DASHBOARD_GUIDE.md` | Official dashboard page title, brand, subtitle, architecture, pages, run/capture commands, and verification results |
| `docs/SUBMISSION_CHECKLIST.md` | Identity confirmation and remaining human submission steps |
| `docs/PROGRESS.md` | Current audit state, including the 2026-12-16 professionalization pass |
| `docs/TASK_TRACEABILITY.md` / `docs/EVIDENCE_INDEX.md` | Links to identity, cleanup, naming, and structure documentation |
| `docs/acceptance_matrix.json` (`evidence/acceptance_matrix.json`) | `student_id_status: "231091015 - 04-projects/231091015"` |
| `outputs/products/product_catalog.json`, `docs/DATA_PRODUCT_CATALOGUE.md`, `docs/DATA_PRODUCTS.md` | Machine project slug and Student ID `231091015` in the published catalogue |

## 5. Protected semantics and wording

The following wording must remain accurate in documentation, dashboard, and
demo material:

- **Historical replay**, not live traffic.
- **At-least-once Kafka sink** (`at_least_once_kafka_sink`), never exactly-once.
- **Metadata-only KITTI manifest** (`image_available=false`, null size/SHA),
  not an image dataset.
- **One I-94 westbound segment** (I94-WB), not city-wide traffic.
- **Taxi trips are a separate mobility semantic**, never joined to I-94
  traffic.
- **Open-Meteo is an independent reanalysis series**, not a factual
  traffic-weather alignment.
- **Fixed UTC−06:00 interpretation** for UCI local timestamps, without a full
  DST reconstruction.
- **T08/AC08 and T09/AC09 completed:** two idempotent ingestion reruns and two
  HDFS restart cycles in `evidence/AC08/rerun/` passed while preserving all four
  products; the dashboard was implemented, tested, launched locally and captured
  in `evidence/AC09/` (acceptance **9/9 verified**). Heavy Spark/Flink startup
  remained **BLOCKED** by the host RAM guard and is never claimed as rerun.

## 6. Preservation rules

- Never modify or delete course repository or reference materials
  (`_course_reference`, the course material portion of `course-bigdata-analytics`).
- Never delete Docker volumes, HDFS data, or any of the four verified published
  products; never run destructive reset/prune commands.
- Do not alter verified AC01–AC07 behavior during documentation or cleanup.
- Preserve evidence mirrors and required machine-readable JSON evidence; do not
  rename protected contract or AC directory names without updating every
  reference and test.
- Do not commit or push from an assistant session; fork/push remain student
  actions.
