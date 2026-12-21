"""SCTP Intelligence Console entrypoint (Streamlit).

Run with ``streamlit run src/visualisation/dashboard.py`` or via
``scripts/90_run_dashboard.ps1`` / ``scripts/95_start_dashboard.ps1``.

Every KPI, card, table and chart is derived from a verified product read-back
copy, a recorded machine-readable report or preserved evidence JSON. Page
renderers live in ``src/visualisation/pages/`` and shared visual components in
``src/visualisation/components/``. Missing or invalid sources raise
``DashboardDataError``, which is rendered as an explicit error panel rather
than substituting synthetic values.
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import streamlit as st

from src.visualisation.components import IDENTITY, error_panel, render_footer, render_source_info
from src.visualisation.components.layout import inject_css, render_sidebar_brand
from src.visualisation.data import DashboardDataError
from src.visualisation.pages.api_explorer import page_api_explorer
from src.visualisation.pages.discovery import page_semantic_discovery
from src.visualisation.pages.graph import page_mobility_graph
from src.visualisation.pages.overview import page_overview
from src.visualisation.pages.products import page_products
from src.visualisation.pages.quality import page_quality_performance
from src.visualisation.pages.streaming import page_streaming
from src.visualisation.pages.traffic import page_traffic

PAGES = [
    "Overview",
    "Traffic Analytics",
    "Streaming Analytics",
    "Data Products",
    "Quality & Performance",
    "Mobility Graph Analytics",
    "Semantic Data Discovery",
    "API Explorer",
]

st.set_page_config(
    page_title=IDENTITY["title"],
    page_icon="🚦",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_css()

_PAGE_RENDERERS = {
    "Overview": page_overview,
    "Traffic Analytics": page_traffic,
    "Streaming Analytics": page_streaming,
    "Data Products": page_products,
    "Quality & Performance": page_quality_performance,
    "Mobility Graph Analytics": page_mobility_graph,
    "Semantic Data Discovery": page_semantic_discovery,
    "API Explorer": page_api_explorer,
}


def load_page(page_name: str) -> None:
    try:
        renderer = _PAGE_RENDERERS.get(page_name)
        if renderer is not None:
            renderer()
    except DashboardDataError as exc:
        error_panel("Required verified source unavailable", str(exc))
    except (KeyError, ValueError, TypeError) as exc:
        error_panel("Unexpected artifact structure", f"{type(exc).__name__}: {exc}")
    finally:
        render_source_info(page_name)
        render_footer()


def main() -> None:
    render_sidebar_brand()
    requested_page = st.query_params.get("page")
    default_index = PAGES.index(requested_page) if requested_page in PAGES else 0
    page = st.sidebar.radio(
        "Dashboard pages",
        PAGES,
        index=default_index,
        key="page_navigation",
        label_visibility="collapsed",
    )
    st.sidebar.markdown("---")
    st.sidebar.caption(
        f"{IDENTITY['short_name']} · Student ID {IDENTITY['student_id']}\n\n"
        "Read-only local console over verified artifacts. Run scripts/90_run_dashboard.ps1 or "
        "scripts/95_start_dashboard.ps1 to bind 127.0.0.1:8501. No Spark/Kafka/Flink service is "
        "started by the dashboard."
    )
    load_page(page)


main()
