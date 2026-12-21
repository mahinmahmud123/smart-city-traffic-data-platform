"""Page: Traffic Analytics — I-94 hourly product and temporal feature product."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.visualisation.components.cards import mini_stats_html, render_info_grid, render_kpi_grid
from src.visualisation.components.charts import ACCENT, BLUE, PRIMARY, TEAL, render_chart
from src.visualisation.components.layout import (
    callout,
    error_panel,
    render_brand_header,
    render_source_caption,
    section_header,
)
from src.visualisation.components.tables import badge, raw, table_html
from src.visualisation.components.theme import COLORS
from src.visualisation.data import (
    DashboardDataError,
    prepare_feature_split_summary,
    prepare_hourly_profile,
    prepare_traffic_trends,
    prepare_volume_histogram,
    prepare_weekday_weekend,
)

from .common import apply_feature_filters, apply_hourly_filters, get_product

_PAGE = "Traffic Analytics"


def _spark(values: object, limit: int = 28) -> list[float]:
    try:
        series = [float(v) for v in list(values) if v is not None]
    except (TypeError, ValueError):
        return []
    return series[-limit:]


def page_traffic() -> None:
    render_brand_header(
        _PAGE,
        "Traffic Monitoring Center · I-94 hourly traffic product and leakage-safe temporal feature product",
    )
    try:
        hourly_ds = get_product("traffic_hourly_v1")
        feature_ds = get_product("traffic_features_v1")
    except DashboardDataError as exc:
        error_panel("Traffic products unavailable", str(exc))
        return

    hourly = hourly_ds.frame.copy()
    features = feature_ds.frame.copy()
    hourly["window_start_utc"] = pd.to_datetime(hourly["window_start_utc"], utc=True)
    features["window_start_utc"] = pd.to_datetime(features["window_start_utc"], utc=True)

    callout(
        "Semantics: this page shows a single I-94 westbound segment (I94-WB), not a city-wide "
        "network. Local source timestamps use a fixed UTC-06:00 interpretation; no weather join "
        "or imputation is applied. Weather and NYC TLC trips are kept separate.",
        kind="replay",
        title="Scope & semantics",
        icon="shield",
    )
    section_header(
        "Temporal & filter workspace",
        "Filter both traffic products by date, UTC hour, day type, road ID and direction",
        kicker="FILTER TOOLBAR",
        right=badge("traffic_hourly_v1 + traffic_features_v1", "info"),
    )

    min_date = hourly["window_start_utc"].min().date()
    max_date = hourly["window_start_utc"].max().date()
    roads = sorted(hourly["road_id"].dropna().astype(str).unique().tolist())
    directions = sorted(hourly["direction"].dropna().astype(str).unique().tolist())

    with st.container(key="traffic-toolbar"):
        st.markdown(
            '<div class="sctp-panel-kicker">ACTUAL FIELDS · traffic_hourly_v1 / traffic_features_v1</div>',
            unsafe_allow_html=True,
        )
        col1, col2, col3, col4, col5, col6 = st.columns([1.25, 1.25, 2.0, 1.35, 1.05, 1.05])
        with col1:
            start_date = st.date_input(
                "Start date (UTC)",
                value=min_date,
                min_value=min_date,
                max_value=max_date,
                key="traffic_start_date",
            )
        with col2:
            end_date = st.date_input(
                "End date (UTC)",
                value=max_date,
                min_value=min_date,
                max_value=max_date,
                key="traffic_end_date",
            )
        with col3:
            hour_range = st.slider(
                "UTC hour range",
                min_value=0,
                max_value=23,
                value=(0, 23),
                key="traffic_hour_range",
            )
        with col4:
            day_type = st.selectbox(
                "Day type",
                ["All days", "Weekday only", "Weekend only"],
                key="traffic_day_type",
            )
        with col5:
            road_id = st.selectbox("Road ID", roads, key="traffic_road_id")
        with col6:
            direction = st.selectbox("Direction", directions, key="traffic_direction")

    if start_date > end_date:
        st.warning("Start date is after end date; adjust the filter to see data.")
        return

    filtered_hourly = apply_hourly_filters(
        hourly,
        start_date=start_date,
        end_date=end_date,
        hour_range=hour_range,
        day_type=day_type,
        road_id=road_id,
        direction=direction,
    )
    filtered_features = apply_feature_filters(
        features,
        start_date=start_date,
        end_date=end_date,
        hour_range=hour_range,
        road_id=road_id,
        direction=direction,
    )

    render_source_caption(
        f"traffic_hourly_v1 ({hourly_ds.validation['rows_checked']:,} rows contract-validated; "
        "evidence/AC07/readback_copies/traffic_hourly_v1/)"
    )
    if filtered_hourly.empty:
        st.warning("No traffic_hourly_v1 rows match the selected filters; no chart is drawn.")
        return
    profile = prepare_hourly_profile(filtered_hourly)
    peak = profile.loc[profile["avg_volume"].idxmax()]
    total_vehicles = int(filtered_hourly["traffic_volume_total"].sum())
    daily_avg = (
        filtered_hourly.assign(_day=filtered_hourly["window_start_utc"].dt.date)
        .groupby("_day")["traffic_volume_total"]
        .mean()
        .sort_index()
        .tail(28)
    )
    kpi_items = [
        {
            "label": "Filtered hours",
            "value": f"{len(filtered_hourly):,}",
            "description": "Hourly rows matching all active filters",
            "icon": "clock",
            "accent": "cyan",
            "status": "In view",
            "status_kind": "info",
            "meter": len(filtered_hourly) / max(len(hourly), 1),
            "meter_label": f"{len(filtered_hourly) / max(len(hourly), 1) * 100:.1f}% of all road-hours",
        },
        {
            "label": "Average vehicles / hour",
            "value": f"{filtered_hourly['traffic_volume_total'].mean():,.1f}",
            "description": "Mean traffic_volume_total for filtered hours",
            "icon": "chart",
            "accent": "teal",
            "status": "Mean",
            "status_kind": "ok",
            "spark": _spark(daily_avg.tolist()),
            "spark_label": "daily mean · last 28 days",
        },
        {
            "label": "Total vehicles",
            "value": f"{total_vehicles / 1_000_000:.1f} M",
            "description": f"Exact sum: {total_vehicles:,} vehicles",
            "icon": "road",
            "accent": "blue",
            "spark": _spark(profile["avg_volume"].tolist(), 24),
            "spark_label": "hourly profile 00→23 UTC",
        },
        {
            "label": "Peak average hour",
            "value": f"{int(peak['hour_of_day_utc']):02d}:00 UTC",
            "description": f"Peak average volume: {peak['avg_volume']:,.0f} vehicles/hour",
            "icon": "bolt",
            "accent": "amber",
            "status": f"{int(peak['observations']):,} obs",
            "status_kind": "warn",
        },
        {
            "label": "Peak avg volume",
            "value": f"{peak['avg_volume']:,.0f}",
            "description": "Vehicles per hour at the peak average UTC hour",
            "icon": "gauge",
            "accent": "violet",
            "meter": float(peak["avg_volume"]) / float(profile["avg_volume"].max() or 1.0),
            "meter_label": "share of the peak hourly average",
        },
    ]
    render_kpi_grid(kpi_items, hidden_native_key="sctp_native_traffic_kpi", cols=5)

    section_header(
        "Traffic flow analysis",
        f"Filtered rows {len(filtered_hourly):,} · {start_date} → {end_date} · "
        f"{int(hour_range[0]):02d}:00–{int(hour_range[1]):02d}:00 UTC · {day_type}",
        kicker="I-94 WESTBOUND",
        right=raw(badge(road_id, "info").value + badge(direction, "neutral").value),
    )

    fig = go.Figure()
    fig.add_bar(
        x=profile["hour_of_day_utc"],
        y=profile["avg_volume"],
        name="Average volume",
        marker=dict(color=PRIMARY, line=dict(width=0)),
        hovertemplate="%{x:02d}:00 UTC<br>Average %{y:,.0f} vehicles/hour<extra></extra>",
    )
    fig.add_scatter(
        x=profile["hour_of_day_utc"],
        y=profile["median_volume"],
        mode="lines+markers",
        name="Median volume",
        line=dict(color=ACCENT, width=2.2, shape="spline", smoothing=0.6),
        marker=dict(size=4.5, color=ACCENT, line=dict(width=1, color="#0B0B0D")),
        hovertemplate="%{x:02d}:00 UTC<br>Median %{y:,.0f} vehicles/hour<extra></extra>",
    )
    fig.update_xaxes(dtick=1, title="UTC hour")
    fig.update_yaxes(title="Vehicles per hour")
    render_chart(
        fig,
        title="Hourly traffic profile (filtered observations)",
        subtitle="Average and median vehicles per hour by UTC hour across the active filter selection",
        kicker="TRAFFIC RHYTHM",
        source="traffic_hourly_v1 · window_start_utc, traffic_volume_total · evidence/AC07/readback_copies/traffic_hourly_v1/",
        height=370,
        key="traffic_profile_chart",
    )

    left, right = st.columns(2)
    with left:
        trend = prepare_traffic_trends(filtered_hourly, frequency="MS")
        fig_trend = px.line(
            trend,
            x="period",
            y="avg_volume",
            markers=True,
            labels={"period": "UTC month", "avg_volume": "Average vehicles / hour"},
        )
        fig_trend.update_traces(
            line=dict(color=PRIMARY, width=2.4, shape="spline", smoothing=0.4),
            marker=dict(size=5, color=PRIMARY, line=dict(width=1, color="#0B0B0D")),
            fill="tozeroy",
            fillcolor="rgba(245, 166, 35, 0.08)",
            hovertemplate="%{x|%b %Y}<br>Average %{y:,.0f} vehicles/hour<extra></extra>",
        )
        render_chart(
            fig_trend,
            title="Monthly traffic trend",
            subtitle="Average vehicles per hour by UTC month (available observations)",
            kicker="MONTHLY ANALYSIS",
            source="traffic_hourly_v1 · aggregated to UTC month",
            height=340,
            legend=False,
            key="traffic_trend_chart",
        )
    with right:
        hour_dist = filtered_hourly.copy()
        hour_dist["hour_label"] = hour_dist["window_start_utc"].dt.hour.map(lambda v: f"{int(v):02d}:00")
        fig_box = px.box(
            hour_dist,
            x="hour_label",
            y="traffic_volume_total",
            points=False,
            labels={"hour_label": "UTC hour", "traffic_volume_total": "Vehicles per hour"},
            color_discrete_sequence=[BLUE],
        )
        fig_box.update_traces(
            line=dict(color=BLUE, width=1.5),
            fillcolor="rgba(240, 68, 56, 0.18)",
            marker=dict(color=BLUE),
        )
        fig_box.update_xaxes(dtick=2)
        render_chart(
            fig_box,
            title="Hour-of-day volume distribution",
            subtitle="One box per UTC hour across filtered observations",
            kicker="DISTRIBUTION",
            source="traffic_hourly_v1 · window_start_utc, traffic_volume_total",
            height=340,
            legend=False,
            key="traffic_box_chart",
        )

    left, right = st.columns(2)
    with left:
        hist = prepare_volume_histogram(filtered_hourly, bins=40)
        fig_hist = px.bar(
            hist,
            x="bin_center",
            y="window_count",
            labels={"bin_center": "Vehicles per hour (bin center)", "window_count": "Hours"},
        )
        fig_hist.update_traces(
            marker_color=PRIMARY,
            marker_line_width=0,
            hovertemplate="≈%{x:,.0f} vehicles/hour<br>%{y:,} hours<extra></extra>",
        )
        render_chart(
            fig_hist,
            title="Hourly traffic volume distribution",
            subtitle="40-bin histogram of traffic_volume_total for filtered hours",
            kicker="VOLUME HISTOGRAM",
            source="traffic_hourly_v1 · traffic_volume_total (40 bins)",
            height=330,
            legend=False,
            key="traffic_hist_chart",
        )
    with right:
        if filtered_features.empty:
            render_source_caption("traffic_features_v1 · is_weekend_utc, traffic_volume_target")
            callout(
                "No traffic_features_v1 rows match the date/hour/road filters; the weekday vs "
                "weekend comparison is omitted.",
                kind="warn",
            )
        else:
            weekly = prepare_weekday_weekend(filtered_features)
            fig_week = px.bar(
                weekly,
                x="day_class",
                y="avg_volume",
                color="day_class",
                text_auto=".2f",
                color_discrete_sequence=[PRIMARY, ACCENT],
                labels={"day_class": "", "avg_volume": "Average vehicles / hour"},
            )
            fig_week.update_traces(textposition="outside", marker_line_width=0, cliponaxis=False)
            fig_week.update_yaxes(rangemode="tozero")
            render_chart(
                fig_week,
                title="Weekday vs weekend average volume",
                subtitle="Mean traffic_volume_target by is_weekend_utc within the active filters",
                kicker="WEEKDAY / WEEKEND",
                source="traffic_features_v1 · is_weekend_utc, traffic_volume_target",
                height=330,
                legend=False,
                key="traffic_week_chart",
            )

    section_header(
        "Feature and temporal-split summary",
        "traffic_features_v1 full product (not filtered for split totals) · leakage-safe chronological split",
        kicker="FEATURE ENGINEERING",
        right=badge("No model training", "neutral"),
    )
    render_source_caption(
        "traffic_features_v1 (full product, not filtered for split totals) · "
        "evidence/AC07/readback_copies/traffic_features_v1/"
    )
    split = prepare_feature_split_summary(features)
    meta = split["meta"]
    total_rows = int(meta["total_rows"])
    split_metrics = [
        {
            "label": "Total feature rows",
            "value": f"{total_rows:,}",
            "description": "Full traffic_features_v1 product row count",
            "icon": "layers",
            "accent": "cyan",
            "status": "Verified",
            "status_kind": "ok",
        },
        {
            "label": "Train split rows",
            "value": f"{int(meta['train_rows']):,}",
            "description": "Chronologically earlier observations assigned to train",
            "icon": "clock",
            "accent": "teal",
            "status": "Train",
            "status_kind": "ok",
            "meter": int(meta["train_rows"]) / max(total_rows, 1),
            "meter_label": f"{int(meta['train_rows']) / max(total_rows, 1) * 100:.1f}% of feature rows",
        },
        {
            "label": "Test split rows",
            "value": f"{int(meta['test_rows']):,}",
            "description": "Latest observations held out chronologically for test",
            "icon": "target",
            "accent": "amber",
            "status": "Test",
            "status_kind": "warn",
            "meter": int(meta["test_rows"]) / max(total_rows, 1),
            "meter_label": f"{int(meta['test_rows']) / max(total_rows, 1) * 100:.1f}% of feature rows",
        },
        {
            "label": "Lag-1 available rows",
            "value": f"{int(meta['lag_available_rows']):,}",
            "description": "Rows with an observed prior-hour volume lag",
            "icon": "link",
            "accent": "violet",
            "meter": int(meta["lag_available_rows"]) / max(total_rows, 1),
            "meter_label": "prior-hour lag availability",
        },
        {
            "label": "Lag-1 missing rows",
            "value": f"{int(meta['lag_missing_rows']):,}",
            "description": "Rows where the prior UTC hour is absent (null lag)",
            "icon": "alert",
            "accent": "red",
            "status": "Null lag",
            "status_kind": "warn",
        },
    ]
    render_kpi_grid(split_metrics, hidden_native_key="sctp_native_traffic_split", cols=5)
    st.caption(
        f"Chronological split note: {meta['cutoff_note']}. Split totals must remain 32,128 train / "
        "8,437 test; the target is an observed label, not a prediction-time feature. No model "
        "training, random split or future-data leakage is performed by this dashboard."
    )

    categories = split["category_counts"]
    category_totals = (
        categories.groupby("traffic_volume_category")["rows"].sum().sort_values(ascending=False)
        if not categories.empty
        else pd.Series(dtype=float)
    )
    target_definition = (
        str(features["target_definition"].dropna().iloc[0])
        if "target_definition" in features.columns and features["target_definition"].notna().any()
        else "Observed hourly traffic volume label"
    )
    render_info_grid(
        [
            {
                "title": "Chronological split integrity",
                "kicker": "TEMPORAL BOUNDARY",
                "icon": "clock",
                "accent": "teal",
                "status": "Leakage-safe",
                "status_kind": "ok",
                "body": (
                    f"<strong>Cutoff:</strong> {str(meta['cutoff_note'])}<br/>"
                    "Every train row precedes every test row in UTC order; no random shuffle is applied."
                ),
                "footer": "traffic_features_v1 · temporal_split, window_start_utc",
            },
            {
                "title": "Lag-1 & target semantics",
                "kicker": "FEATURE CONTRACT",
                "icon": "layers",
                "accent": "violet",
                "status": "Observed label",
                "status_kind": "info",
                "body": (
                    f"<strong>Target definition:</strong> {target_definition}<br/>"
                    f"Lag-1 available for {int(meta['lag_available_rows']):,} rows and missing for "
                    f"{int(meta['lag_missing_rows']):,} rows; null lag is never imputed."
                ),
                "footer": "traffic_features_v1 · lag_1_hour_available, lag_1_hour_volume, target_definition",
            },
            {
                "title": "Volume category mix",
                "kicker": "OBSERVED LABELS",
                "icon": "chart",
                "accent": "cyan",
                "status": f"{len(category_totals)} categories",
                "status_kind": "info",
                "body": mini_stats_html(
                    [(str(name), f"{int(value):,}") for name, value in category_totals.items()]
                ),
                "footer": "traffic_features_v1 · traffic_volume_category across train + test",
            },
        ],
        cols=3,
    )

    left, right = st.columns(2)
    with left:
        split_counts = split["split_counts"].copy()
        fig_split = px.bar(
            split_counts,
            x="temporal_split",
            y="rows",
            color="temporal_split",
            text="rows",
            color_discrete_sequence=[PRIMARY, ACCENT],
            labels={"temporal_split": "Temporal split", "rows": "Rows"},
        )
        fig_split.update_traces(textposition="outside", marker_line_width=0, cliponaxis=False)
        fig_split.update_yaxes(rangemode="tozero", title="Rows")
        render_chart(
            fig_split,
            title="Temporal split row counts",
            subtitle="32,128 chronological train rows and 8,437 held-out test rows",
            kicker="TRAIN / TEST",
            source="traffic_features_v1 · temporal_split",
            height=330,
            legend=False,
            key="traffic_split_chart",
        )
    with right:
        fig_cat = px.bar(
            categories,
            x="temporal_split",
            y="rows",
            color="traffic_volume_category",
            barmode="group",
            labels={
                "temporal_split": "Temporal split",
                "rows": "Rows",
                "traffic_volume_category": "Volume category",
            },
        )
        fig_cat.update_traces(marker_line_width=0)
        render_chart(
            fig_cat,
            title="Volume categories by temporal split",
            subtitle="Observed traffic_volume_target category counts in train and test",
            kicker="CATEGORY MIX",
            source="traffic_features_v1 · traffic_volume_category",
            height=330,
            key="traffic_category_chart",
        )
    with st.expander("Feature and temporal-split table details", expanded=False):
        split_rows = [
            [row["temporal_split"], f"{int(row['rows']):,}", f"{int(row['rows']) / max(total_rows, 1) * 100:.1f}%"]
            for _, row in split_counts.iterrows()
        ]
        st.markdown(
            table_html(
                ["Temporal split", "Rows", "Share"],
                split_rows,
                aligns=["left", "right", "right"],
                compact=True,
                min_width=520,
            ),
            unsafe_allow_html=True,
        )
        category_rows = [
            [row["temporal_split"], row["traffic_volume_category"], f"{int(row['rows']):,}"]
            for _, row in categories.iterrows()
        ]
        st.markdown(
            table_html(
                ["Temporal split", "Volume category", "Rows"],
                category_rows,
                aligns=["left", "left", "right"],
                compact=True,
                min_width=520,
            ),
            unsafe_allow_html=True,
        )
