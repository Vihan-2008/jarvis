# Using JARVIS

(This guide describes the app on Windows, where every part of it works. What differs on a Mac is in [PLATFORMS.md](PLATFORMS.md).)

Open **JARVIS** from the Desktop or Start menu. No terminal is needed. It opens in a window of
its own, with the usual minimise, maximise and close buttons, where you last left it. Behind it runs
JARVIS's service on this computer (`127.0.0.1`), which goes on after the window closes until you choose
**Quit JARVIS** in the tray icon's menu. The window is a program of JARVIS's own built on Electron
(`jcc/window`); if it is ever missing, JARVIS opens in an app window of Edge or Chrome instead.

## The interface

The home screen shows the animated core and one chat bar. Click the bar to expand it, type, and
press Enter. The core moves to the corner and the chat opens. Everything else is reached from:

- **The chat list** (left, Ctrl+B): New chat, search (Ctrl+K), My work, projects, and your chats.
  Each chat has a `⋯` menu with Star, Rename, Archive and Delete.
  Archive only hides a chat. A deleted chat can be brought back for 24 hours, from the notice or from **Deleted chats** in
  the account menu; [then it is erased](#deleting-a-chat).
- **The chat bar**: `+` adds files, photos or a screenshot; the sliders button chooses Auto, Just
  answer or Build and how carefully to think; the model chip picks the AI; the round button sends.
- **The side panel** (icons at the top right): Files, Terminal, Browser, Activity and more open
  beside the chat and can be resized by dragging the panel edge.
- **The account button** (bottom left): Settings, Help, shortcuts, light or dark appearance,
  full screen (also F11, which leaves it again too) and the expert tools.

Hovering over any button explains it in plain words. Ctrl+/ lists the keyboard shortcuts, and they can be changed.

### Make it yours

Settings, Make it yours, changes how JARVIS looks, talks and is laid out. It has four parts:

- **Look**: dark or light, the colour, the hologram, the size of the text, the spacing, how much moves, and the sounds.
- **Personality**: what the assistant is called, what it calls you, how it talks, and the greeting on the home screen.
- **Buttons**: which buttons show at the top and under the message box, and in what order.
- **Shortcuts**: the keys for this window and, on Windows, the ones that work from anywhere.

Under the holograms, **Make your own** opens the hologram maker. Describe one, such as "a slow glass ring in teal,
with moons", or choose a shape, what it is made of, what goes around it, its colours, glow, surface and movement, with
the hologram beside it changing as you choose. The buttons under it show how it looks while JARVIS listens, thinks or
speaks. Yours are listed with the others, and Change and Delete are under the list when one of them is chosen. There
is room for 30. Each is a name, eleven numbers and two small pictures in the data folder, never code.

A change shows at once, and Undo is next to it. "Back to standard" puts everything on that page back, and that can be
undone too. Any colour stays readable, because only its hue is chosen and JARVIS keeps how light and dark things are.
A new name works for calling the assistant as well, and "Jarvis" goes on working.

You can also just ask: "make the text bigger", "make everything green", "call yourself Nova", "be more formal",
"hide the terminal button", "undo that change", "put everything back to standard". These need no AI.
In a chat about something you are building, words such as "make the text bigger" are about that instead, so say
"JARVIS's own text" there, or use Settings.

What the assistant may do, such as when it asks you first, is not part of this and cannot be changed this way. The
emergency stop always keeps its keys. Your choices are plain values in `customise.json` in the data folder
(`jcc/customise.py`), and the look of the window itself in `window-prefs.json` beside it.

### Deleting a chat

24 hours after you delete a chat, or at once with **Delete for good** under Deleted chats, JARVIS erases it from this computer
(`jcc/erase.py`): its note, its place in the lists and the search, its requests and job notes, the pictures and files no other
chat uses, what it made in the library, what was learned and remembered in it, its lines in the logs, and what Claude Code and
Codex recorded of the work they did for it. The chats of its pieces of work go with it. If a file is in use, JARVIS finishes
later by itself. Only the numbers of the chat and its requests are kept, so an import does not bring it back. The phone app
takes its copy away too, with the files, the next time it connects. What you wrote there that this computer never got stays on the phone
as a chat of its own.

Reminders, timers and quick notes made in the chat stay. If there are any, the question says how many, and one tick deletes
them with it: the reminders are silent from that moment, the notes go when the chat goes for good, and bringing the chat back
brings them back. Skills and commands you saved from a chat are yours and stay too (Customize).

A chat with coding work that is still going on, or with changes you have not kept or thrown away, cannot be deleted until you decide.

Chats deleted before this version, and chats that went with a deleted project, stay until you say so: Deleted chats offers to
clear them all out with one button.

What JARVIS cannot delete:

- What was sent to an AI company. How long it is kept there is up to them.
- A file you saved for moving to another computer: delete that file yourself.
- Copies outside JARVIS: OneDrive and its earlier versions, Obsidian's own file recovery, the Git backup of your vault, an
  export file you brought in, and chats you saved as a file.
- Reminders, timers and quick notes made before version 1.3.0: it was not noted which chat they came from.
- Work already put into a project (its Git history may name the request), and things in the library you changed yourself.
- Your own sessions in other apps: a chat JARVIS brought in from Claude Code or Codex is erased here, not there.
- Chats that were started on the phone and are kept there: delete them on the phone.
- The last messages on the older phone page: your own relay keeps up to 50 of them, and the files. It throws away what is older
  than 7 days now and then while it is used, not on the day itself. **Remove everything** under `/phone` clears it at once.
- Quick notes, reminders and files you had JARVIS make, also those that stay on this computer only: they are yours.
- What was remembered, saved to Hindsight or sent as a file from the phone before this version, since it was not noted which
  chat it came from. Look through `System/JARVIS Memory` for the first.

### Replies

While JARVIS works, the chat shows each step as it happens and the reply text as it is written.
Claude Code is run with its streaming output and Codex with its JSON events; both are reduced to
`live.jsonl` in the job folder (`jcc/live.py`). If an installed Claude Code version rejects the
streaming flags, JARVIS notes that once and uses the earlier single-result mode. Stop ends a
reply; Retry and Edit send the message again. Several chats can work at the same time. A
message that has to wait (two requests already running, or an earlier message in the same chat
or project) starts by itself, and a notice appears when a chat in the background finishes.

### The fast assistant and voice

Typed and spoken messages go to one warm Claude session per chat (`jcc/assistant.py`). The model is
Claude Haiku unless you pick Sonnet or Opus under **Settings, Assistant**. Several chats can be
answered at the same time. Choosing **Build**, a GPT model, or attaching a picture uses the coding
agents instead, as before.

- **Speed**: simple requests ("open Notepad", "set a timer for ten minutes", "volume up", "what's
  12 times 8", "what's the weather in Jaipur") are done at once with no AI at all
  (`jcc/quick.py`). For everything else a spare AI session is kept ready, so even the first
  message of a new chat starts answering in about a second.
- **Voice chat** (the wave button, or Ctrl+Space): JARVIS listens, answers out loud sentence by
  sentence, and listens again. Space starts and stops listening, Esc stops it talking. The core
  moves with the real loudness of the voice. You can interrupt by talking: its voice dips at
  once and it stops when real words from you are heard. It keeps working while the window is
  covered or minimised.
- **Listening** (`jcc/static/nova-ears.js`): the window itself hears when you start and stop
  talking, and whether you have finished your sentence, with small models that run on this PC
  (Silero VAD, Smart Turn, and openWakeWord for "Hey JARVIS"; about 30 MB, fetched once from
  their pinned sources and checked). What you said is written down by OpenAI's Whisper (large v3)
  through the free Groq key, about a fifth of a second per sentence, or with an OpenAI key by
  their current transcription model. **With no speech key at all** (only ChatGPT connected, for
  example) it is written down on this PC by Moonshine (about 70 MB, fetched once), in about half a
  second, and the same happens when Groq is busy. The free Groq tier allows about twenty requests
  a minute.
- **Answer only my voice** (Settings, Voice, "Your voice"; `jcc/voiceprint.py`): off at first. You say five short
  sentences once, and JARVIS then leaves alone most of what other people, a TV or a video say. What it learned (512
  numbers, not a recording) is kept only on this computer, in `voice-print.json`, is never sent or synced, and can be
  deleted there. It is a filter and not a lock: anyone can say "stop" or "no", a voice can never approve anything by
  it, and when it is not sure it takes what was said as yours. Pressing Space (or Talk) straight after it missed you takes the
  next thing you say. Nothing waits for it: it is worked out beside the writing down. The model is
  [CAM++](https://huggingface.co/Wespeaker/wespeaker-voxceleb-campplus) by the WeSpeaker project (29 MB, Apache 2.0),
  fetched once from its pinned source and checked when you first use this. It works with Whisper and with the listening on
  this computer; ElevenLabs' live listening and the window's built-in one cannot use it. For "Hey JARVIS" with no
  conversation open it needs the small on-device wake word's two Python packages (numpy and onnxruntime).
  Measured with 40 people from recordings of theirs made at another time (LibriSpeech, and TV sound and other microphones
  from VOiCES, both CC BY 4.0), after five sentences, as wrongly left alone (you) and rightly left alone (someone else):

  | How it was said | About 1 second | About 2 seconds | About 3 seconds |
  |---|---|---|---|
  | The same microphone | 1% and 65% | 0% and 74% | 0% and 78% |
  | Very quietly | 7% and 72% | 4% and 81% | 3% and 84% |
  | A TV half as loud as you (5 dB below) | 15% and 74% | 5% and 80% | 1% and 83% |
  | A TV as loud as you | 33% and 81% | 24% and 86% | 22% and 88% |
  | Another room and microphone | 23% and 79% | 16% and 86% | 15% and 89% |
  | Only the TV | 89% left alone | 95% left alone | 97% left alone |

  So teach it with the microphone you use, and again when you change it.
- **Speaking**: ElevenLabs when you add a key under Settings, Voice (kept in Windows
  Credential Manager), streamed as it is made. The connection is made ready when JARVIS opens, without any words, and
  how long the voice took is noted on this computer (`voice-times.jsonl`: the last 400 times, never the words). Without a key, **JARVIS's own voice**, made on this computer
  (`jcc/ownvoice.py`): an original voice, blended for JARVIS from openly licensed ones, that starts speaking in
  about a tenth of a second and sends nothing anywhere. Its engine is Kyutai's Pocket TTS, fetched once in the
  background after setup (about 230 MB, or 120 MB for a smaller engine on computers with fewer than 8
  processor threads or little memory). It speaks English: for other languages, until it is there, and
  wherever it cannot run, JARVIS uses the natural voices of Microsoft Edge, which runs hidden for it
  (`jcc/edgevoice.py`), Windows' own voice, or the Mac's. Choose the voice under Settings, Voice; one you
  had chosen before stays.
- **Wake word, while JARVIS is open**: say "Hey JARVIS" (or "Hey JARVIS, open Notepad" in one breath)
  from anywhere while a JARVIS window is open, minimised included. Close JARVIS and nothing listens:
  the microphone is free until you press Talk or Dictate. The window listens for its name with
  the on-device model above, so ordinary talk never leaves the PC; only one window listens at a
  time. Until those models are on this PC, the tray helper listens instead, with Windows' own
  offline recogniser (`jcc/wake.py`). A sentence that starts with the name is written down and
  handed to JARVIS, and the window opens by itself to answer. It stays out of a spoken conversation that is already going
  on. Switch it off under Settings, Voice.
- **The session**: after "Hey JARVIS" the conversation stays open, so no wake word is needed for the
  next thing. "Stop" ends what JARVIS is doing or saying, "go to sleep" makes it wait for its name,
  "end session" leaves voice chat; talking over JARVIS ("stop", "wait") interrupts
  it. An idle session sleeps after 15 minutes (a setting). Questions that
  need a yes ("Shall I send this email?") are answered out loud.
- **Who JARVIS is talking to** (`jcc/decide.py`): in a session, a line said without the name may be
  meant for someone else in the room. A quick check on this PC first drops lines that ask for nothing
  (no command, app, site, file, name, request or question in them) without asking any AI. For the
  rest, JARVIS asks the fastest AI you have connected (Claude Haiku through your Claude sign-in, a
  small ChatGPT model through Codex, or a fast model of an API-key provider; pick one or Off under
  Settings) how sure it is that the line was for it. With each question go up to eight similar lines
  from the record below, with whether each was for JARVIS, so it learns from your corrections. At 70% or more it answers; from 40% it shows only a quiet note on
  screen ("Not sure that was for me. Start with “JARVIS” if it was."); below that it says nothing and adds
  nothing to the chat. With no way to ask (nothing connected, or no AI answering) it ignores
  overheard lines without its name. Said over JARVIS while it speaks or works, a line that is not
  plainly for it pauses its voice (the work goes on) while it is weighed: for JARVIS, it is taken;
  not, it carries on from the same word; not sure, it asks "Was that for me?" and listens about six
  seconds (yes takes it; no or silence carries on, and both answers are kept as corrections).
  Overheard "bye" or "I'm done" no longer ends or pauses the session; "stop", "go to sleep" and
  "end session" always work at once. It never sends, deletes, buys or pays on a line it only overheard. The
  name, a line right after you pressed Talk, and an answer to JARVIS's own question are always taken.
  Short commands that could mean two things ("weather" in the middle of a long sentence) are checked
  the same way; clear commands, "stop", "go to sleep" and yes/no stay instant. Choose who decides
  under **Voice, Who JARVIS is talking to**; Advanced holds the thresholds. Set to Automatic, they
  stay at the usual levels until there are 100 corrections, then are tuned to you once a day (or
  after 25 new corrections): new levels are kept only if they do at least as well on the newest
  fifth of your corrections, and it never answers below 60% sure. Reset what it learned starts
  afresh (`jcc decisions rollback` goes back to the levels before the last tuning). Each decision is recorded on this PC for 30 days and then deleted (`decisions.jsonl`),
  including side talk it ignored. Your corrections are kept separately (`decisions-labels.jsonl`)
  and stay on this PC until you press **Reset what it learned**, which deletes them; it keeps up to
  about 5,000 and drops the oldest first. Neither file is ever uploaded. Switch the record off there
  and JARVIS stops keeping new lines and corrections, so it stops learning from them. Say "that wasn't for you" or press **Not for you** on a reply when it gets
  one wrong, or "JARVIS, I was talking to you" when it stayed quiet; `jcc decisions status` counts
  them, and `jcc decisions export <file>` writes them out (one labelled System One request per line).
- **The PC's own sound is ignored** (`jcc/pcsound.py`): Windows reports how loud everything it plays
  is at each moment. Sound at the microphone that rises and falls in step with that is a video, a
  film or music, not a person, and is dropped before anything is transcribed. While something is
  playing through speakers the microphone can hear, only what is said to JARVIS by name counts, and
  a spoken "yes" needs the name too, so a film cannot give instructions or approve anything.
- **One working window** (`jcc/voice_tools.py`): while it works for you, JARVIS types and clicks only
  in the window it opened, switched to or clicked in, never in "whatever is in front" and never in
  its own window. If that window cannot be brought to the front, nothing is typed at all.
- **Playing things**: `find_videos` reads YouTube's results (no key needed) so JARVIS can pick a video
  and open it; "play ... on YouTube" starts the first one directly. `read_web_page` lists a page's
  links so one of them can be opened.
- **Microphone and speakers**: Windows' default devices unless you choose others under Voice and
  assistant (each has a test button). The choice is kept by the device's name and applies
  everywhere: voice chat, dictation, the wake word (JARVIS records the chosen microphone and
  hands the sound to the recogniser through a private pipe) and JARVIS's voice and sounds. The
  natural voices of Edge can only play on the Windows default, so on chosen speakers the
  built-in voice is Windows' own, made on this PC (`speech.LocalVoice`); JARVIS's own voice and an
  ElevenLabs voice play on any speakers. If a chosen device is unplugged, the Windows default carries on until it is back.
- **Dictation**: the microphone button writes what you say into the message box.
- **Recordings**: attach an audio or video file (up to 25 MB) and it is written out as text.
- **Acting on the PC** (`jcc/voice_tools.py`): open apps, files and websites; switch windows;
  press buttons and fill boxes by name through Windows' accessibility layer (`jcc/uia.py`), or
  by looking at the screen; type and press keys; run PowerShell; find, read and write files;
  timers and reminders; volume and brightness; weather; read a web page; notes and things to
  remember; create projects and hand building to the coding agents; send email; make pictures.
- **Email**: connect your address with an app password (Settings, Email) and
  messages are sent directly after your yes. Otherwise a draft is opened in your mail app.
- **Assistants**: give JARVIS other roles with their own name, instructions, model and voice.
- **Memory**: "remember that..." is kept in the note `System/JARVIS Memory`, which you can edit.
- **Learning** (`/learned`, or Settings, Learning; `jcc/improve.py`): JARVIS gets better from being used, with no extra AI request.
  Correct it ("no, in the Spotify app") and, once that worked, the correction goes along with later requests like it (at most two, and one
  that keeps not helping is dropped). Ask three times in the same words to open an app or a page, or to play something, and it is done at
  once without an AI; correct it and that shortcut is gone. When the quick model needs correcting often for one kind of request, that kind
  starts on Claude Sonnet, and the quick model is tried again after a month. Nothing is learned from a phone, from talk that was not
  plainly said to JARVIS, or from attachments. It is kept only on this computer (`learned/learned.sqlite3` in the state folder), never in cloud memory, Hindsight, the vault or its backup.
  When a request looks like one you corrected, that correction does go to the AI that answers it, as part of the message. The page shows
  everything; change it, forget it, or switch learning off there. Deleting a chat deletes what was learned in it.
- **Deep research** (chat bar options): several web searches and a report with sources.
- **Pictures**: made with the free Pollinations service; the description is sent to it.
- **Your own connectors**: put MCP servers in `%LOCALAPPDATA%\JarvisCommand\connectors.json`
  (`{"mcpServers": {...}}`). Their tools go through the same approval rules.
- **Phone app** (`/phone`, `jcc/phone_link.py`; the app itself is in `mobile/`): JARVIS for iPhone, iPad and Android. Type `/phone`,
  press **Add a phone**, scan the code with the phone, check that both show the same number, and choose here what that phone
  may do: only chat, or also use this computer. No account or server is needed. The two talk through an encrypted link
  ([iroh](https://www.iroh.computer)), directly when they can and otherwise through a public relay that cannot read what
  passes. The first phone you add makes JARVIS download that link, about 6 MB, and Windows may ask about its firewall; it
  works with either answer. The phone shows this computer's chats, live answers and what waits for your yes, and a yes there
  needs your face, finger or phone code. Money, deleting, installing and permissions are approved only at the computer.
  **With the computer off** the app still works: it answers by itself with a free Gemini or Groq key (or another service's
  key), typed in on the phone or handed over by this computer when you tick it, and messages for the computer wait until it is
  on. Claude and ChatGPT plans work only through the computer. Remove a phone under `/phone` and it can do nothing more here;
  it also erases its copies of this computer's chats and keys the next time it connects. Macs with an Intel processor cannot
  pair a phone. It works away from home over the internet; that was tested between two networks with a test phone, not yet with a
  real phone on mobile data. If an iPhone or iPad says "Unable to Verify App" the first time, press Cancel, check that it is online
  and open JARVIS again. When you talk or dictate in the phone app, Apple's or Google's speech service turns it into text and may
  send the sound to them. Not tested yet: a real iPhone, talking on the phone, the camera scan on iPhone and iPad, and ChatGPT
  through the phone.
- **Other apps on the phone**: in a chat answered on the phone, ask for a message, a call, an email, a route, a ride, music, a
  video or a search, and JARVIS puts a button under its answer that opens the right app with things filled in. You press send or
  call yourself. This works on iPhone, iPad and Android, also with the computer off.
- **JARVIS Hands** (Android phones and tablets only; `mobile/hands/`): a small separate app that lets JARVIS tap and type in
  your other apps. Press **My apps** under the message box and say what to do, or begin a message with "On my phone". While your
  computer is connected, the Claude or ChatGPT you use there chooses each step, so no key is needed: it is asked with no tools, gets
  the task and the words on that app's screen, and the computer keeps none of it. While it is not connected, the AI whose key is on
  the phone does it. JARVIS says which one before it opens an app, and these chats stay on the phone,
  as does any other chat from the moment it works an app. ChatGPT is left out when you have written an `AGENTS.md` for all your
  Codex projects, because Codex would send that along. Install `JARVIS-Hands.apk`, open it, read what it asks for, and turn it on yourself.
  It uses Android's accessibility service, which could read and press anything, so its rules are built into that app and not left
  to the AI: it asks before it uses an app and before anything is sent, posted or called; it never pays, deletes, installs, signs
  in or fills in passwords; banking, payment and password apps and the phone's settings are off limits; and a Stop button is on
  the screen the whole time. Only the
  JARVIS phone app, signed with the same key, can use it. Play Protect may offer to scan it first. If your phone does not allow
  it, leave it: everything else works without it. If a payment app does not open while it is on, turn it off in JARVIS under
  Settings, Apps on this phone, or in JARVIS Hands itself. An iPhone or iPad does not let one app work another.
- **What a phone does not get** from JARVIS's own search and note tools: notes under `Private/`, and notes with `private: true` or `cloud_sync: false` in their header.
  A chat in which JARVIS used such a note is shown on the phone only up to that answer, and what is saved from it (facts, quick
  notes, reminders, timers, Markdown files) stays on this computer too: facts and notes go to `System/JARVIS Memory (this
  computer)` and `Notes/Quick notes (this computer)`. What this cannot do:
  - JARVIS notices such a note when it opens or finds it with its own tools. It does not notice when the words come in through
    a command it ran, a picture of the screen, or a file you attached. Commands and coding agents can see any file you can.
  - Chats from before this version are recognised only when a coding agent's report names the note.
  - A note you mark just now counts for its whole project after about half a minute.
  - Only Markdown files can be marked. A text file or a spreadsheet written from such a chat can be opened from a phone that may
    use this computer; JARVIS tells you when it writes one. Names of projects, and files that coding agents write, are not marked.
  - At the computer JARVIS looks such facts up when it needs them, so it may miss one. With looking up memories switched off, it does
    not use them.
  - A request from a phone gets nothing from a Hindsight memory server.
- **Phone page** (the older way, `jcc/phone.py`; for those who already set it up): chat with JARVIS from your phone, from anywhere, on
  mobile data too. It runs in two free accounts of your own, never the JARVIS project's: a relay in
  your own Supabase project, where messages stay for up to 7 days, and the phone page on your own
  Cloudflare account. Type `/phone`, paste a Supabase access token and a Cloudflare API token made
  from the "Edit Cloudflare Workers" template, and JARVIS sets up both; a token that can do more
  than that is flagged before it is kept. Then add a phone: open the page on it, add it to the home
  screen, type the pairing code, and say yes on the computer. Each message is signed with a key
  that never leaves that phone, and the computer checks the signature before acting. Phone
  messages run in one careful "Phone" chat that asks before anything is done, leaves out private
  notes and other chats, and never looks at the screen, clicks, types or uses the clipboard;
  commands, coding agents, spending and deleting are approved only at the computer. Optional
  laptop-off answers: switch on one of your own AI keys and a smaller assistant answers while the
  computer is off (that service then reads those messages). Notifications only say that there is
  something new. **Remove everything** deletes what the relay holds, the page and every pairing.
- **Light mode**: fewer particles, a frame cap, one AI session and no spare. It switches on by
  itself on PCs with about 8 GB of memory or no graphics card.

Screens the assistant looks at are sent to Anthropic through your Claude subscription, like any
other message. Speech goes to Groq (or OpenAI) to be transcribed and replies go to ElevenLabs to
be spoken, when those are in use. The older step-by-step control panel (Gemini) remains under the
expert tools.

### When an AI reaches its usage limit

- The chat says so and when the limit resets, and keeps what you asked. Anything you send meanwhile waits behind it, in the
  order you sent it. At the reset JARVIS carries on by itself, also after JARVIS was closed or the computer slept: then it
  carries on when both are back.
- **Try now** tries at once, **Cancel** drops what waits, and **Use another AI** moves the chat to one that is ready now.
- **Before the limit:** where the AI's maker says how much is left (Claude and ChatGPT do), JARVIS tells you once when about
  15% of an allowance remains: when it resets, and what will happen if it runs out first.
- **Another AI standing in** is given what was said in the chat so far, and when the first AI can answer again it is told
  what was said while it was away. The chat says so with one line: "Claude Haiku is available again and answered this."
- **Your own order:** Settings, AI models & accounts, "When an AI runs out" lists your connected AIs; move them up or down to
  say who takes over first. The AI you chose for a request always comes first, with its own models. When only a less
  capable AI is free, JARVIS asks whether to switch or wait, unless you turn on **Let a weaker AI carry on without asking
  first** there (off unless you choose it).
- **A chat that holds what stays on this computer** (it used a note that is kept here) is never moved to another AI on the
  internet: only the AI you chose for it, or one that runs on this computer, answers in it. Otherwise it waits. When you pick
  another AI on the internet for such a chat yourself, JARVIS asks once before it is sent the earlier messages; without a yes,
  nothing is sent. This is about answers in the chat: a coding job you start from it, and a message with a picture or a
  document, still give the chat to the AI that does the job.
- What was already done is not done again. A step that sends, deletes, buys or pays is never repeated by itself, and a yes you
  gave before the limit does not count after it: JARVIS asks again.
- To keep it from starting by itself, turn off **Carry on by itself after a usage limit** in Settings, AI models & accounts.
  JARVIS then says when the AI is available again and you press **Try again**; what already waited has a **Continue** button.
  Coding jobs always wait for the reset and keep the work done so far.

### Several accounts of one AI

Settings, AI models & accounts, **Several accounts of one AI** connects more than one account of the same company, such as a
work and a personal Claude account. You choose which one new chats use, and the model menu moves a single chat to another.

- **JARVIS never changes account by itself when one reaches its limit.** The companies' terms forbid using accounts to get
  around a limit, or do not say that it is allowed, and an account used that way can be closed. Each company's rule is linked
  beside its accounts. At a limit the chat waits for the reset, or another company's AI answers. OpenRouter and Cohere allow
  one account for each person, so only one can be connected.
- A chat stays with the account it began with, and the chat says so when you move it. Each account has its own limits.
- Claude and ChatGPT accounts are signed in by Claude Code and Codex themselves, each in a folder of its own on this computer.
  Keys go to the system's key store. JARVIS's own notes and memory are yours and are the same for every account.
- Removing an account signs out of it, or deletes its key, on this computer. Its chats stay, and can be moved to another account.

### What the assistant may do

Every action passes one check in the service before it runs (`jcc/policy.py`); the AI cannot
answer it for you.

- **Never**: typing passwords, card numbers or keys; reading saved passwords, browser profiles
  or JARVIS's own settings; acting on banking, payment, password-manager or Windows-security
  windows; commands that wipe disks, the user folder or Windows security.
- **Private notes and commands.** JARVIS's own file tools never open a note in the `Private` folder, or one with `private: true`
  in its header, for an AI, however its path is written. JARVIS also refuses a command that names such a note or runs in that
  folder. It cannot tell what every command will do, though: one that works a path out by itself, a script, a coding agent or
  a connector you added runs as you and can read what you can read. Keep what no AI may ever reach off this computer.
- **Only after your yes** (in the window or by voice): sending, deleting, installing, shutting
  down, replacing a file, pressing buttons such as Send, Pay, Delete or Agree, typing into a
  command window. "Ask me before anything risky" can be switched off; the rest cannot.
- **Careful mode**: web pages, files, the screen and the clipboard can contain text written to
  trick an AI. Once a chat has read any of these, JARVIS asks before a few more things for the
  rest of that chat. In Auto it then asks before sending, deleting, paying, commands that install
  or download something, and starting a program file or script, but still creates files and runs
  many ordinary commands without asking. With Bypass permissions it asks nothing. A new chat starts clean.
- Things the app does for the assistant (email, timers, memory, coding jobs) are carried out
  from a one-time permit holding exactly what was approved.
- Stop, Esc or Ctrl+Alt+Backspace halts everything at once.

### Fewer steps for the same task (Windows)

Every step the AI takes is a few seconds of its thinking, however quick the click itself is. So:

- **One-key commands are done at once**, with no AI: new tab, close this tab, reopen the closed tab,
  next or previous tab, go back, go forward, reload, scroll down or up, go to the top or bottom.
  The tab and page ones only in a browser; anything longer ("close all other tabs") goes to the AI.
- **`read_window`** gives the AI the whole text of a page, email or document in one step, the part
  scrolled out of view too. Password boxes are left out. (Before, it looked at a picture, scrolled
  and looked again.)
- **`do_steps`** lets the AI send up to six steps in one call. Each still passes the same check as
  when it is done alone, and the rest are dropped the moment one is refused, does not work, or
  brings up another window.

### "Undo that"

Say or type "undo that" (or "put it back") and JARVIS puts back what its own tools changed for you in the last half hour:

- the text a box held before JARVIS filled it, and a tick box it ticked or cleared;
- what was on the clipboard before JARVIS copied something;
- the volume and the brightness;
- a file JARVIS wrote: its earlier words, or no file if there was none.

"Undo all of that" puts back every such step of your last request. Each thing is checked first: if you have changed it
since JARVIS left it, it is not touched, and JARVIS says so.

**What cannot be undone**, and JARVIS says this instead of pretending: anything sent, submitted, published, paid for or
deleted; a button that was pressed; a command that was run. (A closed browser tab comes back with "reopen that tab".)

What is kept for this (earlier text of boxes, earlier clipboard) stays on this computer in JARVIS's own data, never
includes a password box or anything that looks like a password or key, is dropped after half an hour, and goes when its
chat is deleted. It is not in the file for moving to a new computer, and a phone can neither see it nor ask for an undo.

### Live mode (Windows and Mac, off until you turn it on)

With live mode on, JARVIS itself keeps reading the window in front, on this computer
(`jcc/liveview.py`): its buttons, boxes and links by name. A request about that window ("click the
first link", "fill in this form") then goes to the AI with that list already attached (the whole list
once, afterwards only what changed), and each thing the AI does there comes back with what changed.
So the AI acts at once instead of spending a round asking what the window shows.

- **Turn it on or off** by saying or typing "live mode on" / "live mode off" ("stop watching my
  screen" works too), or in Settings > Assistant. While it is on, a small sign at the top of the
  screen says "JARVIS Live". It is never switched on by something JARVIS merely overheard, and it
  looks at nothing while no JARVIS window is open.
- **What leaves the computer:** the names of the controls in the window in front, with a request
  about that window, to the AI you use. Not the window's text, not pictures, and nothing with
  other requests. With the AI on this computer, nothing leaves it. A private window (banking,
  payment, passwords, sign-in), a note that is marked private or is in the vault's Private folder,
  and password boxes are never read. A request from the phone never gets the screen.
- **A chat that has been given the window is careful from then on**, exactly as when the AI looks
  at the screen itself: JARVIS asks before a few more things in that chat.
- **It works with every AI that can use JARVIS's tools.** A small AI on this computer gets a shorter
  list. An AI that only searches and answers is not sent the screen, and cannot act on it.
- **"Press Save"**: when exactly one button in the window has that name and pressing it needs no
  question, JARVIS presses it itself, with no AI. Anything that sends, deletes or pays, a name that
  fits two buttons, and every press in Manual mode still go the usual way.
- **Several plain steps in a row** work the same way when each one names its control as the
  window names it: "type walnut bowl in Search the shop and press Search", "set Quantity to 3, then
  press Add to basket", "choose Express delivery". JARVIS checks every step before it does the
  first (exactly one box, option or button of that name, nothing that needs a question), looks at
  the window again before each next one, and stops if the window is no longer as expected: the AI
  then finishes the request and is told what was already done. On the test page these took 0.1 to
  0.4 seconds, against 3 to 10 seconds for the same thing through an AI. A request in your own
  words ("add three of them to the basket") still goes to the AI, and takes as long as before. A
  tick box is always left to the AI, and so is a request from the phone or one merely overheard.
- **What it gains, measured** on a test page with the real services: a form of four fields took
  Claude 7 to 10 seconds without live mode and about 6 with it. With ChatGPT the difference was
  inside the run-to-run spread. A request that was already one step (press one button, read a page)
  is no faster. A new task of many steps still takes the AI's own thinking for each step.
- **What it costs:** about 1% of one processor core on an ordinary page. A window that is slow to
  list (a page of thousands of links) is read more rarely, at most once in ten times as long as the
  reading takes.

### On your screen while it works (Windows)

While the assistant works in another app, JARVIS shows it on the screen itself (`jcc/overlay.py`):

- **A line at the bottom of the screen** names each step ("Pressing “Save”") from the first step
  of a request until the request is over. What is typed is never shown there.
- **A ring opens where it clicks**, and the pointer glides there instead of jumping, so a click
  can be followed.
- **"Show me"**: ask where something is or how to do it yourself ("where do I turn on dark
  mode?", "show me how") and JARVIS draws a ring round the button or box, with a note of a few
  words, and presses nothing. The ring goes when you click it, press Esc twice, or after half a
  minute.
- **Your hand comes first.** If you are moving the mouse or holding a button, JARVIS waits until
  you let go before it clicks, types or presses a key. If you keep the mouse, it does nothing
  and says so.
- **Esc twice** (within a second) stops the request while that line shows. Only your own key
  presses count, and the key still reaches the app you are in.

These windows let every click through, never take the keyboard, and are left out of the pictures
of the screen that the assistant is shown. **Settings > Assistant** has "Show what JARVIS is
doing in other apps" and "Speed in other apps" (Easy to follow, Balanced, Fastest).
JARVIS looks at the screen one picture at a time, so it is slower than your own hand.

### Panels while you talk

In Talk, things come up as panels beside JARVIS's figure and the conversation carries on: it still
listens, speaks and shows its words. The figure moves to the bottom right corner while a panel is up
and goes back to the middle when the last one is put away.

- **What comes up**: the weather ("pull up the weather in Pune"; it remembers the town), your day
  ("pull up my calendar": reminders and timers on this computer, and today's events from an account you
  connected), a coding job as it works ("build me a ..."), anything JARVIS made (a page, a document, a
  chart, slides), pictures it makes, and a 3D shape ("show me a 3D knot").
- **Changing them**: "make that bigger", "smaller", "put that away", "put it all away", "bring back the
  weather". "That" is the panel you used last. Drag a panel by its header, double-click the header to
  make it bigger, and press Esc to put panels away (Esc stops JARVIS first while it speaks or works).
- Four fit at once. A fifth takes the place of the oldest, but never of a coding job that is still
  running or, while there is another, of a panel you moved. In a narrow window they are in one column.
- They are put away when you leave Talk. Outside Talk the same things open in the side panel or the chat.

### Any app as a panel (Windows)

Say or type "open Spotify as a panel", or "pull up Notepad". JARVIS opens the app, or takes the window
that is already open, and holds it in a panel. It is the app's real window: click, type and scroll in it as
always. "Open Spotify" without "as a panel" still opens it normally.

- **Changing it**: "make it bigger", "smaller", "put it away" and "bring it back", as with the other panels. Made
  big in a wide window, the app gets the whole height and JARVIS stands beside it.
- **Getting the window back**: press **Give window back** or say "give Spotify back". Putting the panel away, leaving
  Talk or quitting JARVIS gives it back too, at its own place and size. JARVIS never closes the app. If JARVIS
  stops unexpectedly, the window stays open with everything in it, and JARVIS puts it back in its place at once or the
  next time it starts.
- **When you do not see it**: the app goes behind JARVIS while something of JARVIS's needs the room, such as a
  question or Settings, and while you drag its panel. Of two panels that overlap, only the one on top shows its app.
- **Closing the app** with its own X works as always, with its own question about saving. The panel then goes away.
- **What cannot be held**: an app that runs as administrator, one that cannot be made small enough, and one whose
  window does not appear in time. It then opens in its own window and JARVIS says why.
- It needs JARVIS's own window, and it cannot be asked for from the phone. On a Mac the app opens beside JARVIS.

**Which app "this" is.** When you click JARVIS and say "press Save" or "what does this window say", it means the app
you used last, whichever lies on top. If JARVIS cannot tell which of two apps you mean, it asks and does nothing.

### The camera

Say "open the camera" in Talk and the live picture opens in JARVIS's window, nearly as large as the
window, with the figure in the corner. Then ask: "what's this?", "highlight the mug", "highlight everything
on my desk", "take the boxes off except the mug", "close the camera". A box follows its thing while it moves.
When the thing is gone or moves too fast, its box goes too, and the panel says so; ask again to have it
found again. The panel can be made smaller, dragged and closed like the others, and other panels open on top
of it. With more than one camera, choose which in the panel's header; Mirror turns the picture round.

- **When a picture leaves this computer**: only when you ask something about what the camera sees. Then one
  still goes to the AI you use, as a picture of the screen does. Following the boxes happens on this
  computer. JARVIS keeps no stills, but the AI provider's own rules apply to what it was sent.
- **When it is on**: only after you asked. A red dot and "On" are in its header the whole time. It goes off when you
  close the panel or leave Talk, when JARVIS's window is minimised or closed to the tray, and when the computer
  is locked or goes to sleep. It does not come back on by itself.
- If a web page, an email or a file may be behind the request, JARVIS asks you before turning it on.
- It does not say who a person is: a person is only "a person".
- It needs JARVIS's own window, and an AI that can look at pictures. It cannot be opened from the phone.

### Answers and emails on a card

Ask about what is on your screen from any app ("how could I checkmate this guy in one move?", "what does
this mean?") and the answer comes on a card: your question, the short answer, then the working. It is in the
chat or in Talk when JARVIS is in front, and otherwise in the capsule over the app you are in. "This" is the
app you were in, never JARVIS itself. **Open answer** shows the whole answer in JARVIS's window.

- **Question sheets**: "do my homework for me" reads every question in the window, also those scrolled out
  of view where the app lets its text be read, and answers them by number with short working. It says which ones it could
  not read or is unsure of. It fills in and submits nothing unless you ask.
- **Emails**: "write an email to my boss saying I'm sick" makes a draft. Change the address, subject and
  message on the card, copy any of them, or say what to change ("make it shorter"). Nothing is sent until you
  press **Send** or say "send it", and what goes is exactly what the card shows. When JARVIS does not know
  the address it leaves it empty; with several accounts you choose which one sends. **Discard** deletes the draft.
- Type in the card, or hold the Talk shortcut, to go on in the same conversation. The card takes the keyboard only when
  you click it. ✕ puts it away (Esc too, once you have clicked it); a draft stays in JARVIS until it is sent or discarded.
  An answer leaves the screen by itself after ten minutes.

### Get everything ready

Say "get everything ready" and JARVIS opens your apps one after another, puts each in its place and says
how it went. It opens only what you chose: the first time, it asks. Pick from the apps on this computer, or add
a website, a Spotify playlist's link or one of your JARVIS projects (its folder), up to twelve, and
choose the order, the place (left half, right half, full screen, behind the others, or where it opens)
and the screen. An app that is already open is moved, not opened twice. One that is missing or does not open
is said, and the rest carry on. "Stop" opens no more.

Change the list by voice ("add Discord to my ready list", "take Discord off the list"), with `/ready`, or
under Settings, This computer. It is kept on this computer only. One window can be placed too: "put
Spotify on the left half", "make this full screen", "put that behind the others". Windows and macOS only;
some windows have a fixed size, or run as administrator, and will not go; JARVIS says so.

### Send feedback

Type `/feedback`, or choose **Send feedback** in the account menu, to report a problem or send an idea to the maker of
JARVIS. No account is needed. The box lists what goes along: your message, your e-mail address if you typed one, and
JARVIS's version and your system, which you can untick. Never chats, notes, files or logs. Nothing is sent before you
press **Send**. It goes by e-mail through Web3Forms and is not made public.

### Side panel

- **Files**: browse a project as a tree, create a file, edit and save it (Ctrl+S), preview a web
  page, or add a file to your message. Saving refuses hidden, credential and private files, and
  any file whose contents were shown masked. In a chat, too, JARVIS does not rewrite a file that contains something like a
  password or key. Asking in the chat with Build also creates and edits
  files, in a separate branch copy that is checked before it is merged.
- **Terminal**: a real PowerShell console (Windows pseudo-console plus the bundled xterm.js,
  MIT licence, `jcc/static/vendor`). Interactive and full-screen programs work.
- **Browser**: a real browser. A hidden Edge (or Chrome) with its own profile loads the page and
  its live picture is shown in the panel, so sites cannot refuse to be embedded. Cookies and
  sign-ins persist. JARVIS offers to save a sign-in when you submit one; saved sign-ins are kept
  in Windows Credential Manager and filled only when you press Fill sign-in. While the panel is
  open, the page you are on is sent with your next message; the chip in the chat bar shows this
  and its ✕ leaves the page out. Sign-in, banking and payment pages are never sent automatically.
  It has tabs, plays sound, saves downloads to `Downloads\JARVIS`, lets pages ask you for a file,
  and goes full screen for videos (or with the full-screen button).
- **Preview**: code or a web page from a reply, run in a sealed frame.
- **Computer**: optional and off by default. When switched on, JARVIS can click and type to carry
  out one task you give it. By default each step waits for your OK. It refuses tasks and windows
  that involve sign-ins, payments, banking or trading, never types passwords, stops after 30
  steps or 10 minutes, and stops at once with the Stop button or Ctrl+Alt+Backspace. A picture
  of your screen is sent to the free Gemini model for each step.

### Desktop helper

`jcc.tray` adds a tray icon (click to open JARVIS) and shortcuts that work from anywhere:

| Shortcut | What it does |
|---|---|
| Ctrl+Alt+J | Open JARVIS |
| Ctrl+Alt+Space | Start talking to JARVIS (the window does not need to be in front) |
| Ctrl+Alt+D | Dictate: speak, and the words are typed where your cursor is. Press again, or pause, to finish |
| Ctrl+Alt+Backspace | Emergency stop for anything JARVIS is doing on the PC |
| Esc, Esc | Stop the request the assistant is working on in another app (while its line shows at the bottom of the screen) |

The first three can be changed or switched off in Settings, Make it yours, Shortcuts. The emergency stop always stays the same.
Switch the icon or all the shortcuts off under `[desktop]` in `config/local.toml`.

### Updating the installed app

`python scripts/deploy.py` copies this commit to the installed app: it saves the installed copy
to a zip first, refuses while coding jobs run, restarts JARVIS, checks the new version answers
and puts the saved copy back if it does not. `--check` only shows what would change and
`--rollback` restores the last saved copy.

### How the app protects itself

- The service listens on this computer only, refuses other host names (DNS rebinding) and needs a
  per-launch token on every request. The window page, which carries that token, is only given to
  programs of the same account of the computer.
- Scripts run only from the app's own files or with a per-load code; previews of generated
  pages run in a sealed page of their own.
- The built-in browser is driven over a private pipe, so it opens no network port. Saved
  sign-ins are kept in Windows Credential Manager and offered only on protected (https) pages.
- Keys live only in environment variables or Windows Credential Manager. They are never written
  to the vault, receipts, logs or chats, and are masked if they appear in any text.

## Included

- Clean chat-first interface, project creation, project-linked chats and imported conversations.
- Python, static website and Node.js starters with Git and checks. Node.js must already be installed.
- Automatic coding-agent selection between Claude Code and GPT / Codex. Gemini CLI is excluded.
- Model selection by task complexity, live allowance checks and a five-percent reserve.
- Model-specific fallback, provider-wide fallback, preserved edits, checkpoints and queued retries.
- Bounded attempts to repair failing checks, with branch retention if no attempt passes.
- Restart recovery for interrupted jobs. Jobs on the same project run serially.
- Markdown notes as durable chat, project-memory, history and job-result storage.
- Import of Claude / ChatGPT JSON or ZIP exports. Full exported records are retained as reference.
- Optional local browser extension to capture conversations opened on the two websites.

## The reviewer

After a coding job builds or changes a web page and its checks have passed, JARVIS opens the page and uses it the way a
person would: it does what the page is for, then what people really do (leaves fields empty, types odd things, reloads,
goes back, looks at it on a phone). Every problem it thinks it saw is done again from the start, and only what happens
again is reported, beside the finished job. "See what the reviewer tried" shows each problem with how to see it and a
picture, and "Fix the selected with JARVIS" sends the ones you tick to be fixed. In Projects the manager reads the same
report before it accepts the work. Problems do not stop a change from going into the project; Undo takes it out again.

`/review` tries any project when you ask, and holds the switch for doing it after every job.

- It uses a browser of its own with an empty profile, deleted afterwards. That browser reaches the page, and public
  script and font libraries; everything else is refused, this computer's other programs included. So it cannot send,
  buy or change anything outside the page. What a page would do with outside services is listed as not tested.
- It opens web pages, including ones a project has already built into `dist`, `build` or `out`. It does not start
  programs or servers, because what they do could not be kept inside the test: it says "not tried" instead.
- An AI you have connected (Claude or ChatGPT) decides what to try. It is sent the request, the page's text and pictures
  of it, not the code, and this counts towards your usage like any other work: usually a few minutes for each review.
- Windows only for now.

## Default coding choices

| Task | First choice | Fallback provider |
|---|---|---|
| Small | Codex / GPT-6 Luna | Claude Haiku |
| Normal | Codex / GPT-6.1 Sol | Claude Sonnet |
| Complex | Claude Opus | Codex / GPT-6 Astra |

Fresh provider-reported allowances can change this order. A model-specific context or access limit
tries another configured model; an account-wide limit skips that provider. CLI errors and failing
checks never count as a successful artifact just because a process returned zero.

When an AI runs out of its usage allowance in the middle of a chat or a job, JARVIS carries on with another
connected AI that is as able (Claude Opus to GPT-6.2 Astra or Grok 4.7, for example) and says so once. If only a
less able one is connected, it asks first: switch to it, or wait until the allowance resets. With no answer it waits,
and picks the task up by itself at the reset. A choice holds for that chat until the reset. Which models count as
equals is one list at the top of `jcc/failover.py`.

## Memory and project behavior

Chats are under `Conversations/`. Project requirements live in `Projects/<key>/Memory.md` and
completed job notes in `Projects/<key>/Jobs/`. The app retrieves bounded recent chat history and
project memory; it does not send your whole archive to every model. Explicit wikilinks attach
other non-private notes. Content in imported histories and checkpoints is untrusted reference.

**Private notes:** JARVIS's own search and note tools leave out notes in a `Private` folder or marked `private: true`. That is
not a wall: commands and coding agents it runs can see any file you can, and so could pass on what such a note says. Keep what no
AI may ever see outside the folders of this Windows or Mac account.

New projects live under `%LOCALAPPDATA%\JarvisCommand\projects`. Their registry is
`%LOCALAPPDATA%\JarvisCommand\projects.json`. Existing configured projects remain supported.
Coding happens in separate branch copies under the jobs folder. Local merge requires passing
checks, an unchanged clean base branch, and no protected-file changes. Nothing is pushed or deployed.
Tests and checks execute project code; branch copies are not a complete security boundary.

Claude's normal tool permission rules and Codex workspace-write are retained. Codex does not
isolate all file reads. Environment credentials and parent agent-session tool connections are
removed from coding jobs. No bypass-permission flags are used. Agent skill/plugin installation
is forbidden inside unattended job prompts.

## Moving to another computer

1. On the computer you use now: Settings, Chats & memory, **Save a file to move** (or type `/move`). Choose a USB drive or a
   folder of your own cloud storage. JARVIS saves one protected file there, reads it back to be sure it is whole, and shows a code.
2. On the other computer: install JARVIS and choose **I'm moving from another computer** on the first screen (or `/move` later).
   Pick the file and type the code. JARVIS shows what is in the file, and brings it in when you say so.

It works between Windows and Mac. Your chats, notes, what JARVIS remembers and learned, projects' chats, settings, look, skills, the holograms you made,
commands, reminders, routines, and the pages and pictures it made come along. Nothing changes on the old computer, and nothing on
the new one is replaced: a note that is different on both is kept twice. Bringing in the same file again adds nothing twice.

- **The code** is the only way into the file. JARVIS does not keep it. If you lose it, save a new file from the old computer.
- **Private notes**, notes kept on their computer, and chats that used them stay behind unless you tick that box, on both computers.
- **Never in the file:** sign-ins, keys, your learned voice, paired phones. The new computer lists what to sign in to again.
- **Not carried:** the project folders themselves (copy those over yourself, then add them again) and files over 200 MB.
- **What JARVIS may do** is not carried either: routines arrive paused, automatic steps and skills switched off, and how much it asks
  stays as it is on the new computer.
- Only bring in a file you made yourself. It cannot run anything, but JARVIS would remember what is in it.

## Usage display

Both saved account logins are reused. Read-only CLI control calls fetch allowances every five
minutes, without running a model prompt. The UI shows remaining percentage, reset times and last
reading time. Codex readings cover Codex allowance on ChatGPT, not every ChatGPT web-chat model.
These services do not provide an exact subscription-wide raw-token balance. Failed reads remain
explicitly unavailable or stale. Provider sign-ins may eventually expire or be revoked.

[Codex account-limit protocol](https://learn.chatgpt.com/docs/app-server),
[Claude usage fields](https://code.claude.com/docs/en/statusline).
The Claude control-call usage interface is version-dependent; it was verified locally during setup.

## Website history sync — one-time setup

JARVIS chats save immediately with no extra setup. For chats opened on ChatGPT or Claude websites,
open **Browser sync setup** in Settings → Memory & sync and follow `browser-sync/README.md`. Load the local
extension and pair it once with **Copy browser pairing code**. The pairing persists across restarts.
The extension is unpacked and not store-reviewed. It reads visible messages on those two sites,
stores a bounded offline queue and sends only to the local JARVIS service. It does not read cookies
or passwords. It is not automatically installed or silently granted access.

It captures saved conversations while open in that browser. It does not crawl all account history,
cover other devices, or reconstruct hidden messages and attachments. Import full account exports
for historical coverage. The app's file picker accepts JSON/ZIP; the watched import folder is
`%LOCALAPPDATA%\JarvisCommand\imports`. Download manifests are not conversation data.

## Startup and installation

To install JARVIS on Windows or a Mac, see [docs/INSTALL.md](INSTALL.md). The installers set up
the notes vault with `python -m jcc.firstrun`, which you can also run yourself from source.

Running from source on Windows, `scripts/install-desktop.ps1` creates Desktop and Start menu
shortcuts for the folder it is in, and `scripts/install-autostart.ps1` adds one Startup shortcut
that launches the background service hidden, without an app window. Remove that shortcut from the
Windows Startup folder to disable automatic launch. Existing sign-ins are left untouched.
The older `Open JARVIS.cmd` remains compatible but is no longer needed for normal use.

Read the in-vault `System/JARVIS Guide.md` for the user guide.

## Verification

`python -m unittest discover -s tests -t .`

The suite uses fake agents and disposable Git projects to test routing, persistence, permissions,
project creation, imports, quota-based selection, model/provider handoff, checks and merge gates.
Live account and file-creation checks are separate. A passing fake-agent suite alone does not
prove that every provider/model is available or that real subscription exhaustion was exercised.
