#!/usr/bin/env python3
"""
Immutable site-build context preparation for the Nemreaper static website.

Validates inputs once via scripts/catalog_schema.py, computes catalog counts,
builds template tokens once per build, prepares rendered guide metadata, and
derives category subsets (including dev_tools) from catalog data.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from catalog_schema import (
    CatalogValidationError,
    validate_asset_references,
    validate_catalog_spec,
    validate_config,
    validate_faq_document,
    validate_guides_document,
    validate_products_document,
)
from orca_stats import OrcaDiscoverStats

TOKEN_RE = re.compile(r"\{\{([a-zA-Z0-9_]+)\}\}")


def e(text: Any) -> str:
    """HTML-escape any value with quote escaping enabled."""
    return html.escape(str(text), quote=True)


def read_image_dimensions(path: Path) -> tuple[int, int]:
    """Read pixel (width, height) from PNG or WebP headers using stdlib only."""
    raw = path.read_bytes()
    if len(raw) >= 24 and raw[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", raw[16:24])
        return width, height
    if len(raw) >= 30 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        chunk = raw[12:16]
        if chunk == b"VP8X":
            return (
                1 + int.from_bytes(raw[24:27], "little"),
                1 + int.from_bytes(raw[27:30], "little"),
            )
        if chunk == b"VP8 " and raw[23:26] == b"\x9d\x01\x2a":
            return (
                struct.unpack("<H", raw[26:28])[0] & 0x3FFF,
                struct.unpack("<H", raw[28:30])[0] & 0x3FFF,
            )
        if chunk == b"VP8L" and raw[20] == 0x2F:
            bits = struct.unpack("<I", raw[21:25])[0]
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    raise CatalogValidationError(f"Could not read PNG/WebP pixel dimensions from '{path}'.")


APP_CATEGORIES: tuple[str, ...] = ("wow-app", "desktop-app")


def compute_catalog_counts(products: list[dict[str, Any]]) -> dict[str, int]:
    addon_count = sum(1 for p in products if p["category"] == "wow-addon")
    wow_app_count = sum(1 for p in products if p["category"] in APP_CATEGORIES)
    keybind_count = sum(
        1
        for p in products
        if p["category"] in APP_CATEGORIES
        and ("keybind" in p["slug"].lower() or "keybind" in p["categoryLabel"].lower())
    )
    desktop_app_count = wow_app_count - keybind_count
    dev_tool_count = sum(1 for p in products if p["category"] == "dev-tool")
    return {
        "total": len(products),
        "addons": addon_count,
        "wow_apps": wow_app_count,
        "desktop_apps": desktop_app_count,
        "keybinds": keybind_count,
        "dev_tools": dev_tool_count,
    }


def _join_names(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f", and {items[-1]}"


def _format_license_breakdown_html(products: list[dict[str, Any]]) -> str:
    licensed = [p["displayName"] for p in products if p["hasLicenseFile"]]
    unlicensed = [p["displayName"] for p in products if not p["hasLicenseFile"]]
    parts: list[str] = []
    if licensed:
        verb = "repository ships" if len(licensed) == 1 else "repositories ship"
        parts.append(f"{len(licensed)} {verb} an open-source license ({e(_join_names(licensed))}).")
    if unlicensed:
        noun = "repository" if len(unlicensed) == 1 else "repositories"
        have = "has" if len(unlicensed) == 1 else "have"
        be = "is" if len(unlicensed) == 1 else "are"
        parts.append(
            f"{len(unlicensed)} {noun} ({e(_join_names(unlicensed))}) {have} no open-source "
            f"license yet and {be} labeled <strong>Source on GitHub</strong> across this site "
            f'and <a class="inline-link" href="/downloads/">All Downloads</a>.'
        )
    return " ".join(parts)


def build_template_tokens(
    config: dict[str, Any],
    products: list[dict[str, Any]],
) -> tuple[dict[str, str], dict[str, str]]:
    counts = compute_catalog_counts(products)
    by_slug = {p["slug"]: p for p in products}
    dps = by_slug.get("dps-alerts") or next((p for p in products if p["category"] == "wow-addon"), products[0])
    uiswap = by_slug.get("ui-swap") or dps
    pvp = by_slug.get("pvp-coach") or next((p for p in products if p["category"] == "wow-app"), products[0])
    keybinds = by_slug.get("keybinds") or pvp
    forever_kb = by_slug.get("forever-keybinds") or keybinds
    voice = by_slug.get("orca-voice") or next((p for p in products if p["category"] == "dev-tool"), products[0])

    dps_details = dps.get("details") or {}
    uiswap_details = uiswap.get("details") or {}
    kb_details = keybinds.get("details") or {}
    fkb_details = forever_kb.get("details") or {}
    voice_details = voice.get("details") or {}

    pvp_win_asset = next(
        (a["name"] for a in pvp["assets"] if a["name"].lower().endswith("-setup.exe")),
        None,
    ) or next(
        (a["name"] for a in pvp["assets"] if "windows" in a["name"].lower()),
        f"Nem-PvP-Coach-v{pvp['version']}-windows-x64-setup.exe",
    )
    pvp_mac_asset = next(
        (a["name"] for a in pvp["assets"] if "macos" in a["name"].lower()),
        f"Nem-PvP-Coach-v{pvp['version']}-macos-universal.zip",
    )
    kb_myslot_asset = next(
        (a["name"] for a in keybinds["assets"] if "myslot" in a["name"].lower()),
        f"Nem-WoW-Keybinds-v{keybinds['version']}-Myslot-Imports.zip",
    )
    fkb_myslot_asset = next(
        (a["name"] for a in forever_kb["assets"] if "myslot" in a["name"].lower()),
        f"Nem-WoW-Forever-Keybinds-v{forever_kb['version']}-Myslot-Imports.zip",
    )

    voice_hook_json = json.dumps(
        {
            "hooks": {
                "Stop": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": 'python "<voice folder>/speak_response.py"',
                            }
                        ]
                    }
                ]
            }
        },
        indent=2,
    )

    tokens: dict[str, str] = {
        "total_count": str(counts["total"]),
        "addon_count": str(counts["addons"]),
        "wow_app_count": str(counts["wow_apps"]),
        "desktop_app_count": str(counts["desktop_apps"]),
        "keybind_count": str(counts["keybinds"]),
        "dev_tool_count": str(counts["dev_tools"]),
        "retail_range": str(dps_details.get("retailRange", "Retail Midnight")),
        "forever_iface": str(dps_details.get("foreverInterface", "WoW Forever")),
        "dps_version": str(dps["version"]),
        "uiswap_version": str(uiswap["version"]),
        "loadout_count": str(uiswap_details.get("talentLoadoutCount", "")),
        "kb_patch": str(kb_details.get("wowPatch", "")),
        "kb_profiles": str(kb_details.get("profileCount", 80)),
        "kb_specs": str(kb_details.get("specCount", 40)),
        "kb_version": str(keybinds["version"]),
        "kb_release_url": str(keybinds["releaseUrl"]),
        "kb_myslot_asset": str(kb_myslot_asset),
        "fkb_patch": str(fkb_details.get("wowPatch", "1.60.1")),
        "fkb_profiles": str(fkb_details.get("profileCount", 28)),
        "fkb_classes": str(fkb_details.get("classCount", 9)),
        "fkb_version": str(forever_kb["version"]),
        "fkb_release_url": str(forever_kb["releaseUrl"]),
        "fkb_myslot_asset": str(fkb_myslot_asset),
        "pvp_win_asset": str(pvp_win_asset),
        "pvp_mac_asset": str(pvp_mac_asset),
        "voice_version": str(voice["version"]),
        "voice_orca_ver": str(voice_details.get("engineVersion", "")),
        "voice_issues_url": str(voice["issuesUrl"]),
        "voice_hook_json": voice_hook_json,
        "discord_url": str(config["wowDiscordUrl"]),
        "github_url": str(config["githubProfileUrl"]),
    }
    raw_tokens: dict[str, str] = {
        "license_breakdown_html": _format_license_breakdown_html(products),
    }
    return tokens, raw_tokens


def render_template(
    template: str,
    tokens: dict[str, str],
    *,
    raw_tokens: dict[str, str] | None = None,
    escape_values: bool = True,
) -> str:
    raw = raw_tokens or {}

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in raw:
            return raw[key]
        if key in tokens:
            return e(tokens[key]) if escape_values else tokens[key]
        raise CatalogValidationError(f"Unknown template token '{{{{{key}}}}}' in site data.")

    return TOKEN_RE.sub(_replace, template)


def prepare_guides(
    raw_guides: list[dict[str, Any]],
    tokens: dict[str, str],
    raw_tokens: dict[str, str],
) -> tuple[dict[str, Any], ...]:
    rendered_guides: list[dict[str, Any]] = []
    for g in raw_guides:
        section_blocks: list[str] = []
        for sec in g["sections"]:
            sec_id = e(sec["id"])
            step_num = e(sec["stepNum"])
            heading_html = render_template(sec["heading"], tokens, raw_tokens=raw_tokens, escape_values=True)
            body_html = render_template(sec["bodyHtml"], tokens, raw_tokens=raw_tokens, escape_values=True)
            section_blocks.append(
                f"""
        <section class="step-card" id="{sec_id}">
          <div class="step-head"><span class="step-num">{step_num}</span><h2>{heading_html}</h2></div>
          {body_html}
        </section>"""
            )
        rendered_guides.append(
            {
                "slug": g["slug"],
                "route": g["route"],
                "category": g["category"],
                "categoryLabel": g["categoryLabel"],
                "themeClass": g["themeClass"],
                "allowDiscord": bool(g["allowDiscord"]),
                "title": render_template(g["title"], tokens, escape_values=False),
                "shortTitle": render_template(g["shortTitle"], tokens, escape_values=False),
                "summary": render_template(g["summary"], tokens, escape_values=False),
                "estTime": g["estTime"],
                "toc": [tuple(pair) for pair in g["toc"]],
                "downloads": list(g["downloads"]),
                "ogImage": g["ogImage"],
                "sections_html": "\n".join(section_blocks),
            }
        )
    return tuple(rendered_guides)


@dataclass(frozen=True)
class SiteContext:
    """Immutable validated site context shared across all page renderers."""

    config: dict[str, Any]
    products: tuple[dict[str, Any], ...]
    products_by_slug: dict[str, dict[str, Any]]
    dev_tools: tuple[dict[str, Any], ...]
    counts: dict[str, int]
    tokens: dict[str, str]
    raw_tokens: dict[str, str]
    guides: tuple[dict[str, Any], ...]
    faq_sections: tuple[dict[str, Any], ...]
    image_dimensions: dict[str, tuple[int, int]]
    generated_at: str
    keybind_bundle_version: str
    keybind_asset_versions: dict[str, str]
    orca_stats: OrcaDiscoverStats = field(default_factory=OrcaDiscoverStats)


def build_site_context(
    config: dict[str, Any],
    data: dict[str, Any],
    guides_doc: dict[str, Any],
    faq_doc: dict[str, Any],
    root: Path,
    *,
    spec_doc: dict[str, Any] | None = None,
    orca_stats: OrcaDiscoverStats | None = None,
) -> SiteContext:
    """Validate all inputs and build an immutable SiteContext with single token preparation."""
    validate_config(config)
    if spec_doc is not None:
        validate_catalog_spec(spec_doc)
    products = validate_products_document(data)
    raw_guides = validate_guides_document(guides_doc)
    faq_sections = validate_faq_document(faq_doc)
    validate_asset_references(
        products,
        raw_guides,
        root,
        default_og_image=config.get("defaultOgImage"),
    )

    counts = compute_catalog_counts(products)
    tokens, raw_tokens = build_template_tokens(config, products)
    guides = prepare_guides(raw_guides, tokens, raw_tokens)
    dev_tools = tuple(p for p in products if p["category"] == "dev-tool")
    products_by_slug = {p["slug"]: p for p in products}
    image_dimensions: dict[str, tuple[int, int]] = {}
    for prod in products:
        for item in prod.get("mediaGallery") or []:
            src = item["src"]
            if src not in image_dimensions:
                image_dimensions[src] = read_image_dimensions(root / src.lstrip("/"))
        video = prod.get("video")
        if video:
            thumb = video["thumbnail"]
            if thumb not in image_dimensions:
                image_dimensions[thumb] = read_image_dimensions(root / thumb.lstrip("/"))

    kb_index_path = root / "assets" / "data" / "keybinds" / "index.json"
    kb_index = json.loads(kb_index_path.read_text(encoding="utf-8"))
    kb_bundle_ver = str(kb_index.get("bundleVersion", ""))
    kb_content_hash = str(kb_index.get("contentHash", ""))
    if not kb_bundle_ver:
        raise CatalogValidationError("Missing bundleVersion in assets/data/keybinds/index.json")

    def _asset_ver(rel_path: str) -> str:
        raw = (root / rel_path).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()[:8]
        return f"{kb_bundle_ver}-{digest}"

    kb_asset_versions = {
        "data": f"{kb_bundle_ver}-{kb_content_hash[:8]}" if kb_content_hash else kb_bundle_ver,
        "css": _asset_ver("assets/css/keybind-builder.css"),
        "codec": _asset_ver("assets/js/myslot-codec.js"),
        "app": _asset_ver("assets/js/keybind-builder.js"),
    }

    return SiteContext(
        config=config,
        products=tuple(products),
        products_by_slug=products_by_slug,
        dev_tools=dev_tools,
        counts=counts,
        tokens=tokens,
        raw_tokens=raw_tokens,
        guides=guides,
        faq_sections=tuple(faq_sections),
        image_dimensions=image_dimensions,
        generated_at=str(data.get("generatedAt", "")),
        keybind_bundle_version=kb_bundle_ver,
        keybind_asset_versions=kb_asset_versions,
        orca_stats=orca_stats if orca_stats is not None else OrcaDiscoverStats(),
    )
