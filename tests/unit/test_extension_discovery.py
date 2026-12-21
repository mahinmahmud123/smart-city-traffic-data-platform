"""X02 tests for document extraction, chunking, persistent indexing and evaluation helpers."""

from __future__ import annotations

import gc
import hashlib
import json
import math
import re
import tempfile
import unittest
from pathlib import Path

from src.extensions.discovery.config import EMBEDDING_DIM, EMBEDDING_MODEL
from src.extensions.discovery.evaluation import EVALUATION_QUERIES, KeywordBaseline, score_ranking
from src.extensions.discovery.index import build_index, chunk_text, extract_chunks
from src.extensions.discovery.search import DiscoveryIndex, DiscoveryUnavailableError

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "outputs" / "extensions" / "discovery" / "index_manifest.json"
EVALUATION = ROOT / "outputs" / "extensions" / "discovery" / "evaluation_report.json"


class FakeEmbedder:
    """Deterministic 384-dim hashed bag-of-words encoder for fast persistence tests."""

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.dim = dim

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in re.findall(r"[a-z0-9_]+", text.lower()):
            idx = int(hashlib.sha256(token.encode("ascii")).hexdigest(), 16) % self.dim
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed(self, texts, batch_size=16, **kwargs):
        for text in texts:
            yield self._vector(text)

    def query_embed(self, texts, **kwargs):
        for text in texts:
            yield self._vector(text)


class DiscoveryUnitTests(unittest.TestCase):
    def test_chunking_is_bounded_and_deterministic(self) -> None:
        text = "\n\n".join(f"Paragraph {i}. " + ("traffic data " * 40) for i in range(8))
        first = chunk_text(text, max_chars=500, overlap_chars=80)
        second = chunk_text(text, max_chars=500, overlap_chars=80)
        self.assertEqual(first, second)
        self.assertGreater(len(first), 1)
        for chunk in first:
            self.assertTrue(chunk.strip())
            self.assertLessEqual(len(chunk), 500)

    def test_extraction_covers_docs_contracts_reports_and_lineage(self) -> None:
        chunks, sources = extract_chunks(ROOT)
        self.assertGreater(len(chunks), 20)
        self.assertGreater(len(sources), 20)
        paths = {s["source_path"] for s in sources}
        for required in [
            "docs/DATA_PRODUCTS.md",
            "docs/DATA_QUALITY_REPORT.md",
            "docs/PERFORMANCE_REPORT.md",
            "docs/ARCHITECTURE.md",
            "docs/DEPLOYMENT_GUIDE.md",
            "contracts/traffic_hourly_v1.schema.json",
            "outputs/products/product_catalog.json",
            "outputs/reports/quality_report.json",
            "outputs/reports/lineage.json",
            "outputs/reports/source_inventory.json",
            "outputs/reports/sql/q1_hourly_volume_profile.csv",
            "outputs/benchmarks/benchmark_report.json",
        ]:
            self.assertIn(required, paths, required)
        self.assertEqual(len({c.doc_id for c in chunks}), len(chunks))
        self.assertEqual(len({s["source_path"] for s in sources}), len(sources))
        for source in sources:
            self.assertEqual(len(source["sha256"]), 64)
            self.assertTrue(source["document_category"])
        self.assertEqual(EMBEDDING_MODEL, "BAAI/bge-small-en-v1.5")
        for chunk in chunks:
            self.assertTrue(chunk.source_path)
            self.assertTrue(chunk.source_filename)
            self.assertTrue(chunk.text.startswith("Source: "))

    def test_persistent_index_build_search_filter_and_rebuild(self) -> None:
        embedder = FakeEmbedder()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db_path = tmp_path / "qdrant"
            manifest_path = tmp_path / "manifest.json"
            manifest = build_index(
                project_root=ROOT,
                db_path=db_path,
                manifest_path=manifest_path,
                embedder=embedder,
                batch_size=32,
            )
            self.assertEqual(manifest["embedding_model"], EMBEDDING_MODEL)
            self.assertEqual(manifest["embedding_model_dimension"], EMBEDDING_DIM)
            self.assertEqual(manifest["points_count"], manifest["chunk_count"])
            self.assertEqual(manifest["document_count"], len(manifest["sources"]))
            self.assertEqual(manifest["embedding_cache"]["embedded_chunks"], manifest["chunk_count"])
            self.assertEqual(manifest["embedding_cache"]["reused_chunks"], 0)
            self.assertTrue(manifest_path.is_file())
            self.assertTrue((db_path / "meta.json").is_file())
            first_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

            index = DiscoveryIndex(manifest_path=manifest_path, db_path=db_path, embedder=embedder)
            try:
                results = index.search("quarantined TLC rows quality report", top_k=5)
                self.assertEqual(len(results), 5)
                self.assertEqual([r["rank"] for r in results], [1, 2, 3, 4, 5])
                scores = [r["score"] for r in results]
                self.assertEqual(scores, sorted(scores, reverse=True))
                for row in results:
                    for key in (
                        "doc_id", "text", "source_filename", "source_path", "document_category",
                        "product_name", "schema_fields", "version", "source_sha256", "chunk_index",
                        "chunk_count", "embedding_model",
                    ):
                        self.assertIn(key, row)
                    self.assertEqual(row["embedding_model"], EMBEDDING_MODEL)
                    self.assertTrue(row["source_path"])
                top1 = index.search("quarantined TLC rows quality report", top_k=1)
                self.assertEqual(len(top1), 1)
                filtered = index.search("schema fields data types", top_k=5, category="product_contract")
                self.assertTrue(filtered)
                self.assertTrue(all(r["document_category"] == "product_contract" for r in filtered))
                filtered_product = index.search("rows", top_k=5, product="road_image_manifest_v1")
                self.assertTrue(filtered_product)
                self.assertTrue(all(r["product_name"] == "road_image_manifest_v1" for r in filtered_product))
                filtered_path = index.search("quality", top_k=5, source_path="docs/DATA_QUALITY_REPORT.md")
                self.assertTrue(filtered_path)
                self.assertTrue(all(r["source_path"] == "docs/DATA_QUALITY_REPORT.md" for r in filtered_path))
                with self.assertRaises(ValueError):
                    index.search("   ", top_k=5)
                status = index.status()
                self.assertTrue(status["available"])
                self.assertEqual(status["document_count"], manifest["document_count"])
            finally:
                index.close()

            # Inject an extra stale point (simulating a leftover from an older corpus);
            # the rebuild must clear it so points_count equals chunk_count again.
            from qdrant_client import QdrantClient
            from qdrant_client.models import PointStruct

            stale_client = QdrantClient(path=str(db_path))
            try:
                stale_client.upsert(
                    collection_name="sctp_documents_v1",
                    points=[PointStruct(id="11111111-1111-1111-1111-111111111111", vector=[0.1] * EMBEDDING_DIM, payload={"doc_id": "stale-old-chunk", "created_at_utc": "2000-01-01T00:00:00Z"})],
                )
                self.assertEqual(stale_client.count("sctp_documents_v1", exact=True).count, manifest["chunk_count"] + 1)
            finally:
                stale_client.close()
                stale_client = None

            manifest2 = build_index(
                project_root=ROOT,
                db_path=db_path,
                manifest_path=manifest_path,
                embedder=embedder,
                batch_size=64,
            )
            self.assertEqual(manifest2["chunk_count"], manifest["chunk_count"])
            self.assertEqual(manifest2["document_count"], manifest["document_count"])
            self.assertEqual(manifest2["source_hashes"], first_manifest["source_hashes"])
            self.assertEqual(manifest2["points_count"], manifest2["chunk_count"])
            # Stable doc_ids + local vector cache: unchanged corpus reuses all vectors.
            self.assertEqual(manifest2["embedding_cache"]["embedded_chunks"], 0)
            self.assertEqual(manifest2["embedding_cache"]["reused_chunks"], manifest2["chunk_count"])
            self.assertTrue((tmp_path / "embedding_cache.json").is_file())
            # Windows: release closed Qdrant local DB handles before temp cleanup.
            gc.collect()

    def test_missing_manifest_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(DiscoveryUnavailableError):
                DiscoveryIndex(manifest_path=Path(tmp) / "missing.json")

    def test_ranking_metrics_and_keyword_baseline(self) -> None:
        ranked = ["docs/other.md", "docs/DATA_QUALITY_REPORT.md", "outputs/reports/quality_report.json"]
        metrics = score_ranking(ranked, ["DATA_QUALITY_REPORT.md", "quality_report.json"], top_k=5)
        self.assertEqual(metrics["hits"], 2)
        self.assertEqual(metrics["recall_at_5"], 1.0)
        self.assertAlmostEqual(metrics["reciprocal_rank_at_5"], 0.5)
        self.assertEqual(metrics["retrieval_success_at_5"], 1.0)
        miss = score_ranking(["docs/other.md"], ["DATA_QUALITY_REPORT.md"], top_k=5)
        self.assertEqual(miss["recall_at_5"], 0.0)
        self.assertEqual(miss["reciprocal_rank_at_5"], 0.0)
        payloads = [
            {"source_path": "a.md", "text": "quarantine TLC invalid fare rows quality report"},
            {"source_path": "b.md", "text": "dashboard streamlit pages overview"},
        ]
        baseline = KeywordBaseline(payloads)
        self.assertEqual(baseline.search_documents("TLC quarantine fare", 5)[0], "a.md")
        self.assertEqual(baseline.search_documents("streamlit dashboard", 5)[0], "b.md")

    def test_real_index_manifest_and_evaluation_artifacts(self) -> None:
        self.assertTrue(MANIFEST.is_file(), "Run scripts\\102_build_discovery_index.ps1 first")
        self.assertTrue(EVALUATION.is_file(), "Run scripts\\102_build_discovery_index.ps1 first")
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(manifest["embedding_model"], EMBEDDING_MODEL)
        self.assertEqual(manifest["embedding_model_dimension"], EMBEDDING_DIM)
        self.assertGreater(manifest["document_count"], 25)
        self.assertGreater(manifest["chunk_count"], manifest["document_count"] - 1)
        self.assertEqual(manifest["points_count"], manifest["chunk_count"])
        self.assertTrue(manifest["qdrant_mode"].startswith("local persistent"))
        report = json.loads(EVALUATION.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(EVALUATION_QUERIES), 25)
        self.assertEqual(report["query_count"], len(EVALUATION_QUERIES))
        self.assertEqual(len(report["per_query"]), len(EVALUATION_QUERIES))
        for block in [report["semantic"], report["keyword_baseline"]]:
            self.assertGreaterEqual(block["recall_at_5"], 0.0)
            self.assertLessEqual(block["recall_at_5"], 1.0)
            self.assertGreaterEqual(block["mrr_at_5"], 0.0)
            self.assertLessEqual(block["mrr_at_5"], 1.0)
            self.assertGreaterEqual(block["retrieval_success_at_5"], 0.0)
            self.assertGreaterEqual(block["latency_ms_mean"], 0.0)
        self.assertTrue(report["metadata_filter_check"]["all_results_match_filter"])
        self.assertGreater(report["metadata_filter_check"]["result_count"], 0)
        self.assertEqual(report["index_document_count"], manifest["document_count"])
        self.assertEqual(report["index_chunk_count"], manifest["chunk_count"])


if __name__ == "__main__":
    unittest.main()
