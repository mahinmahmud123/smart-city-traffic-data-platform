"""Unit tests for configuration, hashing, and manifest helpers."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import yaml

from src.common.config import Config, load_config
from src.common.manifest import atomic_write_json, read_json, sha256_bytes, sha256_file


class ConfigTests(unittest.TestCase):
    """Dotted-path configuration behaviour."""

    def setUp(self) -> None:
        """Create a temporary YAML document."""
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "pipeline.yaml"
        self.path.write_text(
            yaml.safe_dump({"project": {"name": "demo"}, "paths": {"raw": "data/raw"}}),
            encoding="utf-8",
        )
        self.config = Config(yaml.safe_load(self.path.read_text(encoding="utf-8")), self.path)

    def tearDown(self) -> None:
        """Remove the temporary directory."""
        self.directory.cleanup()

    def test_nested_lookup(self) -> None:
        """Nested keys resolve through dots."""
        self.assertEqual(self.config.get("project.name"), "demo")

    def test_missing_key_returns_default(self) -> None:
        """Absent keys return the supplied default."""
        self.assertEqual(self.config.get("project.absent", "fallback"), "fallback")

    def test_require_raises_for_missing_key(self) -> None:
        """Required keys raise a clear KeyError."""
        with self.assertRaises(KeyError):
            self.config.require("project.absent")

    def test_relative_path_resolves_against_project_root(self) -> None:
        """Configured relative paths are project-root relative."""
        resolved = self.config.path("paths.raw")
        self.assertTrue(resolved.is_absolute())
        self.assertTrue(str(resolved).endswith("data" + "\\" + "raw") or str(resolved).endswith("data/raw"))


class ManifestTests(unittest.TestCase):
    """Hashing and atomic JSON writing."""

    def test_sha256_bytes_matches_known_vector(self) -> None:
        """The digest of the empty string is well known."""
        self.assertEqual(
            sha256_bytes(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        )

    def test_sha256_file_matches_bytes(self) -> None:
        """A file digest equals the byte digest of its contents."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.bin"
            path.write_bytes(b"traffic")
            self.assertEqual(sha256_file(path), sha256_bytes(b"traffic"))

    def test_atomic_write_round_trips(self) -> None:
        """Atomic JSON writing yields readable, sorted JSON."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "manifest.json"
            atomic_write_json(path, {"b": 2, "a": 1})
            self.assertEqual(read_json(path), {"a": 1, "b": 2})
            self.assertTrue(path.read_text(encoding="utf-8").endswith("\n"))

    def test_atomic_write_leaves_no_temporary_file(self) -> None:
        """No .tmp files remain after a successful write."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            atomic_write_json(path, {"ok": True})
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), ["manifest.json"])


class ProjectConfigTests(unittest.TestCase):
    """The checked-in project configuration must load for every module."""

    def test_checked_in_config_is_valid(self) -> None:
        """Required sections and the four official sources exist."""
        config = load_config()
        for key in (
            "sources.uci.download_url",
            "sources.open_meteo.endpoint",
            "sources.tlc.download_url",
            "sources.kitti.labels_url",
            "streaming.input_topic",
            "spark.shuffle_partitions",
        ):
            self.assertIsNotNone(config.require(key), key)

    def test_replay_limit_meets_acceptance_threshold(self) -> None:
        """The configured replay is at least ten thousand events."""
        self.assertGreaterEqual(int(load_config().require("streaming.replay_limit")), 10_000)

    def test_benchmark_repetitions_at_least_three(self) -> None:
        """Each experimental strategy must be measured at least three times."""
        self.assertGreaterEqual(int(load_config().require("performance.repetitions")), 3)


if __name__ == "__main__":
    unittest.main()
