#!/usr/bin/env python3
"""
Fail-closed public product data generator for the Nemreaper static website.

Reads:
  1. config.json (site settings & public GitHub owner)
  2. data/catalog_spec.json (exact 13-product public catalog specification)
  3. Live public GitHub API via `gh api` (releases, assets, root LICENSE file,
     addon .toc Interface headers, slash command presence, and plugin manifests)

Fails closed (exits non-zero) if any required public field is missing, any
repository is non-public, any license label contradicts the public repo, or
any product metadata is inconsistent.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config.json"
DEFAULT_SPEC = ROOT / "data" / "catalog_spec.json"
DEFAULT_OUTPUT = ROOT / "data" / "products.json"

REQUIRED_PRODUCT_FIELDS = [
    "repo",
    "slug",
    "route",
    "category",
    "categoryLabel",
    "displayName",
    "shortName",
    "accent",
    "themeClass",
    "version",
    "tag",
    "publishedAt",
    "repoUrl",
    "releaseUrl",
    "issuesUrl",
    "compatibility",
    "licenseLabel",
    "tagline",
    "whatItSolves",
    "features",
    "quickInstall",
    "supportChannel",
    "coverImage",
    "coverLabel",
    "coverAlt",
    "iconImage",
    "ogImage",
    "assets",
]


def fail(msg: str) -> None:
    print(f"ERROR [fail-closed]: {msg}", file=sys.stderr)
    sys.exit(1)


def gh_api_json(endpoint: str) -> Any:
    try:
        raw = subprocess.check_output(
            ["gh", "api", endpoint],
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        fail(f"GitHub API request failed for '{endpoint}': {exc.stderr.strip()}")
    except FileNotFoundError:
        fail("GitHub CLI ('gh') is required on PATH to query live public releases.")
    return json.loads(raw)


def gh_file_text(owner: str, repo: str, path: str) -> str:
    data = gh_api_json(f"repos/{owner}/{repo}/contents/{path}")
    if not isinstance(data, dict) or "content" not in data:
        fail(f"Expected file content at {owner}/{repo}/{path}")
    return base64.b64decode(data["content"]).decode("utf-8", errors="replace")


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

    lic_text = gh_file_text(owner, repo, root_license_file)
    first_lines = "\n".join(lic_text.splitlines()[:6])
    if "MIT License" in first_lines or "Permission is hereby granted, free of charge" in lic_text:
        return True, "MIT License", root_license_file
    if "Apache License" in first_lines:
        return True, "Apache-2.0", root_license_file

    fail(f"Could not classify root LICENSE file '{root_license_file}' in {owner}/{repo}")
    return False, "Source on GitHub", None


def verify_addon_metadata(owner: str, item: dict[str, Any], release_version: str) -> tuple[str, dict[str, Any]]:
    toc_files = item.get("tocFiles") or []
    if len(toc_files) != 2:
        fail(f"WoW addon {item['repo']} must specify both Retail and WoW Forever .toc files.")

    retail_toc = parse_toc_headers(gh_file_text(owner, item["repo"], toc_files[0]))
    forever_toc = parse_toc_headers(gh_file_text(owner, item["repo"], toc_files[1]))

    toc_ver = retail_toc.get("Version", "").lstrip("v")
    if toc_ver and toc_ver != release_version:
        fail(f"Version mismatch in {item['repo']}: .toc has '{toc_ver}', latest release has '{release_version}'.")

    retail_ifaces = [x.strip() for x in retail_toc.get("Interface", "").split(",") if x.strip()]
    if not retail_ifaces:
        fail(f"Missing Retail Interface header in {item['repo']}/{toc_files[0]}")
    retail_versions = [format_interface_num(x) for x in retail_ifaces]
    retail_min = retail_versions[-1]
    retail_max = retail_versions[0]
    retail_span = f"{retail_min} through {retail_max}" if len(retail_versions) > 1 else retail_max

    forever_iface = forever_toc.get("Interface", "").strip()
    if not forever_iface:
        fail(f"Missing WoW Forever Interface header in {item['repo']}/{toc_files[1]}")

    lua_file = item.get("luaSlashFile")
    slash_primary = item.get("slashPrimary", "")
    if not lua_file or not slash_primary.startswith("/"):
        fail(f"WoW addon {item['repo']} missing luaSlashFile or slashPrimary.")
    lua_src = gh_file_text(owner, item["repo"], lua_file)
    if slash_primary not in lua_src:
        fail(f"Primary slash command '{slash_primary}' not found in public {item['repo']}/{lua_file}")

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
) -> tuple[str, dict[str, Any]]:
    meta: dict[str, Any] = {}
    if item.get("bundledAddonToc"):
        toc = parse_toc_headers(gh_file_text(owner, item["repo"], item["bundledAddonToc"]))
        addon_title = toc.get("Title", "Bundled addon")
        addon_ver = toc.get("Version", "")
        ifaces = [format_interface_num(x) for x in toc.get("Interface", "").split(",") if x.strip()]
        iface_str = ", ".join(ifaces) if ifaces else "Retail"
        bridge_asset = next((a["name"] for a in assets if "bridge" in a["name"].lower() and a["name"].lower().endswith(".zip")), None)
        meta["bundledAddon"] = {
            "title": addon_title,
            "version": addon_ver,
            "interfaces": ifaces,
            "assetName": bridge_asset,
        }
        return (
            f"Windows x64 (portable ZIP) and macOS Universal (Apple Silicon & Intel); bundled {addon_title} v{addon_ver} (Retail {iface_str})",
            meta,
        )

    if item.get("manifestFile"):
        manifest = json.loads(gh_file_text(owner, item["repo"], item["manifestFile"]))
        mver = str(manifest.get("version", "")).lstrip("v")
        if mver and mver != release_version:
            fail(f"Version mismatch in {item['repo']}/{item['manifestFile']}: '{mver}' vs release '{release_version}'.")
        engines = manifest.get("engines") or {}
        if "orca" in engines:
            meta["engineName"] = "Orca"
            meta["engineVersion"] = engines["orca"]
            if item["repo"] == "Nem-Orca-Voice-Plugin":
                return f"Windows only; Orca {engines['orca']}, Python 3, edge-tts, and FFmpeg (ffplay)", meta
            return f"Orca {engines['orca']} (Windows, macOS, Linux)", meta
        if "vscode" in engines:
            meta["engineName"] = "VS Code"
            meta["engineVersion"] = engines["vscode"]
            return f"Visual Studio Code {engines['vscode']} (Windows, macOS, Linux); manual .vsix for VS Code forks", meta
        fail(f"Unrecognized engines field in {item['repo']}/{item['manifestFile']}")

    static_compat = item.get("compatibilityStatic")
    if not static_compat:
        fail(f"Missing compatibility source for {item['repo']}")
    return static_compat, meta


def validate_product(prod: dict[str, Any]) -> None:
    for field in REQUIRED_PRODUCT_FIELDS:
        val = prod.get(field)
        if val is None or val == "" or (isinstance(val, list) and len(val) == 0):
            fail(f"Product '{prod.get('repo', '?')}' is missing required field '{field}'.")

    if not isinstance(prod.get("hasLicenseFile"), bool):
        fail(f"Product '{prod['repo']}' has non-boolean hasLicenseFile.")

    if not prod["hasLicenseFile"]:
        if prod["licenseLabel"] != "Source on GitHub":
            fail(f"Product '{prod['repo']}' has no LICENSE file; licenseLabel must be 'Source on GitHub'.")
    else:
        if "Source on GitHub" in prod["licenseLabel"]:
            fail(f"Product '{prod['repo']}' has a LICENSE file; licenseLabel should reflect its license.")

    if prod["category"] == "wow-addon":
        if not prod.get("curseforgeUrl"):
            fail(f"WoW addon '{prod['repo']}' missing curseforgeUrl.")
        if not prod.get("slashCommands"):
            fail(f"WoW addon '{prod['repo']}' missing slashCommands.")
        locales = prod.get("locales") or {}
        if "all 11 wow locales" not in locales.get("summary", "").lower() and "all 11 wow locales" not in locales.get("detail", "").lower():
            fail(f"WoW addon '{prod['repo']}' must document 'all 11 WoW locales'.")

    if prod["category"] == "dev-tool":
        if prod["supportChannel"] != "github-issues-only":
            fail(f"Dev tool '{prod['repo']}' must use supportChannel 'github-issues-only'.")
        if "discord.gg" in json.dumps(prod).lower():
            fail(f"Dev tool '{prod['repo']}' must never contain a Discord link.")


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
        prods = doc.get("products")
        if not isinstance(prods, list) or len(prods) != 13:
            fail(f"Expected exactly 13 products, found {0 if not isinstance(prods, list) else len(prods)}.")
        for p in prods:
            validate_product(p)
        print(f"OK: validated {len(prods)} products in {args.validate_only}")
        return

    config = json.loads(args.config.read_text(encoding="utf-8"))
    owner = config.get("githubOwner")
    if not owner:
        fail("config.json missing githubOwner.")

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    spec_items = spec.get("products")
    if not isinstance(spec_items, list) or len(spec_items) != 13:
        fail("catalog_spec.json must define exactly 13 public products.")

    generated_products: list[dict[str, Any]] = []

    for item in spec_items:
        repo = item["repo"]

        repo_info = gh_api_json(f"repos/{owner}/{repo}")
        if repo_info.get("private") is not False:
            fail(f"Repo {owner}/{repo} is not public.")

        root_entries = gh_api_json(f"repos/{owner}/{repo}/contents")
        has_lic, lic_label, lic_file = inspect_license(owner, repo, repo_info, root_entries)

        rel = gh_api_json(f"repos/{owner}/{repo}/releases/latest")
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
            compatibility, compat_meta = verify_addon_metadata(owner, item, version)
        else:
            compatibility, compat_meta = verify_app_or_tool_compatibility(owner, item, version, assets)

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
        generated_products.append(product_record)

    output_doc = {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "githubOwner": owner,
        "productCount": len(generated_products),
        "products": generated_products,
    }

    serialized = json.dumps(output_doc, indent=2) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(serialized, encoding="utf-8")
    print(f"OK: generated {args.output} ({len(generated_products)} public products verified against live GitHub releases)")


if __name__ == "__main__":
    main()
