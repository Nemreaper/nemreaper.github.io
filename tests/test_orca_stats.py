"""Offline unit tests for Orca Discover stats.json integration (R8)."""

from __future__ import annotations

import copy
import http.client
import io
import json
import re
import subprocess
import sys
import urllib.error
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import catalog_schema as schema
import orca_stats
import pytest

SITE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SITE_ROOT / "scripts"

REALISTIC_STATS_PAYLOAD: dict[str, Any] = {
    "schemaVersion": 1,
    "generatedAt": "2026-12-29T02:17:36.022Z",
    "note": "Anonymous opt-in install counts only; real numbers are higher.",
    "plugins": {
        "nemreaper.nem-obsidian": {
            "installs": 22,
            "installs30d": 22,
        },
        "stablyai.orca-midnight-theme": {
            "installs": 16402,
            "installs30d": 10568,
        },
    },
}


class _FakeHttpResponse:
    """Minimal urllib response stub for offline mocked fetch tests."""

    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


class _CspHtmlAuditParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.violations: list[str] = []
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = {k.lower(): (v or "") for k, v in attrs}
        if tag == "style":
            self.violations.append("Inline <style> tag found")
        if tag == "script":
            self._in_script = True
            if not ad.get("src"):
                self.violations.append("Inline <script> without src found")
        for attr_name in ad:
            if attr_name.startswith("on"):
                self.violations.append(f"Inline event handler '{attr_name}' on <{tag}>")
            if attr_name == "style":
                self.violations.append(f"Inline style attribute on <{tag}>")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._in_script = False

    def handle_data(self, data: str) -> None:
        if self._in_script and data.strip():
            self.violations.append("Non-empty inline <script> body found")


def _run_offline_build(
    out_dir: Path,
    *,
    stats_file: Path | None = None,
    no_orca_stats: bool = False,
) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "-B", str(SCRIPTS_DIR / "build.py"), "--out", str(out_dir)]
    if no_orca_stats:
        cmd.append("--no-orca-stats")
    elif stats_file is not None:
        cmd.extend(["--orca-stats-file", str(stats_file)])
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def test_parse_realistic_orca_stats_payload() -> None:
    stats = orca_stats.parse_orca_stats(REALISTIC_STATS_PAYLOAD)
    assert stats.generated_at == "2026-12-29T02:17:36.022Z"
    assert "opt-in" in stats.note.lower()

    obs = stats.get("nemreaper.nem-obsidian")
    assert obs is not None
    assert obs.installs == 22
    assert obs.installs30d == 22
    assert obs.formatted_installs == "22"
    assert obs.discover_url == "https://orca.dev/plugins/nemreaper.nem-obsidian"

    top = stats.get("stablyai.orca-midnight-theme")
    assert top is not None
    assert top.formatted_installs == "16,402"
    assert top.formatted_installs30d == "10,568"

    # nemreaper.nem-voice absent in current live stats.json
    assert stats.get("nemreaper.nem-voice") is None
    assert stats.get(None) is None
    assert stats.get("") is None


def test_format_install_count_never_emits_nan_or_undefined() -> None:
    assert orca_stats.format_install_count(0) == "0"
    assert orca_stats.format_install_count(22) == "22"
    assert orca_stats.format_install_count(16402) == "16,402"
    for invalid in (None, True, False, -1, 1.5, float("nan"), "22", "NaN", "undefined", {}, []):
        formatted = orca_stats.format_install_count(invalid)
        assert formatted == ""
        assert "nan" not in formatted.lower()
        assert "undefined" not in formatted.lower()


def test_fetch_orca_stats_success_via_mocked_opener() -> None:
    captured: dict[str, Any] = {}

    def _fake_opener(req: Any, *, timeout: float) -> _FakeHttpResponse:
        captured["url"] = req.full_url
        captured["timeout"] = timeout
        return _FakeHttpResponse(json.dumps(REALISTIC_STATS_PAYLOAD).encode("utf-8"), status=200)

    stats = orca_stats.fetch_orca_stats(timeout=3.5, opener=_fake_opener)
    assert captured["url"] == "https://orca.dev/plugins/stats.json"
    assert captured["timeout"] == 3.5
    obs = stats.get("nemreaper.nem-obsidian")
    assert obs is not None
    assert obs.installs == 22
    assert stats.get("nemreaper.nem-voice") is None


def test_fetch_orca_stats_graceful_fallback_on_errors() -> None:
    # 1. HTTP 500 via HTTPError
    def _http_500(req: Any, *, timeout: float) -> Any:
        raise urllib.error.HTTPError(req.full_url, 500, "Server Error", {}, io.BytesIO(b""))

    assert orca_stats.fetch_orca_stats(opener=_http_500).plugins == {}

    # 2. Non-200 response status without raising
    def _http_503(_req: Any, *, timeout: float) -> _FakeHttpResponse:
        return _FakeHttpResponse(b'{"plugins": {"nemreaper.nem-obsidian": {"installs": 99}}}', status=503)

    assert orca_stats.fetch_orca_stats(opener=_http_503).plugins == {}

    # 3. Network failure via URLError
    def _network_err(_req: Any, *, timeout: float) -> Any:
        raise urllib.error.URLError("DNS lookup failed")

    assert orca_stats.fetch_orca_stats(opener=_network_err).plugins == {}

    # 4. TimeoutError
    def _timeout_err(_req: Any, *, timeout: float) -> Any:
        raise TimeoutError("timed out")

    assert orca_stats.fetch_orca_stats(opener=_timeout_err).plugins == {}

    # 5. Malformed JSON
    def _malformed_json(_req: Any, *, timeout: float) -> _FakeHttpResponse:
        return _FakeHttpResponse(b"{not valid json", status=200)

    assert orca_stats.fetch_orca_stats(opener=_malformed_json).plugins == {}

    # 6. Truncated HTTP response via http.client.IncompleteRead
    class _TruncatedResponse(_FakeHttpResponse):
        def read(self) -> bytes:
            raise http.client.IncompleteRead(b'{"plugins":', expected=1024)

    def _incomplete_read(_req: Any, *, timeout: float) -> _FakeHttpResponse:
        return _TruncatedResponse(b"", status=200)

    assert orca_stats.fetch_orca_stats(opener=_incomplete_read).plugins == {}

    # 7. Malformed HTTP status line via http.client.BadStatusLine
    def _bad_status_line(_req: Any, *, timeout: float) -> Any:
        raise http.client.BadStatusLine("MALFORMED")

    assert orca_stats.fetch_orca_stats(opener=_bad_status_line).plugins == {}

    # 8. Deeply nested JSON / RecursionError during decode
    def _recursion_err(_req: Any, *, timeout: float) -> Any:
        raise RecursionError("maximum recursion depth exceeded")

    assert orca_stats.fetch_orca_stats(opener=_recursion_err).plugins == {}

    # 9. Malformed schema / NaN / negative / bool fields
    bad_payload = {
        "plugins": {
            "nemreaper.nem-obsidian": {"installs": "NaN", "installs30d": None},
            "nemreaper.nem-voice": {"installs": -5},
            "nemreaper.bool-bug": {"installs": True},
        }
    }

    def _bad_schema(_req: Any, *, timeout: float) -> _FakeHttpResponse:
        return _FakeHttpResponse(json.dumps(bad_payload).encode("utf-8"), status=200)

    parsed_bad = orca_stats.fetch_orca_stats(opener=_bad_schema)
    assert parsed_bad.plugins == {}


def test_build_renders_obsidian_orca_stats_and_handles_absent_voice(tmp_path: Path) -> None:
    stats_file = tmp_path / "stats.json"
    stats_file.write_text(json.dumps(REALISTIC_STATS_PAYLOAD), encoding="utf-8")
    out_dir = tmp_path / "dist_obsidian_only"

    proc = _run_offline_build(out_dir, stats_file=stats_file)
    assert proc.returncode == 0, proc.stderr

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    tools_html = (out_dir / "tools" / "index.html").read_text(encoding="utf-8")
    obsidian_html = (out_dir / "tools" / "obsidian-orca" / "index.html").read_text(encoding="utf-8")
    voice_html = (out_dir / "tools" / "orca-voice" / "index.html").read_text(encoding="utf-8")

    # Obsidian Orca shows opt-in install count on cards and product page
    assert "22 Orca installs" in home_html
    assert "22 Orca installs" in tools_html
    assert "22 Orca installs (opt-in)" in obsidian_html
    assert 'href="https://orca.dev/plugins/nemreaper.nem-obsidian"' in obsidian_html
    assert "22 opt-in installs" in obsidian_html
    assert "22 in the last 30 days" in obsidian_html
    assert "anonymous opt-in telemetry only" in obsidian_html

    # Nem Voice is absent in stats.json: renders cleanly without badge, dead link, NaN, or undefined
    assert "badge-orca-stats" not in voice_html
    assert "orca.dev/plugins/nemreaper.nem-voice" not in voice_html
    for label, content in (
        ("obsidian-orca", obsidian_html),
        ("orca-voice", voice_html),
        ("tools", tools_html),
    ):
        assert "NaN" not in content, f"NaN leaked into {label}"
        assert "undefined" not in content, f"undefined leaked into {label}"
        auditor = _CspHtmlAuditParser()
        auditor.feed(content)
        assert not auditor.violations, f"CSP violations in {label}: {auditor.violations}"


def test_build_renders_nem_voice_stats_once_listed(tmp_path: Path) -> None:
    payload = copy.deepcopy(REALISTIC_STATS_PAYLOAD)
    payload["plugins"]["nemreaper.nem-voice"] = {
        "installs": 1450,
        "installs30d": 310,
    }
    stats_file = tmp_path / "stats_with_voice.json"
    stats_file.write_text(json.dumps(payload), encoding="utf-8")
    out_dir = tmp_path / "dist_with_voice"

    proc = _run_offline_build(out_dir, stats_file=stats_file)
    assert proc.returncode == 0, proc.stderr

    tools_html = (out_dir / "tools" / "index.html").read_text(encoding="utf-8")
    voice_html = (out_dir / "tools" / "orca-voice" / "index.html").read_text(encoding="utf-8")

    assert "1,450 Orca installs" in tools_html
    assert "1,450 Orca installs (opt-in)" in voice_html
    assert 'href="https://orca.dev/plugins/nemreaper.nem-voice"' in voice_html
    assert "1,450 opt-in installs" in voice_html
    assert "310 in the last 30 days" in voice_html
    assert "anonymous opt-in telemetry only" in voice_html

    auditor = _CspHtmlAuditParser()
    auditor.feed(voice_html)
    assert not auditor.violations, f"CSP violations on /tools/orca-voice/: {auditor.violations}"


def test_build_survives_malformed_stats_file_and_offline_flag(tmp_path: Path) -> None:
    bad_file = tmp_path / "broken_stats.json"
    bad_file.write_text("{corrupt json", encoding="utf-8")

    for label, kwargs in (
        ("malformed", {"stats_file": bad_file}),
        ("no_stats", {"no_orca_stats": True}),
    ):
        out_dir = tmp_path / f"dist_{label}"
        proc = _run_offline_build(out_dir, **kwargs)
        assert proc.returncode == 0, proc.stderr

        obsidian_html = (out_dir / "tools" / "obsidian-orca" / "index.html").read_text(encoding="utf-8")
        voice_html = (out_dir / "tools" / "orca-voice" / "index.html").read_text(encoding="utf-8")
        for page in (obsidian_html, voice_html):
            assert "badge-orca-stats" not in page
            assert "NaN" not in page
            assert "undefined" not in page


def test_schema_validates_orca_plugin_id() -> None:
    doc = json.loads((SITE_ROOT / "data" / "products.json").read_text(encoding="utf-8"))
    obs = next(p for p in doc["products"] if p["slug"] == "obsidian-orca")
    voice = next(p for p in doc["products"] if p["slug"] == "orca-voice")
    assert obs["orcaPluginId"] == "nemreaper.nem-obsidian"
    assert voice["orcaPluginId"] == "nemreaper.nem-voice"

    bad_doc = copy.deepcopy(doc)
    bad_obs = next(p for p in bad_doc["products"] if p["slug"] == "obsidian-orca")
    bad_obs["orcaPluginId"] = "Invalid Plugin ID"
    with pytest.raises(schema.CatalogValidationError, match="orcaPluginId"):
        schema.validate_products_document(bad_doc)


def test_guard_zero_curseforge_html_scraping() -> None:
    """Guard: never scrape curseforge.com HTML or query cfwidget in site scripts or browser JS."""
    forbidden = (
        re.compile(r"curseforge\.com", re.IGNORECASE),
        re.compile(r"cfwidget\.com", re.IGNORECASE),
    )
    targets = list((SITE_ROOT / "scripts").glob("*.py")) + list((SITE_ROOT / "assets" / "js").glob("*.js"))
    assert targets
    for path in targets:
        text = path.read_text(encoding="utf-8")
        for pattern in forbidden:
            assert not pattern.search(text), f"Forbidden CurseForge/cfwidget reference in {path.relative_to(SITE_ROOT)}"
