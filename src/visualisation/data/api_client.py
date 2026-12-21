"""Read-only HTTP client for the SCTP extension REST API (X03).

The original five dashboard pages do not depend on this client. Only the three
extension pages use it, and they render a clear offline message when the API
service at SCTP_API_URL / http://127.0.0.1:8000 is not running.
"""

from __future__ import annotations

import os
from typing import Any

import requests

DEFAULT_API_URL = "http://127.0.0.1:8000"
API_START_COMMAND = "powershell -NoProfile -ExecutionPolicy Bypass -File scripts\\104_start_api.ps1"


class ApiServiceError(RuntimeError):
    """Base error for REST API connectivity or response failures."""


class ApiUnavailableError(ApiServiceError):
    """Raised when the REST API service cannot be reached."""


class ApiResponseError(ApiServiceError):
    """Raised when the REST API returns a non-2xx structured error."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        super().__init__(message)


def api_base_url() -> str:
    return os.environ.get("SCTP_API_URL", DEFAULT_API_URL).rstrip("/")


def api_get(path: str, params: dict[str, Any] | None = None, timeout: float = 10.0) -> dict[str, Any]:
    base = api_base_url()
    if not path.startswith("/"):
        path = "/" + path
    url = base + path
    try:
        response = requests.get(url, params=params, timeout=timeout)
    except requests.RequestException as exc:
        raise ApiUnavailableError(f"REST API is not reachable at {base}: {exc}") from exc
    if response.status_code >= 400:
        message = response.text[:500]
        try:
            payload = response.json()
            error = payload.get("error") or {}
            message = error.get("message") or message
        except Exception:
            pass
        raise ApiResponseError(response.status_code, f"REST API GET {path} returned HTTP {response.status_code}: {message}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise ApiServiceError(f"REST API GET {path} did not return JSON") from exc
    if not isinstance(payload, dict):
        raise ApiServiceError(f"REST API GET {path} returned an unexpected JSON shape")
    return payload


def get_health(timeout: float = 3.0) -> dict[str, Any]:
    return api_get("/health", timeout=timeout)
