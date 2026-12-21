# X04 evidence — Dashboard Extension Pages 6–8 (real screenshots) and SCTP Intelligence Console redesign

## Original extension-page captures (2026-12-18, preserved unchanged)

Captured from the actual Streamlit dashboard (`scripts/90_run_dashboard.ps1`,
`http://127.0.0.1:8501`) with `scripts/92_capture_dashboard.py` over headless
Chrome/Edge CDP. Dimensions, byte sizes, SHA-256 hashes and capture timestamps are recorded
in `capture_log.json`; the PNG dimensions match the log exactly.

| File | Page / state | Recorded API state | Wait text verified |
|---|---|---|---|
| `page_mobility_graph_analytics.png` | Mobility Graph Analytics (X01) | n/a (reads recorded graph outputs directly) | `Highest-volume origins and destinations` |
| `page_semantic_discovery.png` | Semantic Data Discovery (X02) | API online | `Recorded retrieval evaluation` |
| `page_api_explorer.png` | API Explorer (X03) | API online | `Live responses from the local service` |
| `page_api_explorer_offline.png` | API Explorer (X03) | API stopped (`127.0.0.1:8000` refused) | `REST API offline` |

The original dashboard pages 1?5 remain unchanged; pages 7?8 display an explicit
**REST API offline** callout with `scripts\104_start_api.ps1` when the API is stopped and do
not show stale live status. No Spark, Kafka, Flink, HDFS or Qdrant server was started for
these captures. The API and dashboard processes were stopped after capture; launcher logs are
in `api_service.*.log` (under `X03`) and `dashboard_service.*.log`.

## Reproduce

```powershell
# Terminal 1: read-only API
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\104_start_api.ps1
# Terminal 2: dashboard
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\90_run_dashboard.ps1
# Terminal 3: captures (API online)
.\.venv\Scripts\python.exe scripts\92_capture_dashboard.py --url "http://127.0.0.1:8501/?page=Mobility%20Graph%20Analytics" --wait-text "Highest-volume origins and destinations" --output evidence/extensions/X04/page_mobility_graph_analytics.png --width 1600 --height 1250 --settle 6
.\.venv\Scripts\python.exe scripts\92_capture_dashboard.py --url "http://127.0.0.1:8501/?page=Semantic%20Data%20Discovery" --wait-text "Recorded retrieval evaluation" --output evidence/extensions/X04/page_semantic_discovery.png --width 1600 --height 1250 --settle 6
.\.venv\Scripts\python.exe scripts\92_capture_dashboard.py --url "http://127.0.0.1:8501/?page=API%20Explorer" --wait-text "Live responses from the local service" --output evidence/extensions/X04/page_api_explorer.png --width 1600 --height 1250 --settle 6
# Stop the API, then capture the offline state:
.\.venv\Scripts\python.exe scripts\92_capture_dashboard.py --url "http://127.0.0.1:8501/?page=API%20Explorer" --wait-text "REST API offline" --output evidence/extensions/X04/page_api_explorer_offline.png --width 1600 --height 1250 --settle 6
```

## SCTP Intelligence Console redesign captures (2026-12-18)

The presentation-only redesign of all eight pages was captured from the running
Streamlit dashboard at `http://127.0.0.1:8501` with headless Chrome DevTools
(1920×1080 viewport, expanded sidebar, expanders closed). Original AC09 and X04
screenshots were not overwritten.

| File under `redesign/` | Page |
|---|---|
| `overview.png` | Overview |
| `traffic_analytics.png` | Traffic Analytics |
| `streaming_analytics.png` | Streaming Analytics |
| `data_products.png` | Data Products |
| `quality_performance.png` | Quality & Performance |
| `mobility_graph_analytics.png` | Mobility Graph Analytics (X01) |
| `semantic_data_discovery.png` | Semantic Data Discovery (X02) |
| `api_explorer.png` | API Explorer (X03) |

Supporting records in `redesign/`: `capture_log.json` (dimensions, bytes,
SHA-256, timestamps), `browser_verification.json` (all four viewports plus
navigation, charts, sidebar groups, source trace expanders and online API
status; `all_ok=true`), `interaction_verification.json` (AppTest filters, graph
controls, semantic search, API integration, offline state; `all_ok=true`),
`api_lazy_open_probe.json` (fresh API `discovery_open=false` -> live search ->
`true`), real API-offline captures `api_explorer_offline.png` and
`semantic_data_discovery_offline.png`, test logs/JUnit XML
(`core_unit_tests.*`, `core_integration_tests.*`, `extension_unit_tests.*`,
`targeted_ui_tests.*`), and owned service launcher logs/PIDs
(`dashboard_service.*`, `api_service.*`). See `docs/UI_DESIGN_SYSTEM.md` and
`docs/FRONTEND_REDESIGN_REPORT.md`.
