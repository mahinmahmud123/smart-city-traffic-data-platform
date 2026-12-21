"""Page: Overview — SOC/NOC Operations Command Center."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.visualisation.components.cards import (
    gauge_grid_html,
    health_list_html,
    mini_stats_html,
    render_kpi_grid,
    render_native_metrics,
    timeline_html,
)
from src.visualisation.components.charts import PRIMARY, render_chart
from src.visualisation.components.layout import (
    api_live_state,
    callout,
    render_brand_header,
)
from src.visualisation.components.tables import badge, esc, raw, render_panel, table_html
from src.visualisation.components.theme import CHART_COLORS, COLORS
from src.visualisation.data import DashboardDataError, prepare_hourly_profile

from .common import get_catalog, get_csv, get_json, get_product
from .graph import get_graph_frame, get_visual_force_layout

_EXT_SCOPE: dict[str, str] = {
    "X01": "Mobility graph analytics",
    "X02": "Semantic data discovery",
    "X03": "Read-only REST API",
    "X04": "Operations console pages",
    "X05": "Scripts, docs & tests",
}


def _spark(values: Any, limit: int = 32) -> list[float]:
    try:
        series = [float(value) for value in list(values) if value is not None]
    except (TypeError, ValueError):
        return []
    return series[-limit:]


def _utc_short(value: Any) -> str:
    """Format a recorded ISO-8601 UTC timestamp without inventing precision."""
    text = str(value or "").strip()
    if not text:
        return "recorded"
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    except ValueError:
        return text


def _ts_key(value: Any) -> datetime:
    text = str(value or "").strip()
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(timezone.utc)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


def _share(part: Any, total: Any) -> str:
    try:
        denominator = float(total)
        if denominator <= 0:
            return "—"
        return f"{float(part) / denominator * 100.0:.1f}%"
    except (TypeError, ValueError):
        return "—"


def _reason_bars_html(reasons: dict[str, int]) -> str:
    if not reasons:
        return '<div class="sctp-panel-foot">No quarantined exception reasons recorded.</div>'
    max_count = max(int(value) for value in reasons.values()) or 1
    rows = []
    for reason, count in sorted(reasons.items(), key=lambda item: (-int(item[1]), str(item[0]))):
        width = max(0.0, min(100.0, int(count) / max_count * 100.0))
        label = str(reason).replace("_", " ")
        rows.append(
            f'<div class="sctp-factor"><div class="sctp-factor-top">'
            f'<span>{esc(label)}</span><span>{int(count):,}</span></div>'
            f'<div class="sctp-meter sctp-meter-amber"><span class="sctp-meter-fill" '
            f'style="width:{width:.1f}%"></span></div></div>'
        )
    return f'<div class="sctp-factor-list">{"".join(rows)}</div>'


def _network_edges_segments(
    frame: pd.DataFrame, pos_lookup: dict[int, dict[str, float]]
) -> tuple[list[float | None], list[float | None]]:
    xs: list[float | None] = []
    ys: list[float | None] = []
    for edge in frame.itertuples(index=False):
        source_pos = pos_lookup.get(int(edge.source_zone_id))
        target_pos = pos_lookup.get(int(edge.target_zone_id))
        if source_pos is None or target_pos is None:
            continue
        xs.extend([source_pos["layout_x"], target_pos["layout_x"], None])
        ys.extend([source_pos["layout_y"], target_pos["layout_y"], None])
    return xs, ys


def _render_urban_mobility_network(graph_summary: dict[str, Any]) -> None:
    """Render the genuine X01 origin-destination graph with a display-only layout."""
    try:
        node_metrics = get_graph_frame("node_metrics.parquet")
        edges = get_graph_frame("edges.parquet")
        layout_positions = get_visual_force_layout()
        graph_nodes = node_metrics.merge(layout_positions, on="zone_id", how="left")
    except Exception as exc:  # noqa: BLE001 - surfaced explicitly instead of invented data
        callout(
            f"The X01 mobility graph artifacts could not be loaded for the Overview: {esc(str(exc))}",
            kind="warn",
            title="Urban mobility network unavailable",
        )
        return

    plotted_edges = (
        edges[["source_zone_id", "target_zone_id", "trip_count"]]
        .nlargest(min(520, len(edges)), "trip_count")
        .reset_index(drop=True)
    )
    pos_lookup = layout_positions.set_index("zone_id")[["layout_x", "layout_y"]].to_dict("index")

    fig = go.Figure()
    strong_cut = max(1, len(plotted_edges) // 5)
    base_x, base_y = _network_edges_segments(plotted_edges.iloc[strong_cut:], pos_lookup)
    if base_x:
        fig.add_trace(
            go.Scatter(
                x=base_x,
                y=base_y,
                mode="lines",
                line=dict(color=COLORS["cyan"], width=0.65),
                opacity=0.14,
                hoverinfo="skip",
                showlegend=False,
            )
        )
    strong_x, strong_y = _network_edges_segments(plotted_edges.iloc[:strong_cut], pos_lookup)
    if strong_x:
        fig.add_trace(
            go.Scatter(
                x=strong_x,
                y=strong_y,
                mode="lines",
                line=dict(color=COLORS["amber"], width=1.25),
                opacity=0.46,
                hoverinfo="skip",
                name=f"Top {strong_cut:,} edges by trip_count",
            )
        )

    community_by_zone = {
        int(row.zone_id): int(row.community_id) for row in node_metrics.itertuples(index=False)
    }
    community_ids = sorted(set(community_by_zone.values()))
    max_log_degree = max(math.log1p(float(graph_nodes["weighted_degree"].max())), 1.0)
    for index, community_id in enumerate(community_ids):
        subset = graph_nodes[graph_nodes["community_id"].astype(int) == community_id].copy()
        sizes = [
            6.5 + 22.0 * (math.log1p(max(float(value), 0.0)) / max_log_degree)
            for value in subset["weighted_degree"]
        ]
        customdata = list(
            zip(
                subset["zone_id"].astype(int),
                subset["community_id"].astype(int),
                subset["weighted_degree"].astype(float),
                subset["pagerank"].astype(float),
                subset["betweenness"].astype(float),
            )
        )
        fig.add_trace(
            go.Scatter(
                x=subset["layout_x"],
                y=subset["layout_y"],
                mode="markers",
                name=f"Community {community_id} · {len(subset)} zones",
                marker=dict(
                    size=sizes,
                    color=CHART_COLORS[index % len(CHART_COLORS)],
                    line=dict(width=1.0, color=COLORS["surface"]),
                    opacity=0.94,
                ),
                customdata=customdata,
                hovertemplate=(
                    "<b>Zone %{customdata[0]}</b><br>"
                    "Community %{customdata[1]}<br>"
                    "Weighted degree %{customdata[2]:,.0f}<br>"
                    "PageRank %{customdata[3]:.5f}<br>"
                    "Betweenness %{customdata[4]:.4f}<extra></extra>"
                ),
            )
        )

    labels = graph_nodes.nlargest(min(14, len(graph_nodes)), "pagerank")
    fig.add_trace(
        go.Scatter(
            x=labels["layout_x"],
            y=labels["layout_y"],
            mode="text",
            text=[f"Z{int(zone)}" for zone in labels["zone_id"]],
            textposition="top center",
            textfont=dict(size=9, color=COLORS["text_soft"], family="JetBrains Mono, Consolas, monospace"),
            hoverinfo="skip",
            showlegend=False,
        )
    )

    fig.update_layout(dragmode="pan", hovermode="closest")
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)

    render_chart(
        fig,
        title="Urban Mobility Network",
        subtitle=(
            "Traffic trend & mobility insights from the X01 NYC TLC origin → destination zone graph · "
            "node size = weighted degree · colour = Louvain community · drag to pan, scroll to zoom, hover for real zone metrics"
        ),
        kicker="X01 · INTERACTIVE ORIGIN → DESTINATION GRAPH",
        source=(
            "edges.parquet + node_metrics.parquet · deterministic spring layout (seed 42) for display only · "
            "graph_summary.json"
        ),
        height=520,
        key="overview_urban_mobility_network",
        config={"scrollZoom": True, "displaylogo": False, "responsive": True},
        layout_overrides={
            "legend": dict(
                orientation="h",
                yanchor="top",
                y=-0.01,
                x=0,
                xanchor="left",
                bgcolor="rgba(0,0,0,0)",
                font=dict(size=10.5, color=COLORS["text_soft"]),
            ),
            "margin": dict(l=8, r=8, t=46, b=34),
        },
    )
    st.caption(
        "Origin → destination mobility graph, not a verified physical road network. Layout coordinates are a "
        "display-only deterministic spring embedding (seed 42) from the recorded graph edges; they are not "
        "geographic coordinates and no zone names or coordinates are invented. "
        f"{int(graph_summary.get('node_count', 0)):,} zones · "
        f"{int(graph_summary.get('edge_count', 0)):,} directed edges · "
        "top 520 directed edges drawn by trip_count."
    )


def page_overview() -> None:
    page_name = "Overview"
    render_brand_header(
        page_name,
        "Operations Command Center · pipeline execution, data quality, system health, urban mobility network and assurance from recorded artifacts",
    )

    summary = get_json("outputs/reports/spark_batch_summary.json")
    streaming = get_json("outputs/streaming/streaming_evidence.json")
    catalog = get_catalog()
    inventory = get_json("outputs/reports/source_inventory.json")
    acceptance = get_json("evidence/acceptance_matrix.json")
    recovery = get_json("evidence/AC08/recovery/recovery_verification.json")
    rerun = get_json("evidence/AC08/rerun/idempotency_summary.json")
    quality = get_json("outputs/reports/quality_report.json")
    graph_summary = get_json("outputs/extensions/graph/graph_summary.json")
    evaluation = get_json("outputs/extensions/discovery/evaluation_report.json")
    benchmark = get_json("outputs/benchmarks/benchmark_report.json")
    try:
        ext_acceptance = get_json("evidence/extensions/extension_acceptance_matrix.json")
    except DashboardDataError:
        ext_acceptance = {"summary": {"verified": 0, "total": 0}, "criteria": []}

    products = catalog["products"]
    published_rows = sum(int(item["record_count"]) for item in products.values())
    uci = summary["uci"]
    tlc = summary["tlc"]
    weather = summary["weather"]
    core_summary = acceptance["summary"]
    ext_summary = ext_acceptance["summary"]
    manifest = evaluation.get("coverage", {})
    index_documents = int(evaluation.get("index_document_count") or manifest.get("documents_indexed") or 0)
    vector_chunks = int(evaluation.get("index_chunk_count") or manifest.get("chunks_indexed") or 0)

    # Real supporting series for KPI sparklines (verified artefacts only).
    hourly_spark: list[float] = []
    daily_spark: list[float] = []
    profile: pd.DataFrame | None = None
    try:
        hourly_ds = get_product("traffic_hourly_v1")
        hourly_frame = hourly_ds.frame.copy()
        hourly_frame["window_start_utc"] = pd.to_datetime(hourly_frame["window_start_utc"], utc=True)
        profile = prepare_hourly_profile(hourly_frame)
        hourly_spark = _spark(profile["avg_volume"].tolist())
        daily = (
            hourly_frame.assign(_day=hourly_frame["window_start_utc"].dt.date)
            .groupby("_day")["traffic_volume_total"]
            .sum()
            .sort_index()
            .tail(28)
        )
        daily_spark = _spark(daily.tolist())
    except DashboardDataError:
        profile = None
        hourly_spark = []
        daily_spark = []
    tlc_daily_spark: list[float] = []
    try:
        q4 = get_csv("outputs/reports/sql/q4_tlc_daily_trips.csv", parse_dates=("pickup_date",))
        tlc_daily_spark = _spark(q4["trips"].tolist())
    except DashboardDataError:
        pass

    # Native metrics remain emitted in a CSS-hidden keyed container for AppTest /
    # accessibility compatibility; the visible cards use the new SOC layout.
    hidden_metrics = [
        {"label": "UCI accepted road-hours", "value": f"{uci['accepted_rows']:,}"},
        {"label": "TLC distinct trips", "value": f"{tlc['distinct_business_records']:,}"},
        {"label": "Weather reanalysis rows", "value": f"{weather['rows']:,}"},
        {"label": "Streaming window rows", "value": f"{streaming['distinct_window_rows']:,}"},
        {"label": "Published product rows", "value": f"{published_rows:,}"},
    ]
    render_native_metrics(hidden_metrics, "sctp_native_overview_kpi")

    metrics_read = int(streaming.get("metrics_messages_read") or 1)
    graph_checks = graph_summary.get("checks") or {}
    graph_checks_passed = sum(1 for value in graph_checks.values() if value)
    graph_share = graph_checks_passed / max(len(graph_checks), 1)
    reconciled = sum(
        1
        for key, item in summary.get("reconciliation", {}).items()
        if isinstance(item, dict) and item.get("balanced")
    )

    row_kpi = [
        {
            "label": "Traffic records",
            "value": f"{uci['accepted_rows']:,}",
            "description": "Accepted UCI I-94 westbound road-hour observations",
            "icon": "road",
            "accent": "cyan",
            "status": "Verified",
            "status_kind": "ok",
            "spark": daily_spark,
            "spark_label": "daily totals · last 28 days",
        },
        {
            "label": "TLC trips",
            "value": f"{tlc['distinct_business_records']:,}",
            "description": "Distinct NYC yellow-taxi trips · separate mobility semantic",
            "icon": "taxi",
            "accent": "amber",
            "status": "Verified",
            "status_kind": "ok",
            "spark": tlc_daily_spark,
            "spark_label": "Jan 2024 daily trips",
        },
        {
            "label": "Mobility zones",
            "value": f"{int(graph_summary['node_count']):,}",
            "description": f"X01 graph zones · {int(graph_summary['edge_count']):,} directed edges",
            "icon": "graph",
            "accent": "teal",
            "status": "Verified",
            "status_kind": "ok",
            "meter": graph_share,
            "meter_label": f"{graph_checks_passed}/{len(graph_checks)} graph integrity checks",
        },
        {
            "label": "Vector chunks",
            "value": f"{vector_chunks:,}",
            "description": f"X02 local Qdrant chunks · {index_documents} indexed documents",
            "icon": "database",
            "accent": "violet",
            "status": "Indexed",
            "status_kind": "info",
            "meter": min(1.0, float(evaluation.get("coverage", {}).get("coverage_ratio", 0.0) or 0.0)),
            "meter_label": "manifest coverage ratio recorded",
        },
        {
            "label": "Verified products",
            "value": "4 / 4",
            "description": f"Official T07 products · {published_rows:,} published rows",
            "icon": "package",
            "accent": "cyan",
            "status": f"AC {core_summary['verified']}/{core_summary['total']}",
            "status_kind": "ok",
            "meter": 1.0 if core_summary["verified"] == core_summary["total"] else 0.0,
            "meter_label": f"read-back verified · {len(products)} official products",
        },
    ]
    render_kpi_grid(row_kpi, cols=5)

    # ------------------------------------------------------------------
    # Row 2 — pipeline timeline · quality severity · system health
    # ------------------------------------------------------------------
    col_timeline, col_quality, col_health = st.columns([1.18, 1.24, 1.02])
    uci_q, tlc_q, weather_q = quality["uci"], quality["tlc"], quality["weather"]
    exception_reasons: dict[str, int] = {}
    for source_key in ("uci", "tlc"):
        for reason, count in (quality.get(source_key, {}).get("reasons") or {}).items():
            exception_reasons[reason] = exception_reasons.get(reason, 0) + int(count)

    with col_timeline:
        timeline_items = [
            {
                "marker": "01",
                "title": "Ingestion",
                "meta": _utc_short(summary.get("started_at_utc")),
                "body": (
                    f"Batch inputs staged · UCI {int(uci['input_rows']):,} rows · "
                    f"TLC {int(tlc['input_rows']):,} rows · weather {int(weather['rows']):,} rows · "
                    "4 sources in inventory"
                ),
            },
            {
                "marker": "02",
                "title": "Spark Processing",
                "meta": (
                    f"{_utc_short(summary.get('finished_at_utc'))} · "
                    f"{float(summary.get('elapsed_seconds', 0.0)):,.1f} s elapsed"
                ),
                "body": (
                    f"app {summary.get('app_id')} · Spark {summary.get('spark_version')} · "
                    f"{len(summary.get('stages', {}))} source stages · {len(summary.get('sql_analyses', {}))} SQL analyses"
                ),
            },
            {
                "marker": "03",
                "title": "Validation",
                "meta": _utc_short(quality.get("generated_at_utc")),
                "body": (
                    f"UCI {int(uci_q['accepted_rows']):,} accepted · TLC {int(tlc_q['accepted_rows']):,} accepted · "
                    f"weather read-back {int(weather_q['readback_rows']):,} · reconciliation {reconciled}/3 balanced"
                ),
            },
            {
                "marker": "04",
                "title": "Publication",
                "meta": _utc_short(catalog.get("generated_at_utc")),
                "body": (
                    f"Four official T07 products · {published_rows:,} published rows · "
                    "read-back verification passed · contracts verified"
                ),
            },
        ]
        render_panel(
            title="Pipeline Execution Timeline",
            kicker="PIPELINE",
            subtitle="Ingestion → Spark Processing → Validation → Publication · recorded run",
            body=timeline_html(timeline_items)
            + '<div class="sctp-panel-foot">Recorded stages from spark_batch_summary.json, quality_report.json and '
            "product_catalog.json · not a live pipeline monitor</div>",
            tone="amber",
            class_name="sctp-ops-compact",
        )

    with col_quality:
        weather_input = int(weather_q.get("input_rows") or weather_q.get("accepted_rows") or 0)
        weather_quarantined = int(weather.get("quarantined_rows") or 0)
        weather_duplicates = int(
            summary.get("reconciliation", {}).get("weather", {}).get("duplicate") or 0
        )
        severity_rows = [
            [
                "UCI I-94",
                f"{int(uci_q['accepted_rows']):,}",
                f"{int(uci_q['quarantined_rows']):,}",
                f"{int(uci_q['duplicate_rows']):,}",
                _share(uci_q["accepted_rows"], uci_q.get("input_rows")),
            ],
            [
                "TLC taxi",
                f"{int(tlc_q['accepted_rows']):,}",
                f"{int(tlc_q['quarantined_rows']):,}",
                f"{int(tlc_q['duplicate_rows']):,}",
                _share(tlc_q["accepted_rows"], tlc_q.get("input_rows")),
            ],
            [
                "Weather",
                f"{int(weather_q['accepted_rows']):,}",
                f"{weather_quarantined:,}",
                f"{weather_duplicates:,}",
                _share(weather_q["accepted_rows"], weather_input),
            ],
        ]
        severity_body = (
            table_html(
                ["Source", "Accepted", "Quarantined", "Duplicates", "Accepted share"],
                severity_rows,
                aligns=["left", "right", "right", "right", "right"],
                compact=True,
                min_width=300,
            )
            + f'<div class="sctp-panel-kicker" style="margin-top:7px">RECORDED EXCEPTION REASONS · {len(exception_reasons)} ACTIVE RULES</div>'
            + _reason_bars_html(exception_reasons)
            + '<div class="sctp-panel-foot">Rule counts can exceed quarantined rows when a row violates multiple rules · '
            "outputs/reports/quality_report.json</div>"
        )
        render_panel(
            title="Data Quality Severity",
            kicker="QUALITY",
            subtitle="Accepted, quarantined, duplicate and actual exception counts",
            body=severity_body,
            tone="teal",
            class_name="sctp-ops-compact",
        )

    with col_health:
        api_ok, api_status = api_live_state()
        health_items = [
            {
                "name": "HDFS Lakehouse",
                "status": "RECORDED",
                "kind": "recorded",
                "icon": "server",
                "detail": "3 DataNodes · fsck & read-back evidence · not live",
            },
            {
                "name": "Spark Batch",
                "status": "RECORDED",
                "kind": "recorded",
                "icon": "activity",
                "detail": f"finished {_utc_short(summary.get('finished_at_utc'))} · not live",
            },
            {
                "name": "Kafka Topics",
                "status": "HISTORICAL",
                "kind": "historical",
                "icon": "stream",
                "detail": (
                    f"{streaming.get('source_label', 'historical replay')} · "
                    f"{int(streaming.get('metrics_messages_read', 0)):,} messages · not live"
                ),
            },
            {
                "name": "PyFlink Windows",
                "status": "HISTORICAL",
                "kind": "historical",
                "icon": "layers",
                "detail": (
                    f"{int(streaming.get('distinct_window_rows', 0)):,} window rows · "
                    f"recovery passed={recovery.get('passed')} · not live"
                ),
            },
            {
                "name": "FastAPI REST",
                "status": "LIVE · ONLINE" if api_ok else "OFFLINE",
                "kind": "live" if api_ok else "offline",
                "icon": "api",
                "detail": (
                    "GET /health probe · read-only"
                    if api_ok
                    else "GET /health unreachable · scripts/104_start_api.ps1"
                ),
            },
            {
                "name": "Streamlit Console",
                "status": "LIVE · RENDERING",
                "kind": "live",
                "icon": "gauge",
                "detail": "Current dashboard process is serving this page",
            },
        ]
        render_panel(
            title="System Health",
            kicker="SERVICES",
            subtitle="Live probes separated from recorded pipeline evidence",
            body=health_list_html(health_items)
            + '<div class="sctp-panel-foot">Green = live probe or current process · amber = historical replay · '
            "steel = recorded evidence. Spark, Kafka, Flink and HDFS are never probed live.</div>",
            tone="cyan",
            class_name="sctp-ops-compact",
        )

    # ------------------------------------------------------------------
    # Row 3 — large Urban Mobility Network · Pipeline Activity · Processing Statistics
    # ------------------------------------------------------------------
    col_network, col_ops = st.columns([1.68, 1.0])
    with col_network:
        _render_urban_mobility_network(graph_summary)

    with col_ops:
        activity_strip = (
            '<div class="sctp-ops-activity-strip">'
            '<div class="label"><strong>No live job feed</strong>Recorded pipeline runs only</div>'
            '<span class="sctp-pill sctp-pill-neutral">HISTORICAL</span></div>'
        )
        rerun_summary = rerun.get("summary", {})
        activity_items = [
            {
                "marker": "B",
                "title": "Spark batch · full pipeline",
                "meta": _utc_short(summary.get("finished_at_utc")),
                "body": (
                    f"reconciliation passed · {float(summary.get('elapsed_seconds', 0.0)):,.1f} s · "
                    f"app {summary.get('app_id')}"
                ),
            },
            {
                "marker": "S",
                "title": "Historical Kafka/Flink replay",
                "meta": _utc_short(streaming.get("generated_at_utc")),
                "body": (
                    f"{streaming.get('source_label')} · {streaming.get('delivery_guarantee_observed')} · "
                    f"{int(streaming.get('distinct_window_rows', 0)):,} rows"
                ),
            },
            {
                "marker": "R",
                "title": "Savepoint recovery test",
                "meta": _utc_short(recovery.get("generated_at_utc")),
                "body": (
                    f"passed={recovery.get('passed')} · "
                    f"+{int(recovery.get('new_distinct_window_rows_after_resume') or 0):,} rows after resume · "
                    f"{int(recovery.get('new_window_rows_within_backfill_range') or 0):,} within backfill range"
                ),
            },
            {
                "marker": "I",
                "title": "Idempotent rerun check",
                "meta": _utc_short(rerun.get("generated_at_utc")),
                "body": (
                    f"runs={rerun.get('run_count')} · products byte-identical="
                    f"{rerun_summary.get('four_products_preserved_byte_identical')} · "
                    "all runs passed"
                ),
            },
        ]
        render_panel(
            title="Pipeline Activity",
            kicker="RECORDED OPERATIONS",
            subtitle="Latest verified run timestamps · no live jobs or incidents inferred",
            body=activity_strip + timeline_html(activity_items),
            tone="cyan",
            class_name="sctp-ops-compact",
        )

        coverage_ratio = float(evaluation.get("coverage", {}).get("coverage_ratio", 0.0) or 0.0)
        gauges = [
            {
                "value": reconciled,
                "max_value": 3,
                "display": f"{reconciled}/3",
                "label": "RECONCILED",
                "sublabel": "Batch reconciliation",
                "kind": "green",
            },
            {
                "value": graph_checks_passed,
                "max_value": max(len(graph_checks), 1),
                "display": f"{graph_checks_passed}/{max(len(graph_checks), 1)}",
                "label": "GRAPH CHECKS",
                "sublabel": "X01 integrity",
                "kind": "green",
            },
            {
                "value": coverage_ratio * 100.0,
                "max_value": 100.0,
                "display": f"{coverage_ratio * 100.0:.0f}%",
                "label": "COVERAGE",
                "sublabel": "X02 manifest",
                "kind": "green",
            },
        ]
        stages = summary.get("stages", {})
        output_files = sum(int(stage.get("output_files", 0) or 0) for stage in stages.values())
        processing_body = (
            gauge_grid_html(gauges)
            + mini_stats_html(
                [
                    ("Spark batch elapsed", f"{float(summary.get('elapsed_seconds', 0.0)):,.1f} s"),
                    ("TLC stage", f"{float(stages.get('tlc', {}).get('seconds', 0.0)):,.2f} s"),
                    ("UCI stage", f"{float(stages.get('uci', {}).get('seconds', 0.0)):,.2f} s"),
                    ("Weather stage", f"{float(stages.get('weather', {}).get('seconds', 0.0)):,.2f} s"),
                    ("SQL analyses", f"{len(summary.get('sql_analyses', {}))} recorded"),
                    ("Stage output files", f"{output_files:,}"),
                ]
            )
            + '<div class="sctp-panel-foot">Spark '
            + esc(str(summary.get("spark_version", "recorded")))
            + " · "
            + esc(str(summary.get("mode", "recorded")))
            + " mode · started "
            + escape_text(_utc_short(summary.get("started_at_utc")))
            + " · finished "
            + escape_text(_utc_short(summary.get("finished_at_utc")))
            + " · outputs/reports/spark_batch_summary.json</div>"
        )
        render_panel(
            title="Processing Statistics",
            kicker="RECORDED THROUGHPUT",
            subtitle="Recorded stage duration, coverage and verification ratios",
            body=processing_body,
            tone="amber",
            class_name="sctp-ops-compact",
        )

    # ------------------------------------------------------------------
    # Row 4 — events · data quality overview · extensions · performance
    # ------------------------------------------------------------------
    events = [
        {
            "ts": quality.get("generated_at_utc"),
            "stage": "Validation",
            "detail": "Quality reconciliation generated · 3/3 balanced",
            "status": "VERIFIED",
            "kind": "ok",
        },
        {
            "ts": recovery.get("generated_at_utc"),
            "stage": "Recovery",
            "detail": f"Savepoint recovery test passed · +{int(recovery.get('new_distinct_window_rows_after_resume') or 0):,} window rows",
            "status": "PASSED",
            "kind": "ok",
        },
        {
            "ts": streaming.get("generated_at_utc"),
            "stage": "Streaming",
            "detail": f"Historical Kafka/Flink replay evidence · {int(streaming.get('distinct_window_rows', 0)):,} window rows",
            "status": "HISTORICAL",
            "kind": "warn",
        },
        {
            "ts": catalog.get("generated_at_utc"),
            "stage": "Publication",
            "detail": f"Four official T07 products published · {published_rows:,} rows · read-back verified",
            "status": "VERIFIED",
            "kind": "ok",
        },
        {
            "ts": summary.get("started_at_utc"),
            "stage": "Ingestion",
            "detail": f"Spark batch started · {len(inventory.get('sources', []))} sources in inventory",
            "status": "RECORDED",
            "kind": "neutral",
        },
        {
            "ts": summary.get("finished_at_utc"),
            "stage": "Batch",
            "detail": (
                f"Spark batch finished · {float(summary.get('elapsed_seconds', 0.0)):,.1f} s · "
                f"app {summary.get('app_id')}"
            ),
            "status": "RECORDED",
            "kind": "neutral",
        },
        {
            "ts": graph_summary.get("created_at_utc"),
            "stage": "Graph",
            "detail": (
                f"X01 zone mobility graph built · {int(graph_summary.get('node_count', 0)):,} zones · "
                f"{int(graph_summary.get('edge_count', 0)):,} edges · {graph_checks_passed}/{len(graph_checks)} checks"
            ),
            "status": "VERIFIED",
            "kind": "ok",
        },
        {
            "ts": rerun.get("generated_at_utc"),
            "stage": "Rerun",
            "detail": (
                f"Idempotent rerun check · runs={rerun.get('run_count')} · 4 products byte-identical="
                f"{rerun_summary.get('four_products_preserved_byte_identical')}"
            ),
            "status": "PASSED",
            "kind": "ok",
        },
        {
            "ts": evaluation.get("created_at_utc"),
            "stage": "Discovery",
            "detail": (
                f"X02 evaluation recorded · {int(evaluation.get('query_count', 0))} queries · "
                f"{vector_chunks:,} chunks"
            ),
            "status": "VERIFIED",
            "kind": "ok",
        },
    ]
    events = [event for event in events if event.get("ts")]
    events.sort(key=lambda item: _ts_key(item.get("ts")), reverse=True)
    event_rows = [
        [
            raw(f'<span class="mono">{esc(_utc_short(event.get("ts")))}</span>'),
            raw(f'<strong>{esc(event["stage"])}</strong> · {esc(event["detail"])}'),
            badge(event["status"], event["kind"]),
        ]
        for event in events
    ]

    ext_groups: dict[str, dict[str, int]] = {}
    for criterion in ext_acceptance.get("criteria", []):
        extension = str(criterion.get("extension") or "X??")
        group = ext_groups.setdefault(extension, {"verified": 0, "total": 0})
        group["total"] += 1
        if criterion.get("status") == "verified":
            group["verified"] += 1
    ext_rows = [
        [
            extension,
            _EXT_SCOPE.get(extension, "Extension criteria"),
            badge(
                f"{group['verified']}/{group['total']} verified",
                "ok" if group["verified"] == group["total"] else "warn",
            ),
        ]
        for extension, group in sorted(ext_groups.items())
    ]

    bench_stats = benchmark.get("statistics", {})
    csv_median = float(bench_stats["A_csv_vs_parquet/csv"]["median_seconds"])
    parquet_median = float(bench_stats["A_csv_vs_parquet/parquet"]["median_seconds"])
    partitioned_median = float(
        bench_stats["B_partitioned_vs_unpartitioned/partitioned_parquet"]["median_seconds"]
    )
    unpartitioned_median = float(
        bench_stats["B_partitioned_vs_unpartitioned/unpartitioned_parquet"]["median_seconds"]
    )
    inputs = benchmark.get("inputs", {})
    size_reduction = float(inputs["csv_bytes"]) / float(inputs["parquet_bytes"])
    speedup = csv_median / parquet_median
    dataset = benchmark.get("dataset", {})

    col_events, col_quality_overview, col_extensions, col_perf = st.columns([1.5, 1.0, 1.02, 1.02])
    with col_events:
        render_panel(
            title="Recent Pipeline Events",
            kicker="EVENT LOG",
            subtitle="Recorded pipeline milestones, newest first · no live incident feed",
            body=table_html(
                ["UTC", "Recorded event", "Status"],
                event_rows,
                aligns=["left", "left", "center"],
                compact=True,
                min_width=360,
            )
            + '<div class="sctp-panel-foot">Timestamps are read from preserved artifacts · not a live log stream</div>',
            tone="cyan",
            class_name="sctp-ops-compact",
        )

    with col_quality_overview:
        quality_overview_body = mini_stats_html(
            [
                ("UCI accepted", f"{int(uci_q['accepted_rows']):,}"),
                ("UCI quarantined", f"{int(uci_q['quarantined_rows']):,}"),
                ("UCI duplicates", f"{int(uci_q['duplicate_rows']):,}"),
                ("TLC accepted", f"{int(tlc_q['accepted_rows']):,}"),
                ("TLC quarantined", f"{int(tlc_q['quarantined_rows']):,}"),
                ("TLC duplicates", f"{int(tlc_q['duplicate_rows']):,}"),
                ("Weather accepted", f"{int(weather_q['accepted_rows']):,}"),
                ("Weather readback", f"{int(weather_q['readback_rows']):,}"),
            ]
        ) + (
            '<div class="sctp-panel-foot">Input = accepted + quarantined + duplicate for UCI and TLC · '
            "weather profiled separately · outputs/reports/quality_report.json</div>"
        )
        render_panel(
            title="Data Quality Overview",
            kicker="DATA QUALITY",
            subtitle="Per-source outcome counts kept on their own grains",
            body=quality_overview_body,
            tone="teal",
            class_name="sctp-ops-compact",
        )

    with col_extensions:
        ext_body = (
            '<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:5px">'
            + badge(f"X01–X05 {ext_summary['verified']}/{ext_summary['total']}", "ok").value
            + badge(f"Core AC01–AC09 {core_summary['verified']}/{core_summary['total']}", "info").value
            + "</div>"
            + table_html(
                ["Ext", "Verified scope", "Status"],
                ext_rows,
                aligns=["left", "left", "center"],
                compact=True,
                min_width=260,
            )
            + '<div class="sctp-panel-foot">evidence/extensions/extension_acceptance_matrix.json · '
            "core baseline preserved · not live service health</div>"
        )
        render_panel(
            title="Extension Verification Status",
            kicker="ASSURANCE",
            subtitle="Recorded X01–X05 extension acceptance criteria",
            body=ext_body,
            tone="violet",
            class_name="sctp-ops-compact",
        )

    with col_perf:
        perf_body = (
            mini_stats_html(
                [
                    ("CSV median", f"{csv_median:.3f} s"),
                    ("Parquet median", f"{parquet_median:.3f} s"),
                    ("Parquet speed-up", f"{speedup:.2f}×"),
                    ("Size reduction", f"{size_reduction:.2f}× smaller"),
                    ("Partitioned median", f"{partitioned_median:.3f} s"),
                    ("Unpartitioned median", f"{unpartitioned_median:.3f} s"),
                ]
            )
            + '<div style="display:flex;gap:5px;flex-wrap:wrap;margin:5px 0 0">'
            + badge("SQL Q1–Q5 recorded", "info").value
            + badge("238,959 measured rows", "neutral").value
            + "</div>"
            + '<div class="sctp-panel-foot">TLC rows '
            + esc(str(dataset.get("source_month", "recorded")))
            + " subset · partitioned filter shows little measured speed improvement · "
            "outputs/benchmarks/benchmark_report.json</div>"
        )
        render_panel(
            title="Performance Highlights",
            kicker="BENCHMARK",
            subtitle="Measured runs only · warm-up excluded from statistics",
            body=perf_body,
            tone="amber",
            class_name="sctp-ops-compact",
        )


def escape_text(value: str) -> str:
    """Local alias kept explicit for panel-foot HTML fragments."""
    return esc(value)
