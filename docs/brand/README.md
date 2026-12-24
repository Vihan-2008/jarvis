# The JARVIS logo

A ball made of layers of light, floating over the ring that projects it. That is what a hologram is, whichever one is chosen in the window: the hologram can be changed, the logo stays the same.

| For | File |
|---|---|
| Windows programs, shortcuts, the tray | `jarvis.ico` (every size inside) |
| Mac apps | `icon-mac.svg`, `icon-mac-1024.png` (with the margin a Mac icon has) |
| Phones (iPhone, Android, home screen) | `icon-phone.svg`, `icon-phone-1024.png`, `-512`, `-192`, `-180` (a full square: the phone cuts its own shape) |
| Anywhere else on a tile | `icon.svg`, `icon-1024.png`; `icon-small.svg` for 24 pixels and less |
| Next to the name, with no tile | `mark-on-dark.svg`, `mark-on-light.svg` |

Colours: space `#060608` to `#0e1016`, the light white to `#7fb2ff` and `#2a6bff`. The mark alone goes from white to `#7fb2ff` on a dark page and from `#161617` to `#1f5fcf` on a pale one; where only one colour is possible, any one colour will do.

Leave space around it equal to half its width. Below 32 pixels use `icon-small.svg` or `jarvis.ico`: they hold a simpler drawing with three layers.

The scene is `scripts/logo_scene.html`. After a change: `python scripts/logo_pictures.py`, then `python scripts/brand.py`.
