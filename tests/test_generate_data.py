"""Unit tests for scripts/generate_data.py via the GitHubSource adapter seam."""

from __future__ import annotations

import copy
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import generate_data as gen
import pytest

SITE_ROOT = Path(__file__).resolve().parent.parent


class FakeGitHubSource:
    """In-memory dict-backed GitHubSource for deterministic unit testing."""

    def __init__(
        self,
        json_map: dict[str, Any] | None = None,
        text_map: dict[tuple[str, str, str], str] | None = None,
        delays: dict[str, float] | None = None,
    ) -> None:
        self.json_map = dict(json_map or {})
        self.text_map = dict(text_map or {})
        self.delays = dict(delays or {})

    def fetch_json(self, endpoint: str) -> Any:
        if endpoint in self.delays:
            time.sleep(self.delays[endpoint])
        if endpoint not in self.json_map:
            raise gen.DataGenerationError(f"HTTP 404 for '{endpoint}'")
        val = self.json_map[endpoint]
        if isinstance(val, Exception):
            raise val
        return copy.deepcopy(val)

    def fetch_text(self, owner: str, repo: str, path: str) -> str:
        key = (owner, repo, path)
        if key not in self.text_map:
            raise gen.DataGenerationError(f"Missing file {owner}/{repo}/{path}")
        val = self.text_map[key]
        if isinstance(val, Exception):
            raise val
        return val


def test_parse_toc_headers() -> None:
    toc = (
        "## Interface: 120200, 120107, 120001\n"
        "## Title: Nem: Sample Addon\n"
        "## Version: 12.1.5\n"
        "# Regular comment line\n"
        "Core.lua\n"
    )
    headers = gen.parse_toc_headers(toc)
    assert headers == {
        "Interface": "120200, 120107, 120001",
        "Title": "Nem: Sample Addon",
        "Version": "12.1.5",
    }
    assert gen.format_interface_num("120200") == "12.2.0"
    assert gen.format_interface_num("16001") == "16001"


def test_inspect_license_variants() -> None:
    source = FakeGitHubSource(
        text_map={
            ("Nemreaper", "RepoMitFallback", "LICENSE"): "MIT License\nPermission is hereby granted, free of charge",
            ("Nemreaper", "RepoApacheFallback", "LICENSE.txt"): "Apache License\nVersion 2.0",
            ("Nemreaper", "RepoUnknown", "LICENSE"): "Custom proprietary terms",
        }
    )

    assert gen.inspect_license("Nemreaper", "RepoNone", {}, [{"type": "file", "name": "README.md"}], source) == (
        False,
        "Source on GitHub",
        None,
    )
    assert gen.inspect_license(
        "Nemreaper",
        "RepoSpdx",
        {"license": {"spdx_id": "MIT"}},
        [{"type": "file", "name": "LICENSE"}],
        source,
    ) == (True, "MIT License", "LICENSE")
    assert gen.inspect_license(
        "Nemreaper",
        "RepoMitFallback",
        {"license": {"spdx_id": "NOASSERTION"}},
        [{"type": "file", "name": "LICENSE"}],
        source,
    ) == (True, "MIT License", "LICENSE")
    assert gen.inspect_license(
        "Nemreaper",
        "RepoApacheFallback",
        {"license": {"spdx_id": "NONE"}},
        [{"type": "file", "name": "LICENSE.txt"}],
        source,
    ) == (True, "Apache-2.0", "LICENSE.txt")

    with pytest.raises(gen.DataGenerationError):
        gen.inspect_license(
            "Nemreaper",
            "RepoUnknown",
            {"license": {"spdx_id": "NOASSERTION"}},
            [{"type": "file", "name": "LICENSE"}],
            source,
        )


def test_verify_addon_metadata_success_and_failures() -> None:
    item = {
        "repo": "NemSampleAddon",
        "tocFiles": ["NemSampleAddon.toc", "NemSampleAddon_Camelot.toc"],
        "luaSlashFile": "NemSampleAddon.lua",
        "slashPrimary": "/nsa",
    }
    source = FakeGitHubSource(
        text_map={
            ("Nemreaper", "NemSampleAddon", "NemSampleAddon.toc"): "## Interface: 120200, 120001\n## Version: 1.2.3\n",
            ("Nemreaper", "NemSampleAddon", "NemSampleAddon_Camelot.toc"): "## Interface: 16001\n## Version: 1.2.3\n",
            ("Nemreaper", "NemSampleAddon", "NemSampleAddon.lua"): 'SLASH_NSA1 = "/nsa"\n',
        }
    )
    compat, meta = gen.verify_addon_metadata("Nemreaper", item, "1.2.3", source)
    assert compat == "World of Warcraft Retail (12.0.1 through 12.2.0 / Midnight) and WoW Forever (16001)"
    assert meta == {
        "retailMin": "12.0.1",
        "retailMax": "12.2.0",
        "retailRange": "12.0.1 through 12.2.0",
        "foreverInterface": "16001",
    }

    # Version mismatch fails closed
    with pytest.raises(gen.DataGenerationError):
        gen.verify_addon_metadata("Nemreaper", item, "9.9.9", source)

    # Missing slash command fails closed
    bad_lua_source = FakeGitHubSource(
        text_map={
            **source.text_map,
            ("Nemreaper", "NemSampleAddon", "NemSampleAddon.lua"): "-- no slash command here\n",
        }
    )
    with pytest.raises(gen.DataGenerationError):
        gen.verify_addon_metadata("Nemreaper", item, "1.2.3", bad_lua_source)


def test_verify_app_or_tool_compatibility_and_template() -> None:
    source = FakeGitHubSource(
        text_map={
            ("Nemreaper", "Nem-App", "addon/Bridge/Bridge.toc"): (
                "## Title: Nem Bridge\n## Version: 1.0.2\n## Interface: 120107\n"
            ),
            ("Nemreaper", "Nem-Voice", "orca-plugin.json"): json.dumps(
                {"version": "1.2.0", "engines": {"orca": ">=1.4.300"}}
            ),
            ("Nemreaper", "Nem-Theme", "orca-plugin.json"): json.dumps(
                {"version": "1.1.4", "engines": {"orca": ">=1.4.246"}}
            ),
            ("Nemreaper", "Nem-VSCode", "package.json"): json.dumps(
                {"version": "1.0.5", "engines": {"vscode": "^1.85.0"}}
            ),
        }
    )

    compat_app, meta_app = gen.verify_app_or_tool_compatibility(
        "Nemreaper",
        {"repo": "Nem-App", "bundledAddonToc": "addon/Bridge/Bridge.toc"},
        "0.9.1",
        [{"name": "NemBridge-120107.zip", "url": "https://example.com/b.zip", "sizeBytes": 123}],
        source,
    )
    assert "bundled Nem Bridge v1.0.2 (Retail 12.1.7)" in compat_app
    assert "Windows x64 (portable ZIP)" in compat_app
    assert meta_app["bundledAddon"]["assetName"] == "NemBridge-120107.zip"

    compat_app_setup, _ = gen.verify_app_or_tool_compatibility(
        "Nemreaper",
        {"repo": "Nem-App", "bundledAddonToc": "addon/Bridge/Bridge.toc"},
        "1.0.0",
        [
            {"name": "Nem-App-v1.0.0-windows-x64-setup.exe", "url": "https://example.com/s.exe", "sizeBytes": 456},
            {"name": "Nem-App-v1.0.0-windows-x64.zip", "url": "https://example.com/w.zip", "sizeBytes": 400},
        ],
        source,
    )
    assert "Windows x64 (Setup.exe installer or portable ZIP)" in compat_app_setup

    # Data-driven compatibilityTemplate from spec replaces hardcoded repo check
    compat_voice, meta_voice = gen.verify_app_or_tool_compatibility(
        "Nemreaper",
        {
            "repo": "Nem-Voice",
            "manifestFile": "orca-plugin.json",
            "compatibilityTemplate": "Windows only; Orca {engineVersion}, Python 3, edge-tts, and FFmpeg (ffplay)",
        },
        "1.2.0",
        [],
        source,
    )
    assert compat_voice == "Windows only; Orca >=1.4.300, Python 3, edge-tts, and FFmpeg (ffplay)"
    assert meta_voice == {"engineName": "Orca", "engineVersion": ">=1.4.300"}

    compat_theme, _ = gen.verify_app_or_tool_compatibility(
        "Nemreaper",
        {"repo": "Nem-Theme", "manifestFile": "orca-plugin.json"},
        "1.1.4",
        [],
        source,
    )
    assert compat_theme == "Orca >=1.4.246 (Windows, macOS, Linux)"

    compat_vsc, _ = gen.verify_app_or_tool_compatibility(
        "Nemreaper",
        {"repo": "Nem-VSCode", "manifestFile": "package.json"},
        "1.0.5",
        [],
        source,
    )
    assert compat_vsc == "Visual Studio Code ^1.85.0 (Windows, macOS, Linux); manual .vsix for VS Code forks"

    # Static fallback and missing source failure
    compat_static, _ = gen.verify_app_or_tool_compatibility(
        "Nemreaper",
        {"repo": "Nem-Static", "compatibilityStatic": "Retail 12.1.7"},
        "2.0.11",
        [],
        source,
    )
    assert compat_static == "Retail 12.1.7"

    with pytest.raises(gen.DataGenerationError):
        gen.verify_app_or_tool_compatibility("Nemreaper", {"repo": "Nem-Missing"}, "1.0.0", [], source)


def test_gh_cli_adapter_passes_utf8_and_timeout_and_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def _fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(cmd, 0, stdout='{"ok": true}', stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    adapter = gen.GhCliAdapter()
    assert adapter.fetch_json("repos/Nemreaper/Demo") == {"ok": True}
    assert captured["cmd"] == ["gh", "api", "repos/Nemreaper/Demo"]
    assert captured["kwargs"]["timeout"] == 30
    assert captured["kwargs"]["encoding"] == "utf-8"
    assert captured["kwargs"]["errors"] == "replace"

    def _timeout_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", _timeout_run)
    with pytest.raises(gen.DataGenerationError, match="timed out"):
        adapter.fetch_json("repos/Nemreaper/Slow")

    def _error_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="HTTP 500 Internal Server Error")

    monkeypatch.setattr(subprocess, "run", _error_run)
    with pytest.raises(gen.DataGenerationError, match="HTTP 500"):
        adapter.fetch_json("repos/Nemreaper/Broken")


def test_generate_products_document_preserves_spec_order_under_concurrency() -> None:
    config = json.loads((SITE_ROOT / "config.json").read_text(encoding="utf-8"))
    spec = json.loads((SITE_ROOT / "data" / "catalog_spec.json").read_text(encoding="utf-8"))
    # Select 4 diverse products: keybinds, forever-keybinds, sim-coach, obsidian-vscode
    selected = [
        copy.deepcopy(item)
        for item in spec["products"]
        if item["slug"] in ("keybinds", "forever-keybinds", "sim-coach", "obsidian-vscode")
    ]
    assert len(selected) == 4

    owner = config["githubOwner"]
    json_map: dict[str, Any] = {}
    text_map: dict[tuple[str, str, str], str] = {}
    delays: dict[str, float] = {}

    # Reverse delays so later items complete before earlier items under ThreadPoolExecutor
    for idx, item in enumerate(selected):
        repo = item["repo"]
        tag = f"v1.0.{idx}"
        json_map[f"repos/{owner}/{repo}"] = {
            "private": False,
            "license": {"spdx_id": "MIT"} if item["category"] == "dev-tool" else None,
        }
        json_map[f"repos/{owner}/{repo}/contents"] = (
            [{"type": "file", "name": "LICENSE"}] if item["category"] == "dev-tool" else []
        )
        json_map[f"repos/{owner}/{repo}/releases/latest"] = {
            "tag_name": tag,
            "published_at": "2026-12-25T00:00:00Z",
            "html_url": f"https://github.com/{owner}/{repo}/releases/tag/{tag}",
            "assets": [
                {
                    "name": f"{repo}-{tag}.zip",
                    "browser_download_url": f"https://github.com/{owner}/{repo}/releases/download/{tag}/{repo}-{tag}.zip",
                    "size": 1024,
                }
            ],
        }
        if item.get("manifestFile"):
            text_map[(owner, repo, item["manifestFile"])] = json.dumps(
                {"version": f"1.0.{idx}", "engines": {"vscode": "^1.85.0"}}
            )
        delays[f"repos/{owner}/{repo}"] = (len(selected) - idx) * 0.03

    source = FakeGitHubSource(json_map=json_map, text_map=text_map, delays=delays)
    doc = gen.generate_products_document(config, selected, source, generated_at="2026-12-25T12:00:00Z")

    assert doc["productCount"] == 4
    assert [p["repo"] for p in doc["products"]] == [item["repo"] for item in selected]

    # Private repo fails closed
    json_map[f"repos/{owner}/{selected[1]['repo']}"]["private"] = True
    bad_source = FakeGitHubSource(json_map=json_map, text_map=text_map)
    with pytest.raises(gen.DataGenerationError, match="not public"):
        gen.generate_products_document(config, selected, bad_source)


def test_generate_data_has_no_hardcoded_voice_repo_branch() -> None:
    src = (SITE_ROOT / "scripts" / "generate_data.py").read_text(encoding="utf-8")
    assert "Nem-Orca-Voice-Plugin" not in src
