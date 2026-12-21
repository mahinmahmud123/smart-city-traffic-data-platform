"""Lightweight HDFS transfer helpers for host-side T07 product publication.

The host has no Hadoop client, so HDFS operations go through the running
NameNode container's ``hdfs dfs`` CLI. Only paths explicitly passed by the
caller are touched; persistent HDFS data and Docker volumes are never removed
except for an explicit, documented archive-and-replace operation implemented by
the publisher.
"""

from __future__ import annotations

import shlex
import shutil
import subprocess
import uuid
from pathlib import Path


class HdfsStore:
    """Minimal HDFS file/directory operations through ``docker exec``."""

    def __init__(self, container: str = "sctp-student-namenode-1") -> None:
        self.container = container

    def _run(self, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
        completed = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if check and completed.returncode != 0:
            raise RuntimeError(
                f"Command failed ({completed.returncode}): {' '.join(args)}\n"
                f"stdout: {completed.stdout}\nstderr: {completed.stderr}"
            )
        return completed

    def hdfs(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        """Run ``hdfs dfs <args>`` inside the NameNode container."""
        return self._run(
            ["docker", "exec", self.container, "hdfs", "dfs", *args],
            check=check,
        )

    def exists(self, hdfs_path: str) -> bool:
        """Return True when the HDFS path exists."""
        return self.hdfs("-test", "-e", hdfs_path, check=False).returncode == 0

    def mkdirs(self, hdfs_path: str) -> None:
        """Create an HDFS directory tree when missing (idempotent)."""
        self.hdfs("-mkdir", "-p", hdfs_path)

    def ls(self, hdfs_path: str) -> str:
        """Return the recursive ``hdfs dfs -ls`` text for a path."""
        result = self.hdfs("-ls", "-R", hdfs_path, check=False)
        if result.returncode != 0:
            return ""
        return result.stdout

    def read_file_bytes(self, hdfs_path: str) -> bytes:
        """Read one HDFS file into host memory via ``hdfs dfs -cat``."""
        completed = subprocess.run(
            ["docker", "exec", self.container, "hdfs", "dfs", "-cat", hdfs_path],
            capture_output=True, check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"hdfs dfs -cat failed ({completed.returncode}) for {hdfs_path}: "
                f"{completed.stderr.decode('utf-8', errors='replace')}"
            )
        return completed.stdout

    def capture_listing_and_fsck(self, hdfs_path: str) -> tuple[str, str]:
        """Capture ``hdfs dfs -ls -R`` and ``hdfs fsck`` in one container call."""
        script = (
            "echo '===SCTP_LISTING==='; "
            f"hdfs dfs -ls -R {hdfs_path} 2>&1 || true; "
            "echo '===SCTP_FSCK==='; "
            f"hdfs fsck {hdfs_path} 2>&1 || true"
        )
        completed = self._run(
            ["docker", "exec", self.container, "sh", "-c", script], check=False
        )
        combined = completed.stdout
        if "===SCTP_LISTING===" not in combined:
            raise RuntimeError(f"Could not capture HDFS listing/fsck: {combined}")
        _, after_listing = combined.split("===SCTP_LISTING===", 1)
        listing, fsck = after_listing.split("===SCTP_FSCK===", 1)
        return listing.strip("\r\n") + "\n", fsck.strip("\r\n") + "\n"

    def download_file(self, hdfs_path: str, local_file: Path) -> Path:
        """Copy one HDFS file to a local path without touching HDFS."""
        local_file = Path(local_file)
        local_file.parent.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        remote_tmp = f"/tmp/sctp_ac07_dl_{token}"
        try:
            self.hdfs("-get", hdfs_path, remote_tmp)
            self._run(["docker", "cp", f"{self.container}:{remote_tmp}", str(local_file)])
        finally:
            self.hdfs("-rm", "-f", remote_tmp, check=False)
        return local_file

    def download_dir(self, hdfs_dir: str, local_dir: Path) -> Path:
        """Copy an HDFS directory tree to a local directory for read-back."""
        local_dir = Path(local_dir)
        if local_dir.exists():
            shutil.rmtree(local_dir)
        local_dir.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        remote_tmp = f"/tmp/sctp_ac07_dir_{token}"
        try:
            self.hdfs("-get", hdfs_dir, remote_tmp)
            self._run(["docker", "cp", f"{self.container}:{remote_tmp}/.", str(local_dir)])
        finally:
            self.hdfs("-rm", "-r", "-f", remote_tmp, check=False)
        return local_dir

    def upload_file(self, local_file: Path, hdfs_path: str) -> None:
        """Upload one local file to an exact HDFS path (creating parents)."""
        local_file = Path(local_file)
        if not local_file.is_file():
            raise FileNotFoundError(local_file)
        parent = hdfs_path.rsplit("/", 1)[0]
        if parent:
            self.mkdirs(parent)
        token = uuid.uuid4().hex
        remote_tmp = f"/tmp/sctp_ac07_ul_{token}"
        try:
            self._run(["docker", "cp", str(local_file), f"{self.container}:{remote_tmp}"])
            self.hdfs("-put", "-f", remote_tmp, hdfs_path)
        finally:
            self.hdfs("-rm", "-f", remote_tmp, check=False)

    def move(self, source: str, destination: str) -> None:
        """Move an HDFS path (used only for the documented archive step)."""
        parent = destination.rsplit("/", 1)[0]
        if parent:
            self.mkdirs(parent)
        self.hdfs("-mv", source, destination)

    def upload_directory_atomic(self, local_dir: Path, hdfs_dest: str) -> None:
        """Publish a local directory to a new HDFS path via staging + rename.

        The target must not already exist: callers decide explicitly whether to
        keep an identical product or archive-and-replace a differing one.
        """
        local_dir = Path(local_dir)
        if not local_dir.is_dir():
            raise NotADirectoryError(local_dir)
        parent = hdfs_dest.rsplit("/", 1)[0]
        staging_root = f"{parent}/_staging"
        token = uuid.uuid4().hex
        remote_local = f"/tmp/sctp_ac07_tree_{token}"
        hdfs_stage = f"{staging_root}/{token}"
        self._run(["docker", "cp", str(local_dir), f"{self.container}:{remote_local}"])
        script = (
            "set -e; "
            f"REMOTE={shlex.quote(remote_local)}; STAGE={shlex.quote(hdfs_stage)}; "
            f"DEST={shlex.quote(hdfs_dest)}; PARENT={shlex.quote(parent)}; "
            f"STAGING={shlex.quote(staging_root)}; FLAG=0; "
            "cleanup() { rm -rf \"$REMOTE\"; "
            "if [ \"$FLAG\" = \"1\" ]; then hdfs dfs -rm -r -f \"$STAGE\" >/dev/null 2>&1 || true; fi; }; "
            "trap cleanup EXIT; "
            "hdfs dfs -mkdir -p \"$PARENT\"; hdfs dfs -mkdir -p \"$STAGING\"; "
            "if hdfs dfs -test -e \"$DEST\"; then echo \"refusing overwrite: $DEST\" >&2; exit 17; fi; "
            "hdfs dfs -put \"$REMOTE\" \"$STAGE\"; FLAG=1; "
            "if hdfs dfs -test -e \"$DEST\"; then echo \"refusing overwrite: $DEST\" >&2; exit 17; fi; "
            "hdfs dfs -mv \"$STAGE\" \"$DEST\"; FLAG=0; "
            "hdfs dfs -rmdir \"$STAGING\" >/dev/null 2>&1 || true"
        )
        self._run(["docker", "exec", self.container, "sh", "-c", script])

    def upload_files_batch(self, local_dir: Path, hdfs_dir: str) -> None:
        """Upload all files in a local directory to one HDFS directory."""
        local_dir = Path(local_dir)
        if not local_dir.is_dir():
            raise NotADirectoryError(local_dir)
        token = uuid.uuid4().hex
        remote_local = f"/tmp/sctp_ac07_files_{token}"
        self._run(["docker", "cp", str(local_dir), f"{self.container}:{remote_local}"])
        script = (
            "set -e; "
            f"REMOTE={shlex.quote(remote_local)}; DEST={shlex.quote(hdfs_dir)}; "
            "cleanup() { rm -rf \"$REMOTE\"; }; trap cleanup EXIT; "
            "hdfs dfs -mkdir -p \"$DEST\"; "
            "for f in \"$REMOTE\"/*; do hdfs dfs -put -f \"$f\" \"$DEST\"/; done"
        )
        self._run(["docker", "exec", self.container, "sh", "-c", script])

    def fsck(self, path: str) -> str:
        """Run ``hdfs fsck`` and return combined output."""
        result = self._run(
            ["docker", "exec", self.container, "hdfs", "fsck", path],
            check=False,
        )
        return (result.stdout + result.stderr).strip()

    def checksum(self, path: str) -> str:
        """Run ``hdfs dfs -checksum`` and return stdout."""
        return self.hdfs("-checksum", path, check=False).stdout
