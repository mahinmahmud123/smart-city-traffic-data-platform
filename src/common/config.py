"""Configuration loading for the Smart City Traffic Data Platform.

All relative paths are resolved against the project root so that scripts can be
started from any working directory. Environment variables with the ``SCTP_``
prefix override the most important locations.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "pipeline.yaml"


class Config:
    """Read-only dotted-path access to the YAML project configuration."""

    def __init__(self, data: dict[str, Any], source_path: Path) -> None:
        self._data = data
        self.source_path = source_path

    def get(self, dotted_key: str, default: Any = None) -> Any:
        """Return a nested configuration value, or ``default`` when absent."""
        node: Any = self._data
        for part in dotted_key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def require(self, dotted_key: str) -> Any:
        """Return a required configuration value.

        Raises:
            KeyError: If the key is missing from the configuration file.
        """
        sentinel = object()
        value = self.get(dotted_key, sentinel)
        if value is sentinel:
            raise KeyError(f"Missing required configuration key: {dotted_key}")
        return value

    def path(self, dotted_key: str) -> Path:
        """Resolve a configured relative path against the project root."""
        value = self.require(dotted_key)
        candidate = Path(str(value))
        return candidate if candidate.is_absolute() else PROJECT_ROOT / candidate

    @property
    def raw(self) -> dict[str, Any]:
        """Entire configuration mapping, mainly for diagnostics."""
        return self._data


def env(name: str, default: str) -> str:
    """Read an environment variable with an explicit default."""
    return os.environ.get(name, default)


@lru_cache(maxsize=1)
def load_config(path: str | Path | None = None) -> Config:
    """Load and cache the project configuration.

    Args:
        path: Optional alternative YAML path. Defaults to ``configs/pipeline.yaml``.

    Raises:
        FileNotFoundError: If the configuration file does not exist.
        ValueError: If the YAML document is not a mapping.
    """
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not config_path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as stream:
        document = yaml.safe_load(stream)
    if not isinstance(document, dict):
        raise ValueError(f"Configuration root must be a mapping: {config_path}")
    return Config(document, config_path)
