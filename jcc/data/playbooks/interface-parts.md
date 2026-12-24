# Parts of an interface

Use the project's own component for this if there is one. Otherwise prefer the browser's element (`button`, `dialog`, `details`, `popover`, `select`, `input type=date`): keyboard, focus and screen readers then work already.

## For every part, decide before coding
What it is for in one sentence; its exact words; its states (rest, hover, focus, pressed, disabled, loading, empty, error, done); what the keyboard does; what happens with one item, a hundred items and a very long name.

## Often needed
- **Dialog**: `<dialog>` with `showModal()`. Focus goes to the first useful control, returns to what opened it. Escape and a visible Close both work. The title says what is being decided; the buttons name the action ("Delete photo", "Keep"), never "Yes" and "No".
- **Menu**: arrow keys move, Enter chooses, Escape closes, typing jumps to a letter. Links to other pages are a plain list in `nav`, not a menu.
- **Form**: label above the field; help text below it; check when the person leaves the field, not while they type; on submit, go to the first mistake. Right `type`, `inputmode` and `autocomplete`. Keep what was typed if sending fails. Allow paste everywhere.
- **Hold to confirm** (for something hard to undo): a fill that grows for 0.8 to 1.2 s while pressed, runs back if let go, and works by holding Space or Enter too. Keep the button's asked-for words and say "hold" in a hint beside it. A click that comes without a press (screen readers, voice control) opens a plain confirm instead, so that nobody is shut out. Better still, act at once and offer Undo, where it can truly be undone.
- **Loading**: under 0.3 s show nothing; then a skeleton in the shape of what is coming; over 10 s, say what is happening and allow cancelling. The page does not jump when it arrives.
- **Empty**: say what will be here and give the one action that starts it. "No results" also says which filter to loosen.
- **Error**: what happened, whether anything was lost, what to do now. No codes alone, no blame.
- **Toast**: only for things that need no answer. At least 5 s, stays while pointed at, `role="status"`. Errors that need action belong in the page.
- **Table**: numbers right-aligned with `tabular-nums`, sticky header, sort shown with `aria-sort`, its own sideways scroll. On a phone show the two or three columns that matter, or stack.
- **Footer**: what people really look for at the bottom: contact, opening hours or address, prices, help, legal, language. Group by the visitor's question, at most four groups. No link that leads nowhere.
- **Icons**: one set, one stroke width. With a word beside them unless universally known (search, close, play).

## Stress it
- Browser text at 200%, and the system's large text: nothing cut off or overlapping. No fixed heights on anything holding words.
- `dir="rtl"`: use logical properties (`margin-inline-start`, `text-align: start`). Arrows that mean forward are mirrored; clocks, media controls and numbers are not.
- 320 px wide. A touch screen with no hover. Keyboard only. Dark mode if the product has one. High contrast (`forced-colors`): borders still show.
- Real names: one letter, sixty letters, no spaces, emoji, another script.
- Slow network, failed request, pressing twice fast.

Then look at it on screen beside the parts it will live with. Same radius, same heights, same words for the same thing.
