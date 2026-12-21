"""Data access and preparation utilities for the SCTP dashboard.

The dashboard reads only verified project artifacts. This package keeps the
filesystem, contract-validation, and chart-preparation logic separate from the
Streamlit UI so it can be unit tested without starting a server.
"""

from .repository import (
    DashboardDataError,
    PRODUCT_NAMES,
    ProductDataset,
    load_catalog,
    load_product_dataset,
    preflight,
    read_csv_artifact,
    read_json_artifact,
)
from .transforms import (
    ensure_columns,
    prepare_feature_split_summary,
    prepare_hourly_profile,
    prepare_streaming_timeseries,
    prepare_traffic_trends,
    prepare_volume_histogram,
    prepare_weekday_weekend,
    prepare_window_distribution,
)

__all__ = [
    "DashboardDataError",
    "PRODUCT_NAMES",
    "ProductDataset",
    "ensure_columns",
    "load_catalog",
    "load_product_dataset",
    "preflight",
    "prepare_feature_split_summary",
    "prepare_hourly_profile",
    "prepare_streaming_timeseries",
    "prepare_traffic_trends",
    "prepare_volume_histogram",
    "prepare_weekday_weekend",
    "prepare_window_distribution",
    "read_csv_artifact",
    "read_json_artifact",
]
