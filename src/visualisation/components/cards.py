"""Custom HUD-style card primitives for the SCTP Intelligence Console.

Every visual is generated as escaped HTML/CSS from verified values so the
console is not limited to default Streamlit widgets. Native ``st.metric``
widgets are still emitted inside a visually hidden, keyed container so the
Streamlit AppTest suite and accessibility contracts keep working unchanged.
"""

from __future__ import annotations

from html import escape
from typing import Any, Iterable, Sequence

import streamlit as st

from .tables import RawHTML, esc, raw

# Compact inline stroke icons (24x24 viewBox, currentColor). Kept local so the
# dashboard has no external icon-font or network dependency.
ICONS: dict[str, str] = {
    "road": '<path d="M4 21 9 3h6l5 18"/><path d="M12 5v3M12 11v3M12 17v3"/>',
    "taxi": '<path d="M5 17h14l1-6-2-4H6L4 11l1 6Z"/><circle cx="7.5" cy="17.5" r="1.5"/><circle cx="16.5" cy="17.5" r="1.5"/><path d="M9 7V5h6v2"/>',
    "cloud": '<path d="M7 18h10a4 4 0 0 0 .6-7.95A5.5 5.5 0 0 0 7 9.5 4.25 4.25 0 0 0 7 18Z"/>',
    "stream": '<path d="M3 7c3 0 3 3 6 3s3-3 6-3 3 3 6 3"/><path d="M3 12c3 0 3 3 6 3s3-3 6-3 3 3 6 3"/><path d="M3 17c3 0 3 3 6 3s3-3 6-3 3 3 6 3"/>',
    "package": '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z"/><path d="m4 7.5 8 4.5 8-4.5M12 12v9"/>',
    "layers": '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/><path d="m3 17 9 5 5-2.8"/>',
    "gauge": '<path d="M4 17a8 8 0 1 1 16 0"/><path d="m12 14 4-4"/><circle cx="12" cy="14" r="1.3"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    "shield": '<path d="M12 3 5 6v5c0 4.4 2.9 7.7 7 10 4.1-2.3 7-5.6 7-10V6l-7-3Z"/><path d="m9 12 2 2 4-4"/>',
    "alert": '<path d="M12 4 3 20h18L12 4Z"/><path d="M12 10v4M12 17.2v.1"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.6 2.6L16 9.5"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    "api": '<path d="M8 4 4 8l4 4M16 12l4 4-4 4"/><path d="m13.5 5-3 14"/>',
    "graph": '<circle cx="6" cy="6" r="2.2"/><circle cx="18" cy="7" r="2.2"/><circle cx="12" cy="17" r="2.2"/><path d="m8 7 8 .8M7.3 8 11 15.2M16.8 9 13 15.5"/>',
    "database": '<ellipse cx="12" cy="5.5" rx="7" ry="3"/><path d="M5 5.5v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/><path d="M5 11.5v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
    "bolt": '<path d="m13 2-8 12h6l-1 8 8-12h-6l1-8Z"/>',
    "chart": '<path d="M4 20V4M4 20h16"/><path d="m7 15 3.5-4 3 2.5L18 8"/>',
    "filter": '<path d="M4 5h16l-6 7v6l-4 1v-7L4 5Z"/>',
    "server": '<rect x="4" y="4" width="16" height="7" rx="2"/><rect x="4" y="13" width="16" height="7" rx="2"/><path d="M7.5 7.5h.1M7.5 16.5h.1"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l2.8-2.8a4 4 0 0 0-5.7-5.7L11.5 6.8"/><path d="M14 10a4 4 0 0 0-5.7 0l-2.8 2.8a4 4 0 0 0 5.7 5.7l1.3-1.3"/>',
    "file": '<path d="M6 3h8l4 4v14H6V3Z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
    "activity": '<path d="M3 12h4l2.5-6 4 12 2.5-6h5"/>',
    "spark": '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M18.4 5.6l-2.8 2.8M8.4 15.6l-2.8 2.8"/>',
    "target": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1"/>',
}

ACCENT_HEX: dict[str, str] = {
    "cyan": "#F04438",
    "teal": "#32C48D",
    "blue": "#8E96A8",
    "amber": "#F5A623",
    "violet": "#FF7A59",
    "red": "#FF3545",
    "green": "#32C48D",
}


def icon_svg(name: str, *, size: int = 18) -> str:
    path = ICONS.get(name, ICONS["activity"])
    return (
        f'<svg class="sctp-icon" width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{path}</svg>'
    )


def sparkline_svg(
    values: Sequence[float] | None,
    *,
    color: str = "#F04438",
    width: int = 118,
    height: int = 30,
) -> str:
    """Return a tiny inline SVG sparkline for real numeric series only."""
    try:
        nums = [float(v) for v in (values or []) if v is not None]
    except (TypeError, ValueError):
        return ""
    nums = [v for v in nums if v == v and v not in (float("inf"), float("-inf"))]
    if len(nums) < 2:
        return ""
    lo, hi = min(nums), max(nums)
    span = (hi - lo) or 1.0
    pad_x, pad_y = 1.5, 3.0
    usable_w = width - 2 * pad_x
    usable_h = height - 2 * pad_y
    points = []
    for index, val in enumerate(nums):
        x = pad_x + usable_w * index / (len(nums) - 1)
        y = pad_y + usable_h * (1.0 - (val - lo) / span)
        points.append(f"{x:.2f},{y:.2f}")
    line = " ".join(points)
    area = f"{pad_x:.2f},{height - pad_y:.2f} {line} {width - pad_x:.2f},{height - pad_y:.2f}"
    return (
        f'<svg class="sctp-spark" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'preserveAspectRatio="none" aria-hidden="true">'
        f'<polygon points="{area}" fill="{color}" opacity="0.12"></polygon>'
        f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round"></polyline>'
        f"</svg>"
    )


def radial_gauge_html(
    *,
    value: float,
    display: str,
    label: str,
    sublabel: str = "",
    max_value: float = 100.0,
    kind: str = "red",
    size: int = 86,
) -> str:
    """Return a circular SOC/NOC gauge backed by a real numeric value."""
    try:
        pct = max(0.0, min(100.0, float(value) / float(max_value) * 100.0))
    except (TypeError, ValueError, ZeroDivisionError):
        pct = 0.0
    sub_html = f'<div class="sctp-gauge-sub">{esc(sublabel)}</div>' if sublabel else ""
    return (
        f'<div class="sctp-gauge sctp-gauge-{esc(kind)}">'
        f'<div class="sctp-gauge-ring" style="--pct:{pct:.2f};width:{int(size)}px;height:{int(size)}px">'
        f'<div class="sctp-gauge-core"><strong>{esc(display)}</strong>'
        f'<span>{esc(label)}</span></div></div>{sub_html}</div>'
    )


def gauge_grid_html(gauges: Sequence[dict[str, Any]]) -> str:
    """Render a compact row of radial gauges (values must come from artifacts)."""
    if not gauges:
        return ""
    items = "".join(
        radial_gauge_html(
            value=float(item.get("value", 0.0)),
            max_value=float(item.get("max_value", 100.0)),
            display=str(item.get("display", "")),
            label=str(item.get("label", "")),
            sublabel=str(item.get("sublabel", "")),
            kind=str(item.get("kind", "red")),
            size=int(item.get("size", 86)),
        )
        for item in gauges
    )
    return f'<div class="sctp-gauge-grid">{items}</div>'


def health_list_html(items: Sequence[dict[str, Any]]) -> str:
    """Render a service/system health list distinguishing live/recorded/historical.

    ``kind`` must be one of ``live``, ``historical``, ``recorded`` or ``offline``
    so the visual state never overstates a service that was not probed live.
    """
    if not items:
        return ""
    rows = []
    for item in items:
        kind = str(item.get("kind") or "recorded")
        icon = str(item.get("icon") or "")
        icon_html = (
            f'<span class="sctp-health-icon">{icon_svg(icon, size=14)}</span>' if icon else ""
        )
        detail = str(item.get("detail") or "")
        detail_html = f'<div class="sctp-health-detail">{esc(detail)}</div>' if detail else ""
        rows.append(
            f'<div class="sctp-health-row sctp-health-{esc(kind)}">'
            f'<span class="sctp-health-led"></span>'
            f'<div class="sctp-health-main"><div class="sctp-health-name">{icon_html}'
            f'{esc(item.get("name", ""))}</div>{detail_html}</div>'
            f'<span class="sctp-health-state">{esc(item.get("status", ""))}</span>'
            f"</div>"
        )
    return f'<div class="sctp-health-list">{"".join(rows)}</div>'


def _pill(text: Any, kind: str = "info") -> str:
    if text in (None, ""):
        return ""
    return f'<span class="sctp-pill sctp-pill-{esc(kind)}">{esc(text)}</span>'


def kpi_card_html(item: dict[str, Any]) -> str:
    accent = str(item.get("accent") or "cyan")
    color = ACCENT_HEX.get(accent, ACCENT_HEX["cyan"])
    label = item.get("label", "")
    value = str(item.get("value", ""))
    desc = item.get("description") or item.get("help") or ""
    status = item.get("status")
    status_kind = item.get("status_kind") or ("ok" if accent in {"teal", "green"} else "info")
    icon = item.get("icon") or "activity"
    size_cls = " compact" if len(value) > 12 else (" medium" if len(value) > 9 else "")
    footer = ""
    spark = sparkline_svg(item.get("spark"), color=color, width=int(item.get("spark_width", 118)))
    if spark:
        spark_label = item.get("spark_label") or ""
        footer = (
            f'<div class="sctp-kpi-foot"><div class="sctp-kpi-spark">{spark}</div>'
            f'<span class="sctp-kpi-spark-label">{esc(spark_label)}</span></div>'
        )
    elif item.get("meter") is not None:
        try:
            pct = max(0.0, min(100.0, float(item["meter"]) * 100.0))
        except (TypeError, ValueError):
            pct = 0.0
        meter_label = item.get("meter_label") or ""
        footer = (
            f'<div class="sctp-kpi-foot sctp-kpi-meter-foot">'
            f'<span class="sctp-meter sctp-meter-{esc(accent)}">'
            f'<span class="sctp-meter-fill" style="width:{pct:.1f}%"></span></span>'
            f'<span class="sctp-kpi-spark-label">{esc(meter_label)}</span></div>'
        )
    kicker = item.get("kicker")
    kicker_html = f'<div class="sctp-kpi-kicker">{esc(kicker)}</div>' if kicker else ""
    return (
        f'<div class="sctp-kpi sctp-kpi-{esc(accent)}">'
        f'<span class="sctp-kpi-glow"></span>'
        f'<div class="sctp-kpi-top">'
        f'<div class="sctp-kpi-icon" style="color:{color}">{icon_svg(str(icon))}</div>'
        f'<div class="sctp-kpi-label">{esc(label)}</div>'
        f"{_pill(status, status_kind)}"
        f"</div>"
        f"{kicker_html}"
        f'<div class="sctp-kpi-value{size_cls}">{esc(value)}</div>'
        f'<div class="sctp-kpi-desc">{esc(desc)}</div>'
        f"{footer}"
        f"</div>"
    )


def render_native_metrics(items: Iterable[dict[str, Any]], hidden_key: str) -> None:
    """Emit native st.metric widgets in a CSS-hidden keyed container.

    AppTest and assistive technology still see exact labels/values while the
    visible UI uses the custom HUD cards above. Nothing is visually duplicated.
    """
    metric_items = [item for item in items if "label" in item and "value" in item]
    if not metric_items:
        return
    with st.container(key=hidden_key):
        columns = st.columns(len(metric_items))
        for column, item in zip(columns, metric_items):
            column.metric(item["label"], item["value"])


def render_kpi_grid(
    items: Sequence[dict[str, Any]],
    *,
    hidden_native_key: str | None = None,
    cols: int | None = None,
    class_name: str = "",
) -> None:
    if not items:
        return
    if hidden_native_key:
        render_native_metrics(items, hidden_native_key)
    grid_cols = cols or len(items)
    grid_cols = max(1, min(int(grid_cols), 6))
    cards = "".join(kpi_card_html(item) for item in items)
    st.markdown(
        f'<div class="sctp-kpi-grid cols-{grid_cols} {esc(class_name)}">{cards}</div>',
        unsafe_allow_html=True,
    )


def status_card_html(item: dict[str, Any]) -> str:
    accent = str(item.get("accent") or "cyan")
    color = ACCENT_HEX.get(accent, ACCENT_HEX["cyan"])
    icon = item.get("icon") or "activity"
    status = item.get("status")
    status_kind = item.get("status_kind") or "ok"
    lines = item.get("lines") or []
    if isinstance(lines, str):
        lines = [lines]
    lines_html = "".join(
        f'<div class="sctp-status-line"><span class="sctp-status-key">{esc(k)}</span>'
        f'<span class="sctp-status-val">{esc(v)}</span></div>'
        for k, v in (lines if isinstance(lines, (list, tuple)) and lines and isinstance(lines[0], (list, tuple)) else [("", line) for line in lines])
    )
    return (
        f'<div class="sctp-status-card sctp-status-{esc(accent)}">'
        f'<div class="sctp-status-head">'
        f'<div class="sctp-status-icon" style="color:{color}">{icon_svg(str(icon), size=17)}</div>'
        f'<div class="sctp-status-title">{esc(item.get("title", ""))}</div>'
        f"{_pill(status, status_kind)}"
        f"</div>"
        f'<div class="sctp-status-sub">{esc(item.get("subtitle", ""))}</div>'
        f'<div class="sctp-status-lines">{lines_html}</div>'
        f'<div class="sctp-status-foot">{esc(item.get("foot", ""))}</div>'
        f"</div>"
    )


def render_status_grid(items: Sequence[dict[str, Any]], *, cols: int | None = None) -> None:
    if not items:
        return
    grid_cols = max(1, min(int(cols or len(items)), 4))
    cards = "".join(status_card_html(item) for item in items)
    st.markdown(f'<div class="sctp-status-grid cols-{grid_cols}">{cards}</div>', unsafe_allow_html=True)


def product_card_html(card: dict[str, Any]) -> str:
    accent = str(card.get("accent") or "cyan")
    color = ACCENT_HEX.get(accent, ACCENT_HEX["cyan"])
    badges = card.get("badges") or []
    badge_html = "".join(_pill(text, kind) for text, kind in badges)
    facts = card.get("facts") or []
    facts_html = "".join(
        f'<div class="sctp-product-fact"><span>{esc(k)}</span><strong>{esc(v)}</strong></div>'
        for k, v in facts
    )
    provenance = card.get("provenance")
    prov_html = (
        f'<div class="sctp-product-prov"><span>Provenance</span><div>{esc(provenance)}</div></div>'
        if provenance
        else ""
    )
    return (
        f'<div class="sctp-product-card sctp-product-{esc(accent)} {"extension" if card.get("extension") else ""}">'
        f'<span class="sctp-panel-corner tl"></span><span class="sctp-panel-corner br"></span>'
        f'<div class="sctp-product-head">'
        f'<div class="sctp-product-icon" style="color:{color}">{icon_svg(str(card.get("icon") or "database"), size=18)}</div>'
        f'<div class="sctp-product-kicker">{esc(card.get("kicker", "Official T07 product"))}</div>'
        f'<span class="sctp-product-index">{esc(card.get("index", ""))}</span>'
        f"</div>"
        f'<div class="sctp-product-name">{esc(card.get("name", ""))}</div>'
        f'<div class="sctp-product-version">{esc(card.get("version", ""))}</div>'
        f'<div class="sctp-product-rows">{esc(card.get("rows", ""))}'
        f'<span class="sctp-product-rows-unit">{esc(card.get("rows_unit", "rows"))}</span></div>'
        f'<div class="sctp-product-badges">{badge_html}</div>'
        f'<div class="sctp-product-facts">{facts_html}</div>'
        f"{prov_html}"
        f'<div class="sctp-product-hint">{esc(card.get("hint", ""))}</div>'
        f"</div>"
    )


def render_product_grid(cards: Sequence[dict[str, Any]], *, cols: int | None = None) -> None:
    if not cards:
        return
    grid_cols = max(1, min(int(cols or len(cards)), 4))
    items = "".join(product_card_html(card) for card in cards)
    st.markdown(f'<div class="sctp-product-grid cols-{grid_cols}">{items}</div>', unsafe_allow_html=True)


def info_card_html(
    *,
    title: str,
    body: str = "",
    kicker: str = "",
    icon: str = "activity",
    accent: str = "cyan",
    status: str | None = None,
    status_kind: str = "info",
    footer: str = "",
    class_name: str = "",
) -> str:
    color = ACCENT_HEX.get(accent, ACCENT_HEX["cyan"])
    status_html = _pill(status, status_kind)
    foot_html = f'<div class="sctp-panel-foot">{footer}</div>' if footer else ""
    return (
        f'<div class="sctp-panel sctp-info-card sctp-panel-{esc(accent)} {esc(class_name)}">'
        f'<span class="sctp-panel-corner tl"></span><span class="sctp-panel-corner br"></span>'
        f'<div class="sctp-info-head">'
        f'<div class="sctp-info-icon" style="color:{color}">{icon_svg(icon, size=17)}</div>'
        f'<div><div class="sctp-panel-kicker">{esc(kicker)}</div>'
        f'<div class="sctp-panel-title">{esc(title)}</div></div>'
        f"{status_html}</div>"
        f'<div class="sctp-info-body">{body}</div>'
        f"{foot_html}"
        f"</div>"
    )


def render_info_card(**kwargs: Any) -> None:
    st.markdown(info_card_html(**kwargs), unsafe_allow_html=True)


def render_info_grid(cards: Sequence[dict[str, Any]], *, cols: int | None = None) -> None:
    if not cards:
        return
    grid_cols = max(1, min(int(cols or len(cards)), 4))
    html_cards = "".join(info_card_html(**card) for card in cards)
    st.markdown(f'<div class="sctp-info-grid cols-{grid_cols}">{html_cards}</div>', unsafe_allow_html=True)


def donut_html(
    segments: Sequence[tuple[str, float, str]],
    *,
    center_value: str = "",
    center_label: str = "",
    size: int = 132,
    legend: bool = True,
    aria_label: str = "",
) -> str:
    """Render a CSS conic-gradient donut with a factual legend."""
    clean = [(str(label), float(value), str(color)) for label, value, color in segments if float(value) > 0]
    total = sum(value for _, value, _ in clean) or 1.0
    stops = []
    cursor = 0.0
    for _, value, color in clean:
        start = cursor / total * 100.0
        cursor += value
        end = cursor / total * 100.0
        stops.append(f"{color} {start:.2f}% {end:.2f}%")
    gradient = ", ".join(stops) if stops else "rgba(125,178,220,0.15) 0% 100%"
    legend_html = ""
    if legend:
        rows = "".join(
            f'<div class="sctp-donut-legend-row">'
            f'<span class="sctp-donut-dot" style="background:{color}"></span>'
            f'<span class="sctp-donut-legend-label">{escape(label)}</span>'
            f'<span class="sctp-donut-legend-val">{value:,.0f}'
            f'<span class="sctp-donut-legend-pct">{value / total * 100.0:.1f}%</span></span>'
            f"</div>"
            for label, value, color in clean
        )
        legend_html = f'<div class="sctp-donut-legend">{rows}</div>'
    center = (
        f'<div class="sctp-donut-center"><strong>{escape(center_value)}</strong>'
        f'<span>{escape(center_label)}</span></div>'
        if center_value or center_label
        else ""
    )
    return (
        f'<div class="sctp-donut-wrap" role="img" aria-label="{escape(aria_label or "Donut chart")}">'
        f'<div class="sctp-donut" style="width:{size}px;height:{size}px;'
        f'background:conic-gradient({gradient})">{center}</div>'
        f"{legend_html}</div>"
    )


def factor_list_html(factors: Sequence[tuple[str, float]]) -> str:
    """Render a compact list of labelled factors (name + 0..1 progress bar)."""
    if not factors:
        return ""
    rows = []
    for name, value in factors:
        try:
            pct = max(0.0, min(100.0, float(value) * 100.0))
        except (TypeError, ValueError):
            pct = 0.0
        rows.append(
            f'<div class="sctp-factor"><div class="sctp-factor-top"><span>{escape(str(name))}</span>'
            f'<span>{pct:.1f}%</span></div>'
            f'<div class="sctp-meter sctp-meter-cyan"><span class="sctp-meter-fill" '
            f'style="width:{pct:.1f}%"></span></div></div>'
        )
    return f'<div class="sctp-factor-list">{"".join(rows)}</div>'


def mini_stats_html(stats: Sequence[tuple[str, Any]], *, class_name: str = "sctp-mini-stats") -> str:
    """Render compact key/value stat tiles (all values escaped)."""
    if not stats:
        return ""
    tiles = "".join(
        f'<div class="sctp-mini-stat"><div class="k">{esc(k)}</div>'
        f'<div class="v">{esc(v)}</div></div>'
        for k, v in stats
    )
    return f'<div class="{esc(class_name)}">{tiles}</div>'


def node_stats_html(stats: Sequence[tuple[str, Any]]) -> str:
    """Render the two-column metric grid used by the graph node inspector."""
    if not stats:
        return ""
    tiles = "".join(
        f'<div class="sctp-node-stat"><div class="k">{esc(k)}</div>'
        f'<div class="v">{esc(v)}</div></div>'
        for k, v in stats
    )
    return f'<div class="sctp-node-grid">{tiles}</div>'


def timeline_html(items: Sequence[dict[str, Any]]) -> str:
    """Render a vertical HUD timeline from verified step dictionaries."""
    if not items:
        return ""
    rows = []
    for index, item in enumerate(items, start=1):
        kind = str(item.get("kind") or "")
        marker = item.get("marker") or f"{index:02d}"
        meta = f'<div class="sctp-timeline-meta">{item.get("meta", "")}</div>' if item.get("meta") else ""
        body = f'<div class="sctp-timeline-body">{item.get("body", "")}</div>' if item.get("body") else ""
        rows.append(
            f'<div class="sctp-timeline-item {esc(kind)}">'
            f'<div class="sctp-timeline-dot">{esc(marker)}</div>'
            f'<div><div class="sctp-timeline-title">{esc(item.get("title", ""))}</div>'
            f"{meta}{body}</div></div>"
        )
    return f'<div class="sctp-timeline">{"".join(rows)}</div>'


def lineage_panel_html(
    *,
    title: str,
    badges: Sequence[tuple[str, str]] = (),
    nodes: Sequence[dict[str, Any]] = (),
    edges: Sequence[str] = (),
    footer: str = "",
    aria_label: str = "",
) -> str:
    """Render one grouped provenance chain (source → silver → product)."""
    badge_html = "".join(_pill(text, kind) for text, kind in badges)
    parts: list[str] = []
    for index, node in enumerate(nodes):
        layer = str(node.get("layer") or "")
        rows_text = f'<div class="ln-rows">{esc(node["rows"])}</div>' if node.get("rows") not in (None, "") else ""
        path_text = f'<div class="ln-path">{esc(node["path"])}</div>' if node.get("path") else ""
        parts.append(
            f'<div class="sctp-lineage-node {esc(layer)}">'
            f'<div class="ln-layer">{esc(node.get("layer_label") or layer)}</div>'
            f'<div class="ln-id">{esc(node.get("id", ""))}</div>'
            f"{rows_text}{path_text}</div>"
        )
        if index < len(edges):
            parts.append(
                f'<div class="sctp-lineage-edge"><span class="arrow">&#8594;</span>'
                f'{esc(edges[index])}</div>'
            )
    footer_html = f'<div class="sctp-panel-foot">{esc(footer)}</div>' if footer else ""
    return (
        f'<div class="sctp-lineage-panel" role="group" aria-label="{esc(aria_label or title)}">'
        f'<div class="sctp-lineage-head"><span class="sctp-lineage-source">{esc(title)}</span>'
        f"{badge_html}</div>"
        f'<div class="sctp-lineage-chain">{"".join(parts)}</div>'
        f"{footer_html}</div>"
    )


def render_donut_panel(
    *,
    title: str,
    segments: Sequence[tuple[str, float, str]],
    kicker: str = "",
    subtitle: str = "",
    center_value: str = "",
    center_label: str = "",
    source: str = "",
    aria_label: str = "",
) -> None:
    body = donut_html(
        segments,
        center_value=center_value,
        center_label=center_label,
        aria_label=aria_label,
    )
    body += f'<div class="sctp-panel-foot">{esc(source)}</div>' if source else ""
    from .tables import render_panel

    render_panel(title=title, body=body, kicker=kicker or None, subtitle=subtitle or None)
