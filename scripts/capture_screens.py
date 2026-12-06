#!/usr/bin/env python3
"""Capture real 1920x1080 screenshots of the running dashboard.

Starts the static site on a local port, drives Chromium with Playwright, and
writes the frames that scripts/make_demo_video.py turns into the demo reel.
Also fails loudly on console errors, so a broken UI cannot reach the video.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
CHROME = Path("/workspace/.cache/chrome/chrome-linux64/chrome")
# The sandbox ships Chromium without its NSS/NSPR runtime libs in the default
# loader path; the cached apt tree has them. Prefer them when present.
APT_LIBS = [
    Path("/workspace/.cache/aptsys/lib"),
    Path("/workspace/.cache/aptsys/root/usr/lib/x86_64-linux-gnu"),
]
VIEWPORT = {"width": 1920, "height": 1080}


def serve(directory: Path):
    handler = partial(SimpleHTTPRequestHandler, directory=str(directory))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, httpd.server_address[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "demo_assets"))
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    if args.port:
        httpd = None
        port = args.port
    else:
        httpd, port = serve(WEB)

    shots: list[str] = []
    errors: list[str] = []
    try:
        env = dict(os.environ)
        extra = [str(path) for path in APT_LIBS if path.exists()]
        if extra:
            env["LD_LIBRARY_PATH"] = ":".join(extra + [env.get("LD_LIBRARY_PATH", "")])

        with sync_playwright() as p:
            browser = p.chromium.launch(
                env=env,
                executable_path=str(CHROME) if CHROME.exists() else None,
                args=["--force-color-profile=srgb", "--font-render-hinting=none"],
            )
            page = browser.new_page(viewport=VIEWPORT, device_scale_factor=1)
            page.on("console", lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
                    if msg.type in ("error",) else None)
            page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
            page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
            page.wait_for_selector("#itemRows tr", timeout=8000)
            page.wait_for_timeout(350)

            def shot(name: str) -> None:
                path = out / f"{name}.png"
                page.screenshot(path=str(path), full_page=False)
                shots.append(str(path))
                print("shot", path.name)

            shot("plan")

            page.click('#itemRows tr[data-id="chicken-curry"]')
            page.wait_for_timeout(320)
            shot("drawer-curry")
            page.keyboard.press("Escape")
            page.wait_for_timeout(260)

            page.click('#itemRows tr[data-id="sushi-platter"]')
            page.wait_for_timeout(320)
            shot("drawer-sushi")
            page.keyboard.press("Escape")
            page.wait_for_timeout(260)

            page.evaluate("WasteFlow.tab('routes')")
            page.wait_for_timeout(320)
            shot("routes")

            page.evaluate("WasteFlow.tab('impact')")
            page.wait_for_timeout(320)
            shot("impact")

            page.evaluate("WasteFlow.tab('ledger')")
            page.wait_for_timeout(320)
            shot("ledger")

            page.click("#tamperBtn")
            page.wait_for_timeout(260)
            shot("ledger-broken")
            page.click("#tamperBtn")
            page.wait_for_timeout(160)

            page.evaluate("WasteFlow.tab('method')")
            page.wait_for_timeout(320)
            shot("method")

            page.evaluate("WasteFlow.plan('donga-campus-lunch'); WasteFlow.tab('plan')")
            page.wait_for_timeout(420)
            shot("campus")

            page.evaluate("WasteFlow.plan('gwangalli-banquet')")
            page.wait_for_timeout(300)
            page.evaluate("WasteFlow.tab('plan')")
            page.wait_for_timeout(300)

            browser.close()
    finally:
        if httpd is not None:
            httpd.shutdown()

    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"{len(errors)} browser errors", file=sys.stderr)
        return 1
    print(f"{len(shots)} screenshots in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
