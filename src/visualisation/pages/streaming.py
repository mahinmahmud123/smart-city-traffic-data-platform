"""Page: Streaming Analytics — historical Kafka/Flink event replay console."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from src.visualisation.components.cards import (
    mini_stats_html,
    render_kpi_grid,
    render_status_grid,
    timeline_html,
)
from src.visualisation.components.charts import ACCENT, PRIMARY, render_chart
from src.visualisation.components.layout import (
    callout,
    error_panel,
    render_brand_header,
    render_source_caption,
    replay_banner,
    section_header,
)
from src.visualisation.components.tables import badge, esc, render_panel, render_table_panel
from src.visualisation.data import (
    DashboardDataError,
    prepare_streaming_timeseries,
    prepare_window_distribution,
)

from .common import get_json, get_product, get_text

_PAGE = "Streaming Analytics"


def page_streaming() -> None:
    render_brand_header(
        _PAGE,
        "Streaming Operations Center · historical Kafka/Flink event replay window metrics, delivery boundary and recovery case",
    )
    replay_banner(
        "HISTORICAL KAFKA / FLINK EVENT REPLAY",
        "Recorded UCI-derived events replayed through Kafka and PyFlink into five-minute event-time "
        "windows. This is a historical replay console — not live sensor data and not a live Flink job.",
    )
    try:
        window_ds = get_product("traffic_window_metrics_v1")
        evidence = get_json("outputs/streaming/streaming_evidence.json")
        recovery = get_json("evidence/AC08/recovery/recovery_verification.json")
    except DashboardDataError as exc:
        error_panel("Streaming product or evidence unavailable", str(exc))
        return

    windows = window_ds.frame.copy()
    windows["window_start_utc"] = pd.to_datetime(windows["window_start_utc"], utc=True)
    source_labels = sorted(windows["source_label"].dropna().astype(str).unique().tolist())
    guarantees = sorted(windows["delivery_guarantee"].dropna().astype(str).unique().tolist())
    latest_materialized = windows["materialized_at_utc"].max()

    callout(
        "<strong>Historical Kafka/Flink Event Replay</strong><br/>"
        "These rows are historical UCI-derived events replayed through Kafka and PyFlink into "
        "five-minute event-time windows. They are not live sensor readings. The observed Kafka "
        "sink guarantee is <strong>at-least-once</strong> (never exactly-once).",
        kind="replay",
        title="Not live · historical evidence",
        icon="stream",
    )
    if any(
        "exactly" in item.lower() and "once" in item.lower() and "not" not in item.lower()
        for item in guarantees
    ):
        callout("Unexpected delivery guarantee value detected; inspect product contract.", kind="warn")

    render_source_caption(
        "traffic_window_metrics_v1 · evidence/AC07/readback_copies/traffic_window_metrics_v1/ · "
        "outputs/streaming/streaming_evidence.json"
    )

    series = prepare_streaming_timeseries(windows, frequency="h")
    vehicle_series = (
        series.groupby("bucket", as_index=False)["traffic_count_total"].sum().sort_values("bucket")
        if not series.empty
        else pd.DataFrame(columns=["bucket", "traffic_count_total"])
    )
    kpi_items = [
        {
            "label": "Window rows",
            "value": f"{window_ds.row_count:,}",
            "description": "Distinct five-minute event-time window rows (product record count)",
            "icon": "layers",
            "accent": "cyan",
            "status": "Verified",
            "status_kind": "ok",
            "meter": min(1.0, float(evidence.get("distinct_window_rows", 0)) / max(float(evidence.get("metrics_messages_read", 1)), 1.0)),
            "meter_label": f"{int(evidence.get('distinct_window_rows', 0)):,} distinct rows from {int(evidence.get('metrics_messages_read', 0)):,} metrics messages",
        },
        {
            "label": "Vehicles in windows",
            "value": f"{int(windows['traffic_count_total'].sum()):,}",
            "description": "Sum of traffic_count_total across all completed windows",
            "icon": "taxi",
            "accent": "teal",
            "status": "Sum",
            "status_kind": "info",
            "spark": [float(v) for v in vehicle_series["traffic_count_total"].tail(32).tolist()],
            "spark_label": "hourly vehicle totals · replay timeline",
        },
        {
            "label": "Contributing events",
            "value": f"{int(windows['event_count'].sum()):,}",
            "description": f"Sum of event_count across {window_ds.row_count:,} windows (one unique contributing event per window)",
            "icon": "bolt",
            "accent": "blue",
            "status": "At-least-once",
            "status_kind": "warn",
            "spark": [float(v) for v in windows["event_count"].value_counts().sort_index().tolist()],
            "spark_label": "events-per-window frequency",
        },
        {
            "label": "Delivery guarantee",
            "value": "At-least-once",
            "description": "Observed Kafka sink guarantee: at_least_once_kafka_sink (never exactly-once)",
            "icon": "shield",
            "accent": "amber",
            "status": "Not exactly-once",
            "status_kind": "warn",
        },
    ]
    render_kpi_grid(kpi_items, hidden_native_key="sctp_native_streaming_kpi", cols=4)

    recovery_passed = bool(recovery.get("passed"))
    ops_items = [
        {
            "label": "Invalid routed",
            "value": f"{int(evidence['invalid_messages_read']):,}",
            "description": f"Routed to invalid topic · {len(evidence.get('invalid_breakdown', {}))} recorded failure categories",
            "icon": "alert",
            "accent": "amber",
            "status": "Quarantined",
            "status_kind": "warn",
        },
        {
            "label": "Late routed",
            "value": f"{int(evidence['late_messages_read']):,}",
            "description": "Expired late event routed to traffic.events.late and not counted back",
            "icon": "clock",
            "accent": "violet",
            "status": "Not counted back",
            "status_kind": "warn",
        },
        {
            "label": "Duplicate routed",
            "value": f"{int(evidence['duplicate_messages_read']):,}",
            "description": "Duplicate messages routed to traffic.events.duplicate",
            "icon": "layers",
            "accent": "blue",
            "status": "Routed aside",
            "status_kind": "info",
        },
        {
            "label": "Recovery test passed",
            "value": "True" if recovery_passed else "False",
            "description": "Savepoint resume, metrics growth and duplicate routing confirmed",
            "icon": "check",
            "accent": "teal" if recovery_passed else "red",
            "status": "Passed" if recovery_passed else "Failed",
            "status_kind": "ok" if recovery_passed else "danger",
        },
        {
            "label": "New rows after resume",
            "value": f"{int(recovery.get('new_distinct_window_rows_after_resume', 0)):,}",
            "description": "New distinct window rows materialised after resuming from the savepoint",
            "icon": "activity",
            "accent": "cyan",
            "status": "Post-resume",
            "status_kind": "info",
            "meter": 1.0 if recovery.get("metrics_growth_confirmed") else 0.0,
            "meter_label": "metrics growth confirmed" if recovery.get("metrics_growth_confirmed") else "growth not confirmed",
        },
    ]
    render_kpi_grid(ops_items, hidden_native_key="sctp_native_streaming_ops", cols=5)

    st.caption(
        f"Product source_label: {source_labels[0] if len(source_labels) == 1 else ', '.join(source_labels)} · "
        f"product delivery_guarantee: {guarantees[0] if len(guarantees) == 1 else ', '.join(guarantees)}"
    )
    st.caption(
        f"Last verified recorded replay: {evidence.get('generated_at_utc')} · last materialized window "
        f"row timestamp: {latest_materialized} · recorded engine at execution: "
        f"{evidence.get('engine_status')} (historical evidence, not a live Flink job status)."
    )

    window_range = evidence.get("window_start_range_utc", [])
    range_text = " → ".join(window_range) if window_range else "not recorded"
    render_status_grid(
        [
            {
                "title": "Delivery boundary",
                "subtitle": f"source_label={evidence['source_label']} · bootstrap {evidence['bootstrap']}",
                "icon": "shield",
                "accent": "amber",
                "status": "At-least-once",
                "status_kind": "warn",
                "lines": [
                    ("Kafka sink guarantee", evidence["delivery_guarantee_observed"]),
                    ("Engine recorded at execution", str(evidence["engine_status"])),
                    ("Current console state", "Not live · historical replay"),
                    ("End-to-end exactly-once", "Never claimed"),
                ],
                "foot": "No live Flink job is started or implied by this console.",
            },
            {
                "title": "Late & duplicate accounting",
                "subtitle": str(evidence.get("late_data_policy", "")),
                "icon": "clock",
                "accent": "violet",
                "status": f"{int(evidence['late_messages_read'])} late · {int(evidence['duplicate_messages_read'])} duplicate",
                "status_kind": "warn",
                "lines": [
                    ("Late events counted back", "No — routed to late topic"),
                    ("Duplicate messages read", f"{int(evidence['duplicate_messages_read']):,}"),
                    ("Window rows updated by re-emission", f"{int(evidence.get('window_rows_updated_by_reemission', 0)):,}"),
                    ("Rows with multiple emissions", f"{int(evidence.get('window_rows_with_multiple_emissions', 0)):,}"),
                ],
                "foot": "At-least-once idempotent materialisation collapses duplicate emissions.",
            },
            {
                "title": "Window coverage",
                "subtitle": f"Road {', '.join(evidence.get('road_ids', []))} · five-minute event-time windows",
                "icon": "stream",
                "accent": "cyan",
                "status": "5-min event time",
                "status_kind": "info",
                "lines": [
                    ("Window range (UTC)", range_text),
                    ("Distinct window rows", f"{int(evidence['distinct_window_rows']):,}"),
                    ("Sum event_count", f"{int(evidence['sum_event_count_in_window_rows']):,}"),
                    ("Accepted open-tail event", "Excluded from completed windows"),
                ],
                "foot": f"Latest materialized_at_utc: {latest_materialized} · traffic_window_metrics_v1",
            },
        ],
        cols=3,
    )

    section_header(
        "Five-minute window analytics",
        "Recorded event-time metrics from the historical replay — five-minute windows aggregated to UTC hours for readability",
        kicker="REPLAY TIMELINE",
        right=badge("Historical evidence", "warn"),
    )
    fig = px.line(
        series,
        x="bucket",
        y="traffic_count_total",
        color="road_id",
        markers=False,
        labels={
            "bucket": "UTC hour",
            "traffic_count_total": "Vehicles in completed 5-min windows",
            "road_id": "Road ID",
        },
    )
    fig.update_traces(
        line=dict(width=2.0),
        hovertemplate="%{x|%Y-%m-%d %H:%M} UTC<br>%{y:,.0f} vehicles<extra>%{fullData.name}</extra>",
    )
    render_chart(
        fig,
        title="Historical replay traffic count aggregated to UTC hour",
        subtitle="Recorded UCI-derived events replayed into five-minute windows and summed per UTC hour",
        kicker="WINDOW METRICS",
        source="traffic_window_metrics_v1 · window_start_utc, traffic_count_total, event_count, road_id",
        height=350,
        key="streaming_trend_chart",
    )

    left, right = st.columns(2)
    with left:
        hist = prepare_window_distribution(windows, bins=40)
        fig_hist = px.bar(
            hist,
            x="bin_center",
            y="window_count",
            labels={
                "bin_center": "Traffic count per 5-min window (bin center)",
                "window_count": "Windows",
            },
        )
        fig_hist.update_traces(marker_color=PRIMARY, marker_line_width=0)
        render_chart(
            fig_hist,
            title="Traffic count distribution across windows",
            subtitle="40-bin histogram of traffic_count_total for completed five-minute windows",
            kicker="WINDOW DISTRIBUTION",
            source="traffic_window_metrics_v1 · traffic_count_total (40 bins)",
            height=335,
            legend=False,
            key="streaming_hist_chart",
        )
    with right:
        events = (
            windows["event_count"]
            .value_counts()
            .sort_index()
            .rename_axis("event_count")
            .reset_index(name="windows")
        )
        fig_events = px.bar(
            events,
            x="event_count",
            y="windows",
            labels={"event_count": "Events per window", "windows": "Windows"},
        )
        fig_events.update_traces(marker_color=ACCENT, marker_line_width=0)
        render_chart(
            fig_events,
            title="Contributing events per window",
            subtitle="Distribution of event_count across the 13,000 materialised windows",
            kicker="EVENT ACCOUNTING",
            source="traffic_window_metrics_v1 · event_count",
            height=335,
            legend=False,
            key="streaming_events_chart",
        )

    section_header(
        "Delivery accounting, checkpoint metadata & recovery case",
        "Side-topic routing, savepoint resume and duplicate-resend evidence from the recorded replay case",
        kicker="RECOVERY & BOUNDARY",
        right=badge("Recovery passed" if recovery_passed else "Recovery failed", "ok" if recovery_passed else "danger"),
    )
    left, right = st.columns([1.02, 1])
    with left:
        delivery_body = (
            f"<strong>Delivery guarantee:</strong> {evidence['delivery_guarantee_observed']} "
            "(at-least-once Kafka sink; no end-to-end exactly-once claim).<br/>"
            f"<strong>Source:</strong> {evidence['source_label']}<br/>"
            f"<strong>Late policy:</strong> {evidence['late_data_policy']}"
        )
        callout(
            delivery_body,
            kind="warn",
            title="Recorded delivery boundary",
            icon="shield",
        )
        render_panel(
            title="Side-topic routing & accounting",
            kicker="KAFKA ACCOUNTING",
            subtitle="Recorded message counts from streaming_evidence.json",
            body=mini_stats_html(
                [
                    ("Invalid messages read", f"{int(evidence['invalid_messages_read']):,}"),
                    ("Late messages read", f"{int(evidence['late_messages_read']):,}"),
                    ("Duplicate messages read", f"{int(evidence['duplicate_messages_read']):,}"),
                    ("Metrics messages read", f"{int(evidence['metrics_messages_read']):,}"),
                ]
            )
            + '<div class="sctp-panel-foot">Invalid breakdown: '
            + esc(
                ", ".join(f"{k}={v}" for k, v in evidence.get("invalid_breakdown", {}).items())
            )
            + " · outputs/streaming/streaming_evidence.json</div>",
            tone="amber",
        )
        side_rows = []
        role_map = {
            "traffic.window.metrics": "Completed five-minute window metrics",
            "traffic.events.invalid": "Malformed / invalid events routed aside",
            "traffic.events.duplicate": "Duplicate resends routed aside",
            "traffic.events.late": "Expired late events, never counted back",
        }
        for topic, end_value in evidence["topic_end_offsets"].items():
            beginning = evidence.get("topic_beginning_offsets", {}).get(topic, 0)
            retained = evidence.get("topic_retained_messages", {}).get(topic, end_value)
            side_rows.append(
                [
                    topic,
                    f"{int(beginning):,}",
                    f"{int(end_value):,}",
                    f"{int(retained):,}",
                    role_map.get(topic, "Recorded Kafka topic"),
                ]
            )
        render_table_panel(
            title="Kafka topic offsets",
            kicker="SIDE-TOPIC ROUTING",
            subtitle="Beginning / end offsets and retained messages recorded at replay completion",
            headers=["Topic", "Beginning offset", "End offset", "Retained messages", "Role"],
            rows=side_rows,
            aligns=["left", "right", "right", "right", "left"],
            compact=True,
            min_width=680,
            source="outputs/streaming/streaming_evidence.json · topic offsets",
            tone="violet",
        )
        callout(
            "Recorded delivery accounting: 13,000 distinct window rows; 5 invalid messages routed; "
            "2 duplicate messages routed; 1 late event routed to the late topic and not counted back; "
            "1 accepted open-tail event remains excluded from completed windows.",
            kind="note",
            title="Delivery accounting",
            icon="layers",
        )
        pre = recovery.get("pre_resume_offsets", {}).get("traffic.window.metrics", {}).get("total_end_offset")
        post = recovery.get("current_offsets", {}).get("traffic.window.metrics", {}).get("total_end_offset")
        checkpoint_body = mini_stats_html(
            [
                ("Bootstrap", recovery.get("bootstrap")),
                ("Metrics offset before resume", f"{pre:,}" if pre is not None else "n/a"),
                ("Metrics offset after resume", f"{post:,}" if post is not None else "n/a"),
                ("New rows after resume", f"{int(recovery.get('new_distinct_window_rows_after_resume', 0)):,}"),
            ]
        )
        checkpoint_body += (
            f'<div style="margin-top:8px;color:var(--sctp-text-soft);font-size:0.73rem;line-height:1.5">'
            f"<strong>Checkpoint note:</strong> {recovery.get('checkpoint_note', '')}<br/>"
            f"<strong>Backfill event-time range:</strong> "
            f"{' → '.join(recovery.get('backfill_event_time_range', []))}</div>"
            '<div class="sctp-panel-foot">evidence/AC08/recovery/recovery_verification.json</div>'
        )
        render_panel(
            title="Checkpoint & savepoint metadata",
            kicker="STATE RESTORE",
            subtitle="Offsets and checkpoint semantics recorded during the recovery verification",
            body=checkpoint_body,
            tone="cyan",
        )
    with right:
        timeline_body = timeline_html(
            [
                {
                    "title": "Savepoint taken and job stopped",
                    "meta": f"bootstrap {recovery.get('bootstrap')} · state/offset restore proven by savepoint resume",
                    "body": str(recovery.get("checkpoint_note", "")),
                    "kind": "ok",
                },
                {
                    "title": "Kafka outage during replay",
                    "meta": "Recorded outage while the Flink job was stopped",
                    "body": (
                        "No silent data loss: the job resumes from the savepoint and continues from the "
                        f"pre-resume metrics offset {pre:,}." if pre is not None else "Resume offsets recorded in recovery_verification.json."
                    ),
                    "kind": "warn",
                },
                {
                    "title": "Resume from savepoint",
                    "meta": (
                        f"metrics offset {pre:,} → {post:,} · new metrics messages "
                        f"{int(recovery.get('new_metrics_messages_after_resume', 0)):,}"
                    )
                    if pre is not None and post is not None
                    else "Offsets recorded in recovery_verification.json",
                    "body": (
                        f"Metrics growth confirmed={recovery.get('metrics_growth_confirmed')}; "
                        f"{int(recovery.get('new_distinct_window_rows_after_resume', 0)):,} new distinct window rows "
                        f"materialised within the backfill range."
                    ),
                    "kind": "ok" if recovery_passed else "warn",
                },
                {
                    "title": "Duplicate resend after restart",
                    "meta": f"resent event ID {recovery.get('resent_event_id')} · routed to duplicate topic count={recovery.get('resent_event_routed_to_duplicate_topic_count')}",
                    "body": (
                        f"Duplicate routing confirmed={recovery.get('duplicate_routing_confirmed')}; new duplicate "
                        f"messages after resume={int(recovery.get('new_duplicate_messages_after_resume', 0)):,}."
                    ),
                    "kind": "ok" if recovery.get("duplicate_routing_confirmed") else "warn",
                },
            ]
        )
        render_panel(
            title="Recovery timeline",
            kicker="SAVEPOINT RESUME CASE",
            subtitle="Recorded sequence from evidence/AC08/recovery/recovery_verification.json",
            body=timeline_body,
            tone="teal",
        )
        recovery_rows = [
            ["Recovery verification passed", str(recovery.get("passed"))],
            ["Metrics offset before resume", f"{pre:,}" if pre is not None else "n/a"],
            ["Metrics offset after resume", f"{post:,}" if post is not None else "n/a"],
            ["New metrics messages after resume", f"{int(recovery.get('new_metrics_messages_after_resume', 0)):,}"],
            ["New distinct window rows after resume", f"{int(recovery.get('new_distinct_window_rows_after_resume', 0)):,}"],
            ["Metrics growth confirmed", str(recovery.get("metrics_growth_confirmed"))],
            [
                "Duplicate resend routed to duplicate topic",
                f"{recovery.get('duplicate_routing_confirmed')} (count={recovery.get('resent_event_routed_to_duplicate_topic_count')})",
            ],
            ["Resent event ID", str(recovery.get("resent_event_id"))],
            ["Backfill event-time range", " → ".join(recovery.get("backfill_event_time_range", []))],
            ["Verification timestamp (UTC)", str(recovery.get("generated_at_utc"))],
        ]
        render_table_panel(
            title="Recovery verification checks",
            kicker="RECORDED CHECKS",
            headers=["Recovery check", "Recorded value"],
            rows=recovery_rows,
            aligns=["left", "left"],
            compact=True,
            max_height=300,
            source="evidence/AC08/recovery/recovery_verification.json",
            tone="teal",
        )
        with st.expander(
            "Savepoint completion, Kafka outage, resume & duplicate resend — preserved excerpts",
            expanded=False,
        ):
            for label, rel in [
                ("Savepoint completion", "evidence/AC08/recovery/02_savepoint.txt"),
                ("Kafka outage during replay", "evidence/AC08/recovery/04_kafka_outage.txt"),
                ("Resume from savepoint", "evidence/AC08/recovery/06_resume_from_savepoint.txt"),
                ("Duplicate resend after restart", "evidence/AC08/recovery/09_duplicate_resend.txt"),
            ]:
                try:
                    st.markdown(f"**{label}** — `{rel}`")
                    st.code(get_text(rel, max_chars=1400), language="text")
                except DashboardDataError as exc:
                    st.warning(str(exc))
