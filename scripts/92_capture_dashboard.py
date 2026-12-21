"""Capture a real screenshot of a running SCTP dashboard page via Chrome/Edge CDP.

No Python browser automation package is required: the script starts a local
headless Chrome/Edge with remote debugging enabled and speaks the Chrome
DevTools Protocol over the Tornado WebSocket client already installed with
Streamlit. It waits until the page shows the expected rendered text, waits a
short settle period for Plotly charts, then writes a PNG screenshot.

Example:
    python scripts/92_capture_dashboard.py --url http://127.0.0.1:8501/ \
        --wait-text "Sources and ingestion coverage" --output evidence/AC09/dashboard.png
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

from tornado.websocket import websocket_connect

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def find_browser(explicit: str | None) -> Path:
    candidates = [explicit] if explicit else []
    candidates.extend(DEFAULT_BROWSERS)
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    for name in ("chrome", "msedge", "chromium"):
        resolved = shutil.which(name)
        if resolved:
            return Path(resolved)
    raise RuntimeError("No Chrome/Edge/Chromium executable found for screenshot capture.")


class CDPClient:
    def __init__(self, websocket) -> None:
        self.websocket = websocket
        self.next_id = 0

    async def send(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        message_id = self.next_id
        await self.websocket.write_message(json.dumps({"id": message_id, "method": method, "params": params or {}}))
        while True:
            raw = await self.websocket.read_message()
            if raw is None:
                raise RuntimeError("Chrome DevTools websocket closed unexpectedly.")
            payload = json.loads(raw)
            if payload.get("id") == message_id:
                if "error" in payload:
                    raise RuntimeError(f"CDP error for {method}: {payload['error']}")
                return payload.get("result", {})


async def wait_for_page(client: CDPClient, wait_text: str, timeout: float) -> str:
    deadline = time.monotonic() + timeout
    last_text = ""
    while time.monotonic() < deadline:
        result = await client.send(
            "Runtime.evaluate",
            {"expression": "document.body ? document.body.innerText : ''", "returnByValue": True},
        )
        last_text = result.get("result", {}).get("value") or ""
        if wait_text in last_text:
            return last_text
        await asyncio.sleep(1.0)
    raise TimeoutError(
        f"Expected text not found within {timeout:.0f}s: {wait_text!r}. "
        f"Rendered text ended with: {last_text[-500:]!r}"
    )


async def capture(args: argparse.Namespace) -> None:
    browser = find_browser(args.browser)
    port = free_port()
    profile = tempfile.mkdtemp(prefix="sctp-cdp-")
    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        "--force-device-scale-factor=1",
        f"--window-size={args.width},{args.height}",
        f"--user-data-dir={profile}",
        f"--remote-debugging-port={port}",
        "about:blank",
    ]
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        targets: list[dict] = []
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as response:
                    targets = json.loads(response.read().decode("utf-8"))
                    if targets:
                        break
            except Exception:
                await asyncio.sleep(0.5)
        if not targets:
            raise RuntimeError("Chrome DevTools endpoint did not become available.")
        page_target = next(item for item in targets if item.get("type") == "page")
        websocket = await websocket_connect(
            page_target["webSocketDebuggerUrl"], max_message_size=100 * 1024 * 1024
        )
        try:
            client = CDPClient(websocket)
            await client.send("Page.enable")
            await client.send("Runtime.enable")
            await client.send("Emulation.setDeviceMetricsOverride", {
                "width": args.width, "height": args.height, "deviceScaleFactor": 1, "mobile": False,
            })
            await client.send("Page.navigate", {"url": args.url})
            rendered = await wait_for_page(client, args.wait_text, args.timeout)
            await asyncio.sleep(args.settle)
            metrics = await client.send("Page.getLayoutMetrics")
            content = metrics.get("cssContentSize") or metrics.get("contentSize") or {
                "width": args.width, "height": args.height,
            }
            width = max(int(content.get("width", args.width)), args.width)
            height = max(int(content.get("height", args.height)), args.height)
            if args.viewport_only:
                height = args.height
            height = min(height, args.max_height)
            if args.viewport_only:
                screenshot_params = {
                    "format": "png",
                    "fromSurface": True,
                    "captureBeyondViewport": False,
                }
            else:
                screenshot_params = {
                    "format": "png",
                    "fromSurface": True,
                    "captureBeyondViewport": True,
                    "clip": {"x": 0, "y": 0, "width": width, "height": height, "scale": 1},
                }
            screenshot = await client.send("Page.captureScreenshot", screenshot_params)
            output.write_bytes(base64.b64decode(screenshot["data"]))
            print(json.dumps({
                "url": args.url,
                "output": str(output),
                "width": width,
                "height": height,
                "wait_text": args.wait_text,
                "wait_text_present": args.wait_text in rendered,
                "bytes": output.stat().st_size,
            }, indent=2))
        finally:
            websocket.close()
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except Exception:
            process.kill()
        shutil.rmtree(profile, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture a real dashboard screenshot via Chrome/Edge CDP.")
    parser.add_argument("--url", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--wait-text", required=True, help="Visible page text to wait for before capture")
    parser.add_argument("--browser", default=None)
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=1200)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--settle", type=float, default=5.0)
    parser.add_argument("--max-height", type=int, default=9000)
    parser.add_argument("--viewport-only", action="store_true")
    args = parser.parse_args(argv)
    if not Path(args.output).is_absolute():
        args.output = str(ROOT / args.output)
    asyncio.run(capture(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
