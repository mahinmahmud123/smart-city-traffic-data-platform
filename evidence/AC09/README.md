# AC09 — Traceable visualisation and demonstration

Status: **COMPLETED / verified** (T09 dashboard executed, tested, launched locally,
and captured on 2026-12-17; acceptance matrix 9/9 verified).

## What to open

| File | Shows |
|---|---|
| `dashboard.png` | Primary live screenshot of the Overview page (1600×1250, real running dashboard) |
| `page_traffic_analytics.png` | Traffic Analytics page with actual-field filters and hourly profile |
| `page_streaming_analytics.png` | Streaming Analytics page with Historical Kafka/Flink Event Replay label and at-least-once boundary |
| `page_data_products.png` | Data Products page with four verified products and KITTI metadata-only disclosure |
| `page_quality_performance.png` | Quality & Performance page with reconciliation, rules, provenance, SQL outputs and benchmark |
| `dashboard_test_report.json` | Machine-readable checks: startup, HTTP health, tests, contracts, screenshots, memory/disk |
| `dashboard_startup.log` | Actual launcher preflight and Streamlit startup output |
| `visualisation_sources.md` | Concise figure-to-artifact mapping plus recovery-case links |
| `../../docs/VISUALISATION_SOURCE_TRACE.md` | Full field-level source trace (22 entries across all five pages) |
| `../../docs/DASHBOARD_GUIDE.md` | Architecture, run instructions, page/source guide and capture commands |
| `../../src/visualisation/dashboard.py` | Main dashboard entrypoint (compatibility: `src/visualisation/app.py`) |

## Traceability rule

The dashboard has no hard-coded business values and no synthetic series. Product
charts load the verified local read-back copies under
`evidence/AC07/readback_copies/<product>/`, verify file SHA-256 against
`outputs/products/product_catalog.json`, compare the actual row count with the
catalog, and validate every row against `contracts/<product>.schema.json` before
charting. Reports are read from `outputs/` and preserved evidence JSON/XML.
Missing or invalid sources render an explicit error panel instead of a chart.
Each page ends with a **Data source & traceability** expander backed by the same
registry as `docs/VISUALISATION_SOURCE_TRACE.md`.

## Five pages

1. **Overview** — SCTP identity, headline KPIs from recorded reports, source
   inventory, exactly four official products, acceptance matrix, last verified
   run status (not live health).
2. **Traffic Analytics** — `traffic_hourly_v1` and `traffic_features_v1` with
   actual-field filters (UTC date, UTC hour range, day type, road, direction),
   hourly profile, monthly trend, distribution, weekday/weekend comparison and
   the chronological 32,128 train / 8,437 test split; no model training/leakage.
3. **Streaming Analytics** — `traffic_window_metrics_v1` labelled **Historical
   Kafka/Flink Event Replay**, at-least-once sink (never exactly-once), last
   verified replay/recovery status, side-topic routing and the concrete
   savepoint → Kafka outage → resume → duplicate-resend recovery case from
   `evidence/AC08/recovery/`.
4. **Data Products** — exactly `traffic_hourly_v1`, `traffic_features_v1`,
   `road_image_manifest_v1`, `traffic_window_metrics_v1`, full contract results,
   schema tables, metadata and samples; KITTI metadata-only disclosure (7,481
   labels, `image_available=false` for all rows, 0 images, image sizes/SHA-256
   unavailable, no fictional image previews); `tlc_daily_zone_v1` listed
   separately as additional analytics.
5. **Quality & Performance** — actual UCI/TLC/weather reconciliation, executable
   rules, quarantine reasons, provenance/lineage, Spark SQL Q1–Q5 outputs (TLC
   kept semantically separate from I-94 traffic), and the measured benchmark
   (CSV median 0.479 s vs Parquet 0.205 s ≈ 2.34× faster and ≈ 3.97× smaller;
   partitioned 0.203 s vs unpartitioned 0.206 s with little measured improvement).

## Run and re-capture

```powershell
# From the project root; binds 127.0.0.1:8501 and runs data preflight first
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1
# Alias kept for compatibility:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\95_start_dashboard.ps1

# With the dashboard running, re-capture a genuine screenshot via headless Chrome/Edge CDP
.\.venv\Scripts\python.exe scripts\92_capture_dashboard.py `
  --url "http://127.0.0.1:8501/" `
  --wait-text "Spark, Kafka and Flink containers are not running" `
  --output evidence/AC09/dashboard.png --viewport-only --width 1600 --height 1250
```

Open <http://127.0.0.1:8501>. The launcher uses the existing `.venv`
(Streamlit 1.41.1, Plotly 5.24.1, pandas 2.2.3, PyArrow 18.1.0); no new packages
were installed and no Spark/Kafka/Flink/HDFS service is started by the dashboard.

## Verification summary

- Data preflight: all required artifacts, contracts and tracing documents present.
- Tests: 85 unit + 52 integration passed (17 dashboard unit tests and 21
  dashboard integration/UI tests included); `compileall` passed.
- Live launch: `http://127.0.0.1:8501/_stcore/health` returned HTTP 200 `ok`;
  all five pages rendered without exceptions under Streamlit AppTest and were
  captured from the running app as readable PNGs.
- Local resource use at verification: Streamlit process ~22–30 MiB working set
  / ~430 MiB private memory; host free RAM ~0.7–1.0 GiB; free disk ~16–17 GiB
  (above the 8 GiB guard). No heavy cluster service was started.
