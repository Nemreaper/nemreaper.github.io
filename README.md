# Nemreaper Public Website

Static website for Nemreaper's public World of Warcraft addons, desktop apps, keybind sets, and VS Code and Orca tools, built for GitHub Pages (`https://nemreaper.github.io`).

## Structure

- `config.json` - Central site configuration (single `baseUrl` setting used for canonical links, `sitemap.xml`, `robots.txt`, and Open Graph metadata)
- `data/catalog_spec.json` - Public product catalog specification (copy, features, slash commands, and non-API metadata)
- `data/products.json` - Generated product release data (built fail-closed from live public GitHub releases)
- `data/guides.json` - Setup guide catalog and structured step content
- `data/faq.json` - Structured FAQ sections and answers
- `scripts/catalog_schema.py` - Shared fail-closed schema validator for `generate_data.py` and `build.py`
- `scripts/generate_data.py` - Reproducible fail-closed data generator using the GitHub CLI (`gh`)
- `scripts/build.py` - Zero-dependency Python static site builder
- `tests/` - Unit tests for schema validation and dynamic catalog rendering
- `assets/` - Compressed WebP covers/icons, 1200x630 JPEG Open Graph cards, self-hosted SIL OFL 1.1 fonts, CSS, and minimal progressive-enhancement JS
- `dist/` - Plain static output directory ready for GitHub Pages (gitignored; includes `.nojekyll`, `404.html`, `robots.txt`, and `sitemap.xml`)
- `.github/workflows/deploy-pages.yml` - GitHub Actions workflow that builds and deploys to GitHub Pages

## Local Build & Preview

```sh
python scripts/generate_data.py
python scripts/build.py
python -m http.server 8080 --directory dist
```

Then open `http://localhost:8080/` in a browser.

## Linting & Tests

```sh
ruff check .
pytest tests/
```

## Post-Release Update Workflow

GitHub Actions only runs `python scripts/build.py` from the committed `data/products.json`. After cutting a new public release on any catalog repository:

1. Ensure `gh` is signed in and regenerate `data/products.json`:
   ```sh
   python scripts/generate_data.py
   ```
   This automatically refreshes versions, tags, release dates, release asset filenames/sizes, root `LICENSE` detection, WoW `.toc` Retail/Forever interface ranges, bundled addon versions, and Orca/VS Code engine requirements.
2. Check `data/catalog_spec.json` if the release changed any curated details not stored in GitHub release metadata:
   - `NemUISwap`: `details.talentLoadoutCount` and feature bullets
   - `Nem-WoW-Keybinds` / `Nem-WoW-Forever-Keybinds`: `details.wowPatch`, `details.profileCount`, `details.specCount`, and `compatibilityStatic`
   - `Nem-PvP-Coach`, `Nem-Blitz-Caller`, `Nem-Sim-Coach`, `Nem-PoE2-Companion`, `Nem-Diablo4-Companion`: map/rule/spec counts or new app screenshots
   - Any addon: newly added or renamed slash commands in `slashCommands`
   - Any product: optional `video` field if a walkthrough video is added
3. Rebuild and inspect locally:
   ```sh
   python scripts/build.py
   ```
4. Commit the updated `data/products.json` (and `data/catalog_spec.json` if edited) and push to `main`.

## Fonts & Licenses

Self-hosted locally with zero external font requests:
- Barlow Condensed (SIL OFL 1.1)
- Chakra Petch (SIL OFL 1.1)
- JetBrains Mono (SIL OFL 1.1)
