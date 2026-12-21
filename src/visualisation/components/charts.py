"""Premium Plotly helpers and central chart palette for the SCTP console.

Every chart is rendered inside a dark HUD chart card. Titles and subtitles are
rendered as crisp HTML above the figure (so they never clip or collide with the
legend), while the figure itself carries a consistent dark style: transparent
paper, subtle gridlines, muted monospace ticks, restrained palette, rounded
bars and consistent hover labels.
"""

from __future__ import annotations

from html import escape
from typing import Any

import plotly.graph_objects as go
import streamlit as st

from .theme import CHART_COLORS, COLORS, FONT_STACK, MONO_STACK

PRIMARY = COLORS["cyan"]
ACCENT = COLORS["amber"]
TEAL = COLORS["teal"]
BLUE = COLORS["blue"]
SEQUENCE = CHART_COLORS


def chart_title(title: str, subtitle: str = "") -> str:
    """Return a two-line Plotly HTML title: bold title + muted subtitle."""
    main = f"<b style='font-size:15px;color:{COLORS['text']};letter-spacing:-0.01em'>{escape(title)}</b>"
    if not subtitle:
        return main
    sub = (
        f"<span style='font-size:11px;font-weight:500;color:{COLORS['muted']};"
        f"font-family:{MONO_STACK}'>{escape(subtitle)}</span>"
    )
    return f"{main}<br>{sub}"


def apply_chart_style(
    figure: go.Figure,
    height: int = 380,
    *,
    legend: bool = True,
    title: str | None = None,
    subtitle: str = "",
) -> go.Figure:
    """Apply the dark SCTP chart system to a Plotly figure.

    The figure title is cleared when rendered by :func:`render_chart`, which
    draws an HTML chart-card header instead.
    """
    figure.update_layout(
        template="plotly_dark",
        height=height,
        margin=dict(l=10, r=14, t=48 if legend else 18, b=12),
        colorway=SEQUENCE,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(11, 11, 13, 0.0)",
        font=dict(family=FONT_STACK, color=COLORS["text_soft"], size=12),
        title=dict(text=None),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            x=0,
            xanchor="left",
            bgcolor="rgba(0,0,0,0)",
            font=dict(size=10.5, color=COLORS["text_soft"]),
            title_text="",
            itemsizing="constant",
        )
        if legend
        else dict(),
        showlegend=legend,
        hovermode="closest",
        hoverlabel=dict(
            bgcolor="#1A1A1F",
            bordercolor=COLORS["cyan"],
            font=dict(size=12, color=COLORS["text"], family=FONT_STACK),
        ),
        bargap=0.32,
        bargroupgap=0.14,
        barcornerradius=4,
        separators=".,",
        modebar=dict(
            bgcolor="rgba(0,0,0,0)",
            color=COLORS["muted"],
            activecolor=COLORS["cyan"],
        ),
    )
    axis_common = dict(
        showgrid=True,
        gridcolor="rgba(245, 242, 235, 0.07)",
        gridwidth=1,
        showline=True,
        linecolor="rgba(245, 242, 235, 0.16)",
        linewidth=1,
        zeroline=False,
        tickfont=dict(size=10.5, color=COLORS["muted"], family=MONO_STACK),
        title_font=dict(size=11, color=COLORS["text_soft"], family=FONT_STACK),
        automargin=True,
        title_standoff=10,
    )
    figure.update_xaxes(**axis_common)
    figure.update_yaxes(**axis_common)
    for trace in figure.data:
        if trace.type == "bar":
            try:
                if trace.marker.line is None or trace.marker.line.width in (None, 0):
                    trace.marker.line = dict(width=0)
            except Exception:
                pass
    return figure


def render_chart(
    figure: go.Figure,
    *,
    source: str,
    height: int = 380,
    legend: bool = True,
    key: str | None = None,
    config: dict[str, Any] | None = None,
    layout_overrides: dict[str, Any] | None = None,
    title: str | None = None,
    subtitle: str = "",
    kicker: str | None = None,
) -> None:
    """Render an HTML chart-card header + premium interactive Plotly figure."""
    existing_title = None
    try:
        existing_title = figure.layout.title.text
    except Exception:  # pragma: no cover - defensive for unusual figures
        existing_title = None
    chart_title_text = title or (str(existing_title) if existing_title else "")
    figure = apply_chart_style(figure, height=height, legend=legend, title=None, subtitle=subtitle)
    figure.update_layout(title=dict(text=None))
    if layout_overrides:
        overrides = dict(layout_overrides)
        overrides.pop("title", None)
        figure.update_layout(**overrides)

    kicker_html = f'<div class="sctp-chart-kicker">{escape(kicker)}</div>' if kicker else ""
    title_html = f'<div class="sctp-chart-title">{escape(chart_title_text)}</div>' if chart_title_text else ""
    sub_html = f'<div class="sctp-chart-sub">{escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f"""
        <div class="sctp-chart-head">
          <div class="sctp-chart-head-main">{kicker_html}{title_html}{sub_html}</div>
          <div class="sctp-chart-source"><span>SOURCE</span>{escape(source)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    chart_config: dict[str, Any] = {
        "displaylogo": False,
        "responsive": True,
        "scrollZoom": True,
        "modeBarButtonsToRemove": ["lasso2d", "select2d"],
        "toImageButtonOptions": {
            "format": "png",
            "filename": key or "sctp-chart",
            "scale": 2,
        },
    }
    if config:
        chart_config.update(config)
    if key:
        st.plotly_chart(figure, use_container_width=True, key=key, config=chart_config)
    else:
        st.plotly_chart(figure, use_container_width=True, config=chart_config)
