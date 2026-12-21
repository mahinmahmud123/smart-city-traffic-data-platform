# SCTP Presentation Asset Index

**Project:** Smart City Traffic Data Platform (SCTP), Student ID `231091015`  
**Project root:** `C:\Users\surface\Documents\Default Project\course-bigdata-analytics\04-projects\231091015`  
**Asset directory:** `docs\presentation_assets\`  
**Generated:** 2026-12-21 (local time, UTC+08:00); screenshots captured 2026-12-20.  
**Asset counts:** 8 current PNG screenshots, 8 verbatim ASCII diagram source extracts (`.txt`), 1 run-instruction document, and this index.

> **Design currency:** Every screenshot is from the **current final SCTP Intelligence Console (Option C)**. `01_operations_overview.png` is the verified current Overview capture copied byte-for-byte from `evidence\extensions\X04\operations_console\overview.png`. The other seven screenshots were captured live on 2026-12-20 from the running Option C dashboard using `scripts\93_capture_redesign_matrix.py --mode probe --width 1920 --height 1080 --settle 12`. Earlier `evidence\extensions\X04\redesign\`, `redesign_v2\`, and `evidence\AC09\` screenshots **predate Option C** and were intentionally **not** used.
>
> **Capture integrity:** All seven fresh captures reported `topbarClear=true`, `docOverflowX=0`, `mainOverflowX=0`, `clippedCards=0`, `offscreenElements=0`, and no overflowing tables in their layout diagnostics. Temporary capture files and diagnostics were removed after copying the PNGs.

## 1. Screenshots

All PNG dimensions below are decoded from the PNG IHDR. SHA-256 is over the exact file bytes.

| Filename | Description | Source evidence path / provenance | Dimensions (W×H) | Bytes | SHA-256 |
|---|---|---|---|---:|---|
| `01_operations_overview.png` | Operations Overview — current Option C console overview, full-page capture. | `evidence\extensions\X04\operations_console\overview.png` (copied byte-identical; current Option C capture dated 2026-12-20 19:49 local). | 1920×2054 | 1,309,809 | `60aed8145fb620e8d9c02dc6ae721aec5922370c825cdba4033061d112221da5` |
| `02_traffic_analytics.png` | Traffic Analytics — current Option C temporal/filter analytics workspace, 7 rendered Plotly charts (viewport capture; page scroll height 3080 px). | Live Option C dashboard capture, `http://127.0.0.1:8501/?page=Traffic%20Analytics`, tool `scripts\93_capture_redesign_matrix.py` (`probe`, 1920×1080, settle 12 s), 2026-12-20 20:46:40 local; no pre-existing source image file. | 1920×1080 | 566,581 | `0984198d873e0e12da877e85be5b1f38809e39eec8d343aa3c6ac1e8e1a8adf3` |
| `03_streaming_analytics.png` | Streaming Analytics — current Option C Kafka/Flink event-time window metrics and historical replay view, 3 rendered Plotly charts (viewport capture; page scroll height 2903 px). | Live Option C dashboard capture, `http://127.0.0.1:8501/?page=Streaming%20Analytics`, tool `scripts\93_capture_redesign_matrix.py` (`probe`, 1920×1080, settle 12 s), 2026-12-20 20:45 local; no pre-existing source image file. | 1920×1080 | 799,697 | `87bcd1819978412d9f9ba30bcaeed8a34e5068b3de3fed9334fa1d35742c5dec` |
| `04_data_products.png` | Data Products — current Option C official T07 product cards and catalogue metadata (viewport capture; page scroll height 2746 px). | Live Option C dashboard capture, `http://127.0.0.1:8501/?page=Data%20Products`, tool `scripts\93_capture_redesign_matrix.py` (`probe`, 1920×1080, settle 12 s), 2026-12-20 20:45 local; no pre-existing source image file. | 1920×1080 | 739,764 | `e53afc4c1ed4a2b9773030aae10d1270cf887f3aa05fd297bb856fbb234d880d` |
| `05_quality_performance.png` | Quality & Performance — current Option C source reconciliation, quality gates, and performance summary, 11 rendered Plotly charts (viewport capture; page scroll height 5803 px). | Live Option C dashboard capture, `http://127.0.0.1:8501/?page=Quality%20%26%20Performance`, tool `scripts\93_capture_redesign_matrix.py` (`probe`, 1920×1080, settle 12 s), 2026-12-20 20:45 local; no pre-existing source image file. | 1920×1080 | 537,505 | `d4d792af0b85fae893913a86a5069918618eb9d8e202c2bd4a4b762f5cc924e4` |
| `06_mobility_graph_analytics.png` | Mobility Graph Analytics — current Option C X01 NYC TLC zone origin–destination graph page, 7 rendered Plotly charts (viewport capture; page scroll height 4686 px). | Live Option C dashboard capture, `http://127.0.0.1:8501/?page=Mobility%20Graph%20Analytics`, tool `scripts\93_capture_redesign_matrix.py` (`probe`, 1920×1080, settle 12 s), 2026-12-20 20:45 local; no pre-existing source image file. | 1920×1080 | 661,711 | `9512a959187f5e16f10f243180d6153b2776bb8b31ce9dfcf61d9209b19adb2a` |
| `07_semantic_data_discovery.png` | Semantic Data Discovery — current Option C X02 local semantic retrieval page, 1 rendered Plotly chart (viewport capture; page scroll height 2758 px). | Live Option C dashboard capture, `http://127.0.0.1:8501/?page=Semantic%20Data%20Discovery`, tool `scripts\93_capture_redesign_matrix.py` (`probe`, 1920×1080, settle 12 s), 2026-12-20 20:45 local; no pre-existing source image file. | 1920×1080 | 697,664 | `478e596a35911747493c835fee86b5b31d6db787c0238caeece571b7931b8349` |
| `08_api_explorer.png` | API Explorer — current Option C X03 read-only REST API endpoint catalogue and health/OpenAPI view (viewport capture; page scroll height 3182 px). | Live Option C dashboard capture, `http://127.0.0.1:8501/?page=API%20Explorer`, tool `scripts\93_capture_redesign_matrix.py` (`probe`, 1920×1080, settle 12 s), 2026-12-20 20:45 local; no pre-existing source image file. | 1920×1080 | 687,354 | `1c519a1db2dea9d445aadf1b9aef31304969366624705d57176c0f86f8a890cd` |

## 2. Architecture diagrams (existing ASCII source extracts)

**Important:** No raster or vector architecture diagram images exist anywhere in the repository (no `.svg`, `.drawio`, `.mmd`, `.puml`, `.pdf`, or `.html` diagrams; all existing repository image files are screenshots under `evidence\`). The project's architecture visuals are embedded ASCII diagrams in its documentation. To avoid fabricating or redrawing diagrams, the files below are **verbatim text extracts of the existing diagram blocks** (Markdown code fences removed only), preserving the original characters and layout. They are UTF-8 `.txt` assets and can be shown as preformatted text; they are not fabricated images.

| Filename (`diagrams\`) | Description | Source evidence path (verbatim lines) | Dimensions (text) | Bytes | SHA-256 |
|---|---|---|---|---:|---|
| `01_overall_architecture.txt` | Overall SCTP architecture: Windows host dashboard plus Docker VM storage, batch, and streaming profiles. | `README.md` lines 139–149 (fenced block 138–150) | 11 lines × 100 char cols | 631 | `b8701988defab95b48823d83237ca6b377a27d6cee6163898ddf7a636a23d01a` |
| `02_host_docker_topology.txt` | Host/Docker VM topology with ports, container roles, and memory limits. | `docs\ARCHITECTURE.md` lines 6–27 (fenced block 5–28) | 22 lines × 72 char cols | 2,578 | `52f7eacbdc9b58699911dd80a83c4766f5263f09d5458bcce2ac61cd3777d426` |
| `03_batch_bronze_silver_gold.txt` | Bronze → Silver → Gold batch data flow: raw sources to Spark HDFS reads, Silver tables, quality, Gold products and reports. | `docs\ARCHITECTURE.md` lines 43–55 (fenced block 42–56) | 13 lines × 88 char cols | 1,063 | `de5ab7b6d6cbd78cd8fece2ad815a2971fa616d8423bee88afdf63989ad35e6b` |
| `04_streaming_kafka_flink.txt` | Kafka/Flink pipeline stages: KafkaSource, validation invalid side output, event-ID dedupe, watermarks, 5-minute windows, late side output, and sinks. | `docs\STREAMING_DESIGN.md` lines 49–66 (fenced block 48–67) | 18 lines × 76 char cols | 650 | `e9d1b2b7527eebed695bd2f654fad74c9d5506f62d28af3ccaf731da740be4e6` |
| `05_streaming_job_semantics.txt` | Flink job semantics and side-output flow with source/sink topic names and lateness settings. | `docs\STREAMING_ARCHITECTURE.md` lines 94–106 (fenced block 93–107) | 13 lines × 89 char cols | 797 | `970e89369f9fa663a4e3c1918e96d16dd81df5c9b9753ecf9efaae0d375e80fc` |
| `06_extension_api_dashboard_integration.txt` | Core artifacts and X01/X02/X03 integration → Streamlit dashboard pages 1–8 via REST API. | `docs\ARCHITECTURE.md` lines 141–150 (fenced block 140–151) | 10 lines × 85 char cols | 684 | `86e067adde7505b547a7e690fe405c8a66869fbd79e0b4ee8425c50b96191bd2` |
| `07_extensions_component_diagram.txt` | Extensions component diagram: X01 graph builder, X02 discovery index (FastEmbed ONNX + local Qdrant), X03 FastAPI service, outputs/storage, and dashboard pages. | `docs\EXTENSIONS_ARCHITECTURE.md` lines 13–46 (fenced block 12–47) | 34 lines × 84 char cols | 2,381 | `312179ad5ab802d2dc9e317f2f9c45a21a2de79b5c83fc137ecb65ba2872a54f` |
| `08_graph_analytics_lineage.txt` | X01 graph analytics lineage statement: `nyc_tlc_trips -> Silver tlc_trips_clean -> zone_mobility_graph_v1`. | `docs\GRAPH_ANALYTICS_REPORT.md` line 18 (fenced block 17–19) | 1 line × 65 char cols | 66 | `97c3b2f5c6837b1992b40d7b6d389850b0dc1249e58a65826156438e9d430526` |

Coverage note: semantic discovery and REST API integration have no separate standalone ASCII diagram blocks in the existing docs; they are covered by `06_extension_api_dashboard_integration.txt` and `07_extensions_component_diagram.txt` (plus `08_graph_analytics_lineage.txt` for graph provenance). No diagram was invented to fill a gap.

## 3. Run instructions

| Filename | Description | Source evidence path / provenance | Dimensions (text) | Bytes | SHA-256 |
|---|---|---|---|---:|---|
| `PROJECT_RUN_INSTRUCTIONS.md` | 14-topic PowerShell run instructions: working directory, prerequisites, exact existing commands, expected results, RAM impact, credentials/datasets, status labels, verification boundaries, missing `110_start_teacher_demo.ps1` note, lightweight host dashboard vs heavy distributed pipeline distinction, and graceful shutdown. | Compiled from existing `scripts\*.ps1`, `docs\ARCHITECTURE.md`, `docs\DEPLOYMENT_GUIDE.md`, `docs\ENVIRONMENT_REPORT.md`, `docs\REPRODUCIBILITY_REPORT.md`, `docs\DASHBOARD_GUIDE.md`, `docs\SPARK_BATCH_PROCESSING.md`, `docs\STREAMING_*.md`, `docs\*_REPORT.md`, `docs\REST_API_REFERENCE.md`, and preserved evidence under `evidence\`. | 336 lines × up to 1,140 char cols | 40,979 | `86bb541cf517c9feb42e8574f134b8531f3ef98ab424f0c2973f44fd1c26dbf9` |

`ASSET_INDEX.md` itself is the index and is not listed as an asset or self-hashed.

## 4. Assets not collected / unavailable / intentionally excluded

| Item | Reason / treatment |
|---|---|
| Raster/vector architecture diagrams (PNG/SVG/PDF/Draw.io/Mermaid/PlantUML/HTML) | None exist in the repository. Only existing docs ASCII diagrams were exported verbatim; no diagram image was fabricated or redrawn. |
| Old UI screenshots under `evidence\extensions\X04\redesign\`, `evidence\extensions\X04\redesign_v2\`, `evidence\AC09\` | Outdated (pre-Option C). Preserved untouched in place, excluded from the presentation assets and ZIP. |
| Compose `dashboard` container screenshot/run | Never executed/verified in the recorded work; the verified dashboard is host-side Streamlit (`scripts\90_run_dashboard.ps1`). Not claimed or collected. |
| Combined teacher-demo startup script/screenshot | `scripts\110_start_teacher_demo.ps1` does not exist (confirmed 2026-12-21; 25 `.ps1` scripts present). No startup script was invented; separate existing commands are documented. |
| KITTI road images | Not available in the environment (registration + ~12 GB download); project uses the genuine metadata/label manifest only. Never replaced with fake images; preserved limitation. |
| `.env`, keys/passwords, virtual environments, raw/large datasets, Docker volumes, caches | Sensitive or unnecessary/large runtime state; never copied into `docs\presentation_assets\` or the ZIP. |
| Temporary capture diagnostics and probe JSON | Used only to verify layout and then removed; not presentation assets and not included in the ZIP. |
| Existing evidence, application source, contracts, products | Read-only basis; not modified, rebuilt, or rerun for this export. |
