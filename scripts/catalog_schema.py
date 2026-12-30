#!/usr/bin/env python3
"""
Shared product-catalog schema validator for the Nemreaper public website.

Used by both scripts/generate_data.py and scripts/build.py so catalog validation
rules live in a single fail-closed module with dynamic product-count support.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

REQUIRED_CATALOG_SPEC_STRINGS: tuple[str, ...] = (
    "repo",
    "slug",
    "route",
    "category",
    "categoryLabel",
    "displayName",
    "shortName",
    "accent",
    "themeClass",
    "tagline",
    "whatItSolves",
    "requirementsExtra",
    "quickInstall",
    "supportChannel",
    "coverImage",
    "coverLabel",
    "coverAlt",
    "iconImage",
    "ogImage",
    "specsSummary",
    "relatedGuide",
)

REQUIRED_PRODUCT_FIELDS: tuple[str, ...] = (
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
)

REQUIRED_GUIDE_STRINGS: tuple[str, ...] = (
    "slug",
    "route",
    "category",
    "categoryLabel",
    "themeClass",
    "title",
    "shortTitle",
    "summary",
    "estTime",
    "ogImage",
)

VALID_CATEGORIES: tuple[str, ...] = ("wow-addon", "wow-app", "desktop-app", "dev-tool")
VALID_GUIDE_CATEGORIES: tuple[str, ...] = ("wow", "dev")


class CatalogValidationError(ValueError):
    """Raised when config, catalog spec, guides, FAQ, or products data fails validation."""


def _is_non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and bool(val.strip())


def _is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _validate_media_gallery(gallery: Any, owner_label: str) -> None:
    if gallery is None:
        return
    if not isinstance(gallery, list):
        raise CatalogValidationError(f"{owner_label} 'mediaGallery' must be a list.")
    for idx, entry in enumerate(gallery):
        if not isinstance(entry, dict):
            raise CatalogValidationError(f"{owner_label} mediaGallery[{idx}] must be an object.")
        for key in ("src", "alt", "badge", "caption"):
            if not _is_non_empty_str(entry.get(key)):
                raise CatalogValidationError(
                    f"{owner_label} mediaGallery[{idx}] missing required '{key}'."
                )


def _validate_slash_commands(commands: Any, owner_label: str) -> None:
    if commands is None:
        return
    if not isinstance(commands, list):
        raise CatalogValidationError(f"{owner_label} 'slashCommands' must be a list.")
    for idx, entry in enumerate(commands):
        if not isinstance(entry, dict):
            raise CatalogValidationError(f"{owner_label} slashCommands[{idx}] must be an object.")
        for key in ("cmd", "desc"):
            if not _is_non_empty_str(entry.get(key)):
                raise CatalogValidationError(
                    f"{owner_label} slashCommands[{idx}] missing required '{key}'."
                )


ALLOWED_VIDEO_KEYS: frozenset[str] = frozenset(
    {"url", "thumbnail", "thumbnailAlt", "title", "caption", "duration"}
)
ORCA_PLUGIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*\.[a-z0-9][a-z0-9-]*$")


def _validate_orca_plugin_id(plugin_id: Any, owner_label: str) -> None:
    if plugin_id is None:
        return
    if not isinstance(plugin_id, str) or not ORCA_PLUGIN_ID_RE.match(plugin_id):
        raise CatalogValidationError(
            f"{owner_label} 'orcaPluginId' must match '<publisher>.<plugin-id>' (got {plugin_id!r})."
        )


def _validate_video(video: Any, owner_label: str) -> None:
    if video is None:
        return
    if not isinstance(video, dict):
        raise CatalogValidationError(f"{owner_label} 'video' must be an object or null.")
    unknown = set(video.keys()) - ALLOWED_VIDEO_KEYS
    if unknown:
        raise CatalogValidationError(
            f"{owner_label} 'video' contains unsupported keys {sorted(unknown)} "
            "(external embeds/iframes are forbidden under strict CSP)."
        )
    for key in sorted(ALLOWED_VIDEO_KEYS):
        if not _is_non_empty_str(video.get(key)):
            raise CatalogValidationError(f"{owner_label} video missing required '{key}'.")
    url = video["url"].strip()
    if not url.startswith(("https://youtu.be/", "https://www.youtube.com/watch?v=")):
        raise CatalogValidationError(
            f"{owner_label} video.url must be an external YouTube watch/short link, not an embed."
        )
    if "autoplay" in url.lower():
        raise CatalogValidationError(f"{owner_label} video.url must not contain autoplay.")
    thumb = video["thumbnail"].strip()
    if not thumb.startswith("/assets/"):
        raise CatalogValidationError(
            f"{owner_label} video.thumbnail must be a local '/assets/...' static image."
        )


def validate_config(config: dict[str, Any]) -> None:
    """Validate site config.json fields."""
    if not isinstance(config, dict):
        raise CatalogValidationError("config.json must be a JSON object.")

    base_url = str(config.get("baseUrl", "")).rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        raise CatalogValidationError("config.json 'baseUrl' must start with http:// or https://")

    owner = config.get("githubOwner")
    if not _is_non_empty_str(owner):
        raise CatalogValidationError("config.json missing githubOwner.")

    for key in ("siteName", "siteTagline", "githubProfileUrl", "wowDiscordUrl", "wowDiscordLabel", "defaultOgImage"):
        if not _is_non_empty_str(config.get(key)):
            raise CatalogValidationError(f"config.json missing required '{key}'.")


def validate_catalog_spec(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate data/catalog_spec.json and return its non-empty product list."""
    if not isinstance(spec, dict):
        raise CatalogValidationError("catalog_spec.json must be a JSON object.")

    spec_items = spec.get("products")
    if not isinstance(spec_items, list) or len(spec_items) == 0:
        raise CatalogValidationError("catalog_spec.json must define a non-empty list of public products.")

    seen_repos: set[str] = set()
    seen_slugs: set[str] = set()
    seen_routes: set[str] = set()
    for item in spec_items:
        if not isinstance(item, dict):
            raise CatalogValidationError("Each catalog_spec product entry must be a JSON object.")
        repo = item.get("repo")
        label = f"catalog_spec entry '{repo or '?'}'"
        for field in REQUIRED_CATALOG_SPEC_STRINGS:
            if not _is_non_empty_str(item.get(field)):
                raise CatalogValidationError(f"{label} missing required '{field}'.")

        features = item.get("features")
        if not isinstance(features, list) or not features or not all(_is_non_empty_str(f) for f in features):
            raise CatalogValidationError(f"{label} must define a non-empty list of feature strings.")

        route = item["route"]
        if not (route.startswith("/") and route.endswith("/")):
            raise CatalogValidationError(f"{label} route '{route}' must start and end with '/'.")

        category = item["category"]
        if category not in VALID_CATEGORIES:
            raise CatalogValidationError(f"{label} has invalid category '{category}'.")

        _validate_media_gallery(item.get("mediaGallery"), label)
        _validate_slash_commands(item.get("slashCommands"), label)
        _validate_video(item.get("video"), label)
        _validate_orca_plugin_id(item.get("orcaPluginId"), label)

        if category == "wow-addon":
            if not _is_non_empty_str(item.get("curseforgeUrl")):
                raise CatalogValidationError(f"{label} missing curseforgeUrl.")
            toc_files = item.get("tocFiles")
            if (
                not isinstance(toc_files, list)
                or len(toc_files) != 2
                or not all(_is_non_empty_str(t) for t in toc_files)
            ):
                raise CatalogValidationError(f"{label} must define 2 tocFiles.")
            if not _is_non_empty_str(item.get("luaSlashFile")):
                raise CatalogValidationError(f"{label} missing luaSlashFile.")
            if not _is_non_empty_str(item.get("slashPrimary")) or not item["slashPrimary"].startswith("/"):
                raise CatalogValidationError(f"{label} missing valid slashPrimary.")
            if not item.get("slashCommands"):
                raise CatalogValidationError(f"{label} missing slashCommands.")
            locales = item.get("locales")
            if not isinstance(locales, dict) or not isinstance(locales.get("codes"), list) or not locales["codes"]:
                raise CatalogValidationError(f"{label} missing valid locales block.")
        else:
            if not any(
                _is_non_empty_str(item.get(k))
                for k in ("bundledAddonToc", "manifestFile", "compatibilityStatic")
            ):
                raise CatalogValidationError(
                    f"{label} must define bundledAddonToc, manifestFile, or compatibilityStatic."
                )

        if category == "dev-tool":
            if item["supportChannel"] != "github-issues-only":
                raise CatalogValidationError(f"{label} must use supportChannel 'github-issues-only'.")
            if "discord.gg" in json.dumps(item).lower():
                raise CatalogValidationError(f"{label} must never contain a Discord link.")

        slug = item["slug"]
        if repo in seen_repos:
            raise CatalogValidationError(f"Duplicate repo '{repo}' in catalog_spec.json.")
        if slug in seen_slugs:
            raise CatalogValidationError(f"Duplicate slug '{slug}' in catalog_spec.json.")
        if route in seen_routes:
            raise CatalogValidationError(f"Duplicate route '{route}' in catalog_spec.json.")
        seen_repos.add(repo)
        seen_slugs.add(slug)
        seen_routes.add(route)

    return spec_items


def validate_product(prod: dict[str, Any]) -> None:
    """Validate a single product record from data/products.json."""
    if not isinstance(prod, dict):
        raise CatalogValidationError("Each product entry must be a JSON object.")

    repo_name = str(prod.get("repo", "?"))
    for field in REQUIRED_PRODUCT_FIELDS:
        val = prod.get(field)
        if val is None or val == "" or (isinstance(val, list) and len(val) == 0):
            raise CatalogValidationError(
                f"Product '{repo_name}' is missing required field '{field}'."
            )

    if prod["category"] not in VALID_CATEGORIES:
        raise CatalogValidationError(
            f"Product '{repo_name}' has invalid category '{prod['category']}'."
        )

    if not isinstance(prod.get("hasLicenseFile"), bool):
        raise CatalogValidationError(f"Product '{repo_name}' has non-boolean hasLicenseFile.")

    if not prod["hasLicenseFile"]:
        if prod["licenseLabel"] != "Source on GitHub":
            raise CatalogValidationError(
                f"Product '{repo_name}' has no LICENSE file; licenseLabel must be 'Source on GitHub'."
            )
    else:
        if "Source on GitHub" in prod["licenseLabel"]:
            raise CatalogValidationError(
                f"Product '{repo_name}' has a LICENSE file; licenseLabel should reflect its license."
            )

    _validate_media_gallery(prod.get("mediaGallery"), f"Product '{repo_name}'")
    _validate_slash_commands(prod.get("slashCommands"), f"Product '{repo_name}'")
    _validate_video(prod.get("video"), f"Product '{repo_name}'")
    _validate_orca_plugin_id(prod.get("orcaPluginId"), f"Product '{repo_name}'")

    if prod["category"] == "wow-addon":
        if not prod.get("curseforgeUrl"):
            raise CatalogValidationError(f"WoW addon '{repo_name}' missing curseforgeUrl.")
        if not prod.get("slashCommands"):
            raise CatalogValidationError(f"WoW addon '{repo_name}' missing slashCommands.")
        locales = prod.get("locales") or {}
        summary = str(locales.get("summary", "")).lower()
        detail = str(locales.get("detail", "")).lower()
        if "all 11 wow locales" not in summary and "all 11 wow locales" not in detail:
            raise CatalogValidationError(
                f"WoW addon '{repo_name}' must document 'all 11 WoW locales'."
            )

    if prod["category"] == "dev-tool":
        if prod["supportChannel"] != "github-issues-only":
            raise CatalogValidationError(
                f"Dev tool '{repo_name}' must use supportChannel 'github-issues-only'."
            )
        if "discord.gg" in json.dumps(prod).lower():
            raise CatalogValidationError(
                f"Dev tool '{repo_name}' must never contain a Discord link."
            )


def validate_products_document(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate a products.json document and return its non-empty validated product list."""
    if not isinstance(data, dict):
        raise CatalogValidationError("data/products.json must be a JSON object.")

    products = data.get("products")
    if not isinstance(products, list) or len(products) == 0:
        raise CatalogValidationError(
            "data/products.json must contain a non-empty list of public products."
        )

    product_count = data.get("productCount")
    if not _is_strict_int(product_count) or product_count != len(products):
        raise CatalogValidationError(
            f"data/products.json productCount ({product_count!r}) does not match len(products) ({len(products)})."
        )

    seen_repos: set[str] = set()
    seen_slugs: set[str] = set()
    seen_routes: set[str] = set()
    for prod in products:
        validate_product(prod)
        repo = prod["repo"]
        slug = prod["slug"]
        route = prod["route"]
        if repo in seen_repos:
            raise CatalogValidationError(f"Duplicate repo '{repo}' in data/products.json.")
        if slug in seen_slugs:
            raise CatalogValidationError(f"Duplicate slug '{slug}' in data/products.json.")
        if route in seen_routes:
            raise CatalogValidationError(f"Duplicate route '{route}' in data/products.json.")
        seen_repos.add(repo)
        seen_slugs.add(slug)
        seen_routes.add(route)

    return products


def validate_guides_document(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate data/guides.json and return its non-empty guide list."""
    if not isinstance(data, dict):
        raise CatalogValidationError("data/guides.json must be a JSON object.")

    guides = data.get("guides")
    if not isinstance(guides, list) or len(guides) == 0:
        raise CatalogValidationError("data/guides.json must contain a non-empty 'guides' list.")

    seen_slugs: set[str] = set()
    seen_routes: set[str] = set()
    for guide in guides:
        if not isinstance(guide, dict):
            raise CatalogValidationError("Each guide entry in data/guides.json must be an object.")
        slug = guide.get("slug")
        label = f"Guide '{slug or '?'}'"
        for field in REQUIRED_GUIDE_STRINGS:
            if not _is_non_empty_str(guide.get(field)):
                raise CatalogValidationError(f"{label} missing required '{field}'.")

        route = guide["route"]
        if not (route.startswith("/") and route.endswith("/")):
            raise CatalogValidationError(f"{label} route '{route}' must start and end with '/'.")

        if guide["category"] not in VALID_GUIDE_CATEGORIES:
            raise CatalogValidationError(f"{label} has invalid category '{guide['category']}'.")

        if not isinstance(guide.get("allowDiscord"), bool):
            raise CatalogValidationError(f"{label} 'allowDiscord' must be a boolean.")
        if not guide["allowDiscord"] and "discord.gg" in json.dumps(guide).lower():
            raise CatalogValidationError(f"{label} has allowDiscord=false but contains a Discord link.")

        downloads = guide.get("downloads")
        if not isinstance(downloads, list) or not downloads or not all(_is_non_empty_str(d) for d in downloads):
            raise CatalogValidationError(f"{label} must define a non-empty list of download slugs.")

        sections = guide.get("sections")
        if not isinstance(sections, list) or len(sections) == 0:
            raise CatalogValidationError(f"{label} must define a non-empty 'sections' list.")

        section_ids: set[str] = set()
        for idx, sec in enumerate(sections):
            if not isinstance(sec, dict):
                raise CatalogValidationError(f"{label} sections[{idx}] must be an object.")
            sec_id = sec.get("id")
            if not _is_non_empty_str(sec_id):
                raise CatalogValidationError(f"{label} sections[{idx}] missing required 'id'.")
            if sec_id in section_ids:
                raise CatalogValidationError(f"{label} has duplicate section id '{sec_id}'.")
            section_ids.add(sec_id)
            if not _is_strict_int(sec.get("stepNum")) or sec["stepNum"] < 1:
                raise CatalogValidationError(f"{label} sections[{idx}] 'stepNum' must be a positive integer.")
            for key in ("heading", "bodyHtml"):
                if not _is_non_empty_str(sec.get(key)):
                    raise CatalogValidationError(f"{label} sections[{idx}] missing required '{key}'.")

        toc = guide.get("toc")
        if not isinstance(toc, list) or len(toc) == 0:
            raise CatalogValidationError(f"{label} must define a non-empty 'toc' list.")
        for idx, entry in enumerate(toc):
            if (
                not isinstance(entry, (list, tuple))
                or len(entry) != 2
                or not _is_non_empty_str(entry[0])
                or not _is_non_empty_str(entry[1])
            ):
                raise CatalogValidationError(f"{label} toc[{idx}] must be a [href, label] pair.")
            href = entry[0]
            if not href.startswith("#") or href[1:] not in section_ids:
                raise CatalogValidationError(
                    f"{label} toc[{idx}] target '{href}' does not match any section id."
                )

        if slug in seen_slugs:
            raise CatalogValidationError(f"Duplicate guide slug '{slug}' in data/guides.json.")
        if route in seen_routes:
            raise CatalogValidationError(f"Duplicate guide route '{route}' in data/guides.json.")
        seen_slugs.add(slug)
        seen_routes.add(route)

    return guides


def validate_faq_document(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate data/faq.json and return its non-empty section list."""
    if not isinstance(data, dict):
        raise CatalogValidationError("data/faq.json must be a JSON object.")

    sections = data.get("sections")
    if not isinstance(sections, list) or len(sections) == 0:
        raise CatalogValidationError("data/faq.json must contain a non-empty 'sections' list.")

    seen_ids: set[str] = set()
    for idx, sec in enumerate(sections):
        if not isinstance(sec, dict):
            raise CatalogValidationError(f"FAQ sections[{idx}] must be an object.")
        sec_id = sec.get("id")
        if sec_id is not None:
            if not _is_non_empty_str(sec_id):
                raise CatalogValidationError(f"FAQ sections[{idx}] 'id' must be null or a non-empty string.")
            if sec_id in seen_ids:
                raise CatalogValidationError(f"Duplicate FAQ section id '{sec_id}'.")
            seen_ids.add(sec_id)
        if not isinstance(sec.get("alt"), bool):
            raise CatalogValidationError(f"FAQ sections[{idx}] 'alt' must be a boolean.")
        for key in ("eyebrow", "heading"):
            if not _is_non_empty_str(sec.get(key)):
                raise CatalogValidationError(f"FAQ sections[{idx}] missing required '{key}'.")
        items = sec.get("items")
        if not isinstance(items, list) or len(items) == 0:
            raise CatalogValidationError(f"FAQ sections[{idx}] must contain a non-empty 'items' list.")
        for item_idx, item in enumerate(items):
            if not isinstance(item, dict):
                raise CatalogValidationError(f"FAQ sections[{idx}].items[{item_idx}] must be an object.")
            if not isinstance(item.get("open"), bool):
                raise CatalogValidationError(f"FAQ sections[{idx}].items[{item_idx}] 'open' must be a boolean.")
            for key in ("question", "answerHtml"):
                if not _is_non_empty_str(item.get(key)):
                    raise CatalogValidationError(
                        f"FAQ sections[{idx}].items[{item_idx}] missing required '{key}'."
                    )

    return sections


def _check_local_asset(rel_url: Any, owner_label: str, field: str, root: Path) -> None:
    if not _is_non_empty_str(rel_url) or not rel_url.startswith("/"):
        raise CatalogValidationError(f"{owner_label} '{field}' must be a root-relative path starting with '/'.")
    rel_path = Path(rel_url.lstrip("/"))
    if ".." in rel_path.parts:
        raise CatalogValidationError(f"{owner_label} '{field}' must not contain parent directory traversal.")
    if not (root / rel_path).is_file():
        raise CatalogValidationError(f"{owner_label} '{field}' references missing local asset '{rel_url}'.")


def validate_asset_references(
    products: list[dict[str, Any]],
    guides: list[dict[str, Any]],
    root: Path,
    *,
    default_og_image: str | None = None,
) -> None:
    """Validate that all local image assets and relatedGuide routes exist on disk."""
    valid_guide_routes = {"/guides/", *(g["route"] for g in guides)}

    if default_og_image is not None:
        _check_local_asset(default_og_image, "config.json", "defaultOgImage", root)

    for prod in products:
        label = f"Product '{prod.get('repo', '?')}'"
        for field in ("coverImage", "iconImage", "ogImage"):
            _check_local_asset(prod.get(field), label, field, root)
        for idx, item in enumerate(prod.get("mediaGallery") or []):
            _check_local_asset(item.get("src"), label, f"mediaGallery[{idx}].src", root)
        if prod.get("video"):
            _check_local_asset(prod["video"].get("thumbnail"), label, "video.thumbnail", root)
        related_guide = prod.get("relatedGuide")
        if related_guide not in valid_guide_routes:
            raise CatalogValidationError(
                f"{label} relatedGuide '{related_guide}' does not match any guide route."
            )

    for guide in guides:
        _check_local_asset(guide.get("ogImage"), f"Guide '{guide.get('slug', '?')}'", "ogImage", root)
