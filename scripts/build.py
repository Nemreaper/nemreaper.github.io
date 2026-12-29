#!/usr/bin/env python3
"""
Static site generator entry point for the Nemreaper public website (GitHub Pages output).

Reads config.json, data/catalog_spec.json, data/products.json, data/guides.json,
and data/faq.json (fail-closed via scripts/catalog_schema.py), prepares a single
SiteContext (scripts/site_context.py), renders all pages (scripts/html_renderer.py),
minifies CSS safely, and writes dist/ with .nojekyll, 404.html, robots.txt, and
sitemap.xml.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from catalog_schema import CatalogValidationError
from html_renderer import build_404_page, render_all_pages
from orca_stats import OrcaDiscoverStats, fetch_orca_stats, load_orca_stats_file
from site_context import build_site_context, e

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DEFAULT_CONFIG = ROOT / "config.json"
DEFAULT_SPEC = ROOT / "data" / "catalog_spec.json"
DEFAULT_DATA = ROOT / "data" / "products.json"
DEFAULT_GUIDES = ROOT / "data" / "guides.json"
DEFAULT_FAQ = ROOT / "data" / "faq.json"

CSS_STRING_OR_COMMENT_RE = re.compile(
    r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|/\*.*?\*/',
    flags=re.DOTALL,
)
CALC_START_RE = re.compile(r"calc\(", flags=re.IGNORECASE)


def fail(msg: str) -> None:
    print(f"ERROR [build fail-closed]: {msg}", file=sys.stderr)
    sys.exit(1)


def _protect_calc_expressions(css: str, protected: list[str]) -> str:
    """Replace balanced calc(...) expressions with placeholders, keeping internal operator spacing."""
    out: list[str] = []
    pos = 0
    length = len(css)
    while pos < length:
        match = CALC_START_RE.search(css, pos)
        if match is None:
            out.append(css[pos:])
            break
        start = match.start()
        out.append(css[pos:start])
        depth = 0
        idx = match.end() - 1
        while idx < length:
            ch = css[idx]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    idx += 1
                    break
            idx += 1
        raw_expr = css[start:idx]
        normalized = re.sub(r"\s+", " ", raw_expr)
        normalized = re.sub(r"\(\s+", "(", normalized)
        normalized = re.sub(r"\s+\)", ")", normalized)
        placeholder = f"\x00CSSPROT{len(protected)}\x00"
        protected.append(normalized)
        out.append(placeholder)
        pos = idx
    return "".join(out)


def minify_css(raw_css: str) -> str:
    """Token-safe CSS minifier preserving quoted strings and calc(...) operator spacing."""
    protected: list[str] = []

    def _strip_comments_keep_strings(match: re.Match[str]) -> str:
        quoted = match.group(1)
        if quoted is not None:
            placeholder = f"\x00CSSPROT{len(protected)}\x00"
            protected.append(quoted)
            return placeholder
        return ""

    no_comments = CSS_STRING_OR_COMMENT_RE.sub(_strip_comments_keep_strings, raw_css)
    with_calc_protected = _protect_calc_expressions(no_comments, protected)

    minified = re.sub(r"\s+", " ", with_calc_protected)
    minified = re.sub(r"\s*([{}:;,>+~])\s*", r"\1", minified)
    minified = minified.replace(";}", "}").strip()

    for idx in range(len(protected) - 1, -1, -1):
        minified = minified.replace(f"\x00CSSPROT{idx}\x00", protected[idx])
    return minified


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Nemreaper static site for GitHub Pages.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--guides", type=Path, default=DEFAULT_GUIDES)
    parser.add_argument("--faq", type=Path, default=DEFAULT_FAQ)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--orca-stats-file",
        type=Path,
        default=None,
        help="Optional local JSON file matching https://orca.dev/plugins/stats.json for offline builds.",
    )
    parser.add_argument(
        "--no-orca-stats",
        action="store_true",
        help="Skip fetching live Orca Discover stats during static site generation.",
    )
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    spec_doc = json.loads(args.spec.read_text(encoding="utf-8")) if args.spec.is_file() else None
    data = json.loads(args.data.read_text(encoding="utf-8"))
    guides_doc = json.loads(args.guides.read_text(encoding="utf-8"))
    faq_doc = json.loads(args.faq.read_text(encoding="utf-8"))

    if args.no_orca_stats:
        orca_stats = OrcaDiscoverStats()
    elif args.orca_stats_file is not None:
        orca_stats = load_orca_stats_file(args.orca_stats_file)
    else:
        orca_stats = fetch_orca_stats()

    try:
        ctx = build_site_context(
            config,
            data,
            guides_doc,
            faq_doc,
            ROOT,
            spec_doc=spec_doc,
            orca_stats=orca_stats,
        )
    except CatalogValidationError as exc:
        fail(str(exc))
        return

    out_dir = args.out or (ROOT / config.get("outputDir", "dist"))
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    assets_src = ROOT / "assets"
    if not assets_src.is_dir():
        fail(f"Missing assets directory: {assets_src}")
    shutil.copytree(assets_src, out_dir / "assets")
    for css_name in ("styles.css", "keybind-builder.css"):
        css_out = out_dir / "assets" / "css" / css_name
        if css_out.is_file():
            write_text(css_out, minify_css(css_out.read_text(encoding="utf-8")))

    write_text(out_dir / ".nojekyll", "")
    base_url = config["baseUrl"].rstrip("/")
    write_text(
        out_dir / "robots.txt",
        f"User-agent: *\nAllow: /\n\nSitemap: {base_url}/sitemap.xml\n",
    )

    pages = render_all_pages(ctx)
    sitemap_urls: list[str] = []
    for route, html_doc in pages:
        rel = route.strip("/")
        target = out_dir / "index.html" if not rel else (out_dir / rel / "index.html")
        write_text(target, html_doc)
        sitemap_urls.append(f"{base_url}{route}")

    write_text(out_dir / "404.html", build_404_page(ctx))

    lastmod = ctx.generated_at[:10]
    url_nodes = "\n".join(
        f"  <url><loc>{e(u)}</loc>{f'<lastmod>{e(lastmod)}</lastmod>' if lastmod else ''}</url>"
        for u in sitemap_urls
    )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{url_nodes}\n"
        "</urlset>\n"
    )
    write_text(out_dir / "sitemap.xml", sitemap_xml)

    print(f"OK: built {len(pages) + 1} HTML pages + sitemap.xml + robots.txt + .nojekyll into {out_dir}")


if __name__ == "__main__":
    main()
