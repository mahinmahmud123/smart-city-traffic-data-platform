"""Page-rendering and startup-shape tests for the SCTP Streamlit dashboard."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = ROOT / "src" / "visualisation" / "dashboard.py"


def all_markdown(at: AppTest) -> str:
    return "\n".join(getattr(element, "value", "") for element in at.markdown)


class DashboardPageRenderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.at = AppTest.from_file(str(DASHBOARD), default_timeout=180)
        cls.at.run()

    def _go(self, page: str) -> AppTest:
        self.at.radio(key="page_navigation").set_value(page).run()
        self.assertEqual([e.value for e in self.at.exception], [], f"{page} raised an exception")
        return self.at

    def test_startup_and_exact_eight_pages(self) -> None:
        self.assertEqual([e.value for e in self.at.exception], [])
        radios = [r for r in self.at.radio if r.key == "page_navigation"]
        self.assertEqual(len(radios), 1)
        self.assertEqual(
            list(radios[0].options),
            [
                "Overview",
                "Traffic Analytics",
                "Streaming Analytics",
                "Data Products",
                "Quality & Performance",
                "Mobility Graph Analytics",
                "Semantic Data Discovery",
                "API Explorer",
            ],
        )
        # The original five core pages remain first and unchanged in order.
        self.assertEqual(
            list(radios[0].options)[:5],
            [
                "Overview",
                "Traffic Analytics",
                "Streaming Analytics",
                "Data Products",
                "Quality & Performance",
            ],
        )

    def test_identity_constants_in_dashboard_source(self) -> None:
        source = DASHBOARD.read_text(encoding="utf-8")
        layout_source = (ROOT / "src" / "visualisation" / "components" / "layout.py").read_text(encoding="utf-8")
        self.assertIn('"title": "Smart City Traffic Data Platform"', layout_source)
        self.assertIn('"short_name": "SCTP"', layout_source)
        self.assertIn('"subtitle": "Distributed Traffic Analytics and Streaming Platform"', layout_source)
        self.assertIn('"student_id": "231091015"', layout_source)
        self.assertIn('page_title=IDENTITY["title"]', source)
        self.assertIn("{IDENTITY['short_name']} · {IDENTITY['student_id']}", layout_source)
        self.assertIn("Smart City Traffic Data Platform", all_markdown(self.at))
        self.assertIn("Distributed Traffic Analytics and Streaming Platform", all_markdown(self.at))

    def test_overview_renders_source_coverage_and_products(self) -> None:
        at = self._go("Overview")
        markdown = all_markdown(at)
        self.assertIn("Smart City Traffic Data Platform", markdown)
        self.assertIn("Distributed Traffic Analytics and Streaming Platform", markdown)
        self.assertGreaterEqual(len(at.metric), 5)
        metric_labels = {m.label: m.value for m in at.metric}
        self.assertEqual(metric_labels["UCI accepted road-hours"], "40,565")
        self.assertEqual(metric_labels["TLC distinct trips"], "2,926,120")
        self.assertEqual(metric_labels["Weather reanalysis rows"], "52,560")
        self.assertEqual(metric_labels["Streaming window rows"], "13,000")
        self.assertEqual(metric_labels["Published product rows"], "101,611")

    def test_traffic_page_filters_and_feature_split(self) -> None:
        at = self._go("Traffic Analytics")
        metric_labels = {m.label: m.value for m in at.metric}
        self.assertIn("Filtered hours", metric_labels)
        self.assertEqual(metric_labels["Filtered hours"], "40,565")
        self.assertEqual(metric_labels["Total feature rows"], "40,565")
        self.assertEqual(metric_labels["Train split rows"], "32,128")
        self.assertEqual(metric_labels["Test split rows"], "8,437")
        self.assertGreater(len(at.get("plotly_chart")), 0)
        captions = "\n".join(c.value for c in at.caption)
        self.assertIn("No model training", captions)
        self.assertIn("Chronological split note", captions)

    def test_streaming_page_historical_replay_and_at_least_once(self) -> None:
        at = self._go("Streaming Analytics")
        markdown = all_markdown(at)
        self.assertIn("Historical Kafka/Flink Event Replay", markdown)
        self.assertIn("at-least-once", markdown.lower())
        self.assertIn("not live", markdown.lower())
        self.assertNotIn("LIVE · RUNNING", markdown)
        metric_labels = {m.label: m.value for m in at.metric}
        self.assertEqual(metric_labels["Window rows"], "13,000")
        self.assertEqual(metric_labels["Delivery guarantee"], "At-least-once")
        self.assertEqual(metric_labels["Recovery test passed"], "True")
        self.assertIn("Savepoint completion", markdown + "\n" + "\n".join(e.label for e in at.expander))

    def test_products_page_four_products_and_kitti_disclosure(self) -> None:
        at = self._go("Data Products")
        markdown = all_markdown(at)
        for product in (
            "traffic_hourly_v1",
            "traffic_features_v1",
            "road_image_manifest_v1",
            "traffic_window_metrics_v1",
        ):
            self.assertIn(product, markdown)
        self.assertIn("Metadata-only manifest", markdown)
        self.assertIn("No image previews are fabricated or rendered", markdown)
        self.assertIn("unavailable", markdown.lower())
        self.assertIn("tlc_daily_zone_v1", markdown)
        self.assertEqual([e.value for e in at.exception], [])

    def test_quality_performance_page_sql_and_benchmark(self) -> None:
        at = self._go("Quality & Performance")
        markdown = all_markdown(at)
        self.assertIn("Spark SQL Q1–Q5 outputs", markdown)
        self.assertIn("Q4 and Q5 describe NYC yellow-taxi trip demand", markdown)
        self.assertIn("little measured speed improvement", markdown)
        self.assertGreaterEqual(len(at.get("plotly_chart")), 9)
        self.assertIn("outputs/reports/sql/q1–q5 CSV artifacts", markdown)
        metric_labels = {m.label: m.value for m in at.metric}
        self.assertEqual(metric_labels["CSV median"], "0.479 s")
        self.assertEqual(metric_labels["Parquet median"], "0.205 s")
        self.assertEqual(metric_labels["Parquet speed-up"], "2.34×")
        self.assertEqual(metric_labels["Parquet size reduction"], "3.97× smaller")
        self.assertEqual(metric_labels["Partitioned median"], "0.203 s")
        self.assertEqual(metric_labels["Unpartitioned median"], "0.206 s")


class LauncherPreflightTests(unittest.TestCase):
    def test_launcher_binds_localhost_and_has_preflight(self) -> None:
        script = (ROOT / "scripts" / "90_run_dashboard.ps1").read_text(encoding="utf-8")
        self.assertIn("--server.address=127.0.0.1", script)
        self.assertIn("preflight_cli", script)
        self.assertIn("src/visualisation/dashboard.py", script)
        alias = (ROOT / "scripts" / "95_start_dashboard.ps1").read_text(encoding="utf-8")
        self.assertIn("90_run_dashboard.ps1", alias)

    def test_preflight_cli_passes(self) -> None:
        completed = subprocess.run(
            [sys.executable, "-m", "src.visualisation.data.preflight_cli", "--preflight"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("preflight passed", completed.stdout.lower())


if __name__ == "__main__":
    unittest.main()
