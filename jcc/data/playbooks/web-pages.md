# Web pages that look made for their subject

Read this before the first line of code. If the project already has a design, its colours, type, spacing and components win over everything here.

## Decide first, in a few lines
1. Who comes to this page, and the one thing they should do.
2. What only this subject has: its materials, tools, places, words, data. The look comes from there, not from "modern and clean".
3. The palette: a background, a text colour, one accent used only for what can be pressed or needs attention, and two or three quiet tones. Name them as variables.
4. The type: at most two families. A size scale with clear steps, and one bold decision (very large, very quiet, or an unusual width).
5. One memorable thing on the page. Everything else stays calm.

Then check the plan against the first idea anybody would have had for this subject. If it is the same page, change it.

## Signs of a page nobody designed
Purple-to-blue gradients, glowing blobs, glass cards, three equal cards with an icon on each, an emoji as an icon, a badge above every heading, text in gradient colours, everything centred, the same corner radius and shadow on everything, invented numbers, invented customer quotes and logos. Leave them out unless the subject itself calls for one.

## Words
Write the real words, about this subject. A heading says something ("Bread at seven, gone by noon"), not a category ("Our Services"). Buttons say what happens ("Book a table"). Never invent facts, prices, reviews or awards: use what the task gives, and mark what the owner must fill in.

## Layout
- Set body text at 16 to 18 px, 45 to 75 characters a line, line height about 1.5; large headings about 1.05 to 1.15.
- Use one spacing scale. Things that belong together are closer to each other than to the next group.
- Left edges line up down the whole page. Sections differ in shape because their content differs.
- Build for a 360 px phone and a wide screen alike. Nothing scrolls sideways. Tables and code scroll inside their own box.
- The first screen shows what this is, for whom, and what to do, without scrolling. Use `svh`, not `vh`, for full-height parts on phones.

## Every control, every state
- Real `button`, `a`, `label` and heading elements in order. Every input has a visible label. Icon-only buttons have a name.
- Design hover, focus, pressed, disabled, loading, empty, error and done. A visible focus ring is never removed without a better one.
- Text contrast at least 4.5 to 1, large text and control edges 3 to 1. Things to tap are at least 44 px.
- An error says what went wrong and what to do, beside the field, and keeps what was typed.

## Motion
Move only opacity and transform. 120 to 200 ms for small things, up to 400 ms for large ones, easing out when arriving. One well-made entrance beats something moving in every section. Content is visible without JavaScript and with `prefers-reduced-motion`.

## Fast
Size every image in the markup, load those below the first screen lazily and the main one at once, and serve no picture larger than it is shown. Two font files at most on the first screen, with `font-display: swap`. No framework for a page that does not need one.

## Before it is done
Open it in a real browser at 360, 768 and 1440 px and look at it. Go through it with the keyboard only. Try the longest name, no data at all, and a failed request. Read the console. Then take away one decoration.
