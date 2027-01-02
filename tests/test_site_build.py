"""Unit tests for catalog_schema.py, generate_data.py, and dynamic build.py output."""

from __future__ import annotations

import copy
import json
import re
import struct
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import catalog_schema as schema
import pytest

SITE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SITE_ROOT / "scripts"

EXPECTED_LIVE_ROUTES: list[str] = [
    "/",
    "/404.html",
    "/apps/diablo4-companion/",
    "/apps/poe2-companion/",
    "/downloads/",
    "/faq/",
    "/guides/",
    "/guides/desktop-apps-first-launch/",
    "/guides/installing-nem-addons/",
    "/guides/keybinds-myslot-import/",
    "/guides/orca-voice-setup/",
    "/guides/ui-swap-setup/",
    "/keybinds/",
    "/tools/",
    "/tools/gemini-voice/",
    "/tools/obsidian-orca/",
    "/tools/obsidian-vscode/",
    "/tools/orca-voice/",
    "/wow/addons/",
    "/wow/addons/dps-alerts/",
    "/wow/addons/healer-alerts/",
    "/wow/addons/pet-alerts/",
    "/wow/addons/tank-alerts/",
    "/wow/addons/ui-swap/",
    "/wow/apps/",
    "/wow/apps/blitz-caller/",
    "/wow/apps/forever-keybinds/",
    "/wow/apps/keybinds/",
    "/wow/apps/pvp-coach/",
    "/wow/apps/sim-coach/",
]


class _HtmlLinkInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.asset_urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = {k: (v or "") for k, v in attrs}
        if ad.get("id"):
            self.ids.add(ad["id"])
        if tag == "a" and ad.get("href"):
            self.links.append(ad["href"])
        if tag in ("img", "script") and ad.get("src"):
            self.asset_urls.append(ad["src"])
        if tag == "link" and ad.get("rel") != "canonical" and ad.get("href"):
            self.asset_urls.append(ad["href"])


def _run_build(out_dir: Path, data_file: Path | None = None) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "-B", str(SCRIPTS_DIR / "build.py"), "--out", str(out_dir)]
    if data_file is not None:
        cmd.extend(["--data", str(data_file)])
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


@pytest.fixture(scope="module")
def live_dist(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out_dir = tmp_path_factory.mktemp("live_dist")
    proc = _run_build(out_dir)
    assert proc.returncode == 0, proc.stderr
    return out_dir


def _load_live_products() -> dict[str, Any]:
    return json.loads((SITE_ROOT / "data" / "products.json").read_text(encoding="utf-8"))


def _make_n12_doc() -> dict[str, Any]:
    doc = _load_live_products()
    doc["products"] = doc["products"][:-1]
    doc["productCount"] = len(doc["products"])
    return doc


def _make_n14_doc() -> dict[str, Any]:
    doc = _load_live_products()
    extra = copy.deepcopy(doc["products"][-1])
    extra["repo"] = "Nem-Extra-Tool"
    extra["slug"] = "extra-tool"
    extra["route"] = "/tools/extra-tool/"
    extra["displayName"] = "Nem Extra Tool"
    extra["shortName"] = "Extra Tool"
    extra["repoUrl"] = "https://github.com/Nemreaper/Nem-Extra-Tool"
    extra["releaseUrl"] = "https://github.com/Nemreaper/Nem-Extra-Tool/releases/latest"
    extra["releaseTagUrl"] = "https://github.com/Nemreaper/Nem-Extra-Tool/releases/tag/v1.0.0"
    extra["issuesUrl"] = "https://github.com/Nemreaper/Nem-Extra-Tool/issues"
    extra["marketplaceUrl"] = None
    doc["products"].append(extra)
    doc["productCount"] = len(doc["products"])
    return doc


def test_live_catalog_and_config_pass_schema() -> None:
    config = json.loads((SITE_ROOT / "config.json").read_text(encoding="utf-8"))
    spec = json.loads((SITE_ROOT / "data" / "catalog_spec.json").read_text(encoding="utf-8"))
    products_doc = _load_live_products()

    schema.validate_config(config)
    spec_items = schema.validate_catalog_spec(spec)
    products = schema.validate_products_document(products_doc)
    assert len(spec_items) == len(products)
    assert len(products) >= 1


def test_schema_accepts_dynamic_n12_and_n14_counts() -> None:
    live_len = len(_load_live_products()["products"])
    n_minus = schema.validate_products_document(_make_n12_doc())
    n_plus = schema.validate_products_document(_make_n14_doc())
    assert len(n_minus) == live_len - 1
    assert len(n_plus) == live_len + 1


def test_schema_rejects_invalid_products() -> None:
    base_doc = _load_live_products()

    empty_doc = copy.deepcopy(base_doc)
    empty_doc["products"] = []
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_products_document(empty_doc)

    missing_field = copy.deepcopy(base_doc)
    missing_field["products"][0]["version"] = ""
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_products_document(missing_field)

    bad_license = copy.deepcopy(base_doc)
    unlicensed = next(p for p in bad_license["products"] if not p["hasLicenseFile"])
    unlicensed["licenseLabel"] = "MIT License"
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_products_document(bad_license)

    bad_tool_support = copy.deepcopy(base_doc)
    tool = next(p for p in bad_tool_support["products"] if p["category"] == "dev-tool")
    tool["supportChannel"] = "wow-discord-and-github"
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_products_document(bad_tool_support)

    bad_tool_discord = copy.deepcopy(base_doc)
    tool = next(p for p in bad_tool_discord["products"] if p["category"] == "dev-tool")
    tool["tagline"] = "Join https://discord.gg/example"
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_products_document(bad_tool_discord)

    dup_doc = copy.deepcopy(base_doc)
    dup_doc["products"].append(copy.deepcopy(dup_doc["products"][0]))
    dup_doc["productCount"] = len(dup_doc["products"])
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_products_document(dup_doc)

    bad_count_doc = copy.deepcopy(base_doc)
    bad_count_doc["productCount"] = len(bad_count_doc["products"]) + 1
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_products_document(bad_count_doc)


def test_generate_data_validate_only_accepts_n12_and_n14(tmp_path: Path) -> None:
    live_len = len(_load_live_products()["products"])
    for expected_n, doc in ((live_len - 1, _make_n12_doc()), (live_len + 1, _make_n14_doc())):
        data_file = tmp_path / f"products_{expected_n}.json"
        data_file.write_text(json.dumps(doc), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS_DIR / "generate_data.py"), "--validate-only", str(data_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert f"validated {expected_n} products" in proc.stdout


@pytest.mark.parametrize("delta", [-1, 1])
def test_build_renders_dynamic_counts_without_hardcoded_13(tmp_path: Path, delta: int) -> None:
    doc = _make_n12_doc() if delta < 0 else _make_n14_doc()
    expected_n = len(doc["products"])
    data_file = tmp_path / f"products_{expected_n}.json"
    data_file.write_text(json.dumps(doc), encoding="utf-8")
    out_dir = tmp_path / f"dist_{expected_n}"

    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(SCRIPTS_DIR / "build.py"),
            "--data",
            str(data_file),
            "--out",
            str(out_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    tools_html = (out_dir / "tools" / "index.html").read_text(encoding="utf-8")
    downloads_html = (out_dir / "downloads" / "index.html").read_text(encoding="utf-8")
    faq_html = (out_dir / "faq" / "index.html").read_text(encoding="utf-8")

    # Positive assertions: rendered HTML reflects dynamic N
    assert f"{expected_n} Public Projects" in home_html
    assert f"All {expected_n} projects live publicly" in home_html
    assert f"All {expected_n} public projects" in home_html
    assert f">All {expected_n}<" in home_html
    assert f"{expected_n} public game and editor projects by Nemreaper." in home_html
    assert f"{expected_n} public game and editor projects by Nemreaper." in tools_html
    assert f"all {expected_n} public Nemreaper" in downloads_html
    assert f"All {expected_n} repositories have public source code on GitHub." in faq_html

    # Negative assertions: zero hardcoded stale counts when delta > 0
    if delta > 0:
        stale_patterns = (
            r"\b13 Public Projects\b",
            r"\bAll 13\b",
            r"\b13 public\b",
            r"\bAll 13 repositories\b",
        )
        for page_name, content in (
            ("index.html", home_html),
            ("tools/index.html", tools_html),
            ("downloads/index.html", downloads_html),
            ("faq/index.html", faq_html),
        ):
            for pat in stale_patterns:
                assert not re.search(pat, content), f"Stale hardcoded count '{pat}' found in {page_name}"

    guides_count = len(json.loads((SITE_ROOT / "data" / "guides.json").read_text(encoding="utf-8"))["guides"])
    html_files = list(out_dir.rglob("*.html"))
    assert len(html_files) == expected_n + guides_count + 9


def test_build_and_data_sources_have_no_hardcoded_13() -> None:
    for rel in (
        "scripts/build.py",
        "scripts/site_context.py",
        "scripts/html_renderer.py",
        "scripts/generate_data.py",
        "data/guides.json",
        "data/faq.json",
    ):
        text = (SITE_ROOT / rel).read_text(encoding="utf-8")
        assert not re.search(r"\b13\b", text), f"Hardcoded 13 found in {rel}"


def test_built_site_internal_links_and_anchors_resolve(live_dist: Path) -> None:
    html_files = sorted(live_dist.rglob("*.html"))
    assert html_files
    parsed: dict[str, _HtmlLinkInspector] = {}
    for hf in html_files:
        rel_route = "/" + hf.relative_to(live_dist).as_posix()
        if rel_route.endswith("/index.html"):
            rel_route = rel_route[:-10] or "/"
        inspector = _HtmlLinkInspector()
        inspector.feed(hf.read_text(encoding="utf-8"))
        parsed[rel_route] = inspector

    broken: list[str] = []
    for route, inspector in parsed.items():
        for src in inspector.asset_urls:
            clean_src = src.split("?", 1)[0]
            if clean_src.startswith("/") and not (live_dist / clean_src.lstrip("/")).is_file():
                broken.append(f"{route}: missing asset {src}")
        for href in inspector.links:
            if href.startswith(("http://", "https://")):
                continue
            if href.startswith("#"):
                if href[1:] not in inspector.ids:
                    broken.append(f"{route}: missing anchor {href}")
            elif href.startswith("/"):
                path_part, _, frag = href.partition("#")
                target = (
                    (live_dist / path_part.lstrip("/") / "index.html")
                    if path_part.endswith("/")
                    else (live_dist / path_part.lstrip("/"))
                )
                if not target.is_file():
                    broken.append(f"{route}: missing link {href}")
                elif frag and path_part in parsed and frag not in parsed[path_part].ids:
                    broken.append(f"{route}: missing target anchor {href}")
    assert not broken, f"Broken internal links/anchors: {broken}"


def test_dev_tool_pages_and_voice_guide_have_no_discord_links(live_dist: Path) -> None:
    pages = sorted((live_dist / "tools").rglob("*.html"))
    voice_guide = live_dist / "guides" / "orca-voice-setup" / "index.html"
    assert voice_guide.is_file()
    pages.append(voice_guide)
    assert len(pages) >= 5
    for page in pages:
        content = page.read_text(encoding="utf-8").lower()
        assert "discord.gg" not in content, f"Discord invite leaked on {page}"
        assert "nem's nexus" not in content, f"WoW Discord label leaked on {page}"


def test_html_escaping_prevents_xss_on_injected_fields(tmp_path: Path) -> None:
    doc = _load_live_products()
    payload = '<script>alert("x&y")</script>'
    target = doc["products"][0]
    target["displayName"] = f"Nem & {payload}"
    target["tagline"] = f"Safe {payload}"
    target["whatItSolves"] = f"Solves {payload}"
    target["features"][0] = f"Feature {payload}"

    data_file = tmp_path / "products_xss.json"
    data_file.write_text(json.dumps(doc), encoding="utf-8")
    out_dir = tmp_path / "dist_xss"

    proc = _run_build(out_dir, data_file=data_file)
    assert proc.returncode == 0, proc.stderr

    escaped = "&lt;script&gt;alert(&quot;x&amp;y&quot;)&lt;/script&gt;"
    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    prod_html = (out_dir / target["route"].strip("/") / "index.html").read_text(encoding="utf-8")
    for label, content in (("index.html", home_html), (target["route"], prod_html)):
        assert payload not in content, f"Unescaped script payload in {label}"
        assert escaped in content, f"Expected escaped payload in {label}"


def test_built_site_exact_route_snapshot(live_dist: Path) -> None:
    routes: list[str] = []
    for hf in sorted(live_dist.rglob("*.html")):
        rel_route = "/" + hf.relative_to(live_dist).as_posix()
        if rel_route.endswith("/index.html"):
            rel_route = rel_route[:-10] or "/"
        routes.append(rel_route)
    assert len(EXPECTED_LIVE_ROUTES) == 30
    assert sorted(routes) == EXPECTED_LIVE_ROUTES


def test_poe2_companion_card_and_page(live_dist: Path) -> None:
    home_html = (live_dist / "index.html").read_text(encoding="utf-8")
    assert "Nem PoE2 Companion" in home_html
    assert "Path of Exile 2 · Desktop App" in home_html
    assert "/assets/img/icon-poe2-companion.png" in home_html
    assert "https://github.com/Nemreaper/Nem-PoE2-Companion/releases/latest" in home_html
    assert "Desktop Apps &amp; Keybinds" in home_html
    assert "WoW Apps &amp; Keybinds" not in home_html
    assert ">Desktop Apps<" in home_html
    assert ">WoW Apps<" not in home_html

    apps_hub_html = (live_dist / "wow" / "apps" / "index.html").read_text(encoding="utf-8")
    assert "<h1>Desktop Apps &amp; Keybinds</h1>" in apps_hub_html
    assert "WoW Apps &amp; Keybinds" not in apps_hub_html
    assert "Nem PoE2 Companion" in apps_hub_html
    assert "Path of Exile 2 leveling (Windows)" in apps_hub_html

    # Mobile nav breakpoint guard (>= 980px so Desktop Apps nav never clips at 821-965px)
    styles_css = (SITE_ROOT / "assets" / "css" / "styles.css").read_text(encoding="utf-8")
    site_js = (SITE_ROOT / "assets" / "js" / "site.js").read_text(encoding="utf-8")
    assert "@media (max-width: 1000px)" in styles_css
    assert "window.innerWidth > 1000" in site_js

    page_html = (live_dist / "apps" / "poe2-companion" / "index.html").read_text(encoding="utf-8")
    assert "https://github.com/Nemreaper/Nem-PoE2-Companion/releases/latest" in page_html
    assert 'href="https://github.com/Nemreaper/Nem-PoE2-Companion"' in page_html
    assert "NeverSink" in page_html
    assert "Trade2" in page_html
    assert "-dev" not in page_html
    # Non-WoW taxonomy & breadcrumb lock
    assert '<a href="/wow/apps/">Desktop Apps &amp; Keybinds</a><span>/</span><span>Nem PoE2 Companion</span>' in page_html
    assert "More in Desktop Apps &amp; Keybinds" in page_html
    assert "WoW Apps &amp; Keybinds" not in page_html
    assert ">WoW Discord<" not in page_html
    # Windows-only & plain copy lock
    assert "On Windows (recommended)" not in page_html
    assert "next-up frontier highlights" not in page_html
    assert "next passive node highlights" in page_html
    assert "Run the per-user Windows Setup.exe installer" in page_html


def test_diablo4_companion_card_and_page(live_dist: Path) -> None:
    products = _load_live_products()["products"]
    d4 = next(p for p in products if p["slug"] == "diablo4-companion")
    assert d4["version"] == "0.1.0"
    assert d4["tag"] == "v0.1.0"
    assert d4["accent"] == "#E62038"
    assert d4["repoUrl"] == "https://github.com/Nemreaper/Nem-Diablo4-Companion"
    assert d4["releaseTagUrl"] == "https://github.com/Nemreaper/Nem-Diablo4-Companion/releases/tag/v0.1.0"

    home_html = (live_dist / "index.html").read_text(encoding="utf-8")
    assert "Nem Diablo 4 Companion" in home_html
    assert "Diablo IV · Desktop App" in home_html
    assert "/assets/img/icon-diablo4-companion.png" in home_html
    assert "https://github.com/Nemreaper/Nem-Diablo4-Companion/releases/latest" in home_html

    apps_hub_html = (live_dist / "wow" / "apps" / "index.html").read_text(encoding="utf-8")
    assert "Nem Diablo 4 Companion" in apps_hub_html
    assert "Diablo IV Season 16 leveling and endgame (Windows)" in apps_hub_html

    page_html = (live_dist / "apps" / "diablo4-companion" / "index.html").read_text(encoding="utf-8")
    assert "https://github.com/Nemreaper/Nem-Diablo4-Companion/releases/latest" in page_html
    assert (
        "https://github.com/Nemreaper/Nem-Diablo4-Companion/releases/download/v0.1.0/"
        "Nem-Diablo4-Companion-v0.1.0-windows-x64-setup.exe" in page_html
    )
    assert 'href="https://github.com/Nemreaper/Nem-Diablo4-Companion"' in page_html
    assert "theme-diablo4-companion" in page_html
    assert "/assets/img/cover-diablo4-companion.webp" in page_html
    assert "/assets/og/og-diablo4-companion.jpg" in page_html
    assert "diablo.trade" in page_html
    assert "Paragon" in page_html
    assert "SHA256SUMS.txt" in page_html
    assert "-dev" not in page_html
    # Non-WoW taxonomy & breadcrumb lock
    assert '<a href="/wow/apps/">Desktop Apps &amp; Keybinds</a><span>/</span><span>Nem Diablo 4 Companion</span>' in page_html
    assert "More in Desktop Apps &amp; Keybinds" in page_html
    assert "WoW Apps &amp; Keybinds" not in page_html
    assert ">WoW Discord<" not in page_html
    assert "Run the per-user Windows Setup.exe installer" in page_html


def test_schema_rejects_invalid_guides_faq_spec_and_assets(tmp_path: Path) -> None:
    guides_doc = json.loads((SITE_ROOT / "data" / "guides.json").read_text(encoding="utf-8"))
    faq_doc = json.loads((SITE_ROOT / "data" / "faq.json").read_text(encoding="utf-8"))
    spec_doc = json.loads((SITE_ROOT / "data" / "catalog_spec.json").read_text(encoding="utf-8"))
    products_doc = _load_live_products()

    # Live docs pass deepened validators
    guides = schema.validate_guides_document(guides_doc)
    sections = schema.validate_faq_document(faq_doc)
    assert len(guides) == 5
    assert len(sections) == 4
    schema.validate_asset_references(products_doc["products"], guides, SITE_ROOT)

    # Invalid guides.json (empty sections, bad allowDiscord, broken TOC anchor)
    bad_guides_empty = copy.deepcopy(guides_doc)
    bad_guides_empty["guides"][0]["sections"] = []
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_guides_document(bad_guides_empty)

    bad_guides_toc = copy.deepcopy(guides_doc)
    bad_guides_toc["guides"][0]["toc"][0][0] = "#nonexistent-anchor"
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_guides_document(bad_guides_toc)

    bad_guides_discord = copy.deepcopy(guides_doc)
    voice_g = next(g for g in bad_guides_discord["guides"] if not g["allowDiscord"])
    voice_g["summary"] = "Join https://discord.gg/example"
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_guides_document(bad_guides_discord)

    # Invalid faq.json (empty items, missing question)
    bad_faq = copy.deepcopy(faq_doc)
    bad_faq["sections"][0]["items"][0]["question"] = ""
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_faq_document(bad_faq)

    bad_faq_open = copy.deepcopy(faq_doc)
    bad_faq_open["sections"][0]["items"][0]["open"] = "yes"
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_faq_document(bad_faq_open)

    # Invalid catalog_spec.json (missing required keys)
    bad_spec = copy.deepcopy(spec_doc)
    del bad_spec["products"][0]["quickInstall"]
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_catalog_spec(bad_spec)

    # Missing local asset references and bad relatedGuide route
    bad_cover = copy.deepcopy(products_doc["products"])
    bad_cover[0]["coverImage"] = "/assets/img/does-not-exist.webp"
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_asset_references(bad_cover, guides, SITE_ROOT)

    bad_gallery = copy.deepcopy(products_doc["products"])
    with_gallery = next(p for p in bad_gallery if p.get("mediaGallery"))
    with_gallery["mediaGallery"][0]["src"] = "/assets/img/missing-shot.webp"
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_asset_references(bad_gallery, guides, SITE_ROOT)

    bad_route = copy.deepcopy(products_doc["products"])
    bad_route[0]["relatedGuide"] = "/guides/does-not-exist/"
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_asset_references(bad_route, guides, SITE_ROOT)

    # Build fails closed when productCount mismatches or guides/faq are invalid
    bad_count_file = tmp_path / "bad_count.json"
    bad_count_doc = copy.deepcopy(products_doc)
    bad_count_doc["productCount"] = 99
    bad_count_file.write_text(json.dumps(bad_count_doc), encoding="utf-8")
    proc = _run_build(tmp_path / "dist_bad_count", data_file=bad_count_file)
    assert proc.returncode != 0


def test_synced_guide_copy_in_rendered_html(live_dist: Path) -> None:
    voice_html = (live_dist / "guides" / "orca-voice-setup" / "index.html").read_text(encoding="utf-8")
    assert "-5%" in voice_html
    assert "-10%" not in voice_html

    keybinds_html = (live_dist / "guides" / "keybinds-myslot-import" / "index.html").read_text(encoding="utf-8")
    assert "Shaman and Warlock" in keybinds_html
    assert "Shift+Y" in keybinds_html
    assert "overflow" in keybinds_html


def test_site_context_builds_template_tokens_once(monkeypatch: pytest.MonkeyPatch) -> None:
    import site_context

    config = json.loads((SITE_ROOT / "config.json").read_text(encoding="utf-8"))
    data = _load_live_products()
    guides_doc = json.loads((SITE_ROOT / "data" / "guides.json").read_text(encoding="utf-8"))
    faq_doc = json.loads((SITE_ROOT / "data" / "faq.json").read_text(encoding="utf-8"))

    calls = 0
    orig = site_context.build_template_tokens

    def _counting_tokens(*args: Any, **kwargs: Any) -> tuple[dict[str, str], dict[str, str]]:
        nonlocal calls
        calls += 1
        return orig(*args, **kwargs)

    monkeypatch.setattr(site_context, "build_template_tokens", _counting_tokens)
    ctx = site_context.build_site_context(config, data, guides_doc, faq_doc, SITE_ROOT)
    assert calls == 1
    assert len(ctx.dev_tools) == 4


def test_fourth_synthetic_dev_tool_and_non_mit_license_render_dynamically(tmp_path: Path) -> None:
    doc = _make_n14_doc()
    extra = doc["products"][-1]
    extra["hasLicenseFile"] = True
    extra["licenseLabel"] = "Apache-2.0"

    data_file = tmp_path / "products_custom.json"
    data_file.write_text(json.dumps(doc), encoding="utf-8")
    out_dir = tmp_path / "dist_custom"

    proc = _run_build(out_dir, data_file=data_file)
    assert proc.returncode == 0, proc.stderr

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    tools_html = (out_dir / "tools" / "index.html").read_text(encoding="utf-8")
    extra_html = (out_dir / "tools" / "extra-tool" / "index.html").read_text(encoding="utf-8")

    # 4th synthetic dev tool appears in both footers and homepage support buttons
    home_footer = home_html.split('<footer class="footer">', 1)[1]
    tools_footer = tools_html.split('<footer class="footer">', 1)[1]
    assert 'href="/tools/extra-tool/">Nem Extra Tool</a>' in home_footer
    assert 'href="/tools/extra-tool/">Nem Extra Tool</a>' in tools_footer
    assert 'href="https://github.com/Nemreaper/Nem-Extra-Tool/issues"' in home_html

    # Non-MIT licenseLabel renders verbatim instead of hardcoded MIT License
    assert "<strong>License:</strong> Apache-2.0." in extra_html
    assert "<strong>License:</strong> MIT License." not in extra_html


def test_css_minifier_preserves_calc_and_quoted_strings_and_drops_video_styles() -> None:
    import build as site_build

    sample = (
        "/* multiline\ncomment */\n"
        '.box::after { content: "a + b /* keep */"; width: calc(100% + 8px); '
        "height: calc(100% - 12px); }\n"
        "div > p + span { margin: 0; }\n"
    )
    minified = site_build.minify_css(sample)
    assert 'content:"a + b /* keep */"' in minified
    assert "calc(100% + 8px)" in minified
    assert "calc(100% - 12px)" in minified
    assert "div>p+span{margin:0}" in minified
    assert "multiline" not in minified

    raw_styles = (SITE_ROOT / "assets" / "css" / "styles.css").read_text(encoding="utf-8")
    assert ".video-" not in raw_styles


def test_catalog_spec_rejects_non_null_video() -> None:
    spec_doc = json.loads((SITE_ROOT / "data" / "catalog_spec.json").read_text(encoding="utf-8"))
    spec_doc["products"][0]["video"] = {
        "embedUrl": "https://example.com/embed",
        "poster": "/assets/img/cover-ui-swap.webp",
    }
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_catalog_spec(spec_doc)


def _read_image_dims_stdlib(path: Path) -> tuple[int, int]:
    raw = path.read_bytes()
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", raw[16:24])
        return w, h
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        chunk = raw[12:16]
        if chunk == b"VP8X":
            return 1 + int.from_bytes(raw[24:27], "little"), 1 + int.from_bytes(raw[27:30], "little")
        if chunk == b"VP8 " and raw[23:26] == b"\x9d\x01\x2a":
            return struct.unpack("<H", raw[26:28])[0] & 0x3FFF, struct.unpack("<H", raw[28:30])[0] & 0x3FFF
        if chunk == b"VP8L" and raw[20] == 0x2F:
            bits = struct.unpack("<I", raw[21:25])[0]
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    raise AssertionError(f"Unsupported image format for {path}")


class _ImgTagInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.imgs: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "img":
            self.imgs.append({k: (v or "") for k, v in attrs})


def test_woff2_fonts_present_no_ttf_and_payload_shrunk(live_dist: Path) -> None:
    expected_fonts = {
        "BarlowCondensed-ExtraBold.woff2",
        "ChakraPetch-Bold.woff2",
        "ChakraPetch-SemiBold.woff2",
        "JetBrainsMono-Variable.woff2",
    }
    fonts_dir = SITE_ROOT / "assets" / "fonts"
    dist_fonts_dir = live_dist / "assets" / "fonts"

    assert not list(fonts_dir.glob("*.ttf"))
    assert not list(dist_fonts_dir.glob("*.ttf"))

    found_fonts = {p.name for p in fonts_dir.glob("*.woff2")}
    assert found_fonts == expected_fonts
    assert {p.name for p in dist_fonts_dir.glob("*.woff2")} == expected_fonts

    licenses_dir = fonts_dir / "LICENSES"
    assert sorted(p.name for p in licenses_dir.glob("*.txt")) == [
        "BarlowCondensed-OFL.txt",
        "ChakraPetch-OFL.txt",
        "JetBrainsMono-OFL.txt",
    ]

    total_woff2_bytes = sum(p.stat().st_size for p in fonts_dir.glob("*.woff2"))
    assert total_woff2_bytes <= 454492 // 2, f"Expected >=50% shrink from 454492 bytes, got {total_woff2_bytes}"

    raw_css = (SITE_ROOT / "assets" / "css" / "styles.css").read_text(encoding="utf-8")
    min_css = (live_dist / "assets" / "css" / "styles.css").read_text(encoding="utf-8")
    for css_text in (raw_css, min_css):
        assert ".ttf" not in css_text
        assert 'format("woff2")' in css_text
        for fname in expected_fonts:
            assert fname in css_text

    for hf in live_dist.rglob("*.html"):
        assert ".ttf" not in hf.read_text(encoding="utf-8")


def test_all_capture_imgs_have_exact_header_dimensions(live_dist: Path) -> None:
    capture_imgs: list[tuple[str, dict[str, str]]] = []
    for hf in sorted(live_dist.rglob("*.html")):
        inspector = _ImgTagInspector()
        inspector.feed(hf.read_text(encoding="utf-8"))
        rel = hf.relative_to(live_dist).as_posix()
        for img in inspector.imgs:
            assert img.get("width", "").isdigit() and img.get("height", "").isdigit(), (
                f"{rel}: <img> missing integer width/height: {img}"
            )
            if "/capture-" in img.get("src", ""):
                capture_imgs.append((rel, img))

    assert len(capture_imgs) == 6
    distinct_srcs = {img["src"] for _, img in capture_imgs}
    assert len(distinct_srcs) == 5

    for rel, img in capture_imgs:
        asset_path = live_dist / img["src"].lstrip("/")
        expected_w, expected_h = _read_image_dims_stdlib(asset_path)
        assert int(img["width"]) == expected_w, f"{rel}: width mismatch for {img['src']}"
        assert int(img["height"]) == expected_h, f"{rel}: height mismatch for {img['src']}"


def test_desktop_apps_v1_0_0_and_windows_setup_installers(live_dist: Path) -> None:
    products = json.loads((SITE_ROOT / "data" / "products.json").read_text(encoding="utf-8"))["products"]
    by_slug = {p["slug"]: p for p in products}

    expected_apps = (
        ("blitz-caller", "NemBlitzCaller", "macOS-Universal"),
        ("pvp-coach", "Nem-PvP-Coach", "macos-universal"),
        ("sim-coach", "Nem-Sim-Coach", "macos-universal"),
    )

    downloads_html = (live_dist / "downloads" / "index.html").read_text(encoding="utf-8")
    for slug, prefix, mac_suffix in expected_apps:
        tag = by_slug[slug]["tag"]
        setup_exe = f"{prefix}-{tag}-windows-x64-setup.exe"
        win_zip = f"{prefix}-{tag}-windows-x64.zip"
        mac_zip = f"{prefix}-{tag}-{mac_suffix}.zip"
        page_html = (live_dist / "wow" / "apps" / slug / "index.html").read_text(encoding="utf-8")
        assert tag in page_html
        assert setup_exe in page_html
        assert win_zip in page_html
        assert mac_zip in page_html
        assert "SHA256SUMS.txt" in page_html
        assert ">Windows Setup.exe</a>" in page_html
        assert "Recommended" in page_html
        assert ">0 B<" not in page_html
        assert setup_exe in downloads_html

    guide_html = (live_dist / "guides" / "desktop-apps-first-launch" / "index.html").read_text(encoding="utf-8")
    pvp_tag = by_slug["pvp-coach"]["tag"]
    assert f"Nem-PvP-Coach-{pvp_tag}-windows-x64-setup.exe" in guide_html
    assert "Setup.exe" in guide_html


class _CspHtmlAuditParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.violations: list[str] = []
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = {k.lower(): (v or "") for k, v in attrs}
        if tag == "style":
            self.violations.append("Inline <style> tag found")
        if tag == "form":
            self.violations.append("<form> element found (forbidden under form-action 'none')")
        if tag == "script":
            self._in_script = True
            if not ad.get("src"):
                self.violations.append("Inline <script> without src found")
        for attr_name in ad:
            if attr_name.startswith("on"):
                self.violations.append(f"Inline event handler attribute '{attr_name}' on <{tag}>")
            if attr_name == "style":
                self.violations.append(f"Inline style attribute on <{tag}>")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._in_script = False

    def handle_data(self, data: str) -> None:
        if self._in_script and data.strip():
            self.violations.append("Non-empty inline <script> body found")


def test_keybinds_route_strict_csp_and_cache_busting(live_dist: Path) -> None:
    kb_html_path = live_dist / "keybinds" / "index.html"
    assert kb_html_path.is_file()
    kb_html = kb_html_path.read_text(encoding="utf-8")

    # Verify cache-busting ?v= query strings on CSS and JS assets (KB-N8, D7)
    assert re.search(r'/assets/css/keybind-builder\.css\?v=[0-9a-f-]+', kb_html)
    assert re.search(r'/assets/js/myslot-codec\.js\?v=[0-9a-f-]+', kb_html)
    assert re.search(r'/assets/js/keybind-builder\.js\?v=[0-9a-f-]+', kb_html)

    # Verify cross-links to /keybinds/
    kb_prod_html = (live_dist / "wow" / "apps" / "keybinds" / "index.html").read_text(encoding="utf-8")
    kb_guide_html = (live_dist / "guides" / "keybinds-myslot-import" / "index.html").read_text(encoding="utf-8")
    assert 'href="/keybinds/"' in kb_prod_html
    assert 'href="/keybinds/"' in kb_guide_html

    # Automated HTML strict CSP & XSS audit
    auditor = _CspHtmlAuditParser()
    auditor.feed(kb_html)
    assert not auditor.violations, f"CSP HTML violations on /keybinds/: {auditor.violations}"

    # Automated JS strict CSP & XSS audit (F7: includes document.write and setAttribute("style",...))
    forbidden_js_patterns = (
        (r"\.style\.", "JS .style. mutation"),
        (r"""setAttribute\s*\(\s*['"]style['"]""", 'setAttribute("style", ...)'),
        (r"\bdocument\.write\b", "document.write() sink"),
        (r"\binnerHTML\b", "innerHTML sink"),
        (r"\bouterHTML\b", "outerHTML sink"),
        (r"\binsertAdjacentHTML\b", "insertAdjacentHTML sink"),
        (r"\beval\s*\(", "eval() call"),
        (r"\bnew\s+Function\b", "Function constructor"),
    )
    for rel_js in ("assets/js/myslot-codec.js", "assets/js/keybind-builder.js"):
        js_text = (SITE_ROOT / rel_js).read_text(encoding="utf-8")
        for pat, desc in forbidden_js_patterns:
            assert not re.search(pat, js_text), f"CSP JS violation ({desc}) in {rel_js}"


def test_ui_swap_youtube_preview_card_strict_csp_and_no_autoplay(live_dist: Path) -> None:
    ui_swap_path = live_dist / "wow" / "addons" / "ui-swap" / "index.html"
    assert ui_swap_path.is_file()
    html_text = ui_swap_path.read_text(encoding="utf-8")

    # External YouTube link with target="_blank" and rel="noopener noreferrer"
    assert 'href="https://youtu.be/OBkc3M8tK90"' in html_text
    assert re.search(
        r'<a\b[^>]*href="https://youtu\.be/OBkc3M8tK90"[^>]*target="_blank"[^>]*rel="noopener noreferrer"',
        html_text,
    )
    assert "Watch Nem: UI Swap Walkthrough on YouTube" in html_text
    assert "1:46 Walkthrough · Opens on YouTube" in html_text

    # Local static WebP thumbnail referenced and shipped in dist/
    thumb_rel = "/assets/images/nem-ui-swap-video-thumb.webp"
    assert f'src="{thumb_rel}"' in html_text
    dist_thumb = live_dist / thumb_rel.lstrip("/")
    assert dist_thumb.is_file()
    exp_w, exp_h = _read_image_dims_stdlib(dist_thumb)
    assert f'width="{exp_w}" height="{exp_h}"' in html_text

    # Strict zero-iframe, zero-autoplay, and strict CSP HTML audit
    lower_html = html_text.lower()
    assert "<iframe" not in lower_html
    assert "autoplay" not in lower_html
    auditor = _CspHtmlAuditParser()
    auditor.feed(html_text)
    assert not auditor.violations, f"CSP HTML violations on /wow/addons/ui-swap/: {auditor.violations}"


def test_gemini_voice_and_youtube_channel_links(live_dist: Path) -> None:
    products = _load_live_products()["products"]
    gv = next(p for p in products if p["slug"] == "gemini-voice")
    assert gv["version"] == "0.1.0"
    assert gv["tag"] == "v0.1.0"
    assert gv["category"] == "dev-tool"
    assert gv["licenseLabel"] == "LGPL-3.0"
    assert gv["repoUrl"] == "https://github.com/Nemreaper/Nem-Gemini-Voice"

    home_html = (live_dist / "index.html").read_text(encoding="utf-8")
    assert "Nem Gemini Voice" in home_html
    assert "/assets/img/icon-gemini-voice.png" in home_html
    assert 'href="https://www.youtube.com/@Nemreaper"' in home_html

    tools_html = (live_dist / "tools" / "index.html").read_text(encoding="utf-8")
    assert "Nem Gemini Voice" in tools_html
    assert 'href="https://www.youtube.com/@Nemreaper"' in tools_html

    page_html = (live_dist / "tools" / "gemini-voice" / "index.html").read_text(encoding="utf-8")
    assert "Nem-Gemini-Voice-v0.1.0-windows-x64-setup.exe" in page_html
    assert "LGPL-3.0" in page_html
    assert "discord.gg" not in page_html.lower()
    assert "Nem-Gemini-Voice-dev" not in page_html
    assert "-dev/" not in page_html
    assert '-dev"' not in page_html
    assert 'href="https://www.youtube.com/@Nemreaper"' in page_html

    ui_swap_html = (live_dist / "wow" / "addons" / "ui-swap" / "index.html").read_text(encoding="utf-8")
    assert 'href="https://www.youtube.com/@Nemreaper"' in ui_swap_html
