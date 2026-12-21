"""Build a genuine NYC TLC taxi origin-destination mobility graph.

Source: the accepted Silver table `hdfs:///silver/tlc_trips_clean`
(2,926,120 rows), exported read-only from HDFS without starting any service.
The builder streams bounded Parquet record batches and uses only the genuine
zone identifiers, trip counts, trip distance and fare fields. It never invents
zone names or coordinates, and writes only under `outputs/extensions/graph/`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import networkx as nx
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

GRAPH_PRODUCT_NAME = "zone_mobility_graph_v1"
GRAPH_VERSION = "1.0.0"
TLC_MIN_ZONE = 1
TLC_MAX_ZONE = 265
REQUIRED_COLUMNS = [
    "pickup_location_id",
    "dropoff_location_id",
    "trip_distance",
    "fare_amount",
    "total_amount",
]
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT = PROJECT_ROOT / "outputs" / "extensions" / "graph"


@dataclass
class ScanStats:
    input_rows: int = 0
    excluded_invalid_zone_rows: int = 0
    excluded_null_zone_rows: int = 0
    excluded_self_loop_rows: int = 0
    graph_trip_rows: int = 0
    files_scanned: int = 0
    bytes_scanned: int = 0


@dataclass
class GraphBuildResult:
    output_dir: Path
    node_count: int
    edge_count: int
    represented_trips: int
    community_count: int
    modularity: float
    stats: ScanStats


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def stable_json(payload: Any) -> str:
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def parquet_files(input_dir: Path) -> list[Path]:
    if input_dir.is_file() and input_dir.suffix.lower() == ".parquet":
        return [input_dir]
    files = sorted(input_dir.rglob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No Parquet files found under {input_dir}")
    return files


def export_manifest(files: Iterable[Path], base: Path) -> tuple[int, int, str, list[dict[str, Any]]]:
    entries: list[dict[str, Any]] = []
    total = 0
    digest = hashlib.sha256()
    for path in files:
        raw = path.read_bytes()
        file_hash = hashlib.sha256(raw).hexdigest()
        rel = path.relative_to(base).as_posix() if path.is_relative_to(base) else path.name
        entries.append({"file": rel, "bytes": len(raw), "sha256": file_hash})
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
        total += len(raw)
    return len(entries), total, digest.hexdigest(), entries


def scan_silver_trips(
    input_dir: Path,
    batch_size: int = 100_000,
) -> tuple[pd.DataFrame, GraphBuildResult | None, ScanStats]:
    """Stream accepted TLC Silver rows into aggregated directed edge weights."""
    files = parquet_files(input_dir)
    stats = ScanStats(files_scanned=len(files), bytes_scanned=sum(p.stat().st_size for p in files))
    edge_counts: dict[tuple[int, int], int] = {}
    edge_distance: dict[tuple[int, int], float] = {}
    edge_fare: dict[tuple[int, int], float] = {}
    edge_total: dict[tuple[int, int], float] = {}
    valid_zones: set[int] = set()

    for path in files:
        pf = pq.ParquetFile(path)
        available = set(pf.schema_arrow.names)
        missing = [col for col in REQUIRED_COLUMNS if col not in available]
        if missing:
            raise ValueError(f"{path} missing required Silver columns: {missing}")
        for batch in pf.iter_batches(batch_size=batch_size, columns=REQUIRED_COLUMNS):
            stats.input_rows += batch.num_rows
            df = batch.to_pandas()
            pu = pd.to_numeric(df["pickup_location_id"], errors="coerce")
            do = pd.to_numeric(df["dropoff_location_id"], errors="coerce")
            null_mask = pu.isna() | do.isna()
            stats.excluded_null_zone_rows += int(null_mask.sum())
            pu_valid = pu.where(~null_mask)
            do_valid = do.where(~null_mask)
            in_range = (
                pu_valid.ge(TLC_MIN_ZONE)
                & pu_valid.le(TLC_MAX_ZONE)
                & do_valid.ge(TLC_MIN_ZONE)
                & do_valid.le(TLC_MAX_ZONE)
            )
            invalid_mask = (~null_mask) & (~in_range)
            stats.excluded_invalid_zone_rows += int(invalid_mask.sum())
            keep = (~null_mask) & in_range
            if not keep.any():
                continue
            sub = df.loc[keep].copy()
            sub["pickup_location_id"] = pu.loc[keep].astype("int64")
            sub["dropoff_location_id"] = do.loc[keep].astype("int64")
            valid_zones.update(sub["pickup_location_id"].unique().tolist())
            valid_zones.update(sub["dropoff_location_id"].unique().tolist())
            self_mask = sub["pickup_location_id"] == sub["dropoff_location_id"]
            stats.excluded_self_loop_rows += int(self_mask.sum())
            movements = sub.loc[~self_mask]
            if movements.empty:
                continue
            stats.graph_trip_rows += int(len(movements))
            grouped = (
                movements.groupby(["pickup_location_id", "dropoff_location_id"], sort=False)
                .agg(
                    trip_count=("pickup_location_id", "size"),
                    distance_sum=("trip_distance", "sum"),
                    fare_sum=("fare_amount", "sum"),
                    total_sum=("total_amount", "sum"),
                )
                .reset_index()
            )
            for row in grouped.itertuples(index=False):
                key = (int(row.pickup_location_id), int(row.dropoff_location_id))
                edge_counts[key] = edge_counts.get(key, 0) + int(row.trip_count)
                edge_distance[key] = edge_distance.get(key, 0.0) + float(row.distance_sum or 0.0)
                edge_fare[key] = edge_fare.get(key, 0.0) + float(row.fare_sum or 0.0)
                edge_total[key] = edge_total.get(key, 0.0) + float(row.total_sum or 0.0)

    rows = []
    for (src, dst), count in sorted(edge_counts.items()):
        rows.append(
            {
                "source_zone_id": src,
                "target_zone_id": dst,
                "trip_count": count,
                "avg_trip_distance_miles": edge_distance[(src, dst)] / count,
                "avg_fare_amount_usd": edge_fare[(src, dst)] / count,
                "avg_total_amount_usd": edge_total[(src, dst)] / count,
            }
        )
    edges = pd.DataFrame(rows)
    result = GraphBuildResult(
        output_dir=DEFAULT_OUTPUT,
        node_count=len(valid_zones),
        edge_count=len(edges),
        represented_trips=int(edges["trip_count"].sum()) if not edges.empty else 0,
        community_count=0,
        modularity=0.0,
        stats=stats,
    )
    valid_zones_frame = pd.DataFrame({"zone_id": sorted(valid_zones)})
    setattr(result, "valid_zones", valid_zones_frame)
    return edges, result, stats


def build_mobility_graph(
    input_dir: Path,
    output_dir: Path | None = None,
    batch_size: int = 100_000,
) -> GraphBuildResult:
    output_dir = Path(output_dir or DEFAULT_OUTPUT)
    input_dir = Path(input_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    edges, partial, stats = scan_silver_trips(input_dir, batch_size=batch_size)
    zones_df = getattr(partial, "valid_zones")
    if edges.empty or zones_df.empty:
        raise ValueError("No valid TLC zone movements were found")

    all_zones = sorted(int(z) for z in zones_df["zone_id"].tolist())
    G = nx.DiGraph(name=GRAPH_PRODUCT_NAME)
    for zone in all_zones:
        G.add_node(int(zone), zone_id=int(zone))
    for row in edges.itertuples(index=False):
        weight = int(row.trip_count)
        G.add_edge(
            int(row.source_zone_id),
            int(row.target_zone_id),
            weight=weight,
            distance=1.0 / math.log1p(weight),
            avg_trip_distance_miles=float(row.avg_trip_distance_miles),
            avg_fare_amount_usd=float(row.avg_fare_amount_usd),
            avg_total_amount_usd=float(row.avg_total_amount_usd),
        )

    pagerank = nx.pagerank(G, alpha=0.85, weight="weight", max_iter=500, tol=1e-10)
    betweenness = nx.betweenness_centrality(G, weight="distance", normalized=True)

    # Community detection uses an explicitly constructed undirected projection:
    # combined weight = sum of trips in both directions for each unordered pair.
    undirected = nx.Graph()
    undirected.add_nodes_from(all_zones)
    combined: dict[tuple[int, int], int] = {}
    for row in edges.itertuples(index=False):
        a, b = sorted((int(row.source_zone_id), int(row.target_zone_id)))
        combined[(a, b)] = combined.get((a, b), 0) + int(row.trip_count)
    for (a, b), weight in sorted(combined.items()):
        undirected.add_edge(a, b, weight=weight)
    communities = nx.community.louvain_communities(undirected, weight="weight", seed=42, resolution=1.0)
    communities_sorted = sorted(
        (sorted(int(n) for n in c) for c in communities),
        key=lambda c: (-len(c), c[0]),
    )
    community_of: dict[int, int] = {}
    for idx, members in enumerate(communities_sorted):
        for node in members:
            community_of[node] = idx
    modularity = float(nx.community.modularity(undirected, communities_sorted, weight="weight"))

    metrics_rows = []
    for zone in all_zones:
        weighted_in = int(G.in_degree(zone, weight="weight"))
        weighted_out = int(G.out_degree(zone, weight="weight"))
        metrics_rows.append(
            {
                "zone_id": int(zone),
                "in_degree": int(G.in_degree(zone)),
                "out_degree": int(G.out_degree(zone)),
                "weighted_in_degree": weighted_in,
                "weighted_out_degree": weighted_out,
                "weighted_degree": weighted_in + weighted_out,
                "pagerank": float(pagerank[zone]),
                "betweenness": float(betweenness[zone]),
                "community_id": int(community_of[zone]),
            }
        )
    metrics = pd.DataFrame(metrics_rows)
    metrics["weighted_degree_rank"] = metrics["weighted_degree"].rank(method="min", ascending=False).astype(int)
    metrics["pagerank_rank"] = metrics["pagerank"].rank(method="min", ascending=False).astype(int)
    metrics["betweenness_rank"] = metrics["betweenness"].rank(method="min", ascending=False).astype(int)
    metrics = metrics.sort_values("zone_id").reset_index(drop=True)

    nodes = pd.DataFrame(
        {
            "zone_id": metrics["zone_id"].astype("int64"),
            "observed_as_pickup": metrics["out_degree"].gt(0).astype("bool"),
            "observed_as_dropoff": metrics["in_degree"].gt(0).astype("bool"),
            "total_incident_trips": metrics["weighted_degree"].astype("int64"),
        }
    )

    total_represented = int(edges["trip_count"].sum())
    checks = {
        "node_count_matches_valid_zones": len(nodes) == len(all_zones),
        "edge_count_matches_unique_pairs": len(edges) == len(G.edges),
        "edge_weights_sum_to_represented_trips": total_represented == int(stats.graph_trip_rows),
        "unique_directed_edges": not edges.duplicated(["source_zone_id", "target_zone_id"]).any(),
        "no_invalid_zone_ids": bool(
            nodes["zone_id"].between(TLC_MIN_ZONE, TLC_MAX_ZONE).all()
            and edges["source_zone_id"].between(TLC_MIN_ZONE, TLC_MAX_ZONE).all()
            and edges["target_zone_id"].between(TLC_MIN_ZONE, TLC_MAX_ZONE).all()
        ),
        "all_centrality_values_finite_nonnegative": bool(
            metrics[["pagerank", "betweenness"]].apply(pd.to_numeric).ge(0).all().all()
            and metrics[["pagerank", "betweenness"]].apply(lambda s: s.map(math.isfinite)).all().all()
        ),
        "all_nodes_have_community": bool(metrics["community_id"].notna().all()),
        "page_rank_sums_to_one": abs(float(metrics["pagerank"].sum()) - 1.0) < 1e-6,
    }
    if not all(checks.values()):
        failed = [name for name, ok in checks.items() if not ok]
        raise AssertionError(f"Graph validation failed: {failed}")

    files = parquet_files(input_dir)
    file_count, bytes_total, export_hash, export_entries = export_manifest(files, input_dir)
    created_at = utc_now()
    top_origins = (
        metrics.sort_values(["weighted_out_degree", "zone_id"], ascending=[False, True])
        .head(15)[["zone_id", "weighted_out_degree", "out_degree", "pagerank", "community_id"]]
        .to_dict(orient="records")
    )
    top_destinations = (
        metrics.sort_values(["weighted_in_degree", "zone_id"], ascending=[False, True])
        .head(15)[["zone_id", "weighted_in_degree", "in_degree", "pagerank", "community_id"]]
        .to_dict(orient="records")
    )
    top_edges = (
        edges.sort_values(["trip_count", "source_zone_id", "target_zone_id"], ascending=[False, True, True])
        .head(20)
        .to_dict(orient="records")
    )
    community_summary = (
        metrics.groupby("community_id")
        .agg(zone_count=("zone_id", "size"), total_weighted_degree=("weighted_degree", "sum"))
        .reset_index()
        .sort_values("community_id")
        .to_dict(orient="records")
    )

    # Deterministic, documented outputs. Parquet schema is explicit for reproducibility.
    nodes_out = nodes.astype(
        {
            "zone_id": "int64",
            "observed_as_pickup": "bool",
            "observed_as_dropoff": "bool",
            "total_incident_trips": "int64",
        }
    )
    edges_out = edges.astype(
        {
            "source_zone_id": "int64",
            "target_zone_id": "int64",
            "trip_count": "int64",
            "avg_trip_distance_miles": "float64",
            "avg_fare_amount_usd": "float64",
            "avg_total_amount_usd": "float64",
        }
    )
    metrics_out = metrics.astype(
        {
            "zone_id": "int64",
            "in_degree": "int64",
            "out_degree": "int64",
            "weighted_in_degree": "int64",
            "weighted_out_degree": "int64",
            "weighted_degree": "int64",
            "pagerank": "float64",
            "betweenness": "float64",
            "community_id": "int64",
            "weighted_degree_rank": "int64",
            "pagerank_rank": "int64",
            "betweenness_rank": "int64",
        }
    )
    pq.write_table(pa.Table.from_pandas(nodes_out, preserve_index=False), output_dir / "nodes.parquet")
    pq.write_table(pa.Table.from_pandas(edges_out, preserve_index=False), output_dir / "edges.parquet")
    pq.write_table(pa.Table.from_pandas(metrics_out, preserve_index=False), output_dir / "node_metrics.parquet")

    for row in metrics.itertuples(index=False):
        node = G.nodes[int(row.zone_id)]
        node.update(
            {
                "in_degree": int(row.in_degree),
                "out_degree": int(row.out_degree),
                "weighted_in_degree": int(row.weighted_in_degree),
                "weighted_out_degree": int(row.weighted_out_degree),
                "weighted_degree": int(row.weighted_degree),
                "pagerank": float(row.pagerank),
                "betweenness": float(row.betweenness),
                "community_id": int(row.community_id),
            }
        )
    nx.write_graphml(G, output_dir / "mobility_graph.graphml")

    metadata = {
        "product_name": GRAPH_PRODUCT_NAME,
        "version": GRAPH_VERSION,
        "created_at_utc": created_at,
        "kind": "additional_optional_graph_product",
        "official_t07_product": False,
        "source": {
            "dataset": "nyc_tlc_trips / accepted Silver tlc_trips_clean",
            "hdfs_path": "hdfs://namenode:9000/silver/tlc_trips_clean",
            "input_export_files": file_count,
            "input_export_bytes": bytes_total,
            "input_export_content_sha256": export_hash,
            "input_rows_scanned": stats.input_rows,
            "files": export_entries,
        },
        "preprocessing": {
            "columns_read": REQUIRED_COLUMNS,
            "batch_size": batch_size,
            "valid_zone_rule": "TLC location IDs within [1, 265]; nulls/out-of-range excluded",
            "excluded_null_zone_rows": stats.excluded_null_zone_rows,
            "excluded_invalid_zone_rows": stats.excluded_invalid_zone_rows,
            "excluded_self_loop_rows": stats.excluded_self_loop_rows,
            "represented_graph_trip_rows": stats.graph_trip_rows,
            "self_loop_policy": "Self-zone trips are excluded from movement edges and reported separately.",
        },
        "graph": {
            "directed": True,
            "weighted": True,
            "nodes": "genuine TLC zone IDs observed in accepted trips (no invented names/coordinates)",
            "edge": "source_zone_id -> target_zone_id where source != target",
            "edge_weight": "trip_count (number of observed accepted yellow-taxi trips)",
            "edge_attributes": ["avg_trip_distance_miles", "avg_fare_amount_usd", "avg_total_amount_usd"],
            "node_count": len(nodes_out),
            "edge_count": len(edges_out),
            "represented_trips": total_represented,
        },
        "algorithms": {
            "degree": "directed in/out degree and trip-weighted degree",
            "pagerank": {"library": "networkx.pagerank", "alpha": 0.85, "weight": "weight", "max_iter": 500, "tol": 1e-10},
            "betweenness": {
                "library": "networkx.betweenness_centrality",
                "normalized": True,
                "weight": "distance",
                "distance_transform": "1 / log1p(trip_count) so higher trip counts are shorter distances, never larger distances",
            },
            "community": {
                "library": "networkx.community.louvain_communities",
                "projection": "undirected projection with combined trip weight summed across both directions",
                "seed": 42,
                "resolution": 1.0,
                "community_count": len(communities_sorted),
                "modularity": modularity,
            },
        },
        "schema": {
            "nodes.parquet": list(nodes_out.columns),
            "edges.parquet": list(edges_out.columns),
            "node_metrics.parquet": list(metrics_out.columns),
        },
        "limitations": [
            "TLC taxi origin-destination mobility is not a verified physical road network.",
            "No official zone lookup or geometry was available locally; genuine zone IDs are retained without invented names or coordinates.",
            "Edge counts are unweighted by passenger count or trip duration; averages describe observed accepted trips only.",
            "Betweenness uses the explicit inverse-log trip-count distance transform and is an analytical weighting, not travel time.",
            "Community detection is an undirected weighted projection and is descriptive, not a ground-truth partition.",
            "TLC records cover January 2024 yellow taxis only and are supplied by technology providers without accuracy warranty.",
        ],
        "reproduction": {
            "command": "powershell -NoProfile -ExecutionPolicy Bypass -File scripts\\101_build_mobility_graph.ps1",
            "python_entry": "python -m src.extensions.graph.builder --input <exported Silver dir> --output outputs/extensions/graph",
        },
    }
    summary = {
        "product_name": GRAPH_PRODUCT_NAME,
        "version": GRAPH_VERSION,
        "created_at_utc": created_at,
        "node_count": int(len(nodes_out)),
        "edge_count": int(len(edges_out)),
        "unique_directed_edges": int(len(edges_out)),
        "represented_trips": total_represented,
        "input_rows_scanned": int(stats.input_rows),
        "excluded_null_zone_rows": int(stats.excluded_null_zone_rows),
        "excluded_invalid_zone_rows": int(stats.excluded_invalid_zone_rows),
        "excluded_self_loop_rows": int(stats.excluded_self_loop_rows),
        "lineage": "nyc_tlc_trips -> Silver tlc_trips_clean -> zone_mobility_graph_v1",
        "community_count": len(communities_sorted),
        "modularity": modularity,
        "pagerank_sum": float(metrics["pagerank"].sum()),
        "max_betweenness": float(metrics["betweenness"].max()),
        "top_origins": top_origins,
        "top_destinations": top_destinations,
        "top_edges": top_edges,
        "communities": community_summary,
        "checks": checks,
        "all_checks_passed": all(checks.values()),
        "limitations": metadata["limitations"],
    }
    (output_dir / "graph_metadata.json").write_text(stable_json(metadata), encoding="utf-8", newline="\n")
    (output_dir / "graph_summary.json").write_text(stable_json(summary), encoding="utf-8", newline="\n")

    return GraphBuildResult(
        output_dir=output_dir,
        node_count=int(len(nodes_out)),
        edge_count=int(len(edges_out)),
        represented_trips=total_represented,
        community_count=len(communities_sorted),
        modularity=modularity,
        stats=stats,
    )


def verify_graph_outputs(output_dir: Path | None = None) -> dict[str, Any]:
    output_dir = Path(output_dir or DEFAULT_OUTPUT)
    summary = json.loads((output_dir / "graph_summary.json").read_text(encoding="utf-8"))
    metadata = json.loads((output_dir / "graph_metadata.json").read_text(encoding="utf-8"))
    nodes = pq.read_table(output_dir / "nodes.parquet").to_pandas()
    edges = pq.read_table(output_dir / "edges.parquet").to_pandas()
    metrics = pq.read_table(output_dir / "node_metrics.parquet").to_pandas()
    checks = {
        "node_row_count_matches_summary": len(nodes) == summary["node_count"],
        "edge_row_count_matches_summary": len(edges) == summary["edge_count"],
        "metrics_row_count_matches_nodes": len(metrics) == len(nodes),
        "unique_directed_edges": not edges.duplicated(["source_zone_id", "target_zone_id"]).any(),
        "weight_sum_matches_represented_trips": int(edges["trip_count"].sum()) == summary["represented_trips"],
        "zone_ids_valid": bool(
            nodes["zone_id"].between(TLC_MIN_ZONE, TLC_MAX_ZONE).all()
            and edges["source_zone_id"].between(TLC_MIN_ZONE, TLC_MAX_ZONE).all()
            and edges["target_zone_id"].between(TLC_MIN_ZONE, TLC_MAX_ZONE).all()
            and metrics["zone_id"].between(TLC_MIN_ZONE, TLC_MAX_ZONE).all()
        ),
        "centrality_valid": bool(
            metrics["pagerank"].ge(0).all()
            and metrics["betweenness"].ge(0).all()
            and abs(float(metrics["pagerank"].sum()) - 1.0) < 1e-6
        ),
        "community_membership_complete": bool(metrics["community_id"].notna().all()),
        "graphml_present": (output_dir / "mobility_graph.graphml").is_file(),
        "metadata_matches_summary": metadata["graph"]["node_count"] == summary["node_count"]
        and metadata["graph"]["edge_count"] == summary["edge_count"],
    }
    return {"passed": all(checks.values()), "checks": checks, "summary": summary}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the X01 NYC TLC zone mobility graph")
    parser.add_argument("--input", required=True, help="Directory of exported Silver tlc_trips_clean Parquet files")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="Output directory")
    parser.add_argument("--batch-size", type=int, default=100_000)
    args = parser.parse_args(argv)
    result = build_mobility_graph(Path(args.input), Path(args.output), batch_size=args.batch_size)
    print(
        json.dumps(
            {
                "product": GRAPH_PRODUCT_NAME,
                "output_dir": str(result.output_dir),
                "node_count": result.node_count,
                "edge_count": result.edge_count,
                "represented_trips": result.represented_trips,
                "community_count": result.community_count,
                "modularity": result.modularity,
                "input_rows": result.stats.input_rows,
                "excluded_invalid_zone_rows": result.stats.excluded_invalid_zone_rows,
                "excluded_self_loop_rows": result.stats.excluded_self_loop_rows,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
