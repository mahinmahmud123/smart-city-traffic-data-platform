"""Page: Mobility Graph Analytics (X01) — NYC TLC origin–destination zone graph."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.visualisation.components.cards import (
    mini_stats_html,
    node_stats_html,
    render_kpi_grid,
)
from src.visualisation.components.charts import ACCENT, PRIMARY, render_chart
from src.visualisation.components.layout import (
    callout,
    error_panel,
    render_brand_header,
    render_source_caption,
    section_header,
)
from src.visualisation.components.tables import badge, esc, raw, render_panel, render_table_panel, table_html
from src.visualisation.components.theme import CHART_COLORS, COLORS

from .common import get_json

_PAGE = "Mobility Graph Analytics"
_SEQUENCE = CHART_COLORS


@st.cache_data(show_spinner=False)
def get_graph_frame(filename: str) -> pd.DataFrame:
    from src.visualisation.data.repository import project_root

    path = project_root() / "outputs" / "extensions" / "graph" / filename
    if not path.is_file():
        raise Exception(
            f"Graph artifact not found: outputs/extensions/graph/{filename}. "
            "Run scripts/101_build_mobility_graph.ps1 to rebuild it."
        )
    return pd.read_parquet(path)


@st.cache_data(show_spinner=False)
def get_visual_force_layout() -> pd.DataFrame:
    """Deterministic visual-only force layout computed from the real graph.

    Coordinates are an aesthetic spring embedding for the console only. They are
    not longitude/latitude, road geometry or travel time and are never written
    back into the verified graph artifacts.
    """
    import networkx as nx

    from src.visualisation.data.repository import project_root

    graph_dir = project_root() / "outputs" / "extensions" / "graph"
    node_metrics = pd.read_parquet(graph_dir / "node_metrics.parquet", columns=["zone_id"])
    edges = pd.read_parquet(
        graph_dir / "edges.parquet",
        columns=["source_zone_id", "target_zone_id", "trip_count"],
    )
    graph = nx.Graph()
    graph.add_nodes_from(int(zone) for zone in node_metrics["zone_id"].tolist())
    for row in edges.itertuples(index=False):
        source = int(row.source_zone_id)
        target = int(row.target_zone_id)
        weight = float(row.trip_count)
        if source == target:
            continue
        if graph.has_edge(source, target):
            graph[source][target]["visual_weight"] += math.log1p(max(weight, 0.0))
        else:
            graph.add_edge(source, target, visual_weight=1.0 + math.log1p(max(weight, 0.0)))
    positions = nx.spring_layout(
        graph,
        seed=42,
        iterations=55,
        weight="visual_weight",
        k=1.15 / math.sqrt(max(graph.number_of_nodes(), 1)),
        scale=1.0,
    )
    return pd.DataFrame(
        [
            {
                "zone_id": int(zone_id),
                "layout_x": float(x),
                "layout_y": float(y),
            }
            for zone_id, (x, y) in positions.items()
        ]
    )


def page_mobility_graph() -> None:
    render_brand_header(
        _PAGE,
        "Network Intelligence Center · X01 directed weighted NYC TLC pickup-to-dropoff zone graph: degree, PageRank, betweenness and communities",
    )
    try:
        summary = get_json("outputs/extensions/graph/graph_summary.json")
        metadata = get_json("outputs/extensions/graph/graph_metadata.json")
        node_metrics = get_graph_frame("node_metrics.parquet")
        nodes = get_graph_frame("nodes.parquet")
        edges = get_graph_frame("edges.parquet")
    except Exception as exc:  # noqa: BLE001 - surfaced as an error panel
        error_panel("X01 graph outputs unavailable", str(exc))
        return

    callout(
        "<strong>What this graph is</strong><br/>"
        "Nodes are NYC TLC taxi zone IDs and edges are observed accepted yellow-taxi trips "
        "from pickup zone to dropoff zone. This is an <strong>origin-destination mobility graph</strong>, "
        "not a verified physical road network. No zone names or coordinates are invented: the "
        "dataset ships no official zone lookup locally, so genuine zone IDs are retained as-is.",
        kind="note",
        title="Origin–destination mobility graph · not a physical road network",
        icon="graph",
    )
    render_source_caption(
        "outputs/extensions/graph/graph_summary.json · graph_metadata.json · "
        "node_metrics.parquet · nodes.parquet · edges.parquet"
    )

    primary_kpis = [
        {
            "label": "Zones (nodes)",
            "value": f"{summary['node_count']:,}",
            "description": "Valid NYC TLC zone IDs observed as pickup or dropoff",
            "icon": "graph",
            "accent": "cyan",
            "status": "Verified",
            "status_kind": "ok",
        },
        {
            "label": "Directed edges",
            "value": f"{summary['edge_count']:,}",
            "description": "Unique observed origin → destination zone pairs",
            "icon": "link",
            "accent": "teal",
            "status": f"edges sum to {int(summary['edge_count']):,}",
            "status_kind": "info",
        },
        {
            "label": "Trips represented",
            "value": f"{summary['represented_trips']:,}",
            "description": "Accepted non-self-loop trips represented by edge weights",
            "icon": "taxi",
            "accent": "blue",
            "status": "Weighted sum",
            "status_kind": "info",
        },
        {
            "label": "Communities",
            "value": f"{summary['community_count']:,}",
            "description": "Louvain communities on the undirected weighted projection",
            "icon": "layers",
            "accent": "violet",
            "status": "Louvain seed 42",
            "status_kind": "info",
        },
        {
            "label": "Modularity",
            "value": f"{summary['modularity']:.4f}",
            "description": "Modularity of the recorded Louvain partition (resolution 1.0)",
            "icon": "gauge",
            "accent": "amber",
            "meter": max(0.0, min(1.0, float(summary["modularity"]))),
            "meter_label": "recorded modularity score",
        },
    ]
    render_kpi_grid(primary_kpis, hidden_native_key="sctp_native_graph_kpi", cols=5)

    verification_kpis = [
        {
            "label": "Silver rows scanned",
            "value": f"{summary['input_rows_scanned']:,}",
            "description": "Accepted silver TLC trip rows scanned during graph build",
            "icon": "database",
            "accent": "cyan",
            "status": "Input",
            "status_kind": "info",
        },
        {
            "label": "Self-loop rows excluded",
            "value": f"{summary['excluded_self_loop_rows']:,}",
            "description": "Same-zone pickup and dropoff rows excluded from the graph",
            "icon": "shield",
            "accent": "amber",
            "status": "Excluded",
            "status_kind": "warn",
        },
        {
            "label": "Invalid-zone rows excluded",
            "value": f"{summary['excluded_invalid_zone_rows']:,}",
            "description": "Rows outside valid TLC zone range excluded from the graph",
            "icon": "alert",
            "accent": "amber",
            "status": "Excluded",
            "status_kind": "warn",
        },
        {
            "label": "Max betweenness",
            "value": f"{summary['max_betweenness']:.4f}",
            "description": "Highest normalized weighted betweenness centrality",
            "icon": "target",
            "accent": "violet",
            "status": "Normalized",
            "status_kind": "info",
        },
        {
            "label": "Verification",
            "value": "Passed" if summary.get("all_checks_passed") else "Failed",
            "description": "All recorded graph checks (edge sums, finite centrality, community coverage)",
            "icon": "check",
            "accent": "teal" if summary.get("all_checks_passed") else "red",
            "status": f"{sum(bool(v) for v in summary.get('checks', {}).values())}/{len(summary.get('checks', {}))} checks",
            "status_kind": "ok" if summary.get("all_checks_passed") else "danger",
            "meter": sum(bool(v) for v in summary.get("checks", {}).values())
            / max(len(summary.get("checks", {})), 1),
            "meter_label": "recorded verification checks passed",
        },
    ]
    render_kpi_grid(verification_kpis, hidden_native_key="sctp_native_graph_verify", cols=5)

    section_header(
        "Interactive zone mobility graph",
        "Communities, weighted-degree node sizing, strongest directed edges and node inspection",
        kicker="CENTRAL GRAPH EXPLORER",
        right=badge("Origin → destination · display-only layout", "info"),
    )
    render_source_caption(
        "edges.parquet + node_metrics.parquet · deterministic spring layout (seed 42) for display only · "
        "graph_summary.json"
    )
    layout_positions = get_visual_force_layout()
    graph_nodes = node_metrics.merge(layout_positions, on="zone_id", how="left")
    community_by_zone = {
        int(row.zone_id): int(row.community_id) for row in node_metrics.itertuples(index=False)
    }
    community_ids = sorted(set(community_by_zone.values()))
    top_pagerank_row = node_metrics.sort_values("pagerank", ascending=False).iloc[0]
    default_zone = int(top_pagerank_row["zone_id"])
    zone_options = sorted(int(z) for z in node_metrics["zone_id"].tolist())

    with st.container(key="graph-toolbar"):
        st.markdown(
            '<div class="sctp-panel-kicker">GRAPH CONTROLS · REAL VERIFIED OUTPUTS</div>',
            unsafe_allow_html=True,
        )
        col_focus, col_limit, col_node = st.columns([1.15, 1.7, 1.15])
        with col_focus:
            community_focus = st.selectbox(
                "Community focus",
                ["All communities"] + [f"Community {cid}" for cid in community_ids],
                key="graph_community_focus",
            )
        with col_limit:
            edge_limit = st.slider(
                "Strongest directed edges drawn",
                min_value=50,
                max_value=1000,
                value=350,
                step=50,
                key="graph_edge_limit",
            )
        with col_node:
            selected_zone = st.selectbox(
                "Inspect zone",
                zone_options,
                index=zone_options.index(default_zone),
                format_func=lambda z: f"Zone {z}",
                key="graph_node_select",
            )

    focus_id = None if community_focus == "All communities" else int(community_focus.split()[-1])
    plotted_edges = edges[["source_zone_id", "target_zone_id", "trip_count"]].copy()
    if focus_id is not None:
        source_comm = plotted_edges["source_zone_id"].map(community_by_zone)
        target_comm = plotted_edges["target_zone_id"].map(community_by_zone)
        plotted_edges = plotted_edges[(source_comm == focus_id) & (target_comm == focus_id)]
    plotted_edges = plotted_edges.nlargest(edge_limit, "trip_count").reset_index(drop=True)
    pos_lookup = layout_positions.set_index("zone_id")[["layout_x", "layout_y"]].to_dict("index")

    def _edge_segments(frame: pd.DataFrame) -> tuple[list[float | None], list[float | None]]:
        xs: list[float | None] = []
        ys: list[float | None] = []
        for edge in frame.itertuples(index=False):
            source_pos = pos_lookup.get(int(edge.source_zone_id))
            target_pos = pos_lookup.get(int(edge.target_zone_id))
            if source_pos is None or target_pos is None:
                continue
            xs.extend([source_pos["layout_x"], target_pos["layout_x"], None])
            ys.extend([source_pos["layout_y"], target_pos["layout_y"], None])
        return xs, ys

    fig_graph = go.Figure()
    strong_cut = max(1, len(plotted_edges) // 5)
    base_x, base_y = _edge_segments(plotted_edges.iloc[strong_cut:])
    if base_x:
        fig_graph.add_trace(
            go.Scatter(
                x=base_x,
                y=base_y,
                mode="lines",
                line=dict(color=COLORS["cyan"], width=0.7),
                opacity=0.12,
                hoverinfo="skip",
                showlegend=False,
            )
        )
    strong_x, strong_y = _edge_segments(plotted_edges.iloc[:strong_cut])
    if strong_x:
        fig_graph.add_trace(
            go.Scatter(
                x=strong_x,
                y=strong_y,
                mode="lines",
                line=dict(color=COLORS["teal"], width=1.35),
                opacity=0.45,
                hoverinfo="skip",
                name=f"Top {strong_cut:,} edges by trips",
            )
        )
    max_log_degree = max(math.log1p(float(graph_nodes["weighted_degree"].max())), 1.0)
    selected_metrics = node_metrics.loc[node_metrics["zone_id"].astype(int) == int(selected_zone)]
    selected_community = int(selected_metrics.iloc[0]["community_id"]) if not selected_metrics.empty else -1
    for index, cid in enumerate(community_ids):
        subset = graph_nodes[graph_nodes["community_id"].astype(int) == cid].copy()
        if focus_id is not None and cid != focus_id:
            marker_opacity = 0.16
        else:
            marker_opacity = 0.94
        sizes = [
            7.0 + 21.0 * (math.log1p(max(float(value), 0.0)) / max_log_degree)
            for value in subset["weighted_degree"]
        ]
        customdata = list(
            zip(
                subset["zone_id"].astype(int),
                subset["community_id"].astype(int),
                subset["weighted_degree"].astype(float),
                subset["pagerank"].astype(float),
                subset["betweenness"].astype(float),
                subset["weighted_in_degree"].astype(float),
                subset["weighted_out_degree"].astype(float),
            )
        )
        fig_graph.add_trace(
            go.Scatter(
                x=subset["layout_x"],
                y=subset["layout_y"],
                mode="markers",
                name=f"Community {cid} · {len(subset)} zones",
                marker=dict(
                    size=sizes,
                    color=_SEQUENCE[index % len(_SEQUENCE)],
                    line=dict(width=1.05, color=COLORS["surface"]),
                    opacity=marker_opacity,
                ),
                customdata=customdata,
                hovertemplate=(
                    "<b>Zone %{customdata[0]}</b><br>"
                    "Community %{customdata[1]}<br>"
                    "Weighted degree %{customdata[2]:,.0f}<br>"
                    "In / out trips %{customdata[5]:,.0f} / %{customdata[6]:,.0f}<br>"
                    "PageRank %{customdata[3]:.5f}<br>"
                    "Betweenness %{customdata[4]:.4f}<extra></extra>"
                ),
            )
        )
    label_nodes = graph_nodes if focus_id is None else graph_nodes[
        graph_nodes["community_id"].astype(int) == focus_id
    ]
    label_nodes = label_nodes.nlargest(min(14, len(label_nodes)), "pagerank")
    fig_graph.add_trace(
        go.Scatter(
            x=label_nodes["layout_x"],
            y=label_nodes["layout_y"],
            mode="text",
            text=[f"Z{int(zone)}" for zone in label_nodes["zone_id"]],
            textposition="top center",
            textfont=dict(size=9, color=COLORS["text_soft"]),
            hoverinfo="skip",
            showlegend=False,
        )
    )
    if not selected_metrics.empty:
        selected_pos = pos_lookup.get(int(selected_zone))
        if selected_pos is not None:
            fig_graph.add_trace(
                go.Scatter(
                    x=[selected_pos["layout_x"]],
                    y=[selected_pos["layout_y"]],
                    mode="markers",
                    name=f"Inspecting Zone {int(selected_zone)}",
                    marker=dict(
                        size=24,
                        color="rgba(0,0,0,0)",
                        line=dict(width=2.4, color=COLORS["text"]),
                    ),
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
    fig_graph.update_layout(
        dragmode="pan",
        hovermode="closest",
    )
    fig_graph.update_xaxes(visible=False)
    fig_graph.update_yaxes(visible=False)

    graph_col, inspector_col = st.columns([3.05, 1])
    with graph_col:
        render_chart(
            fig_graph,
            title=f"NYC TLC zone mobility graph · {community_focus.lower()} · top {len(plotted_edges):,} directed edges",
            subtitle="Node size scales with weighted degree; colour identifies Louvain community. Drag to pan, scroll to zoom, hover for real zone metrics.",
            kicker="FORCE-LAYOUT GRAPH",
            source=(
                "edges.parquet + node_metrics.parquet; display-only spring layout (seed 42), "
                f"showing top {len(plotted_edges):,} directed edges by trip_count"
            ),
            height=640,
            key="mobility_force_graph",
            config={"scrollZoom": True, "displaylogo": False, "responsive": True},
            layout_overrides={
                "legend": dict(
                    orientation="h",
                    yanchor="top",
                    y=-0.02,
                    x=0,
                    xanchor="left",
                    bgcolor="rgba(0,0,0,0)",
                    font=dict(size=11, color=COLORS["text_soft"]),
                    title_text="",
                ),
                "margin": dict(l=18, r=18, t=56, b=42),
            },
        )
        st.caption(
            "Force-layout positions are generated solely to separate dense communities for visual analysis. "
            "They are not geographic coordinates, map geometry or travel times and are never stored back "
            "into verified graph outputs. Node size scales with weighted degree; label Z# is the real TLC zone ID. "
            "No names or coordinates are available in the local data."
        )
    with inspector_col:
        if not selected_metrics.empty:
            row = selected_metrics.iloc[0]
            community = int(row["community_id"])
            node_row = nodes.loc[nodes["zone_id"].astype(int) == int(selected_zone)]
            observed_as = "—"
            if not node_row.empty:
                observed = []
                if bool(node_row.iloc[0].get("observed_as_pickup", False)):
                    observed.append("pickup")
                if bool(node_row.iloc[0].get("observed_as_dropoff", False)):
                    observed.append("dropoff")
                observed_as = " + ".join(observed) if observed else "—"
            inspector_body = (
                f'<div class="sctp-panel-kicker">SELECTED ZONE · REAL TLC LOCATION ID</div>'
                + f'<div class="sctp-node-zone">Zone {int(selected_zone)}</div>'
                + '<div style="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 10px">'
                + badge(f"Community {community}", "info").value
                + badge(f"Observed as {observed_as}", "neutral").value
                + "</div>"
                + node_stats_html(
                    [
                        ("Weighted degree", f"{float(row['weighted_degree']):,.0f}"),
                        ("Weighted in-degree", f"{float(row['weighted_in_degree']):,.0f}"),
                        ("Weighted out-degree", f"{float(row['weighted_out_degree']):,.0f}"),
                        ("In-degree (zones)", f"{int(row['in_degree']):,}"),
                        ("Out-degree (zones)", f"{int(row['out_degree']):,}"),
                        ("PageRank", f"{float(row['pagerank']):.5f}"),
                        ("Betweenness", f"{float(row['betweenness']):.4f}"),
                        ("Total incident trips", f"{float(node_row.iloc[0]['total_incident_trips']):,.0f}" if not node_row.empty else "—"),
                        ("PageRank rank", f"#{int(row['pagerank_rank'])} of {len(node_metrics)}"),
                        ("Weighted-degree rank", f"#{int(row['weighted_degree_rank'])} of {len(node_metrics)}"),
                        ("Betweenness rank", f"#{int(row['betweenness_rank'])} of {len(node_metrics)}"),
                    ]
                )
                + '<div class="sctp-panel-foot">node_metrics.parquet · nodes.parquet · change zone in the graph controls above</div>'
            )
            render_panel(
                title="Node inspector",
                kicker="ZONE DETAIL",
                subtitle=str(summary.get("product_name", "zone_mobility_graph_v1")),
                body=inspector_body,
                tone="cyan",
            )
        else:
            render_panel(
                title="Node inspector",
                kicker="ZONE DETAIL",
                body="<p>Selected zone is not present in the graph metrics.</p>",
                tone="cyan",
            )
        top_community = next(
            (item for item in summary.get("communities", []) if int(item["community_id"]) == selected_community),
            None,
        )
        if top_community:
            total_weight = sum(float(c["total_weighted_degree"]) for c in summary.get("communities", [])) or 1.0
            render_panel(
                title=f"Community {selected_community}",
                kicker="LOUVAIN COMMUNITY",
                subtitle="Undirected weighted projection",
                body=mini_stats_html(
                    [
                        ("Zones in community", f"{int(top_community['zone_count']):,}"),
                        ("Community incident trips", f"{int(top_community['total_weighted_degree']):,}"),
                        ("Share of weighted degree", f"{float(top_community['total_weighted_degree']) / total_weight * 100:.1f}%"),
                        ("Overall modularity", f"{float(summary['modularity']):.4f}"),
                    ]
                ),
                tone="violet",
            )

    section_header(
        "Highest-volume origins and destinations",
        "Top ten pickup and dropoff zones ranked by weighted out-degree and in-degree from graph_summary.json",
        kicker="MOBILITY HUBS",
    )
    left, right = st.columns(2)
    with left:
        origins = pd.DataFrame(summary["top_origins"]).head(10).copy()
        origins["zone_label"] = "Zone " + origins["zone_id"].astype(str)
        origins = origins.sort_values("weighted_out_degree")
        fig_origins = go.Figure(
            go.Bar(
                x=origins["weighted_out_degree"],
                y=origins["zone_label"],
                orientation="h",
                marker=dict(
                    color=origins["community_id"].map(
                        lambda c: _SEQUENCE[int(c) % len(_SEQUENCE)]
                    ),
                    line=dict(width=0),
                ),
                text=[f"{int(v):,}" for v in origins["weighted_out_degree"]],
                textposition="outside",
                cliponaxis=False,
                customdata=list(
                    zip(
                        origins["community_id"].astype(int),
                        [f"{float(v):,}" for v in origins["pagerank"]],
                    )
                ),
                hovertemplate=(
                    "Zone %{y}<br>Departing trips %{x:,.0f}<br>"
                    "Community %{customdata[0]} · PageRank %{customdata[1]}<extra></extra>"
                ),
            )
        )
        fig_origins.update_xaxes(title="Departing trips (weighted out-degree)", rangemode="tozero")
        render_chart(
            fig_origins,
            title="Top origins by departing trips",
            subtitle="Pickup zones ranked by weighted out-degree; colour shows community",
            kicker="ORIGINS",
            source="graph_summary.json · top_origins; weighted out-degree = departing accepted trips",
            height=350,
            legend=False,
            key="graph_origins_chart",
        )
    with right:
        destinations = pd.DataFrame(summary["top_destinations"]).head(10).copy()
        destinations["zone_label"] = "Zone " + destinations["zone_id"].astype(str)
        destinations = destinations.sort_values("weighted_in_degree")
        fig_destinations = go.Figure(
            go.Bar(
                x=destinations["weighted_in_degree"],
                y=destinations["zone_label"],
                orientation="h",
                marker=dict(
                    color=destinations["community_id"].map(
                        lambda c: _SEQUENCE[int(c) % len(_SEQUENCE)]
                    ),
                    line=dict(width=0),
                ),
                text=[f"{int(v):,}" for v in destinations["weighted_in_degree"]],
                textposition="outside",
                cliponaxis=False,
                customdata=list(
                    zip(
                        destinations["community_id"].astype(int),
                        [f"{float(v):,}" for v in destinations["pagerank"]],
                    )
                ),
                hovertemplate=(
                    "Zone %{y}<br>Arriving trips %{x:,.0f}<br>"
                    "Community %{customdata[0]} · PageRank %{customdata[1]}<extra></extra>"
                ),
            )
        )
        fig_destinations.update_xaxes(title="Arriving trips (weighted in-degree)", rangemode="tozero")
        render_chart(
            fig_destinations,
            title="Top destinations by arriving trips",
            subtitle="Dropoff zones ranked by weighted in-degree; colour shows community",
            kicker="DESTINATIONS",
            source="graph_summary.json · top_destinations; weighted in-degree = arriving accepted trips",
            height=350,
            legend=False,
            key="graph_destinations_chart",
        )

    section_header(
        "Strongest edges & centrality structure",
        "Highest-volume directed zone pairs, PageRank vs betweenness, community sizes and weighted-degree spread",
        kicker="EDGES & CENTRALITY",
    )
    top_edges = pd.DataFrame(summary["top_edges"]).head(12).copy()
    top_edges["route"] = (
        "Zone " + top_edges["source_zone_id"].astype(str) + " → Zone " + top_edges["target_zone_id"].astype(str)
    )
    top_edges = top_edges.sort_values("trip_count")
    fig_edges = go.Figure(
        go.Bar(
            x=top_edges["trip_count"],
            y=top_edges["route"],
            orientation="h",
            marker=dict(color=PRIMARY, line=dict(width=0)),
            text=[f"{int(v):,}" for v in top_edges["trip_count"]],
            textposition="outside",
            cliponaxis=False,
            customdata=list(
                zip(
                    top_edges["avg_trip_distance_miles"].astype(float),
                    top_edges["avg_fare_amount_usd"].astype(float),
                    top_edges["avg_total_amount_usd"].astype(float),
                )
            ),
            hovertemplate=(
                "%{y}<br>Trips %{x:,}<br>Avg distance %{customdata[0]:.2f} mi<br>"
                "Avg fare $%{customdata[1]:.2f} · avg total $%{customdata[2]:.2f}<extra></extra>"
            ),
        )
    )
    fig_edges.update_xaxes(title="Trips on directed edge", rangemode="tozero")
    render_chart(
        fig_edges,
        title="Strongest directed edges by trip_count",
        subtitle="Top 12 origin → destination pairs; hover for average distance and fare recorded on each edge",
        kicker="TOP EDGES",
        source="graph_summary.json · top_edges (edge weight = trip_count)",
        height=400,
        legend=False,
        key="graph_edges_chart",
    )

    left, right = st.columns(2)
    with left:
        scatter = node_metrics.copy()
        scatter["community_label"] = "Community " + scatter["community_id"].astype(str)
        fig_scatter = px.scatter(
            scatter,
            x="pagerank",
            y="betweenness",
            color="community_label",
            hover_data=["zone_id", "weighted_degree"],
            color_discrete_sequence=_SEQUENCE,
            labels={
                "pagerank": "PageRank",
                "betweenness": "Weighted betweenness",
                "community_label": "Community",
                "zone_id": "Zone ID",
                "weighted_degree": "Weighted degree",
            },
        )
        fig_scatter.update_traces(marker=dict(size=7, opacity=0.82, line=dict(width=0.6, color=COLORS["surface"])))
        render_chart(
            fig_scatter,
            title="PageRank vs betweenness by community",
            subtitle="Each point is one real TLC zone; betweenness uses 1 / log1p(trip_count) distance",
            kicker="CENTRALITY",
            source="node_metrics.parquet; PageRank (weighted) vs betweenness (1/log1p(trip_count) distance)",
            height=380,
            key="graph_centrality_chart",
        )
    with right:
        communities = pd.DataFrame(summary["communities"]).copy()
        communities["community_label"] = "Community " + communities["community_id"].astype(str)
        fig_comm = px.bar(
            communities,
            x="community_label",
            y="zone_count",
            color="community_label",
            text="zone_count",
            color_discrete_sequence=_SEQUENCE,
            labels={"community_label": "Louvain community", "zone_count": "Zones"},
        )
        fig_comm.update_traces(textposition="outside", marker_line_width=0, cliponaxis=False)
        fig_comm.update_yaxes(rangemode="tozero")
        render_chart(
            fig_comm,
            title="Zones per Louvain community",
            subtitle="Community membership counts from graph_summary.json",
            kicker="COMMUNITIES",
            source="graph_summary.json · communities; Louvain seed 42, resolution 1.0, undirected weighted projection",
            height=380,
            legend=False,
            key="graph_communities_chart",
        )

    fig_deg = px.histogram(
        node_metrics,
        x="weighted_degree",
        nbins=40,
        log_y=True,
        color_discrete_sequence=[PRIMARY],
        labels={"weighted_degree": "Weighted degree (all incident trips)"},
    )
    fig_deg.update_traces(marker_line_width=0)
    fig_deg.update_yaxes(title="Zones (log scale)")
    render_chart(
        fig_deg,
        title="Weighted-degree distribution across zones",
        subtitle="Log-scaled count of zones per weighted-degree bin; a small hub set carries most trips",
        kicker="DEGREE DISTRIBUTION",
        source="node_metrics.parquet; log-scaled count of zones per weighted-degree bin",
        height=330,
        legend=False,
        key="graph_degree_chart",
    )

    # ------------------------------------------------------------------
    # Tables
    # ------------------------------------------------------------------
    merged = node_metrics.merge(nodes, on="zone_id", how="left")
    ranking = merged.sort_values("pagerank", ascending=False).head(15)
    ranking_rows = []
    for rank, row in enumerate(ranking.itertuples(index=False), start=1):
        ranking_rows.append(
            [
                f"#{rank}",
                raw(f'<span class="mono">Zone {int(row.zone_id)}</span>'),
                badge(f"Community {int(row.community_id)}", "info"),
                f"{int(row.in_degree):,}",
                f"{int(row.out_degree):,}",
                f"{float(row.weighted_in_degree):,.0f}",
                f"{float(row.weighted_out_degree):,.0f}",
                f"{float(row.weighted_degree):,.0f}",
                f"{float(row.pagerank):.5f}",
                f"{float(row.betweenness):.4f}",
                f"{float(row.total_incident_trips):,.0f}",
            ]
        )
    render_table_panel(
        title="Top 15 zones by PageRank",
        kicker="PAGERANK RANKING",
        subtitle="Weighted PageRank, normalized betweenness and directed / weighted degree from node_metrics.parquet",
        headers=[
            "Rank",
            "Zone ID",
            "Community",
            "In-degree",
            "Out-degree",
            "Weighted in",
            "Weighted out",
            "Weighted degree",
            "PageRank",
            "Betweenness",
            "Incident trips",
        ],
        rows=ranking_rows,
        aligns=["center", "left", "center", "right", "right", "right", "right", "right", "right", "right", "right"],
        compact=True,
        min_width=1100,
        source="node_metrics.parquet · nodes.parquet",
        tone="cyan",
    )
    st.caption(
        "Zone IDs are genuine TLC location IDs; no names or coordinates are available in the local data."
    )

    edge_sample = edges.sort_values("trip_count", ascending=False).head(10)
    edge_rows = []
    for row in edge_sample.itertuples(index=False):
        edge_rows.append(
            [
                f"Zone {int(row.source_zone_id)}",
                "→",
                f"Zone {int(row.target_zone_id)}",
                f"{int(row.trip_count):,}",
                f"{float(row.avg_trip_distance_miles):.2f} mi",
                f"${float(row.avg_fare_amount_usd):,.2f}",
                f"${float(row.avg_total_amount_usd):,.2f}",
            ]
        )
    render_table_panel(
        title="Strongest directed edges · actual graph rows",
        kicker="EDGE SAMPLE",
        subtitle="Top 10 directed edges by trip_count with recorded average distance and fare",
        headers=["From zone", "", "To zone", "Trips", "Avg distance", "Avg fare", "Avg total"],
        rows=edge_rows,
        aligns=["left", "center", "left", "right", "right", "right", "right"],
        compact=True,
        min_width=780,
        source="edges.parquet · top 10 by trip_count",
        tone="teal",
    )

    with st.expander("Methodology, algorithm settings and limitations", expanded=False):
        algorithms = metadata["algorithms"]
        graph_meta = metadata["graph"]
        st.markdown(
            f"- **Edge weight:** {graph_meta['edge_weight']}\n"
            f"- **Degree:** {algorithms['degree']}\n"
            f"- **PageRank:** NetworkX, weight=`{algorithms['pagerank']['weight']}`, "
            f"alpha={algorithms['pagerank']['alpha']}, tol={algorithms['pagerank']['tol']}, "
            f"max_iter={algorithms['pagerank']['max_iter']}\n"
            f"- **Betweenness:** {algorithms['betweenness']['distance_transform']} "
            f"(normalized={algorithms['betweenness']['normalized']})\n"
            f"- **Communities:** {algorithms['community']['projection']}; "
            f"seed={algorithms['community']['seed']}, resolution={algorithms['community']['resolution']}\n"
            f"- **Preprocessing:** {metadata['preprocessing']['valid_zone_rule']}; "
            f"{metadata['preprocessing']['self_loop_policy']} "
            f"batch_size={metadata['preprocessing']['batch_size']:,}\n"
            f"- **Reproduction:** `{metadata['reproduction']['command']}`"
        )
        st.markdown("**Limitations**")
        for limitation in metadata["limitations"]:
            st.markdown(f"- {limitation}")
        st.markdown("**Recorded verification checks**")
        check_rows = [
            [key.replace("_", " "), badge("PASSED" if value else "FAILED", "ok" if value else "danger")]
            for key, value in summary.get("checks", {}).items()
        ]
        st.markdown(
            table_html(
                ["Check", "Result"],
                check_rows,
                aligns=["left", "center"],
                compact=True,
                min_width=560,
            ),
            unsafe_allow_html=True,
        )
        st.markdown("**Input source files (hashed during the build)**")
        st.json(metadata["source"])
