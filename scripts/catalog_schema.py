#!/usr/bin/env python3
"""
Shared product-catalog schema validator for the Nemreaper public website.

Used by both scripts/generate_data.py and scripts/build.py so catalog validation
rules live in a single fail-closed module with dynamic product-count support.
"""

from __future__ import annotations

import json
from typing import Any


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

VALID_CATEGORIES: tuple[str, ...] = ("wow-addon", "wow-app", "dev-tool")


class CatalogValidationError(ValueError):
    """Raised when config, catalog spec, or products data fails validation."""


def validate_config(config: dict[str, Any]) -> None:
    """Validate site config.json fields."""
    if not isinstance(config, dict):
        raise CatalogValidationError("config.json must be a JSON object.")

    base_url = str(config.get("baseUrl", "")).rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        raise CatalogValidationError("config.json 'baseUrl' must start with http:// or https://")

    owner = config.get("githubOwner")
    if not isinstance(owner, str) or not owner.strip():
        raise CatalogValidationError("config.json missing githubOwner.")


def validate_catalog_spec(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate data/catalog_spec.json and return its non-empty product list."""
    if not isinstance(spec, dict):
        raise CatalogValidationError("catalog_spec.json must be a JSON object.")

    spec_items = spec.get("products")
    if not isinstance(spec_items, list) or len(spec_items) == 0:
        raise CatalogValidationError("catalog_spec.json must define a non-empty list of public products.")

    seen_repos: set[str] = set()
    seen_slugs: set[str] = set()
    for item in spec_items:
        if not isinstance(item, dict):
            raise CatalogValidationError("Each catalog_spec product entry must be a JSON object.")
        repo = item.get("repo")
        slug = item.get("slug")
        category = item.get("category")
        if not isinstance(repo, str) or not repo.strip():
            raise CatalogValidationError("catalog_spec entry missing 'repo'.")
        if not isinstance(slug, str) or not slug.strip():
            raise CatalogValidationError(f"catalog_spec entry '{repo}' missing 'slug'.")
        if category not in VALID_CATEGORIES:
            raise CatalogValidationError(
                f"catalog_spec entry '{repo}' has invalid category '{category}'."
            )
        if repo in seen_repos:
            raise CatalogValidationError(f"Duplicate repo '{repo}' in catalog_spec.json.")
        if slug in seen_slugs:
            raise CatalogValidationError(f"Duplicate slug '{slug}' in catalog_spec.json.")
        seen_repos.add(repo)
        seen_slugs.add(slug)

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
