#!/usr/bin/env python3
"""
Static site generator for the Nemreaper public website (GitHub Pages output).

Reads config.json and data/products.json (fail-closed) and builds plain static
HTML, minified CSS, JS, compressed assets, robots.txt, sitemap.xml, 404.html,
and .nojekyll into the configured output directory (default: dist/).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config.json"
DEFAULT_DATA = ROOT / "data" / "products.json"

CSP_CONTENT = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self'; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'none';"
)

NAV_ITEMS = [
    ("WoW Addons", "/wow/addons/", "addons"),
    ("WoW Apps", "/wow/apps/", "apps"),
    ("Dev Tools", "/tools/", "tools"),
    ("Guides", "/guides/", "guides"),
    ("Downloads", "/downloads/", "downloads"),
    ("FAQ", "/faq/", "faq"),
]

REQUIRED_PRODUCT_KEYS = [
    "repo", "slug", "route", "category", "categoryLabel", "displayName",
    "shortName", "accent", "themeClass", "version", "tag", "publishedAt",
    "repoUrl", "releaseUrl", "issuesUrl", "compatibility", "licenseLabel",
    "tagline", "whatItSolves", "features", "quickInstall", "supportChannel",
    "coverImage", "coverLabel", "coverAlt", "iconImage", "ogImage", "assets",
]


def fail(msg: str) -> None:
    print(f"ERROR [build fail-closed]: {msg}", file=sys.stderr)
    sys.exit(1)


def e(text: Any) -> str:
    return html.escape(str(text), quote=True)


def fmt_bytes(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n} B"


def validate_inputs(config: dict[str, Any], data: dict[str, Any]) -> list[dict[str, Any]]:
    base_url = config.get("baseUrl", "").rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        fail("config.json 'baseUrl' must start with http:// or https://")

    products = data.get("products")
    if not isinstance(products, list) or len(products) != 13:
        fail("data/products.json must contain exactly 13 public products.")

    for p in products:
        for k in REQUIRED_PRODUCT_KEYS:
            v = p.get(k)
            if v is None or v == "" or (isinstance(v, list) and len(v) == 0):
                fail(f"Product '{p.get('repo', '?')}' missing required field '{k}'.")
        if not isinstance(p.get("hasLicenseFile"), bool):
            fail(f"Product '{p['repo']}' missing boolean 'hasLicenseFile'.")
        if not p["hasLicenseFile"] and p["licenseLabel"] != "Source on GitHub":
            fail(f"Product '{p['repo']}' has no LICENSE file; licenseLabel must be 'Source on GitHub'.")
        if p["category"] == "dev-tool" and p["supportChannel"] != "github-issues-only":
            fail(f"Dev tool '{p['repo']}' must use github-issues-only support.")
    return products


def render_video_slot(video: dict[str, Any] | None) -> str:
    """Reusable video slot component; omitted unless product.video is set."""
    if not video or not video.get("embedUrl") or not video.get("poster"):
        return ""
    title = e(video.get("title", "Video walkthrough"))
    poster = e(video["poster"])
    embed_url = e(video["embedUrl"])
    return f"""
    <section class="section section-alt">
      <div class="container">
        <div class="video-slot" data-embed-url="{embed_url}">
          <img class="video-poster" src="{poster}" alt="{title}" loading="lazy">
          <div class="video-overlay">
            <button class="video-play-btn" type="button">Play {title}</button>
          </div>
        </div>
      </div>
    </section>"""


def license_badge(prod: dict[str, Any]) -> str:
    cls = "badge badge-license-mit" if prod["hasLicenseFile"] else "badge badge-license-source"
    return f'<span class="{cls}">{e(prod["licenseLabel"])}</span>'


def primary_download_link(prod: dict[str, Any]) -> tuple[str, str]:
    if prod.get("curseforgeUrl"):
        return prod["curseforgeUrl"], "CurseForge"
    if prod.get("marketplaceUrl"):
        return prod["marketplaceUrl"], "VS Code Marketplace"
    return prod["releaseUrl"], "GitHub Releases"


def render_page(
    *,
    config: dict[str, Any],
    route: str,
    title: str,
    description: str,
    og_image: str,
    active_nav: str,
    body_html: str,
    theme_class: str = "",
    allow_discord: bool = True,
    noindex: bool = False,
) -> str:
    base_url = config["baseUrl"].rstrip("/")
    canonical = f"{base_url}{route}"
    og_image_abs = f"{base_url}{og_image}" if og_image.startswith("/") else og_image
    github_url = config["githubProfileUrl"]
    discord_url = config["wowDiscordUrl"]
    discord_label = config["wowDiscordLabel"]

    nav_links_html = []
    drawer_links_html = []
    for label, href, key in NAV_ITEMS:
        current = ' aria-current="page"' if key == active_nav else ""
        nav_links_html.append(f'<a href="{href}"{current}>{e(label)}</a>')
        drawer_links_html.append(f'<li><a href="{href}"{current}>{e(label)}</a></li>')

    nav_links_html.append(
        f'<a href="{e(github_url)}" target="_blank" rel="noopener noreferrer">GitHub</a>'
    )
    drawer_links_html.append(
        f'<li><a href="{e(github_url)}" target="_blank" rel="noopener noreferrer">GitHub Profile</a></li>'
    )

    body_cls = f' class="{e(theme_class)}"' if theme_class else ""
    robots_meta = '\n  <meta name="robots" content="noindex">' if noindex else ""

    if allow_discord:
        footer_cols = f"""
      <div class="footer-cols">
        <div>
          <a href="/" class="brand-lockup">
            <img src="/assets/img/brand-avatar.webp" alt="Nemreaper logo" class="brand-mark" width="36" height="36">
            <span>NEM<span class="brand-name-accent">REAPER</span></span>
          </a>
          <p class="footer-meta">13 public WoW and editor projects by Nemreaper.</p>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">World of Warcraft</h2>
          <ul>
            <li><a href="/wow/addons/">WoW Addons (5)</a></li>
            <li><a href="/wow/apps/">WoW Apps &amp; Keybinds (5)</a></li>
            <li><a href="/guides/">WoW Setup Guides</a></li>
            <li><a href="{e(discord_url)}" target="_blank" rel="noopener noreferrer">{e(discord_label)}</a></li>
          </ul>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">Dev &amp; Editor Tools</h2>
          <ul>
            <li><a href="/tools/obsidian-vscode/">Nem Obsidian for VS Code</a></li>
            <li><a href="/tools/obsidian-orca/">Nem Obsidian for Orca</a></li>
            <li><a href="/tools/orca-voice/">Nem Voice for Orca</a></li>
            <li><a href="{e(github_url)}" target="_blank" rel="noopener noreferrer">GitHub Issues (Support)</a></li>
          </ul>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">Site</h2>
          <ul>
            <li><a href="/downloads/">All Downloads</a></li>
            <li><a href="/faq/">FAQ</a></li>
            <li><a href="{e(github_url)}" target="_blank" rel="noopener noreferrer">GitHub Profile</a></li>
            <li><a href="/faq/#font-licenses">Font &amp; License Notices</a></li>
          </ul>
        </div>
      </div>"""
    else:
        footer_cols = f"""
      <div class="footer-cols footer-cols-tools">
        <div>
          <a href="/" class="brand-lockup">
            <img src="/assets/img/brand-avatar.webp" alt="Nemreaper logo" class="brand-mark" width="36" height="36">
            <span>NEM<span class="brand-name-accent">REAPER</span></span>
          </a>
          <p class="footer-meta">13 public WoW and editor projects by Nemreaper.</p>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">Dev &amp; Editor Tools</h2>
          <ul>
            <li><a href="/tools/">All Dev &amp; Editor Tools</a></li>
            <li><a href="/tools/obsidian-vscode/">Nem Obsidian for VS Code</a></li>
            <li><a href="/tools/obsidian-orca/">Nem Obsidian for Orca</a></li>
            <li><a href="/tools/orca-voice/">Nem Voice for Orca</a></li>
          </ul>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">Site &amp; Support</h2>
          <ul>
            <li><a href="/guides/orca-voice-setup/">Orca Voice Setup Guide</a></li>
            <li><a href="/downloads/">All Downloads</a></li>
            <li><a href="/faq/">FAQ</a></li>
            <li><a href="{e(github_url)}" target="_blank" rel="noopener noreferrer">GitHub Profile &amp; Issues</a></li>
            <li><a href="/faq/#font-licenses">Font &amp; License Notices</a></li>
          </ul>
        </div>
      </div>"""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="{CSP_CONTENT}">
  <meta name="referrer" content="strict-origin-when-cross-origin">{robots_meta}
  <title>{e(title)}</title>
  <meta name="description" content="{e(description)}">
  <link rel="canonical" href="{e(canonical)}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="Nemreaper">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{e(description)}">
  <meta property="og:url" content="{e(canonical)}">
  <meta property="og:image" content="{e(og_image_abs)}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{e(title)}">
  <meta name="twitter:description" content="{e(description)}">
  <meta name="twitter:image" content="{e(og_image_abs)}">
  <link rel="icon" type="image/png" href="/assets/img/favicon.png">
  <link rel="apple-touch-icon" href="/assets/img/apple-touch-icon.png">
  <link rel="stylesheet" href="/assets/css/styles.css">
</head>
<body{body_cls}>
  <a href="#main-content" class="skip-link">Skip to main content</a>
  <div class="spectrum-bar" aria-hidden="true"><span></span><span></span><span></span><span></span><span></span></div>
  <header class="topbar">
    <div class="container topbar-inner">
      <a href="/" class="brand-lockup">
        <img src="/assets/img/brand-avatar.webp" alt="Nemreaper logo" class="brand-mark" width="36" height="36">
        <span>NEM<span class="brand-name-accent">REAPER</span></span>
      </a>
      <nav class="nav-links" aria-label="Primary">
        {"".join(nav_links_html)}
      </nav>
      <button
        id="navToggle"
        type="button"
        class="nav-toggle"
        aria-expanded="false"
        aria-controls="mobileDrawer"
        aria-label="Open navigation menu"
      >
        <span class="nav-toggle-bars" aria-hidden="true"><span></span><span></span><span></span></span>
        <span>Menu</span>
      </button>
    </div>
    <nav id="mobileDrawer" class="mobile-drawer" aria-label="Mobile navigation" hidden>
      <ul class="mobile-drawer-list">
        {"".join(drawer_links_html)}
      </ul>
    </nav>
  </header>

  <main id="main-content">
    {body_html}
  </main>

  <footer class="footer">
    <div class="container">
      {footer_cols}
      <div class="footer-bottom">
        <span>Not affiliated with or endorsed by Blizzard Entertainment.</span>
        <span>Display &amp; UI fonts: Barlow Condensed, Chakra Petch, JetBrains Mono (<a class="inline-link" href="/faq/#font-licenses">SIL OFL 1.1</a>).</span>
      </div>
    </div>
  </footer>
  <script src="/assets/js/site.js" defer></script>
</body>
</html>
"""


def render_product_card(prod: dict[str, Any]) -> str:
    dl_url, dl_label = primary_download_link(prod)
    meta_right = f'v{e(prod["version"])}'
    if prod.get("slashPrimary"):
        meta_right = f'v{e(prod["version"])} · {e(prod["slashPrimary"])}'

    return f"""
      <article class="product-card {e(prod['themeClass'])}" data-cat="{e(prod['category'])}">
        <a href="{e(prod['route'])}" class="product-thumb" aria-label="Open {e(prod['displayName'])} product page">
          <img class="cover" src="{e(prod['coverImage'])}" alt="{e(prod['coverAlt'])}" width="1080" height="675" loading="lazy">
        </a>
        <div class="product-body">
          <div class="product-meta">
            <span class="badge badge-accent">{e(prod['categoryLabel'])}</span>
            <span class="badge">{meta_right}</span>
          </div>
          <div class="product-title-header">
            <img class="product-card-icon" src="{e(prod['iconImage'])}" alt="" width="36" height="36" loading="lazy">
            <h3 class="product-title"><a href="{e(prod['route'])}">{e(prod['displayName'])}</a></h3>
          </div>
          <p class="product-pitch">{e(prod['tagline'])}</p>
          <div class="product-actions">
            <a href="{e(prod['route'])}" class="btn btn-primary btn-sm">Details</a>
            <a href="{e(dl_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">{e(dl_label)}</a>
          </div>
        </div>
      </article>"""


def build_homepage(config: dict[str, Any], products: list[dict[str, Any]]) -> str:
    by_slug = {p["slug"]: p for p in products}
    featured_slugs = ["dps-alerts", "ui-swap", "pvp-coach", "sim-coach", "obsidian-vscode"]
    stage_tabs = []
    for idx, slug in enumerate(featured_slugs):
        p = by_slug[slug]
        active_cls = " active" if idx == 0 else ""
        selected = "true" if idx == 0 else "false"
        tabindex = "0" if idx == 0 else "-1"
        shot_img = (
            p["mediaGallery"][0]["src"]
            if slug in ("pvp-coach", "sim-coach", "obsidian-vscode") and p.get("mediaGallery")
            else p["coverImage"]
        )
        shot_alt = (
            p["mediaGallery"][0]["alt"]
            if slug in ("pvp-coach", "sim-coach", "obsidian-vscode") and p.get("mediaGallery")
            else p["coverAlt"]
        )
        stage_tabs.append(
            f'<button type="button" class="stage-tab{active_cls}" role="tab" '
            f'aria-selected="{selected}" tabindex="{tabindex}" '
            f'data-shot="{e(shot_img)}" data-alt="{e(shot_alt)}" '
            f'data-title="{e(p["displayName"])} v{e(p["version"])}" '
            f'data-desc="{e(p["tagline"])}" '
            f'data-href="{e(p["route"])}" '
            f'data-cta="Open {e(p["shortName"])}">{e(p["shortName"])}</button>'
        )

    first = by_slug["dps-alerts"]
    cards_html = "".join(render_product_card(p) for p in products)

    body = f"""
    <section class="hero">
      <div class="container hero-grid">
        <div>
          <div class="eyebrow">13 Public Projects · Retail Midnight, WoW Forever &amp; Editor Tools</div>
          <h1>{e(config['siteTagline'])}</h1>
          <p class="hero-lead">
            I'm Nemreaper. Everything here started because I wanted cleaner alerts in Retail and WoW Forever, faster PvP and sim review on my desktop, or a high-contrast theme I could stare at for hours without eye strain. Most projects are MIT licensed. Check each project's license.
          </p>
          <div class="hero-ctas">
            <a href="/wow/addons/" class="btn btn-primary">WoW Addons</a>
            <a href="/wow/apps/" class="btn">WoW Apps &amp; Keybinds</a>
            <a href="/tools/" class="btn btn-ghost">Dev &amp; Editor Tools</a>
          </div>
          <div class="stat-strip">
            <div class="stat-cell">
              <span class="stat-val">5</span>
              <span class="stat-lbl">WoW Addons</span>
            </div>
            <div class="stat-cell">
              <span class="stat-val">3 + 2</span>
              <span class="stat-lbl">WoW Apps &amp; Keybinds</span>
            </div>
            <div class="stat-cell">
              <span class="stat-val">3</span>
              <span class="stat-lbl">Dev &amp; Editor Tools</span>
            </div>
            <div class="stat-cell">
              <span class="stat-val">11</span>
              <span class="stat-lbl">WoW Locales</span>
            </div>
          </div>
        </div>

        <div class="stage-card">
          <div class="stage-bar">
            <div class="stage-tabs" role="tablist" aria-label="Featured projects">
              {"".join(stage_tabs)}
            </div>
          </div>
          <div class="stage-media">
            <img id="heroStageImg" src="{e(first['coverImage'])}" alt="{e(first['coverAlt'])}" width="1080" height="675" fetchpriority="high">
          </div>
          <div class="stage-caption">
            <div class="stage-caption-text">
              <strong id="heroStageTitle">{e(first['displayName'])} v{e(first['version'])}</strong>:
              <span id="heroStageDesc">{e(first['tagline'])}</span>
            </div>
            <a id="heroStageLink" href="{e(first['route'])}" class="btn btn-primary btn-sm">Open DPS Alerts</a>
          </div>
        </div>
      </div>
    </section>

    <section class="section section-alt section-tight">
      <div class="container">
        <div class="card-grid-3">
          <div class="value-card">
            <h2>Public source on GitHub</h2>
            <p>All 13 projects live publicly under <code>github.com/Nemreaper</code> with changelogs, release zips, and license status listed for each project.</p>
          </div>
          <div class="value-card">
            <h2>Runs on your computer</h2>
            <p>Desktop apps read your combat logs and run sims locally with zero external accounts or data uploads. They check GitHub for updates. Sim Coach also downloads game data.</p>
          </div>
          <div class="value-card">
            <h2>Kept honest after patches</h2>
            <p>I play Hunter and Rogue. Other classes get less in-game testing. If a WoW patch breaks a mechanic, it gets retired cleanly instead of left half-working.</p>
          </div>
        </div>
      </div>
    </section>

    <section class="section" id="catalog">
      <div class="container">
        <div class="section-head">
          <div>
            <div class="eyebrow">All projects</div>
            <h2>All 13 public projects</h2>
          </div>
          <div class="filter-bar" role="group" aria-label="Filter products" data-filter-group="productGrid">
            <button type="button" class="filter-btn active" data-filter="all" aria-pressed="true">All 13</button>
            <button type="button" class="filter-btn" data-filter="wow-addon" aria-pressed="false">WoW Addons (5)</button>
            <button type="button" class="filter-btn" data-filter="wow-app" aria-pressed="false">WoW Apps &amp; Keybinds (5)</button>
            <button type="button" class="filter-btn" data-filter="dev-tool" aria-pressed="false">Dev &amp; Editor Tools (3)</button>
          </div>
        </div>

        <div class="product-grid" id="productGrid">
          {cards_html}
        </div>
      </div>
    </section>

    <section class="section section-alt" id="support">
      <div class="container">
        <div class="section-head">
          <div>
            <div class="eyebrow">Community &amp; Support</div>
            <h2>Need help or want to request a feature?</h2>
            <p class="section-sub">WoW projects and editor tools use separate support channels so bug reports go straight to the right place.</p>
          </div>
          <a href="/guides/" class="btn btn-sm">Setup Guides</a>
        </div>
        <div class="feature-grid">
          <div class="panel panel-accent">
            <h3>For WoW Addons, Desktop Apps &amp; Keybinds</h3>
            <p>Jump into <strong>Nem's Nexus Discord</strong> for bug reports, feature requests, and private combat-log tickets, or open an issue on the project's GitHub repo.</p>
            <div class="panel-actions">
              <a href="{e(config['wowDiscordUrl'])}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">{e(config['wowDiscordLabel'])}</a>
              <a href="/downloads/" class="btn btn-sm">All Downloads</a>
            </div>
          </div>
          <div class="panel panel-accent">
            <h3>For VS Code &amp; Orca Tools</h3>
            <p>Open an issue directly on the matching GitHub repo under <code>github.com/Nemreaper</code>. The Discord is strictly for WoW projects, so GitHub Issues is the right channel for editor tools.</p>
            <div class="panel-actions">
              <a href="https://github.com/Nemreaper/Nem-Obsidian-VSCode/issues" target="_blank" rel="noopener noreferrer" class="btn btn-sm">VS Code Issues</a>
              <a href="https://github.com/Nemreaper/Nem-Obsidian-Orca/issues" target="_blank" rel="noopener noreferrer" class="btn btn-sm">Orca Theme Issues</a>
              <a href="https://github.com/Nemreaper/Nem-Orca-Voice-Plugin/issues" target="_blank" rel="noopener noreferrer" class="btn btn-sm">Orca Voice Issues</a>
            </div>
          </div>
        </div>
      </div>
    </section>"""

    return render_page(
        config=config,
        route="/",
        title="Nemreaper | WoW Addons, Desktop Tools & Editor Themes",
        description="Public hub for Nemreaper's 5 World of Warcraft addons, 3 WoW desktop apps, 2 keybind sets, and 3 VS Code and Orca tools.",
        og_image=config["defaultOgImage"],
        active_nav="home",
        body_html=body,
        allow_discord=True,
    )


def build_category_hub(
    config: dict[str, Any],
    products: list[dict[str, Any]],
    *,
    category: str,
    route: str,
    active_nav: str,
    eyebrow: str,
    heading: str,
    lead: str,
    title: str,
    description: str,
    extra_callout: str,
    allow_discord: bool,
) -> str:
    subset = [p for p in products if p["category"] == category]
    cards = "".join(render_product_card(p) for p in subset)
    support_cta = (
        f'<a href="{e(config["wowDiscordUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost">WoW Discord</a>'
        if allow_discord
        else f'<a href="{e(config["githubProfileUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost">GitHub Issues</a>'
    )

    body = f"""
    <section class="hero hero-compact">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a><span>/</span><span>{e(heading)}</span></div>
        <div class="eyebrow">{e(eyebrow)}</div>
        <h1>{e(heading)}</h1>
        <p class="hero-lead">{e(lead)}</p>
        <div class="hero-ctas">
          <a href="/downloads/" class="btn btn-primary">All Downloads</a>
          <a href="/guides/" class="btn">Setup Guides</a>
          {support_cta}
        </div>
        {extra_callout}
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="product-grid">
          {cards}
        </div>
      </div>
    </section>"""

    return render_page(
        config=config,
        route=route,
        title=title,
        description=description,
        og_image=config["defaultOgImage"],
        active_nav=active_nav,
        body_html=body,
        allow_discord=allow_discord,
    )


def build_product_page(config: dict[str, Any], prod: dict[str, Any], all_products: list[dict[str, Any]]) -> str:
    is_wow = prod["category"] in ("wow-addon", "wow-app")
    active_nav = "addons" if prod["category"] == "wow-addon" else ("apps" if prod["category"] == "wow-app" else "tools")
    parent_label, parent_route = (
        ("WoW Addons", "/wow/addons/")
        if prod["category"] == "wow-addon"
        else (("WoW Apps & Keybinds", "/wow/apps/") if prod["category"] == "wow-app" else ("Dev & Editor Tools", "/tools/"))
    )

    # Compact 1-row product buttons (Visual Fix #3)
    dl_url, dl_label = primary_download_link(prod)
    primary_cta_label = f"Get on {dl_label}" if dl_label != "GitHub Releases" else "GitHub Releases"
    ctas = [f'<a href="{e(dl_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-primary">{e(primary_cta_label)}</a>']
    if dl_label != "GitHub Releases":
        ctas.append(f'<a href="{e(prod["releaseUrl"])}" target="_blank" rel="noopener noreferrer" class="btn">GitHub Releases</a>')
    ctas.append(f'<a href="{e(prod["issuesUrl"])}" target="_blank" rel="noopener noreferrer" class="btn">Issues</a>')
    if is_wow:
        ctas.append(f'<a href="{e(config["wowDiscordUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost">WoW Discord</a>')

    stat_3_val = "11 Locales" if prod["category"] == "wow-addon" else prod["publishedAt"]
    stat_3_lbl = "All 11 WoW Locales" if prod["category"] == "wow-addon" else "Latest Release"

    features_li = "".join(f"<li>{e(f)}</li>" for f in prod["features"])

    wow_install_warn = ""
    if prod["category"] == "wow-addon":
        wow_install_warn = """
        <div class="callout callout-warn">
          <strong>Before you install:</strong> Use the <strong>CurseForge app</strong> or download the release <code>.zip</code> from <strong>GitHub Releases</strong>. Never use GitHub's green <code>Code -&gt; Download ZIP</code> button because it adds a <code>-main</code> folder suffix that World of Warcraft cannot load.
        </div>"""

    # Visual Fix #1: Real captures ONLY under "Screenshots"; 1 centered column for 1 capture, 2 columns for 2 captures
    gallery_html = ""
    media_items = prod.get("mediaGallery") or []
    if media_items:
        cards = []
        for item in media_items:
            cards.append(f"""
            <figure class="media-card">
              <img src="{e(item['src'])}" alt="{e(item['alt'])}" loading="lazy">
              <figcaption class="media-card-cap">
                <span>{e(item['caption'])}</span>
                <span class="badge badge-accent">{e(item['badge'])}</span>
              </figcaption>
            </figure>""")
        wrap_cls = "screenshot-single" if len(media_items) == 1 else "feature-grid"
        gallery_html = f"""
    <section class="section section-alt">
      <div class="container">
        <div class="section-head">
          <div>
            <div class="eyebrow">Captures</div>
            <h2>Screenshots</h2>
          </div>
        </div>
        <div class="{wrap_cls}">
          {"".join(cards)}
        </div>
      </div>
    </section>"""

    # Visual Fix #6: Compact single locale box with inline chips + one-line full language legend
    locales_html = ""
    if prod.get("locales"):
        loc = prod["locales"]
        chips = "".join(f'<span class="locale-pill">{e(code)}</span>' for code in loc["codes"])
        loc_heading = "Pre-Bundled Voice &amp; UI Across All 11 WoW Locales" if loc.get("hasVoiceAudio") else "Localized UI Across All 11 WoW Locales"
        locales_html = f"""
    <section class="section section-alt">
      <div class="container">
        <div class="section-head">
          <div>
            <div class="eyebrow">Localization</div>
            <h2>{loc_heading}</h2>
            <p class="section-sub">{e(loc['detail'])}</p>
          </div>
        </div>
        <div class="locale-box">
          <div class="locale-chips">{chips}</div>
          <p class="locale-legend"><strong>Languages:</strong> {e(loc['legend'])}</p>
        </div>
      </div>
    </section>"""

    cmd_rows = "".join(
        f'<div class="cmd-row"><span class="cmd-key">{e(c["cmd"])}</span><span class="cmd-desc">{e(c["desc"])}</span></div>'
        for c in prod.get("slashCommands", [])
    )
    cmd_title = "Slash commands" if prod["category"] == "wow-addon" else "Commands &amp; Controls"
    cmd_heading = "Configure everything from chat" if prod["category"] == "wow-addon" else "Quick commands &amp; shortcuts"

    asset_items = "".join(
        f'<li><a class="inline-link" href="{e(a["url"])}" target="_blank" rel="noopener noreferrer">{e(a["name"])}</a><span class="badge">{e(fmt_bytes(a.get("sizeBytes", 0)))}</span></li>'
        for a in prod["assets"]
    )

    license_sentence = "MIT License." if prod["hasLicenseFile"] else "No open-source license yet."
    palette_credit_html = (
        f'<p><strong>Credits:</strong> {e(prod["paletteCredit"])}</p>'
        if prod.get("paletteCredit")
        else ""
    )

    support_panel = (
        f'<p>Open an issue on <a class="inline-link" href="{e(prod["issuesUrl"])}" target="_blank" rel="noopener noreferrer">GitHub Issues</a> or post in <a class="inline-link" href="{e(config["wowDiscordUrl"])}" target="_blank" rel="noopener noreferrer">{e(config["wowDiscordLabel"])}</a>.</p>'
        if is_wow
        else f'<p>Report bugs or request changes directly on <a class="inline-link" href="{e(prod["issuesUrl"])}" target="_blank" rel="noopener noreferrer">GitHub Issues</a>. Editor and Orca tools are supported exclusively through GitHub.</p>'
    )

    related = [p for p in all_products if p["slug"] != prod["slug"] and (
        (p["category"] == "dev-tool") if not is_wow else (p["category"] == prod["category"])
    )][:4]
    related_cards = "".join(f"""
      <article class="product-card {e(r['themeClass'])}">
        <div class="product-body">
          <div class="product-meta">
            <span class="badge badge-accent">v{e(r['version'])}</span>
            <span class="badge">{e(r['slashPrimary'] or r['specsSummary'])}</span>
          </div>
          <div class="product-title-header">
            <img class="product-card-icon" src="{e(r['iconImage'])}" alt="" width="36" height="36" loading="lazy">
            <h3 class="product-title"><a href="{e(r['route'])}">{e(r['displayName'])}</a></h3>
          </div>
          <p class="product-pitch">{e(r['tagline'])}</p>
          <a href="{e(r['route'])}" class="btn btn-sm">Open Product Page</a>
        </div>
      </article>""" for r in related)

    video_html = render_video_slot(prod.get("video"))

    body = f"""
    <section class="hero">
      <div class="container hero-grid">
        <div>
          <div class="breadcrumb"><a href="/">Home</a><span>/</span><a href="{e(parent_route)}">{e(parent_label)}</a><span>/</span><span>{e(prod['displayName'])}</span></div>
          <div class="eyebrow">{e(prod['categoryLabel'])}</div>
          <div class="product-title-row">
            <img src="{e(prod['iconImage'])}" alt="{e(prod['displayName'])} icon" class="product-hero-icon" width="56" height="56">
            <h1>{e(prod['displayName'])}</h1>
          </div>
          <p class="hero-tagline">{e(prod['tagline'])}</p>
          <p class="hero-lead">{e(prod['whatItSolves'])}</p>
          <div class="hero-ctas">
            {"".join(ctas)}
          </div>
          <div class="stat-strip">
            <div class="stat-cell">
              <span class="stat-val">v{e(prod['version'])}</span>
              <span class="stat-lbl">Current Release</span>
            </div>
            <div class="stat-cell">
              <span class="stat-val">{e(prod['specsSummary'])}</span>
              <span class="stat-lbl">Includes</span>
            </div>
            <div class="stat-cell">
              <span class="stat-val">{e(stat_3_val)}</span>
              <span class="stat-lbl">{e(stat_3_lbl)}</span>
            </div>
            <div class="stat-cell">
              <span class="stat-val">{e(prod['licenseLabel'])}</span>
              <span class="stat-lbl">License</span>
            </div>
          </div>
        </div>

        <div class="stage-card">
          <div class="stage-bar">
            <span class="badge badge-accent">{e(prod['categoryLabel'])}</span>
            <span class="badge">{e(prod['coverLabel'])} · v{e(prod['version'])}</span>
          </div>
          <div class="stage-media">
            <img src="{e(prod['coverImage'])}" alt="{e(prod['coverAlt'])}" width="1080" height="675" fetchpriority="high">
          </div>
          <div class="stage-caption">
            <div class="stage-caption-text">
              <strong>Compatibility:</strong> {e(prod['compatibility'])}.
            </div>
            {license_badge(prod)}
          </div>
        </div>
      </div>
    </section>
    {video_html}

    <section class="section">
      <div class="container feature-grid">
        <article class="panel panel-accent">
          <h2>Key Features</h2>
          <ul class="feature-list">
            {features_li}
          </ul>
        </article>

        <article class="panel panel-accent">
          <h2>Requirements &amp; Release Files ({e(prod['tag'])})</h2>
          <p><strong>Compatibility:</strong> {e(prod['compatibility'])}.</p>
          <p>{e(prod['requirementsExtra'])}</p>
          <p><strong>License:</strong> {e(license_sentence)}</p>
          {palette_credit_html}
          <ul class="asset-list">
            {asset_items}
          </ul>
        </article>
      </div>
    </section>
    {gallery_html}
    {locales_html}

    <section class="section">
      <div class="container feature-grid">
        <div>
          <div class="eyebrow">{cmd_title}</div>
          <h2>{cmd_heading}</h2>
          <div class="cmd-block">
            {cmd_rows}
          </div>
        </div>

        <div class="panel-stack">
          <div>
            <div class="eyebrow">Quick Install &amp; Support</div>
            <h2>Install &amp; Get Help</h2>
          </div>
          <div class="panel">
            <h3>Quick Install</h3>
            <p>{e(prod['quickInstall'])}</p>
            {wow_install_warn}
            <div class="panel-actions">
              <a href="{e(prod['relatedGuide'])}" class="btn btn-sm">Read Setup Guide</a>
              <a href="/downloads/" class="btn btn-ghost btn-sm">All Downloads</a>
            </div>
          </div>
          <div class="panel">
            <h3>Bug Reports &amp; Feedback</h3>
            {support_panel}
          </div>
        </div>
      </div>
    </section>

    <section class="section section-alt">
      <div class="container">
        <div class="section-head">
          <div>
            <div class="eyebrow">Related Projects</div>
            <h2>More in {e(parent_label)}</h2>
          </div>
          <a href="{e(parent_route)}" class="btn btn-sm">View All {e(parent_label)}</a>
        </div>
        <div class="related-grid">
          {related_cards}
        </div>
      </div>
    </section>"""

    return render_page(
        config=config,
        route=prod["route"],
        title=f"{prod['displayName']} v{prod['version']} | Nemreaper",
        description=f"{prod['tagline']} Latest release v{prod['version']} ({prod['compatibility']}).",
        og_image=prod["ogImage"],
        active_nav=active_nav,
        body_html=body,
        theme_class=prod["themeClass"],
        allow_discord=is_wow,
    )


def get_guides_catalog(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_slug = {p["slug"]: p for p in products}
    dps = by_slug["dps-alerts"]
    uiswap = by_slug["ui-swap"]
    pvp = by_slug["pvp-coach"]
    keybinds = by_slug["keybinds"]
    forever_kb = by_slug["forever-keybinds"]
    voice = by_slug["orca-voice"]

    retail_range = dps["details"].get("retailRange", "Retail Midnight")
    forever_iface = dps["details"].get("foreverInterface", "WoW Forever")
    loadout_count = uiswap["details"].get("talentLoadoutCount", "")
    kb_patch = keybinds["details"].get("wowPatch", "")
    kb_profiles = keybinds["details"].get("profileCount", 80)
    kb_specs = keybinds["details"].get("specCount", 40)
    fkb_patch = forever_kb["details"].get("wowPatch", "1.60.1")
    fkb_profiles = forever_kb["details"].get("profileCount", 28)
    fkb_classes = forever_kb["details"].get("classCount", 9)
    voice_orca_ver = voice["details"].get("engineVersion", "")

    pvp_win_asset = next((a["name"] for a in pvp["assets"] if "windows" in a["name"].lower()), f"Nem-PvP-Coach-v{pvp['version']}-windows-x64.zip")
    pvp_mac_asset = next((a["name"] for a in pvp["assets"] if "macos" in a["name"].lower()), f"Nem-PvP-Coach-v{pvp['version']}-macos-universal.zip")
    kb_myslot_asset = next((a["name"] for a in keybinds["assets"] if "myslot" in a["name"].lower()), f"Nem-WoW-Keybinds-v{keybinds['version']}-Myslot-Imports.zip")
    fkb_myslot_asset = next((a["name"] for a in forever_kb["assets"] if "myslot" in a["name"].lower()), f"Nem-WoW-Forever-Keybinds-v{forever_kb['version']}-Myslot-Imports.zip")

    # M5: Valid JSON with properly escaped quotes inside the command string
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

    return [
        {
            "slug": "installing-nem-addons",
            "route": "/guides/installing-nem-addons/",
            "category": "wow",
            "categoryLabel": "WoW Addons Guide",
            "themeClass": "theme-dps-alerts",
            "allowDiscord": True,
            "title": "Installing & Updating Nem Addons (CurseForge vs. GitHub Releases ZIP)",
            "shortTitle": "Installing & Updating Nem Addons",
            "summary": "How to install and update all 5 Nem WoW addons cleanly for Retail Midnight and WoW Forever, why you should never use GitHub's green Code button, and how cross-addon voice cues work across all 11 WoW locales.",
            "estTime": "3 minutes",
            "toc": [
                ("#method-curseforge", "1. CurseForge App"),
                ("#method-github", "2. GitHub Releases ZIP"),
                ("#first-launch", "3. Slash Commands"),
                ("#locales-voice", "4. All 11 WoW Locales"),
            ],
            "downloads": ["ui-swap", "tank-alerts", "healer-alerts", "dps-alerts", "pet-alerts"],
            "ogImage": "/assets/og/og-dps-alerts.jpg",
            "sections_html": f"""
        <section class="step-card" id="method-curseforge">
          <div class="step-head"><span class="step-num">1</span><h2>Install via CurseForge App (Recommended)</h2></div>
          <p>If you want automatic updates whenever a Retail Midnight or WoW Forever patch lands, install the addons directly through the CurseForge desktop app. Search for <strong>Nem: UI Swap</strong>, <strong>Nem: Tank Alerts</strong>, <strong>Nem: Healer Alerts</strong>, <strong>Nem: DPS Alerts</strong>, or <strong>Nem: Pet Alerts</strong>.</p>
          <p>One download covers both Retail Midnight (<code>{e(retail_range)}</code>) and WoW Forever (<code>{e(forever_iface)}</code>). World of Warcraft automatically picks the matching <code>.toc</code> file for your client.</p>
        </section>

        <section class="step-card" id="method-github">
          <div class="step-head"><span class="step-num">2</span><h2>Manual Install via GitHub Releases ZIP</h2></div>
          <p>If you prefer manual installs or want to grab a specific version, open the addon's <strong>GitHub Releases</strong> page and download the versioned release archive (for example <code>v{e(dps['version'])}.zip</code>), then extract the addon folder into <code>World of Warcraft/_retail_/Interface/AddOns/</code> (or your WoW Forever <code>Interface/AddOns/</code> folder).</p>
          <div class="callout callout-warn">
            <strong>Before you install:</strong> Never use GitHub's green <code>Code -&gt; Download ZIP</code> button. GitHub appends <code>-main</code> to the extracted folder name (such as <code>NemDpsAlerts-main</code>). World of Warcraft requires the folder name to match the <code>.toc</code> filename exactly, so <code>-main</code> folders fail to load. Always use CurseForge or the packaged ZIP on the <strong>Releases</strong> page.
          </div>
        </section>

        <section class="step-card" id="first-launch">
          <div class="step-head"><span class="step-num">3</span><h2>First Login, Movers &amp; Slash Commands</h2></div>
          <p>Restart WoW (or run <code>/reload</code> if updating in place), then use each addon's slash command to open options, test audio cues, and unlock movers:</p>
          <div class="cmd-block">
            <div class="cmd-row"><span class="cmd-key">/nemui</span><span class="cmd-desc">Nem: UI Swap options (also /NemPvE, /NemPvP, /nemaddons, /nemsetup)</span></div>
            <div class="cmd-row"><span class="cmd-key">/nta</span><span class="cmd-desc">Nem: Tank Alerts (/nta test, /nta unlock, /nta lock, /nta center)</span></div>
            <div class="cmd-row"><span class="cmd-key">/nha</span><span class="cmd-desc">Nem: Healer Alerts (/nha test, /nha unlock, /nha lock)</span></div>
            <div class="cmd-row"><span class="cmd-key">/nda</span><span class="cmd-desc">Nem: DPS Alerts (/nda test, /nda unlock, /nda lock, /nda center)</span></div>
            <div class="cmd-row"><span class="cmd-key">/npa</span><span class="cmd-desc">Nem: Pet Alerts (/npa test, /npa unlock, /npa lock, /npa perf on|off)</span></div>
          </div>
        </section>

        <section class="step-card" id="locales-voice">
          <div class="step-head"><span class="step-num">4</span><h2>All 11 WoW Locales &amp; Cross-Suite Voice Coordination</h2></div>
          <p>All 5 addons ship UI text across <strong>all 11 WoW locales</strong> (<code>enUS</code>, <code>deDE</code>, <code>esES</code>, <code>esMX</code>, <code>frFR</code>, <code>itIT</code>, <code>koKR</code>, <code>ptBR</code>, <code>ruRU</code>, <code>zhCN</code>, <code>zhTW</code>, with <code>enGB</code> falling back to <code>enUS</code>). The 4 alert addons also bundle voice cues internally (including separate <code>esES</code> and <code>esMX</code> audio packs) so no separate voice pack is needed.</p>
          <div class="callout">
            <strong>Automatic Voice Coordination:</strong> Running multiple Nem alert addons together (such as Tank + Pet or DPS + Pet) automatically coordinates playback so spoken cues do not talk over each other.
          </div>
        </section>""",
        },
        {
            "slug": "ui-swap-setup",
            "route": "/guides/ui-swap-setup/",
            "category": "wow",
            "categoryLabel": "WoW Addons Guide",
            "themeClass": "theme-ui-swap",
            "allowDiscord": True,
            "title": "Nem: UI Swap Setup & Optional NemUI Installer Walkthrough",
            "shortTitle": "Nem: UI Swap Setup Walkthrough",
            "summary": "Configure clean PvE and PvP addon sets, Edit Mode layouts, CVars, and the optional NemUI Installer with Nem: UI Swap.",
            "estTime": "4 minutes",
            "toc": [
                ("#install-uiswap", "1. Install UI Swap"),
                ("#configure-sets", "2. PvE & PvP Sets"),
                ("#swap-commands", "3. Swap Commands"),
                ("#optional-installer", "4. NemUI Installer"),
            ],
            "downloads": ["ui-swap", "dps-alerts", "keybinds"],
            "ogImage": "/assets/og/og-ui-swap.jpg",
            "sections_html": f"""
        <section class="step-card" id="install-uiswap">
          <div class="step-head"><span class="step-num">1</span><h2>Install Nem: UI Swap (v{e(uiswap['version'])})</h2></div>
          <p>Install <strong>Nem: UI Swap</strong> through the CurseForge app or extract the GitHub Releases <code>.zip</code> into <code>Interface/AddOns/</code> (never use GitHub's green <code>Code</code> button). Optional dependencies are <code>LibSharedMedia-3.0</code> and <code>SharedMedia</code>; no other addons are required to swap profiles.</p>
        </section>

        <section class="step-card" id="configure-sets">
          <div class="step-head"><span class="step-num">2</span><h2>Configure Your PvE &amp; PvP Addon Sets</h2></div>
          <p>Type <code>/nemui</code> to open the main options panel, or <code>/nemaddons</code> (alias <code>/nemset</code>) to jump straight into the built-in Addon Manager. Pick which addons belong in your PvE set (raids and Mythic+) versus your PvP set (arena and battlegrounds), then bind your matching Edit Mode layout and CVars to each mode.</p>
          <div class="callout">
            <strong>Tip:</strong> Keep your Nem alert addons enabled in both PvE and PvP sets so your rotational and defensive voice cues stay active across every game mode.
          </div>
        </section>

        <section class="step-card" id="swap-commands">
          <div class="step-head"><span class="step-num">3</span><h2>Switch Modes &amp; Safe Recovery Commands</h2></div>
          <p>Flip modes from chat, a macro, or the minimap button. If an addon update ever misbehaves after a swap, <code>/nemui restore</code> rolls back to your last-good addon state.</p>
          <div class="cmd-block">
            <div class="cmd-row"><span class="cmd-key">/NemPvE</span><span class="cmd-desc">Apply PvE addon set, Edit Mode layout, and CVars</span></div>
            <div class="cmd-row"><span class="cmd-key">/NemPvP</span><span class="cmd-desc">Apply PvP addon set, arena layout, and CVars</span></div>
            <div class="cmd-row"><span class="cmd-key">/nemui swap</span><span class="cmd-desc">Toggle between PvE and PvP mode</span></div>
            <div class="cmd-row"><span class="cmd-key">/nemui undo</span><span class="cmd-desc">Cancel a staged swap before reloading</span></div>
            <div class="cmd-row"><span class="cmd-key">/nemui restore</span><span class="cmd-desc">Restore the last-good addon state and reload UI</span></div>
            <div class="cmd-row"><span class="cmd-key">/nemui diag</span><span class="cmd-desc">Log diagnostic state for troubleshooting</span></div>
          </div>
        </section>

        <section class="step-card" id="optional-installer">
          <div class="step-head"><span class="step-num">4</span><h2>Optional NemUI Installer</h2></div>
          <p>Run <code>/nemsetup</code> (alias <code>/nemuiinstaller</code>) if you want to apply the optional full NemUI preset with aspect-fit <code>uiScale</code> for 16:10 and narrower monitors, the bundled {e(loadout_count)}-loadout TalentLoadoutsEx snapshot, and opt-in Myslot presets. Every step is opt-in, so you can use Nem: UI Swap purely as a profile switcher without touching your existing UI.</p>
        </section>""",
        },
        {
            "slug": "desktop-apps-first-launch",
            "route": "/guides/desktop-apps-first-launch/",
            "category": "wow",
            "categoryLabel": "WoW Desktop Apps Guide",
            "themeClass": "theme-pvp-coach",
            "allowDiscord": True,
            "title": "First-Launch Guide: Windows SmartScreen & macOS Gatekeeper",
            "shortTitle": "Desktop Apps First-Launch Guide",
            "summary": "How to verify SHA-256 checksums and clear Windows SmartScreen or macOS Gatekeeper on first launch for Nem PvP Coach, Nem: Blitz Caller, and Nem Sim Coach.",
            "estTime": "2 minutes",
            "toc": [
                ("#why-warning", "1. Why Warnings Appear"),
                ("#verify-sha", "2. Verify SHA256"),
                ("#windows-steps", "3. Windows SmartScreen"),
                ("#macos-steps", "4. macOS Gatekeeper"),
            ],
            "downloads": ["pvp-coach", "blitz-caller", "sim-coach"],
            "ogImage": "/assets/og/og-pvp-coach.jpg",
            "sections_html": f"""
        <section class="step-card" id="why-warning">
          <div class="step-head"><span class="step-num">1</span><h2>Why Windows &amp; macOS Show a First-Launch Prompt</h2></div>
          <p><strong>Nem PvP Coach</strong>, <strong>Nem: Blitz Caller</strong>, and <strong>Nem Sim Coach</strong> are portable Rust desktop builds published straight from GitHub Releases without paid Windows Authenticode or Apple Developer notarization certificates. Because they are unsigned community builds, Windows SmartScreen and macOS Gatekeeper prompt once before running the extracted app.</p>
          <p>None of the apps inject into WoW, read game memory, or upload your files. They check GitHub for updates. Sim Coach also downloads game data from Raidbots and simulationcraft.org. Every release includes a <code>SHA256SUMS.txt</code> checksum file.</p>
        </section>

        <section class="step-card" id="verify-sha">
          <div class="step-head"><span class="step-num">2</span><h2>Verify Download Checksums (Optional)</h2></div>
          <p>Download <code>SHA256SUMS.txt</code> from the same GitHub Release page and compare your downloaded <code>.zip</code> hash before extracting:</p>
          <div class="code-pre-wrap">
            <div class="code-pre-bar"><span>PowerShell (Windows)</span><button type="button" class="copy-btn" data-copy-target="code-sha-win">Copy</button></div>
            <pre class="code-pre" id="code-sha-win" tabindex="0">Get-FileHash .\\{e(pvp_win_asset)} -Algorithm SHA256</pre>
          </div>
          <div class="code-pre-wrap">
            <div class="code-pre-bar"><span>Terminal (macOS)</span><button type="button" class="copy-btn" data-copy-target="code-sha-mac">Copy</button></div>
            <pre class="code-pre" id="code-sha-mac" tabindex="0">shasum -a 256 {e(pvp_mac_asset)}</pre>
          </div>
        </section>

        <section class="step-card" id="windows-steps">
          <div class="step-head"><span class="step-num">3</span><h2>Windows SmartScreen First Launch</h2></div>
          <p>1. Extract the downloaded <code>-windows-x64.zip</code> into a regular folder (do not run directly from inside the ZIP preview).</p>
          <p>2. Double-click the executable. When Windows Defender SmartScreen displays <strong>Windows protected your PC</strong>, click <strong>More info</strong>, then click <strong>Run anyway</strong>.</p>
          <p>3. You only need to do this once per release version.</p>
        </section>

        <section class="step-card" id="macos-steps">
          <div class="step-head"><span class="step-num">4</span><h2>macOS Gatekeeper First Launch</h2></div>
          <p>1. Extract the <code>-macos-universal.zip</code> archive and move the <code>.app</code> bundle to <code>/Applications</code>.</p>
          <p>2. Right-click (or Control-click) the app and choose <strong>Open</strong>. On macOS Sequoia: <strong>System Settings -&gt; Privacy &amp; Security -&gt; Open Anyway</strong>.</p>
          <p>3. Or clear the quarantine attribute in Terminal:</p>
          <div class="code-pre-wrap">
            <div class="code-pre-bar"><span>Terminal (macOS)</span><button type="button" class="copy-btn" data-copy-target="code-xattr">Copy</button></div>
            <pre class="code-pre" id="code-xattr" tabindex="0">xattr -cr "/Applications/Nem PvP Coach.app"</pre>
          </div>
          <p>Replace the app name for <code>Nem Blitz Caller.app</code> or <code>Nem Sim Coach.app</code> as needed.</p>
        </section>""",
        },
        {
            "slug": "keybinds-myslot-import",
            "route": "/guides/keybinds-myslot-import/",
            "category": "wow",
            "categoryLabel": "WoW Keybinds Guide",
            "themeClass": "theme-keybinds",
            "allowDiscord": True,
            "title": "Nem WoW Keybinds: Safe Myslot Backup, Import & Customization",
            "shortTitle": "Safe Myslot Keybind Import",
            "summary": f"Install Myslot, back up your current action bars in /myslot, import any of the {kb_profiles} Retail Midnight ({kb_patch}) PvE and PvP profiles or {fkb_profiles} WoW Forever ({fkb_patch}) PvE profiles safely, and customize consumables, racials, and trinkets.",
            "estTime": "4 minutes",
            "toc": [
                ("#backup-first", "1. Install & Back Up"),
                ("#download-pack", "2. Download Pack"),
                ("#import-spec", "3. Import Profile"),
                ("#customize-slots", "4. Customize Slots"),
            ],
            "downloads": ["keybinds", "forever-keybinds", "ui-swap"],
            "ogImage": "/assets/og/og-keybinds.jpg",
            "sections_html": f"""
        <section class="step-card" id="backup-first">
          <div class="step-head"><span class="step-num">1</span><h2>Install Myslot &amp; Back Up Existing Bars First</h2></div>
          <p>Install the <strong>Myslot</strong> addon for your WoW client (Retail or WoW Forever <code>{e(fkb_patch)}</code>) first. Before importing any keybind profile, open <code>/myslot</code> in World of Warcraft, click <strong>Export</strong>, and save the exported text somewhere safe on your computer.</p>
          <div class="callout callout-warn">
            <strong>Important:</strong> Myslot clears empty slots on any action bars you leave checked during import. Having your own <code>/myslot</code> backup lets you roll back in seconds if you change your mind.
          </div>
        </section>

        <section class="step-card" id="download-pack">
          <div class="step-head"><span class="step-num">2</span><h2>Download Your Myslot Imports ZIP (Retail or Forever)</h2></div>
          <p><strong>Retail Midnight ({e(kb_patch)}):</strong> Download <code>{e(kb_myslot_asset)}</code> (v{e(keybinds['version'])}, or the full bundle with all 4 Excel workbooks) from <a class="inline-link" href="{e(keybinds['releaseUrl'])}" target="_blank" rel="noopener noreferrer">Nem WoW Keybinds Releases</a> ({e(kb_profiles)} PvE and PvP profiles across all {e(kb_specs)} specs).</p>
          <p><strong>WoW Forever ({e(fkb_patch)}, PvE only):</strong> Download <code>{e(fkb_myslot_asset)}</code> (v{e(forever_kb['version'])}, or the full bundle with both PvE Excel workbooks) from <a class="inline-link" href="{e(forever_kb['releaseUrl'])}" target="_blank" rel="noopener noreferrer">Nem WoW Forever Keybinds Releases</a> ({e(fkb_profiles)} PvE profiles across all {e(fkb_classes)} classes).</p>
          <figure class="media-card">
            <img src="/assets/img/capture-keybinds-bm.webp" alt="In-game capture of Beast Mastery Hunter PvE action bars using Nem WoW Keybinds" loading="lazy">
            <figcaption class="media-card-cap">
              <span>In-game capture of Beast Mastery Hunter (PvE) action bars using the unified keybind layout.</span>
              <span class="badge badge-accent">In-Game Capture</span>
            </figcaption>
          </figure>
        </section>

        <section class="step-card" id="import-spec">
          <div class="step-head"><span class="step-num">3</span><h2>Import Your Spec Profile &amp; Check the 30-Macro Cap</h2></div>
          <p>Open your spec's <code>.txt</code> file, copy its full contents, paste into <code>/myslot</code>, and click <strong>Import</strong>. Every class pack stays under World of Warcraft's 30 Character-Specific macro cap per mode (PvE or PvP). In-game testing outside Rogue and Hunter is ongoing.</p>
          <p>If you already have old character macros filling those 30 slots, clear unused macros before importing so Myslot does not skip new ones.</p>
        </section>

        <section class="step-card" id="customize-slots">
          <div class="step-head"><span class="step-num">4</span><h2>Review Personal Slots After Importing</h2></div>
          <p>After the import completes, check these character-specific bindings and adjust them to match your character:</p>
          <div class="cmd-block">
            <div class="cmd-row"><span class="cmd-key">F10 - F12 / Shift+F10 - F12</span><span class="cmd-desc">Sample potions, flasks, food, and consumables</span></div>
            <div class="cmd-row"><span class="cmd-key">Ctrl+R</span><span class="cmd-desc">Active racial ability slot</span></div>
            <div class="cmd-row"><span class="cmd-key">Ctrl+T</span><span class="cmd-desc">On-use trinket macro slot</span></div>
            <div class="cmd-row"><span class="cmd-key">Shift+Y (zLeave)</span><span class="cmd-desc">Quick-leave group/instance macro; rebind or remove if you prefer</span></div>
          </div>
        </section>""",
        },
        {
            "slug": "orca-voice-setup",
            "route": "/guides/orca-voice-setup/",
            "category": "dev",
            "categoryLabel": "Dev & Editor Tools Guide",
            "themeClass": "theme-orca-voice",
            "allowDiscord": False,
            "title": "Nem Voice for Orca: Windows Setup, edge-tts & Stop Hook Guide",
            "shortTitle": "Nem Voice for Orca Setup",
            "summary": "Install Python edge-tts and FFmpeg ffplay on Windows, approve the Nem Voice plugin in Orca, and wire your agent Stop hook to a fixed voice/ folder.",
            "estTime": "4 minutes",
            "toc": [
                ("#voice-prereqs", "1. Prerequisites"),
                ("#voice-install", "2. Install & Approve"),
                ("#voice-fixed-folder", "3. Fixed voice/ Path"),
                ("#voice-stop-hook", "4. Agent Stop Hook"),
            ],
            "downloads": ["orca-voice", "obsidian-orca"],
            "ogImage": "/assets/og/og-orca-voice.jpg",
            "sections_html": f"""
        <section class="step-card" id="voice-prereqs">
          <div class="step-head"><span class="step-num">1</span><h2>Install Windows Prerequisites</h2></div>
          <p><strong>Nem Voice for Orca</strong> (v{e(voice['version'])}) runs on <strong>Windows</strong> with Orca <code>{e(voice_orca_ver)}</code>. Make sure Python 3 is on your <code>PATH</code> as <code>python</code>, then install <code>edge-tts</code> and FFmpeg (for <code>ffplay</code> audio playback):</p>
          <div class="code-pre-wrap">
            <div class="code-pre-bar"><span>PowerShell (Windows)</span><button type="button" class="copy-btn" data-copy-target="code-voice-deps">Copy</button></div>
            <pre class="code-pre" id="code-voice-deps" tabindex="0">pip install edge-tts
winget install Gyan.FFmpeg</pre>
          </div>
          <p>Restart your terminal after installing FFmpeg so <code>ffplay</code> is visible on <code>PATH</code>.</p>
        </section>

        <section class="step-card" id="voice-install">
          <div class="step-head"><span class="step-num">2</span><h2>Clone, Install &amp; Approve the Plugin Fingerprint</h2></div>
          <p>If plugins are turned off in Orca, enable them under <strong>Settings -&gt; Plugins</strong>. Clone the public repository and install it into Orca. Nem Voice runs code, so Orca prints a fingerprint on first install; re-run with <code>--approve &lt;fingerprint&gt;</code> to confirm.</p>
          <div class="code-pre-wrap">
            <div class="code-pre-bar"><span>PowerShell</span><button type="button" class="copy-btn" data-copy-target="code-voice-install">Copy</button></div>
            <pre class="code-pre" id="code-voice-install" tabindex="0">git clone https://github.com/Nemreaper/Nem-Orca-Voice-Plugin.git
orca plugin install Nem-Orca-Voice-Plugin</pre>
          </div>
          <p>Run <strong>Nem Voice: Test Current Voice</strong> from the Orca command palette to check audio playback (default voice: <code>en-US-AndrewNeural</code> at <code>-10%</code> rate). Use <code>Ctrl+Alt+V</code> to toggle readback and <code>Ctrl+Alt+X</code> to stop speech immediately.</p>
        </section>

        <section class="step-card" id="voice-fixed-folder">
          <div class="step-head"><span class="step-num">3</span><h2>Copy voice/ to a Fixed Folder</h2></div>
          <p>Orca's internal plugin install path changes whenever you update a plugin. Copy the bundled <code>voice/</code> directory (containing <code>speak_response.py</code>, <code>voice.py</code>, and <code>voice_sample.py</code>) to a permanent folder of your choice, then set <strong>Voice scripts folder</strong> in Orca Settings -&gt; Plugins -&gt; Nem Voice to that fixed path.</p>
        </section>

        <section class="step-card" id="voice-stop-hook">
          <div class="step-head"><span class="step-num">4</span><h2>Wire Your Agent Stop Hook</h2></div>
          <p>Point your agent's <code>Stop</code> hook at <code>speak_response.py</code> inside your fixed voice folder so final replies speak aloud automatically while background worker chatter stays muted. Claude Code: <code>~/.claude/settings.json</code>. The same command works as a Stop hook for Codex and Antigravity.</p>
          <div class="code-pre-wrap">
            <div class="code-pre-bar"><span>Stop hook JSON</span><button type="button" class="copy-btn" data-copy-target="code-voice-hook">Copy</button></div>
            <pre class="code-pre" id="code-voice-hook" tabindex="0">{e(voice_hook_json)}</pre>
          </div>
          <p>Need help with Orca Voice? Open a ticket on <a class="inline-link" href="{e(voice['issuesUrl'])}" target="_blank" rel="noopener noreferrer">GitHub Issues</a>.</p>
        </section>""",
        },
    ]


def build_guides_index(config: dict[str, Any], guides: list[dict[str, Any]]) -> str:
    cards = []
    for g in guides:
        cards.append(f"""
        <article class="product-card {e(g['themeClass'])}" data-cat="{e(g['category'])}">
          <div class="product-body">
            <div class="product-meta">
              <span class="badge badge-accent">{e(g['categoryLabel'])}</span>
              <span class="badge">{e(g['estTime'])}</span>
            </div>
            <h2 class="product-title"><a href="{e(g['route'])}">{e(g['title'])}</a></h2>
            <p class="product-pitch">{e(g['summary'])}</p>
            <div class="product-actions">
              <a href="{e(g['route'])}" class="btn btn-primary btn-sm">Read Guide</a>
            </div>
          </div>
        </article>""")

    body = f"""
    <section class="hero hero-compact">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a><span>/</span><span>Guides</span></div>
        <div class="eyebrow">Setup &amp; Configuration Guides</div>
        <h1>Step-by-step guides</h1>
        <p class="hero-lead">Practical walkthroughs covering CurseForge and GitHub Releases installs, Nem: UI Swap profiles, desktop app first launch, Myslot keybinds, and Windows voice hook setup for Orca.</p>
        <div class="filter-bar" role="group" aria-label="Filter guides" data-filter-group="guidesGrid">
          <button type="button" class="filter-btn active" data-filter="all" aria-pressed="true">All Guides ({len(guides)})</button>
          <button type="button" class="filter-btn" data-filter="wow" aria-pressed="false">World of Warcraft (4)</button>
          <button type="button" class="filter-btn" data-filter="dev" aria-pressed="false">Dev &amp; Editor Tools (1)</button>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="product-grid" id="guidesGrid">
          {"".join(cards)}
        </div>
      </div>
    </section>"""

    return render_page(
        config=config,
        route="/guides/",
        title="Setup Guides | Nemreaper",
        description="Step-by-step setup guides for Nemreaper's WoW addons, desktop apps, Myslot keybinds, and Orca plugins.",
        og_image=config["defaultOgImage"],
        active_nav="guides",
        body_html=body,
        allow_discord=True,
    )


def build_guide_page(config: dict[str, Any], guide: dict[str, Any], products: list[dict[str, Any]]) -> str:
    by_slug = {p["slug"]: p for p in products}
    toc_links = "".join(f'<li><a href="{e(href)}">{e(label)}</a></li>' for href, label in guide["toc"])
    mobile_toc = "".join(f'<a href="{e(href)}">{e(label)}</a>' for href, label in guide["toc"])

    dl_rows = []
    for slug in guide["downloads"]:
        p = by_slug[slug]
        dl_url, dl_label = primary_download_link(p)
        dl_rows.append(f"""
        <div class="dl-item">
          <div>
            <strong><a href="{e(p['route'])}">{e(p['displayName'])}</a></strong>
            <span class="dl-item-meta">v{e(p['version'])} · {e(p['licenseLabel'])}</span>
          </div>
          <a href="{e(dl_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">{e(dl_label)}</a>
        </div>""")

    rail_support = (
        f'<div class="panel-actions"><a href="{e(config["wowDiscordUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-sm btn-full">WoW Discord</a></div>'
        if guide["allowDiscord"]
        else f'<div class="panel-actions"><a href="{e(by_slug["orca-voice"]["issuesUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-sm btn-full">GitHub Issues</a></div>'
    )

    body = f"""
    <nav class="mobile-toc" aria-label="Guide sections">
      {mobile_toc}
    </nav>
    <div class="container">
      <div class="guide-layout">
        <aside class="guide-rail left-rail">
          <h2 class="rail-title">In This Guide</h2>
          <ul class="toc-list">
            {toc_links}
          </ul>
          <p class="footer-meta">Est. reading time: {e(guide['estTime'])}</p>
        </aside>

        <article class="guide-article">
          <div class="breadcrumb"><a href="/">Home</a><span>/</span><a href="/guides/">Guides</a><span>/</span><span>{e(guide['shortTitle'])}</span></div>
          <div class="eyebrow">{e(guide['categoryLabel'])}</div>
          <h1>{e(guide['title'])}</h1>
          <p class="hero-lead">{e(guide['summary'])}</p>
          {guide['sections_html']}
        </article>

        <aside class="guide-rail right-rail">
          <h2 class="rail-title">Related Downloads</h2>
          {"".join(dl_rows)}
          {rail_support}
        </aside>
      </div>
    </div>"""

    return render_page(
        config=config,
        route=guide["route"],
        title=f"{guide['shortTitle']} | Nemreaper Guides",
        description=guide["summary"],
        og_image=guide["ogImage"],
        active_nav="guides",
        body_html=body,
        theme_class=guide["themeClass"],
        allow_discord=guide["allowDiscord"],
    )


def build_downloads_page(config: dict[str, Any], products: list[dict[str, Any]]) -> str:
    rows = []
    for p in products:
        links = []
        if p.get("curseforgeUrl"):
            links.append(f'<a href="{e(p["curseforgeUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">CurseForge</a>')
        if p.get("marketplaceUrl"):
            links.append(f'<a href="{e(p["marketplaceUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">VS Code Marketplace</a>')
        links.append(f'<a href="{e(p["releaseUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">GitHub Releases</a>')
        sha_asset = next((a for a in p["assets"] if a["name"].upper().startswith("SHA256")), None)
        if sha_asset:
            links.append(f'<a href="{e(sha_asset["url"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-sm">SHA256</a>')

        # Visual Fix #9: Phone cards render icon, name, version, and license in ONE header row
        rows.append(f"""
        <tr class="{e(p['themeClass'])}">
          <td>
            <div class="dl-product-cell">
              <img class="dl-product-icon" src="{e(p['iconImage'])}" alt="" width="34" height="34" loading="lazy">
              <div class="dl-product-name-wrap">
                <strong><a class="inline-link" href="{e(p['route'])}">{e(p['displayName'])}</a></strong>
                <span class="dl-item-meta">{e(p['categoryLabel'])}</span>
              </div>
              <div class="dl-mobile-meta">
                <code>v{e(p['version'])}</code>
                {license_badge(p)}
              </div>
            </div>
          </td>
          <td class="dl-col-version"><code>v{e(p['version'])}</code><span class="dl-item-meta">{e(p['publishedAt'])}</span></td>
          <td class="dl-col-compat" data-label="Compatibility">{e(p['compatibility'])}</td>
          <td class="dl-col-license">{license_badge(p)}</td>
          <td class="dl-col-links" data-label="Downloads">
            <div class="dl-links-cell">{"".join(links)}</div>
          </td>
        </tr>""")

    body = f"""
    <section class="hero hero-compact">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a><span>/</span><span>All Downloads</span></div>
        <div class="eyebrow">All releases</div>
        <h1>All Downloads</h1>
        <p class="hero-lead">Latest version and download link for each project.</p>
        <div class="callout callout-warn">
          <strong>Before you install:</strong> Install WoW addons through the <strong>CurseForge app</strong> or the packaged <strong>GitHub Releases ZIP</strong>. Never use GitHub's green <code>Code -&gt; Download ZIP</code> button.
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <table class="dl-table">
          <thead>
            <tr>
              <th scope="col">Project</th>
              <th scope="col">Version</th>
              <th scope="col">Compatibility</th>
              <th scope="col">License</th>
              <th scope="col">Official Links</th>
            </tr>
          </thead>
          <tbody>
            {"".join(rows)}
          </tbody>
        </table>
      </div>
    </section>"""

    return render_page(
        config=config,
        route="/downloads/",
        title="All Downloads | Nemreaper",
        description="Latest version and download link for all 13 public Nemreaper WoW addons, desktop apps, keybinds, and editor tools.",
        og_image=config["defaultOgImage"],
        active_nav="downloads",
        body_html=body,
        allow_discord=True,
    )


def build_faq_page(config: dict[str, Any], products: list[dict[str, Any]]) -> str:
    by_slug = {p["slug"]: p for p in products}
    dps = by_slug["dps-alerts"]
    voice = by_slug["orca-voice"]
    retail_range = dps["details"].get("retailRange", "Retail Midnight")
    forever_iface = dps["details"].get("foreverInterface", "WoW Forever")
    voice_orca_ver = voice["details"].get("engineVersion", "")

    discord_url = e(config["wowDiscordUrl"])
    github_url = e(config["githubProfileUrl"])

    body = f"""
    <section class="hero hero-compact">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a><span>/</span><span>FAQ</span></div>
        <div class="eyebrow">Frequently Asked Questions</div>
        <h1>Questions players &amp; developers ask</h1>
        <p class="hero-lead">Straight answers covering Retail Midnight and WoW Forever compatibility, safe installs, local desktop apps, editor tools, licensing, and support channels.</p>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="section-head"><div><div class="eyebrow">World of Warcraft</div><h2>WoW Addons</h2></div></div>
        <div class="faq-list">
          <details class="faq-item" open>
            <summary>Do the addons work on both Retail Midnight and WoW Forever?</summary>
            <div class="faq-answer"><p>Yes. One download works on both. All 5 addons ship with Retail Midnight (<code>{e(retail_range)}</code>) and WoW Forever (<code>{e(forever_iface)}</code>) <code>.toc</code> files, so WoW loads the right version automatically.</p></div>
          </details>
          <details class="faq-item">
            <summary>Should I install through CurseForge or GitHub Releases?</summary>
            <div class="faq-answer"><p>Use the <strong>CurseForge app</strong> if you want automatic updates. If you prefer manual installs, grab the packaged release <code>.zip</code> from <strong>GitHub Releases</strong> and extract it into your <code>Interface/AddOns/</code> folder. Never use GitHub's green <code>Code -&gt; Download ZIP</code> button because it adds a <code>-main</code> folder name that WoW ignores.</p></div>
          </details>
          <details class="faq-item">
            <summary>Do I need extra voice packs or font addons?</summary>
            <div class="faq-answer"><p>No. All 5 addons support <strong>all 11 WoW locales</strong> out of the box (<code>enUS</code>, <code>deDE</code>, <code>esES</code>, <code>esMX</code>, <code>frFR</code>, <code>itIT</code>, <code>koKR</code>, <code>ptBR</code>, <code>ruRU</code>, <code>zhCN</code>, <code>zhTW</code>, with <code>enGB</code> falling back to <code>enUS</code>). The 4 alert addons pre-bundle voice cues internally (including separate <code>esES</code> and <code>esMX</code> audio packs), while Nem: UI Swap ships all 11 UI locales with no audio files.</p></div>
          </details>
          <details class="faq-item">
            <summary>Why does Nem: Healer Alerts not have raid-frame glows anymore?</summary>
            <div class="faq-answer"><p>WoW <code>12.1</code> restricted reading group buffs during combat, which broke reliable raid-frame glow tracking. That feature was retired cleanly instead of leaving half-broken glows on party frames.</p></div>
          </details>
        </div>
      </div>
    </section>

    <section class="section section-alt">
      <div class="container">
        <div class="section-head"><div><div class="eyebrow">World of Warcraft</div><h2>WoW Desktop Apps &amp; Keybinds</h2></div></div>
        <div class="faq-list">
          <details class="faq-item">
            <summary>Are Nem PvP Coach, Nem: Blitz Caller, and Nem Sim Coach safe under WoW's ToS?</summary>
            <div class="faq-answer"><p>Yes. None of them inject into the game, read game memory, or automate keystrokes. Nem PvP Coach reads finished combat log files locally into SQLite with zero data uploads. Nem: Blitz Caller copies <code>/bg</code> callouts to your clipboard for manual paste, and its optional <code>NemBlitzBridge</code> addon exports the comp as a short code. Enemy names are never included. Nem Sim Coach runs official SimulationCraft locally or imports public Raidbots links. They check GitHub for updates. Sim Coach also downloads game data.</p></div>
          </details>
          <details class="faq-item">
            <summary>Why do Windows SmartScreen or macOS Gatekeeper warn me on first launch?</summary>
            <div class="faq-answer"><p>The desktop apps are unsigned community builds without paid Windows code-signing or Apple notarization certificates. On Windows, click <strong>More info</strong> then <strong>Run anyway</strong>. On macOS, right-click the app and choose <strong>Open</strong> (on macOS Sequoia: <strong>System Settings -&gt; Privacy &amp; Security -&gt; Open Anyway</strong>), or run <code>xattr -cr "/Applications/&lt;App&gt;.app"</code>. Every release includes a <code>SHA256SUMS.txt</code> file so you can check the download. See the <a class="inline-link" href="/guides/desktop-apps-first-launch/">First-Launch Guide</a>.</p></div>
          </details>
          <details class="faq-item">
            <summary>What should I know before importing a Nem WoW Keybinds or Forever Keybinds Myslot profile?</summary>
            <div class="faq-answer"><p>Install the <strong>Myslot</strong> addon for your WoW client (Retail Midnight or WoW Forever 1.60.1) first, and always export a backup of your current bars in <code>/myslot</code> before importing. Myslot clears empty slots on any bars you leave enabled during import, and every class pack stays under WoW's 30 Character macro limit per mode. After importing, check <code>Shift+Y</code> (<code>zLeave</code>) and swap sample consumables (<code>F10</code>-<code>F12</code>), racial (<code>Ctrl+R</code>), and trinket (<code>Ctrl+T</code>) slots to match your character. See the <a class="inline-link" href="/guides/keybinds-myslot-import/">Myslot Import Guide</a>.</p></div>
          </details>
          <details class="faq-item">
            <summary>Does Nem Sim Coach bundle SimulationCraft or Raidbots data?</summary>
            <div class="faq-answer"><p>No. Nem Sim Coach is MIT licensed and does not bundle GPL-3.0 <code>simc</code> or Raidbots static files. On first run, it can auto-detect or install the official <code>simc</code> binary from <code>simulationcraft.org</code> and download Raidbots static item data over HTTPS. Install the <strong>SimulationCraft</strong> addon from CurseForge so <code>/simc</code> works in-game.</p></div>
          </details>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="section-head"><div><div class="eyebrow">Editors &amp; Plugins</div><h2>Dev &amp; Editor Tools</h2></div></div>
        <div class="faq-list">
          <details class="faq-item">
            <summary>How do I install Nem Obsidian in VS Code, Cursor, Windsurf, or VSCodium?</summary>
            <div class="faq-answer"><p>In Visual Studio Code, install straight from the <a class="inline-link" href="https://marketplace.visualstudio.com/items?itemName=Nemreaper.nem-obsidian" target="_blank" rel="noopener noreferrer">VS Code Marketplace</a> (<code>code --install-extension Nemreaper.nem-obsidian</code>). For VS Code forks such as Cursor, Windsurf, or VSCodium, download the <code>.vsix</code> file from <a class="inline-link" href="https://github.com/Nemreaper/Nem-Obsidian-VSCode/releases/latest" target="_blank" rel="noopener noreferrer">GitHub Releases</a> and use <strong>Install from VSIX...</strong> in the Extensions panel.</p></div>
          </details>
          <details class="faq-item">
            <summary>How do I install and update Nem Obsidian for Orca without losing my active theme?</summary>
            <div class="faq-answer"><p>If plugins are off in Orca, enable them under <strong>Settings -&gt; Plugins</strong>. After installing, open <strong>Settings -&gt; Appearance</strong>: choose <strong>Nem Obsidian</strong> or <strong>Nem Obsidian Light</strong>, then <strong>Nem Obsidian Icons</strong>. To update later, run <code>orca plugin update nemreaper.nem-obsidian</code> in place instead of uninstalling and reinstalling.</p></div>
          </details>
          <details class="faq-item">
            <summary>What do I need to get Nem Voice for Orca working?</summary>
            <div class="faq-answer"><p>Nem Voice is Windows-only and requires Orca <code>{e(voice_orca_ver)}</code>, Python 3 on <code>PATH</code> as <code>python</code>, <code>edge-tts</code> (<code>pip install edge-tts</code>), and <code>ffplay</code> from FFmpeg (<code>winget install Gyan.FFmpeg</code>). Follow the step-by-step <a class="inline-link" href="/guides/orca-voice-setup/">Orca Voice Setup Guide</a>.</p></div>
          </details>
        </div>
      </div>
    </section>

    <section class="section section-alt" id="font-licenses">
      <div class="container">
        <div class="section-head"><div><div class="eyebrow">Support &amp; Licensing</div><h2>Bug Reports, Licenses &amp; Web Fonts</h2></div></div>
        <div class="faq-list">
          <details class="faq-item" open>
            <summary>Where should I report a bug or request a feature?</summary>
            <div class="faq-answer">
              <p><strong>WoW Addons, Desktop Apps &amp; Keybinds:</strong> Post in <a class="inline-link" href="{discord_url}" target="_blank" rel="noopener noreferrer">Nem's Nexus Discord (WoW Addons &amp; Apps)</a> or open a GitHub Issue on the matching repository.</p>
              <p><strong>VS Code &amp; Orca Tools:</strong> Open an issue directly on the matching GitHub repository under <a class="inline-link" href="{github_url}" target="_blank" rel="noopener noreferrer">github.com/Nemreaper</a>. The Discord is strictly for WoW projects.</p>
            </div>
          </details>
          <details class="faq-item">
            <summary>Which repositories include an open-source license file?</summary>
            <div class="faq-answer"><p>All 13 repositories have public source code on GitHub. Nine repositories ship an <strong>MIT License</strong> (all 5 WoW addons, Nem Sim Coach, Nem Obsidian for Orca, Nem Voice for Orca, and Nem Obsidian for VS Code). Four repositories (Nem PvP Coach, Nem: Blitz Caller, Nem WoW Keybinds, and Nem WoW Forever Keybinds) have no open-source license yet and are labeled <strong>Source on GitHub</strong> across this site and <a class="inline-link" href="/downloads/">All Downloads</a>.</p></div>
          </details>
          <details class="faq-item">
            <summary>What fonts does this website use?</summary>
            <div class="faq-answer"><p>This website loads zero external font CDNs. Display, UI, and command fonts are self-hosted locally under the SIL Open Font License 1.1: <a class="inline-link" href="/assets/fonts/LICENSES/BarlowCondensed-OFL.txt">Barlow Condensed (OFL)</a>, <a class="inline-link" href="/assets/fonts/LICENSES/ChakraPetch-OFL.txt">Chakra Petch (OFL)</a>, and <a class="inline-link" href="/assets/fonts/LICENSES/JetBrainsMono-OFL.txt">JetBrains Mono (OFL)</a>, paired with native system sans-serif body typography.</p></div>
          </details>
        </div>
      </div>
    </section>"""

    return render_page(
        config=config,
        route="/faq/",
        title="FAQ | Nemreaper",
        description="Answers about Nemreaper's WoW addons, desktop apps, keybinds, VS Code and Orca tools, licensing, and support.",
        og_image=config["defaultOgImage"],
        active_nav="faq",
        body_html=body,
        allow_discord=True,
    )


def build_404_page(config: dict[str, Any]) -> str:
    body = """
    <section class="error-stage">
      <div class="container">
        <p class="error-code" aria-hidden="true">404</p>
        <h1>Page not found</h1>
        <p>That link does not match a page on Nemreaper. Use the links below to jump straight to the catalog, setup guides, or downloads.</p>
        <div class="error-actions">
          <a href="/" class="btn btn-primary">Back to Homepage</a>
          <a href="/downloads/" class="btn">All Downloads</a>
          <a href="/guides/" class="btn btn-ghost">Setup Guides</a>
        </div>
      </div>
    </section>"""

    return render_page(
        config=config,
        route="/404.html",
        title="404 Not Found | Nemreaper",
        description="The requested page could not be found on Nemreaper.",
        og_image=config["defaultOgImage"],
        active_nav="",
        body_html=body,
        allow_discord=True,
        noindex=True,
    )


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Nemreaper static site for GitHub Pages.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    data = json.loads(args.data.read_text(encoding="utf-8"))
    products = validate_inputs(config, data)

    out_dir = args.out if args.out else (ROOT / config.get("outputDir", "dist"))
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    assets_src = ROOT / "assets"
    if not assets_src.is_dir():
        fail(f"Missing assets directory: {assets_src}")
    shutil.copytree(assets_src, out_dir / "assets")
    css_out = out_dir / "assets" / "css" / "styles.css"
    if css_out.is_file():
        raw_css = css_out.read_text(encoding="utf-8")
        min_css = re.sub(r"/\*.*?\*/", "", raw_css, flags=re.S)
        min_css = re.sub(r"\s+", " ", min_css)
        min_css = re.sub(r"\s*([{}:;,>+~])\s*", r"\1", min_css)
        min_css = min_css.replace(";}", "}").strip()
        write_text(css_out, min_css)

    write_text(out_dir / ".nojekyll", "")
    base_url = config["baseUrl"].rstrip("/")
    write_text(
        out_dir / "robots.txt",
        f"User-agent: *\nAllow: /\n\nSitemap: {base_url}/sitemap.xml\n",
    )

    pages: list[tuple[str, str]] = []

    pages.append(("/", build_homepage(config, products)))

    pages.append((
        "/wow/addons/",
        build_category_hub(
            config, products,
            category="wow-addon",
            route="/wow/addons/",
            active_nav="addons",
            eyebrow="5 WoW Addons · Retail Midnight & WoW Forever",
            heading="WoW Addons",
            lead="Role-focused alert addons for Tanks, Healers, DPS, and Pet classes plus one-click PvE and PvP UI swapping. One download covers Retail Midnight and WoW Forever across all 11 WoW locales.",
            title="WoW Addons | Nemreaper",
            description="Five World of Warcraft addons for Retail Midnight and WoW Forever across all 11 WoW locales.",
            extra_callout='<div class="callout callout-warn"><strong>Before you install:</strong> Use the <strong>CurseForge app</strong> or download the packaged release ZIP from <strong>GitHub Releases</strong>. Never use GitHub\'s green <code>Code -&gt; Download ZIP</code> button.</div>',
            allow_discord=True,
        ),
    ))
    pages.append((
        "/wow/apps/",
        build_category_hub(
            config, products,
            category="wow-app",
            route="/wow/apps/",
            active_nav="apps",
            eyebrow="3 WoW Desktop Apps & 2 Keybind Sets",
            heading="WoW Apps & Keybinds",
            lead="Local Windows and macOS tools for arena combat-log review, Battleground Blitz shotcalling, and SimulationCraft upgrade ranking, plus unified Retail Midnight (40 specs) and WoW Forever 1.60.1 (28 PvE specs) keybind sets.",
            title="WoW Apps & Keybinds | Nemreaper",
            description="Three local Windows and macOS World of Warcraft desktop apps plus unified Retail and WoW Forever keybind sets.",
            extra_callout='<div class="callout"><strong>First-launch tip:</strong> Desktop apps are unsigned community builds with <code>SHA256SUMS.txt</code>. They check GitHub for updates. Sim Coach also downloads game data. See the <a class="inline-link" href="/guides/desktop-apps-first-launch/">SmartScreen &amp; Gatekeeper Guide</a>.</div>',
            allow_discord=True,
        ),
    ))
    pages.append((
        "/tools/",
        build_category_hub(
            config, products,
            category="dev-tool",
            route="/tools/",
            active_nav="tools",
            eyebrow="3 Dev & Editor Tools · VS Code & Orca",
            heading="Dev & Editor Tools",
            lead="High-contrast Nem Obsidian dark and light themes for VS Code and Orca, 38 dual-mode SVG file icons, and a Windows text-to-speech plugin for Orca agent replies.",
            title="Dev & Editor Tools | Nemreaper",
            description="High-contrast Nem Obsidian themes for VS Code and Orca plus Windows Neural voice readback for Orca.",
            extra_callout='<div class="callout"><strong>Support channel:</strong> All bug reports and feature requests for VS Code and Orca tools are handled directly through GitHub Issues.</div>',
            allow_discord=False,
        ),
    ))

    for prod in products:
        pages.append((prod["route"], build_product_page(config, prod, products)))

    guides = get_guides_catalog(products)
    pages.append(("/guides/", build_guides_index(config, guides)))
    for g in guides:
        pages.append((g["route"], build_guide_page(config, g, products)))

    pages.append(("/downloads/", build_downloads_page(config, products)))
    pages.append(("/faq/", build_faq_page(config, products)))

    sitemap_urls = []
    for route, html_doc in pages:
        rel = route.strip("/")
        target = out_dir / "index.html" if not rel else (out_dir / rel / "index.html")
        write_text(target, html_doc)
        sitemap_urls.append(f"{base_url}{route}")

    write_text(out_dir / "404.html", build_404_page(config))

    lastmod = data.get("generatedAt", "")[:10]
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
