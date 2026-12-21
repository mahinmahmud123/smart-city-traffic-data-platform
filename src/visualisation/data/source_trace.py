"""Single source of truth for dashboard visualisation source traceability.

Used by the dashboard's per-page "Data source & traceability" section and by
``docs/VISUALISATION_SOURCE_TRACE.md`` so UI captions and documentation cannot
drift apart.
"""

from __future__ import annotations

from typing import Any

TRACE_ENTRIES: list[dict[str, Any]] = [
    {
        "page": "Overview",
        "visualisation": "Brand header and project identity",
        "source": "configs/pipeline.yaml; docs/PROJECT_IDENTITY.md; evidence/acceptance_matrix.json",
        "location": "configs/pipeline.yaml; docs/PROJECT_IDENTITY.md; evidence/acceptance_matrix.json",
        "fields": "project display name, brand, student id; acceptance criteria statuses",
        "transformation": "Read-only display; identity labels fixed to the official dashboard identity",
        "units": "n/a (identity and status labels)",
        "filters": "None",
        "limitations": "Dashboard identity subtitle is the fixed presentation subtitle; the full project subtitle in configs/pipeline.yaml is documented separately.",
    },
    {
        "page": "Overview",
        "visualisation": "Headline KPIs (traffic, weather, TLC trips, streaming rows, official products)",
        "source": "outputs/reports/spark_batch_summary.json; outputs/streaming/streaming_evidence.json; outputs/products/product_catalog.json",
        "location": "outputs/reports/spark_batch_summary.json; outputs/streaming/streaming_evidence.json; outputs/products/product_catalog.json (HDFS /gold/products/_catalog/)",
        "fields": "uci.accepted_rows; weather.rows; tlc.distinct_business_records; distinct_window_rows; products[*].record_count",
        "transformation": "Direct read of recorded reconciliation counts and catalog row counts; published product row total is summed separately and never mixed with source counts",
        "units": "rows / trips / published product rows",
        "filters": "None",
        "limitations": "Sources have different grains and semantics and are never added together; TLC trips are not road-sensor counts; streaming metrics are historical replay rows.",
    },
    {
        "page": "Overview",
        "visualisation": "Published products summary and total published product rows",
        "source": "outputs/products/product_catalog.json",
        "location": "outputs/products/product_catalog.json; HDFS /gold/products/_catalog/",
        "fields": "products[*].product_name; version; record_count; grain; status; quality_validation",
        "transformation": "Catalog table plus sum of the four record_count values labelled as product rows, not source records",
        "units": "rows; version; status",
        "filters": "Exactly the four official T07 products; additional datasets excluded",
        "limitations": "traffic_hourly_v1 and traffic_features_v1 describe the same 40,565 road-hours at different grains; road_image_manifest_v1 is metadata-only; traffic_window_metrics_v1 is historical replay.",
    },
    {
        "page": "Overview",
        "visualisation": "Source datasets and ingestion results",
        "source": "outputs/reports/source_inventory.json; outputs/reports/quality_report.json; outputs/reports/spark_batch_summary.json",
        "location": "outputs/reports/source_inventory.json; outputs/reports/quality_report.json",
        "fields": "source_id; source_name; row_count; acquisition_status; license; limitations; reconciliation counts",
        "transformation": "Inventory rows rendered as a table; ingestion dispositions rendered per source",
        "units": "rows / files",
        "filters": "None",
        "limitations": "KITTI is metadata-only (7,481 label records, no images); Open-Meteo is an independent reanalysis series; row counts are not summed across incompatible grains.",
    },
    {
        "page": "Overview",
        "visualisation": "HDFS architecture and Bronze/Silver/Gold explanation",
        "source": "evidence/AC02/hdfs_dfsadmin_report.txt; evidence/AC02/replication_config.txt; evidence/AC07/hdfs_gold_products_fsck.txt; outputs/reports/lineage.json",
        "location": "evidence/AC02/; evidence/AC07/; outputs/reports/lineage.json; HDFS /raw /silver /gold",
        "fields": "live DataNodes; replication factor; fsck status; layer paths and row counts",
        "transformation": "Parse verified storage evidence and present layer descriptions with lineage paths",
        "units": "DataNodes; replication factor; files; rows",
        "filters": "None",
        "limitations": "Describes the verified project topology at the recorded evidence time; the dashboard does not poll live HDFS health.",
    },
    {
        "page": "Overview",
        "visualisation": "Processing status, last verified timestamps, tests and acceptance",
        "source": "outputs/reports/spark_batch_summary.json; outputs/streaming/streaming_evidence.json; evidence/AC08/recovery/recovery_verification.json; outputs/benchmarks/benchmark_report.json; evidence/_tests/unit_tests.xml; evidence/_tests/integration_tests.xml; evidence/acceptance_matrix.json",
        "location": "outputs/reports/; outputs/streaming/; outputs/benchmarks/; evidence/AC08/recovery/; evidence/_tests/; evidence/acceptance_matrix.json",
        "fields": "started_at_utc; finished_at_utc; generated_at_utc; app_id; tests/failures/errors; criteria statuses",
        "transformation": "Read recorded timestamps and JUnit XML counts; display as last verified recorded status rather than live service health",
        "units": "UTC timestamps; seconds/minutes; test counts; criteria count",
        "filters": "None",
        "limitations": "Spark/Kafka/Flink containers are not monitored by the dashboard; recorded runs are historical verified evidence and heavy profiles were not rerun during AC08 deployment checks.",
    },
    {
        "page": "Traffic Analytics",
        "visualisation": "Hourly traffic profile (average/median/max by UTC hour)",
        "source": "traffic_hourly_v1 (verified local read-back copy of HDFS /gold/products/traffic_hourly_v1)",
        "location": "evidence/AC07/readback_copies/traffic_hourly_v1/; HDFS /gold/products/traffic_hourly_v1",
        "fields": "window_start_utc; traffic_volume_total",
        "transformation": "Derive UTC hour from window_start_utc; group by hour; compute mean, median, max and observation count",
        "units": "vehicles per hour (traffic_volume_total); observation count",
        "filters": "Dashboard date range, UTC hour range, and day-type filters",
        "limitations": "Single I-94 westbound segment (I94-WB), not a city network; fixed UTC-06:00 interpretation of local source timestamps; no speed field.",
    },
    {
        "page": "Traffic Analytics",
        "visualisation": "Traffic trend over time",
        "source": "traffic_hourly_v1 (verified local read-back copy)",
        "location": "evidence/AC07/readback_copies/traffic_hourly_v1/; HDFS /gold/products/traffic_hourly_v1",
        "fields": "window_start_utc; traffic_volume_total",
        "transformation": "Group hours into UTC month or day buckets; compute average, total and observation count",
        "units": "vehicles per hour (average); UTC month/day",
        "filters": "Dashboard date range, UTC hour range, and day-type filters",
        "limitations": "Missing source hours are not imputed; months with partial coverage reflect available observations only; single road segment.",
    },
    {
        "page": "Traffic Analytics",
        "visualisation": "Hour-of-day distribution (box plot)",
        "source": "traffic_hourly_v1 (verified local read-back copy)",
        "location": "evidence/AC07/readback_copies/traffic_hourly_v1/; HDFS /gold/products/traffic_hourly_v1",
        "fields": "window_start_utc; traffic_volume_total",
        "transformation": "Derive UTC hour; one box per hour over filtered hourly volume observations",
        "units": "vehicles per hour; UTC hour 00:00-23:00",
        "filters": "Dashboard date range, UTC hour range, and day-type filters",
        "limitations": "Box plot summarises empirical distribution; no imputation of missing hours; single road segment.",
    },
    {
        "page": "Traffic Analytics",
        "visualisation": "Weekday vs weekend comparison",
        "source": "traffic_features_v1 (verified local read-back copy of HDFS /gold/products/traffic_features_v1)",
        "location": "evidence/AC07/readback_copies/traffic_features_v1/; HDFS /gold/products/traffic_features_v1",
        "fields": "is_weekend_utc; traffic_volume_target; window_start_utc",
        "transformation": "Group by weekend flag; compute average, median and observation count",
        "units": "vehicles per hour; observations",
        "filters": "Dashboard date range, UTC hour range and road/direction filters applied to feature rows; day-type filter applies to hourly charts only so the weekday/weekend comparison remains complete",
        "limitations": "Weekend is the UTC calendar flag in the contract (weekday/holiday effects are not modelled); no weather join.",
    },
    {
        "page": "Traffic Analytics",
        "visualisation": "Traffic volume distribution (histogram)",
        "source": "traffic_hourly_v1 (verified local read-back copy)",
        "location": "evidence/AC07/readback_copies/traffic_hourly_v1/; HDFS /gold/products/traffic_hourly_v1",
        "fields": "traffic_volume_total",
        "transformation": "Histogram with 40 equal-width bins over filtered hourly volumes",
        "units": "vehicles per hour; count of hours",
        "filters": "Dashboard date range, UTC hour range, and day-type filters",
        "limitations": "Bin boundaries are derived from the filtered data at view time; distribution is for one I-94 segment only.",
    },
    {
        "page": "Traffic Analytics",
        "visualisation": "Feature and temporal-split summary",
        "source": "traffic_features_v1 (verified local read-back copy); outputs/reports/spark_batch_summary.json",
        "location": "evidence/AC07/readback_copies/traffic_features_v1/; HDFS /gold/products/traffic_features_v1; outputs/reports/spark_batch_summary.json",
        "fields": "temporal_split; traffic_volume_category; traffic_volume_target; lag_1_hour_available; temporal_split_note; window_start_utc",
        "transformation": "Count rows by temporal split and volume category; summarise lag availability and chronological cutoff",
        "units": "rows; vehicles per hour; UTC cutoff",
        "filters": "None for split totals (full product)",
        "limitations": "Chronological approximate 80/20 split (32,128 train / 8,437 test), never random; target is an observed label, not a prediction-time feature; no model training or future-data leakage in this dashboard.",
    },
    {
        "page": "Streaming Analytics",
        "visualisation": "Historical replay label, coverage and last verified status",
        "source": "traffic_window_metrics_v1; outputs/streaming/streaming_evidence.json; evidence/AC08/recovery/recovery_verification.json",
        "location": "evidence/AC07/readback_copies/traffic_window_metrics_v1/; HDFS /gold/products/traffic_window_metrics_v1; outputs/streaming/streaming_evidence.json; evidence/AC08/recovery/",
        "fields": "source_label; window_start_utc; window_end_utc; road_id; generated_at_utc; passed; materialized_at_utc",
        "transformation": "Display historical replay label and recorded verification timestamps; no live service probing",
        "units": "UTC timestamps; rows; windows",
        "filters": "None",
        "limitations": "Historical UCI replay is not live sensor data; dashboard shows last verified recorded run status, not live Kafka/Flink health.",
    },
    {
        "page": "Streaming Analytics",
        "visualisation": "Event-time traffic window trend",
        "source": "traffic_window_metrics_v1 (verified local read-back copy)",
        "location": "evidence/AC07/readback_copies/traffic_window_metrics_v1/; HDFS /gold/products/traffic_window_metrics_v1",
        "fields": "window_start_utc; traffic_count_total; event_count; road_id",
        "transformation": "Aggregate five-minute windows into UTC hour buckets; sum traffic_count_total and event_count; count window rows",
        "units": "vehicles counted in completed five-minute windows; completed windows; UTC hour",
        "filters": "None (full product)",
        "limitations": "Empty five-minute windows are absent rather than filled; one accepted open-tail event is excluded from the 13,000 rows; at-least-once Kafka sink, no exactly-once claim.",
    },
    {
        "page": "Streaming Analytics",
        "visualisation": "Traffic count distribution across windows and event-count summary",
        "source": "traffic_window_metrics_v1 (verified local read-back copy)",
        "location": "evidence/AC07/readback_copies/traffic_window_metrics_v1/; HDFS /gold/products/traffic_window_metrics_v1",
        "fields": "traffic_count_total; event_count; road_id",
        "transformation": "Histogram (40 bins) of traffic_count_total plus value counts of event_count",
        "units": "vehicles per five-minute window; windows; events per window",
        "filters": "None (full product)",
        "limitations": "This is historical replayed source traffic, not current live monitoring; event_count is 1 per contributing event in this run.",
    },
    {
        "page": "Streaming Analytics",
        "visualisation": "Delivery boundary, side-topic routing and recovery case",
        "source": "outputs/streaming/streaming_evidence.json; evidence/AC08/recovery/recovery_verification.json; evidence/AC08/recovery/02_savepoint.txt; evidence/AC08/recovery/09_duplicate_resend.txt",
        "location": "outputs/streaming/streaming_evidence.json; evidence/AC08/recovery/",
        "fields": "delivery_guarantee_observed; invalid/late/duplicate messages read; topic_end_offsets; duplicate_routing_confirmed; new_distinct_window_rows_after_resume; resent_event_id; savepoint path",
        "transformation": "Display recorded counts and recovery verification results; no new estimates",
        "units": "messages; topic offsets; rows; UTC timestamps",
        "filters": "None",
        "limitations": "Observed counting guarantee is at-least-once Kafka sink; not exactly-once. Recovery evidence is preserved from the T04 execution; streaming was not rerun in AC08/AC09.",
    },
    {
        "page": "Data Products",
        "visualisation": "Official product catalogue and per-product metadata cards",
        "source": "outputs/products/product_catalog.json; contracts/*.schema.json; evidence/AC07/readback_copies/; evidence/AC07/product_readback_verification.json",
        "location": "outputs/products/product_catalog.json; evidence/AC07/product_catalog.json; evidence/AC07/readback_copies/; HDFS /gold/products/<product>",
        "fields": "product_name; version; record_count; schema; units; business_key; source_provenance; storage; quality_validation; publication; known_limitations; dataset_content_sha256",
        "transformation": "Render catalog metadata; verify actual local file SHA-256, row count and full-row contract validation before showing tables; no invented values",
        "units": "rows; bytes; versions; UTC timestamps; SHA-256 hex",
        "filters": "Exactly the four official T07 products; tlc_daily_zone_v1 listed separately under additional analytics",
        "limitations": "Catalog metadata is a recorded snapshot from T07 publication; product data files are not rewritten by the dashboard.",
    },
    {
        "page": "Data Products",
        "visualisation": "KITTI metadata-only disclosure",
        "source": "outputs/products/product_catalog.json; evidence/AC07/kitti_limitations.json; road_image_manifest_v1",
        "location": "evidence/AC07/readback_copies/road_image_manifest_v1/; HDFS /gold/products/road_image_manifest_v1; evidence/AC07/kitti_limitations.json",
        "fields": "image_available; file_size_bytes; sha256; label_available; object_count; object_classes; images_downloaded; label_files_verified",
        "transformation": "Count actual rows and present the catalog/limitations disclosure; no image pixels or previews are rendered",
        "units": "label records; images (0 available); bytes (null); objects",
        "filters": "All 7,481 manifest rows",
        "limitations": "Metadata-only manifest: image pixels are not available locally, image sizes and image SHA-256 are null/unavailable, and KITTI is unrelated to I-94 traffic counts.",
    },
    {
        "page": "Quality & Performance",
        "visualisation": "Source reconciliation and quarantine charts",
        "source": "outputs/reports/quality_report.json; outputs/reports/spark_batch_summary.json",
        "location": "outputs/reports/quality_report.json; outputs/reports/spark_batch_summary.json; evidence/AC03/quality_report.json",
        "fields": "input_rows; accepted_rows; quarantined_rows; duplicate_rows; reasons; reconciliation_passed; weather.accepted_rows/readback_rows",
        "transformation": "Render recorded counts; bar charts from reasons maps sorted descending; annotate multi-reason caveat",
        "units": "rows",
        "filters": "None",
        "limitations": "TLC rows can violate multiple rules, so per-rule counts exceed quarantined rows; UCI duplicates are repeated road-hours in the source.",
    },
    {
        "page": "Quality & Performance",
        "visualisation": "Quality rules, lineage and provenance tables",
        "source": "outputs/reports/quality_report.json; outputs/reports/lineage.json; outputs/reports/source_inventory.json",
        "location": "outputs/reports/quality_report.json; outputs/reports/lineage.json; outputs/reports/source_inventory.json; evidence/AC07/lineage.json",
        "fields": "rules[].rule/severity; nodes[].id/layer/path/rows; edges[].from/to/operation; source license, SHA-256 and official page",
        "transformation": "Direct tabular display of recorded rule definitions, lineage nodes/edges and source provenance",
        "units": "rows; layer; SHA-256; n/a",
        "filters": "None",
        "limitations": "Lineage graph reflects the verified Spark/T04 pipeline artifacts recorded in outputs/reports; no new lineage is inferred.",
    },
    {
        "page": "Quality & Performance",
        "visualisation": "Spark SQL Q1-Q5 summaries and separate TLC mobility views",
        "source": "outputs/reports/spark_batch_summary.json; outputs/reports/sql/q1-q5 CSV files",
        "location": "outputs/reports/spark_batch_summary.json; outputs/reports/sql/q1_hourly_volume_profile.csv; q2_weekday_weekend.csv; q3_monthly_traffic_distribution.csv; q4_tlc_daily_trips.csv; q5_tlc_weekday_weekend.csv",
        "fields": "sql_analyses[*].rows/elapsed_seconds; CSV columns hour_of_day_utc/avg_volume; pickup_date/trips; day_class/trips",
        "transformation": "Summarise recorded SQL outputs; optional charts read the actual CSVs without recalculation",
        "units": "rows; seconds; vehicles per hour; trips; miles; USD",
        "filters": "None",
        "limitations": "Q4/Q5 are NYC yellow-taxi demand, a separate mobility semantic from I-94 road volume; no cross-source join is presented as factual.",
    },
    {
        "page": "Quality & Performance",
        "visualisation": "Performance benchmark comparison (CSV vs Parquet; partitioned vs unpartitioned)",
        "source": "outputs/benchmarks/benchmark_report.json; outputs/benchmarks/performance_runs.csv",
        "location": "outputs/benchmarks/benchmark_report.json; outputs/benchmarks/performance_runs.csv; outputs/benchmarks/plans/; evidence/AC06/benchmark_report.json",
        "fields": "statistics[].median_seconds/min/max/runs; inputs.*_bytes; measurements[].experiment/strategy/phase/elapsed_seconds; method; dataset",
        "transformation": "Compute ratios only from recorded medians: csv/parquet speed-up, csv/parquet input-size ratio, unpartitioned/partitioned speed-up; box plot over measured runs only",
        "units": "seconds; bytes; rows; ratio",
        "filters": "phase == measured (warm-up excluded from statistics)",
        "limitations": "238,959-row three-day subset; one worker; OS/HDFS page cache not explicitly cleared; partitioning speed difference is small and overlaps run-to-run range.",
    },
    {
        "page": "Mobility Graph Analytics",
        "visualisation": "Graph headline KPIs, top origins/destinations, strongest edges and degree distribution",
        "source": "outputs/extensions/graph/graph_summary.json; node_metrics.parquet; nodes.parquet; edges.parquet",
        "location": "outputs/extensions/graph/ (zone_mobility_graph_v1 extension product)",
        "fields": "node_count; edge_count; represented_trips; community_count; modularity; top_origins[*]; top_destinations[*]; top_edges[*]; weighted_degree",
        "transformation": "Read-only display of the recorded graph build; counts aggregated from accepted Silver TLC rows with self-loops excluded and reported separately",
        "units": "zones; directed edges; trips; modularity (dimensionless)",
        "filters": "Valid TLC zone IDs 1–265; self-zone trips excluded; null/invalid zones excluded",
        "limitations": "NYC TLC taxi origin–destination mobility, not a physical road network; no official zone names or coordinates; January 2024 yellow taxis only.",
    },
    {
        "page": "Mobility Graph Analytics",
        "visualisation": "PageRank vs betweenness scatter, community sizes and top zones table",
        "source": "outputs/extensions/graph/node_metrics.parquet; graph_metadata.json",
        "location": "outputs/extensions/graph/node_metrics.parquet; graph_metadata.json",
        "fields": "pagerank; betweenness; community_id; in_degree; out_degree; weighted_in_degree; weighted_out_degree; weighted_degree_rank; pagerank_rank; betweenness_rank",
        "transformation": "NetworkX weighted PageRank; weighted betweenness with distance = 1/log1p(trip_count); Louvain on an undirected projection summing both directions (seed 42, resolution 1.0)",
        "units": "centrality scores (dimensionless); zones per community",
        "filters": "None beyond the recorded graph build",
        "limitations": "Betweenness distance is an analytical inverse-log transform, not travel time; communities are descriptive, not ground truth.",
    },
    {
        "page": "Semantic Data Discovery",
        "visualisation": "Index KPIs, semantic search results and recorded retrieval evaluation",
        "source": "outputs/extensions/discovery/index_manifest.json; outputs/extensions/discovery/evaluation_report.json; GET /api/v1/discovery/search",
        "location": "outputs/extensions/discovery/; data/extensions/discovery/qdrant_local (local persistent Qdrant)",
        "fields": "document_count; chunk_count; embedding_model; embedding_model_dimension; categories_chunk_counts; results[*].score/source_path/document_category/chunk_index; recall_at_5; mrr_at_5; retrieval_success_at_5; latency_ms_mean",
        "transformation": "FastEmbed local ONNX CPU embeddings (BAAI/bge-small-en-v1.5) searched by cosine similarity in local persistent Qdrant; results are source passages, never generated answers",
        "units": "documents; chunks; cosine score; Recall@5/MRR@5 (0–1); milliseconds",
        "filters": "Optional document category and product metadata filters; top-k 1–10 in the dashboard",
        "limitations": "Evaluation expected-relevant sets were defined manually by the project author; the corpus is project documentation, not an external benchmark; no LLM answer synthesis.",
    },
    {
        "page": "API Explorer",
        "visualisation": "API health, endpoint catalogue, live product/graph/benchmark/quality responses",
        "source": "GET /health; /api/v1/products; /api/v1/graph/metrics; /api/v1/benchmarks; /api/v1/quality/summary; /openapi.json",
        "location": "src/api/main.py (FastAPI on 127.0.0.1:8000); underlying verified artifacts and read-back copies",
        "fields": "status; api_version; read_only; official_products; graph_available; discovery_open; products[*]; graph summary; benchmark medians; reconciliation counts",
        "transformation": "Read-only HTTP GET calls to the independent local API; the dashboard renders the returned JSON without substituting values",
        "units": "rows; seconds; ratios; status flags",
        "filters": "Endpoint query parameters only; the API is read-only and rejects non-GET methods",
        "limitations": "Requires the local API process to be running; if it is stopped the page shows an explicit offline message rather than cached or fabricated live status.",
    },
]


def entries_for_page(page: str) -> list[dict[str, Any]]:
    """Return traceability entries for one dashboard page."""
    return [entry for entry in TRACE_ENTRIES if entry["page"] == page]


def to_markdown() -> str:
    """Render the trace registry as the required Markdown document."""
    lines = [
        "# Visualisation Source Trace (T09 / AC09)",
        "",
        "This document maps every dashboard page, KPI, chart and summary block to the",
        "actual verified product or machine-readable report it reads. It is generated",
        "from `src/visualisation/data/source_trace.py`, the same registry used by the",
        "dashboard's per-page **Data source & traceability** section.",
        "",
        "No chart uses synthetic or hard-coded business values. Product tables are loaded",
        "from verified local read-back copies of the four official HDFS products",
        "(`evidence/AC07/readback_copies/`), with SHA-256 file verification, actual row",
        "count comparison and full-row JSON-contract validation before charting.",
        "",
        "## Source-data validation rule",
        "",
        "Before any product-backed chart is rendered, `src/visualisation/data/repository.py`",
        "checks: (1) the local read-back copy exists under `evidence/AC07/readback_copies/<product>/`;",
        "(2) every file hash matches `outputs/products/product_catalog.json`; (3) the observed",
        "Parquet row count equals the catalog `record_count`; (4) the Parquet schema matches",
        "`contracts/<product>.schema.json`; and (5) every row passes `src/products/validate.validate_rows`.",
        "Reports are read as JSON/CSV and missing or invalid files render an explicit error panel",
        "instead of a chart.",
        "",
    ]
    pages = []
    for entry in TRACE_ENTRIES:
        if entry["page"] not in pages:
            pages.append(entry["page"])
    for page in pages:
        lines.append(f"## {page}")
        lines.append("")
        lines.append(
            "| Visualisation / element | Source product or report | Source file / HDFS location | Fields used | Transformation | Units | Filters applied | Data limitations |"
        )
        lines.append("|---|---|---|---|---|---|---|---|")
        for entry in entries_for_page(page):
            cells = [
                entry["visualisation"],
                entry["source"],
                entry["location"],
                entry["fields"],
                entry["transformation"],
                entry["units"],
                entry["filters"],
                entry["limitations"],
            ]
            escaped = [str(cell).replace("|", "\\|").replace("\n", " ") for cell in cells]
            lines.append("| " + " | ".join(escaped) + " |")
        lines.append("")
    lines.extend(
        [
            "## Screenshot and evidence mapping",
            "",
            "- Primary dashboard screenshot: `evidence/AC09/dashboard.png` (Overview).",
            "- Additional page screenshots: `evidence/AC09/page_traffic_analytics.png`,",
            "  `page_streaming_analytics.png`, `page_data_products.png`, `page_quality_performance.png`.",
            "- Startup log: `evidence/AC09/dashboard_startup.log`.",
            "- Dashboard test report: `evidence/AC09/dashboard_test_report.json`.",
            "- Exception / recovery case shown in the dashboard: savepoint `evidence/AC08/recovery/02_savepoint.txt`,",
            "  Kafka outage `04_kafka_outage.txt`, resume `06_resume_from_savepoint.txt` / `07_job_after_resume.txt`,",
            "  duplicate resend `09_duplicate_resend.txt`, consolidated in `evidence/AC08/recovery/recovery_verification.json`.",
            "- Legacy source-to-artifact mapping: `evidence/AC09/visualisation_sources.md`.",
            "- Extension page screenshots (X04): `evidence/extensions/X04/page_mobility_graph_analytics.png`,",
            "  `page_semantic_discovery.png`, `page_api_explorer.png` and the API-offline",
            "  `page_api_explorer_offline.png`; capture metadata in `evidence/extensions/X04/capture_log.json`.",
            "",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--markdown":
        print(to_markdown())
    else:
        print(f"{len(TRACE_ENTRIES)} traceability entries across pages: "
              f"{', '.join(dict.fromkeys(entry['page'] for entry in TRACE_ENTRIES))}")
