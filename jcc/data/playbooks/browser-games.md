# Games in the browser

## Before code
Write three lines: what the player does every second, what makes it harder, what ends a round. Build that with grey shapes first. Art, sound and menus come after it is fun for a minute.

## Choose
- A few moving things: canvas and no library. Card, word and puzzle games: ordinary HTML and CSS.
- Sprites, tile maps, physics, scenes: Phaser. Read the installed version, because versions 3 and 4 differ.
- Very many sprites with your own logic: PixiJS. 3D: three.js with Rapier for physics.

## The loop
- Update in fixed steps (1/60 s) with an accumulator, draw every frame, and cap a long frame at about 0.1 s so that a hidden tab does not make things fly through walls. Nothing depends on frame rate.
- Keep the rules (positions, score, spawning) apart from drawing, so that they can be tested without a screen.
- Reuse bullets, particles and enemies from a pool. No new objects every frame.
- Fast things: check the path travelled, not only the end point. Hit areas for the player slightly smaller than the picture, for pickups slightly larger.

## Feel
- React in the same frame as the press. Remember a jump pressed up to 0.1 s early, and allow one up to 0.1 s after leaving a ledge. Holding longer jumps higher; falling is faster than rising.
- A hit gives a sound, a flash and a pause of 40 to 80 ms. No shake in a quiet game.
- Make it harder in waves with rests, not in a straight line. The first loss should come after the player understands why.
- Restart is one press and under a second.

## Every player
- Keyboard with both arrows and WASD, and touch; a gamepad only if asked for. Use `event.code`, stop the page scrolling on game keys, and clear held keys when the window loses focus.
- On phones: thumbs cover the lower corners, so keep important things out of there. Use pointer events and `touch-action: none` on the game only. Stay inside the safe areas.
- Scale the drawing to the window and keep the shape. Pixel art: whole-number scaling and `image-rendering: pixelated`.
- Pause when the tab is hidden. Sound starts only after the first press, with a mute that is remembered.
- Never show something by colour alone. Text is readable at phone size.
- Keep the best score in `localStorage`, inside a `try`, with a version number.

## Before it is done
Play it start to finish at least three times: win, lose, and stand still. Then with touch at phone size, with a hidden tab in the middle, and with ten minutes of play while watching memory. Check the first screen says how to play in one line.
