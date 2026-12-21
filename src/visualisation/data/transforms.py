"""Pure chart-data preparation helpers used by the SCTP dashboard.

Functions in this module never read files or hard-code business values. They
take already loaded DataFrames, validate the columns they need, and return
small aggregated frames for Plotly charts. Missing columns raise
:class:`DashboardDataError` with the exact field names so rendering fails
loudly instead of drawing misleading charts.
"""

from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

from .repository import DashboardDataError


def ensure_columns(frame: pd.DataFrame, columns: Iterable[str], context: str) -> None:
    """Raise a clear error when ``frame`` is missing required columns."""
    required = list(columns)
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise DashboardDataError(
            f"{context} is missing required column(s): {', '.join(missing)}. "
            f"Available columns: {', '.join(map(str, frame.columns))}."
        )


def _as_utc(frame: pd.DataFrame, column: str, context: str) -> pd.Series:
    ensure_columns(frame, [column], context)
    values = pd.to_datetime(frame[column], utc=True, errors="coerce")
    if values.isna().any():
        raise DashboardDataError(f"{context} contains invalid timestamps in '{column}'.")
    return values


def prepare_hourly_profile(hourly: pd.DataFrame) -> pd.DataFrame:
    """Average/median/max volume by UTC hour from traffic_hourly_v1."""
    context = "Hourly traffic profile"
    ensure_columns(hourly, ["window_start_utc", "traffic_volume_total"], context)
    data = pd.DataFrame(
        {
            "hour_of_day_utc": _as_utc(hourly, "window_start_utc", context).dt.hour,
            "traffic_volume_total": pd.to_numeric(hourly["traffic_volume_total"], errors="coerce"),
        }
    ).dropna()
    grouped = (
        data.groupby("hour_of_day_utc", as_index=False)["traffic_volume_total"]
        .agg(avg_volume="mean", median_volume="median", max_volume="max", observations="count")
        .sort_values("hour_of_day_utc")
        .reset_index(drop=True)
    )
    return grouped


def prepare_traffic_trends(hourly: pd.DataFrame, frequency: str = "MS") -> pd.DataFrame:
    """Aggregate hourly traffic into a time trend (monthly or daily average)."""
    context = "Traffic trend"
    ensure_columns(hourly, ["window_start_utc", "traffic_volume_total"], context)
    if frequency not in {"MS", "D"}:
        raise DashboardDataError(f"Unsupported trend frequency: {frequency}")
    data = pd.DataFrame(
        {
            "window_start_utc": _as_utc(hourly, "window_start_utc", context),
            "traffic_volume_total": pd.to_numeric(hourly["traffic_volume_total"], errors="coerce"),
        }
    ).dropna()
    naive_utc = data["window_start_utc"].dt.tz_convert("UTC").dt.tz_localize(None)
    data["period"] = naive_utc.dt.to_period("M" if frequency == "MS" else "D").dt.start_time
    grouped = (
        data.groupby("period", as_index=False)["traffic_volume_total"]
        .agg(avg_volume="mean", total_volume="sum", observations="count")
        .sort_values("period")
        .reset_index(drop=True)
    )
    return grouped


def prepare_hour_distribution(hourly: pd.DataFrame) -> pd.DataFrame:
    """Long frame of volume observations by UTC hour for box/violin charts."""
    context = "Hour-of-day distribution"
    ensure_columns(hourly, ["window_start_utc", "traffic_volume_total"], context)
    data = pd.DataFrame(
        {
            "hour_of_day_utc": _as_utc(hourly, "window_start_utc", context).dt.hour,
            "traffic_volume_total": pd.to_numeric(hourly["traffic_volume_total"], errors="coerce"),
        }
    ).dropna()
    data["hour_label"] = data["hour_of_day_utc"].map(lambda value: f"{int(value):02d}:00")
    return data.reset_index(drop=True)


def prepare_volume_histogram(hourly: pd.DataFrame, bins: int = 40) -> pd.DataFrame:
    """Histogram bins of hourly traffic volume from traffic_hourly_v1."""
    context = "Traffic volume distribution"
    ensure_columns(hourly, ["traffic_volume_total"], context)
    values = pd.to_numeric(hourly["traffic_volume_total"], errors="coerce").dropna().to_numpy()
    if values.size == 0:
        raise DashboardDataError(f"{context} has no numeric values.")
    counts, edges = np.histogram(values, bins=bins)
    return pd.DataFrame(
        {
            "bin_start": edges[:-1],
            "bin_end": edges[1:],
            "bin_center": (edges[:-1] + edges[1:]) / 2.0,
            "window_count": counts.astype(int),
        }
    )


def prepare_weekday_weekend(features: pd.DataFrame) -> pd.DataFrame:
    """Weekday vs weekend volume summary from traffic_features_v1 contract fields."""
    context = "Weekday vs weekend comparison"
    ensure_columns(
        features,
        ["is_weekend_utc", "traffic_volume_target", "window_start_utc"],
        context,
    )
    data = pd.DataFrame(
        {
            "is_weekend_utc": features["is_weekend_utc"].astype(bool),
            "traffic_volume_target": pd.to_numeric(features["traffic_volume_target"], errors="coerce"),
            "window_start_utc": _as_utc(features, "window_start_utc", context),
        }
    ).dropna(subset=["traffic_volume_target"])
    data["day_class"] = np.where(data["is_weekend_utc"], "weekend", "weekday")
    grouped = (
        data.groupby("day_class", as_index=False)["traffic_volume_target"]
        .agg(avg_volume="mean", median_volume="median", observations="count")
        .sort_values("day_class", ascending=False)
        .reset_index(drop=True)
    )
    return grouped


def prepare_feature_split_summary(features: pd.DataFrame) -> dict[str, pd.DataFrame | dict[str, object]]:
    """Temporal-split and feature summary from traffic_features_v1."""
    context = "Feature / temporal-split summary"
    ensure_columns(
        features,
        [
            "temporal_split",
            "traffic_volume_target",
            "traffic_volume_category",
            "lag_1_hour_available",
            "window_start_utc",
            "temporal_split_note",
        ],
        context,
    )
    data = features.copy()
    data["window_start_utc"] = _as_utc(data, "window_start_utc", context)
    split_counts = (
        data.groupby("temporal_split", as_index=False, observed=True)
        .agg(rows=("traffic_volume_target", "size"), avg_target=("traffic_volume_target", "mean"))
        .sort_values("temporal_split")
        .reset_index(drop=True)
    )
    category_counts = (
        data.groupby(["temporal_split", "traffic_volume_category"], as_index=False, observed=True)
        .size()
        .rename(columns={"size": "rows"})
        .sort_values(["temporal_split", "traffic_volume_category"])
        .reset_index(drop=True)
    )
    meta: dict[str, object] = {
        "total_rows": int(len(data)),
        "train_rows": int((data["temporal_split"] == "train").sum()),
        "test_rows": int((data["temporal_split"] == "test").sum()),
        "cutoff_note": str(data["temporal_split_note"].dropna().iloc[0]) if not data["temporal_split_note"].dropna().empty else "",
        "min_window": data["window_start_utc"].min(),
        "max_window": data["window_start_utc"].max(),
        "lag_available_rows": int(data["lag_1_hour_available"].astype(bool).sum()),
        "lag_missing_rows": int((~data["lag_1_hour_available"].astype(bool)).sum()),
        "feature_columns": [
            column
            for column in data.columns
            if column
            in {
                "hour_of_day_utc",
                "day_of_week_utc",
                "month_utc",
                "is_weekend_utc",
                "lag_1_hour_volume",
                "lag_1_hour_available",
                "traffic_volume_category",
            }
        ],
    }
    return {"split_counts": split_counts, "category_counts": category_counts, "meta": meta}


def prepare_streaming_timeseries(windows: pd.DataFrame, frequency: str = "h") -> pd.DataFrame:
    """Event-time window totals aggregated to a readable time series."""
    context = "Streaming window time series"
    ensure_columns(
        windows,
        ["window_start_utc", "traffic_count_total", "event_count", "road_id"],
        context,
    )
    data = pd.DataFrame(
        {
            "window_start_utc": _as_utc(windows, "window_start_utc", context),
            "traffic_count_total": pd.to_numeric(windows["traffic_count_total"], errors="coerce"),
            "event_count": pd.to_numeric(windows["event_count"], errors="coerce"),
            "road_id": windows["road_id"],
        }
    ).dropna(subset=["traffic_count_total", "event_count"])
    data["bucket"] = data["window_start_utc"].dt.floor(frequency)
    grouped = (
        data.groupby(["bucket", "road_id"], as_index=False)
        .agg(
            traffic_count_total=("traffic_count_total", "sum"),
            window_rows=("traffic_count_total", "size"),
            events=("event_count", "sum"),
        )
        .sort_values("bucket")
        .reset_index(drop=True)
    )
    return grouped


def prepare_window_distribution(windows: pd.DataFrame, bins: int = 40) -> pd.DataFrame:
    """Histogram of traffic_count_total across five-minute event-time windows."""
    context = "Streaming window traffic-count distribution"
    ensure_columns(windows, ["traffic_count_total"], context)
    values = pd.to_numeric(windows["traffic_count_total"], errors="coerce").dropna().to_numpy()
    if values.size == 0:
        raise DashboardDataError(f"{context} has no numeric values.")
    counts, edges = np.histogram(values, bins=bins)
    return pd.DataFrame(
        {
            "bin_start": edges[:-1],
            "bin_end": edges[1:],
            "bin_center": (edges[:-1] + edges[1:]) / 2.0,
            "window_count": counts.astype(int),
        }
    )


def prepare_window_event_counts(windows: pd.DataFrame) -> pd.DataFrame:
    """Counts of windows by event_count field."""
    context = "Streaming event-count distribution"
    ensure_columns(windows, ["event_count"], context)
    counts = (
        pd.to_numeric(windows["event_count"], errors="coerce")
        .dropna()
        .astype(int)
        .value_counts()
        .sort_index()
        .rename_axis("event_count")
        .reset_index(name="windows")
    )
    return counts
