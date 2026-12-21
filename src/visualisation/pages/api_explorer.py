"""Page: API Explorer (X03) — developer portal for the read-only FastAPI service."""

from __future__ import annotations

import time
from typing import Any

import pandas as pd
import streamlit as st

from src.visualisation.components.cards import (
    mini_stats_html,
    render_kpi_grid,
    render_status_grid,
)
from src.visualisation.components.layout import (
    callout,
    render_brand_header,
    render_source_caption,
    section_header,
)
from src.visualisation.components.tables import badge, esc, raw, render_panel, render_table_panel, table_html
from src.visualisation.data.api_client import (
    API_START_COMMAND,
    ApiServiceError,
    api_base_url,
    api_get,
    get_health,
)

from .common import hidden_native_dataframe

_PAGE = "API Explorer"

API_ENDPOINTS: list[tuple[str, str]] = [
    ("/health", "Service status, read-only flag and extension availability"),
    ("/api/v1/catalog", "Full product catalogue with validation results"),
    ("/api/v1/products", "Summary of the four official T07 products"),
    ("/api/v1/products/{product_name}", "Product catalogue entry plus JSON Schema contract"),
    ("/api/v1/products/{product_name}/sample", "Validated sample rows (limit 1-100)"),
    ("/api/v1/traffic/hourly", "traffic_hourly_v1 with date, road, direction and hour filters + pagination"),
    ("/api/v1/streaming/windows", "traffic_window_metrics_v1 historical replay windows + pagination"),
    ("/api/v1/quality/summary", "Recorded data-quality and reconciliation report"),
    ("/api/v1/benchmarks", "Recorded CSV/Parquet and partitioning benchmark results"),
    ("/api/v1/graph/zones", "X01 zone metrics with community/degree filters and sorting"),
    ("/api/v1/graph/edges", "X01 directed edges with zone/trip filters and sorting"),
    ("/api/v1/graph/metrics", "X01 summary and methodology metadata"),
    ("/api/v1/discovery/search", "X02 semantic search with category/product filters"),
]

_TAG_ORDER = ["health", "catalogue", "products", "analytics", "graph", "discovery"]
_TAG_LABELS = {
    "health": "Health",
    "catalogue": "Product catalogue",
    "products": "Product data",
    "analytics": "Traffic, streaming, quality & benchmarks",
    "graph": "Mobility graph (X01)",
    "discovery": "Semantic discovery (X02)",
}


def _api_offline(message: str) -> None:
    callout(
        "<strong>REST API offline</strong><br/>"
        f"{esc(message)}<br/>Start the read-only API with "
        f"<code>{esc(API_START_COMMAND)}</code> and reload this page. "
        "Pages 1–5 of this dashboard remain fully functional without the API; the documented "
        "endpoint catalogue below is the static fallback.",
        kind="warn",
        title="Read-only API unavailable",
        icon="alert",
    )


def _timed_get(path: str, params: dict[str, Any] | None = None) -> tuple[dict[str, Any], float]:
    started = time.perf_counter()
    response = api_get(path, params=params)
    return response, (time.perf_counter() - started) * 1000.0


def _method_badge(method: str) -> Any:
    upper = method.upper()
    kind = "ok" if upper == "GET" else "warn"
    return raw(f'<span class="sctp-api-method sctp-api-method-{esc(upper.lower())}">{esc(upper)}</span>')


def page_api_explorer() -> None:
    render_brand_header(
        _PAGE,
        "Developer Operations Console · X03 independent read-only FastAPI service: health, catalogue, analytics, graph and discovery endpoints",
    )
    base = api_base_url()
    st.markdown(
        f"Read-only REST API at `{base}`. Interactive docs: "
        f"[Swagger UI]({base}/docs) · [OpenAPI JSON]({base}/openapi.json) · "
        f"[ReDoc]({base}/redoc). Every endpoint is GET-only; write methods return a structured 405 error."
    )

    try:
        health = get_health()
    except ApiServiceError as exc:
        _api_offline(str(exc))
        fallback_frame = pd.DataFrame(
            [
                {
                    "Method": "GET",
                    "Endpoint": path,
                    "Tag": "documented",
                    "Summary": purpose,
                    "Parameters": "",
                }
                for path, purpose in API_ENDPOINTS
            ]
        )
        hidden_native_dataframe(fallback_frame, "api_catalogue")
        section_header(
            "Documented endpoint catalogue",
            "Static fallback — live OpenAPI schema is unavailable while the API is offline",
            kicker="ENDPOINT REFERENCE",
        )
        fallback_rows = [[_method_badge("GET"), raw(f'<span class="mono">{esc(path)}</span>'), purpose] for path, purpose in API_ENDPOINTS]
        render_table_panel(
            title="Read-only REST endpoints",
            kicker="13 DOCUMENTED ENDPOINTS",
            subtitle="Every endpoint is GET-only by service contract",
            headers=["Method", "Endpoint", "Purpose"],
            rows=fallback_rows,
            aligns=["center", "left", "left"],
            compact=True,
            min_width=820,
            source="src/api/main.py · static endpoint fallback",
            tone="cyan",
        )
        st.markdown("**Start the read-only API**")
        st.code(API_START_COMMAND, language="powershell")
        return

    data = health["data"]
    health_ok = str(data.get("status", "")).lower() in {"ok", "healthy"}
    render_status_grid(
        [
            {
                "title": "Read-only API service",
                "subtitle": f"{base} · FastAPI · GET-only contract",
                "icon": "api",
                "accent": "teal" if health_ok else "amber",
                "status": str(data.get("status", "unknown")).upper(),
                "status_kind": "ok" if health_ok else "warn",
                "lines": [
                    ("API version", data.get("api_version")),
                    ("Service version", data.get("version")),
                    ("Read-only enforced", str(data.get("read_only"))),
                    ("Official T07 products", str(data.get("official_products"))),
                ],
                "foot": "Every non-GET method returns a structured HTTP 405 response.",
            },
            {
                "title": "Process state",
                "subtitle": "Live /health response from the running service process",
                "icon": "shield",
                "accent": "cyan",
                "status": "Online",
                "status_kind": "ok",
                "lines": [
                    ("Project root present", str(data.get("project_root_present"))),
                    ("Discovery manifest", "Present" if data.get("discovery_manifest_present") else "Missing"),
                    ("Discovery index open", str(data.get("discovery_open"))),
                    ("Base URL", base.replace("http://", "")),
                ],
                "foot": "No live Spark, Kafka or Flink service state is inferred from this endpoint.",
            },
            {
                "title": "Extension availability",
                "subtitle": "X01 graph and X02 discovery artifacts",
                "icon": "layers",
                "accent": "violet",
                "status": "Graph ready" if data.get("graph_available") else "Graph unavailable",
                "status_kind": "ok" if data.get("graph_available") else "warn",
                "lines": [
                    ("Graph available", str(data.get("graph_available"))),
                    ("Discovery manifest", str(data.get("discovery_manifest_present"))),
                    ("Discovery open", str(data.get("discovery_open"))),
                    ("Official products", str(data.get("official_products"))),
                ],
                "foot": "Discovery opens lazily on the first search query inside the API process.",
            },
        ],
        cols=3,
    )

    primary = [
        {
            "label": "API status",
            "value": data["status"].upper(),
            "description": "Live /health status from the read-only service",
            "icon": "activity",
            "accent": "teal" if health_ok else "amber",
            "status": "Online" if health_ok else "Check service",
            "status_kind": "ok" if health_ok else "warn",
        },
        {
            "label": "API version",
            "value": data["api_version"],
            "description": "Versioned /api/v1 route surface",
            "icon": "api",
            "accent": "cyan",
            "status": "Versioned",
            "status_kind": "info",
        },
        {
            "label": "Read-only",
            "value": "True" if data["read_only"] else "False",
            "description": "Write methods are rejected with HTTP 405",
            "icon": "shield",
            "accent": "teal",
            "status": "Enforced",
            "status_kind": "ok",
        },
        {
            "label": "Official products",
            "value": f"{data['official_products']}",
            "description": "Official T07 products exposed by the catalogue API",
            "icon": "package",
            "accent": "blue",
            "status": "T07",
            "status_kind": "info",
        },
        {
            "label": "Graph available",
            "value": "True" if data["graph_available"] else "False",
            "description": "X01 mobility graph endpoints available to the API",
            "icon": "graph",
            "accent": "violet",
            "status": "X01",
            "status_kind": "info",
        },
    ]
    render_kpi_grid(primary, hidden_native_key="sctp_native_api_health", cols=5)
    runtime = [
        {
            "label": "Discovery manifest",
            "value": "Present" if data["discovery_manifest_present"] else "Missing",
            "description": "Index manifest visible to the API process",
            "icon": "file",
            "accent": "violet",
            "status": "X02",
            "status_kind": "info",
        },
        {
            "label": "Discovery index open",
            "value": "True" if data["discovery_open"] else "False",
            "description": "Whether the API has lazy-opened the local Qdrant client yet",
            "icon": "database",
            "accent": "amber",
            "status": "Lazy open",
            "status_kind": "info",
        },
        {
            "label": "Service version",
            "value": data["version"],
            "description": "Application package version reported by /health",
            "icon": "cpu",
            "accent": "cyan",
            "status": "Recorded",
            "status_kind": "info",
        },
        {
            "label": "Project root",
            "value": "Present" if data["project_root_present"] else "Missing",
            "description": "Verified project root available to the API process",
            "icon": "folder",
            "accent": "blue",
            "status": "Local",
            "status_kind": "info",
        },
        {
            "label": "Base URL",
            "value": base.replace("http://", ""),
            "description": "Local host-bound read-only API address",
            "icon": "link",
            "accent": "teal",
            "status": "Localhost",
            "status_kind": "info",
        },
    ]
    render_kpi_grid(runtime, hidden_native_key="sctp_native_api_runtime", cols=5)
    render_source_caption(f"GET {base}/health")
    if not data.get("discovery_open") and data.get("discovery_manifest_present"):
        callout(
            "<strong>Health field semantics:</strong> <code>discovery_open</code> is false until the "
            "API process lazy-opens its local Qdrant client on the first discovery search. A present "
            "manifest confirms the index artifact is available; the dashboard never opens that database.",
            kind="note",
            title="Reading discovery_open correctly",
            icon="shield",
        )

    openapi: dict[str, Any] | None = None
    try:
        openapi, openapi_ms = _timed_get("/openapi.json")
    except ApiServiceError as exc:
        callout(f"OpenAPI definition unavailable: {exc}", kind="warn")

    section_header(
        "Endpoint catalogue",
        "Categorized catalogue generated from the live FastAPI OpenAPI schema — never a hand-written copy",
        kicker="API REFERENCE",
        right=badge("GET-only", "ok"),
    )
    if openapi:
        info = openapi.get("info", {})
        operation_rows: list[dict[str, Any]] = []
        grouped: dict[str, list[dict[str, Any]]] = {}
        for path, methods in sorted(openapi.get("paths", {}).items()):
            for method, operation in methods.items():
                if not isinstance(operation, dict):
                    continue
                op_parameters = operation.get("parameters", [])
                parameter_labels = []
                for parameter in op_parameters:
                    if isinstance(parameter, dict):
                        required_note = ", required" if parameter.get("required") else ""
                        parameter_labels.append(
                            f"{parameter.get('name', '')} ({parameter.get('in', '')}{required_note})"
                        )
                tags = operation.get("tags") or ["other"]
                row = {
                    "Method": method.upper(),
                    "Endpoint": path,
                    "Tag": ", ".join(tags),
                    "Summary": operation.get("summary") or operation.get("description") or "",
                    "Parameters": "; ".join(parameter_labels),
                }
                operation_rows.append(row)
                grouped.setdefault(str(tags[0]), []).append(row)
        callout(
            f"<strong>Live OpenAPI definition loaded</strong> from <code>GET {esc(base)}/openapi.json</code> · "
            f"{esc(str(info.get('title', 'FastAPI')))} v{esc(str(info.get('version', 'n/a')))} · OpenAPI "
            f"{esc(str(openapi.get('openapi', 'n/a')))} · {len(openapi.get('paths', {}))} paths / "
            f"{len(operation_rows)} operations. The catalogue below is generated from the running "
            "FastAPI schema, not a hand-written copy.",
            kind="ok",
            title="Live schema connected",
            icon="check",
        )
        render_source_caption(
            f"GET {base}/openapi.json · live FastAPI OpenAPI schema · response in {openapi_ms:.1f} ms"
        )
        hidden_native_dataframe(pd.DataFrame(operation_rows), "api_catalogue")

        tag_sequence = [tag for tag in _TAG_ORDER if tag in grouped] + sorted(
            tag for tag in grouped if tag not in _TAG_ORDER
        )
        for tag in tag_sequence:
            tag_rows = grouped[tag]
            rows_html = []
            for row in tag_rows:
                rows_html.append(
                    [
                        _method_badge(row["Method"]),
                        raw(f'<span class="mono sctp-endpoint-path">{esc(row["Endpoint"])}</span>'),
                        row["Summary"],
                        row["Parameters"] or "—",
                    ]
                )
            render_panel(
                title=_TAG_LABELS.get(tag, tag.replace("_", " ").title()),
                kicker=f"/{tag.upper()} · {len(tag_rows)} OPERATIONS",
                subtitle=f"Live OpenAPI operations tagged '{tag}' with parameters",
                body=table_html(
                    ["Method", "Endpoint", "Summary", "Parameters"],
                    rows_html,
                    aligns=["center", "left", "left", "left"],
                    compact=True,
                    min_width=860,
                ),
                right=badge(f"{len(tag_rows)} endpoints", "info"),
                tone="cyan",
            )
    else:
        fallback_frame = pd.DataFrame(
            [
                {
                    "Method": "GET",
                    "Endpoint": path,
                    "Tag": "documented",
                    "Summary": purpose,
                    "Parameters": "",
                }
                for path, purpose in API_ENDPOINTS
            ]
        )
        hidden_native_dataframe(fallback_frame, "api_catalogue")
        fallback_rows = [[_method_badge("GET"), raw(f'<span class="mono">{esc(path)}</span>'), purpose] for path, purpose in API_ENDPOINTS]
        render_panel(
            title="Documented endpoint catalogue (static fallback)",
            kicker="13 DOCUMENTED ENDPOINTS",
            subtitle="OpenAPI schema unavailable; documented read-only endpoints shown",
            body=table_html(
                ["Method", "Endpoint", "Purpose"],
                fallback_rows,
                aligns=["center", "left", "left"],
                compact=True,
                min_width=820,
            ),
            tone="amber",
        )

    # ------------------------------------------------------------------
    # Live responses from the local service
    # ------------------------------------------------------------------
    section_header(
        "Live responses from the local service",
        "Actual JSON returned by the running read-only API — timing is measured for this page load",
        kicker="LIVE API RESPONSES",
        right=badge("Read-only calls · no writes", "ok"),
    )
    try:
        products, products_ms = _timed_get("/api/v1/products")
        product_rows = [
            [
                raw(f'<span class="mono">{esc(item["name"])}</span>'),
                str(item["version"]),
                f"{int(item['row_count']):,}",
                badge("PASSED" if item["validation_passed"] else "FAILED", "ok" if item["validation_passed"] else "danger"),
                raw(f'<span class="mono">{esc(item["hdfs_path"])}</span>'),
            ]
            for item in products["data"]
        ]
        render_table_panel(
            title="Products — GET /api/v1/products",
            kicker="LIVE RESPONSE",
            subtitle=f"Response received in {products_ms:.1f} ms · {len(product_rows)} official T07 products",
            headers=["Product", "Version", "Rows", "Validation passed", "HDFS path"],
            rows=product_rows,
            aligns=["left", "center", "right", "center", "left"],
            compact=True,
            min_width=820,
            source=f"GET {base}/api/v1/products",
            tone="teal",
        )
    except (ApiServiceError, KeyError) as exc:
        callout(f"Product endpoint failed: {exc}", kind="warn")

    try:
        graph_response, graph_ms = _timed_get("/api/v1/graph/metrics")
        graph = graph_response["data"]["summary"]
        render_kpi_grid(
            [
                {
                    "label": "Graph nodes",
                    "value": f"{int(graph['node_count']):,}",
                    "description": f"GET /api/v1/graph/metrics · {graph_ms:.1f} ms",
                    "icon": "graph",
                    "accent": "cyan",
                    "status": "X01",
                    "status_kind": "info",
                },
                {
                    "label": "Graph edges",
                    "value": f"{int(graph['edge_count']):,}",
                    "description": "Directed origin → destination zone edges",
                    "icon": "link",
                    "accent": "teal",
                    "status": "Recorded",
                    "status_kind": "info",
                },
                {
                    "label": "Graph trips",
                    "value": f"{int(graph['represented_trips']):,}",
                    "description": "Accepted trips represented by edge weights",
                    "icon": "taxi",
                    "accent": "blue",
                    "status": "Recorded",
                    "status_kind": "info",
                },
                {
                    "label": "Graph communities",
                    "value": f"{int(graph['community_count'])}",
                    "description": f"Modularity {float(graph['modularity']):.4f}",
                    "icon": "layers",
                    "accent": "violet",
                    "status": "Louvain",
                    "status_kind": "info",
                },
                {
                    "label": "Graph checks",
                    "value": "Passed" if graph["all_checks_passed"] else "Failed",
                    "description": "All recorded graph verification checks",
                    "icon": "check",
                    "accent": "teal" if graph["all_checks_passed"] else "amber",
                    "status": "Verified" if graph["all_checks_passed"] else "Check",
                    "status_kind": "ok" if graph["all_checks_passed"] else "warn",
                },
            ],
            cols=5,
        )
        render_source_caption(f"GET {base}/api/v1/graph/metrics · response in {graph_ms:.1f} ms")
    except (ApiServiceError, KeyError) as exc:
        callout(f"Graph endpoint failed: {exc}", kind="warn")

    try:
        benchmarks_response, bench_ms = _timed_get("/api/v1/benchmarks")
        benchmarks = benchmarks_response["data"]
        stats = benchmarks["statistics"]
        partitioned_key = (
            "B_partitioned_vs_unpartitioned/partitioned_parquet"
            if "B_partitioned_vs_unpartitioned/partitioned_parquet" in stats
            else "B_partitioning/partitioned"
        )
        unpartitioned_key = (
            "B_partitioned_vs_unpartitioned/unpartitioned_parquet"
            if "B_partitioned_vs_unpartitioned/unpartitioned_parquet" in stats
            else "B_partitioning/unpartitioned"
        )
        render_kpi_grid(
            [
                {
                    "label": "CSV median",
                    "value": f"{stats['A_csv_vs_parquet/csv']['median_seconds']:.3f} s",
                    "description": f"GET /api/v1/benchmarks · {bench_ms:.1f} ms",
                    "icon": "file",
                    "accent": "amber",
                    "status": "Recorded",
                    "status_kind": "info",
                },
                {
                    "label": "Parquet median",
                    "value": f"{stats['A_csv_vs_parquet/parquet']['median_seconds']:.3f} s",
                    "description": "Columnar Parquet read median",
                    "icon": "database",
                    "accent": "cyan",
                    "status": "Recorded",
                    "status_kind": "info",
                },
                {
                    "label": "Partitioned median",
                    "value": f"{stats[partitioned_key]['median_seconds']:.3f} s",
                    "description": "Partitioned Parquet selective predicate",
                    "icon": "package",
                    "accent": "blue",
                    "status": "Recorded",
                    "status_kind": "info",
                },
                {
                    "label": "Unpartitioned median",
                    "value": f"{stats[unpartitioned_key]['median_seconds']:.3f} s",
                    "description": "Unpartitioned Parquet selective predicate",
                    "icon": "gauge",
                    "accent": "violet",
                    "status": "Recorded",
                    "status_kind": "info",
                },
                {
                    "label": "Benchmark rows",
                    "value": f"{int(benchmarks['dataset']['rows']):,}",
                    "description": f"Subset {benchmarks['dataset']['subset_start_date']} → {benchmarks['dataset']['subset_end_date_exclusive']}",
                    "icon": "layers",
                    "accent": "teal",
                    "status": "TLC subset",
                    "status_kind": "info",
                },
            ],
            cols=5,
        )
        render_source_caption(f"GET {base}/api/v1/benchmarks · response in {bench_ms:.1f} ms")
    except (ApiServiceError, KeyError) as exc:
        callout(f"Benchmark endpoint failed: {exc}", kind="warn")

    try:
        quality_response, quality_ms = _timed_get("/api/v1/quality/summary")
        quality = quality_response["data"]
        render_kpi_grid(
            [
                {
                    "label": "TLC accepted",
                    "value": f"{int(quality['tlc']['accepted_rows']):,}",
                    "description": f"GET /api/v1/quality/summary · {quality_ms:.1f} ms",
                    "icon": "taxi",
                    "accent": "teal",
                    "status": "Accepted",
                    "status_kind": "ok",
                },
                {
                    "label": "TLC quarantined",
                    "value": f"{int(quality['tlc']['quarantined_rows']):,}",
                    "description": "Rows failing TLC quarantine rules",
                    "icon": "alert",
                    "accent": "amber",
                    "status": "Quarantined",
                    "status_kind": "warn",
                },
                {
                    "label": "TLC duplicates",
                    "value": f"{int(quality['tlc']['duplicate_rows']):,}",
                    "description": "Duplicate composite business keys",
                    "icon": "layers",
                    "accent": "violet",
                    "status": "Deduplicated",
                    "status_kind": "info",
                },
                {
                    "label": "UCI accepted",
                    "value": f"{int(quality['uci']['accepted_rows']):,}",
                    "description": "Accepted I-94 westbound road-hours",
                    "icon": "road",
                    "accent": "cyan",
                    "status": "Accepted",
                    "status_kind": "ok",
                },
                {
                    "label": "Weather rows",
                    "value": f"{int(quality['weather']['accepted_rows']):,}",
                    "description": "Open-Meteo reanalysis rows profiled separately",
                    "icon": "cloud",
                    "accent": "blue",
                    "status": "Profiled",
                    "status_kind": "info",
                },
            ],
            cols=5,
        )
        render_source_caption(f"GET {base}/api/v1/quality/summary · response in {quality_ms:.1f} ms")
    except (ApiServiceError, KeyError) as exc:
        callout(f"Quality endpoint failed: {exc}", kind="warn")

    section_header(
        "Example requests",
        "Copy-ready read-only requests against the local service",
        kicker="DEVELOPER QUICKSTART",
    )
    left, right = st.columns([1.25, 1])
    with left:
        st.code(
            "\n".join(
                [
                    f"curl {base}/health",
                    f"curl \"{base}/api/v1/products/traffic_hourly_v1/sample?limit=3\"",
                    f"curl \"{base}/api/v1/traffic/hourly?start_date=2018-01-01&end_date=2018-01-01&page_size=5\"",
                    f"curl \"{base}/api/v1/graph/zones?sort=pagerank&order=desc&page_size=5\"",
                    f"curl \"{base}/api/v1/discovery/search?q=five-minute%20streaming%20windows&top_k=5\"",
                ]
            ),
            language="bash",
        )
    with right:
        render_panel(
            title="Response conventions",
            kicker="STATUS & TIMING",
            body=mini_stats_html(
                [
                    ("Service status", str(data.get("status", "unknown")).upper()),
                    ("OpenAPI fetch", f"{openapi_ms:.1f} ms" if openapi else "unavailable"),
                    ("Write methods", "HTTP 405 structured error"),
                    ("Base URL", base),
                ]
            )
            + "<p style=\"margin:8px 0 0;color:var(--sctp-text-soft);font-size:0.74rem;line-height:1.55\">"
            "Read-only responses are JSON; list endpoints expose pagination parameters. The console "
            "never calls write endpoints and never starts the API or pipeline services.</p>",
            tone="violet",
        )

    with st.expander("Raw /health response", expanded=False):
        st.json(health)
    with st.expander("OpenAPI document (live FastAPI schema)", expanded=False):
        if openapi:
            st.caption(
                f"Title: {openapi['info']['title']} · version {openapi['info']['version']} · "
                f"OpenAPI {openapi.get('openapi', 'n/a')}"
            )
            components = openapi.get("components", {})
            st.json(
                {
                    "openapi": openapi.get("openapi"),
                    "info": openapi.get("info", {}),
                    "paths": sorted(openapi.get("paths", {}).keys()),
                    "component_schemas": sorted(
                        (components.get("schemas") or {}).keys() if isinstance(components, dict) else []
                    ),
                }
            )
        else:
            callout(
                "OpenAPI document unavailable while the API was offline; the documented endpoint "
                "catalogue above is the static fallback.",
                kind="warn",
            )
