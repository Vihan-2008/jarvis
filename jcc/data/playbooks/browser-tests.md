# Testing a web page or app in a real browser

Use what the project has. If nothing, Playwright. Start a test copy with its own port and made-up data, never the live one.

**Look first, then act**: open the page, wait until the thing you need is visible, take a picture, read the console. Only then write selectors from what is really there.

**What to test**: what was named, and no more. Do not guess addresses, labels or server paths that you have not seen: read them from the project, or put them in one place at the top and say they are to be checked. If nothing was, the few paths that would hurt most if broken (sign in, the main task, paying in test mode, saving and coming back). For each: it works; wrong input; the server says no; nothing there yet. Small rules belong in unit tests, which are a hundred times faster.

**Finding things**: by role and name (`getByRole('button', {name: 'Save'})`), by label, by text; `data-testid` where these fail. Not by CSS classes or position. If a control cannot be found by role and name, a screen reader cannot find it either: fix the page.

**Waiting**: assertions that wait by themselves (`await expect(x).toBeVisible()`). Never a fixed sleep, never "network idle" on a page that polls. Wait for the result a person would see.

**Independent**: each test makes its own data and can run alone, in any order, at the same time as others. Sign in once and reuse the saved state. Replace outside services at the network edge with recorded answers; do not replace your own server in the main paths.

**A test that sometimes fails** is a bug, in the test or the app. Run it twenty times, look at the trace, find the race. Do not add repeats to hide it.

**When the whole app is to be tested**, and not only one named thing
- Listen for console errors and failed requests during every test, and fail on them.
- Widths 360, 768 and 1440; dark mode if there is one; reduced motion; keyboard only for the main path.
- An automatic accessibility check (axe) finds perhaps a third of the problems. Tab through the rest.
- Picture comparisons only for stable parts, with movement stopped and dates and fonts fixed.

**Check the test itself**: break the feature on purpose once and see that it fails for the right reason.

At the end stop every server and browser you started. Report what was run, what passed, what failed with its picture, and what was not tested.
