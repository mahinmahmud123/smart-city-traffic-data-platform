"""Evaluate the X02 semantic index with manually defined relevance judgements.

Metrics are computed over retrieved *source documents* (distinct source paths,
ranked by the best-scoring chunk) to avoid inflating scores with multiple chunks
from the same file. A keyword BM25-style baseline is evaluated on the same
chunks and queries for comparison.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import time
from collections import Counter
from pathlib import Path
from typing import Any

from .config import DEFAULT_DB_PATH, EMBEDDING_MODEL, EVALUATION_PATH, MANIFEST_PATH, stable_json, utc_now

# Manually defined query set: query -> expected relevant project source files.
# Multiple expected files are allowed; each is a genuine source of the answer.
EVALUATION_QUERIES: list[dict[str, Any]] = [
    {"id": "Q01", "query": "Find data suitable for traffic prediction", "expected": ["DATA_PRODUCTS.md", "traffic_features_v1.schema.json"]},
    {"id": "Q02", "query": "Find five-minute streaming traffic metrics", "expected": ["traffic_window_metrics_v1.schema.json", "STREAMING_PROCESSING_REPORT.md", "DATA_CONTRACTS.md"]},
    {"id": "Q03", "query": "Find datasets with temporal train/test splits", "expected": ["DATA_TRANSFORMATION_REPORT.md", "DATA_CONTRACTS.md", "DATA_PRODUCTS.md"]},
    {"id": "Q04", "query": "Find quality reports containing quarantined TLC rows", "expected": ["DATA_QUALITY_REPORT.md", "quality_report.json"]},
    {"id": "Q05", "query": "Find the schema for historical traffic observations", "expected": ["traffic_hourly_v1.schema.json", "DATA_CONTRACTS.md"]},
    {"id": "Q06", "query": "PageRank and betweenness centrality on the taxi origin destination graph", "expected": ["GRAPH_ANALYTICS_REPORT.md", "graph_metadata.json", "graph_summary.json"]},
    {"id": "Q07", "query": "KITTI road image manifest is metadata only with no images available", "expected": ["road_image_manifest_v1.schema.json", "DATA_PRODUCT_CATALOGUE.md"]},
    {"id": "Q08", "query": "Parquet versus CSV benchmark speedup and file size reduction", "expected": ["PERFORMANCE_REPORT.md", "benchmark_report.json"]},
    {"id": "Q09", "query": "Kafka Flink at-least-once processing and deduplication semantics", "expected": ["STREAMING_DESIGN.md", "STREAMING_PROCESSING_REPORT.md", "STREAMING_ARCHITECTURE.md"]},
    {"id": "Q10", "query": "checkpoint savepoint recovery after Kafka outage duplicate resend", "expected": ["STREAMING_RECOVERY_REPORT.md", "REPRODUCIBILITY_REPORT.md"]},
    {"id": "Q11", "query": "HDFS architecture with three DataNodes and replication factor three", "expected": ["ARCHITECTURE.md", "DECISIONS.md"]},
    {"id": "Q12", "query": "UCI Metro Interstate traffic volume and weather dataset provenance", "expected": ["source_inventory.json", "DATA_TRANSFORMATION_REPORT.md"]},
    {"id": "Q13", "query": "NYC TLC yellow taxi trip pickup and dropoff zone identifiers", "expected": ["DATA_TRANSFORMATION_REPORT.md", "source_inventory.json"]},
    {"id": "Q14", "query": "How to start the Streamlit dashboard locally", "expected": ["DASHBOARD_GUIDE.md", "README.md"]},
    {"id": "Q15", "query": "REST API endpoints and OpenAPI Swagger documentation", "expected": ["REST_API_REFERENCE.md", "README.md"]},
    {"id": "Q16", "query": "semantic data discovery using local embeddings and vector retrieval", "expected": ["SEMANTIC_DISCOVERY_REPORT.md", "EXTENSIONS_OVERVIEW.md"]},
    {"id": "Q17", "query": "data lineage nodes and edges from source to product", "expected": ["lineage.json", "DATA_TRANSFORMATION_REPORT.md"]},
    {"id": "Q18", "query": "Spark SQL analytical queries Q1 through Q5 results", "expected": ["SPARK_BATCH_PROCESSING.md", "q1_hourly_volume_profile.csv", "DATA_TRANSFORMATION_REPORT.md"]},
    {"id": "Q19", "query": "data quality rules for fare amount trip duration and quarantine reasons", "expected": ["DATA_CONTRACTS.md", "DATA_QUALITY_REPORT.md"]},
    {"id": "Q20", "query": "weather hourly reconciliation valid missing and duplicate records", "expected": ["DATA_QUALITY_REPORT.md", "quality_report.json"]},
    {"id": "Q21", "query": "product contract validation row counts and SHA-256 checksums", "expected": ["product_catalog.json", "DATA_PRODUCTS.md", "DATA_PRODUCT_CATALOGUE.md"]},
    {"id": "Q22", "query": "How many rows are in traffic_window_metrics_v1", "expected": ["product_catalog.json", "DATA_PRODUCTS.md", "DATA_PRODUCT_CATALOGUE.md"]},
    {"id": "Q23", "query": "Docker Compose sequential profiles for low memory execution", "expected": ["DEPLOYMENT_GUIDE.md", "DECISIONS.md"]},
    {"id": "Q24", "query": "extension acceptance criteria X01 graph X02 discovery X03 REST API", "expected": ["EXTENSIONS_OVERVIEW.md", "EXTENSION_EVALUATION_REPORT.md", "EXTENSIONS_ARCHITECTURE.md"]},
    {"id": "Q25", "query": "How to run tests and where evidence is stored", "expected": ["README.md", "SUBMISSION_CHECKLIST.md", "EVIDENCE_INDEX.md"]},
    {"id": "Q26", "query": "weighted betweenness distance transformation using inverse log trip count", "expected": ["GRAPH_ANALYTICS_REPORT.md", "graph_metadata.json"]},
    {"id": "Q27", "query": "semantic retrieval evaluation with Recall@5 and MRR@5", "expected": ["SEMANTIC_DISCOVERY_REPORT.md", "EXTENSION_EVALUATION_REPORT.md"]},
    {"id": "Q28", "query": "protect official product hashes HDFS paths and independent read-back evidence", "expected": ["EVIDENCE_INDEX.md", "DATA_PRODUCT_CATALOGUE.md", "REPRODUCIBILITY_REPORT.md"]},
    {"id": "Q29", "query": "dashboard visualisation source traceability and data source expander", "expected": ["VISUALISATION_SOURCE_TRACE.md", "DASHBOARD_GUIDE.md"]},
    {"id": "Q30", "query": "How to start the REST API with uvicorn on localhost port 8000", "expected": ["REST_API_REFERENCE.md", "README.md"]},
    {"id": "Q31", "query": "community detection on undirected projection of directed taxi graph", "expected": ["GRAPH_ANALYTICS_REPORT.md", "graph_metadata.json"]},
    {"id": "Q32", "query": "quarantined TLC trips with invalid fare amount and nonpositive duration", "expected": ["quality_report.json", "DATA_QUALITY_REPORT.md"]},
    {"id": "Q33", "query": "Open-Meteo hourly weather archive source ingestion", "expected": ["source_inventory.json", "DATA_TRANSFORMATION_REPORT.md"]},
    {"id": "Q34", "query": "dashboard five pages overview traffic streaming data products quality performance", "expected": ["DASHBOARD_GUIDE.md", "VISUALISATION_SOURCE_TRACE.md", "README.md"]},
    {"id": "Q35", "query": "extension module architecture under src extensions graph discovery and src api", "expected": ["EXTENSIONS_ARCHITECTURE.md", "EXTENSIONS_OVERVIEW.md"]},
    {"id": "Q36", "query": "Flink event-time tumbling windows five minutes late data policy", "expected": ["STREAMING_DESIGN.md", "STREAMING_PROCESSING_REPORT.md", "STREAMING_ARCHITECTURE.md"]},
]

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "in", "is", "it",
    "of", "on", "or", "that", "the", "to", "was", "were", "with", "what", "which", "who", "how",
    "where", "when", "why", "do", "does", "did", "can", "could", "should", "would", "my", "your",
    "this", "these", "those", "into", "about", "over", "under", "than", "then", "there", "their",
}


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9_@]+", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


class KeywordBaseline:
    """Small BM25 baseline over the same indexed chunks (no embeddings)."""

    def __init__(self, payloads: list[dict[str, Any]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.docs: list[tuple[str, list[str], Counter]] = []
        df: Counter = Counter()
        for payload in payloads:
            tokens = tokenize(payload.get("text", ""))
            counts = Counter(tokens)
            for term in counts:
                df[term] += 1
            self.docs.append((payload.get("source_path", ""), tokens, counts))
        self.n = len(self.docs)
        lengths = [len(tokens) for _, tokens, _ in self.docs]
        self.avgdl = statistics.mean(lengths) if lengths else 1.0
        self.idf = {term: math.log(1.0 + (self.n - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()}

    def search_documents(self, query: str, top_k: int = 5) -> list[str]:
        q_tokens = tokenize(query)
        scored: list[tuple[float, str]] = []
        for source_path, tokens, counts in self.docs:
            dl = len(tokens) or 1
            score = 0.0
            for term in q_tokens:
                tf = counts.get(term, 0)
                if not tf:
                    continue
                idf = self.idf.get(term, 0.0)
                denom = tf + self.k1 * (1.0 - self.b + self.b * dl / self.avgdl)
                score += idf * tf * (self.k1 + 1.0) / denom
            if score > 0:
                scored.append((score, source_path))
        scored.sort(key=lambda x: (-x[0], x[1]))
        ranked: list[str] = []
        for _, source_path in scored:
            if source_path not in ranked:
                ranked.append(source_path)
            if len(ranked) >= top_k:
                break
        return ranked


def dedupe_ranked_sources(results: list[dict[str, Any]], top_k: int = 5) -> list[str]:
    out: list[str] = []
    for row in results:
        path = str(row.get("source_path", ""))
        if path and path not in out:
            out.append(path)
        if len(out) >= top_k:
            break
    return out


def score_ranking(ranked_sources: list[str], expected_filenames: list[str], top_k: int = 5) -> dict[str, Any]:
    expected_set = set(expected_filenames)
    matched_at: dict[str, int | None] = {}
    for filename in expected_filenames:
        rank = None
        for idx, source in enumerate(ranked_sources[:top_k], start=1):
            if source == filename or source.endswith("/" + filename) or Path(source).name == filename:
                rank = idx
                break
        matched_at[filename] = rank
    hits = sum(1 for r in matched_at.values() if r is not None)
    recall = hits / len(expected_set) if expected_set else 0.0
    first_rank = min((r for r in matched_at.values() if r is not None), default=None)
    reciprocal_rank = (1.0 / first_rank) if first_rank else 0.0
    return {
        "hits": hits,
        "expected_count": len(expected_set),
        "recall_at_5": recall,
        "reciprocal_rank_at_5": reciprocal_rank,
        "retrieval_success_at_5": 1.0 if hits > 0 else 0.0,
        "matched_ranks": matched_at,
    }


def evaluate(
    manifest_path: Path | None = None,
    db_path: Path | None = None,
    output_path: Path | None = None,
    queries: list[dict[str, Any]] | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    from qdrant_client import QdrantClient

    from .index import load_collection_chunks
    from .search import DiscoveryIndex

    manifest_path = Path(manifest_path or MANIFEST_PATH)
    output_path = Path(output_path or EVALUATION_PATH)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    queries = queries or EVALUATION_QUERIES
    db_path = Path(db_path or manifest.get("qdrant_path") or DEFAULT_DB_PATH)

    # Load chunk payloads for the keyword baseline first, then release the DB
    # lock before opening the semantic DiscoveryIndex.
    client = QdrantClient(path=str(db_path))
    try:
        payloads = load_collection_chunks(client, manifest.get("index_name", "sctp_documents_v1"))
    finally:
        try:
            client.close()
        except Exception:
            pass
    baseline = KeywordBaseline(payloads)

    index = DiscoveryIndex(manifest_path=manifest_path, db_path=db_path)
    per_query: list[dict[str, Any]] = []
    semantic_latencies: list[float] = []
    keyword_latencies: list[float] = []
    try:
        for item in queries:
            query = item["query"]
            expected = item["expected"]
            t0 = time.perf_counter()
            results = index.search(query, top_k=top_k)
            sem_ms = (time.perf_counter() - t0) * 1000.0
            semantic_latencies.append(sem_ms)
            semantic_ranked = dedupe_ranked_sources(results, top_k)
            semantic_metrics = score_ranking(semantic_ranked, expected, top_k)

            t0 = time.perf_counter()
            keyword_ranked = baseline.search_documents(query, top_k=top_k)
            kw_ms = (time.perf_counter() - t0) * 1000.0
            keyword_latencies.append(kw_ms)
            keyword_metrics = score_ranking(keyword_ranked, expected, top_k)

            per_query.append(
                {
                    "id": item["id"],
                    "query": query,
                    "expected": expected,
                    "semantic": {
                        "ranked_sources": semantic_ranked,
                        "top_scores": [round(r["score"], 6) for r in results[:top_k]],
                        "latency_ms": round(sem_ms, 3),
                        **semantic_metrics,
                    },
                    "keyword_baseline": {
                        "ranked_sources": keyword_ranked,
                        "latency_ms": round(kw_ms, 3),
                        **keyword_metrics,
                    },
                }
            )
        # Metadata filter smoke check on a real filter.
        filter_results = index.search(
            "schema fields and data types",
            top_k=5,
            category="product_contract",
        )
        filter_check = {
            "filter": {"document_category": "product_contract"},
            "result_count": len(filter_results),
            "all_results_match_filter": all(
                r["document_category"] == "product_contract" for r in filter_results
            )
            and len(filter_results) > 0,
            "source_paths": [r["source_path"] for r in filter_results],
        }
        status = index.status()
    finally:
        index.close()

    def mean_metric(block: str, key: str) -> float:
        return statistics.mean(q[block][key] for q in per_query)

    summary = {
        "created_at_utc": utc_now(),
        "embedding_model": manifest.get("embedding_model", EMBEDDING_MODEL),
        "index_name": manifest.get("index_name"),
        "index_version": manifest.get("index_version"),
        "top_k": top_k,
        "query_count": len(per_query),
        "index_document_count": manifest.get("document_count"),
        "index_chunk_count": manifest.get("chunk_count"),
        "index_categories": manifest.get("categories_chunk_counts"),
        "coverage": {
            "documents_indexed": manifest.get("document_count"),
            "source_manifest_entries": len(manifest.get("sources", [])),
            "chunks_indexed": manifest.get("chunk_count"),
            "coverage_ratio": round(
                len(manifest.get("sources", [])) / max(1, manifest.get("document_count", 1)), 4
            ),
        },
        "semantic": {
            "recall_at_5": round(mean_metric("semantic", "recall_at_5"), 4),
            "mrr_at_5": round(mean_metric("semantic", "reciprocal_rank_at_5"), 4),
            "retrieval_success_at_5": round(mean_metric("semantic", "retrieval_success_at_5"), 4),
            "queries_with_any_hit_at_5": sum(
                1 for q in per_query if q["semantic"]["retrieval_success_at_5"] == 1.0
            ),
            "latency_ms_mean": round(statistics.mean(semantic_latencies), 3),
            "latency_ms_median": round(statistics.median(semantic_latencies), 3),
            "latency_ms_p95": round(
                sorted(semantic_latencies)[max(0, math.ceil(0.95 * len(semantic_latencies)) - 1)], 3
            ),
        },
        "keyword_baseline": {
            "method": "BM25 over the same indexed chunks (k1=1.5, b=0.75), distinct source documents",
            "recall_at_5": round(mean_metric("keyword_baseline", "recall_at_5"), 4),
            "mrr_at_5": round(mean_metric("keyword_baseline", "reciprocal_rank_at_5"), 4),
            "retrieval_success_at_5": round(mean_metric("keyword_baseline", "retrieval_success_at_5"), 4),
            "queries_with_any_hit_at_5": sum(
                1 for q in per_query if q["keyword_baseline"]["retrieval_success_at_5"] == 1.0
            ),
            "latency_ms_mean": round(statistics.mean(keyword_latencies), 3),
            "latency_ms_median": round(statistics.median(keyword_latencies), 3),
        },
        "metadata_filter_check": filter_check,
        "index_status": status,
        "per_query": per_query,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(stable_json(summary), encoding="utf-8", newline="\n")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate X02 semantic retrieval against a keyword baseline")
    parser.add_argument("--manifest", default=str(MANIFEST_PATH))
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH))
    parser.add_argument("--output", default=str(EVALUATION_PATH))
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args(argv)
    report = evaluate(Path(args.manifest), Path(args.db), Path(args.output), top_k=args.top_k)
    print(
        json.dumps(
            {
                "query_count": report["query_count"],
                "documents": report["index_document_count"],
                "chunks": report["index_chunk_count"],
                "semantic": report["semantic"],
                "keyword_baseline": report["keyword_baseline"],
                "metadata_filter_check": report["metadata_filter_check"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
