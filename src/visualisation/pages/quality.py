"""Page: Quality & Performance — reconciliation, rules, lineage, SQL and benchmarks."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.visualisation.components.cards import (
    lineage_panel_html,
    mini_stats_html,
    render_info_grid,
    render_kpi_grid,
    render_status_grid,
)
from src.visualisation.components.charts import ACCENT, BLUE, PRIMARY, TEAL, render_chart
from src.visualisation.components.layout import (
    callout,
    render_brand_header,
    render_source_caption,
    section_header,
)
from src.visualisation.components.tables import badge, esc, raw, render_table_panel, table_html
from src.visualisation.components.theme import CHART_COLORS

from .common import get_csv, get_json

_PAGE = "Quality & Performance"


def _layer_label(layer: str) -> str:
    return {"source": "SOURCE", "silver": "SILVER", "staging": "GOLD PRODUCT"}.get(layer, layer.upper())


def page_quality_performance() -> None:
    render_brand_header(
        _PAGE,
        "Data Quality Operations · data quality reconciliation, executable rules, lineage, Spark SQL Q1–Q5 and measured benchmark performance",
    )
    quality = get_json("outputs/reports/quality_report.json")
    summary = get_json("outputs/reports/spark_batch_summary.json")
    lineage = get_json("outputs/reports/lineage.json")
    inventory = get_json("outputs/reports/source_inventory.json")
    benchmark = get_json("outputs/benchmarks/benchmark_report.json")

    uci_q, tlc_q, weather_q = quality["uci"], quality["tlc"], quality["weather"]
    quality_ok = all(
        bool((summary.get(name) or {}).get("reconciliation_passed"))
        for name in ("uci", "tlc", "weather")
    )
    callout(
        f"<strong>Recorded quality state:</strong> reconciliation checks "
        f"{'passed for all reported sources' if quality_ok else 'contain a failed check — inspect the tables below'}. "
        "Counts, quarantine reasons, Spark SQL outputs and benchmark medians come from recorded reports; "
        "nothing is recomputed against a running Spark cluster.",
        kind="ok" if quality_ok else "warn",
        title="Quality snapshot",
        icon="shield",
    )

    # ------------------------------------------------------------------
    # A. Source reconciliation cards
    # ------------------------------------------------------------------
    section_header(
        "Source reconciliation",
        "Input, accepted, quarantined and duplicate records recorded for the three batch sources",
        kicker="A · RECONCILIATION",
        right=badge("3 sources", "info"),
    )
    render_source_caption(
        "outputs/reports/quality_report.json · outputs/reports/spark_batch_summary.json"
    )
    weather_notes = str(weather_q.get("notes", ""))
    render_status_grid(
        [
            {
                "title": "UCI I-94 Traffic",
                "subtitle": "raw/uci/Metro_Interstate_Traffic_Volume.csv → uci_traffic_clean",
                "icon": "road",
                "accent": "cyan",
                "status": "Balanced" if uci_q["reconciliation_passed"] else "Unbalanced",
                "status_kind": "ok" if uci_q["reconciliation_passed"] else "danger",
                "lines": [
                    ("Input records", f"{int(uci_q['input_rows']):,}"),
                    ("Accepted records", f"{int(uci_q['accepted_rows']):,}"),
                    ("Quarantined records", f"{int(uci_q['quarantined_rows']):,}"),
                    ("Duplicate records", f"{int(uci_q['duplicate_rows']):,}"),
                ],
                "foot": (
                    f"accepted + quarantined + duplicate = "
                    f"{int(uci_q['accepted_rows']) + int(uci_q['quarantined_rows']) + int(uci_q['duplicate_rows']):,} "
                    "= input"
                ),
            },
            {
                "title": "NYC TLC Trips",
                "subtitle": "yellow_tripdata_2024-01.parquet → tlc_trips_clean",
                "icon": "taxi",
                "accent": "teal",
                "status": "Balanced" if tlc_q["reconciliation_passed"] else "Unbalanced",
                "status_kind": "ok" if tlc_q["reconciliation_passed"] else "danger",
                "lines": [
                    ("Input records", f"{int(tlc_q['input_rows']):,}"),
                    ("Accepted records", f"{int(tlc_q['accepted_rows']):,}"),
                    ("Quarantined records", f"{int(tlc_q['quarantined_rows']):,}"),
                    ("Duplicate records", f"{int(tlc_q['duplicate_rows']):,}"),
                ],
                "foot": (
                    f"accepted + quarantined + duplicate = "
                    f"{int(tlc_q['accepted_rows']) + int(tlc_q['quarantined_rows']) + int(tlc_q['duplicate_rows']):,} "
                    f"= input · distinct business records {int(tlc_q['distinct_business_records']):,}"
                ),
            },
            {
                "title": "Open-Meteo Weather",
                "subtitle": "open_meteo_hourly.csv → weather_hourly_clean (profiled separately)",
                "icon": "cloud",
                "accent": "blue",
                "status": "Passed" if summary["weather"]["reconciliation_passed"] else "Failed",
                "status_kind": "ok" if summary["weather"]["reconciliation_passed"] else "danger",
                "lines": [
                    ("Input / accepted rows", f"{int(weather_q['accepted_rows']):,}"),
                    ("Accepted records", f"{int(weather_q['accepted_rows']):,}"),
                    ("Quarantined records", "0"),
                    ("Duplicate records", "0"),
                ],
                "foot": f"readback rows {int(weather_q.get('readback_rows', 0)):,} · {weather_notes}",
            },
        ],
        cols=3,
    )
    weather_line = (
        f"Weather: {int(weather_q['accepted_rows']):,} accepted rows, readback "
        f"{int(weather_q.get('readback_rows', 0)):,}; {weather_notes}"
    )
    st.caption(
        f"Reconciliation summary · UCI input {int(uci_q['input_rows']):,} = accepted "
        f"{int(uci_q['accepted_rows']):,} + quarantined {int(uci_q['quarantined_rows']):,} + duplicate "
        f"{int(uci_q['duplicate_rows']):,}. TLC input {int(tlc_q['input_rows']):,} = accepted "
        f"{int(tlc_q['accepted_rows']):,} + quarantined {int(tlc_q['quarantined_rows']):,} + duplicate "
        f"{int(tlc_q['duplicate_rows']):,}. {weather_line}"
    )

    # ------------------------------------------------------------------
    # B. Polished reconciliation charts
    # ------------------------------------------------------------------
    section_header(
        "Quarantine reasons & record outcome",
        "Per-rule counts can exceed quarantined rows when a single row violates multiple rules",
        kicker="B · QUALITY CHARTS",
    )
    render_source_caption(
        "outputs/reports/quality_report.json · quarantine reasons (rows may violate multiple rules, "
        "so per-rule counts can exceed quarantined rows)"
    )
    uci_reasons = pd.DataFrame(
        [{"reason": k, "rows": v} for k, v in uci_q["reasons"].items()]
    ).sort_values("rows", ascending=False)
    tlc_reasons = pd.DataFrame(
        [{"reason": k, "rows": v} for k, v in tlc_q["reasons"].items()]
    ).sort_values("rows", ascending=False)
    left, right = st.columns(2)
    with left:
        fig_uci = px.bar(
            uci_reasons,
            x="rows",
            y="reason",
            orientation="h",
            labels={"rows": "Rows", "reason": ""},
            text="rows",
        )
        fig_uci.update_traces(
            marker_color=PRIMARY,
            marker_line_width=0,
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}<br>%{x:,} rows quarantined<extra></extra>",
        )
        fig_uci.update_xaxes(rangemode="tozero")
        render_chart(
            fig_uci,
            title=f"UCI quarantine reasons (quarantined={int(uci_q['quarantined_rows']):,})",
            subtitle="Distinct rule violations recorded for UCI I-94 traffic",
            kicker="UCI QUARANTINE",
            source="quality_report.json · uci.reasons",
            height=310,
            legend=False,
            key="quality_uci_reasons",
        )
    with right:
        fig_tlc = px.bar(
            tlc_reasons,
            x="rows",
            y="reason",
            orientation="h",
            labels={"rows": "Rows", "reason": ""},
            text="rows",
        )
        fig_tlc.update_traces(
            marker_color=ACCENT,
            marker_line_width=0,
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}<br>%{x:,} rows quarantined<extra></extra>",
        )
        fig_tlc.update_xaxes(rangemode="tozero")
        render_chart(
            fig_tlc,
            title=f"TLC quarantine reasons (quarantined={int(tlc_q['quarantined_rows']):,})",
            subtitle="Distinct rule violations recorded for NYC yellow-taxi trips",
            kicker="TLC QUARANTINE",
            source="quality_report.json · tlc.reasons",
            height=310,
            legend=False,
            key="quality_tlc_reasons",
        )

    left, right = st.columns([1.15, 1])
    with left:
        outcome = pd.DataFrame(
            [
                {
                    "source": "UCI I-94",
                    "outcome": "Accepted",
                    "rows": int(uci_q["accepted_rows"]),
                },
                {
                    "source": "UCI I-94",
                    "outcome": "Quarantined",
                    "rows": int(uci_q["quarantined_rows"]),
                },
                {
                    "source": "UCI I-94",
                    "outcome": "Duplicate",
                    "rows": int(uci_q["duplicate_rows"]),
                },
                {
                    "source": "NYC TLC",
                    "outcome": "Accepted",
                    "rows": int(tlc_q["accepted_rows"]),
                },
                {
                    "source": "NYC TLC",
                    "outcome": "Quarantined",
                    "rows": int(tlc_q["quarantined_rows"]),
                },
                {
                    "source": "NYC TLC",
                    "outcome": "Duplicate",
                    "rows": int(tlc_q["duplicate_rows"]),
                },
                {
                    "source": "Open-Meteo",
                    "outcome": "Accepted",
                    "rows": int(weather_q["accepted_rows"]),
                },
                {
                    "source": "Open-Meteo",
                    "outcome": "Quarantined",
                    "rows": 0,
                },
                {
                    "source": "Open-Meteo",
                    "outcome": "Duplicate",
                    "rows": 0,
                },
            ]
        )
        fig_outcome = px.bar(
            outcome,
            x="source",
            y="rows",
            color="outcome",
            barmode="group",
            log_y=True,
            color_discrete_sequence=[PRIMARY, ACCENT, BLUE],
            labels={"source": "Source", "rows": "Records (log scale)", "outcome": "Outcome"},
        )
        fig_outcome.update_traces(marker_line_width=0, cliponaxis=False)
        fig_outcome.update_yaxes(title="Records (log₁₀ scale)")
        render_chart(
            fig_outcome,
            title="Accepted vs rejected records by source",
            subtitle="Accepted, quarantined and duplicate record counts per source (log scale keeps small rejects visible)",
            kicker="RECORD OUTCOME",
            source="outputs/reports/quality_report.json · accepted / quarantined / duplicate counts",
            height=320,
            key="quality_outcome_chart",
        )
    with right:
        rule_rows = []
        for source_name, block in [("UCI I-94", uci_q), ("NYC TLC", tlc_q)]:
            severities = pd.Series([r.get("severity", "unknown") for r in block.get("rules", [])])
            counts = severities.value_counts()
            for severity, count in counts.items():
                rule_rows.append({"source": source_name, "severity": str(severity), "rules": int(count)})
        rule_summary = pd.DataFrame(rule_rows)
        fig_rules = px.bar(
            rule_summary,
            x="source",
            y="rules",
            color="severity",
            barmode="stack",
            text_auto=True,
            color_discrete_sequence=[ACCENT, PRIMARY, BLUE],
            labels={"source": "Source", "rules": "Executable rules", "severity": "Severity"},
        )
        fig_rules.update_traces(marker_line_width=0, textposition="inside")
        render_chart(
            fig_rules,
            title="Executable quality-rule summary",
            subtitle="Number of executable rules per source grouped by severity class",
            kicker="RULE CATALOGUE",
            source="outputs/reports/quality_report.json · uci.rules / tlc.rules",
            height=320,
            key="quality_rules_chart",
        )

    # ------------------------------------------------------------------
    # C. Executable rules validation-results table
    # ------------------------------------------------------------------
    section_header(
        "Executable quality rules",
        "Every recorded rule with its severity and source-level validation result",
        kicker="C · RULE VALIDATION",
        right=badge("UCI 7 rules · TLC 7 rules", "info"),
    )
    rule_table_rows = []
    rule_classes = []
    for source_name, label, block in [("UCI", "UCI I-94 traffic", uci_q), ("TLC", "NYC TLC trips", tlc_q)]:
        passed_source = bool(block.get("reconciliation_passed"))
        for idx, rule in enumerate(block.get("rules", []), start=1):
            severity = str(rule.get("severity", "unknown"))
            action = {
                "fatal": "Abort run — fatal schema failure",
                "quarantine": "Route offending rows to quarantine",
                "duplicate": "Deduplicate on business key",
            }.get(severity, "Recorded validation rule")
            rule_table_rows.append(
                [
                    f"{source_name}-{idx:02d}",
                    label,
                    raw(f'<span class="mono">{esc(rule.get("rule"))}</span>'),
                    badge(severity, "danger" if severity == "fatal" else ("warn" if severity == "quarantine" else "info")),
                    action,
                    badge("PASSED" if passed_source else "FAILED", "ok" if passed_source else "danger"),
                ]
            )
            rule_classes.append("sctp-row-ok" if passed_source else "sctp-row-warn")
    render_table_panel(
        title="Validation results — executable rules per source",
        kicker="VALIDATION RESULTS",
        subtitle="Rule names and severities are recorded verbatim; source outcome reflects the recorded reconciliation flag",
        headers=["Rule ID", "Source", "Rule", "Severity", "Enforcement action", "Source validation"],
        rows=rule_table_rows,
        aligns=["center", "left", "left", "center", "left", "center"],
        row_classes=rule_classes,
        compact=True,
        min_width=940,
        source="outputs/reports/quality_report.json · uci.rules / tlc.rules",
        tone="teal",
    )

    # ------------------------------------------------------------------
    # D. Provenance & grouped lineage panels
    # ------------------------------------------------------------------
    section_header(
        "Provenance & lineage",
        "Grouped source → silver → gold-product chains recorded in outputs/reports/lineage.json",
        kicker="D · LINEAGE",
    )
    render_source_caption("outputs/reports/source_inventory.json · outputs/reports/lineage.json")
    nodes_by_id = {node["id"]: node for node in lineage["nodes"]}
    edges_by_pair = {(edge["from"], edge["to"]): edge["operation"] for edge in lineage["edges"]}

    def _node(node_id: str, display_id: str | None = None) -> dict[str, Any]:
        node = nodes_by_id[node_id]
        return {
            "layer": node.get("layer", ""),
            "layer_label": _layer_label(str(node.get("layer", ""))),
            "id": display_id or node["id"],
            "rows": f"{int(node['rows']):,} rows" if node.get("rows") is not None else "",
            "path": str(node.get("path", "")),
        }

    uci_chain = [
        _node("uci_metro_traffic"),
        _node("uci_traffic_clean"),
        _node("traffic_hourly", "traffic_hourly_v1"),
        _node("traffic_features", "traffic_features_v1"),
    ]
    uci_edges = [
        edges_by_pair[("uci_metro_traffic", "uci_traffic_clean")],
        edges_by_pair[("uci_traffic_clean", "traffic_hourly_v1")],
        edges_by_pair[("traffic_hourly_v1", "traffic_features_v1")],
    ]
    tlc_chain = [
        _node("nyc_tlc_trips"),
        _node("tlc_trips_clean"),
        _node("tlc_daily_zone", "tlc_daily_zone_v1"),
    ]
    tlc_edges = [
        edges_by_pair[("nyc_tlc_trips", "tlc_trips_clean")],
        edges_by_pair[("tlc_trips_clean", "tlc_daily_zone_v1")],
    ]
    weather_chain = [_node("open_meteo_archive"), _node("weather_hourly_clean")]
    weather_edges = [edges_by_pair[("open_meteo_archive", "weather_hourly_clean")]]

    st.markdown(
        lineage_panel_html(
            title="UCI I-94 traffic lineage",
            badges=[("source → silver → gold", "info"), ("4 nodes · 3 edges", "neutral"), ("48,204 → 40,565 rows", "ok")],
            nodes=uci_chain,
            edges=uci_edges,
            footer="Bronze CSV is never joined to weather as a factual alignment · traffic_hourly_v1 and traffic_features_v1 are official T07 products",
            aria_label="UCI I-94 traffic lineage chain",
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        lineage_panel_html(
            title="NYC TLC trips lineage",
            badges=[("source → silver → gold", "info"), ("3 nodes · 2 edges", "neutral"), ("2,964,624 → 2,926,120 rows", "ok")],
            nodes=tlc_chain,
            edges=tlc_edges,
            footer="tlc_daily_zone_v1 is an additional analytical dataset kept outside the four official T07 products",
            aria_label="NYC TLC trips lineage chain",
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        lineage_panel_html(
            title="Open-Meteo weather lineage",
            badges=[("source → silver", "info"), ("2 nodes · 1 edge", "neutral"), ("52,560 rows", "ok")],
            nodes=weather_chain,
            edges=weather_edges,
            footer="Weather is profiled and read back separately; type standardization and timezone conversion only, no traffic join",
            aria_label="Open-Meteo weather lineage chain",
        ),
        unsafe_allow_html=True,
    )

    provenance_rows = []
    for item in inventory["sources"]:
        provenance_rows.append(
            [
                raw(f'<span class="mono">{esc(item.get("source_id"))}</span>'),
                esc(item.get("source_name")),
                esc(item.get("acquisition_pattern")),
                f"{int(item['row_count']):,}" if item.get("row_count") is not None else "—",
                esc(item.get("license")),
                esc(item.get("retrieved_at_utc")),
                raw(
                    f'<a href="{esc(item.get("official_page"))}" target="_blank" rel="noopener">official page ↗</a>'
                )
                if item.get("official_page")
                else "—",
            ]
        )
    render_table_panel(
        title="Source provenance register",
        kicker="PROVENANCE",
        subtitle="Official source pages, licences, retrieval timestamps and recorded record counts",
        headers=["Source ID", "Source", "Acquisition", "Rows / files", "License", "Retrieved (UTC)", "Official page"],
        rows=provenance_rows,
        aligns=["left", "left", "left", "right", "left", "left", "center"],
        compact=True,
        min_width=1120,
        source="outputs/reports/source_inventory.json",
        tone="cyan",
    )
    with st.expander(
        f"Lineage nodes ({len(lineage['nodes'])}) and edges ({len(lineage['edges'])})", expanded=False
    ):
        node_rows = [
            [
                raw(f'<span class="mono">{esc(node["id"])}</span>'),
                badge(str(node.get("layer", "")), "info"),
                str(node.get("type", "—")),
                f"{int(node['rows']):,}" if node.get("rows") is not None else "—",
                raw(f'<span class="mono">{esc(node.get("path", ""))}</span>'),
                raw(f'<span class="mono">{esc(node.get("sha256") or "—")}</span>'),
            ]
            for node in lineage["nodes"]
        ]
        st.markdown(
            table_html(
                ["Node", "Layer", "Type", "Rows", "Path", "SHA-256"],
                node_rows,
                aligns=["left", "center", "left", "right", "left", "left"],
                compact=True,
                min_width=1120,
            ),
            unsafe_allow_html=True,
        )
        edge_rows = [
            [
                raw(f'<span class="mono">{esc(edge["from"])}</span>'),
                raw("→"),
                raw(f'<span class="mono">{esc(edge["to"])}</span>'),
                str(edge.get("operation", "")),
            ]
            for edge in lineage["edges"]
        ]
        st.markdown(
            table_html(
                ["From", "", "To", "Operation"],
                edge_rows,
                aligns=["left", "center", "left", "left"],
                compact=True,
                min_width=920,
            ),
            unsafe_allow_html=True,
        )

    # ------------------------------------------------------------------
    # E. Spark SQL Q1–Q5 outputs
    # ------------------------------------------------------------------
    section_header(
        "Spark SQL Q1–Q5 outputs",
        "Recorded analytical query outputs — I-94 traffic (Q1–Q3) and NYC yellow-taxi demand (Q4–Q5) kept semantically separate",
        kicker="E · ANALYTICAL OUTPUTS",
        right=badge("5 recorded queries", "info"),
    )
    render_source_caption(
        "outputs/reports/spark_batch_summary.json · outputs/reports/sql/q1–q5 CSV artifacts"
    )
    sql_summary_rows = []
    for name, info in summary["sql_analyses"].items():
        sql_summary_rows.append(
            [
                raw(f'<span class="mono">{esc(name)}</span>'),
                f"{int(info.get('rows', 0)):,}",
                f"{float(info.get('elapsed_seconds', 0.0)):.3f} s",
            ]
        )
    render_table_panel(
        title="Recorded Spark SQL query summary",
        kicker="SQL ANALYSES",
        subtitle="Rows returned and recorded elapsed seconds per query",
        headers=["Query", "Rows", "Elapsed seconds"],
        rows=sql_summary_rows,
        aligns=["left", "right", "right"],
        compact=True,
        min_width=560,
        source="outputs/reports/spark_batch_summary.json · sql_analyses",
        tone="violet",
    )
    q1 = get_csv("outputs/reports/sql/q1_hourly_volume_profile.csv")
    q2 = get_csv("outputs/reports/sql/q2_weekday_weekend.csv")
    q3 = get_csv("outputs/reports/sql/q3_monthly_traffic_distribution.csv", parse_dates=("month_start",))
    q4 = get_csv("outputs/reports/sql/q4_tlc_daily_trips.csv", parse_dates=("pickup_date",))
    q5 = get_csv("outputs/reports/sql/q5_tlc_weekday_weekend.csv")

    left, right = st.columns(2)
    with left:
        fig_q1 = px.bar(
            q1,
            x="hour_of_day_utc",
            y="avg_volume",
            labels={"hour_of_day_utc": "UTC hour", "avg_volume": "Average vehicles / hour"},
        )
        fig_q1.update_traces(marker_color=PRIMARY, marker_line_width=0)
        fig_q1.update_xaxes(dtick=1)
        render_chart(
            fig_q1,
            title="Q1 · Hourly volume profile (I-94 westbound)",
            subtitle="Average vehicles per hour across all accepted road-hours",
            kicker="SPARK SQL · Q1",
            source="outputs/reports/sql/q1_hourly_volume_profile.csv",
            height=310,
            legend=False,
            key="sql_q1_chart",
        )
    with right:
        fig_q2 = px.bar(
            q2,
            x="day_class",
            y="avg_volume",
            color="day_class",
            text_auto=".2f",
            color_discrete_sequence=[PRIMARY, ACCENT],
            labels={"day_class": "", "avg_volume": "Average vehicles / hour"},
        )
        fig_q2.update_traces(textposition="outside", marker_line_width=0, cliponaxis=False)
        fig_q2.update_yaxes(rangemode="tozero")
        render_chart(
            fig_q2,
            title="Q2 · Weekday vs weekend traffic",
            subtitle="I-94 westbound average hourly volume by day class",
            kicker="SPARK SQL · Q2",
            source="outputs/reports/sql/q2_weekday_weekend.csv",
            height=310,
            legend=False,
            key="sql_q2_chart",
        )

    fig_q3 = px.line(
        q3,
        x="month_start",
        y="avg_volume",
        markers=True,
        labels={"month_start": "UTC month", "avg_volume": "Average vehicles / hour"},
    )
    fig_q3.update_traces(
        line=dict(color=PRIMARY, width=2.2, shape="spline", smoothing=0.35),
        marker=dict(size=5, color=PRIMARY, line=dict(width=1, color="#0B0B0D")),
        fill="tozeroy",
        fillcolor="rgba(245, 166, 35, 0.08)",
        hovertemplate="%{x|%b %Y}<br>Average %{y:,.0f} vehicles/hour<extra></extra>",
    )
    render_chart(
        fig_q3,
        title="Q3 · Monthly traffic distribution",
        subtitle="Average vehicles per hour by UTC month across the full I-94 record",
        kicker="SPARK SQL · Q3",
        source="outputs/reports/sql/q3_monthly_traffic_distribution.csv",
        height=330,
        legend=False,
        key="sql_q3_chart",
    )

    callout(
        "Q4 and Q5 describe NYC yellow-taxi trip demand (January 2024), a separate mobility semantic "
        "from I-94 road-sensor vehicle counts. They are shown as recorded Spark SQL outputs and are "
        "never joined to I-94 traffic as a factual alignment.",
        kind="note",
        title="Semantic boundary",
        icon="shield",
    )
    left, right = st.columns(2)
    with left:
        fig_q4 = px.line(
            q4,
            x="pickup_date",
            y="trips",
            markers=True,
            labels={"pickup_date": "", "trips": "Completed trips"},
        )
        fig_q4.update_traces(
            line=dict(color=ACCENT, width=2.2, shape="spline", smoothing=0.35),
            marker=dict(size=5, color=ACCENT, line=dict(width=1, color="#0B0B0D")),
            hovertemplate="%{x|%Y-%m-%d}<br>%{y:,} trips<extra></extra>",
        )
        render_chart(
            fig_q4,
            title="Q4 · Daily NYC yellow-taxi trips",
            subtitle="January 2024 daily trip counts from NYC TLC trips",
            kicker="SPARK SQL · Q4",
            source="outputs/reports/sql/q4_tlc_daily_trips.csv",
            height=330,
            legend=False,
            key="sql_q4_chart",
        )
    with right:
        fig_q5 = px.bar(
            q5,
            x="day_class",
            y="trips",
            color="day_class",
            text_auto=".3s",
            color_discrete_sequence=[BLUE, ACCENT],
            labels={"day_class": "", "trips": "Trips"},
        )
        fig_q5.update_traces(textposition="outside", marker_line_width=0, cliponaxis=False)
        fig_q5.update_yaxes(rangemode="tozero")
        render_chart(
            fig_q5,
            title="Q5 · NYC yellow-taxi weekday vs weekend trips",
            subtitle="January 2024 trips grouped by day class",
            kicker="SPARK SQL · Q5",
            source="outputs/reports/sql/q5_tlc_weekday_weekend.csv",
            height=330,
            legend=False,
            key="sql_q5_chart",
        )

    # ------------------------------------------------------------------
    # F. Measured performance benchmark
    # ------------------------------------------------------------------
    section_header(
        "Measured performance benchmark",
        "Experiments A (CSV vs Parquet) and B (partitioned vs unpartitioned) — measured runs only, warm-up excluded from statistics",
        kicker="F · BENCHMARK",
        right=badge("238,959 rows · Jan 1–4 2024", "info"),
    )
    render_source_caption(
        "outputs/benchmarks/benchmark_report.json · outputs/benchmarks/performance_runs.csv · "
        "measured runs only (warm-up excluded)"
    )
    stats = benchmark["statistics"]
    csv_s = float(stats["A_csv_vs_parquet/csv"]["median_seconds"])
    parquet_s = float(stats["A_csv_vs_parquet/parquet"]["median_seconds"])
    partitioned_s = float(stats["B_partitioned_vs_unpartitioned/partitioned_parquet"]["median_seconds"])
    unpartitioned_s = float(stats["B_partitioned_vs_unpartitioned/unpartitioned_parquet"]["median_seconds"])
    inputs = benchmark["inputs"]
    speedup = csv_s / parquet_s
    size_ratio = float(inputs["csv_bytes"]) / float(inputs["parquet_bytes"])
    partition_speedup = unpartitioned_s / partitioned_s

    bench_cards = [
        {
            "label": "CSV median",
            "value": f"{csv_s:.3f} s",
            "description": "Median elapsed time reading 5 CSV files (warm-up excluded)",
            "icon": "file",
            "accent": "amber",
            "status": f"{int(inputs['csv_files'])} files · {inputs['csv_bytes'] / 1_000_000:.1f} MB",
            "status_kind": "warn",
        },
        {
            "label": "Parquet median",
            "value": f"{parquet_s:.3f} s",
            "description": "Median elapsed time reading 5 Parquet files (warm-up excluded)",
            "icon": "database",
            "accent": "cyan",
            "status": f"{int(inputs['parquet_files'])} files · {inputs['parquet_bytes'] / 1_000_000:.1f} MB",
            "status_kind": "info",
        },
        {
            "label": "Parquet speed-up",
            "value": f"{speedup:.2f}×",
            "description": f"CSV median ÷ Parquet median = {csv_s:.3f}s ÷ {parquet_s:.3f}s",
            "icon": "bolt",
            "accent": "teal",
            "status": "Measured",
            "status_kind": "ok",
            "meter": min(1.0, parquet_s / csv_s * 2.3),
            "meter_label": "speed-up from columnar Parquet reads",
        },
        {
            "label": "Parquet size reduction",
            "value": f"{size_ratio:.2f}× smaller",
            "description": "CSV bytes ÷ Parquet bytes (20,465,042 → 5,158,966)",
            "icon": "layers",
            "accent": "violet",
            "status": f"{inputs['parquet_bytes'] / 1_000_000:.2f} MB vs {inputs['csv_bytes'] / 1_000_000:.2f} MB",
            "status_kind": "info",
            "meter": float(inputs["parquet_bytes"]) / float(inputs["csv_bytes"]),
            "meter_label": "Parquet / CSV size ratio",
        },
        {
            "label": "Partitioned median",
            "value": f"{partitioned_s:.3f} s",
            "description": "Median elapsed time for selective date predicate on 13 partitioned files",
            "icon": "package",
            "accent": "blue",
            "status": f"{int(inputs['partitioned_parquet_files'])} files",
            "status_kind": "info",
        },
        {
            "label": "Unpartitioned median",
            "value": f"{unpartitioned_s:.3f} s",
            "description": "Median elapsed time for selective date predicate on 5 unpartitioned files",
            "icon": "gauge",
            "accent": "amber",
            "status": f"{partition_speedup:.2f}× ratio",
            "status_kind": "warn",
        },
    ]
    render_kpi_grid(bench_cards, hidden_native_key="sctp_native_quality_benchmark", cols=6)

    callout(
        f"Experiment B (selective date predicate): partitioned median {partitioned_s:.3f}s vs "
        f"unpartitioned median {unpartitioned_s:.3f}s ({partition_speedup:.2f}× ratio) — "
        "<strong>little measured speed improvement</strong>; run-to-run ranges overlap. "
        f"Dataset: {benchmark['dataset']['rows']:,} rows "
        f"({benchmark['dataset']['subset_start_date']} → {benchmark['dataset']['subset_end_date_exclusive']}); "
        f"{benchmark['method']['repetitions']} measured runs per strategy after one excluded warm-up; "
        "OS/HDFS page cache not explicitly dropped.",
        kind="note",
        title="Benchmark interpretation",
        icon="gauge",
    )

    render_status_grid(
        [
            {
                "title": "Experiment A · CSV vs Parquet",
                "subtitle": "Same columns, filters and rows; Spark DataFrame cache cleared before each strategy",
                "icon": "bolt",
                "accent": "cyan",
                "status": f"{speedup:.2f}× faster",
                "status_kind": "ok",
                "lines": [
                    ("CSV median", f"{csv_s:.3f} s · {inputs['csv_bytes'] / 1_000_000:.2f} MB · {int(inputs['csv_files'])} files"),
                    ("Parquet median", f"{parquet_s:.3f} s · {inputs['parquet_bytes'] / 1_000_000:.2f} MB · {int(inputs['parquet_files'])} files"),
                    ("Size reduction", f"{size_ratio:.2f}× smaller on disk"),
                    ("Repetitions", f"{benchmark['method']['repetitions']} measured runs per strategy"),
                ],
                "foot": "Warm-up execution excluded from statistics; distributions charted below.",
            },
            {
                "title": "Experiment B · Partitioning",
                "subtitle": "Selective pickup-date predicate against partitioned vs unpartitioned Parquet",
                "icon": "package",
                "accent": "amber",
                "status": "Little speed improvement",
                "status_kind": "warn",
                "lines": [
                    ("Partitioned median", f"{partitioned_s:.3f} s · {int(inputs['partitioned_parquet_files'])} files · {inputs['partitioned_parquet_bytes'] / 1_000_000:.2f} MB"),
                    ("Unpartitioned median", f"{unpartitioned_s:.3f} s · {int(inputs['parquet_files'])} files · {inputs['parquet_bytes'] / 1_000_000:.2f} MB"),
                    ("Measured ratio", f"{partition_speedup:.2f}× (ranges overlap)"),
                    ("Cache control", str(benchmark["method"]["cache"])),
                ],
                "foot": "Honest reporting: partitioning did not deliver a decisive measured speed-up in this run.",
            },
        ],
        cols=2,
    )

    measured = pd.DataFrame([m for m in benchmark["measurements"] if m["phase"] == "measured"])
    exp_a = measured[measured["experiment"] == "A_csv_vs_parquet"]
    exp_b = measured[measured["experiment"] == "B_partitioned_vs_unpartitioned"]
    left, right = st.columns(2)
    with left:
        fig_a = px.box(
            exp_a,
            x="strategy",
            y="elapsed_seconds",
            color="strategy",
            points="all",
            color_discrete_sequence=[ACCENT, PRIMARY],
            labels={"strategy": "", "elapsed_seconds": "Elapsed seconds"},
        )
        fig_a.update_traces(marker=dict(size=7), line=dict(width=2))
        render_chart(
            fig_a,
            title="Experiment A · CSV vs Parquet (measured runs)",
            subtitle="Distribution of measured elapsed seconds; warm-up runs excluded",
            kicker="BENCHMARK A",
            source="benchmark_report.json · A_csv_vs_parquet measured runs",
            height=345,
            legend=False,
            key="bench_a_chart",
        )
    with right:
        fig_b = px.box(
            exp_b,
            x="strategy",
            y="elapsed_seconds",
            color="strategy",
            points="all",
            color_discrete_sequence=[PRIMARY, TEAL],
            labels={"strategy": "", "elapsed_seconds": "Elapsed seconds"},
        )
        fig_b.update_traces(marker=dict(size=7), line=dict(width=2))
        render_chart(
            fig_b,
            title="Experiment B · partitioned vs unpartitioned (measured runs)",
            subtitle="Distribution of measured elapsed seconds; ranges overlap — little measured speed improvement",
            kicker="BENCHMARK B",
            source="benchmark_report.json · B_partitioned_vs_unpartitioned measured runs",
            height=345,
            legend=False,
            key="bench_b_chart",
        )

    with st.expander("All benchmark measurements (including excluded warm-up runs)", expanded=False):
        measurement_rows = []
        for item in benchmark["measurements"]:
            measurement_rows.append(
                [
                    str(item.get("experiment")),
                    str(item.get("strategy")),
                    badge(str(item.get("phase")), "info" if item.get("phase") == "measured" else "neutral"),
                    f"{float(item.get('elapsed_seconds', 0.0)):.4f}",
                ]
            )
        st.markdown(
            table_html(
                ["Experiment", "Strategy", "Phase", "Elapsed seconds"],
                measurement_rows,
                aligns=["left", "left", "center", "right"],
                compact=True,
                min_width=620,
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="sctp-panel-kicker" style="margin-top:10px">RECORDED METHOD</div>'
            + mini_stats_html(
                [
                    ("Repetitions", benchmark["method"]["repetitions"]),
                    ("Warm-up", benchmark["method"]["warmup"]),
                    ("Cache", benchmark["method"]["cache"]),
                    ("Query logic held constant", benchmark["method"]["query_logic_held_constant"]),
                    ("Source range held constant", benchmark["method"]["source_range_held_constant"]),
                    ("Generated (UTC)", benchmark.get("generated_at_utc")),
                ]
            ),
            unsafe_allow_html=True,
        )
