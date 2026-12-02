# Dashboard theme: haunted grimoire

The dashboard theme lives in `src/grimoire/dashboard/static/app.css` (CSS variables in `:root`) plus two decorative text changes in `index.html` (brand subtitle and footer). No assets, fonts or scripts were added, and the Content-Security-Policy (`default-src 'self'`) is unchanged.

- Palette: midnight purple background, violet accent, pale text, amber for warnings. Severity colors keep their hues.
- Fog and vignette: `body::before` and `body::after` gradients.
- Glow: `box-shadow` on panels, cards, the selected sample and primary buttons.
- Flicker: the healthy status dot and the running pipeline step. All animation is disabled under `prefers-reduced-motion: reduce`.
- Headings use `Georgia, "Palatino Linotype", "Book Antiqua", Palatino, serif`. Body text keeps the existing stacks.
- Result states: SUCCESS (ALIVE) has a green glow, FAILURE (STILL_DEAD) a cold red glow with a faint blue halo, PARTIAL an amber glow.

Screenshots (headless Chrome, 1280 px wide) are in `docs/screenshots/spooky/`. `dead-state-preview.png` was produced by switching the banner class in the DOM, because no bundled sample ends in a failure.
