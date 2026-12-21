# SCTP Intelligence Console — UI Design System (v2 HUD edition)

**Project:** Smart City Traffic Data Platform (SCTP) · Student ID `231091015`  
**Scope:** Presentation layer of the eight-page Streamlit/Plotly dashboard. The corrective
redesign changes no product contract, schema, pipeline artifact, graph algorithm, vector
index, embedding, or REST API contract.

---

## 1. Design direction

The console is a **midnight-navy / cyan / teal observability surface** for verified
city-traffic data products and advanced analytics. It is built from a small set of
reusable custom HTML/CSS components driven by one token file:

- **Restrained surfaces:** deep navy gradient canvas, low-contrast blue borders, compact
  top command bar, thin cyan/teal accent rails, and generous spacing for data.
- **Truthful status semantics:** the session render clock, recorded data snapshot, live
  `/health` REST probe and acceptance-governance counts are four distinct HUD chips.
  Spark / Kafka / Flink are never presented as live services.
- **Data-first typography:** UI text uses Inter / Segoe UI fallbacks; identifiers, values,
  code and table headers use JetBrains Mono / Cascadia Code / Consolas fallbacks.
- **No invented data:** every value, label, chart, table and disclosure comes from the
  recorded artifacts or the live read-only API.

All colour tokens live in `src/visualisation/components/theme.py`; the complete stylesheet
lives in `src/visualisation/components/styles.py` (`CONSOLE_CSS`) and is injected once by
`layout.inject_css()`.

---

## 2. Module architecture

| Module | Responsibility |
|---|---|
| `src/visualisation/dashboard.py` | Slim entrypoint: `st.set_page_config(page_title=IDENTITY["title"], layout="wide")`, `inject_css()`, `PAGES`, `_PAGE_RENDERERS`, `load_page()` with `DashboardDataError` handling, sidebar brand + single `page_navigation` radio, optional `?page=` query default. |
| `components/theme.py` | Colour tokens, fonts, chart palette, semantic accents, navigation groups, `css_variables()`. |
| `components/styles.py` | Full v2 HUD stylesheet: base/Streamlit overrides, topbar, sidebar nav, KPI/product/status/info cards, callouts, charts, custom tables, expanders, responsive breakpoints. |
| `components/layout.py` | `render_sidebar_brand`, `render_brand_header` (title + 4 HUD chips), `section_header`, `render_source_caption`, `callout`, `replay_banner`, `render_architecture_strip`, `render_source_info`, `render_footer`, `_api_live_state`, `_recorded_snapshot_times`, `_governance_counts`. |
| `components/cards.py` | `icon_svg`, `sparkline_svg`, `kpi_card_html`, `render_native_metrics`, `render_kpi_grid`, `status_card_html` / `render_status_grid`, `product_card_html` / `render_product_grid`, `info_card_html` / `render_info_grid`, `donut_html` / `render_donut_panel`, `factor_list_html`, `mini_stats_html`, `node_stats_html`, `timeline_html`, `lineage_panel_html`. |
| `components/tables.py` | `RawHTML`/`raw`, `esc`, `badge`, `score_bar`, `fmt_int`, `fmt_float`, `table_html` (HTML table wrapped for scrolling), `panel_html`, `render_panel`, `render_table_panel`, `render_table`. Only explicit `RawHTML` cells bypass escaping. |
| `components/charts.py` | `apply_chart_style` + `render_chart`: unified Plotly dark layout, token colours, weekend shading, modebar, responsive 2× PNG export, source captions, inline chart panel header. |
| `pages/common.py` | Cached artifact loaders (`get_json`, catalog, quality, lineage, product datasets) and `short` truncation helper. |
| `pages/overview.py`, `traffic.py`, `streaming.py`, `products.py`, `quality.py`, `graph.py`, `discovery.py`, `api_explorer.py` | One renderer per page (exact original page content preserved). `pages/__init__.py` exports all eight. |

---

## 3. Colour tokens (`theme.py`)

| Token | Value | Role |
|---|---|---|
| `bg` / `bg_deep` | `#050b16` / `#030711` | Canvas gradient |
| `surface` / `surface_2` / `surface_3` | `#081627` / `#0c2038` / `#12304f` | Cards, controls, elevated chips |
| `panel` / `panel_hi` | `#0a1a2e` / `#0f2742` | Panel backgrounds |
| `border` / `border_soft` | `#1a3c5c` / `rgba(125,178,220,0.14)` | Structural and hairline borders |
| `text` / `text_soft` / `muted` | `#eaf6ff` / `#a9c4dd` / `#6f8daa` | Primary, body and metadata text |
| `cyan` | `#22d3ee` | Primary accent, active nav, focus, chart primary |
| `teal` | `#2de2c4` | Verified / positive / secondary series |
| `blue` | `#4f8cff` | Informational series and category |
| `amber` | `#ffb454` | Replay / caution / comparison series |
| `violet` | `#a78bfa` | Third comparison / metadata series |
| `red` | `#ff5d73` | Offline / failure |
| `green` | `#34d399` | Live online indicator |

`CHART_COLORS = [cyan, teal, blue, amber, violet, red, green]`.  Every token is emitted as a
`--sctp-*` custom property so components, tables, cards and Plotly use the same palette.

---

## 4. Shell and navigation

- **Sidebar:** one native Streamlit radio (`key="page_navigation"`, label collapsed) keeps
  the exact eight page keys/order for AppTest and accessibility. `render_sidebar_brand()`
  draws the brand card (`SC` mark, `SCTP`, title, subtitle, `SCTP · 231091015`,
  `LOCAL / READ-ONLY`). CSS adds the visual group headings **PLATFORM** (items 1–5),
  **INTELLIGENCE** (items 6–7) and **DEVELOPER** (item 8); the active page gets a
  cyan/teal gradient pill with inset glow. A read-only caption and rule sit below.
- **Top command bar (`.sctp-topbar`):** one panel per page containing the SCTP badge,
  `INTELLIGENCE CONSOLE / <PAGE>` pill, identity line, `<h1>` page name, intent line and a
  4-chip HUD grid:
  1. **Dashboard Refresh** — current UTC render clock (session clock, not freshness).
  2. **Verified Data Snapshot** — recorded pipeline timestamp from artifacts.
  3. **Live Service Check** — real `GET /health` probe (`REST API ONLINE/OFFLINE`);
     pipeline explicitly marked not live.
  4. **Acceptance Governance** — `AC 9/9 · X01–X05 19/19` read from acceptance matrices.
- **Header clearance:** `.block-container { padding-top: 3.6rem; }` clears Streamlit's
  fixed `header[data-testid="stHeader"]` at every viewport so the topbar is never covered.
- **Page order:** Overview → Traffic Analytics → Streaming Analytics → Data Products →
  Quality & Performance → Mobility Graph Analytics → Semantic Data Discovery → API Explorer.
  `?page=<name>` selects the initial radio index.

---

## 5. Reusable visual components (`cards.py`, `tables.py`, `layout.py`)

- **Panel primitives:** `.sctp-panel` with corner ticks (`tl`, `br`), tone classes
  (`cyan`, `teal`, `violet`, `amber`, `red`), optional kicker, title, subtitle, right-hand
  badge and footer. Built by `panel_html` / `render_panel` and `render_table_panel`.
- **HUD KPI cards:** `render_kpi_grid(items, hidden_native_key=..., cols=n)` renders a
  responsive CSS grid of `.sctp-kpi` cards: icon chip, uppercase mono label, status pill,
  large value, one-line explanation, and an optional cyan/teal sparkline or progress meter
  with suffix caption (`sparkline_svg`).
  - **Test/accessibility compatibility:** when `hidden_native_key` is supplied,
    `render_native_metrics` emits real `st.metric` widgets inside a keyed container
    (`st.container(key=...)`), hidden by CSS (`div[class*="st-key-sctp_native_"] { display:none !important; }`).
    AppTest continues to read exact labels/values through `at.metric`; nothing visible is
    duplicated. Altair/Vega hidden widgets are not used.
- **Status cards:** `render_status_grid` — service/process cards with icon, title, status
  pill, subtitle, key/value rows and foot note (used on Discovery and API Explorer).
- **Product cards:** `render_product_grid` — official T07 product cards with row count,
  contract/status/SHA badges, facts (full grain, business key, rules passed, contract
  check), provenance, and a hint to the detail expanders below.
- **Info cards:** `render_info_grid` / `render_info_card` — accent-coloured cards with
  arbitrary safe body and foot note (Discovery manifest/filter cards, etc.).
- **Donut panel:** `render_donut_panel` — inline SVG donut with centre total, legend rows
  and share percentages (Overview published product row mix).
- **Other building blocks:** `mini_stats_html` (2-up key/value tiles), `node_stats_html`,
  `timeline_html` (vertical event timeline), `lineage_panel_html` (source→silver→gold
  cards with transition arrows), `factor_list_html`, `render_search_result`, `callout`
  (`note`, `warn`, `ok`, `replay`, `danger`), `replay_banner`, `render_architecture_strip`.
- **Traceability:** `render_source_info(page_name)` keeps the single bottom
  `Data source & traceability` expander fed by `src/visualisation/data/source_trace.py`
  and always renders the footer.

---

## 6. Analytical table system (`tables.py` + `styles.py`)

- All analytical tables visible to the user are **custom HTML** built by `table_html` and
  rendered through `st.markdown(..., unsafe_allow_html=True)`; no visible `st.dataframe` or
  native Streamlit table is used anywhere in the console. (A hidden native dataframe is
  retained solely inside a keyed CSS-hidden container for the API catalogue test hook.)
- `table_html(headers, rows, aligns=..., row_classes=..., min_width=..., compact=...,
  max_height=...)` returns `<div class="sctp-table-wrap"><table class="sctp-table ...">…`.
  Plain values pass through `esc()`; badges and meters must be explicitly wrapped in
  `RawHTML` via `raw()`, `badge()` or `score_bar()`.
- Visual treatment: navy sticky header with uppercase cyan mono labels, zebra rows,
  hover highlight, first column emphasis, monospaced right-aligned numeric columns,
  compact variant, status row classes (`sctp-row-ok/warn/danger`), inline severity/status
  pills, score meters and empty-row fallback.
- **Responsive tables:** `.sctp-table { min-width: 0 !important; }` and wrapping headers
  (`white-space: normal; overflow-wrap: anywhere`) mean tables always fit their panel at
  1920, 1600, 1366 and 1280 widths; at `≤1380px` table font size and cell padding step
  down. Long identifiers wrap instead of forcing hidden horizontal scrolling.
- `panel_html`/`render_panel` preserve `RawHTML` in the right slot so badges render as
  markup rather than escaped text.

---

## 7. Plotly chart system (`charts.py` + `styles.py`)

- Shared `apply_chart_style(fig, ...)` produces transparent paper/plot backgrounds, token
  colour cycle, subtle blue-grey grids, soft tick labels, compact margins, horizontal
  legend, dark hover labels with cyan border, and consistent axis title styling.
- `render_chart(fig, title=..., subtitle=..., kicker=..., source=..., height=..., key=...)`
  wraps the figure inside a `.sctp-chart` panel with custom title/kicker/subtitle header,
  optional source caption (monospace) and the Plotly chart below; no Plotly-native title
  is used. Config: responsive, displaylogo off, modebar limited to zoom/pan/autoscale/
  2× PNG export; scroll zoom enabled on the graph view.
- Plotly 5.24 constraints handled: `scattergl` traces (large line/bar series) do not
  support `smoothing`/`shape="spline"`; those use plain `line=dict(width=...)`.
- Weekend shading (`add_weekend_shading`) and page-specific annotations are reused across
  Traffic, Quality, Streaming, Discovery and Graph charts.

---

## 8. Page compositions (preserved content)

1. **Overview:** topbar, 5 KPI cards (UCI `40,565`; TLC `2,926,120`; weather `52,560`;
   streaming `13,000`; published rows `101,611`), snapshot callout, I-94 hourly rhythm
   chart + published product row mix donut, source inventory table, product catalogue
   cards, acceptance matrices, ingestion/source coverage, lineage/traceability expander.
2. **Traffic Analytics:** scope callout, filter toolbar (date range, UTC hour range, day
   type, road, direction), 5 KPI cards, hourly profile, weekday/weekend box and bar
   comparisons, daily trend and distribution charts, chronological split note
   (`32,128` train / `8,437` test, no model training), top hours table.
3. **Streaming Analytics:** historical replay banner + not-live callout, 9 KPI cards,
   event-time and window charts, side-topic routing, savepoint/outage/resume recovery
   expander with preserved evidence excerpts, delivery boundary tables.
4. **Data Products:** catalogue boundary callout, four official product cards (full grain
   text), verified read-back summary table, detail expanders (metadata, contract schema,
   verification result, real sample rows), additional analytical dataset card
   (`tlc_daily_zone_v1`), KITTI metadata-only disclosure.
5. **Quality & Performance:** quality snapshot callout, source reconciliation cards,
   quarantine reason and record-outcome charts, executable rules table, lineage panels,
   provenance register, Spark SQL Q1–Q5 summary and charts, benchmark KPI cards
   (CSV median `0.479 s`, Parquet `0.205 s`, `2.34×` speed-up, `3.97×` smaller,
   partitioned `0.203 s` vs unpartitioned `0.206 s`), benchmark charts and notes.
6. **Mobility Graph Analytics (X01):** not-a-road-network disclosure, 5 KPI cards
   (`262` zones, `26,029` edges, `2,773,811` trips, `4` communities, modularity
   `0.2082`), interactive force-layout graph (community focus + top-edges slider,
   deterministic seed, visual-only coordinates), top origins/destinations/edges tables,
   PageRank vs betweenness scatter, community/degree charts, methodology expander.
7. **Semantic Data Discovery (X02):** 5 manifest KPI cards (`58` docs, `658` chunks,
   BGE-small-en-v1.5, `384 dims`, local persistent Qdrant), index manifest snapshot
   panel + category coverage bars, live API status cards, semantic search form, result
   cards with scores and expandable passages, recorded retrieval evaluation chart and
   table (semantic vs BM25), honest weaknesses, metadata filter + index coverage cards.
   `index_status` and `coverage` dictionaries are formatted into readable labels
   (`available`; `100% · 58/58 docs · 658 chunks`) instead of raw dict reprs.
8. **API Explorer (X03):** live `/health` status cards, offline callout with start
   command, OpenAPI-derived endpoint catalogue (static fallback offline), product /
   graph / benchmark / quality endpoint panels, example requests, raw JSON expanders,
   lazy Qdrant-open explanation.

---

## 9. Truthfulness rules embedded in the UI

1. Topbar "Verified Data Snapshot" always states it is recorded evidence, not a live
   freshness probe; "Live Service Check" probes only `GET /health` and labels the
   Spark/Kafka/Flink pipeline as not live.
2. Streaming Analytics carries `HISTORICAL KAFKA / FLINK EVENT REPLAY`, a
   `NOT LIVE · HISTORICAL EVIDENCE` pill, at-least-once delivery wording and "not a live
   Flink job" disclosures.
3. API offline: command bar shows `REST API OFFLINE`; Semantic Discovery and API Explorer
   render `REST API offline` callouts with `scripts\104_start_api.ps1`; API status metrics
   are omitted (API Explorer) rather than showing stale values.
4. `discovery_open=false` with `discovery_manifest_present=true` is explained as lazy
   single-owner Qdrant open on the first search; the dashboard never opens Qdrant itself.
5. KITTI is metadata-only: `image_available=false` for every row, no previews, sizes/
   SHA-256 unavailable.
6. Graph zone IDs are genuine TLC IDs; no zone names/coordinates are invented and
   force-layout positions are visual-only (not geographic).
7. Retrieval evaluation shows semantic Recall@5 `0.5602` vs BM25 `0.5972`, MRR@5 `0.6528`
   vs `0.5667`, success@5 `0.8889` both, mean latency `33.972 ms` vs `2.252 ms`, plus
   explicit zero-hit query lists.
8. I-94 traffic, Open-Meteo weather, NYC TLC trips and KITTI metadata remain separate in
   language, charts and tables.

---

## 10. Responsive behavior (verified at 1920×1080, 1600×900, 1366×768, 1280×720)

- **> 1500 px:** topbar title + 2×2 HUD grid side-by-side; KPI grids use their natural
  column counts (up to 5); product grid 4-up; tables full width.
- **≤ 1500 px:** container horizontal padding tightens; topbar padding/gap reduces; 5-col
  KPI grids collapse to 3 columns; product cards and panels tighten padding.
- **≤ 1380 px:** topbar becomes one column with the HUD grid as a 4-column row (helper
  notes hidden); 4-col KPI grids collapse to 2 columns, 6-col grids to 3; product grid
  4-up → 2-up; KPI value sizes clamp; table font/padding compact further.
- **≤ 1020 px:** HUD grid 2×2, all KPI grids 2-up, product grid 2-up, status grid 2-up,
  architecture grid 2-up, info grids single column.
- **≤ 760 px:** single-column stacks for narrow screens.
- **Measured result:** at 1600×900, 1366×768 and 1280×720 on all 8 pages, CDP probes report
  `docOverflowX = 0`, `mainOverflowX = 0`, `topbarClear = true`, zero clipped card text,
  zero off-screen cards/panels, zero overflowing table wrappers (see
  `evidence/extensions/X04/redesign_v2/responsive/probes_all.json`).

---

## 11. Implementation map

| File | Responsibility |
|---|---|
| `src/visualisation/dashboard.py` | Slim entrypoint, page registry, sidebar radio, `?page=` default, error boundary |
| `src/visualisation/components/theme.py` | Tokens, palette, nav groups, CSS variables |
| `src/visualisation/components/styles.py` | Full HUD CSS including responsive breakpoints |
| `src/visualisation/components/layout.py` | Shell, topbar, sidebar brand, callouts, source info, footer |
| `src/visualisation/components/cards.py` | KPI/status/product/info/donut/timeline/lineage HTML components + hidden native metrics |
| `src/visualisation/components/tables.py` | Escaped HTML tables, panels, badges, meters |
| `src/visualisation/components/charts.py` | Plotly dark theme + chart panel renderer |
| `src/visualisation/pages/*.py` | Eight page renderers |
| `scripts/93_capture_redesign_matrix.py` | CDP capture + layout-probe harness for primary, responsive, full-page and probe runs |
