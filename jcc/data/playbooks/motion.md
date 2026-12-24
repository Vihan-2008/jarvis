# Motion on the web

Say in one line what each movement tells the person: where something came from, that a press was heard, what changed. A movement that tells nothing is left out.

## Choose the simplest tool that does it
1. CSS transitions for hover, press, open and close. `@starting-style` and `transition-behavior: allow-discrete` let a dialog or popover animate in and out without script.
2. CSS keyframes for loops and simple entrances. `animation-timeline: view()` or `scroll()` for scroll-linked effects, inside `@supports`, with the finished state as the fallback.
3. The Web Animations API when script must start, reverse or wait for one.
4. A library (GSAP, or Motion in a React project) for sequences with several overlapping parts, dragging with throw, or text split into letters. Use the one the project has. Do not add a second.

A small movement stays small in code too: for one list or one button, a transition or keyframe and a few lines of script.

## Numbers
- Press feedback starts within 100 ms. Small controls 120 to 200 ms, panels and dialogs 200 to 320 ms, a full-page change up to 450 ms. Leaving takes about two thirds of arriving.
- Arriving: ease out, such as `cubic-bezier(.2,.8,.2,1)`. Leaving: ease in. Moving between two places on screen: ease in and out. Linear only for spinners and things tied to scroll.
- Things move 4 to 24 px, not across the screen. Scale from 0.96, never from 0.
- Several items: 30 to 60 ms apart, and the whole group done within half a second.

## Keep it smooth
- Animate `transform` and `opacity`. Animating width, height, top, margin, large blurs or shadows makes phones stutter. For height use `grid-template-rows: 0fr` to `1fr`, or measure once and use transform.
- Read positions first, then write. Never read layout inside a loop that also writes.
- `will-change` only just before a movement, and taken off after.
- Stop loops when the tab is hidden or the element is off screen.
- An interrupted movement starts from where the thing is now. Test by opening and closing quickly five times.

## With GSAP
Put everything for one component in `gsap.context()` (or `useGSAP` in React) and revert it when the component goes. Use a timeline with position parameters, not chained delays. For ScrollTrigger: create triggers in page order, refresh after images and fonts have loaded, use `scrub` for scroll-linked and `toggleActions` for one-off, and pin sparingly. Use `gsap.matchMedia()` for phone and reduced-motion versions.

## For everyone
- `prefers-reduced-motion: reduce`: replace travel, zoom and parallax by a short fade or nothing. Keep feedback that carries meaning.
- Nothing flashes more than three times a second. Anything that moves by itself for over five seconds can be paused.
- Content is there and readable if the script never runs: hide things for an entrance only after the script has started.
- Never take over scrolling.

## Before it is done
Record or watch it at normal speed and at a quarter speed. Try it on a slowed processor (4x) in the browser's tools, with reduced motion, and on a phone width. If a person would wait for a movement to finish, shorten it.
