"""Bounded-memory download helpers with disk-space guards and provenance."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from .logging_utils import get_logger
from .manifest import sha256_file, utc_now

LOGGER = get_logger(__name__)
MIN_FREE_BYTES = 8 * 1024**3


def free_disk_bytes(path: Path) -> int:
    """Return free bytes on the volume containing ``path``."""
    target = path if path.exists() else path.parent
    return shutil.disk_usage(target).free


def ensure_disk_headroom(path: Path, expected_bytes: int = 0) -> None:
    """Raise when a download would reduce free disk below the 8 GB safety margin."""
    free = free_disk_bytes(path)
    if free - expected_bytes < MIN_FREE_BYTES:
        raise OSError(
            f"Insufficient disk headroom: free={free / 1024**3:.1f} GiB, "
            f"expected download={expected_bytes / 1024**2:.1f} MiB, safety margin=8 GiB"
        )


def download(
    url: str,
    destination: Path,
    *,
    force: bool = False,
    retries: int = 3,
    timeout: int = 120,
) -> dict:
    """Download ``url`` atomically and return acquisition metadata.

    Existing non-empty files are reused (idempotent re-ingestion) unless
    ``force`` is true. The downloaded bytes are written to ``.part`` first.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and destination.stat().st_size > 0 and not force:
        LOGGER.info("reusing existing file", extra={"extra_fields": {"path": str(destination)}})
        return {
            "status": "reused",
            "url": url,
            "retrieved_at_utc": utc_now(),
            "bytes": destination.stat().st_size,
            "sha256": sha256_file(destination),
        }

    last_error: Exception | None = None
    started = time.monotonic()
    for attempt in range(1, retries + 1):
        try:
            request = Request(
                url,
                headers={
                    "User-Agent": "SCTP-Student-Project/1.0 (university coursework; contact: student)",
                    "Accept": "*/*",
                },
            )
            with urlopen(request, timeout=timeout) as response:  # nosec: fixed official HTTPS sources
                length = int(response.headers.get("Content-Length") or 0)
                ensure_disk_headroom(destination, length)
                partial = destination.with_suffix(destination.suffix + ".part")
                with partial.open("wb") as stream:
                    shutil.copyfileobj(response, stream, length=1024 * 1024)
                if length and partial.stat().st_size != length:
                    raise OSError(
                        f"Short read for {url}: expected {length} bytes, got {partial.stat().st_size}"
                    )
                os.replace(partial, destination)
                metadata = {
                    "status": "downloaded",
                    "url": url,
                    "retrieved_at_utc": utc_now(),
                    "bytes": destination.stat().st_size,
                    "sha256": sha256_file(destination),
                    "http_content_type": response.headers.get("Content-Type"),
                    "http_last_modified": response.headers.get("Last-Modified"),
                    "attempts": attempt,
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                }
                LOGGER.info(
                    "download complete",
                    extra={"extra_fields": {"url": url, "bytes": metadata["bytes"]}},
                )
                return metadata
        except (URLError, OSError, TimeoutError) as error:
            last_error = error
            LOGGER.warning(
                "download attempt failed",
                extra={"extra_fields": {"url": url, "attempt": attempt, "error": str(error)}},
            )
            if attempt < retries:
                time.sleep(min(2**attempt, 8))
    raise RuntimeError(f"Download failed after {retries} attempts: {url}: {last_error}")
