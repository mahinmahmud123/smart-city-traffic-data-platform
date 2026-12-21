"""Semantic search runtime for the X02 discovery index."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .config import COLLECTION_NAME, DEFAULT_DB_PATH, DEFAULT_MODEL_CACHE, EMBEDDING_MODEL, MANIFEST_PATH


class DiscoveryUnavailableError(RuntimeError):
    """Raised when the persistent semantic index cannot be opened."""


class DiscoveryIndex:
    """Owns the local persistent Qdrant index and FastEmbed query encoder.

    A local persistent Qdrant database can only be opened by one process at a
    time. The REST API holds a single DiscoveryIndex for its lifetime; the
    index builder must not run concurrently with the API (the Qdrant file lock
    enforces this and surfaces a clear error).
    """

    def __init__(
        self,
        manifest_path: Path | None = None,
        db_path: Path | None = None,
        model_cache: Path | None = None,
        embedder=None,
    ) -> None:
        self.manifest_path = Path(manifest_path or MANIFEST_PATH)
        if not self.manifest_path.is_file():
            raise DiscoveryUnavailableError(
                f"Discovery index manifest not found: {self.manifest_path}. Run scripts\\102_build_discovery_index.ps1 first."
            )
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.collection = self.manifest.get("index_name", COLLECTION_NAME)
        self.db_path = Path(db_path or self.manifest.get("qdrant_path") or DEFAULT_DB_PATH)
        self.model_cache = Path(model_cache or DEFAULT_MODEL_CACHE)
        self._lock = threading.Lock()
        self._embedder = embedder
        try:
            from qdrant_client import QdrantClient

            self._client = QdrantClient(path=str(self.db_path))
        except Exception as exc:  # locked by another process or missing path
            raise DiscoveryUnavailableError(
                f"Unable to open persistent Qdrant index at {self.db_path}: {exc}"
            ) from exc
        self._owner = True

    def close(self) -> None:
        if getattr(self, "_owner", False) and getattr(self, "_client", None) is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._owner = False
            self._client = None

    def _embedder_instance(self):
        if self._embedder is None:
            from fastembed import TextEmbedding

            self.model_cache.mkdir(parents=True, exist_ok=True)
            local_dir = self.model_cache / "bge-small-en-v1.5"
            local_model = local_dir / "model_optimized.onnx"
            kwargs = {"specific_model_path": str(local_dir)} if local_model.is_file() else {}
            self._embedder = TextEmbedding(
                model_name=self.manifest.get("embedding_model", EMBEDDING_MODEL),
                cache_dir=str(self.model_cache),
                threads=1,
                **kwargs,
            )
        return self._embedder

    def _query_vector(self, query: str) -> list[float]:
        embedder = self._embedder_instance()
        vectors = list(embedder.query_embed([query]))
        if not vectors:
            raise RuntimeError("Embedding model returned no vector")
        return [float(x) for x in vectors[0]]

    def _build_filter(self, category: str | None, product: str | None, source_path: str | None):
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        conditions = []
        if category:
            conditions.append(FieldCondition(key="document_category", match=MatchValue(value=category)))
        if product:
            conditions.append(FieldCondition(key="product_name", match=MatchValue(value=product)))
        if source_path:
            conditions.append(FieldCondition(key="source_path", match=MatchValue(value=source_path)))
        return Filter(must=conditions) if conditions else None

    def search(
        self,
        query: str,
        top_k: int = 5,
        category: str | None = None,
        product: str | None = None,
        source_path: str | None = None,
    ) -> list[dict[str, Any]]:
        query = (query or "").strip()
        if not query:
            raise ValueError("query must not be empty")
        top_k = max(1, min(int(top_k), 50))
        with self._lock:
            vector = self._query_vector(query)
            query_filter = self._build_filter(category, product, source_path)
            response = self._client.query_points(
                collection_name=self.collection,
                query=vector,
                query_filter=query_filter,
                limit=top_k,
                with_payload=True,
            )
            points = response.points
        results: list[dict[str, Any]] = []
        for rank, point in enumerate(points, start=1):
            payload = dict(point.payload or {})
            results.append(
                {
                    "rank": rank,
                    "score": float(point.score),
                    "doc_id": payload.get("doc_id", ""),
                    "text": payload.get("text", ""),
                    "source_filename": payload.get("source_filename", ""),
                    "source_path": payload.get("source_path", ""),
                    "document_category": payload.get("document_category", ""),
                    "product_name": payload.get("product_name", ""),
                    "schema_fields": payload.get("schema_fields", []),
                    "version": payload.get("version", ""),
                    "source_sha256": payload.get("source_sha256", ""),
                    "chunk_index": payload.get("chunk_index", 0),
                    "chunk_count": payload.get("chunk_count", 1),
                    "embedding_model": payload.get("embedding_model", EMBEDDING_MODEL),
                }
            )
        return results

    def status(self) -> dict[str, Any]:
        return {
            "available": True,
            "index_name": self.collection,
            "index_version": self.manifest.get("index_version"),
            "embedding_model": self.manifest.get("embedding_model"),
            "document_count": self.manifest.get("document_count"),
            "chunk_count": self.manifest.get("chunk_count"),
            "created_at_utc": self.manifest.get("created_at_utc"),
            "qdrant_mode": self.manifest.get("qdrant_mode"),
        }
