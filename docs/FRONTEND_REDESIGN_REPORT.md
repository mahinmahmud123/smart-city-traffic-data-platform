# SCTP Intelligence Console — Frontend Redesign Report (v2 HUD corrective pass)

**Project:** Smart City Traffic Data Platform (SCTP)  
**Student ID:** `231091015`  
**Scope:** Presentation-layer corrective redesign of the existing eight-page Streamlit + Plotly dashboard against the midnight-navy / cyan / teal HUD reference.  
**Preserved:** all verified AC01–AC09 results, extension X01–X05 outputs, the four official T07 product contracts and data, schemas, checksums, HDFS paths, transforms, graph outputs, Qdrant index/embeddings, REST API/service code, and all pre-existing evidence including the untouched `evidence/extensions/X04/redesign/` before screenshots.

---

## 1. Final verdict and scope

The corrective redesign is complete and verified on the final code. The console is now a
component-driven HUD workspace: every visible KPI, status card, product card, info card,
table and panel is custom HTML/CSS; Plotly is restyled with one dark theme; a slim
`dashboard.py` composes eight page modules under `src/visualisation/pages/`.

- **Frontend scope only:** `src/visualisation/**`, `scripts/93_capture_redesign_matrix.py`,
  docs and new v2 evidence. No backend, API, contract, artifact, embedding or pipeline
  changes.
- **All 8 pages** captured at 1920×1080 after the final CSS (8/8 primary probes clean).
- **All 8 pages × 3 additional viewports** (1600×900, 1366×768, 1280×720) captured and
  probed clean (24/24).
- **Quality & Performance** additionally captured as a genuine full-height page
  (1920×6485) and eight scrolled 1920×1080 viewport segments.
- **Targeted regression suites:** 24 passed in 55.12 s on the final Python code.
- **Acceptance preserved:** core AC01–AC09 `9/9`, extensions X01–X05 `19/19`.

---

## 2. Shortcomings of the earlier redesign and what was fixed

| Earlier shortcoming | Corrective action |
|---|---|
| Top command bar hidden under Streamlit's fixed header at the top of the page | `.block-container { padding-top: 3.6rem; }` clears `header[data-testid="stHeader"]` at every viewport; every probe now confirms `topbarClear=true`. |
| Pages still relied on native `st.metric` cards restyled with CSS, and native dataframes were visible | Replaced with reusable custom HTML components; native `st.metric` widgets are only emitted in CSS-hidden `sctp_native_*` containers as an AppTest/accessibility compatibility hook. All visible analytical tables are HTML `table_html`; a hidden native dataframe is retained only for the API catalogue test hook. |
| One monolithic `dashboard.py` page body | Split into `components/` (theme, styles, layout, cards, tables, charts) and `pages/` (eight renderers + common loaders); `dashboard.py` is a slim entrypoint preserving `page_title=IDENTITY["title"]` and the single `page_navigation` radio. |
| Long analytical tables forced horizontal scrolling at narrow widths, especially collapsed Data Products sample tables | Global `.sctp-table { min-width: 0 !important; }`, wrapping table headers/cells, and tighter ≤1380 px table typography; 0 overflowing tables across every measured page/viewport/state. |
| Typography/colour drifted toward higher-saturation gradients rather than the reference HUD | Restrained midnight-navy canvas, cyan/teal accent rails, low-contrast blue borders, mono numeric/identifier type, consistent corner-ticked panels. |
| Stale "live" semantics risked overstating Spark/Kafka/Flink or a fresh pipeline run | Topbar shows four distinct chips — session render clock, recorded verified snapshot, live `/health` probe, acceptance governance — and always labels Spark/Kafka/Flink as not live; Streaming carries a `NOT LIVE · HISTORICAL EVIDENCE` replay banner. |
| Discovery page leaked raw `dict` representations from `evaluation_report.json` (`index_status`, `coverage`) | `index_status` summarized to `available`/`unavailable`; `coverage` formatted as `100% · 58/58 docs · 658 chunks`; lazy Qdrant-open semantics explained. |
| Data Products long product `Grain` strings were clipped mid-phrase | Product card and Overview catalogue grain truncation raised so full grain descriptors remain readable inside wrapped fact rows. |
| Bulk/metric/scattergl Plotly charts failed or mis-rendered when smoothing/spline options were passed to `scattergl` | Removed unsupported `smoothing` / `shape="spline"` from scattergl line traces; consistent plain line width and shared dark layout. |
| Panels/badges in right-hand slots could render as escaped literal HTML | `panel_html` / `render_panel` pass `RawHTML` through directly; plain strings remain escaped via `esc()`. |
| Responsive breakpoints left 5-column KPI rows, product cards and topbar cramped between 1380–1500 px | Breakpoints at 1500, 1380 and 1020 px adjust KPI column counts, product grid (4→2), topbar stack and padding/font scale. |

---

## 3. Architecture and new custom components

| Module | Responsibility |
|---|---|
| `src/visualisation/dashboard.py` | Slim entrypoint: `page_title=IDENTITY["title"]`, `layout="wide"`, `inject_css()`, `PAGES`, `_PAGE_RENDERERS`, `load_page()` with `DashboardDataError` handling, sidebar brand, single radio, `?page=` default, read-only caption. |
| `components/theme.py` | Single token source: surfaces, borders, text, cyan/teal/blue/amber/violet/red/green, fonts, chart palette, nav groups, `css_variables()`. |
| `components/styles.py` | Complete HUD stylesheet (`CONSOLE_CSS`): shell, topbar, sidebar nav, KPI/status/product/info cards, callouts, table system, Plotly panels, expanders, responsive breakpoints. |
| `components/layout.py` | Sidebar brand, topbar with four truthful HUD chips, section headers, source captions, callouts, replay banner, architecture strip, traceability expander, footer. |
| `components/cards.py` | `kpi_card_html` / `render_kpi_grid`, hidden native metric bridge, `status_card_html` / `render_status_grid`, `product_card_html` / `render_product_grid`, `info_card_html` / `render_info_grid`, `donut_html` / `render_donut_panel`, `mini_stats_html`, `node_stats_html`, `timeline_html`, `lineage_panel_html`, `factor_list_html`, `sparkline_svg`, `icon_svg`. |
| `components/tables.py` | `RawHTML`/`raw`, `esc`, `badge`, `score_bar`, numeric formatters, `table_html`, `panel_html`, `render_panel`, `render_table_panel`, `render_table`. |
| `components/charts.py` | `apply_chart_style` + `render_chart`: unified Plotly dark surfaces/grid/hover, weekend shading helper, modebar config (zoom/pan/autoscale/2× PNG), source captions, inline chart header. |
| `pages/common.py` | Cached artifact loaders, product datasets, `short()` helper (`esc`-safe formatting). |
| `pages/{overview,traffic,streaming,products,quality,graph,discovery,api_explorer}.py` | One renderer per page with preserved content/values. |
| `pages/__init__.py` | Exports all eight page renderers. |

Every visible widget class is authored in `styles.py`; pages compose reusable functions
instead of ad-hoc markup. Custom SVG icons and sparklines are inline, dependency-free.

---

## 4. Analytical table redesign

- **Custom HTML only:** `table_html()` emits `<div class="sctp-table-wrap"><table class="sctp-table …">`.
  No visible `st.dataframe` / native Streamlit table exists anywhere in the console.
- **Escaping contract:** plain cell text is escaped with `esc()`; only explicit
  `RawHTML` cells (badges, meters, mono spans) bypass escaping, preventing markup leakage.
- **Visual language:** sticky navy header with uppercase cyan mono labels, zebra rows,
  hover highlight, emphasized first column, right-aligned monospaced numeric columns,
  compact variant, status row classes (`sctp-row-ok/warn/danger`), inline badges and
  score bars, empty-state row.
- **Responsiveness:** `.sctp-table { min-width: 0 !important; }` plus
  `white-space: normal; overflow-wrap: anywhere` on headers and long values; at
  ≤1380 px font-size and cell padding step down with compact gaps. Every table wraps to
  its panel at 1920, 1600, 1366 and 1280 widths — including tables inside closed
  expanders, which the probe still measures in layout.
- **Result:** `tablesOverflowing=[]` on all 8 primary captures, all 24 responsive captures
  and the full Quality & Performance probe.

---

## 5. Plotly redesign

- One shared `apply_chart_style()`: transparent paper/plot backgrounds, token colour
  cycle, subtle blue-grey grids, compact margins, consistent font sizes, horizontal
  legend, dark hover labels with cyan border, uniform axis-title styling.
- One shared `render_chart()` panel: custom kicker/title/subtitle header, optional mono
  `SOURCE · …` caption, chart body; no Plotly-native titles.
- Config: `responsive: true`, `displaylogo: false`, reduced modebar (zoom, pan,
  autoscale, 2× PNG), scroll zoom enabled on the graph view.
- Chart inventory (measured by probe): Overview 1, Traffic 7, Streaming 3, Data Products 0,
  Quality & Performance 11, Mobility Graph 7, Semantic Discovery 1, API Explorer 0.
- Plotly 5.24 compatibility: `scattergl` traces carry plain `line=dict(width=…)` without
  unsupported `smoothing`/`shape="spline"`.

---

## 6. Page-by-page outcome (all eight pages)

### 1. Overview
Topbar, five HUD KPI cards (`40,565` UCI accepted; `2,926,120` TLC distinct; `52,560`
weather; `13,000` streaming; `101,611` published product rows), snapshot callout, I-94
hourly rhythm chart + published-product row-mix SVG donut, source inventory table,
official product catalogue cards (full grain text), acceptance matrices, ingestion/source
coverage, lineage/traceability expander.

### 2. Traffic Analytics
Scope callout, real contract-field filter toolbar (UTC date range, UTC hour range, day
type, road, direction), five KPI cards, hourly profile, weekday/weekend box and bar
comparisons, daily trend, distribution, chronological split (`32,128` train / `8,437` test,
no model training) note, top-hours table. `?page=Traffic Analytics` default works.

### 3. Streaming Analytics
`HISTORICAL KAFKA / FLINK EVENT REPLAY` banner and not-live callout, nine KPI cards,
event-time and window Plotly charts, side-topic routing table, savepoint/outage/resume
recovery expander with recorded evidence excerpts, delivery-boundary tables.

### 4. Data Products
Catalogue boundary callout, four official T07 product cards (`traffic_hourly_v1`,
`traffic_features_v1`, `road_image_manifest_v1`, `traffic_window_metrics_v1`) with full
grain descriptors, verified read-back summary table, four per-product detail expanders
(metadata, contract schema, verification result, real sample rows), separated additional
analytical dataset card (`tlc_daily_zone_v1`), KITTI metadata-only disclosure.

### 5. Quality & Performance
Quality snapshot callout, source reconciliation status cards, quarantine reason and
record-outcome charts, executable rules table, lineage panels, provenance register,
Spark SQL Q1–Q5 summaries/charts, benchmark KPI cards (CSV median `0.479 s`, Parquet
`0.205 s`, `2.34×` speed-up, `3.97×` smaller, partitioned `0.203 s` vs unpartitioned
`0.206 s` with honest little-speedup wording), benchmark charts and notes. Verified as a
genuine full-page capture (6485 px height incl. 24 px margin; natural scroll height 6461).

### 6. Mobility Graph Analytics (X01)
Not-a-road-network callout, five KPI cards (`262` zones, `26,029` edges, `2,773,811` trips,
`4` communities, modularity `0.2082`), interactive force-layout graph (community focus +
top-edges slider, deterministic seed 42, visual-only coordinates), node inspector, top
origins/destinations/edges tables, PageRank-vs-betweenness scatter, community/degree
charts, methodology expander; 7 Plotly charts total.

### 7. Semantic Data Discovery (X02)
Manifest KPI cards (`58` docs, `658` chunks, `BGE-small-en-v1.5`, `384 dims`, local
persistent Qdrant), index manifest snapshot panel with formatted `available` status and
`100% · 58/58 docs · 658 chunks` coverage, category coverage bars, live API status cards,
semantic search form, ranked result cards with expandable passages, recorded
semantic-vs-BM25 evaluation chart/table, honest weaknesses callout, metadata filter and
index coverage cards.

### 8. API Explorer (X03)
Live `/health` status cards, endpoint catalogue generated from live `/openapi.json`
(static fallback offline), product / graph / benchmark / quality endpoint panels, example
requests, raw JSON expanders, lazy Qdrant-open explanation. Offline state renders
`REST API offline` callout with `scripts\104_start_api.ps1` and suppresses stale live
metrics.

---

## 7. Responsive verification

CDP layout probes run on every page at every viewport record:
`topbarClear`, `topbarRect`, `docOverflowX`, `mainOverflowX`, `clippedCards`,
`offscreenElements`, `tablesOverflowing`, `plotCount`, `mainScrollH`.

| Viewport | Pages | Result |
|---|---|---|
| 1920×1080 | 8/8 primary | `topbarClear=true`, `docOverflowX=0`, `mainOverflowX=0`, `clippedCards=0`, `offscreenElements=0`, `tablesOverflowing=[]` |
| 1600×900 | 8/8 responsive | same clean result; topbar 1216×195.4 px |
| 1366×768 | 8/8 responsive | same clean result; topbar 993.2×181.6 px |
| 1280×720 | 8/8 responsive | same clean result; topbar 907.2×193.9 px |

Breakpoint behavior: >1500 px natural KPI columns (up to 5) and 4-up product cards;
≤1500 px 5-col KPI → 3 cols and tighter padding; ≤1380 px topbar single column with 4-chip
HUD row, 4-col KPI → 2 cols, 6-col → 3 cols, product grid → 2 cols, compact tables;
≤1020 px all KPI/status/architecture grids 2-up and info grids single column; ≤760 px
single-column stacks. Probe records: `redesign_v2/probes/primary_1920x1080.json`,
`redesign_v2/responsive/probes_1600x900.json`, `probes_1366x768.json`,
`probes_1280x720.json`, `probes_all.json`.

---

## 8. Before/after screenshots and evidence inventory

- **Before (untouched, original first-pass redesign):**
  `evidence/extensions/X04/redesign/` — 28 files, last modified 2026-12-19 09:36:50,
  including the eight 1920×1080 captures plus offline captures, old verification records
  and test logs. Never overwritten in this pass.
- **After (v2, final CSS):** `evidence/extensions/X04/redesign_v2/` — 47 files,
  27,075,279 bytes total, all captured 2026-12-20 after the final CSS/Python changes.

Primary 1920×1080 screenshots:

| File | Dimensions | Bytes |
|---|---|---|
| `overview.png` | 1920×1080 | 714,300 |
| `traffic_analytics.png` | 1920×1080 | 668,647 |
| `streaming_analytics.png` | 1920×1080 | 939,009 |
| `data_products.png` | 1920×1080 | 768,468 |
| `quality_performance.png` | 1920×1080 | 619,702 |
| `mobility_graph_analytics.png` | 1920×1080 | 793,018 |
| `semantic_data_discovery.png` | 1920×1080 | 700,377 |
| `api_explorer.png` | 1920×1080 | 794,939 |

Quality & Performance long-page evidence: `quality_performance_full.png` (1920×6485,
2,730,323 B) plus `quality_performance_scroll_1.png` … `quality_performance_scroll_8.png`
(1920×1080 each, scrollTop `[0, 800, 1600, 2400, 3200, 4000, 4800, 5381]`) and
`quality_performance_full.json` (`natural_scroll_height: 6461`, `full_height: 6485`,
`restored_scroll_height: 6461`, top probe clean with `plotCount: 11`).

Responsive screenshots: `redesign_v2/responsive/<slug>_<viewport>.png` for all eight slugs
at 1600×900, 1366×768, 1280×720 (24 PNGs) with the probe JSONs listed above.

Capture harness: `scripts/93_capture_redesign_matrix.py` — dependency-free headless
Chrome CDP capture with a single reused Chrome per run group, `wait_stable`, real
`/healthz`/render waits, per-page layout probes, full-height page growth for the long
Quality capture, and clean temp-profile teardown (no leftover headless Chrome processes).

---

## 9. Actual resource and memory usage

Measured live on 2026-12-20 at ~11:18 UTC (Windows, 8 GB machine) while the app and API
were running; no extra browser/capture processes were left running (leftover headless
Chrome check empty).

| Item | Reading |
|---|---|
| Total physical RAM (`Win32_OperatingSystem.TotalVisibleMemorySize`) | 8,109 MB (~7.92 GiB) |
| Free physical RAM | 2,201 MB (~2.15 GiB) |
| Used physical RAM | 5,908 MB (72.9 %) |
| Streamlit server process (PID 18152, port 8501) | 163.7 MB working set / 518.7 MB private |
| Streamlit launcher (PID 7792) | 4.0 MB working set |
| REST API process (PID 22940, port 8000) | 43.9 MB working set / 535.5 MB private |
| API launcher (PID 6100) | 3.7 MB working set |
| User Chrome processes (pre-existing, 10) | 585.7 MB working set total |
| User Edge processes (pre-existing, 10) | 644.8 MB working set total |
| System drive free space | 20.14 GB |

Safety: existing Streamlit/API services were reused; no duplicate services, no Spark /
Kafka / Flink cluster, no embedding/Qdrant rebuild, no heavy pipeline tests, and no
unrelated apps were killed. Only the project's previously running Streamlit process was
restarted to load the final page code (`src/visualisation/pages/{overview,products}.py`
grain-display edit); the API process was never stopped.

---

## 10. Regression and verification results

| Check | Result |
|---|---|
| `pytest tests/integration/test_dashboard_ui.py tests/integration/test_extensions_dashboard.py tests/integration/test_dashboard_artifacts.py -q` | **24 passed in 55.12 s** (9 core dashboard UI + 3 extension dashboard + 12 dashboard artifacts) on final Python code |
| `py_compile` on edited modules (`overview.py`, `products.py`, `styles.py`, `93_capture_redesign_matrix.py`, plus components) | exit 0 |
| Primary CDP probe matrix (8 pages × 1920×1080) | 8/8 clean, PNG dimensions match metadata |
| Responsive CDP probe matrix (8 pages × 1600×900, 1366×768, 1280×720) | 24/24 clean, PNG dimensions match metadata |
| Quality & Performance full-page + scrolled capture | 6485 px PNG + 8 scrolled segments; top probe clean; natural/restored scroll height 6461 |
| Live endpoints at verification time | Streamlit `/healthz` = `ok`; API `/health` status `ok`, `read_only=true`, `official_products=4`, `graph_available=true`, `discovery_manifest_present=true`, `discovery_open=true` |

Earlier full-suite evidence from the first redesign pass (85 core unit + 52 core
integration + 10 extension unit + 12 UI, and `test_extension_api.py` 9/9) remains stored
under `evidence/extensions/X04/redesign/` and was not invalidated by presentation-layer
changes. The extension API suite was deliberately not re-run while the live API owns the
single persistent Qdrant index (second-process open is prohibited); `src/api/` was not
modified.

---

## 11. Core and extension acceptance preservation and truthfulness

- **Core AC01–AC09:** unchanged, **9/9 verified**; no artifact, contract, checksum, schema
  or evidence under `evidence/AC01`–`AC09` was modified. `docs/VISUALISATION_SOURCE_TRACE.md`
  was not modified.
- **Extensions X01–X05:** **19/19** acceptance preserved; X01 graph metrics/algorithm
  outputs, X02 Qdrant collection/model/evaluation, X03 REST API contract, X04 evidence,
  X05 published products remain untouched.
- **Four official T07 products:** unchanged contracts/data, `4/4` contract validation
  passed; `tlc_daily_zone_v1` remains a separate additional analytical dataset; KITTI
  remains metadata-only with `image_available=false` and no previews.
- **Truthful UI semantics:** Spark/Kafka/Flink never shown live; snapshot timestamps
  labelled recorded pipeline runs; API chip reflects a real `/health` probe; offline
  callouts give the start command; lazy Qdrant-open semantics explained; weak semantic
  retrieval results shown honestly.

---

## 12. Remaining limitations

- The console is a read-only local presentation layer over recorded artifacts; it does not
  monitor live Spark, Kafka, Flink or HDFS, and no live job status is inferred.
- Live Qdrant index can be opened by only one owner process; the dashboard uses the REST
  API and never opens Qdrant itself, so the directly-opening API integration test module
  was not re-run during this pass while the API service was running.
- Mobile/small-screen layouts below 1020 px are covered by CSS breakpoints but were not
  screenshot-verified (the required matrix covers 1920×1080 → 1280×720).
- Force-layout graph coordinates are a visual-only spring embedding (seed 42), not
  geography; TLC zone lookup names/coordinates are not invented.
- Retrieval evaluation remains a small manually labelled project-document corpus with
  modest absolute recall (semantic Recall@5 0.5602 vs BM25 0.5972).
- Viewport screenshots show content above the fold; long-page content was verified via
  the full-height Quality capture, scrolled segments, and programmatic probes on all pages.
