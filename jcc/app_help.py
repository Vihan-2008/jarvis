"""Help with JARVIS itself: how to set up any feature, and where the owner's data goes when it leaves this computer.

The assistant reaches this through the `app_help` tool, on the computer and from the phone app; the phone relay keeps a
copy (jcc/phone.py context_pack) so it can answer these questions with the laptop off too.

DATA_MAP is the plain truth about every place JARVIS sends data, including the gaps the 2026-11-28 audit found. The
test tests/test_app_help.py fails when a new outside address appears in jcc/ without being listed here, so the map
cannot quietly fall behind the code.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
GUIDES = ("GUIDE.md", "INSTALL.md", "PLATFORMS.md")
MOST = 6000                      # how much one answer may hold

# Every place JARVIS sends data. `hosts` are the fixed addresses in jcc/ that belong to the entry (the test checks them);
# addresses made at run time (the owner's own Supabase project, their phone page, their website) are named in `where`.
DATA_MAP: list[dict] = [
    {"key": "claude", "name": "The Claude brain", "where": "Anthropic, including Anthropic's web search",
     "what": "Each message you send, the last 40 things JARVIS remembers about you, the names of your installed apps, a short "
             "summary of your screen, attached files (with passwords and keys blanked out), the last few chat messages, and "
             "what tools found: screenshots, files JARVIS read, the clipboard, mail and connected-account results.",
     "when": "Every reply that Claude gives (the default brain). While JARVIS waits for its first word, it also opens an empty connection to Claude's address and "
             "closes it again, to see whether there is internet.", "off": "Choose another brain in the model chip, or sign out of Claude.",
     "hosts": ("api.anthropic.com",)},
    {"key": "chatgpt", "name": "ChatGPT through Codex", "where": "OpenAI, including its live web search",
     "what": "The same as the Claude brain, plus the last six exchanges.", "when": "When you choose ChatGPT, or when Claude is unavailable. "
             "The same empty connection, to ChatGPT's address, shows whether there is internet.",
     "off": "Choose another brain, or sign out of ChatGPT.", "hosts": ()},
    {"key": "providers", "name": "AI services you connect with a key", "where": "Only the services you connect: OpenAI, Gemini, xAI, "
     "Perplexity, Groq, DeepSeek, Mistral, OpenRouter, Together, Cerebras, Fireworks, Moonshot, Cohere, or an address you give",
     "what": "Your message, the conversation, and up to 1500 characters of what JARVIS remembers. Never screenshots. Perplexity "
             "gets only the question and the date. The AI on this computer, Ollama and LM Studio run here and send nothing.",
     "when": "Only after you connect that service.", "off": "Settings, AI services, Disconnect (the key is deleted).",
     "hosts": ("api.openai.com", "generativelanguage.googleapis.com", "api.x.ai", "api.perplexity.ai", "api.groq.com", "api.deepseek.com",
               "api.mistral.ai", "openrouter.ai", "api.together.xyz", "api.cerebras.ai", "api.fireworks.ai", "api.moonshot.ai", "api.cohere.ai")},
    {"key": "tools", "name": "Tools JARVIS fetches by itself", "where": "GitHub (Git and the AI's program), nodejs.org (Node.js), PyPI (the skill scanner) "
     "and Hugging Face (the AI's model)",
     "what": "Nothing about you: each is an ordinary download of a fixed file, checked before it is used.",
     "when": "Git once an AI that builds software is connected, Node.js when a project needs it (each only if this computer has none), the scanner when you add a skill, and the AI only when you press Download.",
     "off": "Do not use what needs them. The AI is removed again in Settings, AI models.",
     "hosts": ("github.com", "nodejs.org", "pypi.org", "files.pythonhosted.org", "huggingface.co")},
    {"key": "classifier", "name": "Sorting requests, quick answers and the Inbox watcher", "where": "Gemini and Groq",
     "what": "Up to 2000 characters of your request and the notes it links to. Private notes are refused, but a note marked "
             "cloud_sync: false is still sent.",
     "when": "When a request is sorted or answered quickly; the Inbox watcher reads Inbox.md every few seconds and can send its "
             "to-do lines without you doing anything.",
     "off": "Set classifier to none and remove the Gemini and Groq keys.", "gap": "cloud_sync: false is not honoured here.", "hosts": ()},
    {"key": "coding", "name": "Coding jobs, planning and reviews", "where": "Anthropic, OpenAI, Google and xAI, through their command-line tools",
     "what": "The task, the chat, the project's files, its Memory and Recent work notes, linked notes and memory search results. "
             "Notes marked cloud_sync: false are sent. When a page JARVIS built is tried as a user: its text and pictures of it.",
     "when": "When a coding job runs, or you ask for a review.", "off": "Don't start coding jobs, or sign those tools out.", "gap": "cloud_sync: false is not honoured here.",
     "hosts": ()},
    {"key": "prompt_master", "name": "Prompt Master", "where": "Anthropic, then your connected AI services",
     "what": "Your draft and up to 6000 characters of project memory.", "when": "Only when you use it.", "off": "Don't use it.", "hosts": ()},
    {"key": "composio", "name": "Online accounts (Composio)", "where": "Composio, the account you connected, and a helper AI at Anthropic or OpenAI",
     "what": "What you asked for and what the account sends back.", "when": "Only after you connect it. Changes ask you first.",
     "off": "Connections, Online accounts, Disconnect (the key is deleted).",
     "hosts": ("backend.composio.dev", "connect.composio.dev", "dashboard.composio.dev")},
    {"key": "connectors", "name": "Connectors (MCP)", "where": "The service you added, and Anthropic",
     "what": "What the assistant asks the connector and what it answers.", "when": "Only connectors you add, in Claude chats.",
     "off": "Remove the connector.", "hosts": ()},
    {"key": "cloud_memory", "name": "Cloud memory", "where": "Your own Supabase project",
     "what": "Your vault's notes in small pieces, with passwords and keys blanked out, and your memory searches. Private notes are "
             "left out, but notes marked explicit-links-only are kept, and every saved conversation in Conversations/ is uploaded "
             "(JARVIS chats, ChatGPT and Claude website captures, Claude Code and Codex transcripts, saved web pages).",
     "when": "Only after you switch it on. Waits on metered networks.",
     "off": "There is no switch in the app yet: delete cloud-memory.json in the JARVIS state folder, or remove the supabase-sync key.",
     "gap": "Explicit-links-only notes and all saved conversations are uploaded, and the app has no off switch.",
     "status": "cloud_memory", "hosts": ()},
    {"key": "hindsight", "name": "Hindsight memory", "where": "The Hindsight server you connected (your own, or Hindsight Cloud), and the AI that server uses",
     "what": "What you ask JARVIS to remember, and a short record of each finished exchange (what you said and the answer), with keys and "
             "passwords it recognises blanked out; and the searches JARVIS makes there. Private chats and chats that read outside content "
             "are not saved.",
     "when": "Only after you connect it in Settings, Chats & memory.",
     "off": "Settings, Chats & memory, Hindsight memory: switch off Save conversations, or Disconnect (the key is deleted; memories on the server stay).",
     "status": "hindsight", "hosts": ()},
    {"key": "vault_git", "name": "Vault backup to GitHub", "where": "A GitHub repository",
     "what": "Your whole vault with no filter: Private/ and notes marked private: true are included.",
     "when": "Only if the backup was set up. Obsidian Git then pushes every 10 minutes.",
     "off": "Turn off auto-push in Obsidian Git's settings and delete github.json in the JARVIS state folder.",
     "gap": "Private notes are not left out of this backup.", "status": "vault_git", "hosts": ("api.github.com",)},
    {"key": "history", "name": "Browser history sync", "where": "Nowhere outside: the extension talks only to JARVIS on this computer",
     "what": "Pages you visit become vault notes. Those notes then reach cloud memory and the vault backup if those are on.",
     "when": "Only with the extension installed.", "off": "Remove the extension.", "hosts": ()},
    {"key": "speech", "name": "Listening and speaking", "where": "Whisper at Groq or OpenAI; ElevenLabs; on Windows without an ElevenLabs key, when JARVIS's own voice is not in use, "
              "Microsoft's online voices (through a hidden Microsoft Edge); in a browser, its own speech service (often Microsoft or Google); in the phone app, "
              "Apple's or Google's speech service, which turns what you say there into text and may get the sound",
     "what": "Your voice, a hint made of names and words you added, and the words JARVIS says to you. The wake word and the end of your sentence are heard on "
             "this computer only, and without a Groq or OpenAI key your words are written down here too. JARVIS's own voice is made on this computer too. "
             "Those models are downloaded once (GitHub, Hugging Face, jsDelivr), which sends nothing about you.",
     "when": "While you talk to JARVIS or it talks to you. With an ElevenLabs, Groq or OpenAI key, a connection is also made ready when JARVIS opens and while you use Talk: "
             "no words go with it. How long the voice took (times and lengths, never words) is noted in voice-times.jsonl, which stays on this computer.", "off": "Remove the keys. For the voice, choose JARVIS's own under Settings, Voice, "
             "or one from this computer without 'natural' in its name: both are made here.",
     "hosts": ("api.elevenlabs.io", "raw.githubusercontent.com", "huggingface.co", "github.com")},
    {"key": "learned", "name": "What JARVIS learns from you", "where": "Kept only on this computer. The AI that answers sees a correction when your request looks like the one you corrected",
     "what": "When you correct JARVIS, it keeps what you asked, your correction and what then worked. It also keeps shortcuts for words that led to "
             "the same thing three times, and how each answer went (its kind, the model, the time it took and whether you corrected it; not its words). "
             "This is one file, learned.sqlite3, in the learned folder of the JARVIS state folder. It is never copied to cloud memory, Hindsight, the vault, "
             "its GitHub backup, your phone or a diagnostics file. At most two corrections go along with a request like the ones you corrected, inside that message.",
     "when": "Learning happens as you use JARVIS, with no extra AI request. Nothing is learned from a phone, from talk that was not plainly said to JARVIS, or from attachments. "
             "Deleting a chat deletes what was learned in it, and after 24 hours the chat itself with everything kept because of it. Reminders, timers and quick notes made in it stay unless you tick that they go too.",
     "off": "Settings, Learning: switch off Learn from how I use JARVIS, forget one thing, or press Forget everything. /learned opens it.", "hosts": ()},
    {"key": "decider", "name": "Who JARVIS is talking to",
     "where": "The fastest AI you have connected, or the one chosen in Settings: Claude Haiku (your Claude sign-in), a small "
              "ChatGPT model (your ChatGPT sign-in, through Codex) or a fast model of a provider whose API key you added",
     "what": "A line JARVIS overheard without its name, the last thing JARVIS said and how long ago, and what it was working on, "
             "so it can tell whether the line was for it (in a chat that holds something that stays on this computer, only the "
             "overheard line and its timing, not what was said in the chat). This also happens while an AI on this computer is "
             "picked to answer. Also, for a short command that could mean two things, the command and "
             "the quick actions it might be. With each question go up to eight similar past lines from its record, with whether "
             "each was for JARVIS, so it learns from your corrections. The record itself (decisions.jsonl and your corrections in "
             "decisions-labels.jsonl, both in the JARVIS state folder) and the levels it tunes to you stay on this computer and "
             "are never uploaded or saved to memory. Your corrections are kept until you press “Reset what it learned”; "
             "everything else it heard is deleted after 30 days.",
     "when": "While you talk to JARVIS, only for lines it overheard, said over it while it spoke or worked, or could take two "
             "ways. Lines with its name never ask, and lines that ask for nothing (\"that was a good film\") are dropped on this "
             "PC without asking.",
     "off": "Settings, Voice, Who JARVIS is talking to: Off (overheard lines without the name are then judged by the reply brain), "
            "and switch off Keep a record of these decisions.", "hosts": ()},
    {"key": "web", "name": "Web tools", "where": "The sites asked: web pages, YouTube, JustWatch, Open-Meteo, Pollinations, Google search",
     "what": "The address or search words, a film's title and your country (JustWatch), a place name (weather), a picture's "
             "description (in the address, to Pollinations).",
     "when": "When the assistant uses them. In careful mode with private content it asks first.", "off": "Ask JARVIS not to use them.",
     "hosts": ("www.youtube.com", "apis.justwatch.com", "api.open-meteo.com", "geocoding-api.open-meteo.com", "image.pollinations.ai", "www.google.com")},
    {"key": "mail", "name": "Mail", "where": "Your mail server; Gmail (a draft link holds the recipient, subject and body); Outlook's servers",
     "what": "The message you approved.", "when": "Every send asks you first.", "off": "Don't connect mail.", "hosts": ("mail.google.com",)},
    {"key": "sites", "name": "Your websites", "where": "WordPress, Shopify, Wix and Squarespace",
     "what": "What JARVIS reads there, and the changes you publish.", "when": "Only sites you connect. Publishing asks you first.",
     "off": "Remove the site.", "hosts": ("public-api.wordpress.com", "www.wixapis.com", "api.squarespace.com")},
    {"key": "updates", "name": "Updates", "where": "GitHub", "what": "Only what any web request carries: your IP address and the app's name.",
     "when": "Every ten minutes by default, and when you ask why the Wi-Fi is slow (to see how fast the internet answers).", "off": "Settings, Updates, Off.", "status": "updates", "hosts": ("github.com",)},
    {"key": "feedback", "name": "Feedback you send", "where": "The maker of JARVIS, by e-mail through Web3Forms (web3forms.com)",
     "what": "Your message, what it is about, that it comes from the app, your e-mail address if you type it, and JARVIS's version and your system, which you can untick. "
             "Never chats, notes, files or logs. Web3Forms sees your IP address.",
     "when": "Only when you press Send in /feedback.", "off": "Don't send any.", "hosts": ("api.web3forms.com", "vihan-2008.github.io")},
    {"key": "own_browser", "name": "JARVIS's own hidden browser (a Mac without Chrome or Edge)", "where": "Google, which publishes it (Chrome for Testing)",
     "what": "Only what any web request carries: your IP address.", "when": "Once, when the Browser panel or the reviewer first needs it.",
     "off": "Install Chrome, Edge or Brave: that one is used instead, and nothing is fetched.", "hosts": ("storage.googleapis.com",)},
    {"key": "skills", "name": "Skills, accounts and page previews", "where": "GitHub (skills you add), claude.ai and chatgpt.com (their install "
     "scripts), and the code libraries pages may load (jsDelivr, cdnjs, unpkg, Tailwind, Google Fonts)",
     "what": "Your IP address and which page asked.", "when": "When you add a skill, sign in, or open a page JARVIS made.",
     "off": "Don't add skills; pages are sealed unless you allow the internet for one.",
     "hosts": ("cdn.jsdelivr.net", "cdnjs.cloudflare.com", "unpkg.com", "cdn.tailwindcss.com", "fonts.googleapis.com", "fonts.gstatic.com",
               "claude.ai", "chatgpt.com")},
    {"key": "phone", "name": "The phone app", "where": "Your own phone, directly. To find each other, and when a network blocks a direct link, the "
     "phone and the computer use the public servers of iroh (n0). The link's program comes from PyPI",
     "what": "Your chats, messages and files, and on a phone that may use this computer your notes, routines and code jobs, encrypted end to end: a relay passes on data it cannot read. The servers see this computer's "
             "and the phone's IP addresses and public keys. Private chats and notes are left out. AI keys you tick are copied to the phone. "
             "Nothing goes to the JARVIS project.",
     "when": "Only after you add a phone with /phone.", "off": "/phone, Remove.", "status": "phone_app", "hosts": ("files.pythonhosted.org",)},
    {"key": "phone_page", "name": "The older phone page", "where": "Your own Supabase project and your own Cloudflare account; with laptop-off "
     "answers on, the AI services you switch on for it, and Whisper for voice notes",
     "what": "Messages, files and voice notes from your phone, and JARVIS's answers, sealed in your Supabase project for up to 7 "
             "days. Private notes are left out of the Phone chat. With laptop-off answers on, the chosen service reads the message "
             "and a short summary of what JARVIS remembers. Nothing goes to the JARVIS project.",
     "when": "Only if you set it up before the phone app came.", "off": "/phone, Manage it, Remove the phone app. A lost phone: Remove it there, or pause the "
     "project at supabase.com.", "status": "phone", "hosts": ("api.supabase.com", "api.cloudflare.com")},
]
# Addresses in jcc/ that JARVIS never sends your data to by itself: links it opens in your browser when you ask (quick.py),
# pages that tell you where to get a key, help links, and names inside file formats.
LINKS_ONLY = frozenset({
    "aistudio.google.com", "console.groq.com", "console.x.ai", "console.mistral.ai", "dashboard.cohere.com", "platform.openai.com",
    "platform.deepseek.com", "platform.moonshot.ai", "cloud.cerebras.ai", "fireworks.ai", "www.perplexity.ai", "api.together.ai",
    "git-scm.com", "ollama.com", "lmstudio.ai", "code.claude.com", "learn.chatgpt.com", "rait-09.github.io", "schemas.openxmlformats.org", "schemas.microsoft.com", "www.w3.org", "supabase.com", "dash.cloudflare.com",
    "calendar.google.com", "discord.com", "docs.google.com", "drive.google.com", "en.wikipedia.org", "maps.google.com", "meet.google.com",
    "open.spotify.com", "outlook.live.com", "photos.google.com", "sheets.google.com", "stackoverflow.com", "translate.google.com",
    "web.telegram.org", "web.whatsapp.com", "www.amazon.in", "www.bing.com", "www.canva.com", "www.facebook.com", "www.flipkart.com",
    "www.hotstar.com", "www.imdb.com", "www.instagram.com", "www.linkedin.com", "www.netflix.com", "www.notion.so", "www.primevideo.com",
    "www.reddit.com", "www.wikipedia.org", "x.com", "zoom.us",
    # (each AI company's terms, linked from the list of accounts: jcc/profiles.py)
    "www.anthropic.com", "openai.com", "developers.google.com", "www.cerebras.ai", "www.together.ai", "legal.mistral.ai", "cdn.deepseek.com",
    "platform.kimi.ai", "spacexsi.com", "cohere.com"})

PHONE_HELP = """\
## Set up the phone app

JARVIS for iPhone and Android. It works by itself, with your computer off, and connected to your computer it also has your
chats there and can use the computer for you. Free, with no account to make.

1. Type /phone on your computer and choose Add a phone.
2. Scan the code with your phone. If the app is not on it yet, the page that opens shows how to get it. Then, in the app,
   press Connect my computer and scan the code again.
3. Your computer asks "Pair this phone?" and shows a number. Check that your phone shows the same one, choose what the
   phone may do, and choose Pair.

Chats only: ask and read from the phone. Chats and this computer: the phone can also have JARVIS open apps, find files and
use the screen; commands ask first, on the phone or on the computer. It also shows your notes, your projects' files, your
routines and your code jobs. Private chats and notes never reach the phone. Paying,
deleting, installing and permissions can only be approved on the computer.
With the computer off, the phone answers by itself with the AI keys you ticked for it, or with its own. Jobs for the
computer wait on the phone until the computer is back.
Change what a phone may do, or remove it, in /phone. A lost phone: remove it there, and replace the AI keys it was given.
Needs a 64-bit Windows PC, a Mac with an Apple chip, or 64-bit Linux for pairing.
"""

SKILLS_HELP = """\
## Skills: what comes with JARVIS, and making your own

JARVIS comes with skills of its own: for essays, documents and other writing, planning, diagrams, game ideas, getting your
details off people-search sites, and for coding jobs web pages, charts, 3D, games, security, speed and finding bugs. They
are part of the app, updated with it, and used by themselves when a request calls for one. There is nothing to add or
switch on, and a request that needs none costs nothing extra.

Make a skill of your own: attach a document, or go to a chat where something was done the way you like it, and say "make a
skill from this". JARVIS shows a draft. Read it, press Save skill, and use it later by typing / and its name. Change or
remove it in Settings, Customize. It is kept on this computer only.

Skills other people share are added in Settings, Skills. Each is scanned first and starts switched off.
"""

_WORDS = re.compile(r"[a-z0-9]+")
_SKIP = frozenset("the a an and or to of in on for is it do i my me how what where does can with this that from be are you your set up use "
                  "get go when".split())


def _live(cfg, which: str) -> str:
    """This computer's own setting for a feature, as one sentence (or nothing when it cannot be read)."""
    state = Path(getattr(cfg, "state_dir", "") or ".")
    try:
        if which == "vault_git":
            return "On this computer: set up." if (state / "github.json").exists() else "On this computer: not set up."
        if which == "cloud_memory":
            saved = json.loads((state / "cloud-memory.json").read_text(encoding="utf-8")) if (state / "cloud-memory.json").exists() else {}
            return "On this computer: on." if saved.get("enabled") else "On this computer: off."
        if which == "hindsight":
            saved = json.loads((state / "hindsight.json").read_text(encoding="utf-8")) if (state / "hindsight.json").exists() else {}
            return ("On this computer: on, saving conversations " + ("on." if saved.get("save_chats") is not False else "off.")) if saved.get("enabled") else "On this computer: off."
        if which == "updates":
            from jcc import updates
            return "On this computer: " + str(updates.settings(cfg).get("mode", "auto")) + "."
        if which == "phone_app":
            from jcc import phone_link
            count = sum(1 for row in phone_link.phones(cfg).values() if not row.get("removed"))
            return f"On this computer: {count} paired." if count else "On this computer: no phone paired."
        if which == "phone":
            from jcc import phone
            saved = phone.settings(cfg)
            return ("On this computer: set up, page at " + saved["origin"] + ".") if saved.get("origin") else "On this computer: not set up."
    except Exception:  # noqa: BLE001 - help still answers without the live line
        return ""
    return ""


def _synced_folder(cfg) -> str:
    vault = str(getattr(cfg, "vault", "") or "")
    for marker, company in (("OneDrive", "Microsoft"), ("Dropbox", "Dropbox"), ("Google Drive", "Google"), ("iCloud", "Apple"), ("Mobile Documents", "Apple")):
        if marker.lower() in vault.lower():
            return (f" Your vault is in a {marker} folder, so {company} holds a copy of all of it, Private/ included, whatever "
                    "JARVIS does.")
    return ""


def data_entry(cfg, entry: dict) -> dict:
    lines = [f"Goes to: {entry['where']}.", f"What: {entry['what']}", f"When: {entry['when']}", f"How to switch it off: {entry['off']}"]
    if entry.get("gap"):
        lines.append("Known gap: " + entry["gap"])
    if entry.get("status"):
        live = _live(cfg, entry["status"])
        if live:
            lines.append(live)
    return {"title": "Where your data goes: " + entry["name"], "text": "\n".join(lines)}


def _guide_sections(text: str, source: str) -> list[dict]:
    found = []
    for part in re.split(r"(?m)^## ", text)[1:]:
        title, _, body = part.partition("\n")
        body = body.strip()
        if body:
            found.append({"title": title.strip(), "text": body, "source": source})
    return found


def sections(cfg) -> list[dict]:
    """Everything the help knows, as [{title, text}]: the guides, phone setup, AI keys, and the data map."""
    found: list[dict] = []
    for name in GUIDES:
        path = DOCS / name
        if path.is_file():
            found += _guide_sections(path.read_text(encoding="utf-8", errors="replace"), name)
    found += _guide_sections(PHONE_HELP, "phone")
    found += _guide_sections(SKILLS_HELP, "skills")
    try:
        from jcc.providers import CATALOG
        for ident, item in CATALOG.items():
            how = ("Choose it in /setup or in Settings, AI models. JARVIS downloads it for you and says how large it is first."
                   if item.get("own") else
                   "It runs on this computer: install it from " + item["get"] + ", then choose it in Settings, AI services."
                   if item.get("local") else
                   ("Get a key at " + item["get"] + ", then paste it in Settings, AI services, Connect." if item.get("get") else
                    "Give its address and a key in Settings, AI services, Connect."))
            found.append({"title": "Connect " + item["name"], "text": item["about"] + " " + how, "source": "providers"})
    except Exception:  # noqa: BLE001
        pass
    found.append({"title": "Where your data goes: overview", "source": "data",
                  "text": "JARVIS sends nothing to the JARVIS project: no telemetry, no crash reports. Each feature below says where its "
                          "data goes. Screenshots and the clipboard go to the chosen brain without filtering, and a note marked "
                          "cloud_sync: false is honoured only by cloud memory." + _synced_folder(cfg)})
    found += [dict(data_entry(cfg, entry), source="data") for entry in DATA_MAP]
    return found


def _words(text: str) -> set[str]:
    return {w for w in _WORDS.findall(text.lower()) if w not in _SKIP and len(w) > 1}


def search(cfg, question: str, most: int = 3) -> list[dict]:
    """The sections that best match a question, best first."""
    asked = _words(question)
    if not asked:
        return []
    about_data = bool(asked & {"data", "privacy", "private", "sent", "send", "sends", "leave", "leaves", "share", "shared", "goes", "cloud"})
    about_setup = bool(set(_WORDS.findall(question.lower())) & {"set", "setup", "install", "connect", "configure", "add", "pair", "start"})
    scored = []
    for item in sections(cfg):
        title, text = _words(item["title"]), _words(item["text"])
        score = 3 * len(asked & title) + len(asked & text)
        if about_data and item.get("source") == "data":
            score += 2
        elif about_setup and item.get("source") == "data":
            score -= 2                         # "how do I set up X" wants the steps, not where X's data goes
        if score:
            scored.append((score, item))
    scored.sort(key=lambda pair: -pair[0])
    return [item for _, item in scored[:most]]


def answer(cfg, question: str) -> str:
    found = search(cfg, question)
    if not found:
        return ("The JARVIS guide has nothing on that. Say so plainly; the guide's topics are: "
                + ", ".join(item["title"] for item in sections(cfg) if item.get("source") in GUIDES or item.get("source") == "phone")[:1500])
    out = "\n\n".join("## " + item["title"] + "\n" + item["text"] for item in found)
    return out[:MOST]
