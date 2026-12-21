"""Premium HUD page chrome and shared presentation components for SCTP.

The layout module owns the design-system stylesheet, compact top command bar,
truthful status chips, callouts, replay banner, traceability expander, search
result cards and legacy helper wrappers. Colours and navigation groups come
exclusively from ``theme.py``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from typing import Any

import streamlit as st

from src.visualisation.data.source_trace import entries_for_page

from .cards import icon_svg, render_kpi_grid
from .styles import CONSOLE_CSS
from .tables import RawHTML, badge, table_html

# Keep the official identity constants literal so source-level identity checks
# and the rendered dashboard cannot drift apart.
IDENTITY: dict[str, str] = {
    "title": "Smart City Traffic Data Platform",
    "short_name": "SCTP",
    "subtitle": "Distributed Traffic Analytics and Streaming Platform",
    "student_id": "231091015",
}


def _api_live_state() -> tuple[bool, str]:
    """Return the actual local REST API reachability for the command bar.

    This calls only ``/health`` and never opens the Qdrant discovery index.
    Spark, Kafka, Flink and HDFS are deliberately reported as recorded snapshot
    status, not live services.
    """
    from src.visualisation.data.api_client import ApiServiceError, get_health

    try:
        health = get_health(timeout=1.5)
    except ApiServiceError:
        return False, "OFFLINE"
    data = health.get("data") if isinstance(health, dict) else {}
    if isinstance(data, dict) and data.get("status") == "ok":
        return True, "ONLINE"
    return False, "OFFLINE"


def api_live_state() -> tuple[bool, str]:
    """Public truthful status helper for SOC/NOC system-health panels."""
    return _api_live_state()


@st.cache_data(show_spinner=False)
def _recorded_snapshot_times() -> dict[str, str]:
    from src.visualisation.data.repository import DashboardDataError, read_json_artifact

    snapshot: dict[str, str] = {}
    try:
        batch = read_json_artifact("outputs/reports/spark_batch_summary.json")
        snapshot["batch"] = str(batch.get("finished_at_utc") or "recorded")
    except DashboardDataError:
        snapshot["batch"] = "recorded evidence"
    try:
        streaming = read_json_artifact("outputs/streaming/streaming_evidence.json")
        snapshot["streaming"] = str(streaming.get("generated_at_utc") or "recorded")
    except DashboardDataError:
        snapshot["streaming"] = "recorded evidence"
    return snapshot


@st.cache_data(show_spinner=False)
def _governance_counts() -> dict[str, int]:
    """Read the recorded acceptance matrices (never inferred)."""
    from src.visualisation.data.repository import DashboardDataError, read_json_artifact

    counts = {"core_verified": 0, "core_total": 0, "ext_verified": 0, "ext_total": 0}
    try:
        core = read_json_artifact("evidence/acceptance_matrix.json").get("summary", {})
        counts["core_verified"] = int(core.get("verified", 0))
        counts["core_total"] = int(core.get("total", 0))
    except (DashboardDataError, ValueError, TypeError):
        pass
    try:
        ext = read_json_artifact("evidence/extensions/extension_acceptance_matrix.json").get("summary", {})
        counts["ext_verified"] = int(ext.get("verified", 0))
        counts["ext_total"] = int(ext.get("total", 0))
    except (DashboardDataError, ValueError, TypeError):
        pass
    return counts


def inject_css() -> None:
    st.markdown(CONSOLE_CSS, unsafe_allow_html=True)


def _right_html(right: Any) -> str:
    if right is None:
        return ""
    if isinstance(right, RawHTML):
        return right.value
    if hasattr(right, "value") and not isinstance(right, str):
        return str(right.value)
    return str(right)


def _command_chips_html(verified_at: str | None = None, *, page_name: str = "Console") -> str:
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    snapshots = _recorded_snapshot_times()
    batch_ts = str(snapshots.get("batch") or "recorded evidence")
    if verified_at:
        verified_display = str(verified_at)
        verified_note = f"{page_name} · recorded artifact timestamp"
    else:
        verified_display = batch_ts
        verified_note = "Recorded pipeline run · not a live freshness probe"
    api_ok, api_status = _api_live_state()
    status_class = "online" if api_ok else "offline"
    counts = _governance_counts()
    return f"""
      <div class="sctp-hud-chip">
        <div class="k"><span class="sctp-status-dot recorded"></span>Dashboard refresh</div>
        <div class="v">{now_utc}</div>
        <div class="n">Session render clock · reload to refresh</div>
      </div>
      <div class="sctp-hud-chip">
        <div class="k"><span class="sctp-status-dot recorded"></span>Verified data snapshot</div>
        <div class="v">{escape(verified_display)}</div>
        <div class="n">{escape(verified_note)}</div>
      </div>
      <div class="sctp-hud-chip">
        <div class="k"><span class="sctp-status-dot {status_class}"></span>Live service check</div>
        <div class="v"><span class="sctp-status-text {status_class}">REST API {api_status}</span> · pipeline not live</div>
        <div class="n">Real GET /health probe · Spark/Kafka/Flink recorded only</div>
      </div>
      <div class="sctp-hud-chip">
        <div class="k"><span class="sctp-status-dot online"></span>Acceptance governance</div>
        <div class="v">AC {counts['core_verified']}/{counts['core_total']} · X01–X05 {counts['ext_verified']}/{counts['ext_total']}</div>
        <div class="n">Recorded acceptance matrices · no live inference</div>
      </div>
    """


def render_sidebar_brand() -> None:
    st.sidebar.markdown(
        f"""
        <div class="sctp-brand-card">
          <span class="sctp-panel-corner tl"></span><span class="sctp-panel-corner br"></span>
          <div class="sctp-brand-row">
            <div class="sctp-brand-mark">SC</div>
            <div>
              <div class="sctp-side-brand">{IDENTITY['short_name']}</div>
              <div class="sctp-side-sub">{IDENTITY['title']}<br/>{IDENTITY['subtitle']}</div>
            </div>
          </div>
          <div class="sctp-brand-ops">SOC / NOC OPERATIONS CONSOLE</div>
          <div class="sctp-brand-meta">
            <span>{IDENTITY['short_name']} · {IDENTITY['student_id']}</span>
            <span>LOCAL / READ-ONLY</span>
          </div>
        </div>
        <div class="sctp-nav-label">Operations Menu</div>
        """,
        unsafe_allow_html=True,
    )


def render_command_bar(page_name: str, verified_at: str | None = None) -> None:
    """Render the compact truth-preserving status chips (refresh, snapshot, health)."""
    st.markdown(
        f'<div class="sctp-hud-grid" style="margin:0 0 10px;">{_command_chips_html(verified_at, page_name=page_name)}</div>',
        unsafe_allow_html=True,
    )


def render_brand_header(
    page_name: str,
    page_description: str,
    *,
    verified_at: str | None = None,
) -> None:
    """Render the compact top command bar with title, description and real status."""
    st.markdown(
        f"""
        <div class="sctp-topbar">
          <span class="sctp-panel-corner tl"></span><span class="sctp-panel-corner br"></span>
          <div class="sctp-topbar-left">
            <div class="sctp-eyebrow-row">
              <div class="sctp-badge">{IDENTITY['short_name']} · {IDENTITY['student_id']}</div>
              <div class="sctp-view-pill">SOC / NOC OPERATIONS / {escape(page_name)}</div>
            </div>
            <div class="sctp-identity-line">{IDENTITY['title']} · {IDENTITY['subtitle']}</div>
            <h1>{escape(page_name)}</h1>
            <div class="sctp-topbar-desc">{escape(page_description)}</div>
          </div>
          <div class="sctp-hud-grid">{_command_chips_html(verified_at, page_name=page_name)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section_header(
    title: str,
    subtitle: str = "",
    *,
    kicker: str = "",
    right: Any = None,
) -> None:
    """Render a consistent section heading with optional kicker, subtitle and right slot."""
    kicker_html = f'<div class="sctp-sec-kicker">{escape(kicker)}</div>' if kicker else ""
    sub_html = f'<div class="sctp-sec-sub">{escape(subtitle)}</div>' if subtitle else ""
    right_html = f'<div class="sctp-sec-right">{_right_html(right)}</div>' if right is not None else ""
    st.markdown(
        f"""
        <div class="sctp-sec-head">
          <div class="sctp-sec-main">{kicker_html}
            <div class="sctp-sec-title">{escape(title)}</div>{sub_html}
          </div>{right_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_source_caption(text: str) -> None:
    st.markdown(f'<div class="sctp-source">Source · {escape(str(text))}</div>', unsafe_allow_html=True)


def callout(
    message: str,
    kind: str = "note",
    *,
    title: str | None = None,
    icon: str | None = None,
) -> None:
    """Render an alert/callout card. ``message`` may contain local safe HTML."""
    css_kind = {
        "note": "note",
        "info": "note",
        "warn": "warn",
        "warning": "warn",
        "ok": "ok",
        "success": "ok",
        "replay": "replay",
        "danger": "danger",
        "error": "danger",
    }.get(kind, "note")
    default_icon = {
        "note": "link",
        "warn": "alert",
        "ok": "check",
        "replay": "stream",
        "danger": "alert",
    }.get(css_kind, "link")
    title_html = f'<div class="sctp-callout-title">{escape(title)}</div>' if title else ""
    st.markdown(
        f"""
        <div class="sctp-callout sctp-callout-{css_kind}">
          <div class="sctp-callout-icon">{icon_svg(icon or default_icon, size=15)}</div>
          <div class="sctp-callout-body">{title_html}{message}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def replay_banner(title: str, subtitle: str, tag: str = "NOT LIVE · HISTORICAL EVIDENCE") -> None:
    """Prominent, unambiguous historical replay banner (never a live badge)."""
    st.markdown(
        f"""
        <div class="sctp-replay-banner">
          <div class="sctp-replay-title">{escape(title)}</div>
          <div class="sctp-replay-tag">{escape(tag)}</div>
          <div class="sctp-replay-sub">{escape(subtitle)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_architecture_strip(cards: list[dict[str, str]]) -> None:
    """Render compact architecture/overview cards from simple text dictionaries."""
    if not cards:
        return
    items = "".join(
        (
            f'<div class="sctp-arch-card">'
            f'<div class="sctp-arch-num">{escape(card.get("kicker", ""))}</div>'
            f'<div class="sctp-arch-title">{escape(card.get("title", ""))}</div>'
            f'<div class="sctp-arch-desc">{escape(card.get("description", ""))}</div>'
            f"</div>"
        )
        for card in cards
    )
    st.markdown(f'<div class="sctp-arch-grid">{items}</div>', unsafe_allow_html=True)


def render_product_card(
    name: str,
    rows: str,
    meta: str,
    status: str,
    *,
    kicker: str = "Official T07 product",
    extension: bool = False,
    status_warn: bool = False,
) -> None:
    """Render a single product card (legacy helper; new grids use cards.render_product_grid)."""
    cls = "sctp-product-card extension" if extension else "sctp-product-card"
    pill_cls = "sctp-pill sctp-pill-warn" if status_warn else "sctp-pill sctp-pill-ok"
    st.markdown(
        f"""
        <div class="{cls}">
          <span class="sctp-panel-corner tl"></span><span class="sctp-panel-corner br"></span>
          <div class="sctp-product-kicker">{escape(kicker)}</div>
          <div class="sctp-product-name">{escape(name)}</div>
          <div class="sctp-product-rows">{escape(rows)}</div>
          <div class="sctp-product-version">{escape(meta)}</div>
          <div class="sctp-product-badges"><span class="{pill_cls}">{escape(status)}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_search_result(
    *,
    rank: int,
    score: float,
    source_path: str,
    category: str,
    product: str,
    chunk: str,
    doc_id: str,
    version: str,
    sha256: str,
    text: str,
) -> None:
    """Render one semantic search hit as a premium result card with excerpt."""
    try:
        pct = max(0.0, min(1.0, float(score))) * 100.0
    except (TypeError, ValueError):
        pct = 0.0
    meta_bits = [
        f"category={category or 'n/a'}",
        f"product={product or 'platform'}",
        f"chunk={chunk}",
        f"doc_id={doc_id}",
        f"version={version or 'n/a'}",
    ]
    clean_text = str(text or "").strip()
    snippet = clean_text[:460] + (" …" if len(clean_text) > 460 else "")
    badges_html = (
        badge(category or "uncategorised", "info").value
        + badge(f"product: {product or 'platform'}", "neutral").value
        + badge(f"chunk {chunk}", "violet").value
    )
    st.markdown(
        f"""
        <div class="sctp-search-card">
          <div class="sctp-search-head">
            <span class="sctp-search-rank">RESULT #{rank}</span>
            <span class="sctp-search-score">cosine similarity {score:.4f}</span>
          </div>
          <div class="sctp-search-path">{escape(source_path)}</div>
          <div class="sctp-search-badges">{badges_html}</div>
          <div class="sctp-search-meter">
            <span class="sctp-meter sctp-meter-cyan"><span class="sctp-meter-fill" style="width:{pct:.1f}%"></span></span>
            <span class="sctp-search-meter-label">similarity indicator {pct:.1f}% of 1.0</span>
          </div>
          <div class="sctp-search-meta">{escape(" · ".join(meta_bits))} · source_sha256={escape(sha256[:16])}…</div>
          <div class="sctp-search-excerpt">{escape(snippet)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.expander(f"Open full passage #{rank} · {source_path}", expanded=False):
        st.markdown(clean_text)


def error_panel(title: str, message: str) -> None:
    st.error(f"**{title}**\n\n{message}")


def render_source_info(page_name: str) -> None:
    entries = entries_for_page(page_name)
    if not entries:
        return
    headers = [
        "Visualisation / element",
        "Source product or report",
        "Fields",
        "Transformation",
        "Units",
        "Filters",
        "Limitations",
    ]
    rows = [
        [
            entry["visualisation"],
            entry["source"],
            entry["fields"],
            entry["transformation"],
            entry["units"],
            entry["filters"],
            entry["limitations"],
        ]
        for entry in entries
    ]
    table = table_html(headers, rows, compact=True, min_width=1280)
    with st.expander("Data source & traceability", expanded=False):
        st.caption(
            "Every element on this page is mapped to the verified artifact, transformation, "
            "units, filters and limitations below. Full register: docs/VISUALISATION_SOURCE_TRACE.md."
        )
        st.markdown(table, unsafe_allow_html=True)


def render_footer() -> None:
    st.markdown(
        f"""
        <div class="sctp-footer">
          {IDENTITY['title']} ({IDENTITY['short_name']}) · {IDENTITY['subtitle']} ·
          Student ID {IDENTITY['student_id']} · Read-only visualisation of verified local product
          artifacts and recorded pipeline reports. No live service status is inferred.
        </div>
        """,
        unsafe_allow_html=True,
    )


def metric_row(metrics: list[dict[str, Any]]) -> None:
    """Render KPI cards (legacy helper; pages use cards.render_kpi_grid directly)."""
    render_kpi_grid(metrics)
