#!/usr/bin/env python3
"""
Fail-closed public product data generator for the Nemreaper static website.

Reads:
  1. config.json (site settings & public GitHub owner)
  2. data/catalog_spec.json (public catalog specification)
  3. Live public GitHub API via a GitHubSource adapter (default: GhCliAdapter
     invoking `gh api` with UTF-8 decoding and 30-second timeouts across a
     bounded ThreadPoolExecutor preserving catalog order)

Fails closed (exits non-zero) if any required public field is missing, any
repository is non-public, any license label contradicts the public repo, or
any product metadata is inconsistent. Schema validation is shared with
scripts/build.py via scripts/catalog_schema.py.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from catalog_schema import (
    CatalogValidationError,
    validate_catalog_spec,
    validate_config,
    validate_product,
    validate_products_document,
)

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DEFAULT_CONFIG = ROOT / "config.json"
DEFAULT_SPEC = ROOT / "data" / "catalog_spec.json"
DEFAULT_OUTPUT = ROOT / "data" / "products.json"
DEFAULT_MAX_WORKERS = 4
DEFAULT_TIMEOUT_SEC = 30


class DataGenerationError(RuntimeError):
    """Raised when live GitHub metadata fetching or verification fails closed."""


class GitHubSource(Protocol):
    """Narrow read-only GitHub API seam for live fetching and unit tests."""

    def fetch_json(self, endpoint: str) -> Any:
        ...

    def fetch_text(self, owner: str, repo: str, path: str) -> str:
        ...


class GhCliAdapter:
    """GitHubSource backed by the authenticated `gh api` CLI."""

    def __init__(
        self,
        *,
        timeout: int = DEFAULT_TIMEOUT_SEC,
        encoding: str = "utf-8",
        errors: str = "replace",
    ) -> None:
        self.timeout = timeout
        self.encoding = encoding
        self.errors = errors

    def fetch_json(self, endpoint: str) -> Any:
        try:
            proc = subprocess.run(
                ["gh", "api", endpoint],
                capture_output=True,
                text=True,
                encoding=self.encoding,
                errors=self.errors,
                timeout=self.timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise DataGenerationError(
                "GitHub CLI ('gh') is required on PATH to query live public releases."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise DataGenerationError(
                f"GitHub API request timed out after {self.timeout}s for '{endpoint}'."
            ) from exc

        if proc.returncode != 0:
            raise DataGenerationError(
                f"GitHub API request failed for '{endpoint}': {proc.stderr.strip()}"
            )
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise DataGenerationError(
                f"Invalid JSON returned from GitHub API for '{endpoint}': {exc}"
            ) from exc

    def fetch_text(self, owner: str, repo: str, path: str) -> str:
        data = self.fetch_json(f"repos/{owner}/{repo}/contents/{path}")
        if not isinstance(data, dict) or "content" not in data:
            raise DataGenerationError(f"Expected file content at {owner}/{repo}/{path}")
        return base64.b64decode(data["content"]).decode(self.encoding, errors=self.errors)


def fail(msg: str) -> None:
    print(f"ERROR [fail-closed]: {msg}", file=sys.stderr)
    sys.exit(1)


def format_interface_num(num_str: str) -> str:
    s = num_str.strip()
    if len(s) == 6 and s.isdigit():
        major = int(s[0:2])
        minor = int(s[2:4])
        patch = int(s[4:6])
        return f"{major}.{minor}.{patch}"
    return s


def parse_toc_headers(toc_text: str) -> dict[str, str]:
    headers: dict[str, str] = {}
    for line in toc_text.splitlines():
        m = re.match(r"^##\s*([A-Za-z0-9_-]+)\s*:\s*(.+?)\s*$", line)
        if m:
            headers[m.group(1)] = m.group(2)
    return headers


def inspect_license(
    owner: str,
    repo: str,
    repo_info: dict[str, Any],
    root_entries: list[dict[str, Any]],
    source: GitHubSource,
) -> tuple[bool, str, str | None]:
    """Empirically verify whether a root LICENSE file exists in the public repo."""
    root_license_file = None
    for entry in root_entries:
        if entry.get("type") == "file" and entry.get("name", "").lower() in ("license", "license.md", "license.txt"):
            root_license_file = entry["name"]
            break

    if not root_license_file:
        return False, "Source on GitHub", None

    spdx = (repo_info.get("license") or {}).get("spdx_id")
    if spdx and spdx not in ("NOASSERTION", "NONE"):
        label = f"{spdx} License" if spdx == "MIT" else spdx
        return True, label, root_license_file

    lic_text = source.fetch_text(owner, repo, root_license_file)
    first_lines = "\n".join(lic_text.splitlines()[:6])
    if "MIT License" in first_lines or "Permission is hereby granted, free of charge" in lic_text:
        return True, "MIT License", root_license_file
    if "Apache License" in first_lines:
        return True, "Apache-2.0", root_license_file

    raise DataGenerationError(f"Could not classify root LICENSE file '{root_license_file}' in {owner}/{repo}")


def verify_addon_metadata(
    owner: str,
    item: dict[str, Any],
    release_version: str,
    source: GitHubSource,
) -> tuple[str, dict[str, Any]]:
    toc_files = item.get("tocFiles") or []
    if len(toc_files) != 2:
        raise DataGenerationError(f"WoW addon {item['repo']} must specify both Retail and WoW Forever .toc files.")

    retail_toc = parse_toc_headers(source.fetch_text(owner, item["repo"], toc_files[0]))
    forever_toc = parse_toc_headers(source.fetch_text(owner, item["repo"], toc_files[1]))

    toc_ver = retail_toc.get("Version", "").lstrip("v")
    if toc_ver and toc_ver != release_version:
        raise DataGenerationError(
            f"Version mismatch in {item['repo']}: .toc has '{toc_ver}', latest release has '{release_version}'."
        )

    retail_ifaces = [x.strip() for x in retail_toc.get("Interface", "").split(",") if x.strip()]
    if not retail_ifaces:
        raise DataGenerationError(f"Missing Retail Interface header in {item['repo']}/{toc_files[0]}")
    retail_versions = [format_interface_num(x) for x in retail_ifaces]
    retail_min = retail_versions[-1]
    retail_max = retail_versions[0]
    retail_span = f"{retail_min} through {retail_max}" if len(retail_versions) > 1 else retail_max

    forever_iface = forever_toc.get("Interface", "").strip()
    if not forever_iface:
        raise DataGenerationError(f"Missing WoW Forever Interface header in {item['repo']}/{toc_files[1]}")

    lua_file = item.get("luaSlashFile")
    slash_primary = item.get("slashPrimary", "")
    if not lua_file or not slash_primary.startswith("/"):
        raise DataGenerationError(f"WoW addon {item['repo']} missing luaSlashFile or slashPrimary.")
    lua_src = source.fetch_text(owner, item["repo"], lua_file)
    if slash_primary not in lua_src:
        raise DataGenerationError(f"Primary slash command '{slash_primary}' not found in public {item['repo']}/{lua_file}")

    compat = f"World of Warcraft Retail ({retail_span} / Midnight) and WoW Forever ({forever_iface})"
    meta = {
        "retailMin": retail_min,
        "retailMax": retail_max,
        "retailRange": retail_span,
        "foreverInterface": forever_iface,
    }
    return compat, meta


def verify_app_or_tool_compatibility(
    owner: str,
    item: dict[str, Any],
    release_version: str,
    assets: list[dict[str, Any]],
    source: GitHubSource,
) -> tuple[str, dict[str, Any]]:
    meta: dict[str, Any] = {}
    if item.get("bundledAddonToc"):
        toc = parse_toc_headers(source.fetch_text(owner, item["repo"], item["bundledAddonToc"]))
        addon_title = toc.get("Title", "Bundled addon")
        addon_ver = toc.get("Version", "")
        ifaces = [format_interface_num(x) for x in toc.get("Interface", "").split(",") if x.strip()]
        iface_str = ", ".join(ifaces) if ifaces else "Retail"
        bridge_asset = next(
            (a["name"] for a in assets if "bridge" in a["name"].lower() and a["name"].lower().endswith(".zip")),
            None,
        )
        meta["bundledAddon"] = {
            "title": addon_title,
            "version": addon_ver,
            "interfaces": ifaces,
            "assetName": bridge_asset,
        }
        has_win_setup = any(a["name"].lower().endswith("-setup.exe") for a in assets)
        win_pkg = "Setup.exe installer or portable ZIP" if has_win_setup else "portable ZIP"
        return (
            f"Windows x64 ({win_pkg}) and macOS Universal (Apple Silicon & Intel); bundled {addon_title} v{addon_ver} (Retail {iface_str})",
            meta,
        )

    if item.get("manifestFile"):
        manifest = json.loads(source.fetch_text(owner, item["repo"], item["manifestFile"]))
        mver = str(manifest.get("version", "")).lstrip("v")
        if mver and mver != release_version:
            raise DataGenerationError(
                f"Version mismatch in {item['repo']}/{item['manifestFile']}: '{mver}' vs release '{release_version}'."
            )
        engines = manifest.get("engines") or {}
        if "orca" in engines:
            meta["engineName"] = "Orca"
            meta["engineVersion"] = engines["orca"]
            default_template = "Orca {engineVersion} (Windows, macOS, Linux)"
            template = str(item.get("compatibilityTemplate") or default_template)
            return template.format(engineName=meta["engineName"], engineVersion=meta["engineVersion"]), meta
        if "vscode" in engines:
            meta["engineName"] = "VS Code"
            meta["engineVersion"] = engines["vscode"]
            default_template = "Visual Studio Code {engineVersion} (Windows, macOS, Linux); manual .vsix for VS Code forks"
            template = str(item.get("compatibilityTemplate") or default_template)
            return template.format(engineName=meta["engineName"], engineVersion=meta["engineVersion"]), meta
        raise DataGenerationError(f"Unrecognized engines field in {item['repo']}/{item['manifestFile']}")

    static_compat = item.get("compatibilityStatic")
    if not static_compat:
        raise DataGenerationError(f"Missing compatibility source for {item['repo']}")
    return static_compat, meta


def _build_product_record(
    owner: str,
    item: dict[str, Any],
    source: GitHubSource,
) -> dict[str, Any]:
    repo = item["repo"]

    repo_info = source.fetch_json(f"repos/{owner}/{repo}")
    if not isinstance(repo_info, dict) or repo_info.get("private") is not False:
        raise DataGenerationError(f"Repo {owner}/{repo} is not public.")

    root_entries = source.fetch_json(f"repos/{owner}/{repo}/contents")
    if not isinstance(root_entries, list):
        raise DataGenerationError(f"Unexpected root contents payload for {owner}/{repo}.")
    has_lic, lic_label, lic_file = inspect_license(owner, repo, repo_info, root_entries, source)

    rel = source.fetch_json(f"repos/{owner}/{repo}/releases/latest")
    if not isinstance(rel, dict):
        raise DataGenerationError(f"Unexpected release payload for {owner}/{repo}.")
    tag = rel.get("tag_name") or ""
    version = tag.lstrip("v")
    published_at = (rel.get("published_at") or "")[:10]
    release_url = f"https://github.com/{owner}/{repo}/releases/latest"
    release_tag_url = rel.get("html_url") or release_url

    assets = [
        {
            "name": a["name"],
            "url": a["browser_download_url"],
            "sizeBytes": a.get("size", 0),
        }
        for a in rel.get("assets", [])
        if a.get("name") and a.get("browser_download_url")
    ]

    if item["category"] == "wow-addon":
        compatibility, compat_meta = verify_addon_metadata(owner, item, version, source)
    else:
        compatibility, compat_meta = verify_app_or_tool_compatibility(owner, item, version, assets, source)

    details = dict(item.get("details") or {})
    details.update(compat_meta)

    product_record: dict[str, Any] = {
        "repo": repo,
        "slug": item["slug"],
        "route": item["route"],
        "category": item["category"],
        "categoryLabel": item["categoryLabel"],
        "displayName": item["displayName"],
        "shortName": item["shortName"],
        "accent": item["accent"],
        "themeClass": item["themeClass"],
        "version": version,
        "tag": tag,
        "publishedAt": published_at,
        "repoUrl": f"https://github.com/{owner}/{repo}",
        "releaseUrl": release_url,
        "releaseTagUrl": release_tag_url,
        "issuesUrl": f"https://github.com/{owner}/{repo}/issues",
        "curseforgeUrl": item.get("curseforgeUrl"),
        "marketplaceUrl": item.get("marketplaceUrl"),
        "orcaPluginId": item.get("orcaPluginId"),
        "compatibility": compatibility,
        "details": details,
        "requirementsExtra": item.get("requirementsExtra", ""),
        "paletteCredit": item.get("paletteCredit"),
        "hasLicenseFile": has_lic,
        "licenseLabel": lic_label,
        "licenseFile": lic_file,
        "tagline": item["tagline"],
        "whatItSolves": item["whatItSolves"],
        "features": item["features"],
        "quickInstall": item["quickInstall"],
        "supportChannel": item["supportChannel"],
        "coverImage": item["coverImage"],
        "coverLabel": item["coverLabel"],
        "coverAlt": item["coverAlt"],
        "iconImage": item["iconImage"],
        "ogImage": item["ogImage"],
        "mediaGallery": item.get("mediaGallery", []),
        "locales": item.get("locales"),
        "slashPrimary": item.get("slashPrimary", ""),
        "slashAliases": item.get("slashAliases", []),
        "slashCommands": item.get("slashCommands", []),
        "specsSummary": item.get("specsSummary", ""),
        "relatedGuide": item.get("relatedGuide", "/guides/"),
        "assets": assets,
        "video": item.get("video"),
    }

    validate_product(product_record)
    return product_record


def generate_products_document(
    config: dict[str, Any],
    spec_items: list[dict[str, Any]],
    source: GitHubSource,
    *,
    max_workers: int = DEFAULT_MAX_WORKERS,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Generate and validate a products.json document using bounded concurrency preserving spec order."""
    validate_config(config)
    owner = config["githubOwner"]

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        generated_products = list(
            executor.map(lambda item: _build_product_record(owner, item, source), spec_items)
        )

    output_doc = {
        "schemaVersion": 1,
        "generatedAt": generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "githubOwner": owner,
        "productCount": len(generated_products),
        "products": generated_products,
    }
    validate_products_document(output_doc)
    return output_doc


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate data/products.json from live public GitHub releases (fail-closed).")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--validate-only",
        type=Path,
        default=None,
        help="Validate an existing products JSON file without querying GitHub API.",
    )
    args = parser.parse_args()

    if args.validate_only is not None:
        doc = json.loads(args.validate_only.read_text(encoding="utf-8"))
        try:
            prods = validate_products_document(doc)
        except CatalogValidationError as exc:
            fail(str(exc))
            return
        print(f"OK: validated {len(prods)} products in {args.validate_only}")
        return

    config = json.loads(args.config.read_text(encoding="utf-8"))
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    try:
        validate_config(config)
        spec_items = validate_catalog_spec(spec)
        output_doc = generate_products_document(config, spec_items, GhCliAdapter())
    except (CatalogValidationError, DataGenerationError) as exc:
        fail(str(exc))
        return

    serialized = json.dumps(output_doc, indent=2) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(serialized, encoding="utf-8", newline="\n")
    print(f"OK: generated {args.output} ({output_doc['productCount']} public products verified against live GitHub releases)")


if __name__ == "__main__":
    main()
