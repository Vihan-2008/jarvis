# The JARVIS logo

A J that holds a light. The hologram in the window can be changed; the logo stays the same.

| For | File |
|---|---|
| Windows programs, shortcuts, the tray | `jarvis.ico` (every size inside) |
| Mac apps | `icon-mac.svg`, `icon-mac-1024.png` (with the margin a Mac icon has) |
| Phones (iPhone, Android, home screen) | `icon-phone.svg`, `icon-phone-1024.png`, `-512`, `-192`, `-180` (a full square: the phone cuts its own shape) |
| Anywhere else on a tile | `icon.svg`, `icon-1024.png`; `icon-small.svg` for 24 pixels and less |
| Next to the name, with no tile | `mark-on-dark.svg`, `mark-on-light.svg` |

Colours: ink `#14161e` (lighter at the top, `#222632`), paper `#f6f3ec`, light `#ffa056`, and `#e06c24` for the light on a pale page.

Leave space around it equal to the light's own width. Do not add a glow, an outline or a gradient to the mark.

All of these are drawn by `jcc/icon.py`. Change it there, then run `python scripts/brand.py`.
