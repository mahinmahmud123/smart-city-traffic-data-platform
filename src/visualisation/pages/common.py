"""Shared cached artefact access, filters and small helpers for console pages."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

import pandas as pd
import streamlit as st

from src.visualisation.data import (
    DashboardDataError,
    ProductDataset,
    load_catalog,
    load_product_dataset,
    read_csv_artifact,
    read_json_artifact,
)


@st.cache_data(show_spinner=False)
def get_json(relative_path: str) -> dict[str, Any]:
    return read_json_artifact(relative_path)


@st.cache_data(show_spinner=False)
def get_csv(relative_path: str, parse_dates: tuple[str, ...] = ()) -> pd.DataFrame:
    return read_csv_artifact(relative_path, parse_dates=list(parse_dates) or None)


@st.cache_data(show_spinner=False)
def get_catalog() -> dict[str, Any]:
    return load_catalog()


@st.cache_data(show_spinner="Verifying product files, row counts and contract validation...")
def get_product(name: str) -> ProductDataset:
    return load_product_dataset(name, catalog=get_catalog())


@st.cache_data(show_spinner=False)
def get_text(relative_path: str, max_chars: int = 4000) -> str:
    from src.visualisation.data.repository import project_root

    path = project_root() / relative_path
    if not path.is_file():
        raise DashboardDataError(f"Required artifact not found: {relative_path}")
    return path.read_text(encoding="utf-8", errors="replace")[:max_chars]


def parse_junit(relative_path: str) -> dict[str, Any]:
    from src.visualisation.data.repository import project_root

    path = project_root() / relative_path
    if not path.is_file():
        raise DashboardDataError(f"Required test report not found: {relative_path}")
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    tests = sum(int(s.attrib.get("tests", 0)) for s in suites)
    failures = sum(int(s.attrib.get("failures", 0)) + int(s.attrib.get("errors", 0)) for s in suites)
    return {"tests": tests, "failures": failures, "suites": len(suites), "path": relative_path}


def hidden_native_dataframe(frame: pd.DataFrame, key: str) -> None:
    """Emit a native dataframe inside a CSS-hidden keyed container (AppTest only)."""
    safe_key = "".join(ch if ch.isalnum() or ch in "_-" else "-" for ch in key)
    with st.container(key=f"sctp_native_{safe_key}"):
        st.dataframe(frame, use_container_width=True, hide_index=True)


def apply_hourly_filters(
    hourly: pd.DataFrame,
    *,
    start_date: Any,
    end_date: Any,
    hour_range: tuple[int, int],
    day_type: str,
    road_id: str,
    direction: str,
) -> pd.DataFrame:
    data = hourly.copy()
    data["_ts"] = pd.to_datetime(data["window_start_utc"], utc=True)
    data["_hour"] = data["_ts"].dt.hour
    data["_weekday"] = data["_ts"].dt.dayofweek < 5
    mask = (
        (data["_ts"].dt.date >= start_date)
        & (data["_ts"].dt.date <= end_date)
        & (data["_hour"] >= hour_range[0])
        & (data["_hour"] <= hour_range[1])
        & (data["road_id"] == road_id)
        & (data["direction"] == direction)
    )
    if day_type == "Weekday only":
        mask &= data["_weekday"]
    elif day_type == "Weekend only":
        mask &= ~data["_weekday"]
    return data.loc[mask, list(hourly.columns)].reset_index(drop=True)


def apply_feature_filters(
    features: pd.DataFrame,
    *,
    start_date: Any,
    end_date: Any,
    hour_range: tuple[int, int],
    road_id: str,
    direction: str,
) -> pd.DataFrame:
    data = features.copy()
    data["_ts"] = pd.to_datetime(data["window_start_utc"], utc=True)
    hour_values = (
        pd.to_numeric(data["hour_of_day_utc"], errors="coerce")
        if "hour_of_day_utc" in data.columns
        else data["_ts"].dt.hour
    )
    mask = (
        (data["_ts"].dt.date >= start_date)
        & (data["_ts"].dt.date <= end_date)
        & (hour_values >= hour_range[0])
        & (hour_values <= hour_range[1])
        & (data["road_id"] == road_id)
        & (data["direction"] == direction)
    )
    return data.loc[mask, list(features.columns)].reset_index(drop=True)


def short(text: Any, limit: int = 80) -> str:
    value = str(text or "")
    return value if len(value) <= limit else value[: limit - 1] + "…"
