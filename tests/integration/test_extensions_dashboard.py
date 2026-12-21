"""Rendering tests for the three extension dashboard pages (X01–X03)."""

from __future__ import annotations

import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = ROOT / "src" / "visualisation" / "dashboard.py"


def all_markdown(at: AppTest) -> str:
    return "\n".join(getattr(element, "value", "") for element in at.markdown)


class ExtensionDashboardPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.at = AppTest.from_file(str(DASHBOARD), default_timeout=240)
        cls.at.run()

    def _go(self, page: str) -> AppTest:
        self.at.radio(key="page_navigation").set_value(page).run()
        self.assertEqual([e.value for e in self.at.exception], [], f"{page} raised an exception")
        return self.at

    def test_mobility_graph_page_uses_real_graph_outputs(self) -> None:
        at = self._go("Mobility Graph Analytics")
        labels = {m.label: m.value for m in at.metric}
        self.assertEqual(labels["Zones (nodes)"], "262")
        self.assertEqual(labels["Directed edges"], "26,029")
        self.assertEqual(labels["Trips represented"], "2,773,811")
        self.assertEqual(labels["Communities"], "4")
        self.assertEqual(labels["Silver rows scanned"], "2,926,120")
        self.assertEqual(labels["Self-loop rows excluded"], "152,309")
        self.assertEqual(labels["Verification"], "Passed")
        self.assertGreaterEqual(len(at.get("plotly_chart")), 5)
        markdown = all_markdown(at).lower()
        self.assertIn("origin", markdown)
        self.assertIn("mobility graph", markdown)
        self.assertIn("not a verified physical road network", markdown)
        self.assertIn("no zone names or coordinates are invented", markdown)
        captions = "\n".join(c.value for c in at.caption).lower()
        self.assertIn("no names or coordinates", captions)
        self.assertIn("graph_summary.json", markdown + captions)

    def test_semantic_discovery_page_manifest_and_api_state(self) -> None:
        at = self._go("Semantic Data Discovery")
        labels = {m.label: m.value for m in at.metric}
        self.assertEqual(labels["Indexed documents"], "58")
        self.assertEqual(labels["Vector chunks"], "658")
        self.assertEqual(labels["Embedding model"], "BGE-small-en-v1.5")
        self.assertEqual(labels["Vector size"], "384 dims")
        self.assertEqual(labels["Qdrant mode"], "Local persistent")
        markdown = all_markdown(at).lower()
        self.assertTrue("rest api offline" in markdown or "online" in markdown)
        if "rest api offline" not in markdown:
            # API is running: recorded evaluation metrics must be shown as well.
            self.assertIn("semantic recall@5", {m.label.lower() for m in at.metric})
        captions = "\n".join(c.value for c in at.caption).lower()
        self.assertIn("index_manifest.json", markdown + captions)
        self.assertIn("no llm-generated answer", markdown + captions)

    def test_api_explorer_page_catalogue_and_offline_handling(self) -> None:
        at = self._go("API Explorer")
        frames = [df.value for df in at.dataframe]
        catalogue_text = "\n".join(
            frame.to_string() for frame in frames if hasattr(frame, "to_string")
        )
        for path in (
            "/health",
            "/api/v1/catalog",
            "/api/v1/products",
            "/api/v1/traffic/hourly",
            "/api/v1/streaming/windows",
            "/api/v1/quality/summary",
            "/api/v1/benchmarks",
            "/api/v1/graph/zones",
            "/api/v1/graph/edges",
            "/api/v1/graph/metrics",
            "/api/v1/discovery/search",
        ):
            self.assertIn(path, catalogue_text, path)
        markdown = all_markdown(at)
        if "REST API offline" in markdown:
            self.assertIn("104_start_api.ps1", markdown)
            self.assertNotIn("API status", {m.label for m in at.metric})
        else:
            labels = {m.label: m.value for m in at.metric}
            self.assertEqual(labels["API status"], "OK")
            self.assertEqual(labels["Read-only"], "True")
            self.assertIn("api/v1/products", markdown + catalogue_text)


if __name__ == "__main__":
    unittest.main()
