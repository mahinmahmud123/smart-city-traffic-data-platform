# Dashboard Guide — Smart City Traffic Data Platform (SCTP)

Status: **T09 / AC09 completed and verified (9/9 acceptance criteria)**; advanced
extensions X01–X05 add **three pages** (Mobility Graph Analytics, Semantic Data
Discovery, API Explorer) for **eight pages total**. The original five core pages
and the AC09 evidence are unchanged. The dashboard was launched locally on
2026-12-17 at `http://127.0.0.1:8501`, tested, and captured with real screenshots
under `evidence/AC09/`; the extension pages were captured under
`evidence/extensions/X04/` in the extension verification pass.

**Frontend redesign v2 (2026-12-20, current):** the presentation layer was rebuilt as
the component-driven midnight-navy/cyan/teal **SCTP Intelligence Console**. All verified
results, page order, API contracts and data semantics are unchanged. Current real
screenshots of all eight pages, the 6485 px Quality & Performance page and 24 responsive
captures are under `evidence/extensions/X04/redesign_v2/`; the earlier
`evidence/extensions/X04/redesign/` captures are preserved untouched as the before set,
and the original `evidence/AC09/` and `evidence/extensions/X04/*.png` screenshots remain
byte-for-byte intact. See `docs/UI_DESIGN_SYSTEM.md` and
`docs/FRONTEND_REDESIGN_REPORT.md`.

## Official dashboard identity

| Identity element | Value |
|---|---|
| Page title | `Smart City Traffic Data Platform` |
| Brand / short name | `SCTP` |
| Subtitle | `Distributed Traffic Analytics and Streaming Platform` |
| Student ID | `231091015` |

The page title, sidebar brand and hero header are rendered from shared constants
in `src/visualisation/components/layout.py`; no generic project name is used.

## Intelligence Console redesign (v2 HUD corrective pass, 2026-12-20)

The final presentation layer is the component-driven midnight-navy / cyan / teal HUD
console under `src/visualisation/components/` and `src/visualisation/pages/` with
`dashboard.py` as a slim entrypoint. Every visible KPI, status/product/info card,
panel and analytical table is custom HTML/CSS; Plotly charts share one dark theme.
The top command bar carries four truthful chips (session render clock, recorded
verified snapshot, live REST `/health` probe, acceptance governance) and never claims
Spark/Kafka/Flink are live. Native `st.metric` widgets and one native dataframe remain
only inside CSS-hidden keyed containers for AppTest compatibility.

Current evidence is under `evidence/extensions/X04/redesign_v2/`: eight 1920×1080
captures, Quality & Performance full-page (`6485 px`) plus eight scrolled segments,
24 responsive captures at 1600×900, 1366×768 and 1280×720 with clean CDP layout probes,
and targeted regression **24 passed** (9 dashboard UI + 3 extension dashboard + 12
dashboard artifacts). The previous `evidence/extensions/X04/redesign/` captures remain
untouched as the before set. See `docs/UI_DESIGN_SYSTEM.md` and
`docs/FRONTEND_REDESIGN_REPORT.md`.

### Earlier Intelligence Console redesign (2026-12-18)

- **Theme:** dark navy surfaces, cyan/teal accents, monospaced metric/identifier
  typography and central CSS variables from `components/theme.py`.
- **Sidebar:** single radio widget with eight unchanged page options, visually
  grouped into **PLATFORM** (5 core pages), **INTELLIGENCE** (graph + semantic)
  and **DEVELOPER** (API Explorer), with cyan/teal active highlight.
- **Command bar:** separates the dashboard session refresh clock, the recorded
  verified data snapshot timestamp and the live REST API `/health` probe; Spark,
  Kafka and Flink are explicitly marked not monitored / not live.
- **KPI cards:** native `st.metric` values retained for testability, styled as
  premium dark cards with top accent line and help captions.
- **Charts:** unified Plotly dark theme, scroll zoom, hover labels, interactive
  legends and 2× PNG export; source captions remain above every figure.
- **Truthfulness:** Streaming carries a `HISTORICAL KAFKA / FLINK EVENT REPLAY`
  banner with a `NOT LIVE` tag; API-dependent pages retain explicit offline
  callouts with the API start command.

Full token and component rules are in `docs/UI_DESIGN_SYSTEM.md`.

## Architecture

| Path | Responsibility |
|---|---|
| `src/visualisation/dashboard.py` | Main Streamlit app: page router and eight page functions (five core + three extension), cached artifact loaders, error panels, per-page trace expander |
| `src/visualisation/data/api_client.py` | Read-only HTTP client for the X03 REST API (`SCTP_API_URL`, default `http://127.0.0.1:8000`); used only by extension pages |
| `src/api/{main,models}.py` | Independent FastAPI read-only REST service (X03), started separately with `scripts/104_start_api.ps1` |
| `src/visualisation/app.py` | Compatibility wrapper that runs `dashboard.py` via `runpy` |
| `src/visualisation/components/layout.py` | Official identity, global design-system CSS, sidebar brand, hero header, compact refresh/verified/live command bar, callouts, replay banner, architecture strip, product/search cards, error panel, source panel, footer, KPI row |
| `src/visualisation/components/theme.py` | Central color/typography tokens, chart palette, sidebar navigation groups and CSS variables |
| `src/visualisation/components/charts.py` | Shared dark Plotly styling, interactive chart config and per-figure source captions |
| `src/visualisation/data/repository.py` | Artifact paths, preflight, JSON/CSV lookup, verified product loading (SHA-256 + row count + schema + full-row contract validation) |
| `src/visualisation/data/transforms.py` | Pure chart-data preparation helpers with explicit missing-column errors |
| `src/visualisation/data/source_trace.py` | Single source of truth for per-page traceability; generates `docs/VISUALISATION_SOURCE_TRACE.md` |
| `src/visualisation/data/preflight_cli.py` | `python -m src.visualisation.data.preflight_cli --preflight` data availability check |
| `scripts/90_run_dashboard.ps1` | New launcher: data preflight, then Streamlit bound to `127.0.0.1`, configurable `-Port`, `-PreflightOnly` |
| `scripts/95_start_dashboard.ps1` | Compatibility alias that forwards to `90_run_dashboard.ps1` |
| `scripts/92_capture_dashboard.py` | Real screenshot capture through a local headless Chrome/Edge via the Chrome DevTools Protocol |
| `.streamlit/config.toml` | Local dark theme aligned to design tokens, telemetry disabled, headless server defaults |

The five core pages require no packages beyond the original project `.venv`:
Streamlit 1.41.1, Plotly 5.24.1, pandas 2.2.3, PyArrow 18.1.0, Pillow 11.3.0,
tornado (installed with Streamlit) and pytest 8.3.4. Extension work additionally
installed the packages pinned in `requirements-extensions.txt` into the same
`.venv`: NetworkX 3.7, SciPy 1.18.1, FastAPI 0.168.1, Pydantic 2.14.4, Uvicorn
0.58.0, HTTPX 0.29.0, qdrant-client 1.20.1, FastEmbed 0.10.0 and ONNX Runtime
1.32.0 (no PyTorch, no LLM SDK). Extension page 6 reads the graph artifacts
directly; pages 7–8 call the separately started local REST API.

## Running locally

The dashboard runs on the host (not in Docker), needs no running Spark, Kafka,
Flink or HDFS service, and only reads local artifacts. From the project root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1
# Compatibility alias:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\95_start_dashboard.ps1
```

Open <http://127.0.0.1:8501>. The launcher first runs the data preflight and
aborts with a non-zero exit if any required source is missing. It binds only to
`127.0.0.1` (override the port with `-Port 8502`; run only the data check with
`-PreflightOnly`). Direct invocation is equivalent:

```powershell
.\.venv\Scripts\python.exe -m streamlit run src/visualisation/dashboard.py `
  --server.address=127.0.0.1 --server.port=8501 `
  --server.headless=true --browser.gatherUsageStats=false
```

Stream health check while running: `http://127.0.0.1:8501/_stcore/health`
returns `200 ok`. Pages can also be opened directly with the query parameter
`?page=<Page Name>` (for example `?page=Streaming%20Analytics`).

For extension pages 7–8, start the read-only REST API first (separate process,
`127.0.0.1:8000`); page 6 needs no API:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1
```

If the API is stopped, pages 7–8 render an explicit **REST API offline** message
with the start command; they never display stale live-status claims. Stop the API
before rebuilding the discovery index (`scripts\102_build_discovery_index.ps1`),
because local persistent Qdrant allows one owner process.

## Eight pages (five core + three extension)

1. **Overview** — SCTP identity, executive acceptance/status callout, four-card
   architecture strip (HDFS, Spark, Kafka/PyFlink, governed products), headline
   KPIs from recorded reports, source inventory, exactly four official products,
   acceptance matrix and last verified run status. It explicitly states that
   Spark, Kafka and Flink containers are not running, so recorded evidence is not
   misrepresented as live status.
2. **Traffic Analytics** — interactive temporal/filter workspace over
   `traffic_hourly_v1` and `traffic_features_v1` on actual contract fields (UTC
   date, UTC hour range, day type, road, direction), hourly profile, monthly
   trend, distribution charts, weekday vs weekend comparison and chronological
   feature split (32,128 train / 8,437 test) with explicit "No model training"
   and "Chronological split note" captions. TLC trips remain semantically
   separate from I-94 traffic.
3. **Streaming Analytics** — **HISTORICAL KAFKA / FLINK EVENT REPLAY** console
   with a prominent `NOT LIVE · HISTORICAL EVIDENCE` banner. Shows
   `traffic_window_metrics_v1` and states **at-least-once**
   (`at_least_once_kafka_sink`), never exactly-once, plus the last verified
   recorded replay/recovery results rather than LIVE/RUNNING. Includes delivery
   accounting, side-topic routing and the concrete savepoint → Kafka outage →
   resume → duplicate-resend recovery case from `evidence/AC08/recovery/`.
4. **Data Products** — exactly four official T07 product cards and tables:
   `traffic_hourly_v1`, `traffic_features_v1`, `road_image_manifest_v1`,
   `traffic_window_metrics_v1`. Shows verification status, contract validation
   results, schema, metadata, Parquet samples and product details. KITTI is
   disclosed as metadata-only (7,481 labels, `image_available=false` for every
   row, 0 images, image size and SHA-256 unavailable, no fictional previews).
   `zone_mobility_graph_v1` appears only as a separated optional extension card
   labelled not an official T07 product, and `tlc_daily_zone_v1` remains in a
   separate "additional analytical dataset" section.
5. **Quality & Performance** — actual UCI/TLC/weather reconciliation, recorded
   quality-gate callout, executable quality rules, quarantine reasons,
   provenance and lineage tables, Spark SQL Q1–Q5 outputs (with TLC semantics
   separated from I-94 traffic) and the measured benchmark: CSV median 0.479 s
   vs Parquet median 0.205 s (≈2.34× faster), input size ratio ≈3.97× smaller,
   partitioned 0.203 s vs unpartitioned 0.206 s with little measured speed
   improvement.
6. **Mobility Graph Analytics** (X01) — recorded NYC TLC zone origin–destination
   graph: 262 zones, 26,029 directed edges, 2,773,811 represented trips, weighted
   degree, PageRank, weighted betweenness (distance `1/log1p(trip_count)`), 4
   Louvain communities (modularity 0.2082), top origins/destinations/edges and
   PageRank-vs-betweenness scatter. Adds an interactive force-layout graph built
   from real graph outputs with community focus and edge-count controls; layout
   coordinates are explicitly **visual-only**, never geographic. Explicitly
   labelled OD taxi mobility, **not a physical road network**, with genuine zone
   IDs only (no invented names or coordinates).
7. **Semantic Data Discovery** (X02) — index manifest KPIs (58 documents, 658
   chunks, 384-d `BAAI/bge-small-en-v1.5`, local persistent Qdrant), natural-language
   search form through `GET /api/v1/discovery/search` with category/product
   filters, ranked result cards with expandable source passages and an optional
   table, recorded 36-query evaluation chart plus explicit semantic/BM25 misses
   and latency caveats. No LLM answer synthesis. Shows a clear offline callout
   when the API is stopped. Health semantics are explained correctly:
   `discovery_open=false` is the API's lazy-Qdrant-open flag before the first
   search, not an availability failure; the dashboard never opens Qdrant itself.
8. **API Explorer** (X03) — developer portal displaying live REST API health,
   an endpoint catalogue generated from the real FastAPI `GET /openapi.json`
   schema when online (with static fallback offline), product list/counts, graph
   metrics, benchmark and quality summaries, raw responses and Swagger/OpenAPI
   links. Shows a clear offline callout with the start command when the API is
   stopped.

Every page ends with a **Data source & traceability** expander fed by
`src/visualisation/data/source_trace.py`, matching
`docs/VISUALISATION_SOURCE_TRACE.md`. Individual Plotly figures carry a source
caption naming the artifact and producing job.

## Data validation and failure behavior

Product-backed charts never read unverified files. Before charting,
`repository.load_product_dataset()`:

1. locates the verified local read-back copy under
   `evidence/AC07/readback_copies/<product>/`;
2. verifies every file's SHA-256 against `outputs/products/product_catalog.json`;
3. checks the observed Parquet row count equals the catalog `record_count`;
4. checks the Parquet schema matches `contracts/<product>.schema.json`;
5. runs full-row `validate_rows()` against the contract.

A missing file, column, schema mismatch, hash mismatch or invalid source raises
`DashboardDataError`; the page renders an explicit error panel naming the
problem and the script that produces the artifact instead of a chart or metric.
No business metric or time series is hard-coded or synthetic.

## Tests and traceability

Dashboard tests:

- `tests/unit/test_dashboard_data.py` — artifact reader errors, transforms,
  missing columns, source trace coverage and required disclosures.
- `tests/integration/test_dashboard_artifacts.py` — preflight, catalog exact
  four products plus additional dataset, full product load/validation, schema
  columns, trace document equality, lineage, quality reconciliation, replay
  label, at-least-once wording, recovery evidence, KITTI disclosure, train/test
  split, exact benchmark and SQL values.
- `tests/integration/test_dashboard_ui.py` — Streamlit AppTest rendering of all
  eight pages without exceptions, identity strings, Overview/Traffic/Streaming/
  Products/Quality content, launcher preflight.
- `tests/integration/test_extensions_dashboard.py` — AppTest rendering of the
  three extension pages: real graph values/limitations on page 6, discovery
  manifest/evaluation values and offline callout on page 7, API offline state and
  OpenAPI/health behaviour on page 8.

Latest recorded verification: core suite **85 unit + 52 integration tests passed**
(including 17 dashboard unit and 21 dashboard integration/UI tests); extension
suite: **10 unit tests (4 graph + 6 discovery) and 12 integration tests (9 API +
3 dashboard-extension) passed**, recorded as JUnit XML under
`evidence/extensions/tests/` (see `docs/EXTENSION_EVALUATION_REPORT.md`);
`compileall` passed and core acceptance remains 9/9 verified.

**Intelligence Console redesign verification (2026-12-19 UTC):** final code
re-passed **85 core unit + 52 core integration tests**, **10 extension unit
tests**, and the **12 targeted dashboard UI tests** (9 core + 3 extension);
logs/JUnit XML are under `evidence/extensions/X04/redesign/`. Headless Chrome
CDP verification passed for all eight pages at `1920×1080`, `1600×900`,
`1366×768` and `1280×720` (`browser_verification.json`: `all_ok=true`).
Interaction checks passed for filters, graph controls, live semantic search,
live OpenAPI catalogue, source trace, and simulated offline
(`interaction_verification.json`). Real API stop/restart was captured as
`api_explorer_offline.png` and `semantic_data_discovery_offline.png`; after
restart, `discovery_open` moved from `false` to `true` after one live search
(`api_lazy_open_probe.json`). See `docs/FRONTEND_REDESIGN_REPORT.md` for full
results and limitations.

Traceability documents:

- `docs/VISUALISATION_SOURCE_TRACE.md` — every visualisation's page, source
  product/report, file/HDFS path, fields, transformations, units, filters and
  limitations (26 entries across all eight pages); regenerate with
  `.\.venv\Scripts\python.exe -m src.visualisation.data.source_trace --markdown`
  (the CLI prints Markdown to stdout).
- `evidence/AC09/visualisation_sources.md` — concise figure-to-artifact map and
  recovery-case links.
- `evidence/AC09/dashboard_test_report.json` — machine-readable verification
  checks (startup, health endpoint, tests, contracts, screenshots, resources).
- `evidence/AC09/README.md` — evidence index and re-run/re-capture commands.

## Capturing evidence

With the dashboard running:

```powershell
.\.venv\Scripts\python.exe scripts\92_capture_dashboard.py `
  --url "http://127.0.0.1:8501/" `
  --wait-text "Spark, Kafka and Flink containers are not running" `
  --output evidence/AC09/dashboard.png --width 1600 --height 1250 --viewport-only

.\.venv\Scripts\python.exe scripts\92_capture_dashboard.py `
  --url "http://127.0.0.1:8501/?page=Streaming%20Analytics" `
  --wait-text "Historical Kafka/Flink Event Replay" `
  --output evidence/AC09/page_streaming_analytics.png --width 1600 --height 1250 --viewport-only
```

The capture script waits for visible page text (so Streamlit has actually
rendered), settles briefly for Plotly, then captures real PNG bytes through the
local browser's DevTools protocol. The five verified core screenshots are
`evidence/AC09/dashboard.png` (Overview) and the four
`evidence/AC09/page_*.png` files. The three extension pages are captured the same
way into `evidence/extensions/X04/` (for example
`?page=Mobility%20Graph%20Analytics`, `?page=Semantic%20Data%20Discovery`,
`?page=API%20Explorer`), with the recorded command log alongside.

Redesigned **SCTP Intelligence Console** captures (2026-12-19 UTC) for all eight
pages are stored under `evidence/extensions/X04/redesign/` (`overview.png`,
`traffic_analytics.png`, `streaming_analytics.png`, `data_products.png`,
`quality_performance.png`, `mobility_graph_analytics.png`,
`semantic_data_discovery.png`, `api_explorer.png`). These are real 1920×1080
viewport captures taken with headless Chrome DevTools (sidebar expanded,
expanders closed) after each page rendered its expected content. Offline-state
captures (`api_explorer_offline.png`, `semantic_data_discovery_offline.png`)
were taken with the API actually stopped using
`scripts/92_capture_dashboard.py` at 1920×1080 viewport. Capture metadata,
viewport/interaction checks, tests and the lazy-open probe are recorded in
`evidence/extensions/X04/redesign/`. Original screenshots are not overwritten.

## Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| Launcher stops before Streamlit | data preflight failed | read the printed missing artifact/contract and run the producing script |
| "Dashboard data unavailable" error panel | missing/invalid artifact, hash/row/schema/contract mismatch | run the named stage or repair the source artifact; do not bypass validation |
| Port 8501 in use | another Streamlit instance | stop it or launch with `-Port 8502` |
| Blank page on first load | Streamlit compiling/validating product data (first page load takes a few seconds) | wait and refresh; validation is cached per process |
| Execution policy blocks script | PowerShell policy | invoke with `powershell -NoProfile -ExecutionPolicy Bypass -File ...` |
| Browser capture timeout | dashboard not running or wait text mismatch | confirm `http://127.0.0.1:8501/_stcore/health` returns `ok` and the page renders |
| Extension pages 7–8 show "REST API offline" | FastAPI service not running or unreachable | start it with `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1` and reload; pages 1–6 work without it |
| Discovery search returns clear unavailable/503 error | local Qdrant DB locked by another process or index missing | stop the other owner process, or rebuild with `scripts\102_build_discovery_index.ps1`; the API never fabricates results |
| Graph page reports missing outputs | extension graph artifacts absent | run `scripts\101_build_mobility_graph.ps1` (requires HDFS) or restore `outputs/extensions/graph/` |
