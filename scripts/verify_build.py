#!/usr/bin/env python3
"""Open the single-file build from disk and check it really works offline.

Loads dist/wasteflow.html over file:// (no server, no network), asserts the
rendered plan matches the Python engine, exercises the ledger verifier, and
fails on any console error.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.engine import WasteFlowEngine  # noqa: E402

CHROME = Path("/workspace/.cache/chrome/chrome-linux64/chrome")
APT_LIBS = [
    Path("/workspace/.cache/aptsys/lib"),
    Path("/workspace/.cache/aptsys/root/usr/lib/x86_64-linux-gnu"),
]


def main() -> int:
    engine = WasteFlowEngine()
    expected = engine.plan("gwangalli-banquet").impact.model_dump()

    env = dict(os.environ)
    extra = [str(p) for p in APT_LIBS if p.exists()]
    if extra:
        env["LD_LIBRARY_PATH"] = ":".join(extra + [env.get("LD_LIBRARY_PATH", "")])

    errors: list[str] = []
    with sync_playwright() as p:
        kwargs = {"env": env}
        if CHROME.exists():
            kwargs["executable_path"] = str(CHROME)
        browser = p.chromium.launch(**kwargs)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.on("console", lambda msg: errors.append(f"{msg.type}: {msg.text}")
                if msg.type == "error" else None)
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        page.goto((ROOT / "dist" / "wasteflow.html").as_uri(), wait_until="load")
        page.wait_for_selector("#itemRows tr", timeout=8000)
        rows = page.locator("#itemRows tr").count()
        impact = page.evaluate("WasteFlow.impact()")
        verified = page.evaluate("WasteFlow.verify()")
        scenarios = page.evaluate("DATA.scenarios.map((s) => s.id)")
        page.evaluate("WasteFlow.tab('ledger')")
        page.wait_for_timeout(250)
        page.screenshot(path=str(ROOT / "demo_assets" / "single-file.png"))
        browser.close()

    checks = {
        "14 rows rendered": rows == 14,
        "impact matches Python": impact == expected,
        "ledger verifies": verified is True,
        "3 scenarios": scenarios == ["donga-campus-lunch", "gwangalli-banquet", "haemaji-night-market"],
        "no console errors": not errors,
    }
    for name, ok in checks.items():
        print(("ok   " if ok else "FAIL ") + name)
    if impact != expected:
        for key, value in expected.items():
            if impact.get(key) != value:
                print(f"  impact.{key}: python={value} browser={impact.get(key)}")
    for error in errors:
        print(" ", error)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
