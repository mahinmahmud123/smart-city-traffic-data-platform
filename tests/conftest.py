"""Pytest bootstrap for the project test suite.

Windows host note: ONNX Runtime must be imported before pandas/pyarrow in any
process that later uses FastEmbed/Qdrant; loading it afterwards can raise a
native access violation. Pytest imports this conftest before collecting test
modules, so the import order is safe regardless of which test file runs first.
The import is optional so core tests still run if extension packages are absent.
"""

from __future__ import annotations

try:  # pragma: no cover - import side effect only
    import onnxruntime  # noqa: F401
except Exception:  # pragma: no cover - optional extension dependency
    pass
