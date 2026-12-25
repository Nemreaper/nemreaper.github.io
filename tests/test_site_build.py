"""Unit tests for catalog_schema.py, generate_data.py, and dynamic build.py output."""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest


SITE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SITE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import catalog_schema as schema  # noqa: E402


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
    n12 = schema.validate_products_document(_make_n12_doc())
    n14 = schema.validate_products_document(_make_n14_doc())
    assert len(n12) == 12
    assert len(n14) == 14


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
    with pytest.raises(schema.CatalogValidationError):
        schema.validate_products_document(dup_doc)


def test_generate_data_validate_only_accepts_n12_and_n14(tmp_path: Path) -> None:
    for expected_n, doc in ((12, _make_n12_doc()), (14, _make_n14_doc())):
        data_file = tmp_path / f"products_{expected_n}.json"
        data_file.write_text(json.dumps(doc), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS_DIR / "generate_data.py"), "--validate-only", str(data_file)],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 0, proc.stderr
        assert f"validated {expected_n} products" in proc.stdout


@pytest.mark.parametrize("expected_n", [12, 14])
def test_build_renders_dynamic_counts_without_hardcoded_13(tmp_path: Path, expected_n: int) -> None:
    doc = _make_n12_doc() if expected_n == 12 else _make_n14_doc()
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
    assert f"{expected_n} public WoW and editor projects by Nemreaper." in home_html
    assert f"{expected_n} public WoW and editor projects by Nemreaper." in tools_html
    assert f"all {expected_n} public Nemreaper" in downloads_html
    assert f"All {expected_n} repositories have public source code on GitHub." in faq_html

    # Negative assertions: zero hardcoded 13 counts in rendered HTML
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
    assert len(html_files) == expected_n + guides_count + 8


def test_build_and_data_sources_have_no_hardcoded_13() -> None:
    for rel in ("scripts/build.py", "scripts/generate_data.py", "data/guides.json", "data/faq.json"):
        text = (SITE_ROOT / rel).read_text(encoding="utf-8")
        assert not re.search(r"\b13\b", text), f"Hardcoded 13 found in {rel}"
