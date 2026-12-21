"""Provenance, hashing, and atomic JSON helpers.

Every acquired file is described by a manifest that records its official source,
retrieval time, SHA-256, schema/profile, coverage, and known limitations. The
helpers here deliberately avoid mutating an existing raw file in place.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    """Return the current UTC time as an ISO-8601 string with ``Z`` suffix."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(payload: bytes) -> str:
    """Return the lowercase SHA-256 digest of a byte string."""
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path, block_size: int = 1024 * 1024) -> str:
    """Return the SHA-256 digest of a file using bounded memory.

    Raises:
        OSError: If the file cannot be read.
    """
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(block_size), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_json(path: Path, document: Any) -> None:
    """Write JSON through a temporary file and atomic replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(document, stream, indent=2, sort_keys=True, ensure_ascii=False, default=str)
            stream.write("\n")
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def read_json(path: Path) -> Any:
    """Read a UTF-8 JSON document.

    Raises:
        FileNotFoundError: If the path does not exist.
        json.JSONDecodeError: If the document is malformed.
    """
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def file_descriptor(path: Path, *, label: str | None = None) -> dict[str, Any]:
    """Build the common identity block for a raw or produced file."""
    return {
        "file_name": path.name,
        "file_path": path.as_posix(),
        "file_size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "profiled_at_utc": utc_now(),
        **( {"label": label} if label else {} ),
    }
