# Which library, and whether to use one

1. Read package.json first. Something already there that does the job wins, even if you like another better.
2. Ask what the browser does by itself now: `dialog`, `popover`, anchor positioning, `details`, scroll snap, container queries, `:has()`, view transitions, `Intl` for dates, numbers and plurals, `structuredClone`, `URLSearchParams`, `fetch` with `AbortSignal.timeout`. Check that the browsers the project supports have it.
3. Would twenty clear lines do? Then write them.
4. Only then add one, and check before you do: last release and open problems, licence, weight in the page after tree shaking, whether it works with this framework version and on the server side, keyboard and screen-reader support for anything visible.

When a library is really worth it:
- Accessible menus, comboboxes, date pickers and dialogs in React: an unstyled set (Radix, React Aria, Base UI), or shadcn/ui if the project uses Tailwind and wants to own the code.
- Data from a server with caching and retries: TanStack Query or SWR. Not for one request.
- State shared by many far-apart components: a small store such as Zustand. Try props, context and the URL first.
- Forms with many linked fields: React Hook Form with a schema check. Not for a contact form.
- Checking outside data: Zod or Valibot, at the edges only.
- Long lists over about a thousand rows: a virtual list.
- Sequenced or physics-like motion: GSAP or Motion. CSS for the rest.
- Charts: a small chart library for ordinary ones, D3 for one of a kind.
- 3D: three.js, with react-three-fiber in React. 2D games: Phaser. Thousands of moving sprites without a game: PixiJS.
- Rich text editing: always a library (TipTap, Lexical, ProseMirror). Never `contenteditable` by hand.
- Dates across time zones: `Temporal` where it is supported, otherwise date-fns or Luxon.

Answer a "which one" question with the pick, one line of why, and the command; the checks above are for you.

Rules:
- One library per job in a project. Never two for motion, icons or dates.
- Import what is used, not the whole. Load heavy ones only where they are needed.
- Pin through the lockfile and use the project's package manager. Check the exact package name: look-alike names are a known trick.
- Do not remember an API: read the installed version's types or documentation.
- Say in one line in your report why each new dependency was worth it.
