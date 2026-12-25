# Tuyi Landing (Astro)

Single-page static marketing site built with Astro (`site: https://erict16.github.io`, `base: /tuyi`), with in-page Chinese / English toggle and zero URL suffix.

- `src/pages/index.astro`: single-page layout
- `src/data/content.ts`: Chinese and English copy dictionary
- `src/styles/site.css`: dark blueprint styles
- `src/scripts/site.js`: live scanning floor-plan SVG, single-page language switch, copy buttons, typing terminal, and GitHub release/star hydration
- `public/`: static assets (`shots/`, `robots.txt`, `sitemap.xml`, `llms.txt`, `.nojekyll`)

```sh
npm ci
npm run dev      # local preview
npm run build    # outputs static site to dist/
```
