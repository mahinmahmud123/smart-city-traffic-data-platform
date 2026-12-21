"""Capture primary, responsive and full-page evidence for the SCTP console redesign (X04 v2).

Uses a local headless Chrome/Edge over the Chrome DevTools Protocol (Tornado
websocket client, already installed with Streamlit). No extra packages.

Modes
-----
primary    8 pages at 1920x1080 -> evidence/extensions/X04/redesign_v2/<slug>.png
responsive 8 pages at 1600x900, 1366x768, 1280x720
           -> evidence/extensions/X04/redesign_v2/responsive/<slug>_<W>x<H>.png
quality    Quality & Performance full-page height capture + scrolled viewport segments
probe      ad-hoc capture + layout diagnostics at --width/--height/--pages

Every capture also records layout diagnostics (header clearance, horizontal
overflow, clipped text in cards, table wrappers, Plotly containers) so that
responsive behaviour can be verified programmatically as well as visually.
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
from datetime import datetime, timezone
from pathlib import Path

from tornado.websocket import websocket_connect

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8501/"
DEFAULT_BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

PAGES: list[tuple[str, str, str]] = [
    ("Overview", "overview", "Traffic trend & mobility insights"),
    ("Traffic Analytics", "traffic_analytics", "Temporal & filter workspace"),
    ("Streaming Analytics", "streaming_analytics", "Five-minute window analytics"),
    ("Data Products", "data_products", "Official T07 product cards"),
    ("Quality & Performance", "quality_performance", "Source reconciliation"),
    ("Mobility Graph Analytics", "mobility_graph_analytics", "Interactive zone mobility graph"),
    ("Semantic Data Discovery", "semantic_data_discovery", "Enterprise semantic search"),
    ("API Explorer", "api_explorer", "Endpoint catalogue"),
]
PAGE_BY_NAME = {name: (slug, wait) for name, slug, wait in PAGES}

RESPONSIVE_VIEWPORTS = [(1600, 900), (1366, 768), (1280, 720)]
PRIMARY_VIEWPORT = (1920, 1080)

PROBE_JS = r"""
(() => {
  const vw = window.innerWidth, vh = window.innerHeight;
  const header = document.querySelector('header[data-testid="stHeader"]');
  const main = document.querySelector('section[data-testid="stMain"]');
  const round = (n) => Math.round(n * 10) / 10;
  const rect = (el) => {
    const b = el.getBoundingClientRect();
    return {x: round(b.x), y: round(b.y), w: round(b.width), h: round(b.height), right: round(b.right), bottom: round(b.bottom)};
  };
  const headerBottom = header ? round(header.getBoundingClientRect().bottom) : 0;
  const topbar = document.querySelector('.sctp-topbar');
  const topbarRect = topbar ? rect(topbar) : null;

  // Text clipping inside discrete cards: compare each text node's client rects
  // with the card border box. Decorative pseudo-elements are not text nodes.
  const clipped = [];
  const cardSelector = '.sctp-kpi, .sctp-product-card, .sctp-status-card, .sctp-rule, .sctp-info-card, .sctp-arch-card, .sctp-snapshot, .sctp-hud-chip, .sctp-endpoint-card, .sctp-nav-item';
  document.querySelectorAll(cardSelector).forEach((card) => {
    const cb = card.getBoundingClientRect();
    if (cb.width < 2 || cb.height < 2) return;
    const hits = [];
    const walker = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const text = (node.textContent || '').trim();
      if (!text) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const b of range.getClientRects()) {
        if (b.width < 1 || b.height < 1) continue;
        const overR = b.right - cb.right, overL = cb.left - b.left, overB = b.bottom - cb.bottom;
        if (overR > 1.5 || overL > 1.5 || overB > 1.5) {
          hits.push({text: text.slice(0, 48), overR: round(overR), overL: round(overL), overB: round(overB)});
          break;
        }
      }
      if (hits.length >= 3) break;
    }
    if (hits.length) {
      clipped.push({cls: String(card.className || '').split(/\s+/).slice(0, 3).join(' '), hits});
    }
  });

  // Elements whose border box protrudes beyond the viewport horizontally.
  const offscreen = [];
  document.querySelectorAll('.sctp-topbar, .sctp-panel, .sctp-kpi, .sctp-product-card, .sctp-snapshot, .sctp-table-wrap, .sctp-chart, .sctp-status-card, .sctp-rule, .sctp-info-card, .sctp-arch-card').forEach((el) => {
    const b = el.getBoundingClientRect();
    if (b.width < 2 || b.height < 2) return;
    if (b.right > vw + 1.5 || b.left < -1.5) {
      offscreen.push({cls: String(el.className || '').split(/\s+/).slice(0, 3).join(' '), left: round(b.left), right: round(b.right)});
    }
  });

  const tables = [...document.querySelectorAll('.sctp-table-wrap')].map((el) => ({
    label: (el.closest('.sctp-panel')?.querySelector('.sctp-panel-title, .sctp-panel-kicker')?.textContent || '').trim().slice(0, 60),
    sw: el.scrollWidth, cw: el.clientWidth, overflow: el.scrollWidth - el.clientWidth, rect: rect(el),
  }));
  const plots = [...document.querySelectorAll('.js-plotly-plot')].map((el) => ({rect: rect(el), sw: el.scrollWidth, cw: el.clientWidth}));

  // Topbar internals: does any child protrude past the topbar's right edge?
  let topbarOverflow = null;
  if (topbar) {
    const tb = topbar.getBoundingClientRect();
    let maxR = 0, minL = 1e9, maxB = 0;
    topbar.querySelectorAll('*').forEach((e) => {
      const b = e.getBoundingClientRect();
      if (b.width < 2 || b.height < 2) return;
      maxR = Math.max(maxR, b.right); minL = Math.min(minL, b.left); maxB = Math.max(maxB, b.bottom);
    });
    topbarOverflow = {sw: topbar.scrollWidth, cw: topbar.clientWidth, maxChildRight: round(maxR), minChildLeft: round(minL), maxChildBottom: round(maxB), rectRight: round(tb.right), rectLeft: round(tb.left)};
  }

  return JSON.stringify({
    vw, vh, headerBottom,
    topbarRect,
    topbarClear: topbar ? (topbarRect.y >= headerBottom - 1) : null,
    topbarOverflow,
    docOverflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    mainOverflowX: main ? main.scrollWidth - main.clientWidth : null,
    mainScrollH: main ? main.scrollHeight : null,
    mainClientH: main ? main.clientHeight : null,
    mainScrollTop: main ? main.scrollTop : null,
    clipped, offscreen, tables, plots,
  });
})()
"""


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


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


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

    async def evaluate(self, expression: str):
        result = await self.send("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
        if "exceptionDetails" in result:
            raise RuntimeError(f"JS exception: {result['exceptionDetails']}")
        return result.get("result", {}).get("value")


class BrowserSession:
    """Headless Chrome with a single page target, reusable across navigations."""

    def __init__(self, browser_path: Path, width: int, height: int) -> None:
        self.browser_path = browser_path
        self.width = width
        self.height = height
        self.process: subprocess.Popen | None = None
        self.profile: str | None = None
        self.websocket = None
        self.client: CDPClient | None = None

    async def __aenter__(self) -> "BrowserSession":
        port = free_port()
        self.profile = tempfile.mkdtemp(prefix="sctp-cdp-")
        command = [
            str(self.browser_path),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-extensions",
            "--force-device-scale-factor=1",
            f"--window-size={self.width},{self.height}",
            f"--user-data-dir={self.profile}",
            f"--remote-debugging-port={port}",
            "about:blank",
        ]
        self.process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        targets: list[dict] = []
        for _ in range(80):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as response:
                    targets = json.loads(response.read().decode("utf-8"))
                    if any(item.get("type") == "page" for item in targets):
                        break
            except Exception:
                pass
            await asyncio.sleep(0.5)
        page_target = next(item for item in targets if item.get("type") == "page")
        self.websocket = await websocket_connect(page_target["webSocketDebuggerUrl"], max_message_size=100 * 1024 * 1024)
        self.client = CDPClient(self.websocket)
        await self.client.send("Page.enable")
        await self.client.send("Runtime.enable")
        await self.set_viewport(self.width, self.height)
        return self

    async def __aexit__(self, *exc) -> None:
        try:
            if self.websocket is not None:
                self.websocket.close()
        finally:
            if self.process is not None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except Exception:
                    self.process.kill()
            if self.profile:
                shutil.rmtree(self.profile, ignore_errors=True)

    async def set_viewport(self, width: int, height: int) -> None:
        await self.client.send("Emulation.setDeviceMetricsOverride", {
            "width": width, "height": height, "deviceScaleFactor": 1, "mobile": False,
        })

    async def navigate(self, url: str, wait_text: str, timeout: float = 120.0, pre_wait: float = 1.0) -> str:
        old_marker = f"data-sctp-old-marker-{time.time_ns()}"
        try:
            await self.client.evaluate(f"document.documentElement && (document.documentElement.setAttribute('{old_marker}', '1'), true)")
        except Exception:
            pass
        await self.client.send("Page.navigate", {"url": url})
        await asyncio.sleep(pre_wait)
        deadline = time.monotonic() + timeout
        last_text = ""
        while time.monotonic() < deadline:
            try:
                state = await self.client.evaluate(
                    "JSON.stringify({href: location.href, ready: document.readyState, stale: document.documentElement ? document.documentElement.hasAttribute('%s') : true, text: document.body ? document.body.innerText : ''})" % old_marker
                )
                info = json.loads(state)
                last_text = info.get("text") or ""
                requested = urllib.parse.unquote(url.split("?", 1)[1]) if "?" in url else ""
                if not info.get("stale") and requested in urllib.parse.unquote(info.get("href", "")) and wait_text in last_text:
                    return last_text
            except Exception:
                pass
            await asyncio.sleep(0.8)
        raise TimeoutError(
            f"Expected text not found within {timeout:.0f}s: {wait_text!r}. Rendered text ended with: {last_text[-400:]!r}"
        )

    async def evaluate(self, expression: str):
        return await self.client.evaluate(expression)

    async def wait_stable(self, settle: float, max_wait: float = 25.0) -> None:
        """Wait for Plotly charts and main scroll height to stop changing."""
        await asyncio.sleep(settle)
        deadline = time.monotonic() + max_wait
        last = None
        stable = 0
        while time.monotonic() < deadline:
            signature = await self.evaluate(
                "JSON.stringify([document.querySelectorAll('.js-plotly-plot').length, "
                "(() => { const m = document.querySelector('section[data-testid=\"stMain\"]'); "
                "return m ? m.scrollHeight : 0; })()])"
            )
            if signature == last:
                stable += 1
                if stable >= 2:
                    return
            else:
                stable = 0
                last = signature
            await asyncio.sleep(1.0)

    async def probe(self) -> dict:
        raw = await self.client.evaluate(PROBE_JS)
        return json.loads(raw)

    async def screenshot(self, output: Path, beyond_viewport: bool = False, clip: dict | None = None) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        params: dict = {"format": "png", "fromSurface": True, "captureBeyondViewport": beyond_viewport}
        if clip is not None:
            params["clip"] = clip
        shot = await self.client.send("Page.captureScreenshot", params)
        output.write_bytes(base64.b64decode(shot["data"]))


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def page_url(name: str) -> str:
    return BASE_URL + "?page=" + urllib.parse.quote(name)


def png_size(path: Path) -> tuple[int, int] | None:
    data = path.read_bytes()[:24]
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    return width, height


def summarize_probe(probe: dict) -> dict:
    """Compact copy for logs (the full probe is persisted as JSON)."""
    return {
        "topbarClear": probe.get("topbarClear"),
        "topbarRect": probe.get("topbarRect"),
        "docOverflowX": probe.get("docOverflowX"),
        "mainOverflowX": probe.get("mainOverflowX"),
        "clippedCards": len(probe.get("clipped") or []),
        "offscreenElements": len(probe.get("offscreen") or []),
        "tablesOverflowing": [
            {"label": t.get("label"), "overflow": t.get("overflow")}
            for t in (probe.get("tables") or []) if (t.get("overflow") or 0) > 1
        ],
        "plotCount": len(probe.get("plots") or []),
        "mainScrollH": probe.get("mainScrollH"),
    }


async def capture_pages(browser_path: Path, width: int, height: int, pages: list[tuple[str, str, str]], outdir: Path,
                        settle: float, diagnostics_path: Path, name_suffix: str = "",
                        scroll_ys: list[int] | None = None) -> list[dict]:
    results: list[dict] = []
    async with BrowserSession(browser_path, width, height) as session:
        for page_name, slug, wait_text in pages:
            url = page_url(page_name)
            await session.navigate(url, wait_text, pre_wait=1.0)
            await session.wait_stable(settle)
            probe = await session.probe()
            filename = f"{slug}{name_suffix}.png"
            output = outdir / filename
            await session.screenshot(output)
            size = png_size(output)
            entry = {
                "page": page_name,
                "slug": slug,
                "viewport": f"{width}x{height}",
                "url": url,
                "output": str(output.relative_to(ROOT)).replace("\\", "/"),
                "bytes": output.stat().st_size,
                "png_size": list(size) if size else None,
                "captured_at_utc": utc_now(),
                "probe": probe,
            }
            if scroll_ys:
                entry["scroll_captures"] = []
                for position in scroll_ys:
                    await session.evaluate(
                        "(() => { const m = document.querySelector('section[data-testid=\"stMain\"]'); if (m) { m.scrollTop = %d; } return m ? m.scrollTop : null; })()" % position
                    )
                    await asyncio.sleep(1.0)
                    actual = await session.evaluate(
                        "(() => { const m = document.querySelector('section[data-testid=\"stMain\"]'); return m ? Math.round(m.scrollTop) : null; })()"
                    )
                    scroll_output = outdir / f"{slug}{name_suffix}_y{position}.png"
                    await session.screenshot(scroll_output)
                    entry["scroll_captures"].append({
                        "requested_scroll_y": position,
                        "actual_scroll_y": actual,
                        "output": str(scroll_output.relative_to(ROOT)).replace("\\", "/"),
                        "bytes": scroll_output.stat().st_size,
                    })
                await session.evaluate(
                    "(() => { const m = document.querySelector('section[data-testid=\"stMain\"]'); if (m) { m.scrollTop = 0; } return true; })()"
                )
                await asyncio.sleep(0.6)
            results.append(entry)
            print(json.dumps({"page": page_name, "viewport": f"{width}x{height}", "bytes": entry["bytes"], **summarize_probe(probe)}))
            diagnostics_path.parent.mkdir(parents=True, exist_ok=True)
            diagnostics_path.write_text(json.dumps({"generated_at_utc": utc_now(), "results": results}, indent=2), encoding="utf-8")
    return results


async def mode_primary(browser_path: Path, settle: float) -> None:
    outdir = ROOT / "evidence/extensions/X04/redesign_v2"
    diag = outdir / "probes" / "primary_1920x1080.json"
    results = await capture_pages(browser_path, *PRIMARY_VIEWPORT, PAGES, outdir, settle, diag)
    print(f"PRIMARY_DONE {len(results)} captures -> {outdir}")


async def mode_responsive(browser_path: Path, settle: float) -> None:
    outdir = ROOT / "evidence/extensions/X04/redesign_v2/responsive"
    all_results: list[dict] = []
    for width, height in RESPONSIVE_VIEWPORTS:
        diag = outdir / f"probes_{width}x{height}.json"
        results = await capture_pages(browser_path, width, height, PAGES, outdir, settle, diag, name_suffix=f"_{width}x{height}")
        all_results.extend(results)
    (outdir / "probes_all.json").write_text(json.dumps({"generated_at_utc": utc_now(), "results": all_results}, indent=2), encoding="utf-8")
    print(f"RESPONSIVE_DONE {len(all_results)} captures -> {outdir}")


async def mode_probe(browser_path: Path, width: int, height: int, pages: list[tuple[str, str, str]], outdir: Path, settle: float,
                     scroll_ys: list[int] | None = None) -> None:
    diag = outdir / f"probe_{width}x{height}.json"
    results = await capture_pages(browser_path, width, height, pages, outdir, settle, diag, name_suffix=f"_{width}x{height}",
                                  scroll_ys=scroll_ys)
    print(json.dumps([summarize_probe(r["probe"]) for r in results], indent=2))


async def mode_quality(browser_path: Path, settle: float) -> None:
    outdir = ROOT / "evidence/extensions/X04/redesign_v2"
    width, height = PRIMARY_VIEWPORT
    slug, wait_text = PAGE_BY_NAME["Quality & Performance"]
    meta: dict = {"generated_at_utc": utc_now(), "viewport": f"{width}x{height}", "files": []}

    async with BrowserSession(browser_path, width, height) as session:
        await session.navigate(page_url("Quality & Performance"), wait_text)
        await session.wait_stable(settle, max_wait=45.0)
        probe_top = await session.probe()
        natural_scroll = int(probe_top.get("mainScrollH") or height)

        # Full-page capture: temporarily grow the real viewport to the scroll height
        # so Streamlit's internal scroll container (section[data-testid="stMain"])
        # lays out the entire page at once.
        full_height = min(max(natural_scroll + 24, height), 9000)
        await session.set_viewport(width, full_height)
        await asyncio.sleep(2.0)
        grown_scroll = await session.evaluate(
            "(() => { const m = document.querySelector('section[data-testid=\"stMain\"]'); return m ? m.scrollHeight : 0; })()"
        )
        grown_scroll = int(grown_scroll or full_height)
        if grown_scroll > full_height:
            full_height = min(grown_scroll + 24, 9000)
            await session.set_viewport(width, full_height)
            await asyncio.sleep(1.5)
        full_path = outdir / "quality_performance_full.png"
        await session.screenshot(full_path)
        full_probe = await session.evaluate(PROBE_JS)
        meta["natural_scroll_height"] = natural_scroll
        meta["full_height"] = full_height
        meta["files"].append({"file": "quality_performance_full.png", "mode": "full-page (viewport grown to page height)",
                              "png_size": list(png_size(full_path)), "bytes": full_path.stat().st_size, "scroll_height": grown_scroll})

        # Restore the 1920x1080 viewport and capture the page at successive scroll
        # positions inside the real Streamlit scroll container.
        await session.set_viewport(width, height)
        await asyncio.sleep(1.5)
        restored_scroll = int(await session.evaluate(
            "(() => { const m = document.querySelector('section[data-testid=\"stMain\"]'); return m ? m.scrollHeight : 0; })()"
        ) or natural_scroll)
        max_scroll = max(restored_scroll - height, 0)
        positions: list[int] = []
        step = 800
        y = 0
        while y < max_scroll:
            positions.append(y)
            y += step
        positions.append(max_scroll)
        positions = sorted(set(positions))
        meta["restored_scroll_height"] = restored_scroll
        meta["scroll_positions"] = positions
        for index, pos in enumerate(positions, start=1):
            await session.evaluate(
                "(() => { const m = document.querySelector('section[data-testid=\"stMain\"]'); if (m) { m.scrollTop = %d; } return m ? m.scrollTop : null; })()" % pos
            )
            await asyncio.sleep(1.2)
            actual = await session.evaluate(
                "(() => { const m = document.querySelector('section[data-testid=\"stMain\"]'); return m ? m.scrollTop : null; })()"
            )
            seg_path = outdir / f"quality_performance_scroll_{index}.png"
            await session.screenshot(seg_path)
            meta["files"].append({"file": seg_path.name, "mode": "viewport scrolled", "requested_scrollTop": pos,
                                  "actual_scrollTop": actual, "png_size": list(png_size(seg_path)), "bytes": seg_path.stat().st_size})
        await session.evaluate(
            "(() => { const m = document.querySelector('section[data-testid=\"stMain\"]'); if (m) { m.scrollTop = 0; } return true; })()"
        )
        meta["top_probe_summary"] = summarize_probe(json.loads(full_probe))
    (outdir / "quality_performance_full.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps(meta, indent=2))


async def main_async(args: argparse.Namespace) -> None:
    browser = find_browser(args.browser)
    if args.mode == "primary":
        await mode_primary(browser, args.settle)
    elif args.mode == "responsive":
        await mode_responsive(browser, args.settle)
    elif args.mode == "quality":
        await mode_quality(browser, args.settle)
    elif args.mode == "probe":
        selected = [p for p in PAGES if not args.pages or p[0] in args.pages or p[1] in args.pages]
        if not selected:
            raise SystemExit(f"No matching pages for --pages={args.pages!r}")
        outdir = Path(args.outdir)
        if not outdir.is_absolute():
            outdir = ROOT / outdir
        scroll_ys = [int(v) for v in args.scroll_ys.split(",") if v.strip()] if args.scroll_ys else None
        await mode_probe(browser, args.width, args.height, selected, outdir, args.settle, scroll_ys=scroll_ys)
    else:
        raise SystemExit(f"Unknown mode: {args.mode}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["primary", "responsive", "quality", "probe"], required=True)
    parser.add_argument("--browser", default=None)
    parser.add_argument("--width", type=int, default=1366)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--pages", default=None, help="Comma-separated page names or slugs (probe mode)")
    parser.add_argument("--outdir", default="evidence/extensions/X04/redesign_v2/responsive")
    parser.add_argument("--settle", type=float, default=4.0)
    parser.add_argument("--scroll-ys", default="", help="Comma-separated stMain scrollTop positions to capture in probe mode")
    args = parser.parse_args(argv)
    if args.pages:
        args.pages = [p.strip() for p in args.pages.split(",") if p.strip()]
    asyncio.run(main_async(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
