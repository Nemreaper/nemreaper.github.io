#!/usr/bin/env python3
"""
Orca Discover public plugin stats loader (https://orca.dev/plugins/stats.json).

Fetches and parses anonymous opt-in install counts for Orca plugins during
static site generation. Fails open to empty stats on any network error,
timeout, non-200 HTTP status, or malformed payload so site builds never break
and pages never render NaN or undefined.
"""

from __future__ import annotations

import http.client
import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ORCA_STATS_URL = "https://orca.dev/plugins/stats.json"
ORCA_DISCOVER_BASE_URL = "https://orca.dev/plugins/"
DEFAULT_TIMEOUT_SEC = 8.0
USER_AGENT = "nemreaper.github.io-builder/1.0"


def _is_non_negative_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val >= 0


def format_install_count(count: Any) -> str:
    """Format a non-negative integer install count with comma grouping, or '' if invalid."""
    if not _is_non_negative_int(count):
        return ""
    return f"{count:,}"


@dataclass(frozen=True)
class OrcaPluginStats:
    """Validated opt-in install counts for a single Orca Discover plugin."""

    plugin_id: str
    installs: int
    installs30d: int | None = None

    @property
    def discover_url(self) -> str:
        return f"{ORCA_DISCOVER_BASE_URL}{self.plugin_id}"

    @property
    def formatted_installs(self) -> str:
        return format_install_count(self.installs)

    @property
    def formatted_installs30d(self) -> str:
        return format_install_count(self.installs30d)


@dataclass(frozen=True)
class OrcaDiscoverStats:
    """Parsed snapshot of https://orca.dev/plugins/stats.json."""

    plugins: dict[str, OrcaPluginStats] = field(default_factory=dict)
    generated_at: str = ""
    note: str = ""

    def get(self, plugin_id: str | None) -> OrcaPluginStats | None:
        if not isinstance(plugin_id, str) or not plugin_id.strip():
            return None
        return self.plugins.get(plugin_id.strip())


def parse_orca_stats(payload: Any) -> OrcaDiscoverStats:
    """Parse an Orca Discover stats.json payload defensively without raising."""
    if not isinstance(payload, dict):
        return OrcaDiscoverStats()

    plugins_raw = payload.get("plugins")
    if not isinstance(plugins_raw, dict):
        return OrcaDiscoverStats()

    parsed: dict[str, OrcaPluginStats] = {}
    for raw_id, entry in plugins_raw.items():
        if not isinstance(raw_id, str) or not raw_id.strip():
            continue
        if not isinstance(entry, dict):
            continue
        installs = entry.get("installs")
        if not _is_non_negative_int(installs):
            continue
        raw_30d = entry.get("installs30d")
        installs30d = raw_30d if _is_non_negative_int(raw_30d) else None
        plugin_id = raw_id.strip()
        parsed[plugin_id] = OrcaPluginStats(
            plugin_id=plugin_id,
            installs=installs,
            installs30d=installs30d,
        )

    raw_gen = payload.get("generatedAt")
    generated_at = raw_gen.strip() if isinstance(raw_gen, str) else ""
    raw_note = payload.get("note")
    note = raw_note.strip() if isinstance(raw_note, str) else ""
    return OrcaDiscoverStats(plugins=parsed, generated_at=generated_at, note=note)


def load_orca_stats_file(path: Path) -> OrcaDiscoverStats:
    """Load and parse Orca Discover stats from a local JSON file, failing open to empty stats."""
    try:
        raw_text = path.read_text(encoding="utf-8")
        payload = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        print(f"WARN [orca-stats]: failed to read '{path}': {exc}", file=sys.stderr)
        return OrcaDiscoverStats()
    return parse_orca_stats(payload)


def fetch_orca_stats(
    url: str = ORCA_STATS_URL,
    *,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    opener: Callable[..., Any] | None = None,
) -> OrcaDiscoverStats:
    """Fetch and parse Orca Discover stats over HTTPS, failing open to empty stats on any error."""
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="GET",
    )
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            status = getattr(resp, "status", None)
            if status is None and hasattr(resp, "getcode"):
                status = resp.getcode()
            if status is not None and status != 200:
                print(
                    f"WARN [orca-stats]: unexpected HTTP status {status} from '{url}'; omitting stats.",
                    file=sys.stderr,
                )
                return OrcaDiscoverStats()
            raw_bytes = resp.read()
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (
        http.client.HTTPException,
        urllib.error.HTTPError,
        urllib.error.URLError,
        TimeoutError,
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        RecursionError,
        ValueError,
    ) as exc:
        print(
            f"WARN [orca-stats]: could not load '{url}' ({exc}); continuing without Orca Discover stats.",
            file=sys.stderr,
        )
        return OrcaDiscoverStats()
    return parse_orca_stats(payload)
