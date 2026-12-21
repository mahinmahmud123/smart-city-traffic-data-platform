"""Minimal HDFS transfer helpers for the host-side streaming tools.

The host has no Hadoop client, so files are moved through the running NameNode
container's ``hdfs dfs`` CLI. Only paths explicitly passed by the caller are
touched; persistent HDFS data and Docker volumes are never removed.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import uuid
from pathlib import Path


def _run(command: list[str], check: bool = True) -> subprocess.CompletedProcess[bytes]:
    """Run a command with byte capture and optional failure propagation."""
    completed = subprocess.run(command, capture_output=True, check=False)
    if check and completed.returncode != 0:
        stderr = completed.stderr.decode("utf-8", errors="replace")
        stdout = completed.stdout.decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout: {stdout}\nstderr: {stderr}"
        )
    return completed


def export_hdfs_dir(
    hdfs_path: str,
    local_dir: Path,
    container: str = "sctp-student-namenode-1",
) -> Path:
    """Copy an HDFS directory to a host directory for local Parquet reading.

    The container temporary directory is recreated, and the host target
    directory is reused. No HDFS source path is modified or deleted.
    """
    local_dir = Path(local_dir)
    if local_dir.exists():
        shutil.rmtree(local_dir)
    local_dir.mkdir(parents=True, exist_ok=True)
    remote_tmp = "/tmp/sctp_streaming_export"
    _run(["docker", "exec", container, "rm", "-rf", remote_tmp])
    _run(["docker", "exec", container, "hdfs", "dfs", "-get", hdfs_path, remote_tmp])
    _run(["docker", "cp", f"{container}:{remote_tmp}/.", str(local_dir)])
    return local_dir


def upload_file_to_hdfs(
    local_file: Path,
    hdfs_dir: str,
    container: str = "sctp-student-namenode-1",
    hdfs_filename: str | None = None,
) -> str:
    """Upload one local file into an HDFS directory and return its HDFS URI."""
    local_file = Path(local_file)
    if not local_file.is_file():
        raise FileNotFoundError(local_file)
    filename = hdfs_filename or local_file.name
    remote_tmp = f"/tmp/sctp_streaming_upload_{uuid.uuid4().hex}"
    _run(["docker", "exec", container, "hdfs", "dfs", "-mkdir", "-p", hdfs_dir])
    _run(["docker", "cp", str(local_file), f"{container}:{remote_tmp}"])
    _run(["docker", "exec", container, "hdfs", "dfs", "-put", "-f", remote_tmp, f"{hdfs_dir}/{filename}"])
    return f"{hdfs_dir.rstrip('/')}/{filename}"


def hdfs_file_sha256(
    hdfs_path: str,
    local_dir: Path,
    container: str = "sctp-student-namenode-1",
) -> tuple[Path, str, int]:
    """Download one HDFS file and return its local path, SHA-256, and size."""
    local_dir = Path(local_dir)
    local_dir.mkdir(parents=True, exist_ok=True)
    remote_tmp = f"/tmp/sctp_streaming_readback_{uuid.uuid4().hex}"
    _run(["docker", "exec", container, "hdfs", "dfs", "-get", hdfs_path, remote_tmp])
    target = local_dir / Path(hdfs_path).name
    _run(["docker", "cp", f"{container}:{remote_tmp}", str(target)])
    _run(["docker", "exec", container, "rm", "-f", remote_tmp])
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    return target, digest, target.stat().st_size
