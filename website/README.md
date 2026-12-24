# JARVIS website

The public website, live at https://vihan-2008.github.io/jarvis/: static pages with one stylesheet, a few small scripts and
the pictures in `assets/`. There is no build step but the download sizes. No script, style, font or picture comes from another
host, and the pages have no inline styles or running scripts (the JSON-LD blocks are only read by search engines), so the
Content-Security-Policy in `vercel.json` can allow only the site's own files. `.github/workflows/pages.yml` puts the folder
live when it changes on main.

## Visitors and feedback

`settings.json` holds two public names, and both features stay off while they are empty:

- `visits`: the code of a [GoatCounter](https://www.goatcounter.com) site (`code` in `code.goatcounter.com`, where the
  numbers are). `assets/visits.js` counts page views and presses on the download buttons, without cookies.
- `feedback`: the access key of [Web3Forms](https://web3forms.com), which sends the form of `feedback.html` as an e-mail. The
  key is made to be public. The app's own form (`/feedback`) reads it from here too, so a new key needs no new version of
  the app. Without a key, or when sending fails, the form keeps the message and offers GitHub.

`assets/feedback.js` and `assets/feedback.css` are copies: change them in `jcc/static/` and run `scripts/site_release.py`.

## Search

- A new page goes into `sitemap.xml`, with a title, a description and one `h1` of its own (`tests/test_site_pages.py` checks).
  Search engines read `robots.txt` only at the top of a host, so this site cannot have one.
- `scripts/site_index.py` gives the pages to IndexNow (Bing and others) each time the site goes live. The file named after the
  key proves that the site is ours; the key is not a secret. Google needs the sitemap added once in Search Console.
- `googled08b8f77ee16fdbf.html` tells Google that the site is ours. It must stay, unchanged, or Google forgets it.
- A link can say where it was posted: `https://vihan-2008.github.io/jarvis/?ref=reddit` is counted as coming from there.

## For every release

1. Add the release at the top of `releases.json`: version, date and what is new, in plain words.
2. Run `python scripts/site_release.py`. It writes the version and what is new into the pages, and copies the hologram
   and the feedback form again from the app (`jcc/static`). `--check` only says whether that is still to do.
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
