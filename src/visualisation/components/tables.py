"""Custom HTML table, badge and panel primitives for the SCTP console.

The helpers escape every plain-text cell and only allow explicit ``RawHTML``
markup (badges, bars) to pass through. Tables preserve the exact recorded
values while replacing default Streamlit dataframe styling with a dense,
enterprise data-table presentation.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import Any, Iterable, Sequence

import streamlit as st


@dataclass(frozen=True)
class RawHTML:
    """Explicit opt-in wrapper for trusted, locally generated HTML fragments."""

    value: str


def raw(value: str) -> RawHTML:
    return RawHTML(value)


def esc(value: Any) -> str:
    if value is None:
        return "—"
    return escape(str(value), quote=True)


def _cell_html(value: Any) -> str:
    if isinstance(value, RawHTML):
        return value.value
    return esc(value)


def badge(text: Any, kind: str = "info") -> RawHTML:
    """Return a compact status pill (kinds: ok, warn, danger, info, neutral, violet)."""
    return raw(f'<span class="sctp-pill sctp-pill-{esc(kind)}">{esc(text)}</span>')


def score_bar(value: float, *, max_value: float = 1.0, kind: str = "cyan") -> RawHTML:
    """Return a tiny inline progress bar for scores / completeness values."""
    try:
        pct = max(0.0, min(100.0, (float(value) / float(max_value)) * 100.0))
    except (TypeError, ValueError, ZeroDivisionError):
        pct = 0.0
    return raw(
        f'<span class="sctp-meter sctp-meter-{esc(kind)}">'
        f'<span class="sctp-meter-fill" style="width:{pct:.1f}%"></span></span>'
    )


def fmt_int(value: Any) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "—" if value is None else str(value)


def fmt_float(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "—" if value is None else str(value)


def table_html(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    aligns: Sequence[str] | None = None,
    row_classes: Sequence[str] | None = None,
    min_width: int | None = None,
    class_name: str = "",
    compact: bool = False,
    max_height: int | None = None,
) -> str:
    """Build a safe HTML data table (headers + rows) wrapped for horizontal scroll."""
    align_list = list(aligns) if aligns else ["left"] * len(headers)
    head_cells = []
    for index, header in enumerate(headers):
        align = align_list[index] if index < len(align_list) else "left"
        align_cls = "num" if align == "right" else ("center" if align == "center" else "")
        head_cells.append(f'<th class="{align_cls}">{_cell_html(header)}</th>')
    body_rows = []
    for row_index, row in enumerate(rows):
        row_cls = ""
        if row_classes and row_index < len(row_classes) and row_classes[row_index]:
            row_cls = f' class="{esc(row_classes[row_index])}"'
        cells = []
        for col_index, cell in enumerate(row):
            align = align_list[col_index] if col_index < len(align_list) else "left"
            align_cls = "num" if align == "right" else ("center" if align == "center" else "")
            cells.append(f'<td class="{align_cls}">{_cell_html(cell)}</td>')
        body_rows.append(f"<tr{row_cls}>{''.join(cells)}</tr>")
    if not body_rows:
        body_rows.append(
            f'<tr><td colspan="{len(headers)}" class="sctp-table-empty">No rows to display.</td></tr>'
        )
    style = f' style="min-width:{int(min_width)}px"' if min_width else ""
    height_style = f' style="max-height:{int(max_height)}px;overflow-y:auto"' if max_height else ""
    compact_cls = " sctp-table-compact" if compact else ""
    return (
        f'<div class="sctp-table-wrap"{height_style}>'
        f'<table class="sctp-table{compact_cls} {esc(class_name)}"{style}>'
        f"<thead><tr>{''.join(head_cells)}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        f"</table></div>"
    )


def panel_html(
    *,
    title: str | None = None,
    body: str = "",
    kicker: str | None = None,
    subtitle: str | None = None,
    right: str | RawHTML | None = None,
    tone: str = "cyan",
    class_name: str = "",
) -> str:
    """Return a HUD-style content panel wrapping trusted body HTML."""
    header = ""
    if title or kicker or subtitle or right:
        kicker_html = f'<div class="sctp-panel-kicker">{esc(kicker)}</div>' if kicker else ""
        title_html = f'<div class="sctp-panel-title">{esc(title)}</div>' if title else ""
        subtitle_html = f'<div class="sctp-panel-sub">{esc(subtitle)}</div>' if subtitle else ""
        right_html = f'<div class="sctp-panel-right">{_cell_html(right)}</div>' if right else ""
        header = (
            f'<div class="sctp-panel-head">'
            f'<div class="sctp-panel-head-main">{kicker_html}{title_html}{subtitle_html}</div>'
            f"{right_html}</div>"
        )
    return (
        f'<div class="sctp-panel sctp-panel-{esc(tone)} {esc(class_name)}">'
        f'<span class="sctp-panel-corner tl"></span><span class="sctp-panel-corner br"></span>'
        f"{header}{body}</div>"
    )


def render_panel(
    *,
    title: str | None = None,
    body: str = "",
    kicker: str | None = None,
    subtitle: str | None = None,
    right: str | RawHTML | None = None,
    tone: str = "cyan",
    class_name: str = "",
) -> None:
    st.markdown(
        panel_html(
            title=title,
            body=body,
            kicker=kicker,
            subtitle=subtitle,
            right=right,
            tone=tone,
            class_name=class_name,
        ),
        unsafe_allow_html=True,
    )


def render_table_panel(
    *,
    title: str,
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    kicker: str | None = None,
    subtitle: str | None = None,
    right: str | RawHTML | None = None,
    source: str | None = None,
    aligns: Sequence[str] | None = None,
    row_classes: Sequence[str] | None = None,
    tone: str = "cyan",
    min_width: int | None = None,
    compact: bool = False,
    max_height: int | None = None,
    class_name: str = "",
) -> None:
    table = table_html(
        headers,
        rows,
        aligns=aligns,
        row_classes=row_classes,
        min_width=min_width,
        compact=compact,
        max_height=max_height,
        class_name=class_name,
    )
    footer = f'<div class="sctp-panel-foot">Source · {esc(source)}</div>' if source else ""
    body = table + footer
    render_panel(
        title=title,
        body=body,
        kicker=kicker,
        subtitle=subtitle,
        right=right,
        tone=tone,
        class_name=class_name,
    )


def render_table(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    aligns: Sequence[str] | None = None,
    row_classes: Sequence[str] | None = None,
    min_width: int | None = None,
    compact: bool = False,
    max_height: int | None = None,
    class_name: str = "",
) -> None:
    st.markdown(
        table_html(
            headers,
            rows,
            aligns=aligns,
            row_classes=row_classes,
            min_width=min_width,
            compact=compact,
            max_height=max_height,
            class_name=class_name,
        ),
        unsafe_allow_html=True,
    )
