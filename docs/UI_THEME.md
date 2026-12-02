# Dashboard theme: haunted grimoire

The dashboard theme lives in `src/grimoire/dashboard/static/app.css` (CSS variables in `:root`) plus two decorative text changes in `index.html` (brand subtitle and footer). No assets, fonts or scripts were added, and the Content-Security-Policy (`default-src 'self'`) is unchanged.

- Palette: midnight purple background, violet accent, pale text, amber for warnings. Severity colors keep their hues.
- Fog and vignette: `body::before` and `body::after` gradients.
- Glow: `box-shadow` on panels, cards, the selected sample and primary buttons.
- Flicker: the healthy status dot and the running pipeline step. All animation is disabled under `prefers-reduced-motion: reduce`.
- Headings use `Georgia, "Palatino Linotype", "Book Antiqua", Palatino, serif`. Body text keeps the existing stacks.
- Result states: SUCCESS (ALIVE) has a green glow, FAILURE (STILL_DEAD) a cold red glow with a faint blue halo, PARTIAL an amber glow.

Screenshots (headless Chrome, 1280 px wide) are in `docs/screenshots/spooky/`. `dead-state-preview.png` was produced by switching the banner class in the DOM, because no bundled sample ends in a failure.

## Halloween resurrection (header scene)

A decorative scene under the top bar tells the resurrection story. It is original inline SVG (no `xmlns`, no external assets, no `data:` URIs, no inline `style`), so the Content-Security-Policy is unchanged. All decorations are `aria-hidden`, use `pointer-events: none`, and sit in the normal page flow (the scene under the header and the graveyard strip above the footer), so they never cover content.

`app.js` sets `data-state` on `<body>` through `updateScene()`. The mapping lives in `lib.js` (`sceneState`, `sceneName`) and is covered by `tests/frontend/lib.test.js`. Everything else is CSS keyed on `body[data-state]`.

| State | When | Scene |
| --- | --- | --- |
| `dead` | no run yet | Cracked tombstone with "R.I.P." and the project name, cold blue light, unlit candles and pumpkin, ghost hidden in the book |
| `reviving` | a run is in progress | Ghost fades in and rises out of the open grimoire, violet halo, candles lit, flames flicker on the running progress steps |
| `alive` | SUCCESS or ALIVE | Ghost in green-white glow above the book, tombstone faded |
| `partial` | PARTIAL | Half-transparent ghost, amber candlelight |
| `failed` | FAILURE, STILL_DEAD or TIMED_OUT | Cracked red ghost with a frown. The outcome text below stays plain |

Other changes: pumpkin orange `#ff7a18` as the secondary accent (primary buttons with a flickering jack-o'-lantern glow, section marks, panel top edge), candle yellow `#ffd96a`, ghost white `#f4f1ff`, cobwebs in the page corners, three bats drifting slowly, a graveyard silhouette above the footer. Headings keep the serif stack.

`prefers-reduced-motion: reduce` disables every animation and transition. Each state still has a distinct static pose (ghost position, opacity, colour), so the story reads without motion.

Contrast (WCAG ratios): R.I.P. on tombstone 9.45, project name on tombstone 8.42, primary button text on orange 7.54 to 9.34, state captions 9.97 to 15.26, orange section mark on panel 7.42. Existing text colours are unchanged.

### Screenshots (`docs/screenshots/halloween/`, headless Chrome)
- `alive.png` and `partial.png` come from real runs of `sample-legacy-1` (SUCCESS) and `sample-legacy-3` (PARTIAL).
- `dead.png` is the real initial state.
- `reviving-forced.png` and `failed-forced.png` were produced by forcing `data-state` in the DOM, because a real run finishes in well under a second and no bundled sample fails. The `reviving` state itself was observed during a real run (the attribute switched), but not captured in a still.
- `dead-360px.png` is real. `alive-forced-360px.png` and `alive-forced-1920px.png` force the alive state on a fresh page to show the layout at 360 px and 1920 px.

## Resurrect overlay and Creepster font

**Overlay.** Clicking Resurrect adds the class `is-on` to `#ritual-overlay` (a full-screen inline SVG: the ghost rises out of the open grimoire, candle flames flare, sparks drift up, the text "The ritual begins..."). It is `aria-hidden="true"`, `pointer-events: none`, contains no focusable element and has no focus trap. Timing is decided by `ritualVisible()` in `lib.js` (tested in `tests/frontend/lib.test.js`): at least 2.5 s, then it waits for the first run event, never beyond 4 s. A run that ends sooner does not cut the 2.5 s short. With `prefers-reduced-motion: reduce` the overlay shows the static ghost and text for 1 s with no motion. All keyframes live in `app.css` under `prefers-reduced-motion: no-preference`. The CSP is unchanged.

**Font.** `static/fonts/creepster.woff2` (Creepster, SIL OFL 1.1, license text in `static/fonts/OFL.txt`) is used for the brand name, `h2` section headings and the result banner label only. It is registered with a relative `@font-face` url and `font-display: swap`, with a Georgia/serif fallback. The CSP is `default-src 'self'`, which already allows same-origin fonts, so no CSP change was needed. The file is the upstream Google Fonts `Creepster-Regular.ttf` converted to WOFF2 with fontTools, with no glyph changes. Upstream TTF SHA-256 `402aeb73...6d9f44`; the WOFF2 is 29,768 bytes, SHA-256 `46033d66...81506a`.

**Screenshots** (`docs/screenshots/animation/`, headless Chrome, real run of `sample-legacy-1`; frames are timed screenshots after the click, so motion is shown only as stills): `full-t0s.png` (0.05 s, overlay still fading in), `full-t1s.png`, `full-t2s.png`, `full-final.png` (after the overlay), `reduced-t0.5s.png` (reduced motion), `mobile-t1s.png` (360 px), `font-results-360.png` (360 px heading and banner).
