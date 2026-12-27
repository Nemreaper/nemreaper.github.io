#!/usr/bin/env python3
"""Local-only Playwright smoke test for /keybinds/ (not invoked in CI).

Serves built dist/ over local HTTP on 127.0.0.1, walks Steps 1-3 across both
desktop (1440x900) and mobile (390x844) viewports, and asserts:
  - 0 securitypolicyviolation events
  - 0 console errors and 0 page errors
  - 0 horizontal page overflow (scrollWidth <= clientWidth)
"""

from __future__ import annotations

import functools
import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = SITE_ROOT / "dist"


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


def _start_server(directory: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def _assert_no_overflow(page, label: str) -> None:
    dims = page.evaluate(
        "() => ({ scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth })"
    )
    assert dims["scrollWidth"] <= dims["clientWidth"], (
        f"Horizontal overflow at {label}: scrollWidth={dims['scrollWidth']} > clientWidth={dims['clientWidth']}"
    )


def _run_viewport_smoke(browser, base_url: str, viewport: dict[str, int], label: str) -> None:
    context = browser.new_context(viewport=viewport)
    page = context.new_page()

    csp_violations: list[str] = []
    console_errors: list[str] = []
    page_errors: list[str] = []

    page.add_init_script(
        """
        window.__cspViolations = [];
        document.addEventListener('securitypolicyviolation', (e) => {
          window.__cspViolations.push(e.violatedDirective + ': ' + e.blockedURI);
        });
        """
    )
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda err: page_errors.append(str(err)))

    page.goto(f"{base_url}/keybinds/", wait_until="networkidle")
    page.wait_for_selector("#kbClassGrid .kb-class-btn")
    _assert_no_overflow(page, f"{label} Step 1")

    # Step 1: Pick Mage / Arcane / PvP, side2 hardware, compact reach
    page.click('[data-class="mage"]')
    page.wait_for_selector('[data-spec="arcane"]')
    page.click('[data-spec="arcane"]')
    page.click('#kbModePvp')
    page.click('[data-hardware="side2"]')
    page.click('[data-reach="compact"]')
    page.click("#kbToStep2Btn")

    # Step 2 (HUD): Verify bars, zLeave default OFF, blocked Mage slot 66 -> 1 swap
    page.wait_for_selector("#kbBar1Grid .kb-slot-tile")
    assert page.is_checked("#kbToggleZLeave") is False
    _assert_no_overflow(page, f"{label} Step 2 HUD")

    # Blocked swap regression: Mage slot 66 (Cancel) -> slot 1
    page.click('#kbBar3Grid [data-slot-id="66"]')
    page.click("#kbSwapBtn")
    page.click('#kbBar1Grid [data-slot-id="1"]')
    page.wait_for_selector("#kbAlertBanner:not([hidden])")
    assert "Check A" in page.inner_text("#kbAlertBanner")

    # Test Rogue Stealth, Druid Forms, Skyriding, and Shaman/Warlock zLeave disabled
    page.click("#kbTabStep1")
    page.click('[data-class="rogue"]')
    page.click("#kbToStep2Btn")
    page.wait_for_selector('[data-bar1-page="stealth"]')
    page.click('[data-bar1-page="stealth"]')
    page.click('[data-bar1-page="skyriding"]')

    page.click("#kbTabStep1")
    page.click('[data-class="druid"]')
    page.click("#kbToStep2Btn")
    page.wait_for_selector('[data-bar1-page="form1"]')
    page.click('[data-bar1-page="form1"]')

    page.click("#kbTabStep1")
    page.click('[data-class="shaman"]')
    page.click("#kbToStep2Btn")
    assert page.is_disabled("#kbToggleZLeave") is True

    # Step 2 (Matrix): Toggle Matrix, verify "Applies to all 40 specs", Diffs Only
    page.click("#kbViewMatrixBtn")
    page.wait_for_selector("#kbMatrixBody tr")
    assert "Applies to all 40 specs" in (page.text_content("#kbGlobalBadge") or "")
    _assert_no_overflow(page, f"{label} Step 2 Matrix")
    page.click("#kbOnlyDiffsToggle")
    page.click("#kbOnlyDiffsToggle")

    # Step 3: Export, Cheat Sheet modal + Escape, JSON Preset import/reject, Reset Defaults
    page.click("#kbToStep3Btn")
    page.wait_for_selector("#kbExportText")
    export_val = page.input_value("#kbExportText")
    assert export_val.startswith("# Myslot")
    assert "# END OF MYSLOT" in export_val
    _assert_no_overflow(page, f"{label} Step 3 Export")

    page.click("#kbCheatSheetBtn")
    page.wait_for_selector("#kbModalBackdrop:not([hidden])")
    page.keyboard.press("Escape")
    assert page.is_hidden("#kbModalBackdrop")

    # JSON Preset validation (reject invalid, accept valid)
    page.click("#kbImportPresetBtn")
    page.wait_for_selector("#kbPresetImportArea")
    page.fill("#kbPresetImportArea", '{"schema":"nem-keybind-preset-v1"}')
    page.click("#kbPresetApplyBtn")
    page.wait_for_selector("#kbPresetImportError .kb-safety-err")

    valid_preset = {
        "schema": "nem-keybind-preset-v1",
        "activeClass": "hunter",
        "activeSpec": "marksmanship",
        "mode": "pvp",
        "hardware": "mmo_num",
        "reach": "standard",
        "includeSkyriding": True,
        "includeTrinket": True,
        "includeZLeave": False,
        "keyOverrides": {},
        "spellSwaps": {},
    }
    page.fill("#kbPresetImportArea", json.dumps(valid_preset))
    page.click("#kbPresetApplyBtn")
    page.wait_for_selector("#kbModalBackdrop[hidden]", state="attached")

    # Reset Defaults
    page.click("#kbResetAllBtn")

    csp_violations = page.evaluate("() => window.__cspViolations || []")
    context.close()

    assert not csp_violations, f"{label} CSP violations: {csp_violations}"
    assert not console_errors, f"{label} console errors: {console_errors}"
    assert not page_errors, f"{label} page errors: {page_errors}"


def main() -> int:
    if not (DIST_DIR / "keybinds" / "index.html").is_file():
        print("ERROR: dist/keybinds/index.html missing. Run 'python scripts/build.py' first.", file=sys.stderr)
        return 1

    httpd, port = _start_server(DIST_DIR)
    base_url = f"http://127.0.0.1:{port}"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                _run_viewport_smoke(browser, base_url, {"width": 1440, "height": 900}, "Desktop 1440x900")
                _run_viewport_smoke(browser, base_url, {"width": 390, "height": 844}, "Mobile 390x844")
            finally:
                browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    print("OK: Playwright smoke passed on Desktop (1440x900) and Mobile (390x844) with 0 CSP violations, 0 errors, 0 overflow.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
