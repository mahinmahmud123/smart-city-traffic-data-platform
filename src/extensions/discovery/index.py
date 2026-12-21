"""Build a persistent local Qdrant semantic index over SCTP docs and metadata.

No remote embedding API or Qdrant Docker server is used. FastEmbed runs the
small CPU ONNX model BAAI/bge-small-en-v1.5 locally; Qdrant runs in local
persistent mode under `data/extensions/discovery/qdrant_local` (outside the
official data products and ignored by Git).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .config import (
    CHUNK_OVERLAP_CHARS,
    COLLECTION_NAME,
    DB_LOCK_PATH,
    DEFAULT_DB_PATH,
    DEFAULT_MODEL_CACHE,
    EMBEDDING_DIM,
    EMBEDDING_MODEL,
    INDEX_VERSION,
    MANIFEST_PATH,
    PROJECT_ROOT,
    stable_json,
    utc_now,
)

POINT_NAMESPACE = uuid.UUID("b3a2c1d0-4e5f-4a6b-8c7d-9e0f1a2b3c4d")

CATEGORY_BY_NAME: list[tuple[str, str]] = [
    ("product_catalog", "product_catalogue"),
    ("product_catalog.json", "product_catalogue"),
    ("schema.json", "product_contract"),
    ("DATA_PRODUCTS.md", "dataset_description"),
    ("DATA_PRODUCT_CATALOGUE.md", "dataset_description"),
    ("DATA_CONTRACTS.md", "data_dictionary"),
    ("DATA_QUALITY_REPORT.md", "data_quality"),
    ("quality_report.json", "data_quality"),
    ("lineage.json", "lineage"),
    ("DATA_TRANSFORMATION_REPORT.md", "lineage"),
    ("source_inventory.json", "source_inventory"),
    ("source_counts.json", "source_inventory"),
    ("PERFORMANCE_REPORT.md", "performance"),
    ("benchmark_report.json", "performance"),
    ("performance_runs.csv", "performance"),
    ("SPARK_BATCH_PROCESSING.md", "sql_analysis"),
    ("spark_batch_summary.json", "architecture"),
    ("spark_master_status.json", "architecture"),
    ("sql/q", "sql_analysis"),
    ("STREAMING_", "streaming"),
    ("streaming_evidence.json", "streaming"),
    ("replay_summary.json", "streaming"),
    ("ARCHITECTURE.md", "architecture"),
    ("DEPLOYMENT_GUIDE.md", "deployment"),
    ("DASHBOARD_GUIDE.md", "dashboard"),
    ("VISUALISATION_SOURCE_TRACE.md", "dashboard"),
    ("REST_API_REFERENCE.md", "api"),
    ("GRAPH_ANALYTICS_REPORT.md", "graph"),
    ("graph_metadata.json", "graph"),
    ("graph_summary.json", "graph"),
    ("SEMANTIC_DISCOVERY_REPORT.md", "discovery"),
    ("EXTENSION", "extensions"),
    ("PROJECT_", "project_governance"),
    ("TASK_TRACEABILITY.md", "project_governance"),
    ("EVIDENCE_INDEX.md", "evidence"),
    ("SUBMISSION_CHECKLIST.md", "project_governance"),
    ("README.md", "dataset_description"),
]

PRODUCT_HINTS: list[tuple[str, str]] = [
    ("traffic_hourly_v1", "traffic_hourly_v1"),
    ("traffic_features_v1", "traffic_features_v1"),
    ("road_image_manifest_v1", "road_image_manifest_v1"),
    ("traffic_window_metrics_v1", "traffic_window_metrics_v1"),
    ("tlc_daily_zone_v1", "tlc_daily_zone_v1"),
    ("zone_mobility_graph_v1", "zone_mobility_graph_v1"),
]


@dataclass
class Chunk:
    doc_id: str
    text: str
    source_filename: str
    source_path: str
    document_category: str
    product_name: str
    schema_fields: list[str]
    version: str
    source_sha256: str
    chunk_index: int
    chunk_count: int


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_json_lenient(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _classify(rel_path: str, filename: str) -> str:
    lower = rel_path.replace("\\", "/").lower()
    for pattern, category in CATEGORY_BY_NAME:
        if pattern.lower() in lower or pattern.lower() in filename.lower():
            return category
    return "documentation"


def _product_name_for(rel_path: str, filename: str) -> str:
    lower = rel_path.replace("\\", "/").lower()
    for hint, product in PRODUCT_HINTS:
        if hint in lower:
            return product
    return ""


def _schema_fields_for(path: Path, rel_path: str) -> list[str]:
    lower = rel_path.replace("\\", "/").lower()
    payload = None
    if path.suffix.lower() == ".json":
        payload = _read_json_lenient(path)
        if isinstance(payload, dict):
            if isinstance(payload.get("fields"), list):
                return [
                    str(f.get("name") if isinstance(f, dict) else f)
                    for f in payload["fields"]
                    if (f.get("name") if isinstance(f, dict) else f)
                ]
            if isinstance(payload.get("schema"), list):
                return [
                    str(f.get("name") if isinstance(f, dict) else f)
                    for f in payload["schema"]
                    if (f.get("name") if isinstance(f, dict) else f)
                ]
            if "properties" in payload and isinstance(payload["properties"], dict):
                return list(payload["properties"].keys())
    if path.suffix.lower() == ".parquet":
        try:
            import pyarrow.parquet as pq

            return list(pq.ParquetFile(path).schema_arrow.names)
        except Exception:
            return []
    if path.suffix.lower() == ".csv":
        try:
            header = path.read_text(encoding="utf-8", errors="replace").splitlines()[0]
            return [c.strip() for c in header.split(",")]
        except Exception:
            return []
    if lower.endswith(("nodes.parquet", "edges.parquet", "node_metrics.parquet")):
        return []
    return []


def _json_to_text(payload: Any) -> str:
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, max_chars: int = 1300, overlap_chars: int = 180) -> list[str]:
    """Split normalized text on paragraph/sentence boundaries with bounded chunks."""
    text = _normalize_text(text)
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if len(para) > max_chars:
            # split oversized paragraphs by sentences/lines
            pieces = re.split(r"(?<=[.!?])\s+|\n", para)
        else:
            pieces = [para]
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            while len(piece) > max_chars:
                if current:
                    chunks.append(current)
                    current = ""
                chunks.append(piece[:max_chars])
                piece = piece[max_chars - overlap_chars :]
            candidate = f"{current}\n\n{piece}".strip() if current else piece
            if len(candidate) > max_chars and current:
                chunks.append(current)
                tail = current[-overlap_chars:] if overlap_chars else ""
                current = f"{tail}\n\n{piece}".strip() if tail else piece
            else:
                current = candidate
    if current:
        chunks.append(current)
    # dedupe exact adjacent duplicates and cap empty
    out: list[str] = []
    for chunk in chunks:
        chunk = chunk.strip()
        if chunk and (not out or out[-1] != chunk):
            out.append(chunk)
    return out


def discover_source_files(project_root: Path = PROJECT_ROOT) -> list[Path]:
    """Return the deterministic list of SCTP documentation/metadata files to index."""
    files: list[Path] = []
    docs_dir = project_root / "docs"
    if docs_dir.is_dir():
        files.extend(sorted(docs_dir.glob("*.md")))
    if (project_root / "README.md").is_file():
        files.append(project_root / "README.md")
    contracts = project_root / "contracts"
    if contracts.is_dir():
        files.extend(sorted(contracts.glob("*.json")))
    for rel in [
        "outputs/products/product_catalog.json",
        "outputs/products/contract_validation.json",
        "outputs/reports/lineage.json",
        "outputs/reports/quality_report.json",
        "outputs/reports/source_counts.json",
        "outputs/reports/source_inventory.json",
        "outputs/reports/spark_batch_summary.json",
        "outputs/benchmarks/benchmark_report.json",
        "outputs/benchmarks/performance_runs.csv",
        "outputs/streaming/streaming_evidence.json",
        "outputs/streaming/replay_summary.json",
        "outputs/extensions/graph/graph_metadata.json",
        "outputs/extensions/graph/graph_summary.json",
    ]:
        path = project_root / rel
        if path.is_file():
            files.append(path)
    sql_dir = project_root / "outputs" / "reports" / "sql"
    if sql_dir.is_dir():
        files.extend(sorted(sql_dir.glob("*.csv")))
    # de-duplicate by resolved path while preserving order
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in files:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def extract_chunks(project_root: Path = PROJECT_ROOT, max_chars: int = 1300, overlap: int = 180) -> tuple[list[Chunk], list[dict[str, Any]]]:
    files = discover_source_files(project_root)
    chunks: list[Chunk] = []
    source_records: list[dict[str, Any]] = []
    for path in files:
        rel = path.relative_to(project_root).as_posix()
        filename = path.name
        raw = path.read_bytes()
        source_hash = hashlib.sha256(raw).hexdigest()
        if path.suffix.lower() in {".json", ".csv"}:
            text = raw.decode("utf-8", errors="replace")
            # compact JSON whitespace lightly for embedding while keeping values
            payload = _read_json_lenient(path) if path.suffix.lower() == ".json" else None
            if payload is not None and filename != "product_catalog.json":
                text = _json_to_text(payload)
        else:
            text = raw.decode("utf-8", errors="replace")
        text = _normalize_text(text)
        pieces = chunk_text(text, max_chars=max_chars, overlap_chars=overlap)
        if not pieces:
            continue
        category = _classify(rel, filename)
        product = _product_name_for(rel, filename)
        fields = _schema_fields_for(path, rel)
        version = INDEX_VERSION
        if path.suffix.lower() == ".json":
            payload = _read_json_lenient(path)
            if isinstance(payload, dict):
                for key in ("version", "schema_version", "product_version"):
                    if key in payload and isinstance(payload[key], (str, int, float)):
                        version = str(payload[key])
                        break
        source_id = _sha256_text(rel)[:16]
        chunk_count = len(pieces)
        for idx, piece in enumerate(pieces):
            doc_id = f"{source_id}-{idx:04d}-{_sha256_text(piece)[:12]}"
            # include the source filename in the embedded text for provenance-aware retrieval
            indexed_text = f"Source: {rel}\nCategory: {category}\nProduct: {product or 'platform'}\n\n{piece}"
            chunks.append(
                Chunk(
                    doc_id=doc_id,
                    text=indexed_text,
                    source_filename=filename,
                    source_path=rel,
                    document_category=category,
                    product_name=product,
                    schema_fields=fields,
                    version=version,
                    source_sha256=source_hash,
                    chunk_index=idx,
                    chunk_count=chunk_count,
                )
            )
        source_records.append(
            {
                "source_path": rel,
                "source_filename": filename,
                "document_category": category,
                "product_name": product,
                "sha256": source_hash,
                "bytes": len(raw),
                "chunks": chunk_count,
                "schema_fields": fields,
            }
        )
    # avoid exact duplicate chunk text from different files? Keep both sources; they are
    # distinct project files and traceability requires both paths.
    return chunks, source_records


def point_uuid(doc_id: str) -> str:
    return str(uuid.uuid5(POINT_NAMESPACE, doc_id))


def get_embedder(cache_dir: Path | None = None, threads: int = 1):
    from fastembed import TextEmbedding

    cache = Path(cache_dir or DEFAULT_MODEL_CACHE)
    cache.mkdir(parents=True, exist_ok=True)
    local_dir = cache / "bge-small-en-v1.5"
    local_model = local_dir / "model_optimized.onnx"
    kwargs = {"specific_model_path": str(local_dir)} if local_model.is_file() else {}
    return TextEmbedding(
        model_name=EMBEDDING_MODEL,
        cache_dir=str(cache),
        threads=threads,
        **kwargs,
    )


def _collection_vector_size(client, collection: str) -> int | None:
    try:
        info = client.get_collection(collection)
        vectors = info.config.params.vectors
        if hasattr(vectors, "size"):
            return int(vectors.size)
        if isinstance(vectors, dict) and vectors:
            first = next(iter(vectors.values()))
            return int(getattr(first, "size", 0))
    except Exception:
        return None
    return None


def build_index(
    project_root: Path = PROJECT_ROOT,
    db_path: Path | None = None,
    manifest_path: Path | None = None,
    model_cache: Path | None = None,
    embedder=None,
    batch_size: int = 16,
) -> dict[str, Any]:
    """Build the persistent semantic index and manifest; safe to rerun."""
    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, Filter, PointStruct, VectorParams

    project_root = Path(project_root)
    db_path = Path(db_path or DEFAULT_DB_PATH)
    manifest_path = Path(manifest_path or MANIFEST_PATH)
    db_path.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    created_at = utc_now()
    chunks, sources = extract_chunks(project_root)
    if not chunks:
        raise RuntimeError("No source documents found for discovery indexing")

    own_embedder = embedder is None
    if own_embedder:
        embedder = get_embedder(cache_dir=model_cache, threads=1)

    # Local persistent Qdrant acquires an exclusive owner lock for the DB path.
    client = QdrantClient(path=str(db_path))
    owner_record = {
        "pid": os.getpid(),
        "purpose": "index_builder",
        "started_at_utc": created_at,
        "db_path": db_path.as_posix(),
    }
    try:
        collections = {c.name for c in client.get_collections().collections}
        # Embedding vector reuse for unchanged stable chunk IDs. Vectors are
        # reused from the local gitignored cache and, before the collection is
        # replaced, from the existing local collection itself. This makes a
        # rebuild after editing a few documents embed only the changed/new
        # chunks while unchanged documents keep identical doc_ids and vectors.
        reused_vectors: dict[str, list[float]] = {}
        cache_path = db_path.parent / "embedding_cache.json"
        if cache_path.is_file():
            try:
                cache_payload = json.loads(cache_path.read_text(encoding="utf-8"))
                if (
                    cache_payload.get("embedding_model") == EMBEDDING_MODEL
                    and cache_payload.get("embedding_model_dimension") == EMBEDDING_DIM
                    and isinstance(cache_payload.get("vectors"), dict)
                ):
                    for key, vec in cache_payload["vectors"].items():
                        if isinstance(vec, list) and len(vec) == EMBEDDING_DIM:
                            reused_vectors[str(key)] = [float(x) for x in vec]
            except (OSError, ValueError, TypeError):
                reused_vectors = {}
        if COLLECTION_NAME in collections:
            try:
                existing_size = _collection_vector_size(client, COLLECTION_NAME)
                if existing_size is not None and existing_size != EMBEDDING_DIM:
                    raise RuntimeError(
                        f"Existing collection {COLLECTION_NAME} has vector size {existing_size}, "
                        f"expected {EMBEDDING_DIM}. Remove the local qdrant_local directory and rebuild."
                    )
                offset = None
                while True:
                    old_points, offset = client.scroll(
                        collection_name=COLLECTION_NAME,
                        limit=256,
                        offset=offset,
                        with_payload=True,
                        with_vectors=True,
                    )
                    for old_point in old_points:
                        old_payload = old_point.payload or {}
                        old_doc_id = old_payload.get("doc_id")
                        old_vector = old_point.vector
                        if isinstance(old_vector, dict):
                            continue
                        try:
                            old_vector_list = [float(x) for x in old_vector]
                        except TypeError:
                            continue
                        if (
                            isinstance(old_doc_id, str)
                            and len(old_vector_list) == EMBEDDING_DIM
                            and old_payload.get("embedding_model") == EMBEDDING_MODEL
                        ):
                            reused_vectors[old_doc_id] = old_vector_list
                    if offset is None:
                        break
            except RuntimeError:
                raise
            except Exception:
                pass
            # Clear the existing collection in place. qdrant-client 1.20.1 local
            # mode can keep stale segments when a collection is deleted and
            # recreated with the same name, leaving outdated points behind;
            # an explicit delete of all points guarantees the point count
            # equals the current chunk list.
            client.delete(
                collection_name=COLLECTION_NAME,
                points_selector=Filter(must=[]),
                wait=True,
            )
            remaining = client.count(collection_name=COLLECTION_NAME, exact=True).count
            if remaining != 0:
                raise RuntimeError(
                    f"Failed to clear collection {COLLECTION_NAME}: {remaining} points remain"
                )
        else:
            client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
            )

        vectors_by_id: dict[str, list[float]] = {}
        missing_chunks: list[Chunk] = []
        for chunk in chunks:
            cached = reused_vectors.get(chunk.doc_id)
            if cached is not None:
                vectors_by_id[chunk.doc_id] = cached
            else:
                missing_chunks.append(chunk)
        texts = [c.text for c in missing_chunks]
        new_vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            for vec in embedder.embed(batch, batch_size=batch_size):
                new_vectors.append([float(x) for x in vec])
        if len(new_vectors) != len(missing_chunks):
            raise RuntimeError(f"Embedding count mismatch: {len(new_vectors)} != {len(missing_chunks)}")
        for chunk, vec in zip(missing_chunks, new_vectors):
            vectors_by_id[chunk.doc_id] = vec

        points: list[PointStruct] = []
        for chunk in chunks:
            vec = vectors_by_id[chunk.doc_id]
            payload = {
                "doc_id": chunk.doc_id,
                "text": chunk.text,
                "source_filename": chunk.source_filename,
                "source_path": chunk.source_path,
                "document_category": chunk.document_category,
                "product_name": chunk.product_name or "platform",
                "schema_fields": chunk.schema_fields,
                "version": chunk.version,
                "source_sha256": chunk.source_sha256,
                "chunk_index": chunk.chunk_index,
                "chunk_count": chunk.chunk_count,
                "embedding_model": EMBEDDING_MODEL,
                "created_at_utc": created_at,
            }
            points.append(PointStruct(id=point_uuid(chunk.doc_id), vector=vec, payload=payload))
        for start in range(0, len(points), 64):
            client.upsert(collection_name=COLLECTION_NAME, points=points[start : start + 64], wait=True)
        count = client.count(collection_name=COLLECTION_NAME, exact=True).count
        if int(count) != len(points):
            raise RuntimeError(
                f"Collection {COLLECTION_NAME} contains {count} points after rebuild, expected {len(points)}"
            )
        cache_path.write_text(
            stable_json(
                {
                    "embedding_model": EMBEDDING_MODEL,
                    "embedding_model_dimension": EMBEDDING_DIM,
                    "vectors": vectors_by_id,
                }
            ),
            encoding="utf-8",
            newline="\n",
        )
        categories: dict[str, int] = {}
        products: dict[str, int] = {}
        for chunk in chunks:
            categories[chunk.document_category] = categories.get(chunk.document_category, 0) + 1
            key = chunk.product_name or "platform"
            products[key] = products.get(key, 0) + 1
        manifest = {
            "index_name": COLLECTION_NAME,
            "index_version": INDEX_VERSION,
            "created_at_utc": created_at,
            "embedding_model": EMBEDDING_MODEL,
            "embedding_model_dimension": EMBEDDING_DIM,
            "embedding_backend": "FastEmbed local ONNX CPU (no PyTorch, no remote API)",
            "qdrant_mode": "local persistent (no server/container)",
            "qdrant_path": db_path.as_posix(),
            "collections": COLLECTION_NAME,
            "vector_size": EMBEDDING_DIM,
            "distance": "COSINE",
            "document_count": len(sources),
            "chunk_count": len(chunks),
            "points_count": int(count),
            "embedding_cache": {
                "path": cache_path.as_posix(),
                "reused_chunks": len(chunks) - len(missing_chunks),
                "embedded_chunks": len(missing_chunks),
            },
            "categories_chunk_counts": dict(sorted(categories.items())),
            "products_chunk_counts": dict(sorted(products.items())),
            "source_hashes": {s["source_path"]: s["sha256"] for s in sources},
            "sources": sources,
            "schema": {
                "point_payload_fields": [
                    "doc_id",
                    "text",
                    "source_filename",
                    "source_path",
                    "document_category",
                    "product_name",
                    "schema_fields",
                    "version",
                    "source_sha256",
                    "chunk_index",
                    "chunk_count",
                    "embedding_model",
                    "created_at_utc",
                ]
            },
            "reproduction": {
                "command": "powershell -NoProfile -ExecutionPolicy Bypass -File scripts\\102_build_discovery_index.ps1",
                "python_entry": "python -m src.extensions.discovery.index build --output outputs/extensions/discovery/index_manifest.json",
            },
        }
        manifest_path.write_text(stable_json(manifest), encoding="utf-8", newline="\n")
        return manifest
    finally:
        try:
            client.close()
        except Exception:
            pass
        # Drop the reference promptly so Windows releases the local DB file lock.
        client = None  # type: ignore[assignment]


def load_collection_chunks(client, collection: str = COLLECTION_NAME) -> list[dict[str, Any]]:
    """Scroll all payloads from a local Qdrant collection for baseline evaluation."""
    records: list[dict[str, Any]] = []
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=collection,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        for point in points:
            records.append(dict(point.payload or {}))
        if offset is None:
            break
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the SCTP semantic discovery index")
    sub = parser.add_subparsers(dest="command", required=True)
    build_p = sub.add_parser("build")
    build_p.add_argument("--output", default=str(MANIFEST_PATH))
    build_p.add_argument("--db", default=str(DEFAULT_DB_PATH))
    build_p.add_argument("--project-root", default=str(PROJECT_ROOT))
    build_p.add_argument("--batch-size", type=int, default=16)
    search_p = sub.add_parser("search")
    search_p.add_argument("query")
    search_p.add_argument("--top-k", type=int, default=5)
    search_p.add_argument("--category", default=None)
    search_p.add_argument("--product", default=None)
    search_p.add_argument("--manifest", default=str(MANIFEST_PATH))
    args = parser.parse_args(argv)
    if args.command == "build":
        manifest = build_index(
            project_root=Path(args.project_root),
            db_path=Path(args.db),
            manifest_path=Path(args.output),
            batch_size=args.batch_size,
        )
        print(
            json.dumps(
                {
                    "index_name": manifest["index_name"],
                    "documents": manifest["document_count"],
                    "chunks": manifest["chunk_count"],
                    "embedded_chunks": manifest["embedding_cache"]["embedded_chunks"],
                    "reused_chunks": manifest["embedding_cache"]["reused_chunks"],
                    "embedding_model": manifest["embedding_model"],
                    "created_at_utc": manifest["created_at_utc"],
                },
                indent=2,
            )
        )
        return 0
    from .search import DiscoveryIndex

    index = DiscoveryIndex(manifest_path=Path(args.manifest))
    try:
        results = index.search(args.query, top_k=args.top_k, category=args.category, product=args.product)
        print(json.dumps(results, indent=2))
    finally:
        index.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
