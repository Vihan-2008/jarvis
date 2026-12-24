# 3D in the browser

## First
- Say what the 3D shows that a picture could not: something to turn, look inside, configure or play. If nothing, use a picture or a short film.
- Read the installed `three` version in package.json and write for that version. APIs moved between releases; imports are `three` and `three/addons/...`. In a React project use react-three-fiber and drei; do not mix in a second renderer.
- The page works before, during and without the scene: real text in HTML, a still image as the poster, and that still kept if WebGL is missing or fails.

## A scene that looks right
- Real-world scale (1 unit = 1 metre), camera `fov` 30 to 45 for objects, 60 to 75 for first person. `near` as large and `far` as small as fit, or surfaces flicker.
- Light with an environment map (`RoomEnvironment` through `PMREMGenerator`, or an HDR) plus one key light with a shadow. Metal looks black without an environment.
- `outputColorSpace` sRGB (the default), `ACESFilmicToneMapping` or `AgXToneMapping`, exposure set by eye. Colour textures are marked `SRGBColorSpace`; normal, roughness and metalness maps are not.
- Ground the object: a soft contact shadow does more than any effect. Bevel edges slightly, since no real edge is perfectly sharp.
- Post effects last and lightly. Bloom only on what glows.

## Fit the phone, do not shrink the desktop
- On a tall screen compose again: move the camera back or choose another angle so the object fills the width, put words above or below and not over it, and hide what does not fit. Work from the object's bounding box and the aspect ratio, not from fixed numbers.
- `renderer.setPixelRatio(Math.min(devicePixelRatio, 2))`, 1.5 on phones. Watch the container with a `ResizeObserver`.
- Orbit controls must not trap the page's scrolling: allow vertical panning (`touch-action: pan-y`) or ask for a tap first.

## Speed
- Aim for 60 frames a second on a middling phone: under about 100 draw calls, 200 to 500 thousand triangles, few lights with shadows. Read `renderer.info`.
- Repeat with `InstancedMesh`; merge still geometry; share materials. Models as glTF with meshopt or Draco, textures as KTX2 or WebP, no larger than they appear.
- Create nothing inside the frame loop: reuse vectors. Move by elapsed time, not per frame.
- Draw only when something changed, if the scene is mostly still. Stop when off screen or the tab is hidden.
- `dispose()` geometries, materials, textures and render targets when the view closes, and remove listeners.
- Load the 3D code only when its part of the page comes near.

## For everyone
With reduced motion: no camera flights or idle spinning; still allow turning by hand. Give the canvas a label and offer buttons for what dragging does.

## Before it is done
Look at real screenshots at 390x844 and 1440x900. Check the first frame is not black, the object is not cut off, the console is clean, and leaving and coming back does not use more memory each time.
