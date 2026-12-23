# JARVIS website

The public website, live at https://vihan-2008.github.io/jarvis/: four static pages (`index.html`, `features.html`,
`download.html`, `404.html`), with one stylesheet, one script and the pictures in `assets/`. There is no build step but
the download sizes, and nothing is loaded from other hosts. The pages have no inline scripts or styles, so the Content-Security-Policy in
`vercel.json` can allow only the site's own files. `.github/workflows/pages.yml` puts the folder live when it changes on main.

## For every release

1. Add the release at the top of `releases.json`: version, date and what is new, in plain words.
2. Run `python scripts/site_release.py`. It writes the version and what is new into the pages, and copies the hologram
   again from the app (`jcc/static/nova-core.js` and `nova-figure.js`). `--check` only says whether that is still to do.
3. If a feature came, went or changed, change its words in `features.html` (and `index.html` if it is told there).
4. If the app looks different, take the four `assets/app-*.webp` pictures again, with made-up content only.

The download buttons always point to the latest release on GitHub, so they need no change. The size under each is written in
when the site is put live (`scripts/site_sizes.py`, run by `pages.yml`, also after every release); the source names none.

## Good to know

- To preview it, run `python -m http.server` in this folder and open http://localhost:8000. `404.html` uses addresses
  that start with `/jarvis/`, because GitHub shows it at any depth, so it looks unstyled in that preview.
- The colours, type and radii are the app's own (`jcc/static/nova.css`). `data-holo` on a part of a page gives it the
  light of one of the app's states: listening, thinking, speaking, code or projects.
- Without JavaScript or WebGL a still picture (`assets/holo/singularity.webp`) stands in for the hologram. With reduced motion
  the hologram stands still.
