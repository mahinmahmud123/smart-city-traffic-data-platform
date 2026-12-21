"""Page: Semantic Data Discovery (X02) — local Qdrant search and recorded evaluation."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.visualisation.components.cards import (
    factor_list_html,
    mini_stats_html,
    render_info_grid,
    render_kpi_grid,
    render_status_grid,
)
from src.visualisation.components.charts import ACCENT, PRIMARY, render_chart
from src.visualisation.components.layout import (
    callout,
    render_brand_header,
    render_search_result,
    render_source_caption,
    section_header,
)
from src.visualisation.components.tables import badge, esc, raw, render_panel, render_table_panel, table_html
from src.visualisation.components.theme import CHART_COLORS
from src.visualisation.data import DashboardDataError
from src.visualisation.data.api_client import (
    API_START_COMMAND,
    ApiServiceError,
    api_base_url,
    api_get,
    get_health,
)

from .common import get_json

_PAGE = "Semantic Data Discovery"


def _api_offline(message: str) -> None:
    callout(
        "<strong>REST API offline</strong><br/>"
        f"{esc(message)}<br/>Start the read-only API with "
        f"<code>{esc(API_START_COMMAND)}</code> and reload this page. "
        "The recorded index manifest and evaluation below remain readable from preserved artifacts; "
        "this dashboard never opens the local Qdrant database from a second process.",
        kind="warn",
        title="Search API unavailable",
        icon="alert",
    )


def page_semantic_discovery() -> None:
    render_brand_header(
        _PAGE,
        "Intelligent Data Discovery Console · X02 local semantic search over verified documentation, contracts, reports and lineage",
    )
    try:
        manifest = get_json("outputs/extensions/discovery/index_manifest.json")
    except DashboardDataError as exc:
        st.error(f"**Discovery index manifest unavailable**\n\n{exc}")
        return

    manifest_kpis = [
        {
            "label": "Indexed documents",
            "value": f"{manifest['document_count']:,}",
            "description": "Verified documentation, contracts, reports and lineage files indexed locally",
            "icon": "file",
            "accent": "cyan",
            "status": str(manifest.get("index_version", "v1")),
            "status_kind": "info",
        },
        {
            "label": "Vector chunks",
            "value": f"{manifest['chunk_count']:,}",
            "description": "Chunk points stored in the single local Qdrant collection",
            "icon": "layers",
            "accent": "violet",
            "status": f"{manifest.get('points_count', manifest['chunk_count']):,} points",
            "status_kind": "ok",
        },
        {
            "label": "Embedding model",
            "value": "BGE-small-en-v1.5",
            "description": "Local FastEmbed ONNX CPU embeddings, no remote embedding API",
            "icon": "cpu",
            "accent": "teal",
            "status": "ONNX CPU",
            "status_kind": "info",
        },
        {
            "label": "Vector size",
            "value": f"{manifest['embedding_model_dimension']} dims",
            "description": "Cosine-distance vectors stored in the local Qdrant collection",
            "icon": "gauge",
            "accent": "blue",
            "status": f"Distance: {manifest.get('distance', 'cosine')}",
            "status_kind": "info",
        },
        {
            "label": "Qdrant mode",
            "value": "Local persistent",
            "description": f"Local on-disk Qdrant at {manifest.get('qdrant_path')} (owned only by the API process)",
            "icon": "database",
            "accent": "amber",
            "status": "Local on-disk",
            "status_kind": "ok",
        },
    ]
    render_kpi_grid(manifest_kpis, hidden_native_key="sctp_native_discovery_manifest", cols=5)
    render_source_caption(
        "outputs/extensions/discovery/index_manifest.json · "
        f"{manifest.get('qdrant_path', 'data/extensions/discovery/qdrant_local')} (local persistent Qdrant, gitignored)"
    )
    st.caption(
        "Documents were embedded locally with FastEmbed ONNX CPU (no PyTorch, no remote embedding "
        "API). Search returns source passages only; no LLM-generated answer is produced."
    )

    categories_chunks = manifest.get("categories_chunk_counts", {})
    products_chunks = manifest.get("products_chunk_counts", {})
    top_categories = sorted(categories_chunks.items(), key=lambda kv: kv[1], reverse=True)[:8]
    category_total = sum(categories_chunks.values()) or 1
    info_body = (
        mini_stats_html(
            [
                ("Index name", manifest.get("index_name")),
                ("Embedding backend", manifest.get("embedding_backend")),
                ("Created (UTC)", manifest.get("created_at_utc")),
                ("Source documents", f"{int(manifest.get('document_count', 0)):,}"),
                ("Chunks", f"{int(manifest.get('chunk_count', 0)):,}"),
                ("Evaluation model", manifest.get("embedding_model")),
            ]
        )
        + '<div class="sctp-panel-kicker" style="margin-top:10px">CHUNKS BY DOCUMENT CATEGORY</div>'
        + factor_list_html([(name, count / category_total) for name, count in top_categories])
        + '<div class="sctp-panel-foot">outputs/extensions/discovery/index_manifest.json · '
        "search returns source passages only, no LLM-generated answer</div>"
    )
    render_panel(
        title="Index manifest snapshot",
        kicker="LOCAL VECTOR INDEX",
        subtitle="Recorded index metadata; the dashboard never opens the Qdrant database itself",
        body=info_body,
        right=badge(
            f"{int(manifest.get('document_count', 0))} docs · {int(manifest.get('chunk_count', 0))} chunks",
            "info",
        ),
        tone="violet",
    )

    section_header(
        "Enterprise semantic search",
        "Ask a natural-language question; the read-only API embeds it locally and returns the closest verified source passages",
        kicker="SEARCH WORKSPACE",
        right=badge("Source passages only · no generated answer", "neutral"),
    )

    try:
        health = get_health()
    except ApiServiceError as exc:
        _api_offline(str(exc))
        return

    health_data = health["data"]
    index_open = bool(health_data.get("discovery_open"))
    manifest_present = bool(health_data.get("discovery_manifest_present"))
    if index_open:
        index_state = "discovery index reported open by the API process"
    elif manifest_present:
        index_state = (
            "discovery manifest present; the API lazy-opens its single local Qdrant index on the "
            "first search, so discovery_open=false before the first query is expected"
        )
    else:
        index_state = "discovery manifest missing on the API host"
    base = api_base_url()
    callout(
        f"<strong>REST API {esc(health_data['api_version'])} online</strong> at <code>{esc(base)}</code> — "
        f"{esc(index_state)}. This dashboard never opens the local Qdrant database from a second process.",
        kind="ok",
        title="Search service online",
        icon="check",
    )
    if not index_open and manifest_present:
        callout(
            "<strong>Health semantics:</strong> <code>discovery_open</code> reports whether the API "
            "process has already opened the persistent Qdrant client, not whether semantic search is "
            "available. The manifest is present and the index is opened lazily inside the API on the "
            "first <code>/api/v1/discovery/search</code> request; only one process may own that local "
            "database at a time.",
            kind="note",
            title="Index status consistency",
            icon="shield",
        )

    render_status_grid(
        [
            {
                "title": "Search API",
                "subtitle": f"GET {base}/api/v1/discovery/search",
                "icon": "search",
                "accent": "teal",
                "status": "Online",
                "status_kind": "ok",
                "lines": [
                    ("API version", health_data.get("api_version")),
                    ("Read-only service", str(health_data.get("read_only"))),
                    ("Discovery manifest", "Present" if manifest_present else "Missing"),
                    ("Index open now", "Yes" if index_open else "Lazy — opens on first search"),
                ],
                "foot": "Only one process may own the local Qdrant collection at a time.",
            },
            {
                "title": "Retrieval method",
                "subtitle": "BGE-small-en-v1.5 cosine similarity over 658 chunks",
                "icon": "cpu",
                "accent": "violet",
                "status": "Local only",
                "status_kind": "info",
                "lines": [
                    ("Embedding backend", manifest.get("embedding_backend")),
                    ("Vector dimension", f"{manifest.get('embedding_model_dimension')} dims"),
                    ("Documents / chunks", f"{manifest['document_count']} / {manifest['chunk_count']}"),
                    ("Answer generation", "None — passages only"),
                ],
                "foot": "No remote embedding API and no LLM-generated answer is used.",
            },
        ],
        cols=2,
    )

    categories = ["(any)"] + sorted(categories_chunks)
    with st.container(key="discovery-search-panel"):
        with st.form("discovery_search_form"):
            st.markdown(
                '<div class="sctp-panel-kicker">QUERY THE VERIFIED DOCUMENT INDEX</div>',
                unsafe_allow_html=True,
            )
            query = st.text_input(
                "Natural-language query",
                value="Which report explains quarantined TLC rows and data quality checks?",
                help="Passages are ranked by local BGE-small-en-v1.5 cosine similarity; no remote API or LLM answer is used.",
            )
            col_a, col_b, col_c = st.columns([1.6, 1.2, 0.8])
            with col_a:
                category = st.selectbox("Document category filter", categories)
            with col_b:
                top_k = st.slider("Results to return (top-k)", min_value=1, max_value=10, value=5)
            with col_c:
                st.markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
                submitted = st.form_submit_button("Search semantic index", use_container_width=True)

    if submitted:
        if not query.strip():
            callout("Enter a non-empty query.", kind="warn")
        else:
            params: dict[str, Any] = {"q": query, "top_k": top_k}
            if category != "(any)":
                params["category"] = category
            try:
                response = api_get("/api/v1/discovery/search", params=params)
            except ApiServiceError as exc:
                _api_offline(str(exc))
            else:
                results = response["results"]
                render_source_caption(
                    f"GET /api/v1/discovery/search?q={query}&top_k={top_k}"
                    + (f"&category={category}" if category != "(any)" else "")
                )
                section_header(
                    f"{response['count']} passages returned",
                    f"Ranked by cosine similarity using {response['embedding_model']} · top-k={top_k}"
                    + (f" · category filter={category}" if category != "(any)" else ""),
                    kicker="SEARCH RESULTS",
                    right=badge(f"top-k = {top_k}", "info"),
                )
                if not results:
                    callout(
                        "No passages matched this query and optional category filter. Try a broader query "
                        "or reset the category filter.",
                        kind="note",
                        title="No matching passages",
                    )
                for row in results:
                    render_search_result(
                        rank=int(row["rank"]),
                        score=float(row["score"]),
                        source_path=row["source_path"],
                        category=row.get("document_category", ""),
                        product=row.get("product_name", ""),
                        chunk=f"{row['chunk_index'] + 1}/{row['chunk_count']}",
                        doc_id=row.get("doc_id", ""),
                        version=row.get("version", ""),
                        sha256=row.get("source_sha256", ""),
                        text=row["text"],
                    )
                    if row.get("schema_fields"):
                        st.caption("Schema fields: " + ", ".join(row["schema_fields"]))
                if results:
                    with st.expander("Ranked results table (all fields)", expanded=False):
                        ranked_rows = [
                            [
                                badge(f"#{int(row['rank'])}", "info"),
                                f"{float(row['score']):.4f}",
                                row["source_path"],
                                badge(str(row.get("document_category") or "uncategorised"), "neutral"),
                                str(row.get("product_name") or "platform"),
                                f"{int(row['chunk_index']) + 1}/{int(row['chunk_count'])}",
                            ]
                            for row in results
                        ]
                        st.markdown(
                            table_html(
                                ["Rank", "Score", "Source", "Category", "Product", "Chunk"],
                                ranked_rows,
                                aligns=["center", "right", "left", "center", "left", "center"],
                                compact=True,
                                min_width=860,
                            ),
                            unsafe_allow_html=True,
                        )

    # ------------------------------------------------------------------
    # Recorded retrieval evaluation
    # ------------------------------------------------------------------
    section_header(
        "Recorded retrieval evaluation",
        "36 manually defined queries measured against the local index and a BM25 keyword baseline over the same chunks",
        kicker="EVALUATION",
        right=badge("Recorded artifact · not live", "info"),
    )
    try:
        evaluation = get_json("outputs/extensions/discovery/evaluation_report.json")
    except DashboardDataError:
        st.caption("Evaluation report has not been generated yet (scripts/102_build_discovery_index.ps1).")
        return
    semantic = evaluation["semantic"]
    baseline = evaluation["keyword_baseline"]
    render_source_caption("outputs/extensions/discovery/evaluation_report.json")
    eval_kpis = [
        {
            "label": "Queries",
            "value": f"{evaluation['query_count']}",
            "description": "Manually defined evaluation queries with expected relevant documents",
            "icon": "search",
            "accent": "cyan",
            "status": f"top-{evaluation.get('top_k', 5)}",
            "status_kind": "info",
        },
        {
            "label": "Semantic Recall@5",
            "value": f"{semantic['recall_at_5']:.3f}",
            "description": f"BGE-small-en-v1.5 local semantic retrieval · BM25 baseline {baseline['recall_at_5']:.3f}",
            "icon": "target",
            "accent": "violet",
            "status": "Below BM25" if float(semantic["recall_at_5"]) < float(baseline["recall_at_5"]) else "Above BM25",
            "status_kind": "warn" if float(semantic["recall_at_5"]) < float(baseline["recall_at_5"]) else "ok",
            "meter": float(semantic["recall_at_5"]),
            "meter_label": "semantic Recall@5 (0–1 scale)",
        },
        {
            "label": "Semantic MRR@5",
            "value": f"{semantic['mrr_at_5']:.3f}",
            "description": f"Mean reciprocal rank of first relevant hit · BM25 baseline {baseline['mrr_at_5']:.3f}",
            "icon": "gauge",
            "accent": "teal",
            "status": "Recorded",
            "status_kind": "info",
            "meter": float(semantic["mrr_at_5"]),
            "meter_label": "semantic MRR@5 (0–1 scale)",
        },
        {
            "label": "Semantic success@5",
            "value": f"{semantic['retrieval_success_at_5']:.3f}",
            "description": f"Queries with at least one relevant hit in top 5 · baseline {baseline['retrieval_success_at_5']:.3f}",
            "icon": "check",
            "accent": "blue",
            "status": f"{int(semantic['queries_with_any_hit_at_5'])} of {evaluation['query_count']} queries hit",
            "status_kind": "info",
        },
        {
            "label": "Semantic latency",
            "value": f"{semantic['latency_ms_mean']:.1f} ms",
            "description": f"Mean embedding + search latency · p95 {semantic.get('latency_ms_p95', 0):.1f} ms · BM25 {baseline['latency_ms_mean']:.1f} ms",
            "icon": "clock",
            "accent": "amber",
            "status": "Includes embedding",
            "status_kind": "info",
        },
    ]
    render_kpi_grid(eval_kpis, hidden_native_key="sctp_native_discovery_eval", cols=5)

    st.caption(
        "Evaluation queries and expected relevant documents were defined manually before "
        "measuring. The keyword baseline is BM25 over the same chunks; it is not a strawman "
        "and is reported with identical scoring rules."
    )
    semantic_misses = [item["id"] for item in evaluation["per_query"] if int(item["semantic"]["hits"]) == 0]
    baseline_misses = [
        item["id"] for item in evaluation["per_query"] if int(item["keyword_baseline"]["hits"]) == 0
    ]
    recall_note = "below" if float(semantic["recall_at_5"]) < float(baseline["recall_at_5"]) else "above"
    callout(
        f"<strong>Honest evaluation readout:</strong> semantic Recall@5 {semantic['recall_at_5']:.4f} "
        f"vs BM25 {baseline['recall_at_5']:.4f} ({recall_note} baseline); semantic MRR@5 "
        f"{semantic['mrr_at_5']:.4f} vs BM25 {baseline['mrr_at_5']:.4f}; success@5 "
        f"{semantic['retrieval_success_at_5']:.4f} vs {baseline['retrieval_success_at_5']:.4f}. "
        f"Semantic zero-hit queries: {', '.join(semantic_misses) or 'none'}. "
        f"BM25 zero-hit queries: {', '.join(baseline_misses) or 'none'}. "
        f"Mean latency is {semantic['latency_ms_mean']:.1f} ms for semantic embedding + search vs "
        f"{baseline['latency_ms_mean']:.1f} ms for BM25. This is a modest local 36-query evaluation, "
        "not a general retrieval benchmark: the semantic index misses some keyword-exact queries "
        "and does not dominate BM25 on Recall@5.",
        kind="warn" if recall_note == "below" else "note",
        title="Honest evaluation readout",
        icon="shield",
    )

    comparison = pd.DataFrame(
        [
            {
                "metric": "Recall@5",
                "semantic": float(semantic["recall_at_5"]),
                "bm25": float(baseline["recall_at_5"]),
            },
            {
                "metric": "MRR@5",
                "semantic": float(semantic["mrr_at_5"]),
                "bm25": float(baseline["mrr_at_5"]),
            },
            {
                "metric": "Success@5",
                "semantic": float(semantic["retrieval_success_at_5"]),
                "bm25": float(baseline["retrieval_success_at_5"]),
            },
        ]
    )
    fig_eval = go.Figure()
    fig_eval.add_bar(
        x=comparison["metric"],
        y=comparison["semantic"],
        name="Semantic BGE-small-en-v1.5",
        marker=dict(color=PRIMARY, line=dict(width=0)),
        text=[f"{value:.3f}" for value in comparison["semantic"]],
        textposition="outside",
        cliponaxis=False,
    )
    fig_eval.add_bar(
        x=comparison["metric"],
        y=comparison["bm25"],
        name="BM25 keyword baseline",
        marker=dict(color=ACCENT, line=dict(width=0)),
        text=[f"{value:.3f}" for value in comparison["bm25"]],
        textposition="outside",
        cliponaxis=False,
    )
    fig_eval.update_layout(barmode="group")
    fig_eval.update_yaxes(title="Score (0–1)", range=[0, 1.12])
    fig_eval.update_xaxes(title="")
    render_chart(
        fig_eval,
        title="Recorded retrieval evaluation · semantic vs BM25",
        subtitle="Recall@5, MRR@5 and success@5 measured on the same 36 manually defined queries",
        kicker="SEMANTIC VS KEYWORD BASELINE",
        source="outputs/extensions/discovery/evaluation_report.json · semantic vs keyword_baseline",
        height=340,
        key="discovery_eval_chart",
    )

    raw_index_status = evaluation.get("index_status")
    if isinstance(raw_index_status, dict):
        index_status_label = "available" if raw_index_status.get("available") else "unavailable"
    else:
        index_status_label = str(raw_index_status or "recorded")
    raw_coverage = evaluation.get("coverage")
    if isinstance(raw_coverage, dict):
        try:
            ratio = float(raw_coverage.get("coverage_ratio", 0.0))
        except (TypeError, ValueError):
            ratio = 0.0
        coverage_label = (
            f"{ratio:.0%} · {int(raw_coverage.get('documents_indexed', 0))}/"
            f"{int(raw_coverage.get('source_manifest_entries', 0))} docs · "
            f"{int(raw_coverage.get('chunks_indexed', 0)):,} chunks"
        )
    else:
        coverage_label = str(raw_coverage if raw_coverage not in (None, "") else "n/a")
    render_info_grid(
        [
            {
                "title": "Metadata filter check",
                "kicker": "FILTERED SEARCH",
                "icon": "shield",
                "accent": "teal",
                "status": "Passed" if evaluation["metadata_filter_check"]["all_results_match_filter"] else "Failed",
                "status_kind": "ok" if evaluation["metadata_filter_check"]["all_results_match_filter"] else "danger",
                "body": (
                    f"<strong>Filter:</strong> document_category = "
                    f"{evaluation['metadata_filter_check']['filter'].get('document_category')}<br/>"
                    f"<strong>Results checked:</strong> {evaluation['metadata_filter_check']['result_count']} · "
                    f"all match filter: {evaluation['metadata_filter_check']['all_results_match_filter']}"
                ),
                "footer": "outputs/extensions/discovery/evaluation_report.json · metadata_filter_check",
            },
            {
                "title": "Index coverage at evaluation time",
                "kicker": "EVALUATION SNAPSHOT",
                "icon": "database",
                "accent": "violet",
                "status": index_status_label,
                "status_kind": "info",
                "body": mini_stats_html(
                    [
                        ("Index name", evaluation.get("index_name")),
                        ("Indexed documents", f"{int(evaluation.get('index_document_count', 0)):,}"),
                        ("Indexed chunks", f"{int(evaluation.get('index_chunk_count', 0)):,}"),
                        ("Embedding model", evaluation.get("embedding_model")),
                        ("Coverage", coverage_label),
                        ("Created (UTC)", evaluation.get("created_at_utc")),
                    ]
                ),
                "footer": "outputs/extensions/discovery/evaluation_report.json",
            },
        ],
        cols=2,
    )

    with st.expander("Per-query evaluation detail", expanded=False):
        per_query_rows = [
            [
                item["id"],
                item["query"],
                badge("hit" if item["semantic"]["hits"] > 0 else "miss", "ok" if item["semantic"]["hits"] > 0 else "warn"),
                f"{float(item['semantic']['recall_at_5']):.2f}",
                f"{float(item['semantic']['reciprocal_rank_at_5']):.3f}",
                badge("hit" if item["keyword_baseline"]["hits"] > 0 else "miss", "ok" if item["keyword_baseline"]["hits"] > 0 else "warn"),
                f"{float(item['keyword_baseline']['recall_at_5']):.2f}",
                f"{float(item['keyword_baseline']['reciprocal_rank_at_5']):.3f}",
            ]
            for item in evaluation["per_query"]
        ]
        render_table_panel(
            title="Per-query semantic and BM25 results",
            kicker="36 QUERIES",
            headers=[
                "ID",
                "Query",
                "Semantic",
                "Semantic recall",
                "Semantic RR",
                "BM25",
                "BM25 recall",
                "BM25 RR",
            ],
            rows=per_query_rows,
            aligns=["center", "left", "center", "right", "right", "center", "right", "right"],
            compact=True,
            min_width=1020,
            source="outputs/extensions/discovery/evaluation_report.json · per_query",
            tone="violet",
        )

    with st.expander("Indexed sources and stable document identifiers", expanded=False):
        clean_rows = [
            [
                item.get("source_path"),
                badge(str(item.get("document_category") or "uncategorised"), "info"),
                str(item.get("product_name") or "platform"),
                f"{int(item.get('chunks', item.get('chunk_count', 0))):,}",
                f"{int(item.get('bytes', 0)):,}",
                raw(f'<span class="mono">{esc(str(item.get("sha256", ""))[:20])}…</span>'),
            ]
            for item in manifest.get("sources", [])
        ]
        st.markdown(
            table_html(
                ["Source path", "Category", "Product", "Chunks", "Bytes", "SHA-256"],
                clean_rows,
                aligns=["left", "center", "left", "right", "right", "left"],
                compact=True,
                min_width=920,
            ),
            unsafe_allow_html=True,
        )
