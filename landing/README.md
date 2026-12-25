Static marketing page, no build step. Blueprint-dark design in the app's blue; hand-written CSS and JS in `assets/`.

Live: https://erict16.github.io/tuyi/ (GitHub Pages from this folder, workflow `.github/workflows/pages.yml`).
English: `en.html`, made from `index.html` by string swaps (same markup and script). `robots.txt` / `sitemap.xml` / `llms.txt` ship with it.

- `assets/site.js`: the live floor plan in the hero (labels change language as a scan line crosses it; the language buttons pick one), scroll reveal, copy button, the typed terminal, OS-aware download links (refreshed from the GitHub releases API when it answers).
- `shots/app-*.webp`: real v0.1.15 screens captured from the app with `tests/fixtures/floor_plan.dxf` and `dims_tables.dxf`.
- `shots/og.png`: 1200x630 share card (also the README hero and the GitHub social preview).

Vercel: either set Root Directory to `landing`, or deploy the repo root; the root `vercel.json` rewrites `/`, `/en`, `/shots/*`, `/assets/*` and the SEO files into `landing/`.
