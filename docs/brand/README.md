# The JARVIS logo

The J of JARVIS's lettering, standing on the rings of light its hologram stands on. The hologram in the window can be changed; the logo stays the same.

| For | File |
|---|---|
| Windows programs, shortcuts, the tray | `jarvis.ico` (every size inside) |
| Mac apps | `icon-mac.svg`, `icon-mac-1024.png` (with the margin a Mac icon has) |
| Phones (iPhone, Android, home screen) | `icon-phone.svg`, `icon-phone-1024.png`, `-512`, `-192`, `-180` (a full square: the phone cuts its own shape) |
| Anywhere else on a tile | `icon.svg`, `icon-1024.png`; `icon-small.svg` for 24 pixels and less |
| Next to the name, with no tile | `mark-on-dark.svg`, `mark-on-light.svg` |

Colours: the room `#28345c` to `#0c1022`, the light `#8fb0ff`, the J white to `#a4c0ff`. Alone on a pale page it goes from `#121a33` to `#2f4fd6`.

Leave space around it equal to half its width. Below 32 pixels use `icon-small.svg` or `jarvis.ico`: they hold a simpler drawing with one ring.

The scene is `scripts/logo_scene.html`. After a change: `python scripts/logo_pictures.py`, then `python scripts/brand.py`.
