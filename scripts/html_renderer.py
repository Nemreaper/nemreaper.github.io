#!/usr/bin/env python3
"""
HTML page renderer for the Nemreaper static website.

Consumes an immutable SiteContext from scripts/site_context.py and renders all
pages using data-driven navigation, footer, and support blocks.
"""

from __future__ import annotations

from typing import Any

from orca_stats import OrcaPluginStats
from site_context import SiteContext, e, render_template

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

NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("WoW Addons", "/wow/addons/", "addons"),
    ("Desktop Apps", "/wow/apps/", "apps"),
    ("Keybind Builder", "/keybinds/", "keybinds"),
    ("Dev Tools", "/tools/", "tools"),
    ("Guides", "/guides/", "guides"),
    ("Downloads", "/downloads/", "downloads"),
    ("FAQ", "/faq/", "faq"),
)

APP_CATEGORIES: tuple[str, ...] = ("wow-app", "desktop-app")


def fmt_bytes(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n} B"


def license_badge(prod: dict[str, Any]) -> str:
    cls = "badge badge-license-mit" if prod["hasLicenseFile"] else "badge badge-license-source"
    return f'<span class="{cls}">{e(prod["licenseLabel"])}</span>'


def primary_download_link(prod: dict[str, Any]) -> tuple[str, str]:
    if prod.get("curseforgeUrl"):
        return prod["curseforgeUrl"], "CurseForge"
    if prod.get("marketplaceUrl"):
        return prod["marketplaceUrl"], "VS Code Marketplace"
    return prod["releaseUrl"], "GitHub Releases"


def find_windows_setup_asset(prod: dict[str, Any]) -> dict[str, Any] | None:
    return next((a for a in prod["assets"] if a["name"].lower().endswith("-setup.exe")), None)


def _asset_sort_key(asset: dict[str, Any]) -> tuple[int, str]:
    name = asset["name"].lower()
    if name.endswith("-setup.exe"):
        return (0, name)
    if "windows" in name and name.endswith(".zip"):
        return (1, name)
    if "macos" in name and name.endswith(".zip"):
        return (2, name)
    if name.startswith("sha256"):
        return (9, name)
    return (3, name)


def _render_asset_badge(asset: dict[str, Any]) -> str:
    name = asset["name"].lower()
    size = int(asset.get("sizeBytes") or 0)
    if name.endswith("-setup.exe"):
        label = f"Recommended · {fmt_bytes(size)}" if size > 0 else "Recommended"
        return f'<span class="badge badge-accent">{e(label)}</span>'
    if size > 0:
        return f'<span class="badge">{e(fmt_bytes(size))}</span>'
    if "windows" in name and name.endswith(".zip"):
        return '<span class="badge">Windows Portable ZIP</span>'
    if "macos" in name and name.endswith(".zip"):
        return '<span class="badge">macOS Universal ZIP</span>'
    if name.startswith("sha256"):
        return '<span class="badge">SHA-256</span>'
    return '<span class="badge">Release File</span>'


def _render_dev_tool_footer_items(ctx: SiteContext) -> str:
    return "\n            ".join(
        f'<li><a href="{e(tool["route"])}">{e(tool["displayName"])}</a></li>'
        for tool in ctx.dev_tools
    )


def render_page(
    ctx: SiteContext,
    *,
    route: str,
    title: str,
    description: str,
    og_image: str,
    active_nav: str,
    body_html: str,
    theme_class: str = "",
    allow_discord: bool = True,
    noindex: bool = False,
    extra_css: tuple[str, ...] = (),
    extra_js: tuple[str, ...] = (),
) -> str:
    config = ctx.config
    counts = ctx.counts
    base_url = config["baseUrl"].rstrip("/")
    canonical = f"{base_url}{route}"
    og_image_abs = f"{base_url}{og_image}" if og_image.startswith("/") else og_image
    github_url = config["githubProfileUrl"]
    youtube_url = config.get("youtubeUrl", "https://www.youtube.com/@Nemreaper")
    youtube_label = config.get("youtubeLabel", "YouTube (@Nemreaper)")
    discord_url = config["wowDiscordUrl"]
    discord_label = config["wowDiscordLabel"]
    total_count = counts["total"]
    addon_count = counts["addons"]
    wow_app_count = counts["wow_apps"]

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
    drawer_links_html.append(
        f'<li><a href="{e(youtube_url)}" target="_blank" rel="noopener noreferrer">{e(youtube_label)}</a></li>'
    )

    body_cls = f' class="{e(theme_class)}"' if theme_class else ""
    robots_meta = '\n  <meta name="robots" content="noindex">' if noindex else ""
    extra_css_html = "".join(f'\n  <link rel="stylesheet" href="{e(href)}">' for href in extra_css)
    extra_js_html = "".join(f'\n  <script src="{e(src)}" defer></script>' for src in extra_js)
    dev_tool_links_html = _render_dev_tool_footer_items(ctx)

    if allow_discord:
        footer_cols = f"""
      <div class="footer-cols">
        <div>
          <a href="/" class="brand-lockup">
            <img src="/assets/img/brand-avatar.webp" alt="Nemreaper logo" class="brand-mark" width="36" height="36">
            <span>NEM<span class="brand-name-accent">REAPER</span></span>
          </a>
          <p class="footer-meta">{total_count} public game and editor projects by Nemreaper.</p>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">Games &amp; Desktop Apps</h2>
          <ul>
            <li><a href="/wow/addons/">WoW Addons ({addon_count})</a></li>
            <li><a href="/wow/apps/">Desktop Apps &amp; Keybinds ({wow_app_count})</a></li>
            <li><a href="/guides/">Setup Guides</a></li>
            <li><a href="{e(discord_url)}" target="_blank" rel="noopener noreferrer">{e(discord_label)}</a></li>
          </ul>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">Dev &amp; Editor Tools</h2>
          <ul>
            {dev_tool_links_html}
            <li><a href="{e(github_url)}" target="_blank" rel="noopener noreferrer">GitHub Issues (Support)</a></li>
          </ul>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">Site</h2>
          <ul>
            <li><a href="/downloads/">All Downloads</a></li>
            <li><a href="/faq/">FAQ</a></li>
            <li><a href="{e(github_url)}" target="_blank" rel="noopener noreferrer">GitHub Profile</a></li>
            <li><a href="{e(youtube_url)}" target="_blank" rel="noopener noreferrer">{e(youtube_label)}</a></li>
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
          <p class="footer-meta">{total_count} public game and editor projects by Nemreaper.</p>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">Dev &amp; Editor Tools</h2>
          <ul>
            <li><a href="/tools/">All Dev &amp; Editor Tools</a></li>
            {dev_tool_links_html}
          </ul>
        </div>
        <div class="footer-col">
          <h2 class="footer-col-title">Site &amp; Support</h2>
          <ul>
            <li><a href="/guides/orca-voice-setup/">Orca Voice Setup Guide</a></li>
            <li><a href="/downloads/">All Downloads</a></li>
            <li><a href="/faq/">FAQ</a></li>
            <li><a href="{e(github_url)}" target="_blank" rel="noopener noreferrer">GitHub Profile &amp; Issues</a></li>
            <li><a href="{e(youtube_url)}" target="_blank" rel="noopener noreferrer">{e(youtube_label)}</a></li>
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
  <link rel="stylesheet" href="/assets/css/styles.css">{extra_css_html}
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
        <span>Not affiliated with or endorsed by Blizzard Entertainment or Grinding Gear Games.</span>
        <span>Display &amp; UI fonts: Barlow Condensed, Chakra Petch, JetBrains Mono (<a class="inline-link" href="/faq/#font-licenses">SIL OFL 1.1</a>).</span>
      </div>
    </div>
  </footer>
  <script src="/assets/js/site.js" defer></script>{extra_js_html}
</body>
</html>
"""


def _product_orca_stats(ctx: SiteContext, prod: dict[str, Any]) -> OrcaPluginStats | None:
    stats = ctx.orca_stats.get(prod.get("orcaPluginId"))
    if stats is None or stats.installs <= 0 or not stats.formatted_installs:
        return None
    return stats


def render_product_card(
    prod: dict[str, Any],
    orca_stats: OrcaPluginStats | None = None,
    is_tail: bool = False,
) -> str:
    dl_url, dl_label = primary_download_link(prod)
    meta_right = f'v{e(prod["version"])}'
    if prod.get("slashPrimary"):
        meta_right = f'v{e(prod["version"])} · {e(prod["slashPrimary"])}'

    if orca_stats is not None and orca_stats.installs > 0 and orca_stats.formatted_installs:
        meta_right_html = (
            '<div class="product-meta-badges">'
            '<span class="badge badge-orca-stats" '
            'title="Anonymous opt-in Orca Discover installs (actual total is higher)">'
            f'{e(orca_stats.formatted_installs)} Orca installs</span>'
            f'<span class="badge">{meta_right}</span>'
            "</div>"
        )
    else:
        meta_right_html = f'<span class="badge">{meta_right}</span>'

    filter_cat = "desktop-app" if prod["category"] in APP_CATEGORIES else prod["category"]
    tail_cls = " is-tail" if is_tail else ""
    return f"""
      <article class="product-card {e(prod['themeClass'])}{tail_cls}" data-cat="{e(filter_cat)}">
        <a href="{e(prod['route'])}" class="product-thumb" aria-label="Open {e(prod['displayName'])} product page">
          <img class="cover" src="{e(prod['coverImage'])}" alt="{e(prod['coverAlt'])}" width="1080" height="675" loading="lazy">
        </a>
        <div class="product-body">
          <div class="product-meta">
            <span class="badge badge-accent">{e(prod['categoryLabel'])}</span>
            {meta_right_html}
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


def build_homepage(ctx: SiteContext) -> str:
    config = ctx.config
    products = ctx.products
    counts = ctx.counts
    by_slug = ctx.products_by_slug
    featured_candidates = ["dps-alerts", "pvp-coach", "poe2-companion", "diablo4-companion", "obsidian-vscode"]
    featured_slugs = [s for s in featured_candidates if s in by_slug]
    if not featured_slugs:
        featured_slugs = [p["slug"] for p in products[:5]]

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
            f'data-theme="{e(p["themeClass"])}" '
            f'data-cta="Open {e(p["shortName"])}">{e(p["shortName"])}</button>'
        )

    first = by_slug[featured_slugs[0]]
    cards_html = "".join(
        render_product_card(
            p,
            _product_orca_stats(ctx, p),
            is_tail=(len(products) % 2 == 1 and idx == len(products) - 1),
        )
        for idx, p in enumerate(products)
    )

    dev_tool_issue_buttons = "\n              ".join(
        f'<a href="{e(tool["issuesUrl"])}" target="_blank" rel="noopener noreferrer" '
        f'class="btn btn-sm">{e(tool["displayName"])} Issues</a>'
        for tool in ctx.dev_tools
    )

    total_count = counts["total"]
    addon_count = counts["addons"]
    wow_app_count = counts["wow_apps"]
    desktop_app_count = counts["desktop_apps"]
    keybind_count = counts["keybinds"]
    dev_tool_count = counts["dev_tools"]
    apps_stat_val = f"{desktop_app_count} + {keybind_count}" if keybind_count else str(wow_app_count)

    body = f"""
    <section class="hero">
      <div class="container hero-grid">
        <div>
          <div class="eyebrow">{total_count} Public Projects · WoW, PoE 2, Diablo IV &amp; Editor Tools</div>
          <h1>{e(config['siteTagline'])}</h1>
          <p class="hero-lead">
            I'm Nemreaper. Everything here started because I wanted cleaner alerts in Retail and WoW Forever, faster PvP and sim review on my desktop, or a high-contrast theme I could stare at for hours without eye strain. Most projects are MIT licensed. Check each project's license.
          </p>
          <div class="hero-ctas">
            <a href="/wow/addons/" class="btn btn-primary">WoW Addons</a>
            <a href="/wow/apps/" class="btn">Desktop Apps &amp; Keybinds</a>
            <a href="/tools/" class="btn btn-ghost">Dev &amp; Editor Tools</a>
          </div>
          <div class="stat-strip stat-strip-kpi">
            <div class="stat-cell">
              <span class="stat-val">{addon_count}</span>
              <span class="stat-lbl">WoW Addons</span>
            </div>
            <div class="stat-cell">
              <span class="stat-val">{apps_stat_val}</span>
              <span class="stat-lbl">Desktop Apps &amp; Keybinds</span>
            </div>
            <div class="stat-cell">
              <span class="stat-val">{dev_tool_count}</span>
              <span class="stat-lbl">Dev &amp; Editor Tools</span>
            </div>
            <div class="stat-cell">
              <span class="stat-val">11</span>
              <span class="stat-lbl">WoW Locales</span>
            </div>
          </div>
        </div>

        <div id="heroStageCard" class="stage-card {e(first['themeClass'])}">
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
            <a id="heroStageLink" href="{e(first['route'])}" class="btn btn-primary btn-sm">Open {e(first['shortName'])}</a>
          </div>
        </div>
      </div>
    </section>

    <section class="section section-alt section-tight">
      <div class="container">
        <div class="card-grid-3">
          <div class="value-card">
            <h2>Public source on GitHub</h2>
            <p>All {total_count} projects live publicly under <code>github.com/Nemreaper</code> with changelogs, release zips, and license status listed for each project.</p>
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
            <h2>All {total_count} public projects</h2>
          </div>
          <div class="filter-bar" role="group" aria-label="Filter products" data-filter-group="productGrid">
            <button type="button" class="filter-btn active" data-filter="all" aria-pressed="true">All {total_count}</button>
            <button type="button" class="filter-btn" data-filter="wow-addon" aria-pressed="false">WoW Addons ({addon_count})</button>
            <button type="button" class="filter-btn" data-filter="desktop-app" aria-pressed="false">Desktop Apps &amp; Keybinds ({wow_app_count})</button>
            <button type="button" class="filter-btn" data-filter="dev-tool" aria-pressed="false">Dev &amp; Editor Tools ({dev_tool_count})</button>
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
            <p class="section-sub">Game projects and editor tools use separate support channels so bug reports go straight to the right place.</p>
          </div>
          <a href="/guides/" class="btn btn-sm">Setup Guides</a>
        </div>
        <div class="feature-grid">
          <div class="panel panel-accent">
            <h3>For WoW Addons, Desktop Apps &amp; Keybinds</h3>
            <p>Jump into <strong>Nem's Nexus Discord</strong> for bug reports, feature requests, and private combat-log tickets across WoW, PoE 2, and Diablo IV, or open an issue on the project's GitHub repo.</p>
            <div class="panel-actions">
              <a href="{e(config['wowDiscordUrl'])}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">{e(config['wowDiscordLabel'])}</a>
              <a href="{e(config.get('youtubeUrl', 'https://www.youtube.com/@Nemreaper'))}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">{e(config.get('youtubeLabel', 'YouTube (@Nemreaper)'))}</a>
              <a href="/downloads/" class="btn btn-sm">All Downloads</a>
            </div>
          </div>
          <div class="panel panel-accent">
            <h3>For Dev, Voice &amp; Editor Tools</h3>
            <p>Open an issue directly on the matching GitHub repo under <code>github.com/Nemreaper</code>. The Discord is for gaming projects (WoW, PoE 2, Diablo IV), so GitHub Issues is the right channel for dev, voice, and editor tools.</p>
            <div class="panel-actions">
              {dev_tool_issue_buttons}
            </div>
          </div>
        </div>
      </div>
    </section>"""

    return render_page(
        ctx,
        route="/",
        title="Nemreaper | WoW Addons, Desktop Tools & Editor Themes",
        description=(
            f"Public hub for Nemreaper's {addon_count} World of Warcraft addons, "
            f"{desktop_app_count} desktop apps, {keybind_count} keybind sets, "
            f"and {dev_tool_count} VS Code and Orca tools."
        ),
        og_image=config["defaultOgImage"],
        active_nav="home",
        body_html=body,
        allow_discord=True,
    )


def build_category_hub(
    ctx: SiteContext,
    *,
    category: str | tuple[str, ...],
    route: str,
    active_nav: str,
    eyebrow: str,
    heading: str,
    lead: str,
    title: str,
    description: str,
    extra_callout: str,
    allow_discord: bool,
    discord_cta_label: str = "WoW Discord",
) -> str:
    config = ctx.config
    categories = (category,) if isinstance(category, str) else category
    subset = [p for p in ctx.products if p["category"] in categories]
    cards = "".join(
        render_product_card(
            p,
            _product_orca_stats(ctx, p),
            is_tail=(len(subset) % 2 == 1 and idx == len(subset) - 1),
        )
        for idx, p in enumerate(subset)
    )
    support_cta = (
        f'<a href="{e(config["wowDiscordUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost">{e(discord_cta_label)}</a>'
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
        ctx,
        route=route,
        title=title,
        description=description,
        og_image=config["defaultOgImage"],
        active_nav=active_nav,
        body_html=body,
        allow_discord=allow_discord,
    )


def build_product_page(ctx: SiteContext, prod: dict[str, Any]) -> str:
    config = ctx.config
    is_game = prod["category"] in ("wow-addon", *APP_CATEGORIES)
    is_wow_only = prod["category"] in ("wow-addon", "wow-app")
    active_nav = (
        "addons"
        if prod["category"] == "wow-addon"
        else ("apps" if prod["category"] in APP_CATEGORIES else "tools")
    )
    parent_label, parent_route = (
        ("WoW Addons", "/wow/addons/")
        if prod["category"] == "wow-addon"
        else (
            ("Desktop Apps & Keybinds", "/wow/apps/")
            if prod["category"] in APP_CATEGORIES
            else ("Dev & Editor Tools", "/tools/")
        )
    )

    dl_url, dl_label = primary_download_link(prod)
    setup_asset = find_windows_setup_asset(prod)
    if dl_label != "GitHub Releases":
        ctas = [
            f'<a href="{e(dl_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-primary">{e(f"Get on {dl_label}")}</a>',
            f'<a href="{e(prod["releaseUrl"])}" target="_blank" rel="noopener noreferrer" class="btn">GitHub Releases</a>',
        ]
    elif setup_asset is not None:
        ctas = [
            f'<a href="{e(setup_asset["url"])}" target="_blank" rel="noopener noreferrer" class="btn btn-primary">Windows Setup.exe</a>',
            f'<a href="{e(prod["releaseUrl"])}" target="_blank" rel="noopener noreferrer" class="btn">GitHub Releases</a>',
        ]
    else:
        ctas = [f'<a href="{e(dl_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-primary">GitHub Releases</a>']
    if prod["slug"] == "keybinds":
        ctas.insert(0, '<a href="/keybinds/" class="btn btn-primary">Open Interactive Keybind Builder</a>')
    ctas.append(f'<a href="{e(prod["repoUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">Source</a>')
    ctas.append(f'<a href="{e(prod["issuesUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">Issues</a>')
    if is_game:
        discord_btn_label = "WoW Discord" if is_wow_only else "Discord"
        ctas.append(
            f'<a href="{e(config["wowDiscordUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-sm">{discord_btn_label}</a>'
        )

    stat_3_val = "11 Locales" if prod["category"] == "wow-addon" else prod["publishedAt"]
    stat_3_lbl = "All 11 WoW Locales" if prod["category"] == "wow-addon" else "Latest Release"

    features_li = "".join(f"<li>{e(f)}</li>" for f in prod["features"])

    wow_install_warn = ""
    if prod["category"] == "wow-addon":
        wow_install_warn = """
        <div class="callout callout-warn">
          <strong>Before you install:</strong> Use the <strong>CurseForge app</strong> or download the release <code>.zip</code> from <strong>GitHub Releases</strong>. Never use GitHub's green <code>Code -&gt; Download ZIP</code> button because it adds a <code>-main</code> folder suffix that World of Warcraft cannot load.
        </div>"""

    video_html = ""
    video = prod.get("video")
    if video:
        vid_w, vid_h = ctx.image_dimensions[video["thumbnail"]]
        vid_aria = f'{video["title"]} ({video["duration"]}, opens in a new tab)'
        yt_channel_url = config.get("youtubeUrl", "https://www.youtube.com/@Nemreaper")
        yt_channel_label = config.get("youtubeLabel", "YouTube (@Nemreaper)")
        video_html = f"""
    <section class="section section-alt">
      <div class="container">
        <div class="section-head">
          <div>
            <div class="eyebrow">Walkthrough</div>
            <h2>Video Preview</h2>
          </div>
          <a href="{e(yt_channel_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">{e(yt_channel_label)}</a>
        </div>
        <div class="yt-preview-wrap">
          <a href="{e(video['url'])}" target="_blank" rel="noopener noreferrer" class="yt-preview-card" aria-label="{e(vid_aria)}">
            <div class="yt-preview-frame">
              <img src="{e(video['thumbnail'])}" alt="{e(video['thumbnailAlt'])}" width="{vid_w}" height="{vid_h}" loading="lazy">
              <span class="yt-preview-play" aria-hidden="true"><span class="yt-preview-play-tri"></span></span>
              <span class="yt-preview-duration" aria-hidden="true">{e(video['duration'])}</span>
            </div>
            <div class="yt-preview-cap">
              <span class="yt-preview-title">{e(video['title'])}</span>
              <span class="badge badge-accent">{e(video['caption'])}</span>
            </div>
          </a>
        </div>
      </div>
    </section>"""

    gallery_html = ""
    media_items = prod.get("mediaGallery") or []
    if media_items:
        cards = []
        for item in media_items:
            img_w, img_h = ctx.image_dimensions[item["src"]]
            cards.append(f"""
            <figure class="media-card">
              <a class="media-expand-link" href="{e(item['src'])}" target="_blank" rel="noopener noreferrer" aria-label="View full-resolution screenshot: {e(item['caption'])}">
                <img src="{e(item['src'])}" alt="{e(item['alt'])}" width="{img_w}" height="{img_h}" loading="lazy">
              </a>
              <figcaption class="media-card-cap">
                <span>{e(item['caption'])}</span>
                <div class="media-cap-meta">
                  <span class="badge badge-accent">{e(item['badge'])}</span>
                  <a class="badge media-expand-pill" href="{e(item['src'])}" target="_blank" rel="noopener noreferrer">Full size ↗</a>
                </div>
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

    sorted_assets = sorted(prod["assets"], key=_asset_sort_key)
    asset_items = "".join(
        f'<li><a class="inline-link" href="{e(a["url"])}" target="_blank" rel="noopener noreferrer">{e(a["name"])}</a>{_render_asset_badge(a)}</li>'
        for a in sorted_assets
    )

    license_sentence = (
        f"{str(prod['licenseLabel']).rstrip('.')}."
        if prod["hasLicenseFile"]
        else "No open-source license yet."
    )
    palette_credit_html = (
        f'<p><strong>Credits:</strong> {e(prod["paletteCredit"])}</p>'
        if prod.get("paletteCredit")
        else ""
    )

    orca_stats = _product_orca_stats(ctx, prod)
    if orca_stats is not None:
        stage_bar_right_html = (
            '<div class="stage-bar-badges">'
            '<span class="badge badge-orca-stats" '
            'title="Anonymous opt-in Orca Discover installs (actual total is higher)">'
            f'{e(orca_stats.formatted_installs)} Orca installs (opt-in)</span>'
            f'<span class="badge">{e(prod["coverLabel"])} · v{e(prod["version"])}</span>'
            "</div>"
        )
        recent_note = (
            f"{orca_stats.formatted_installs30d} in the last 30 days; "
            if orca_stats.installs30d is not None and orca_stats.installs30d > 0
            else ""
        )
        orca_stats_html = (
            '<p class="orca-stats-note"><strong>Orca Discover:</strong> '
            f'<a class="inline-link" href="{e(orca_stats.discover_url)}" '
            f'target="_blank" rel="noopener noreferrer">{e(orca_stats.formatted_installs)} opt-in installs</a> '
            f"({e(recent_note)}anonymous opt-in telemetry only, actual installs are higher).</p>"
        )
    else:
        stage_bar_right_html = f'<span class="badge">{e(prod["coverLabel"])} · v{e(prod["version"])}</span>'
        orca_stats_html = ""

    discord_support_label = config["wowDiscordLabel"] if is_wow_only else "Nem's Nexus Discord"
    support_panel = (
        f'<p>Open an issue on <a class="inline-link" href="{e(prod["issuesUrl"])}" target="_blank" rel="noopener noreferrer">GitHub Issues</a> or post in <a class="inline-link" href="{e(config["wowDiscordUrl"])}" target="_blank" rel="noopener noreferrer">{e(discord_support_label)}</a>.</p>'
        if is_game
        else f'<p>Report bugs or request changes directly on <a class="inline-link" href="{e(prod["issuesUrl"])}" target="_blank" rel="noopener noreferrer">GitHub Issues</a>. Editor and Orca tools are supported exclusively through GitHub.</p>'
    )

    related_candidates = [
        p
        for p in ctx.products
        if p["slug"] != prod["slug"]
        and (
            (p["category"] == "dev-tool")
            if not is_game
            else (
                p["category"] in APP_CATEGORIES
                if prod["category"] in APP_CATEGORIES
                else p["category"] == prod["category"]
            )
        )
    ]
    if prod["category"] == "desktop-app" and not is_wow_only:
        related_candidates.sort(key=lambda p: (0 if p["category"] == "desktop-app" and "wow" not in p["slug"] and p["slug"] not in ("pvp-coach", "blitz-caller", "sim-coach") else 1))
    related = related_candidates[:4]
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

    stat_2_lbl = "Platform" if prod["category"] in APP_CATEGORIES else "Includes"
    stat_2_val = prod["specsSummary"]
    if prod["category"] == "desktop-app" and " · " in stat_2_val:
        stat_2_val = stat_2_val.split(" · ")[-1].strip()
    body = f"""
    <section class="hero">
      <div class="container hero-grid hero-grid-product">
        <div class="product-hero-head">
          <div class="breadcrumb"><a href="/">Home</a><span>/</span><a href="{e(parent_route)}">{e(parent_label)}</a><span>/</span><span>{e(prod['displayName'])}</span></div>
          <div class="eyebrow">{e(prod['categoryLabel'])}</div>
          <div class="product-title-row">
            <img src="{e(prod['iconImage'])}" alt="{e(prod['displayName'])} icon" class="product-hero-icon" width="56" height="56">
            <h1>{e(prod['displayName'])}</h1>
          </div>
          <p class="hero-tagline">{e(prod['tagline'])}</p>
        </div>

        <p class="hero-lead product-hero-lead">{e(prod['whatItSolves'])}</p>

        <div class="hero-ctas product-hero-cta">
          {"".join(ctas)}
        </div>

        <div class="stat-strip product-hero-stats">
          <div class="stat-cell">
            <span class="stat-val">v{e(prod['version'])}</span>
            <span class="stat-lbl">Current Release</span>
          </div>
          <div class="stat-cell">
            <span class="stat-val">{e(stat_2_val)}</span>
            <span class="stat-lbl">{stat_2_lbl}</span>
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

        <div class="stage-card product-hero-stage">
          <div class="stage-bar">
            <span class="badge badge-accent">{e(prod['categoryLabel'])}</span>
            {stage_bar_right_html}
          </div>
          <div class="stage-media">
            <a class="media-expand-link" href="{e(prod['coverImage'])}" target="_blank" rel="noopener noreferrer" aria-label="View full-resolution preview of {e(prod['displayName'])}">
              <img src="{e(prod['coverImage'])}" alt="{e(prod['coverAlt'])}" width="1080" height="675" fetchpriority="high">
            </a>
          </div>
          <div class="stage-caption">
            <div class="stage-caption-text">
              <strong>Compatibility:</strong> {e(prod['compatibility'])}.
            </div>
            <div class="media-cap-meta">
              {license_badge(prod)}
              <a class="badge media-expand-pill" href="{e(prod['coverImage'])}" target="_blank" rel="noopener noreferrer">Full size ↗</a>
            </div>
          </div>
        </div>
      </div>
    </section>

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
          {orca_stats_html}
          <ul class="asset-list">
            {asset_items}
          </ul>
        </article>
      </div>
    </section>
    {video_html}
    {gallery_html}
    {locales_html}

    <section class="section">
      <div class="container feature-grid">
        <div>
          <div class="eyebrow">{cmd_title}</div>
          <h2 class="block-title">{cmd_heading}</h2>
          <div class="cmd-block">
            {cmd_rows}
          </div>
        </div>

        <div>
          <div class="eyebrow">Quick Install &amp; Support</div>
          <h2 class="block-title">Install &amp; Get Help</h2>
          <div class="panel-stack">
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
        ctx,
        route=prod["route"],
        title=f"{prod['displayName']} v{prod['version']} | Nemreaper",
        description=f"{prod['tagline']} Latest release v{prod['version']} ({prod['compatibility']}).",
        og_image=prod["ogImage"],
        active_nav=active_nav,
        body_html=body,
        theme_class=prod["themeClass"],
        allow_discord=is_game,
    )


def build_guides_index(ctx: SiteContext) -> str:
    guides = ctx.guides
    wow_guides = sum(1 for g in guides if g["category"] == "wow")
    dev_guides = sum(1 for g in guides if g["category"] == "dev")
    cards = []
    for idx, g in enumerate(guides):
        tail_cls = " is-tail" if (len(guides) % 2 == 1 and idx == len(guides) - 1) else ""
        cards.append(f"""
        <article class="product-card {e(g['themeClass'])}{tail_cls}" data-cat="{e(g['category'])}">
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
          <button type="button" class="filter-btn" data-filter="wow" aria-pressed="false">Games &amp; Desktop Apps ({wow_guides})</button>
          <button type="button" class="filter-btn" data-filter="dev" aria-pressed="false">Dev &amp; Editor Tools ({dev_guides})</button>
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
        ctx,
        route="/guides/",
        title="Setup Guides | Nemreaper",
        description="Step-by-step setup guides for Nemreaper's WoW addons, desktop apps, Myslot keybinds, and Orca plugins.",
        og_image=ctx.config["defaultOgImage"],
        active_nav="guides",
        body_html=body,
        allow_discord=True,
    )


def build_guide_page(ctx: SiteContext, guide: dict[str, Any]) -> str:
    config = ctx.config
    by_slug = ctx.products_by_slug
    toc_links = "".join(f'<li><a href="{e(href)}">{e(label)}</a></li>' for href, label in guide["toc"])
    mobile_toc = "".join(f'<a href="{e(href)}">{e(label)}</a>' for href, label in guide["toc"])

    dl_rows = []
    for slug in guide["downloads"]:
        p = by_slug.get(slug)
        if not p:
            continue
        dl_url, dl_label = primary_download_link(p)
        dl_rows.append(f"""
        <div class="dl-item">
          <div>
            <strong><a href="{e(p['route'])}">{e(p['displayName'])}</a></strong>
            <span class="dl-item-meta">v{e(p['version'])} · {e(p['licenseLabel'])}</span>
          </div>
          <a href="{e(dl_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm">{e(dl_label)}</a>
        </div>""")

    dev_issues_url = (
        by_slug["orca-voice"]["issuesUrl"]
        if "orca-voice" in by_slug
        else config["githubProfileUrl"]
    )
    rail_support = (
        f'<div class="panel-actions"><a href="{e(config["wowDiscordUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-sm btn-full">WoW Discord</a></div>'
        if guide["allowDiscord"]
        else f'<div class="panel-actions"><a href="{e(dev_issues_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-sm btn-full">GitHub Issues</a></div>'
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
        ctx,
        route=guide["route"],
        title=f"{guide['shortTitle']} | Nemreaper Guides",
        description=guide["summary"],
        og_image=guide["ogImage"],
        active_nav="guides",
        body_html=body,
        theme_class=guide["themeClass"],
        allow_discord=guide["allowDiscord"],
    )


def build_downloads_page(ctx: SiteContext) -> str:
    rows = []
    for p in ctx.products:
        links = []
        if p.get("curseforgeUrl"):
            links.append(f'<a href="{e(p["curseforgeUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">CurseForge</a>')
        if p.get("marketplaceUrl"):
            links.append(f'<a href="{e(p["marketplaceUrl"])}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">Marketplace</a>')
        setup_asset = find_windows_setup_asset(p)
        if setup_asset:
            links.append(f'<a href="{e(setup_asset["url"])}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">Windows Setup</a>')
        gh_btn_cls = "btn btn-sm" if links else "btn btn-primary btn-sm"
        links.append(f'<a href="{e(p["releaseUrl"])}" target="_blank" rel="noopener noreferrer" class="{gh_btn_cls}">GitHub Releases</a>')
        sha_asset = next((a for a in p["assets"] if a["name"].upper().startswith("SHA256")), None)
        sha_desktop_html = (
            f'<a class="dl-sha-link inline-link" href="{e(sha_asset["url"])}" target="_blank" rel="noopener noreferrer">SHA256</a>'
            if sha_asset
            else ""
        )
        if sha_asset:
            links.append(
                f'<a href="{e(sha_asset["url"])}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-sm dl-sha-btn-mobile">SHA256</a>'
            )

        filter_cat = "desktop-app" if p["category"] in APP_CATEGORIES else p["category"]
        rows.append(f"""
        <tr class="{e(p['themeClass'])}" data-cat="{e(filter_cat)}">
          <td>
            <div class="dl-product-cell">
              <img class="dl-product-icon" src="{e(p['iconImage'])}" alt="" width="34" height="34" loading="lazy">
              <div class="dl-product-name-wrap">
                <strong><a class="inline-link" href="{e(p['route'])}">{e(p['displayName'])}</a></strong>
                <span class="dl-item-meta">{e(p['categoryLabel'])}</span>
              </div>
              <div class="dl-mobile-meta">
                <code>v{e(p['version'])}</code>
                <span class="dl-mobile-date">{e(p['publishedAt'])}</span>
                {license_badge(p)}
              </div>
            </div>
          </td>
          <td class="dl-col-version"><code>v{e(p['version'])}</code><span class="dl-item-meta">{e(p['publishedAt'])}</span>{sha_desktop_html}</td>
          <td class="dl-col-compat" data-label="Compatibility">{e(p['compatibility'])}</td>
          <td class="dl-col-license">{license_badge(p)}</td>
          <td class="dl-col-links" data-label="Downloads">
            <div class="dl-links-cell">{"".join(links)}</div>
          </td>
        </tr>""")

    total_count = ctx.counts["total"]
    addon_count = ctx.counts["addons"]
    wow_app_count = ctx.counts["wow_apps"]
    dev_tool_count = ctx.counts["dev_tools"]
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
        <div class="filter-bar" role="group" aria-label="Filter downloads" data-filter-group="downloadsTableBody">
          <button type="button" class="filter-btn active" data-filter="all" aria-pressed="true">All {total_count}</button>
          <button type="button" class="filter-btn" data-filter="wow-addon" aria-pressed="false">WoW Addons ({addon_count})</button>
          <button type="button" class="filter-btn" data-filter="desktop-app" aria-pressed="false">Desktop Apps &amp; Keybinds ({wow_app_count})</button>
          <button type="button" class="filter-btn" data-filter="dev-tool" aria-pressed="false">Dev &amp; Editor Tools ({dev_tool_count})</button>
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
          <tbody id="downloadsTableBody">
            {"".join(rows)}
          </tbody>
        </table>
      </div>
    </section>"""

    return render_page(
        ctx,
        route="/downloads/",
        title="All Downloads | Nemreaper",
        description=f"Latest version and download link for all {total_count} public Nemreaper WoW addons, desktop apps, keybinds, and editor tools.",
        og_image=ctx.config["defaultOgImage"],
        active_nav="downloads",
        body_html=body,
        allow_discord=True,
    )


def build_faq_page(ctx: SiteContext) -> str:
    tokens = ctx.tokens
    raw_tokens = ctx.raw_tokens
    rendered_sections: list[str] = []
    for sec in ctx.faq_sections:
        sec_cls = "section section-alt" if sec.get("alt") else "section"
        id_attr = f' id="{e(sec["id"])}"' if sec.get("id") else ""
        eyebrow_html = render_template(sec["eyebrow"], tokens, raw_tokens=raw_tokens, escape_values=True)
        heading_html = render_template(sec["heading"], tokens, raw_tokens=raw_tokens, escape_values=True)
        items_html: list[str] = []
        for item in sec["items"]:
            open_attr = " open" if item.get("open") else ""
            q_text = e(render_template(item["question"], tokens, escape_values=False))
            a_html = render_template(item["answerHtml"], tokens, raw_tokens=raw_tokens, escape_values=True)
            items_html.append(
                f"""          <details class="faq-item"{open_attr}>
            <summary>{q_text}</summary>
            <div class="faq-answer">{a_html}</div>
          </details>"""
            )
        rendered_sections.append(
            f"""
    <section class="{sec_cls}"{id_attr}>
      <div class="container">
        <div class="section-head"><div><div class="eyebrow">{eyebrow_html}</div><h2>{heading_html}</h2></div></div>
        <div class="faq-list">
{chr(10).join(items_html)}
        </div>
      </div>
    </section>"""
        )

    body = f"""
    <section class="hero hero-compact">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a><span>/</span><span>FAQ</span></div>
        <div class="eyebrow">Frequently Asked Questions</div>
        <h1>Questions players &amp; developers ask</h1>
        <p class="hero-lead">Straight answers covering Retail Midnight and WoW Forever compatibility, safe installs, local desktop apps, editor tools, licensing, and support channels.</p>
      </div>
    </section>
    {"".join(rendered_sections)}"""

    return render_page(
        ctx,
        route="/faq/",
        title="FAQ | Nemreaper",
        description="Answers about Nemreaper's WoW addons, desktop apps, keybinds, VS Code and Orca tools, licensing, and support.",
        og_image=ctx.config["defaultOgImage"],
        active_nav="faq",
        body_html=body,
        allow_discord=True,
    )


def build_keybind_builder_page(ctx: SiteContext) -> str:
    versions = ctx.keybind_asset_versions
    bundle_ver = ctx.keybind_bundle_version
    data_ver = versions["data"]
    css_href = f'/assets/css/keybind-builder.css?v={versions["css"]}'
    codec_src = f'/assets/js/myslot-codec.js?v={versions["codec"]}'
    app_src = f'/assets/js/keybind-builder.js?v={versions["app"]}'

    body = f"""
    <section class="kb-hero">
      <div class="container">
        <div class="kb-hero-top">
          <div>
            <div class="breadcrumb"><a href="/">Home</a><span>/</span><a href="/wow/apps/">Desktop Apps &amp; Keybinds</a><span>/</span><span>Keybind Builder</span></div>
            <div class="eyebrow">Retail Midnight · 40 Specs · Zero Backend · Pure-JS Myslot v42</div>
            <h1>Interactive Keybind Builder</h1>
            <p class="kb-hero-lead">Adapt Nem WoW Keybinds to your mouse and hand reach, inspect bars or the 9-zone cross-spec matrix, and export a verified Myslot v42 import string locally in your browser.</p>
          </div>
          <div class="kb-hero-actions">
            <a href="/guides/keybinds-myslot-import/" class="btn btn-sm">Import Guide</a>
            <button type="button" id="kbResetAllBtn" class="btn btn-ghost btn-sm">Reset Defaults</button>
          </div>
        </div>

        <nav class="kb-stepper" role="tablist" aria-label="Keybind Builder steps">
          <button type="button" id="kbTabStep1" class="kb-step-tab active" role="tab" aria-selected="true" aria-controls="kbStep1" data-step="1">
            <span class="kb-step-num">1</span>
            <span class="kb-step-label">Spec &amp; Hardware</span>
          </button>
          <button type="button" id="kbTabStep2" class="kb-step-tab" role="tab" aria-selected="false" aria-controls="kbStep2" data-step="2">
            <span class="kb-step-num">2</span>
            <span class="kb-step-label">Bars &amp; Matrix</span>
          </button>
          <button type="button" id="kbTabStep3" class="kb-step-tab" role="tab" aria-selected="false" aria-controls="kbStep3" data-step="3">
            <span class="kb-step-num">3</span>
            <span class="kb-step-label">Export &amp; Checklist</span>
          </button>
        </nav>

        <div id="kbStateStrip" class="kb-state-strip" aria-live="polite">
          <div class="kb-state-items" id="kbStateSummary">Loading keybind data bundle...</div>
          <div class="kb-state-badges" id="kbStateBadges"></div>
        </div>
      </div>
    </section>

    <div id="kbApp" class="kb-app container" data-bundle-version="{e(bundle_ver)}" data-data-version="{e(data_ver)}">
      <div id="kbAlertBanner" class="kb-alert-banner" role="alert" hidden></div>

      <section id="kbStep1" class="kb-step-panel" role="tabpanel" aria-labelledby="kbTabStep1">
        <div class="kb-grid-2">
          <div class="kb-plate">
            <div class="kb-plate-head">
              <h2>1. Choose Class, Spec &amp; Mode</h2>
              <div class="kb-seg" role="group" aria-label="Content mode">
                <button type="button" id="kbModePvp" class="kb-seg-btn active" data-mode="pvp" aria-pressed="true">PvP Arena</button>
                <button type="button" id="kbModePve" class="kb-seg-btn" data-mode="pve" aria-pressed="false">PvE M+ / Raid</button>
              </div>
            </div>
            <div id="kbClassGrid" class="kb-class-grid" role="group" aria-label="Classes"></div>
            <div class="kb-spec-section">
              <div class="kb-sublabel">Specialization</div>
              <div id="kbSpecRow" class="kb-spec-row" role="group" aria-label="Specializations"></div>
            </div>
          </div>

          <div class="kb-plate">
            <div class="kb-plate-head">
              <h2>2. Mouse Hardware Preset</h2>
              <span class="kb-tag kb-tag-cyan">Applies to all 40 specs</span>
            </div>
            <div id="kbHardwareGrid" class="kb-option-grid" role="group" aria-label="Mouse hardware"></div>

            <div class="kb-plate-head kb-mt">
              <h2>3. Left-Hand Reach Preset</h2>
              <span class="kb-tag">Zero macro flips</span>
            </div>
            <div id="kbReachGrid" class="kb-reach-grid" role="group" aria-label="Left-hand reach"></div>

            <div class="kb-step-footer">
              <button type="button" id="kbToStep2Btn" class="btn btn-primary">Continue to Bars &amp; Matrix</button>
            </div>
          </div>
        </div>
      </section>

      <section id="kbStep2" class="kb-step-panel" role="tabpanel" aria-labelledby="kbTabStep2" hidden>
        <div class="kb-editor-toolbar">
          <div class="kb-toolbar-left">
            <div class="kb-seg" role="tablist" aria-label="Editor view">
              <button type="button" id="kbViewHudBtn" class="kb-seg-btn active" role="tab" aria-selected="true" data-view="hud">Action-Bar HUD Mirror</button>
              <button type="button" id="kbViewMatrixBtn" class="kb-seg-btn" role="tab" aria-selected="false" data-view="matrix">9-Zone 40-Spec Matrix</button>
            </div>
            <span class="kb-tag kb-tag-cyan" id="kbGlobalBadge">Applies to all 40 specs</span>
          </div>
          <div class="kb-toolbar-right">
            <button type="button" id="kbBackStep1Btn" class="btn btn-ghost btn-sm">Back to Setup</button>
            <button type="button" id="kbToStep3Btn" class="btn btn-primary btn-sm">Continue to Export</button>
          </div>
        </div>

        <div class="kb-toggles-bar" aria-label="Slot inclusion toggles">
          <label class="kb-toggle-item">
            <input type="checkbox" id="kbToggleSkyriding" checked>
            <span><strong>Include Skyriding</strong> (OFF clears slots 121-126 in game)</span>
          </label>
          <label class="kb-toggle-item">
            <input type="checkbox" id="kbToggleTrinket" checked>
            <span><strong>Include Trinket (Ctrl+T)</strong> (OFF clears slot 43 in game)</span>
          </label>
          <label class="kb-toggle-item" id="kbToggleZLeaveWrap">
            <input type="checkbox" id="kbToggleZLeave">
            <span id="kbToggleZLeaveText"><strong>Include zLeave (Shift+Y)</strong> (OFF by default; omits and clears slot 46 in game)</span>
          </label>
        </div>

        <div id="kbHudView" class="kb-hud-layout">
          <div class="kb-bars-col">
            <div class="kb-bar-card">
              <div class="kb-bar-head">
                <h3>Bar 3 · Shift Modifiers (Slots 61-72)</h3>
                <span class="kb-bar-sub">MULTIACTIONBAR1BUTTON1-12</span>
              </div>
              <div id="kbBar3Grid" class="kb-slot-grid"></div>
            </div>

            <div class="kb-bar-card">
              <div class="kb-bar-head">
                <h3>Bar 2 · Reach &amp; Mouse (Slots 49-60)</h3>
                <span class="kb-bar-sub">MULTIACTIONBAR2BUTTON1-12</span>
              </div>
              <div id="kbBar2Grid" class="kb-slot-grid"></div>
            </div>

            <div class="kb-bar-card">
              <div class="kb-bar-head">
                <h3>Bar 1 · Primary &amp; Paged Bars</h3>
                <div id="kbBar1PageTabs" class="kb-seg" role="group" aria-label="Bar 1 page switcher"></div>
              </div>
              <div id="kbBar1Grid" class="kb-slot-grid"></div>
            </div>

            <div class="kb-bar-card">
              <div class="kb-bar-head">
                <h3>Bars 4-5 &amp; Dynamic Non-Bar Binds</h3>
                <button type="button" id="kbSecondaryToggleBtn" class="btn btn-ghost btn-sm" aria-expanded="false" aria-controls="kbSecondaryBody">Show Bars 4-5 &amp; Non-Bar Binds</button>
              </div>
              <div id="kbSecondaryBody" class="kb-secondary-body" hidden>
                <div class="kb-sublabel">Bar 4 · Thumb Grid / F4-F12 (Slots 25-36)</div>
                <div id="kbBar4Grid" class="kb-slot-grid"></div>
                <div class="kb-sublabel kb-mt-sm">Bar 5 · Utility / Consumables / Overflow (Slots 37-48)</div>
                <div id="kbBar5Grid" class="kb-slot-grid"></div>
                <div class="kb-sublabel kb-mt-sm" id="kbNonBarHeading">Non-Bar Binds</div>
                <div id="kbNonBarGrid" class="kb-nonbar-grid"></div>
              </div>
            </div>
          </div>

          <aside id="kbInspector" class="kb-inspector" aria-label="Slot and bind inspector">
            <div class="kb-inspector-head">
              <div>
                <div class="kb-sublabel">Slot Inspector</div>
                <h3 id="kbInspTitle">Select a slot or bind</h3>
              </div>
              <span id="kbInspKeyBadge" class="kb-key-pill">—</span>
            </div>
            <div id="kbInspMeta" class="kb-insp-meta"></div>
            <div id="kbInspMacroWrap" class="kb-insp-macro-wrap" hidden>
              <div class="kb-sublabel">Macro Body</div>
              <pre id="kbInspMacroBody" class="kb-macro-pre"></pre>
            </div>

            <div class="kb-insp-controls">
              <button type="button" id="kbCaptureBtn" class="btn btn-primary btn-sm" aria-pressed="false">Capture Key / Mouse</button>
              <button type="button" id="kbOmitBindBtn" class="btn btn-sm">Omit Bind (Keep Existing Key)</button>
              <button type="button" id="kbSwapBtn" class="btn btn-sm" aria-pressed="false">Swap Two Spells</button>
              <button type="button" id="kbResetSlotBtn" class="btn btn-ghost btn-sm">Reset Key</button>
            </div>
            <p class="kb-hint" id="kbOmitHint">Omitting a bind removes it from the Myslot export so your existing WoW key stays bound until you unbind it manually in WoW Options -&gt; Keybindings.</p>

            <div class="kb-chips-block">
              <div class="kb-sublabel">Quick-Key Chips (Browser-Reserved &amp; Common)</div>
              <div id="kbQuickChips" class="kb-chip-row"></div>
            </div>

            <div id="kbInspSafety" class="kb-insp-safety" aria-live="polite"></div>

            <div class="kb-meter-block">
              <div class="kb-meter-head">
                <span>Reachability &amp; Active Binds</span>
                <span id="kbMeterLabel" class="mono">—</span>
              </div>
              <div class="kb-meter-track">
                <div id="kbMeterFill" class="kb-meter-fill kb-w-100"></div>
              </div>
            </div>
          </aside>
        </div>

        <div id="kbMatrixView" class="kb-matrix-view" hidden>
          <div class="kb-matrix-controls">
            <div class="kb-matrix-control-group">
              <label for="kbCompareSelect" class="kb-sublabel">Compare Against (All 40 Specs)</label>
              <select id="kbCompareSelect" class="kb-select"></select>
            </div>
            <label class="kb-toggle-item">
              <input type="checkbox" id="kbOnlyDiffsToggle">
              <span>PvP / PvE Diffs Only</span>
            </label>
            <div class="kb-matrix-batch" role="group" aria-label="Batch hardware remap">
              <button type="button" class="btn btn-sm" data-batch-hw="mmo_f">MMO F1-F12</button>
              <button type="button" class="btn btn-sm" data-batch-hw="mmo_num">MMO Numpad</button>
              <button type="button" class="btn btn-sm" data-batch-hw="side2">2-Side-Btn</button>
              <button type="button" class="btn btn-sm" data-batch-hw="std2">Standard 2-Btn</button>
            </div>
          </div>
          <div class="kb-matrix-scroll">
            <table class="kb-matrix-table">
              <thead>
                <tr>
                  <th scope="col">Zone / Role</th>
                  <th scope="col">Key</th>
                  <th scope="col" id="kbMatrixActiveCol">Active Spec</th>
                  <th scope="col" id="kbMatrixCompareCol">Comparison Spec</th>
                </tr>
              </thead>
              <tbody id="kbMatrixBody"></tbody>
            </table>
          </div>
        </div>
      </section>

      <section id="kbStep3" class="kb-step-panel" role="tabpanel" aria-labelledby="kbTabStep3" hidden>
        <div id="kbStep3Mount" class="kb-export-layout"></div>
      </section>
    </div>

    <div id="kbModalBackdrop" class="kb-modal-backdrop" hidden>
      <div id="kbModalDialog" class="kb-modal" role="dialog" aria-modal="true" aria-labelledby="kbModalTitle">
        <div class="kb-modal-head">
          <h2 id="kbModalTitle">Dialog</h2>
          <button type="button" id="kbModalCloseBtn" class="btn btn-ghost btn-sm">Close</button>
        </div>
        <div id="kbModalBody" class="kb-modal-body"></div>
      </div>
    </div>

    <div id="kbToast" class="kb-toast" role="status" aria-live="polite" hidden></div>"""

    return render_page(
        ctx,
        route="/keybinds/",
        title="Interactive Keybind Builder | Nemreaper",
        description="Customize Nem WoW Keybinds across all 40 Retail specs, 4 mouse hardware presets, and 3 reach presets, then export a verified Myslot v42 string locally.",
        og_image="/assets/og/og-keybinds.jpg",
        active_nav="keybinds",
        body_html=body,
        theme_class="theme-keybinds",
        allow_discord=True,
        extra_css=(css_href,),
        extra_js=(codec_src, app_src),
    )


def build_404_page(ctx: SiteContext) -> str:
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
        ctx,
        route="/404.html",
        title="404 Not Found | Nemreaper",
        description="The requested page could not be found on Nemreaper.",
        og_image=ctx.config["defaultOgImage"],
        active_nav="",
        body_html=body,
        allow_discord=True,
        noindex=True,
    )


def render_all_pages(ctx: SiteContext) -> list[tuple[str, str]]:
    """Render every indexable site page in deterministic route order."""
    addon_count = ctx.counts["addons"]
    desktop_app_count = ctx.counts["desktop_apps"]
    keybind_count = ctx.counts["keybinds"]
    dev_tool_count = ctx.counts["dev_tools"]

    pages: list[tuple[str, str]] = [
        ("/", build_homepage(ctx)),
        (
            "/wow/addons/",
            build_category_hub(
                ctx,
                category="wow-addon",
                route="/wow/addons/",
                active_nav="addons",
                eyebrow=f"{addon_count} WoW Addons · Retail Midnight & WoW Forever",
                heading="WoW Addons",
                lead="Role-focused alert addons for Tanks, Healers, DPS, and Pet classes plus one-click PvE and PvP UI swapping. One download covers Retail Midnight and WoW Forever across all 11 WoW locales.",
                title="WoW Addons | Nemreaper",
                description=f"{addon_count} World of Warcraft addons for Retail Midnight and WoW Forever across all 11 WoW locales.",
                extra_callout='<div class="callout callout-warn"><strong>Before you install:</strong> Use the <strong>CurseForge app</strong> or download the packaged release ZIP from <strong>GitHub Releases</strong>. Never use GitHub\'s green <code>Code -&gt; Download ZIP</code> button.</div>',
                allow_discord=True,
            ),
        ),
        (
            "/wow/apps/",
            build_category_hub(
                ctx,
                category=APP_CATEGORIES,
                route="/wow/apps/",
                active_nav="apps",
                eyebrow=f"{desktop_app_count} Desktop Apps & {keybind_count} Keybind Sets",
                heading="Desktop Apps & Keybinds",
                lead="Local desktop tools for WoW arena combat-log review, Battleground Blitz shotcalling, and SimulationCraft upgrade ranking (Windows and macOS) plus Path of Exile 2 leveling (Windows) and Diablo IV Season 16 leveling and endgame (Windows), alongside unified Retail Midnight (40 specs) and WoW Forever 1.60.1 (28 PvE specs) keybind sets.",
                title="Desktop Apps & Keybinds | Nemreaper",
                description=f"{desktop_app_count} local desktop apps for World of Warcraft, Path of Exile 2, and Diablo IV plus unified Retail and WoW Forever keybind sets.",
                extra_callout='<div class="callout"><strong>First-launch tip:</strong> Desktop apps are unsigned community builds with <code>SHA256SUMS.txt</code>. They check GitHub for updates. Sim Coach, PoE2 Companion, and Diablo 4 Companion also fetch game, filter, or Maxroll build data on demand. See the <a class="inline-link" href="/guides/desktop-apps-first-launch/">SmartScreen &amp; Gatekeeper Guide</a>.</div>',
                allow_discord=True,
                discord_cta_label="Discord",
            ),
        ),
        (
            "/tools/",
            build_category_hub(
                ctx,
                category="dev-tool",
                route="/tools/",
                active_nav="tools",
                eyebrow=f"{dev_tool_count} Dev & Editor Tools · VS Code, Orca & Gemini",
                heading="Dev & Editor Tools",
                lead="High-contrast Nem Obsidian dark and light themes for VS Code and Orca, 38 dual-mode SVG file icons, a Windows text-to-speech plugin for Orca agent replies, and a standalone Windows voice sidekick for Google Gemini.",
                title="Dev & Editor Tools | Nemreaper",
                description="High-contrast Nem Obsidian themes for VS Code and Orca plus Windows Neural voice tools for Orca and Google Gemini.",
                extra_callout='<div class="callout"><strong>Support channel:</strong> All bug reports and feature requests for VS Code, Orca, and Gemini Voice tools are handled directly through GitHub Issues.</div>',
                allow_discord=False,
            ),
        ),
    ]

    for prod in ctx.products:
        pages.append((prod["route"], build_product_page(ctx, prod)))

    pages.append(("/keybinds/", build_keybind_builder_page(ctx)))
    pages.append(("/guides/", build_guides_index(ctx)))
    for guide in ctx.guides:
        pages.append((guide["route"], build_guide_page(ctx, guide)))

    pages.append(("/downloads/", build_downloads_page(ctx)))
    pages.append(("/faq/", build_faq_page(ctx)))
    return pages
