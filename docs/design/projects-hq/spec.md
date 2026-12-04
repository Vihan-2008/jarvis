# Projects: design spec

Companion to `mockup.html` in this folder. Open the mockup and use the control strip in the bottom left corner, or load a state by address: `mockup.html?state=running&theme=light&provider=chatgpt&ui=0&still=1`. States: `overview`, `empty`, `loading`, `new`, `custom`, `plan`, `running`, `ask`, `approved`, `back`, `failed`.

## 1. Placement

**Decision: Projects is the fourth tab of the top switch, after Talk, Chat and Code.** The hologram thread has approved this.

Why it fits:

- Chat is one conversation and Code is one job. Projects is a team. It is a fourth way of working, and the owner asked for a tab by name.
- The switch already decides what the left sidebar lists. In Projects the sidebar becomes the tree, with no new chrome.
- The standing rule "only Files, Terminal and Browser" is about the side panel. That rule is kept: Projects adds no side panel tab, and an agent's work opens in the existing Files and Terminal tabs.

Rejected: a "Projects" section inside the Chat sidebar, as Claude desktop does it. It hides the manager's overview behind a list row, it mixes one-off chats with staffed threads in one list, and it gives the room no state of its own.

Rules that follow from the placement:

- **No dialogs.** New project and the Custom team are pages in the main area. Questions are inline cards.
- **One home for each decision.** A question card lives in its thread. The overview shows the same card with the same buttons. Answering in either place resolves both, and the thread carries on.
- **Talk.** Ctrl+Space and the microphone button open Talk over Projects and return to the same screen afterwards, exactly as they do over Chat and Code. What you say goes to whoever the message box addresses: the manager on the overview, the thread lead in a thread.
- **The switch.** `.nv-modes` gets `--n:4` and the thumb is `calc((100% - 6px)/var(--n))` wide. Today the switch is `inline-flex` with a 2px gap and `min-width:78px` per tab, and "Projects" is a longer word, so the tabs must be made equal for the thumb to land: `display:inline-grid; grid-template-columns:repeat(var(--n),1fr); gap:0`. The arrow-key handler already walks all buttons. `markModes()` sets `--at` as it does now, and the work-mode code adds `body.nv-projects` as it adds `nv-coding`. When the top bar is tight (the existing `.topbar.nv-top-3` rule) the four tabs show icons only, which is narrower than three labelled tabs. The mockup imitates that with an 820px media query.

## 2. Colour and the figure

- New token `--h-projects`: `#ffc46b` at night, `#8a5a00` in daylight (5.2:1 on `--bg`). One new rule, the twin of the Code rule: `body.nv-projects[data-holo="idle"]{--holo:var(--h-projects)}`. Thinking, speaking and offline keep their own colours.
- **Amber is the room, so it cannot also mean "act now".** `--warn` (`#f1b765`) is almost the same hue, so nothing new in this tab uses `--warn`. Existing pieces shown here that carry it today must be overridden under `body.nv-projects`: the waiting, asked and queued states of `.nv-wk-pill`, `.nv-perm-ask` and `.nv-perm-n` take the ink treatment when they wait for the owner and `--ink-2` when they only wait in a queue. "Needs you" is a solid ink pill (`--ink` background, `--bg` text), the strongest contrast available, like the Send button. Working is the amber pulse, finished is `--ok` with a tick, stopped is `--bad` with a cross.
- Difficulty is never coloured. It is three small bars (one, two or three filled) plus the word.
- **The figure.** In a thread it docks as the existing 40px badge beside the switch, so it never competes with the lanes. On the overview and the empty state it stands at the head of the page (92px and 150px) because there it is the manager speaking. The mockup draws a static stand-in on a canvas; the app uses the live figure.

## 3. The tree in the sidebar

The sidebar opens by default in Projects. Top to bottom:

1. **Overview** row. Shows a count pill when anything needs the owner.
2. **New project** row.
3. Heading "Projects", then one row per project, then its threads, then the agents of a thread.

| Level | Row shows | Right edge |
|---|---|---|
| Project | Twist arrow, name | Team name: Simple, Complex, Advanced or Custom |
| Thread | Title | One status mark (see below) |
| Agent | Status mark, short task name | Model name, monospace |

- Existing job states map onto these six marks: planning, building, running and in_session are Working. queued and waiting are Waiting for a free place. needs_approval, asked, halted and paused are Needs you. failed, stalled and blocked are Stopped, and the lane line says which and why. done and PASS are Finished.
- Agents are listed only under a thread that has agents working or stopped. When the thread is done the agent rows go away and the thread shows a tick.
- A project remembers whether it is open. A project with something that needs the owner opens by itself.
- Status marks, used the same way everywhere (tree, lanes, plan, overview). Shape carries the meaning and every mark has a text label for screen readers:

| Mark | Meaning | Label |
|---|---|---|
| Pulsing amber dot | An agent is working | Working |
| Pulsing amber diamond outline | Waiting for the manager | With the manager |
| Hollow grey circle | Waiting for a free place | Waiting for a free place |
| Green tick | Done | Finished |
| Red cross | Stopped or failed | Stopped |
| Solid ink pill with words | Waiting for the owner | Needs you |


## 4. Screens

Every screen is: a strip under the top bar (where you are, the team, the provider, the state, Stop), the scrolling column, and the message box. The column is 760px for threads (`--col`) and 900px for the overview and the form.

### 4.1 Overview (`overview`, `empty`, `loading`)

- **Head.** The figure and one sentence from the manager as the page heading. It is the status, not a title: "Two things need you.", "Everything is moving.", "Everything is done.", "One agent stopped." Under it, one or two plain sentences on what is working and what the manager is checking.
- **Needs you.** The inline question cards, newest first. Each names who asks and where (a link to the thread), the question, and the answer buttons. The section is absent when nothing is waiting.
- **Projects.** One row per project: name and folder, team, what is happening now with its status mark, last activity. A row opens the project's most recent thread. "New project" sits on the section heading.
- **Message box.** "Ask the manager, or describe new work for a project". New work becomes a thread in the project the manager picks; if it cannot tell which, it asks with a card.
- **Empty.** Larger figure, "No projects yet.", two sentences, one "New project" button. The tree shows only Overview and New project.
- **Loading.** Heading "Opening your projects." and three sweeping placeholder rows with `aria-busy`. No spinner.
- **Failed to load.** Heading "I could not open your projects." with the reason and a "Try again" button in place of the list.

### 4.2 New project (`new`, `custom`)

A page, top to bottom: Name, Folder, Team, then "Create project" and "Cancel".

- **Folder** is optional. With a folder, agents work as coding jobs in their own copy. Without one they only read and answer, and the help line says so.
- **Provider notice** sits directly above the team table, because it changes what the table shows.
- **Team table.** One matrix: rows are the five seats, columns are Simple, Complex, Advanced and Custom. Each column is one radio button, so the owner compares the teams and picks one in the same place. The chosen column is lit in the room's colour. Custom shows "Your choice" until it is chosen.
- **Custom team** opens under the table when Custom is chosen (no dialog). "Start from" copies a ready-made team. Each seat has a model control (three choices) and an effort control (five choices). Effort is disabled, with the reason beside it, for a model that has no effort setting. "Agents at once" is a stepper from 1 to 4. The Custom column of the table mirrors the editor live.
- **Validation.** Name is required: on submit with no name, focus moves to it and the line "Give the project a name." appears under it. Create is never disabled. A custom team where hard tasks get a lighter model than easier ones shows a note and is still allowed.
- **Limits line** under the table states the caps in words.

The seats and their defaults. Advanced is as the owner confirmed it, except the thread lead's effort, which is my proposal. The efforts in Simple and Complex are also my proposal. The engine's `jcc/hq_modes.py` is the source of truth; the table is drawn from it, never hard-coded in the page.

| Seat | Simple | Complex | Advanced |
|---|---|---|---|
| Manager | Sonnet, medium | Opus, high | Opus, high |
| Thread lead | Haiku | Sonnet, medium | Opus, high |
| Easy task | Haiku | Haiku | Sonnet, low |
| Medium task | Haiku | Sonnet, medium | Opus, medium |
| Hard task | Sonnet, medium | Opus, high | Opus, extra high |

Store a team as five seats of `{tier, effort}` where tier is small, mid or big. Model names are looked up from the tier and the provider when drawn, so the ChatGPT variant is the same table with different names, and the manager's model is only a value.

### 4.3 A thread

The conversation with the thread lead, in the existing message style. Three new blocks appear in the flow, and each one collapses to a single line when its part is over.

| State | Strip shows | Column shows |
|---|---|---|
| `plan` Waiting for the manager | Diamond, "The manager is checking the plan", Stop | Lead's message, the Plan open, its foot line says the manager is checking |
| `running` | Dot, "3 agents working, 1 waiting", Stop | Plan collapsed to "5 tasks, agreed by the manager with one change", the Agents block open |
| `ask` Waiting for the owner | "Needs you" pill | Plan and Agents collapsed, lead's result, the manager's card with a question and answer buttons |
| `approved` | "Ready for your review" pill | The manager's card, with the existing owner review as its lower half |
| `back` Sent back | Dot, "Sent back. Round 2 of 3", Stop | The manager's card with what fell short, then the Agents block with the redone tasks working |
| `failed` | "Needs you" pill | The Agents block with the stopped lane tinted and its three buttons, then the lead's message |
| Done | Tick, "Done" | Everything collapsed, the lead's result, a one-line "Confirmed by the manager and merged." |
| Stopped by the owner | "Stopped" | Lanes show "Stopped by you." and one "Carry on" button on the block |

Engine statuses (`jcc/hq.py`) and what the strip shows for each run status:

| Run status | Strip | Mockup state |
|---|---|---|
| `new` | Nothing. The thread is empty and the message box has focus. | |
| `planning` | Dot, "The lead is planning" | |
| `reviewing_plan` | Diamond, "The manager is checking the plan" | `plan` |
| `working` | Dot, "3 agents working, 1 waiting" | `running`, `back` |
| `writing` | Dot, "The lead is writing up the result" | |
| `reviewing_result` | Diamond, "The manager is checking the result" | |
| `waiting_owner` | "Needs you" pill, or "Ready for your review" when the card is the owner's review of code changes | `ask`, `approved`, `failed` |
| `halted` | "Needs you" pill. The manager's card says which limit was reached and offers "Carry on" and "Stop here". | |
| `stopped` | "Stopped" in `--ink-2` | |
| `done` | Tick, "Done" | |

Task statuses map to lane marks: `waiting` is the hollow circle, `running` the dot, `done` the tick, `failed` the cross. `dropped` (the manager removed the task) keeps its row in the plan with the title struck through and the line "Dropped by the manager." and gets no lane. Message roles map to speakers: `owner` is the right-hand bubble, `lead` is "Thread lead, [model]", `manager` is "Manager, [model]" and is always drawn as the manager's card or the plan's foot line, never as a plain message.

The order is fixed: the manager's sign-off comes first, and the owner's own review of code changes comes last. The `approved` state shows both in one card for that reason.

- **Plan** (`nv-hq-plan`, built on the `.nv-work` details pattern). One row per task: number, title, difficulty, model with effort. A task the manager changed is tinted and shows the old difficulty struck through. The foot line is the manager's verdict on the plan.
- **Agents** (`nv-hq-lanes`). One lane per task: status mark, task, difficulty, model with effort, one live line in monospace (what it is doing now), time spent, and one button (Stop while working, Open its work when finished or stopped). The header counts each state and states the cap, "At most 4 at once". Open puts that agent's copy in the side panel's Files tab.
- **Manager's card** (`nv-hq-verdict`). Speaker line "Manager, Opus", a heading that is the verdict in the manager's own words, a short reason, the list of what it checked, then the actions. On approval the existing owner review (changes, merge, send back) is the lower half of the same card, so the owner sees one card and decides once.
- **Message box.** "Message the lead of [thread title]". It stays usable while agents work.

## 5. Copy

Buttons: New project. Create project. Cancel. Choose a folder. Connect Claude. Stop. Carry on. Try again. Let the lead handle it. See what it did. See the changes. Review the changes. Merge into [project]. Send it back. Open the thread.

Team columns:

- **Simple.** Quick and light. Good for small jobs and questions.
- **Complex.** A strong manager and a balanced team. Good for most real work.
- **Advanced.** The strongest team in every thread. Uses the most of your allowance.
- **Custom.** You pick the model and effort for every seat.

Seat labels: Manager (Checks plans and results). Thread lead (Splits and writes up the work). Easy task. Medium task. Hard task. Effort labels: Low, Medium, High, Extra high, Max. In a table cell: "medium effort", or "no effort setting".

Team help: "The manager checks every plan before work starts and every result before it counts as done. Each thread has a lead, and the lead hands each task to an agent chosen by how hard the task is."

Limits: "In every team, at most 4 agents work at once in a thread, and the manager sends work back at most 3 times before asking you. You can change the team later. The change applies to new tasks, and agents already working keep the model they started with."

Provider:

- Normal: "**This project will run on Claude.** If Claude is ever not connected, JARVIS uses the matching ChatGPT models and tells you in the thread."
- Fallback notice on the form: "**Claude is not connected, so this project will run on ChatGPT.** Every seat uses the matching GPT model: GPT Luna in place of Haiku, GPT Sol in place of Sonnet, and GPT Astra in place of Opus. The table below already shows the models that will run." Button: Connect Claude.
- In a thread strip: a chip "Claude", or a dashed chip "ChatGPT, standing in for Claude".
- If the provider changes while a thread is open, the lead's next message begins: "Claude is not connected right now, so from here this thread runs on ChatGPT."

Manager lines: "The manager is checking this plan. No agent starts until it agrees. This usually takes a few seconds." "The manager agreed, with one change." "I need your decision before this counts as done." "Confirmed. This is ready for you." "Sent back to the lead. This is round 2 of 3." "If round 3 also falls short, I will stop and ask you."

Lane lines: "Starts when one of the others finishes." "Finished. 2 files changed." "Stopped. It could not send a test email, because this project has no mail settings." A stopped line always says what stopped it.

## 6. Keyboard, focus and accessibility

- **Switch.** Unchanged tablist: Left and Right move and select, one tab stop.
- **Tree.** `role="tree"` with `treeitem` and `group`, one tab stop (roving `tabindex`). Up and Down move. Right opens a closed row or steps into it. Left closes an open row or steps to its parent. Home and End jump. Enter opens the row's screen. The current screen's row has `aria-current="page"`.
- **Tab order in a thread:** strip (path, team chip, Stop), the column in reading order, the message box. Collapsed Plan and Agents are `details`, so Enter and Space open them.
- **Team table.** A `radiogroup` of four native radios, so arrow keys move between teams. The whole column is the label. Each seat in the Custom editor is a labelled group; model and effort buttons use `aria-pressed`.
- **Cards that need the owner** are sections labelled by their heading. When one arrives in the open thread, focus does not move. The live region announces it and the strip pill appears.
- **Live updates.** One polite live region for the whole view. It announces changes of state only ("The manager agreed. Three agents are working."), never each lane's live line. Lane live lines are not announced.
- **Focus after an answer.** Focus moves to the message box and the card stays in the conversation with the chosen answer shown as text.
- **Colour is never alone.** Every status has a shape and a label. Contrast: body text and controls meet 4.5:1 in both themes. In daylight the tick and cross are deepened with ink (section 8).
- **Targets.** Row and button heights are 28px or more inside dense lists and 34px or more elsewhere, matching the existing sidebar and `.nv-icon`.
- **Reduced motion and the Still setting.** No pulse, no caret blink, no entrance. The marks keep their shapes.
- **Motion otherwise.** One authored moment: when the manager agrees, the lanes come out of the plan one after another (70ms apart, `--ease`). Everything else is the standard rise on entering a screen.

## 7. Narrow windows

Two triggers, because the side panel can squeeze the main area as much as a small window does.

- **Window under 820px.** Switch tabs show icons only. The sidebar closes by default and opens over the content with a scrim; choosing a row closes it.
- **Main area under 840px** (a container query on the main area, so it also applies when the side panel is open at full width):
  - The strip wraps to two lines: path first, then chips, state and Stop.
  - A lane stacks: task, then difficulty and model, then the live line, then the time. The button stays at the right.
  - A plan row puts the model on a second line.
  - The team table becomes a list of four radio rows. Only the chosen team shows its seats, two per line with the seat name above each.
  - Custom seats stack: label, model control, effort control.
  - Overview project rows drop the time and put the status on a second line. The figure sits above the heading.

Nothing scrolls sideways at 800px. See `14-`, `15-` and `16-` screenshots.

## 8. Classes and tokens

All new classes use the `nv-hq-` prefix: `nv-hq-tree`, `nv-hq-node`, `nv-hq-st`, `nv-hq-you`, `nv-hq-crumb`, `nv-hq-chip`, `nv-hq-state`, `nv-hq-scroll`, `nv-hq-in`, `nv-hq-model`, `nv-hq-diff`, `nv-hq-plan`, `nv-hq-task`, `nv-hq-verdictline`, `nv-hq-lanes`, `nv-hq-lane`, `nv-hq-verdict`, `nv-hq-checks`, `nv-hq-acts`, `nv-hq-next`, `nv-hq-lead`, `nv-hq-fig`, `nv-hq-sec`, `nv-hq-ask`, `nv-hq-list`, `nv-hq-proj`, `nv-hq-empty`, `nv-hq-skel`, `nv-hq-form`, `nv-hq-field`, `nv-hq-prov`, `nv-hq-staff`, `nv-hq-matrix`, `nv-hq-col`, `nv-hq-custom`, `nv-hq-seat`, `nv-hq-step`, `nv-hq-hint`, `nv-hq-limits`. The body class is `nv-projects`, beside `nv-coding`.

Reuse from `nova.css` (hologram layer), add nothing else:

- Colour: `--bg`, `--bg-2`, `--surface`, `--surface-2`, `--surface-3`, `--line`, `--line-2`, `--ink`, `--ink-2`, `--ink-3`, `--holo`, `--holo-t`, `--ok`, `--bad`. Not `--warn` and not `--accent-2` in this tab. In daylight the small tick and cross use `color-mix(in srgb,var(--ok) 72%,var(--ink))` and `color-mix(in srgb,var(--bad) 80%,var(--ink))`, as `.nv-tr .ok` already does, because plain daylight `--ok` is about 3:1.
- Shape and motion: `--r`, `--r-sm`, `--r-lg`, `--ease`, `--fast`, `--mid`, `--slow`.
- Layout: `--top-h`, `--side-w`, `--col`, `--panel-w`.
- Type: `--font`, `--font-d` (headings and team names), `--mono` (model names, live lines, times, paths only).
- Existing components to build on, not copy: `.nv-modes`, `.nv-icon`, the sidebar rows, `.composer`, `.message`, `.nv-work` (Plan and the collapsed Agents line follow its `details` pattern), the existing owner review card (the manager's card is its new head), `.nv-ct-criteria` (the checks list is the same idea as rows).

The mockup's `.key`, `.seg`, `.msg`, `.who` and `.composer` are stand-ins for the app's existing buttons, segmented control, messages and message box.

## 9. Not verified

- The mockup is static. Lane text does not really change, and the figure is a drawn stand-in.
- Rendered and checked in headless Edge at 1440 by 900, 1440 by 1000 and 800 by 900. Not checked inside the app's webview, with the side panel open, or with the Large text setting.
- **GPT Luna and effort.** The mockup treats GPT Luna like Haiku: no effort setting, control disabled. That is an assumption. If Luna takes an effort, the disabled rule keys off the model, not the tier.
- **Code projects.** Code already calls a folder a project. This spec assumes a Projects project can point at the same folder as a Code project, and that the two lists stay separate. Confirm before building.
- No screen reader pass was run. The roles and labels above are in the mockup's markup.
