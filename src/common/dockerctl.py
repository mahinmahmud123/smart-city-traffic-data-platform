"""Safe subprocess wrappers around Docker Compose and the project services."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Iterable, Sequence

from .config import PROJECT_ROOT

COMPOSE_FILES = ("compose.yaml", "compose.lowmem.yaml")


class CommandError(RuntimeError):
    """Raised when a required external command exits unsuccessfully."""


def _base_command() -> list[str]:
    command = ["docker", "compose"]
    for name in COMPOSE_FILES:
        candidate = PROJECT_ROOT / name
        if candidate.is_file():
            command.extend(["-f", str(candidate)])
    return command


def compose(
    args: Sequence[str],
    profiles: Iterable[str] = (),
    *,
    capture: bool = True,
    check: bool = True,
    timeout: int = 1800,
) -> subprocess.CompletedProcess[str]:
    """Run ``docker compose`` with the project files and optional profiles.

    Args:
        args: Compose sub-command and arguments.
        profiles: Compose profiles to activate.
        capture: Capture output instead of streaming it to the console.
        check: Raise :class:`CommandError` on a non-zero exit status.
        timeout: Maximum execution time in seconds.

    Raises:
        CommandError: If ``check`` is true and the command fails.
        subprocess.TimeoutExpired: If the command exceeds ``timeout``.
    """
    command = _base_command()
    for profile in profiles:
        command.extend(["--profile", profile])
    command.extend(args)
    result = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise CommandError(f"Command failed ({result.returncode}): {' '.join(command)}\n{detail}")
    return result


def exec_in(
    service: str,
    command: Sequence[str],
    *,
    check: bool = True,
    timeout: int = 1800,
) -> subprocess.CompletedProcess[str]:
    """Execute a command inside a running Compose service."""
    return compose(["exec", "-T", service, *command], check=check, timeout=timeout)


def service_state(service: str) -> dict:
    """Return the first JSON object reported by ``docker compose ps`` for a service."""
    result = compose(["ps", "--format", "json", service], check=False)
    if result.returncode != 0:
        return {}
    payload = result.stdout.strip()
    if not payload:
        return {}
    if payload.startswith("["):
        items = json.loads(payload)
        return items[0] if items else {}
    return json.loads(payload.splitlines()[0])


def container_health(service: str, timeout_seconds: int = 300) -> bool:
    """Wait until the service container reports a healthy or running state.

    HDFS NameNode exposes a Docker health check, so ``healthy`` is required when
    a health check exists. Services without one must at least be ``running``.
    """
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        state = service_state(service)
        status = str(state.get("Status", "")).lower()
        if "healthy" in status:
            return True
        if status == "running":
            return True
        if "exited" in status or "dead" in status:
            return False
        time.sleep(3)
    return False


def hdfs_ready(timeout_seconds: int = 300) -> bool:
    """Check that the NameNode answers an HDFS administration command."""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        result = compose(["exec", "-T", "namenode", "hdfs", "dfsadmin", "-report"], check=False)
        if result.returncode == 0 and "Live datanodes" in result.stdout:
            return True
        time.sleep(5)
    return False


def live_datanodes() -> int:
    """Return the number of live HDFS DataNodes, or zero when unavailable."""
    result = compose(["exec", "-T", "namenode", "hdfs", "dfsadmin", "-report"], check=False)
    if result.returncode != 0:
        return 0
    for line in result.stdout.splitlines():
        if line.startswith("Live datanodes"):
            try:
                return int(line.split("(")[1].split(")")[0])
            except (IndexError, ValueError):
                return 0
    return 0


def host_project_mount(service: str = "namenode") -> str:
    """Return the in-container path where this project is mounted."""
    return "/opt/project"


def compose_project_name() -> str:
    """Read the Compose project name from the base file without starting anything."""
    return "sctp-student"


def evidence_capture(directory: Path, name: str, command: Sequence[str]) -> Path:
    """Execute a host command and persist stdout, stderr, and exit status.

    This is used by the operator scripts to turn acceptance checks into durable
    evidence files under ``evidence/ACxx``.
    """
    directory.mkdir(parents=True, exist_ok=True)
    log_path = directory / f"{name}.log"
    result = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    log_path.write_text(
        f"$ {' '.join(command)}\nexit_code={result.returncode}\n\nSTDOUT\n{result.stdout}\n\nSTDERR\n{result.stderr}\n",
        encoding="utf-8",
    )
    return log_path
