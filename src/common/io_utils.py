"""Shared filesystem guards and small IO utilities."""

from __future__ import annotations

import shutil
from pathlib import Path

MIN_FREE_BYTES = 8 * 1024**3


def ensure_free_space(path: Path, expected_bytes: int = 0) -> None:
    """Guard large writes so the project keeps at least 8 GiB free.

    Raises:
        OSError: If the expected write would violate the safety margin.
    """
    probe = path if path.exists() else path.parent
    probe.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(probe).free
    if free - expected_bytes < MIN_FREE_BYTES:
        raise OSError(
            f"Disk safety margin would be breached: free={free / 1024**3:.1f} GiB, "
            f"expected={expected_bytes / 1024**2:.1f} MiB"
        )
