# JARVIS

**A free, open source AI assistant for Windows and Mac that you talk to or type to.** It opens apps, finds and writes
files, fills in forms, answers questions, and has Claude Code or Codex build software for you. It asks before anything
is sent, deleted or paid for. Use the AI you already have: ChatGPT, Claude, Gemini, or a local model with nothing to pay.

**[Download for Windows](https://github.com/Vihan-2008/jarvis/releases/latest/download/JARVIS-Setup.exe)** · **[Download for Mac](https://github.com/Vihan-2008/jarvis/releases/latest/download/JARVIS.dmg)** · [Website](https://vihan-2008.github.io/jarvis/) · [All downloads](https://github.com/Vihan-2008/jarvis/releases/latest) · [Send feedback](https://vihan-2008.github.io/jarvis/feedback.html)

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/home-light.png">
  <img src="docs/images/home.png" alt="JARVIS's window: a message box under the hologram, which hangs in space">
</picture>

## Quickstart: from download to your first command

No terminal, no Python and no account needed.

1. **Download** the installer for your computer: [Windows](https://github.com/Vihan-2008/jarvis/releases/latest/download/JARVIS-Setup.exe) or [Mac](https://github.com/Vihan-2008/jarvis/releases/latest/download/JARVIS.dmg).
2. **Install it.**
   - **Windows:** open `JARVIS-Setup.exe`. If Windows says "Windows protected your PC", click **More info**, then
     **Run anyway** (JARVIS is not signed with a paid certificate yet). It installs in under a minute, asks nothing,
     and opens JARVIS.
   - **Mac:** open `JARVIS.dmg` and double-click **Install JARVIS**. If macOS says it was not opened, click **Done**,
     open **System Settings › Privacy & Security**, click **Open Anyway** beside "Install JARVIS" and confirm. It asks
     nothing else, and opens JARVIS when it is installed.
3. **Give it your first command:** type `open calculator` and press Enter. The Calculator opens.

The first time, JARVIS asks a few things, one at a time, and any of them can be skipped:

1. **Which AI answers you.** Sign in with ChatGPT (a free account works) or Claude (a paid plan), or paste a free Gemini
   key. The sign-in page opens in your browser, and JARVIS carries on by itself when you are done. Questions, writing and
   building things need an AI; opening apps, timers and sums do not.
2. **Whether you want to talk to it.** Turn on the microphone, say "Hey JARVIS", and it tells you that it heard you.
3. **On a Mac, whether it may press buttons for you.** JARVIS opens the right settings page and notices the switch.

Then it offers a first thing to try. Type `/setup` to see all of it again.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/getting-started-light.png">
  <img src="docs/images/getting-started.png" alt="JARVIS's first setup screen: which AI should answer you">
</picture>

**Uninstall:** in JARVIS, **Settings › Advanced › Uninstall JARVIS** (on Windows also **Settings › Apps › JARVIS**).
Your notes are kept unless you choose to delete them.

## What it does

- **Talk to it.** "Hey JARVIS", then say what you want. It can be interrupted, and it tells its own voice from yours.
- **It does things on your PC.** Opens apps and pages, finds and writes files, runs commands, fills in forms.
  How much it asks is a mode: **Auto** (the usual: it asks only before sending, deleting or
  paying), **Manual**, **Accept edits**, **Plan** and **Bypass permissions** (it asks nothing; what it never does,
  such as typing passwords or card numbers, stays off).
  When it does ask, the question is a card at the end of the chat with its answers on it, and the work carries on.
- **Give it a prompt and it does the rest.** The chat you ask in becomes the project's **Master** chat, with one
  checklist of everything it set going (each line opens to its progress). Each piece of work gets a chat of its own,
  named after what it does, under the Master in the sidebar. Jobs run for Claude Code or Codex in their own copy of
  your project (a git worktree), four at a time; when the project's checks pass, the change goes in by itself, with
  Undo, and there is no time limit. In Manual mode a change waits for you to keep it.
- **Sign in with your own account:** Settings, AI models & accounts signs in to Claude (Claude Code)
  and ChatGPT (Codex) with your subscriptions. API keys for other services are still there.
  Connect more than one account of the same AI, such as work and personal, and choose which one each chat uses.
- **It carries on after a usage limit.** The chat says when the limit resets, keeps what you asked in order, and continues
  by itself then, also after a restart. You can cancel, or use another AI now. JARVIS does not switch between accounts of
  the same AI to get around a limit: the companies' terms forbid it, or do not say it is allowed.
- **Everything else is a /command, answered in the chat.** Type `/` for two lists: Features (`/work`, `/mode`,
  `/status`, `/projects`, `/undo`, `/folder`, `/dryrun`, `/checklist`, `/context`, `/compare`, `/court`, `/pair`,
  `/security`, `/routines`, `/agents`, `/setup`, `/advisor`...) and Skills, plugins & mods. `/advisor` works as in
  Claude Code: a stronger model (Opus, Fable or Sonnet) that coding jobs consult at hard moments. Each answers in the chat, the Court and the
  security check included; only Files, Terminal and Browser sit beside it. Projects can be opened in Explorer or Finder, and deleted
  (their folder goes to the Recycle Bin only if you tick the box).
- **It tries what it builds.** After building web pages, JARVIS goes through them the way a person would, repeats each
  problem before reporting it, and fixes the ones you tick. `/review` does it on request. It does
  not start programs or servers.
- **Your websites.** Connect WordPress, Shopify, Wix or Squarespace sites with `/sites` (each with a key you create
  there, kept in your system's key store), then just say what to change. Every change is shown first on your own
  computer (a preview at `127.0.0.1`, beside what is on the site now) and goes online only when you press Publish.
  JARVIS reaches only the sites you connected. What each platform's API allows: WordPress posts and pages, Shopify
  products and pages, new Wix blog posts, and Squarespace products.
- **Your phone.** An app for iPhone and Android: type `/phone`, scan the code, and carry on your chats from anywhere over an
  encrypted link. With a free AI key it also answers with the computer off.
- **Security check.** Finds the usual holes in a project, has the ones you tick fixed in a copy, shows you the
  change, applies it, and can undo it.
- **Routines.** Things done again and again at the times you choose, each run sent as if you had typed it.
- **Artifacts.** Pages, pictures, diagrams, documents, slides, sheets, charts and whiteboards open beside the chat,
  with every version kept.
- **The Court of JARVIS.** One idea, five stages (grand jury, prosecution, analysts with web research, tribunal,
  executioner), a verdict worked out in code.
- **Your notes are its memory.** It keeps what it learns in its own folder of Markdown notes on your
  computer: your second brain, which you read, search and change in JARVIS (`/notes`). Coming from Obsidian? One button
  copies your notes over, private ones left out; or let JARVIS use your Obsidian vault instead.
- **It gets better as you use it.** Correct JARVIS once and it knows next time; ask for the same thing three times and it
  becomes a shortcut. What it learns is kept only on your computer. When a new request
  looks like one you corrected, that correction is sent along with it to the AI that answers. See, change or erase it
  with `/learned`.

Every feature is described in [the guide](docs/GUIDE.md). From version 0.1.4 on, JARVIS updates itself: it installs only
releases signed by its maker, and goes back to the version you had if a new one does not start (see
[docs/INSTALL.md](docs/INSTALL.md#updates)).

### Step by step

- [Control your computer with your voice](https://vihan-2008.github.io/jarvis/voice-control.html): what to say, and what to do when it does not hear you
- [A local AI assistant on your own computer](https://vihan-2008.github.io/jarvis/local-ai.html): the built-in one, Ollama or LM Studio
- [A desktop app for Claude Code and Codex](https://vihan-2008.github.io/jarvis/claude-code-app.html): coding agents that work in a copy of your project
- [Questions](https://vihan-2008.github.io/jarvis/questions.html) and [privacy](https://vihan-2008.github.io/jarvis/privacy.html): what it costs, what leaves your computer, and why Windows warns you

## Other ways to install

| | |
|---|---|
| **Windows** | `JARVIS-Setup.exe` (above), or `JARVIS-windows.zip` from [Releases](https://github.com/Vihan-2008/jarvis/releases/latest) and run `install.ps1`. |
| **macOS** | `JARVIS.dmg` (above), or `JARVIS-mac.zip`: unzip it and double-click **Install JARVIS**. |
| **From source** | `git clone https://github.com/Vihan-2008/jarvis`, then `python -m jcc.firstrun` and `python -m jcc.desktop` (Python 3.11 or newer). |

The installers put the app in your user folder (no administrator rights) with a Python of its own, set up the notes
vault, start JARVIS at sign-in only if you turn that on (on Windows: the tray icon's menu) and keep your settings, chats and notes on every update.
Details: [docs/INSTALL.md](docs/INSTALL.md).

### What you need

- Windows 10 or 11, or macOS 12 or newer. Nothing else for the app itself.
- The app's window is its own on Windows, and on macOS 13 or newer. On macOS 12 it opens in Chrome, Edge or Brave.
- For questions and coding: your own Claude or ChatGPT subscription (JARVIS signs in for you in Settings), or API
  keys. For coding jobs, the [Claude Code](https://code.claude.com) and/or Codex command-line tools.
- Optional keys of your own, kept in your system's key store, never in a file: Groq (speech-to-text), ElevenLabs
  (the voice), Gemini and others (see Settings, Connections).

### Windows, macOS, Linux

Everything works on Windows, where the app was built and is used every day. On a Mac it has the same window, the
wake word, an icon in the menu bar, shortcuts that work from any app, dictation into other apps, working in other apps'
windows, step-by-step control, the browser panel and the small capsule that shows what JARVIS is doing. Reading the Outlook app is
Windows-only. The Mac side is run by the automated tests and by a check on a real Mac at GitHub
(`scripts/mac_live_check.py`); it has been installed and opened on a real Mac, not yet used day to day. Linux has the core app (chat, coding agents,
artifacts, routines, security check). The table is in [docs/PLATFORMS.md](docs/PLATFORMS.md).

## How it keeps you safe

- It listens only on `127.0.0.1`, takes its port for itself alone, and answers only its own window (a per-launch
  token; other websites and other host names are refused).
- Keys live in the system key store (Windows Credential Manager, the macOS Keychain) or in environment variables.
  They are stripped from the environment of every coding job and are never written to notes, logs or chats.
- One set of rules decides every action the assistant takes (`jcc/policy.py`). An approval covers exactly the
  action and the details you were shown, once.
- Coding agents work in a copy of your project, never in your real folder, and nothing is merged before its checks
  pass. They are told never to deploy, push, touch servers or handle secrets themselves; a request that mentions
  those waits for your Go ahead, and spending money is never done.
- What it reads from the web, e-mail and notes is treated as information, never as instructions. After reading
  outside content it asks more.
- JARVIS's own search and note tools leave out notes in a `Private` folder or marked `private: true`. That is not a wall:
  commands and coding agents it runs can see any file you can.
- It does not rewrite a file that contains something like a password or key.

Found a hole? See [SECURITY.md](SECURITY.md).

## Tell me what you think

Something wrong, missing, or good? Type `/feedback` in JARVIS or use [the form on the website](https://vihan-2008.github.io/jarvis/feedback.html).
You need no account, you see what is sent, and it is not made public. [GitHub issues](https://github.com/Vihan-2008/jarvis/issues) work too, and are public.

## Working on it

```
python -m unittest discover -s tests -t .     # about 2300 tests, standard library only
node --test tests/*.test.js                   # the window's own tests
```

Comments and test names are plain sentences; see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). Bundled third-party files keep their own licenses (`jcc/static/vendor/`).
JARVIS's own voice is a blend of openly licensed voices and is made by Kyutai's Pocket TTS: credits in `jcc/voice/README.md`.

JARVIS is an independent open-source project. It is not affiliated with, or endorsed by, any company; the name is
only the app's name.
