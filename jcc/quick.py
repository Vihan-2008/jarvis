"""Instant commands: simple requests JARVIS can carry out itself in a few milliseconds.

"Open Notepad", "what time is it", "set a timer for ten minutes", "volume up" and the like do not
need an AI. They are recognised here only when the whole sentence is one of these simple forms;
anything longer or less certain goes to the assistant as usual.
"""
from __future__ import annotations

import ast
import json
import operator
import re
import subprocess
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from jcc import reminders as rem, system
from jcc.vault import atomic_write

SITES = {
    "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "google": "https://www.google.com",
    "google maps": "https://maps.google.com", "maps": "https://maps.google.com", "google drive": "https://drive.google.com",
    "drive": "https://drive.google.com", "google docs": "https://docs.google.com", "docs": "https://docs.google.com",
    "google sheets": "https://sheets.google.com", "sheets": "https://sheets.google.com", "google calendar": "https://calendar.google.com",
    "calendar": "https://calendar.google.com", "whatsapp": "https://web.whatsapp.com", "whatsapp web": "https://web.whatsapp.com",
    "github": "https://github.com", "netflix": "https://www.netflix.com", "amazon": "https://www.amazon.in",
    "flipkart": "https://www.flipkart.com", "twitter": "https://x.com", "x": "https://x.com", "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com", "linkedin": "https://www.linkedin.com", "reddit": "https://www.reddit.com",
    "wikipedia": "https://www.wikipedia.org", "chatgpt": "https://chatgpt.com", "claude": "https://claude.ai",
    "spotify": "https://open.spotify.com", "hotstar": "https://www.hotstar.com", "prime video": "https://www.primevideo.com",
    "google photos": "https://photos.google.com", "photos": "https://photos.google.com", "translate": "https://translate.google.com",
    "google translate": "https://translate.google.com", "outlook": "https://outlook.live.com", "canva": "https://www.canva.com",
    "stack overflow": "https://stackoverflow.com", "notion": "https://www.notion.so", "discord": "https://discord.com/app",
    "telegram": "https://web.telegram.org", "zoom": "https://zoom.us", "google meet": "https://meet.google.com", "meet": "https://meet.google.com",
}
SEARCH = {
    "google": "https://www.google.com/search?q={}", "youtube": "https://www.youtube.com/results?search_query={}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={}", "amazon": "https://www.amazon.in/s?k={}",
    "flipkart": "https://www.flipkart.com/search?q={}", "maps": "https://www.google.com/maps/search/{}",
    "google maps": "https://www.google.com/maps/search/{}", "github": "https://github.com/search?q={}",
    "spotify": "https://open.spotify.com/search/{}", "reddit": "https://www.reddit.com/search/?q={}",
    "images": "https://www.google.com/search?tbm=isch&q={}", "google images": "https://www.google.com/search?tbm=isch&q={}",
    "netflix": "https://www.netflix.com/search?q={}", "prime video": "https://www.primevideo.com/search/?phrase={}",
    "hotstar": "https://www.hotstar.com/in/explore?search_query={}", "gmail": "https://mail.google.com/mail/u/0/#search/{}",
    "google drive": "https://drive.google.com/drive/search?q={}", "x": "https://x.com/search?q={}",
    "linkedin": "https://www.linkedin.com/search/results/all/?keywords={}", "imdb": "https://www.imdb.com/find/?q={}",
    "bing": "https://www.bing.com/search?q={}", "stack overflow": "https://stackoverflow.com/search?q={}",
}
# Where a film or a series is looked for and played (jcc/voice_tools.py play_show).
WATCH = {name: SEARCH[name] for name in ("netflix", "prime video", "hotstar")}
# What the button that starts a show is called. Not a trailer, and not Netflix's "Play Something".
PLAY_BUTTON = re.compile(r"(?!.*\b(?:trailer|preview|something|playlist|next|previous)\b)"
                         r"(?:play|resume|watch now|watch|continue watching|play from (?:the )?(?:beginning|start)|(?:play|resume|continue) .{1,48})$", re.I)
_SITE_NAMES = {"you tube": "youtube", "yt": "youtube", "prime": "prime video", "amazon prime": "prime video", "amazon prime video": "prime video",
               "primevideo": "prime video", "disney+ hotstar": "hotstar", "disney hotstar": "hotstar", "jiohotstar": "hotstar", "jio hotstar": "hotstar",
               "map": "maps", "wiki": "wikipedia", "drive": "google drive", "twitter": "x", "stackoverflow": "stack overflow", "mail": "gmail",
               "google mail": "gmail", "google search": "google", "the web": "google", "web": "google", "internet": "google"}


def site_name(site: str) -> str:
    """The site a name means, in the form the tables above use ("Netflix.com" -> "netflix", "you tube" -> "youtube")."""
    low = " ".join(str(site or "").lower().replace("’", "'").split())
    low = re.sub(r"^(?:https?://)?(?:www\.)?", "", low)
    low = re.sub(r"^(?:the |my )", "", low)
    low = re.sub(r"(?:\.com|\.in|\.org|\.tv| app| website| site)$", "", low).strip(" ./")
    return _SITE_NAMES.get(low, low)


def site_search(site: str, words: str) -> str:
    """That site's own search for these words. "" when the site is not one JARVIS knows, or the words are an address."""
    name, words = site_name(site), " ".join(str(words).split())
    if not words or re.match(r"^(?:https?://|www\.)", words, re.I) or name not in SEARCH:
        return ""
    return SEARCH[name].format(quote(words))
BUILT_IN = {  # things Windows can always open, whatever the Start menu calls them
    "file explorer": ["explorer.exe"], "explorer": ["explorer.exe"], "files": ["explorer.exe"], "my files": ["explorer.exe"],
    "task manager": ["taskmgr.exe"], "control panel": ["control.exe"], "command prompt": ["cmd.exe", "/c", "start", "cmd.exe"],
    "cmd": ["cmd.exe", "/c", "start", "cmd.exe"], "downloads": ["explorer.exe", "shell:Downloads"],
    "documents": ["explorer.exe", "shell:Personal"], "pictures": ["explorer.exe", "shell:My Pictures"],
    "desktop folder": ["explorer.exe", "shell:Desktop"], "recycle bin": ["explorer.exe", "shell:RecycleBinFolder"],
    "windows settings": ["explorer.exe", "ms-settings:"], "settings": ["explorer.exe", "ms-settings:"],
    "bluetooth settings": ["explorer.exe", "ms-settings:bluetooth"], "wifi settings": ["explorer.exe", "ms-settings:network-wifi"],
    "wi-fi settings": ["explorer.exe", "ms-settings:network-wifi"], "display settings": ["explorer.exe", "ms-settings:display"],
    "sound settings": ["explorer.exe", "ms-settings:sound"],
}
# Opened this way only when the Start menu does not list them (Windows Server, a trimmed-down Windows): every
# Windows has these programs, so "open notepad" never needs an AI.
FALLBACK = {"notepad": ["notepad.exe"]}
ALIASES = {"chrome": "google chrome", "edge": "microsoft edge", "vs code": "visual studio code", "vscode": "visual studio code",
           "code": "visual studio code", "calc": "calculator", "word": "word", "excel": "excel", "powerpoint": "powerpoint",
           "ppt": "powerpoint", "terminal": "terminal", "windows terminal": "terminal", "powershell": "windows powershell",
           "snip": "snipping tool", "paint": "paint", "store": "microsoft store", "camera": "camera", "clock": "clock",
           "obsidian": "obsidian", "browser": "", "my browser": ""}
# The same built-in places on a Mac, by the Windows command above. The table stays the one list of names; only how each
# is opened differs. (Linux opens the folders and has no equivalent for the rest.)
_HOME = str(Path.home())
MAC_BUILT_IN = {
    ("explorer.exe",): ["open", _HOME], ("taskmgr.exe",): ["open", "-a", "Activity Monitor"], ("control.exe",): ["open", "-b", "com.apple.systempreferences"],
    ("cmd.exe", "/c", "start", "cmd.exe"): ["open", "-a", "Terminal"], ("explorer.exe", "shell:Downloads"): ["open", _HOME + "/Downloads"],
    ("explorer.exe", "shell:Personal"): ["open", _HOME + "/Documents"], ("explorer.exe", "shell:My Pictures"): ["open", _HOME + "/Pictures"],
    ("explorer.exe", "shell:Desktop"): ["open", _HOME + "/Desktop"], ("explorer.exe", "shell:RecycleBinFolder"): ["open", _HOME + "/.Trash"],
    ("notepad.exe",): ["open", "-a", "TextEdit"],
}
LINUX_BUILT_IN = {("explorer.exe",): ["xdg-open", _HOME], ("explorer.exe", "shell:Downloads"): ["xdg-open", _HOME + "/Downloads"],
                  ("explorer.exe", "shell:Personal"): ["xdg-open", _HOME + "/Documents"], ("explorer.exe", "shell:My Pictures"): ["xdg-open", _HOME + "/Pictures"],
                  ("explorer.exe", "shell:Desktop"): ["xdg-open", _HOME + "/Desktop"]}


def built_in_here(argv: list[str]) -> list[str] | None:
    """How this system opens one of the BUILT_IN places: the Windows command itself on Windows, the Mac's or Linux's own
    way elsewhere, None where there is none."""
    kind = system.kind()
    if kind == "windows":
        return list(argv)
    if kind == "mac" and argv and str(argv[-1]).startswith("ms-settings:"):
        return ["open", "-b", "com.apple.systempreferences"]          # (any Windows settings page: the Mac's System Settings)
    return (MAC_BUILT_IN if kind == "mac" else LINUX_BUILT_IN).get(tuple(argv))


PANES = {"files": "files", "file": "files", "terminal": "terminal", "browser": "browser", "web": "browser", "activity": "activity",
         "work": "work", "my work": "work", "preview": "preview"}
VK = {"volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF, "next": 0xB0, "previous": 0xB1, "play_pause": 0xB3}
_PREFIX = re.compile(r"^(?:(?:hey|ok|okay|hi|yo)[ ,]+)?(?:jarvis[ ,!.]+)?(?:(?:please|kindly|can you|could you|would you|will you|"
                     r"i want you to|i need you to|i'd like you to|go ahead and|just)[ ,]+)*", re.I)
_SUFFIX = re.compile(r"(?:[ ,]+(?:please|for me|now|right now|thanks|thank you|jarvis))+[.!?]*$", re.I)
_WORD_OPS = [(r"\bmultiplied by\b|\btimes\b|\bx\b|×", "*"), (r"\bdivided by\b|\bover\b|÷", "/"), (r"\bplus\b|\badded to\b|\band\b", "+"),
             (r"\bminus\b|\bsubtract(?:ed)? (?:from|by)\b|\btake away\b", "-"), (r"\bto the power of\b|\braised to\b|\^", "**"),
             (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"), (r"\bmod(?:ulo)?\b", "%"), (r"(\d+(?:\.\d+)?)\s*(?:percent|%)\s*of\b", r"(\1/100)*")]
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Mod: operator.mod,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.FloorDiv: operator.floordiv}


@dataclass
class Result:
    say: str
    steps: list[str] = field(default_factory=list)
    ui: str = ""            # an instruction for the window itself, such as "pane:files" or "new-chat"
    private: bool = False
    fact: str = ""          # what it remembered, so that it is known which chat it came from
    note: str = ""          # ...the line it added to the quick notes
    reminder: str = ""      # ...and the timer or reminder it set (its id)
    panel: tuple = ()       # what the window pulls up beside it in Talk: (kind, {arguments}), see jcc/static/nova-pullup.js
    held: str = ""          # the app that is opening as a panel: the chat is put right if it cannot be held (jcc/apppanels.py)
    kept: bool = False      # it repeats something that stays on this computer (Assistant.used_kept)
    chats: tuple = ()       # the chats that what it repeats was said in (Assistant.took_from)


# Speech as it is spoken: hesitations, a word said twice, and the name heard as something close to it.
_FILLERS = re.compile(r"(?:^|(?<=[\s,.]))(?:u+m+|u+h+|e+r+m+|e+r+|hmm+|mm+)(?=[\s,.!?]|$)[,.]?", re.I)
_SAID_TWICE = re.compile(r"^(\w+)(?:[ ,]+\1\b)+", re.I)          # (a stutter at the start only: elsewhere a word said twice may be meant)
_NAME_HEARD = re.compile(r"^(?:(?:hey|ok|okay|hi|yo)[ ,]+)?(?:travis|jarvis'?s|jarvice|jervis|javis|jarvas|jarves|jarvus|charvis)(?=[ ,!.]+\w)", re.I)


def as_spoken(text: str) -> str:
    """What was meant, from what was said: "um, open open notepad" is "open notepad"; "Travis, open notepad" is "JARVIS,
    open notepad". Only hesitations, stutters and the name are touched: every other word stays as it was heard."""
    clean = _FILLERS.sub("", " ".join(str(text).split()))
    clean = _SAID_TWICE.sub(lambda m: m.group(1) if not m.group(1).isdigit() else m.group(0), clean.strip(" ,"))
    clean = _NAME_HEARD.sub(lambda m: re.sub(r"(?i)travis|jarvis'?s|jarvice|jervis|javis|jarvas|jarves|jarvus|charvis", "jarvis", m.group(0), count=1), clean)
    return " ".join(clean.replace(" ,", ",").split()).strip(" ,")


def normalise(text: str, keep_case: bool = False) -> str:
    """The request without greetings and politeness ("hey JARVIS, could you ... please")."""
    clean = " ".join(as_spoken(str(text).replace("’", "'")).split())
    clean = _SUFFIX.sub("", _PREFIX.sub("", clean if keep_case else clean.lower()))
    return clean.strip(" .!?,")


_LEAD = r"(?:(?:ok(?:ay)?|alright|all right|well|no|yes|thanks|thank you|that'?s (?:alright|all right|okay|ok|fine|good|great)|that is (?:alright|okay|fine|good))[ ,]+)*"
_STOP = re.compile(_LEAD + r"(?:you (?:can|may|should) shop|(?:you (?:can|may|should) |please |just )?(?:stop|stop it|stop that|stop there|stop this|stop talking|stop speaking|stop everything|"
                   r"be quiet|quiet|shut up|hush|silence|enough|that'?s enough|that is enough|never ?mind|cancel|cancel that|cancel it|cancel this|forget it|"
                   r"forget that|abort|nothing|leave it|drop it))")     # ("you can shop" is how "you can stop" is sometimes heard)
_SLEEP = re.compile(_LEAD + r"(?:you (?:can|may) )?(?:go to sleep|sleep|sleep now|go back to sleep|stop listening|stand by|standby|rest|take a break|"
                    r"that'?s all(?: for)?|that is all(?: for)?|that'?ll be all|that will be all|i'?m done|i am done|we'?re done|we are done)")
_END = re.compile(_LEAD + r"(?:please )?(?:end|end it|end session|end the session|end this session|end chat|end the chat|end this chat|end (?:the |this )?conversation|"
                  r"end (?:the |this )?voice chat|end (?:the |this )?call|close (?:the |this )?session|stop (?:the |this )?session|finish (?:the |this )?session|"
                  r"exit|exit voice chat|leave voice chat|quit voice chat|goodbye|good bye|bye|bye bye|see you|see you later|you can go|dismissed)")


# After JARVIS has asked something, "nothing", "never mind", "enough" or "I'm done" are answers to the question (the AI
# drops it and says so); only these plain ones still steer the session.
PLAIN_SESSION = re.compile(r"(?:stop|stop it|stop talking|stop speaking|be quiet|shut up|go to sleep|stop listening|goodbye|good bye|bye|bye bye|"
                           r"end session|end the session|end this session|end voice chat|leave voice chat|exit voice chat)")


def session_word(said: str, asked: bool = False) -> "Result | None":
    """Words that steer the voice session itself. `said` is already lower case, without greetings and politeness.

    stop: drop what is being done and said, and keep listening.  sleep: wait to be called by name.  end: leave voice chat.
    asked: JARVIS's last reply was a question, so only the plain words count (see PLAIN_SESSION)."""
    if asked and not PLAIN_SESSION.fullmatch(said):
        return None
    if _END.fullmatch(said):
        return Result("", ui="end")
    if _SLEEP.fullmatch(said):
        return Result("", ui="sleep")
    if _STOP.fullmatch(said):
        return Result("", ui="rest")
    return None


def control_word(said: str) -> str:
    """"rest", "sleep" or "end" if the words after the wake word are a command for the session itself; otherwise ""."""
    found = session_word(normalise(said))
    return found.ui if found else ""


def calculate(expression: str):
    """Arithmetic only. Returns a number, or None if the text is not plain arithmetic."""
    text = " " + expression.lower().replace(",", "") + " "
    for pattern, symbol in _WORD_OPS:
        text = re.sub(pattern, " " + symbol + " " if not symbol.startswith("(") else symbol, text)
    text = text.strip()
    if not text or len(text) > 80 or not re.fullmatch(r"[\d\s.+\-*/%()]+", text) or not re.search(r"\d", text) or not re.search(r"[+\-*/%]", text):
        return None

    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 1e6):
                raise ValueError("too large")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.operand))
        raise ValueError("not arithmetic")
    try:
        value = walk(ast.parse(text, mode="eval"))
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, TypeError, RecursionError):
        return None
    if isinstance(value, float):
        value = round(value, 6)
        if value == int(value) and abs(value) < 1e15:
            value = int(value)
    return value


class Apps:
    """The apps in the Start menu, looked up once in the background so opening one is instant."""

    def __init__(self, cfg, runner=None):
        self.cfg, self.runner = cfg, runner
        self.path = cfg.state_dir / "apps.json"
        self.items: dict[str, str] = {}
        self.names: dict[str, str] = {}      # the same apps as their makers write them: "whatsapp" is "WhatsApp"
        self.loaded = 0.0
        self.waited = False
        self.lock = threading.Lock()
        try:
            saved = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}
            self.items, self.loaded = dict(saved.get("apps", {})), float(saved.get("at", 0))
            self.names = dict(saved.get("names", {}))
        except (OSError, ValueError, TypeError):
            pass

    def refresh(self, force: bool = False) -> None:
        if not force and time.time() - self.loaded < 6 * 3600 and self.items:
            return
        if system.kind() == "mac" and not self.runner:
            from jcc import mac
            found = mac.installed_apps()              # {name: the app's folder}, opened with `open -a`
            self._keep(found, {name: Path(folder).stem for name, folder in found.items()})
            return
        if system.kind() != "windows" and not self.runner:
            return
        try:
            if self.runner:
                raw = self.runner()
            else:
                raw = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
                                      "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"], capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=30, stdin=subprocess.DEVNULL,
                                     creationflags=subprocess.CREATE_NO_WINDOW).stdout
            rows = json.loads(raw or "[]")
            rows = rows if isinstance(rows, list) else [rows]
            rows = [r for r in rows if isinstance(r, dict) and r.get("Name") and r.get("AppID")]
            found = {str(r["Name"]).lower(): str(r["AppID"]) for r in rows}
        except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError):
            return
        self._keep(found, {str(r["Name"]).lower(): str(r["Name"]) for r in rows})

    def _keep(self, found: dict[str, str], names: dict[str, str]) -> None:
        if found:
            with self.lock:
                self.items, self.names, self.loaded = found, names, time.time()
            try:
                self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
                atomic_write(self.path, json.dumps({"at": self.loaded, "apps": found, "names": names}))
            except OSError:
                pass

    def shown(self, name: str) -> str:
        """An app's name as its maker writes it."""
        return self.names.get(name) or name.title()

    def refresh_soon(self) -> None:
        threading.Thread(target=self.refresh, daemon=True, name="apps-list").start()

    def find(self, name: str) -> tuple[str, str] | None:
        """(display name, AppID) for the best match, or None."""
        want = ALIASES.get(name, name).strip()
        if not want:
            return None
        if not self.items and not self.waited:
            # Asked before the list has ever been read (a new install, and someone quick: "open calculator" in the first
            # seconds): read it now, once, instead of handing a simple command to an AI the person may not have yet.
            self.waited = True
            self.refresh()
        with self.lock:
            items = dict(self.items)
        if want in items:
            return want, items[want]
        starts = sorted((n for n in items if n.startswith(want + " ") or n.startswith(want)), key=len)
        if starts and (len(starts) == 1 or len(want) >= 4):
            return starts[0], items[starts[0]]
        words = sorted((n for n in items if re.search(r"\b" + re.escape(want) + r"\b", n)), key=len)
        if len(words) == 1 or (words and len(want) >= 5):
            return words[0], items[words[0]]
        return None


def near(name: str, names, most: int = 6) -> list[str]:
    """Installed apps whose names are close to this one: for a name that was misheard or half remembered."""
    import difflib
    want = " ".join(str(name).lower().split())
    if not want:
        return []

    def skeleton(text: str) -> str:                         # how it sounds, roughly: first letter, then the consonants
        letters = re.sub(r"[^a-z]", "", text)
        return letters[:1] + re.sub(r"[aeiouyhw]", "", letters[1:])
    scored = []
    for other in names:
        plain = str(other).lower()
        first = plain.split()[0] if plain.split() else plain
        score = max(difflib.SequenceMatcher(None, want, plain).ratio(), difflib.SequenceMatcher(None, want.split()[0], first).ratio() * 0.95,
                    difflib.SequenceMatcher(None, skeleton(want.split()[0]), skeleton(first)).ratio() * 0.9,
                    *(difflib.SequenceMatcher(None, want, word).ratio() * 0.93 for word in plain.split() if len(word) >= 4))
        if any(word in plain.split() for word in want.split() if len(word) >= 4):
            score = max(score, 0.8)
        if score >= 0.62:
            scored.append((score, str(other)))
    return [found.title() for _, found in sorted(scored, key=lambda row: (-row[0], len(row[1])))[:most]]


def launch(app_id: str) -> None:
    """Start an app from the list: by its Start menu ID on Windows, by its folder on a Mac (see Apps.refresh)."""
    if system.kind() == "mac":
        from jcc import mac
        mac.open_app(app_id)
        return
    subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app_id], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=system.no_window())


def press(code: int, times: int = 1) -> None:
    """Press a media or volume key. On a Mac the volume and mute are set directly instead; play, pause and skip are
    pressed as its own keys."""
    kind = system.kind()
    if kind == "mac":
        from jcc import mac
        if code in (VK["volume_up"], VK["volume_down"]):
            mac.change_volume(times if code == VK["volume_up"] else -times)
        elif code == VK["volume_mute"]:
            mac.toggle_mute()
        else:
            from jcc import macax
            try:
                for _ in range(times):
                    macax.mac().media_key(next(name for name in macax.MEDIA_KEYS if VK[name] == code))
            except macax.NotAllowed as problem:
                raise ValueError(str(problem)) from None
            except OSError:
                raise ValueError("The Mac did not take that key. Use the keys on the keyboard, or the app itself.") from None
        return
    if kind != "windows":
        raise ValueError("Media keys are not available on Linux yet.")
    import ctypes
    for _ in range(times):
        ctypes.windll.user32.keybd_event(code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(code, 0, 2, 0)


# "Live mode on", said or typed. (Not a bare "go live" or "live on": those are said about other things too.)
LIVE_ON = re.compile(r"(?:turn on|switch on|start|enable|go into|open) (?:the )?live (?:mode|view)|live (?:mode|view) on|"
                     r"(?:start )?watch(?:ing)? (?:my |the )?screen|(?:turn|switch) (?:the )?live (?:mode|view) on")


def turns_live_on(text: str) -> bool:
    return bool(LIVE_ON.fullmatch(normalise(text)))


# One key in the window in front: (what is said, the key, only in a browser?, what was done).
_T = r"(?:(?:the|this|that|a|my|current) )?"
PAGE_KEYS = (
    (r"(?:open|make|start|give me) " + _T + r"new tab|new tab", "ctrl+t", True, "Opened a new tab"),
    (r"close " + _T + r"tab", "ctrl+w", True, "Closed the tab"),
    (r"(?:re-?open|bring back|restore|undo) " + _T + r"(?:closed |last )?tab(?: i (?:just )?closed)?", "ctrl+shift+t", True, "Reopened the tab"),
    (r"(?:go to |switch to )?" + _T + r"next tab", "ctrl+tab", True, "Went to the next tab"),
    (r"(?:go to |switch to |go back to )?" + _T + r"(?:previous|last|prior) tab", "ctrl+shift+tab", True, "Went to the previous tab"),
    # (Not "next page" or "previous page": on a page of results those mean its own page 2. Not a bare "forward": with an
    # email open that is forwarding it.)
    (r"go back|go back (?:a|one) page", "alt+left", True, "Went back"),
    (r"go forward|go forward (?:a|one) page", "alt+right", True, "Went forward"),
    (r"(?:refresh|reload)(?: " + _T + r"(?:page|tab|site|website))?", "f5", True, "Reloaded the page"),
    (r"scroll down|page down|scroll down (?:a bit|a little|more)|keep scrolling", "pagedown", False, "Scrolled down"),
    (r"scroll up|page up|scroll up (?:a bit|a little|more)|scroll back up", "pageup", False, "Scrolled up"),
    (r"(?:scroll|go) (?:back )?to " + _T + r"(?:very )?top(?: of " + _T + r"page)?|scroll all the way up", "ctrl+home", False, "Went to the top"),
    (r"(?:scroll|go) to " + _T + r"(?:very )?(?:bottom|end)(?: of " + _T + r"page)?|scroll all the way down", "ctrl+end", False, "Went to the bottom"),
)


# What each quick action does, for the decision "was this quick action what was meant?" (jcc/decide.py).
ABOUT = {"time": "Say the time or today's date", "timers": "Set, list or cancel a timer or reminder",
         "sound": "Change the volume, or pause, play or skip what is playing", "levels": "Set the volume or the screen brightness to a level",
         "window": "Switch to, move, place or lock a window, show the desktop, or take a screenshot", "open": "Open an app or website by its name",
         "search": "Play or search for something on YouTube, Spotify or a named website", "weather": "Say the weather in a named place",
         "page": "Press a browser or page key in the window in front: new, close, next or previous tab, back, forward, reload, scroll",
         "panels": "Pull up a panel (weather, the day, a coding job, a 3D shape), or make one bigger or smaller, put it away or bring it back",
         "get_ready": "Open the apps its owner chose for “get everything ready”, or change which those are",
         "live": "Turn live mode on or off: JARVIS reading the window in front all the time",
         "sums": "Work out a sum", "notes": "Save a note, or something to remember", "custom": "Change how JARVIS itself looks or talks: its colour, text size, spacing, movement, name, way of talking or sounds", "ui": "Change JARVIS's own window or end, pause or stop the voice session"}


def _probe_act(kind: str, value=None):
    """Stands in for every real action while probe() looks: nothing happens."""
    return "Somewhere\nToday\nTomorrow" if kind == "weather" else None


class _ProbeReminders:
    def add(self, *args, **kwargs):
        return {"id": ""}

    def cancel(self, *args, **kwargs):
        return 0

    def listing(self):
        return []


class Quick:
    def __init__(self, cfg, apps: Apps, reminders: rem.Reminders, act=None, now=None):
        self.cfg, self.apps, self.reminders = cfg, apps, reminders
        self.act = act or self._act       # tests replace this to record actions instead of doing them
        self.now = now or datetime.now
        self.cased = ""
        self.panels: dict | None = None   # the panels up in Talk, as the window said with this request: {"open": [...], "gone": [...]}; None outside Talk
        self.ready = None                 # "Get everything ready" (jcc/ready.py), given by the assistant
        self.camera = None                # the camera panel (jcc/camera.py), given by the assistant
        self.typed = False                # typed in JARVIS's own window, given with each request
        self.held = None                  # other apps as panels (jcc/apppanels.py), given by the assistant
        self.at_work = None               # whether these words were said in a chat about something being built, given by the assistant
        self.customised = None            # tells the windows how JARVIS looks and talks now (jcc/customise.py), given by the assistant
        self.cards, self.chat = None, ""  # the card on screen (jcc/cards.py), given by the assistant; the chat these words were said in
        self._turn = threading.RLock()   # one request at a time: probe() swaps in stand-ins while it looks
        self._probing = False
        self._saying = None               # what to call with words to be said at once, before something that takes seconds

    def _say_now(self, words: str) -> None:
        """What is being done, said before it is done: starting a song takes 7 to 14 seconds, and nobody should wonder in silence."""
        if self._saying and not self._probing:
            try:
                self._saying(words)
            except Exception:  # noqa: BLE001 - the words are extra: the request itself is still done
                pass

    def _as_said(self, words: str) -> str:
        """These words with the capital letters the user gave them."""
        found = re.search(re.escape(words), self.cased, re.I)
        return found.group(0) if found else words

    # ------------------------------------------------------------------ real actions
    def _act(self, kind: str, value=None):
        if kind == "video":       # the first video YouTube lists for these words: (its title, its address), or None
            from jcc.webread import find_videos
            try:
                rows = find_videos(value, limit=1)
            except ValueError:
                return None
            if not rows:
                return None
            webbrowser.open(rows[0]["url"])
            return rows[0]["title"], rows[0]["url"]
        if kind == "music":       # (words, where): play them and say what is now playing
            if system.kind() == "linux":
                raise ValueError("Playing in the Spotify app is not available on Linux. Ask for it on YouTube instead.")
            from jcc import music, voice_tools
            from jcc.computer import real_desktop
            found = self.apps.find("spotify")
            return music.play(value[0], value[1], voice_tools._Windows(), real_desktop(), (lambda: bool(found and (launch(found[1]) or True))), None, bool(found))
        windows, seen = system.kind() == "windows", system.kind() != "linux"      # (seen: other apps' windows can be worked with)
        if kind == "camera":
            {"open": self.camera.begin, "close": self.camera.close}[value]() if isinstance(value, str) else self.camera.unmark(*value)
        elif kind == "panel":                     # an app of this PC as a panel in Talk: "" or why it is simply open
            return self.held.open(value)
        elif kind == "card":
            card = self.cards.writing(self.chat)
            if card and value == "show":
                self.cards.open(card["id"])
            elif card and value == "send":
                self.cards.send(card["id"], v=card["v"])
            elif card:
                self.cards.close(card["id"])
        elif kind == "app":
            launch(value)
        elif kind == "run":
            argv = built_in_here(value)
            if not argv:
                raise ValueError(f"That is not available on {system.name()}.")
            subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=system.no_window())
        elif kind == "url":
            webbrowser.open(value)
        elif kind == "key":
            press(VK[value[0]], value[1])
        elif kind == "lock":
            from jcc.voice_tools import lock_screen
            lock_screen()
        elif not seen and kind in ("desktop", "brightness", "screenshot"):
            raise ValueError({"desktop": "Showing the desktop", "brightness": "Changing the screen brightness",
                              "screenshot": "Taking a screenshot"}[kind] + " is not available on Linux yet.")
        elif not windows and kind == "volume":
            if system.kind() != "mac":
                raise ValueError("The volume is not available on Linux yet.")
            from jcc import mac
            return mac.volume() if value is None else mac.set_volume(value)
        elif not seen and kind == "focus":
            return None                           # other apps' windows cannot be seen here: the app is opened instead
        elif kind == "desktop" and not windows:
            from jcc import mac
            mac.show_desktop()
        elif kind == "desktop":
            import ctypes
            for code, up in ((0x5B, 0), (0x44, 0), (0x44, 2), (0x5B, 2)):
                ctypes.windll.user32.keybd_event(code, 0, up, 0)
        elif kind in ("volume", "brightness"):
            from jcc import winctl
            if kind == "volume":
                return winctl.volume() if value is None else winctl.set_volume(value)
            return winctl.brightness(value)
        elif kind == "live":                      # live mode on or off: the owner's own setting (the app starts or stops the watching)
            if value and system.kind() not in ("windows", "mac"):
                raise ValueError("Live mode is only available on Windows and a Mac for now.")
            from jcc import assistant
            assistant.configure(self.cfg, {"live": bool(value)})
        elif kind == "keys":                      # (a shortcut, only in a browser?): pressed in the window in front; its title, or None
            if not seen:
                return None                           # (the assistant says that it cannot)
            from jcc import winctl
            from jcc.computer import real_desktop
            from jcc.policy import OWN_WINDOW, PRIVATE_WINDOW
            from jcc.voice_tools import BROWSER
            rows = [row for row in winctl.windows() if not OWN_WINDOW.search(row["title"])]
            front = winctl.foreground()
            target = next((row for row in rows if row["handle"] == front), None) or self._meant(rows)
            if not target or PRIVATE_WINDOW.search(target["title"]) or (value[1] and not BROWSER.search(target["title"])):
                return None
            if winctl.foreground() != target["handle"] and not winctl.focus(target["handle"]):
                return None                           # never into whatever happens to be in front instead
            try:
                real_desktop().perform({"action": "key", "keys": system.shortcut(value[0])})
            except OSError as problem:                # (a Mac that has not allowed it yet says what to switch on)
                raise ValueError(str(problem)) from None
            return target["title"]
        elif kind == "focus":
            from jcc import winctl
            found = winctl.find_window(value)
            if found:
                winctl.focus(found["handle"])
            return found["title"] if found else None
        elif kind == "playing":                   # has this PC played anything in the last seconds? None: not known
            from jcc import pcsound
            return pcsound.shared.lately()
        elif kind == "screens":
            from jcc import screens
            return screens.screens()
        elif kind == "move":                      # a window onto another screen: (part of its title or "" for the one in front, which screen)
            from jcc import screens, winctl
            from jcc.policy import OWN_WINDOW
            title, where = value
            found = screens.screens()
            if len(found) < 2:
                raise ValueError("Only one screen is connected, so there is nowhere to move it.")
            row = winctl.find_window(title) if title else self._meant([r for r in winctl.windows() if not OWN_WINDOW.search(r["title"])], ask=True)
            if not row or OWN_WINDOW.search(row["title"]):
                return None
            here = screens.of_window(row["handle"], found)
            target = screens.choose(found, here, where)
            if not target:
                raise ValueError("I could not tell which screen you mean. There are " + screens.describe(found)[:-1].replace(" screens: ", ": ", 1) + ".")
            if here and target["number"] != here["number"] and not screens.move_window(row["handle"], target, found):
                raise ValueError("That window would not move.")
            return row["title"], target, bool(here and target["number"] == here["number"])
        elif kind == "ready":                     # (what to do, an app's name, where it goes): jcc/ready.py
            return self.ready.do(*value) if self.ready else None
        elif kind == "place":                     # a window into a half of its screen, all of it, or behind the others
            from jcc import arrange
            from jcc.voice_tools import _Windows
            if not seen:
                raise ValueError(arrange.NOT_HERE)
            if value[0] or not self.held:
                return arrange.place_named(value[0], value[1], _Windows())
            row = self._meant([one for one in arrange.listed(_Windows()) if not one["own"]], ask=True)     # ("this window")
            return arrange.place_named("", value[1], type("Meant", (_Windows,), {"all": lambda _self: [row] if row else []})())
        elif kind == "wifi":
            from jcc import wifi
            return wifi.check()
        elif kind == "weather":
            from jcc import memory
            return memory.weather(value)
        elif kind == "screenshot":
            from jcc import computer
            from jcc.policy import PRIVATE_WINDOW
            desktop = computer.real_desktop()
            if PRIVATE_WINDOW.search(desktop.window_title()):
                raise ValueError("A private window is in front, so I did not take a picture of it.")
            folder = Path.home() / "Pictures" / "JARVIS"
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / ("screenshot-" + self.now().strftime("%Y%m%d-%H%M%S") + ".png")
            target.write_bytes(desktop.capture()[2])
            return str(target)
        return None

    def _meant(self, rows: list, ask: bool = False) -> dict | None:
        """The window its owner means while JARVIS is in front: the first of `rows`, or with apps in its panels the one used
        last. Not known: None, or with ask a question."""
        said = self.held.meant() if self.held else {}
        if said.get("ask"):
            if ask:
                from jcc import apppanels
                raise ValueError(apppanels.which(said["ask"]) + ". Which one do you mean?")
            return None
        return next((row for row in rows if row["handle"] == said.get("window")), rows[0] if rows else None)

    # ------------------------------------------------------------------ recognising
    def _steps(self, allow_pc: bool) -> tuple:
        acting = (self._app_panel, self._get_ready, self._sound, self._levels, self._window, self._live, self._page, self._open, self._search) if allow_pc else ()
        return (self._custom, self._card, self._time, self._timers, *((self._camera,) if allow_pc else ()), self._panels, *acting, self._weather, self._wifi, self._sums, self._notes, self._ui)

    def handle(self, text: str, allow_pc: bool = True, asked: bool = False, saying=None) -> Result | None:
        """asked: JARVIS's last answer in this chat was a question, so "nothing" or "never mind" answer it.
        saying: called with a few words when something that takes seconds begins ("Putting on Yesterday.")."""
        said = normalise(text)
        if not said or len(said) > 140 or "\n" in text:
            return None
        with self._turn:
            self.asked, self._saying = asked, saying
            self.cased = normalise(text, True)   # the same words with the user's own capital letters, for things that are kept
            for step in self._steps(allow_pc):
                try:
                    result = step(said)
                except ValueError as problem:
                    return Result(str(problem))
                if result:
                    return result
        return None

    def probe(self, text: str, allow_pc: bool = True, asked: bool = False) -> list[str]:
        """Which quick actions would take these words (by name, in the order handle tries them), found without doing
        anything: no key is pressed, nothing is opened, kept or changed."""
        said = normalise(text)
        if not said or len(said) > 140 or "\n" in text:
            return []
        found = []
        with self._turn:
            kept = (self.act, self.reminders, self.cased, getattr(self, "asked", False))
            self.act, self.reminders, self._probing = _probe_act, _ProbeReminders(), True
            self.asked, self.cased = asked, normalise(text, True)
            try:
                for step in self._steps(allow_pc):
                    try:
                        hit = step(said)
                    except ValueError:
                        hit = True
                    except Exception:  # noqa: BLE001 - a stand-in answer a step did not expect: it is not counted
                        hit = None
                    if hit:
                        found.append(step.__name__.lstrip("_"))
            finally:
                self.act, self.reminders, self.cased, self.asked = kept
                self._probing = False
        return found

    def _time(self, said: str) -> Result | None:
        now = self.now()
        if re.fullmatch(r"(what(?:'s| is) the time|what time is it|what is the time now|time now|tell me the time|current time|the time)", said):
            return Result("It's " + now.strftime("%I:%M %p").lstrip("0") + ".")
        if re.fullmatch(r"(what(?:'s| is) (?:the|today's) date|what day is it(?: today)?|what(?:'s| is) today|today's date|what date is it(?: today)?|what(?:'s| is) the day today)", said):
            return Result("It's " + now.strftime("%A, %d %B %Y").replace(" 0", " ") + ".")
        return None

    def _timers(self, said: str) -> Result | None:
        match = re.fullmatch(r"(?:cancel|stop|clear|delete|remove) (all (?:my |the )?|the |my |a |an )?(?:(timers and reminders|reminders and timers)|(?:(.+?) )?(timer|reminder)(s?))", said)
        if match:
            return self._cancel(*match.groups())
        match = re.fullmatch(r"(?:set|start|put|make) (?:a |an |the )?timer (?:for|of) (.+)", said) or re.fullmatch(r"timer (?:for )?(.+)", said) or \
            re.fullmatch(r"(?:set |start )?(?:a |an )?(.+?) timer", said)
        if match:
            # Only when the whole sentence is the timer: "ten minutes", or "ten minutes called tea". Anything more goes to the assistant.
            seconds, label = rem.pure_duration(match.group(1)), ""
            named = re.fullmatch(r"(.+?) (?:called|named|labelled|labeled|for) (?:the |my )?([\w' -]{2,40})", match.group(1))
            if not seconds and named and not re.search(r"\b(and|then|after|also)\b", named.group(2)):
                seconds, label = rem.pure_duration(named.group(1)), named.group(2).strip()
            if re.fullmatch(r"(?:0|zero|no|-\d+|minus \S+) (?:seconds?|minutes?|hours?)", match.group(1)):
                return Result("A timer needs at least one second.")
            if seconds:
                made = self.reminders.add(label[:1].upper() + label[1:] if label else "Timer", time.time() + seconds, "timer", self._keeps())
                return Result(f"Timer set for {rem.spoken_span(seconds)}.", ["Set a timer"], reminder=made["id"])
            return None
        match = re.fullmatch(r"remind me (?:to |about |that )?(.+?) (in .+|at .+|tomorrow.*)", self.cased, re.I) or \
            re.fullmatch(r"remind me (in .+?|at .+?|tomorrow(?: at [\d:apm. ]+)?) (?:to |about |that )(.+)", self.cased, re.I)
        if match:
            first, second = match.group(1), match.group(2)
            when, what = (first.lower(), second) if re.match(r"(in|at|tomorrow)\b", first, re.I) else (second.lower(), first)
            due, today = None, self.now().date()
            if when.startswith("in "):
                seconds = rem.pure_duration(when[3:])
                due, today = (time.time() + seconds if seconds else None), datetime.fromtimestamp(time.time()).date()   # counted from the real clock
            else:
                due = rem.pure_clock(when, self.now())
            if due:
                made = self.reminders.add(what, due, "reminder", self._keeps())
                at = datetime.fromtimestamp(due)
                day = "" if at.date() == today else " tomorrow" if (at.date() - today).days == 1 else at.strftime(" on %A")
                return Result(f"I'll remind you to {what} at {at.strftime('%I:%M %p').lstrip('0')}{day}.", ["Set a reminder"], reminder=made["id"])
            return None
        if re.fullmatch(r"(?:what|which|list|show|tell me)(?: are| me)?(?: my| the)? (?:timers|reminders)(?: do i have| are set| are running| are on| i have)?", said):
            rows = self.reminders.listing()
            if not rows:
                return Result("You have no timers or reminders.")
            return Result("You have " + "; ".join(self._waiting(r) for r in rows[:5]) + ".", kept=any(r.get("kept") for r in rows[:5]),
                          chats=tuple(r.get("chat") for r in rows[:5]))
        return None

    def _keeps(self) -> bool:
        """Whether what is saved now stays on this computer: this chat used a note that does."""
        from jcc import phone_rooms
        return bool(self.chat) and not self._probing and bool(phone_rooms.kept_from(self.cfg, self.chat))

    def _cancel(self, which: str | None, both: str | None, label: str | None, kind: str | None, many: str | None) -> Result | None:
        """"Cancel the timer" never takes a reminder with it, and with several set it asks which one."""
        rows = [r for r in self.reminders.listing() if both or r.get("kind") == kind]
        if label:
            seconds = rem.pure_duration(label)
            hits = [r for r in rows if (abs(r["due"] - r.get("made", 0) - seconds) < 2 if seconds else label in r["text"].lower())]
            if not hits:
                return Result(f"There is no {label} {kind}.") if seconds else None      # (other words: the assistant works out what was meant)
            rows = hits
        elif len(rows) > 1 and not both and not many and not (which or "").startswith("all"):
            return Result(f"You have {len(rows)} {kind}s: " + "; ".join(self._waiting(r) for r in rows[:5]) + f". Say which one, or \u201ccancel all {kind}s\u201d.", kept=any(r.get("kept") for r in rows[:5]),
                          chats=tuple(r.get("chat") for r in rows[:5]))
        if not rows:
            return Result("There was nothing to cancel.")
        for row in rows:
            self.reminders.cancel(ident=row["id"])
        what = "timers and reminders" if both else kind + ("s" if len(rows) != 1 else "")
        return Result("Cancelled." if len(rows) == 1 else f"Cancelled {len(rows)} {what}.", ["Cancelled " + (what if both or len(rows) != 1 else f"a {kind}")])

    @staticmethod
    def _waiting(row: dict) -> str:
        return ("a timer" if row["text"] == "Timer" else row["text"]) + " in " + rem.spoken_span(max(1, row["due"] - time.time()))

    def _sound(self, said: str) -> Result | None:
        if re.fullmatch(r"(?:turn (?:it |the volume |the sound )?up|volume up|louder|make it louder|increase (?:the )?volume|raise (?:the )?volume|turn up the volume)", said):
            self.act("key", ("volume_up", 5))
            return Result("Louder.", ["Turned the volume up"])
        if re.fullmatch(r"(?:turn (?:it |the volume |the sound )?down|volume down|quieter|softer|make it quieter|decrease (?:the )?volume|lower (?:the )?volume|turn down the volume)", said):
            self.act("key", ("volume_down", 5))
            return Result("Quieter.", ["Turned the volume down"])
        if re.fullmatch(r"(?:un)?mute(?: it| the sound| the volume| my (?:pc|computer|laptop))?", said):
            self.act("key", ("volume_mute", 1))
            return Result("Done.", ["Toggled mute"])
        if re.fullmatch(r"(?:pause|unpause|resume|continue|keep playing|carry on)(?: (?:the |my |this |that )?(?:music|song|video|track|audio|movie|film|show|episode|it|playing))?|"
                        r"(?:pause|stop|hold) (?:it|that|this)(?: for (?:a )?(?:second|moment|minute|bit))?|play|(?:play|resume|continue)(?: playing)? (?:the |my |this |that )?(?:music|song|video|track|audio|movie|film|show|episode)|"
                        r"(?:stop|continue) (?:the |my |this |that )?(?:music|song|video|track|audio|movie|film|show|episode)", said):
            stops = re.match(r"(?:pause|stop|hold)\b", said)
            what = re.search(r"\b(music|song|video|track|audio|movie|film|show|episode)\b", said)
            # The key is a toggle. With nothing playing on this PC (the film is on the television), "pause" would START
            # whatever was last paused here; and "resume" while something plays would stop it. Where that is known
            # (a voice chat has been listening), the key is only pressed when it does what was asked.
            playing = self.act("playing")
            if playing is False and stops:
                return Result(f"Nothing is playing on this {system.computer()}, so there is nothing for me to " + ("stop" if stops.group(0) == "stop" else "pause") + ".")
            if playing is True and not stops:
                return Result("It is already playing.")
            self.act("key", ("play_pause", 1))
            # Said at once, so it is clear what was understood: "Pausing the movie." (The key itself does not say whether
            # something was playing, so this says what was asked for.)
            doing = "Stopping" if stops and stops.group(0) == "stop" else "Pausing" if stops else "Playing" if said == "play" else "Resuming"
            return Result(doing + (" the " + what.group(1) if what else "") + ".", ["Play or pause"])
        if re.fullmatch(r"(?:next|skip)(?: (?:the |this )?(?:song|track|one|video))?|(?:play (?:the )?)?next (?:song|track)", said):
            self.act("key", ("next", 1))
            return Result("Next.", ["Next track"])
        if re.fullmatch(r"(?:previous|last|go back(?: a| one)?)(?: (?:the )?(?:song|track|one))|play (?:the )?previous (?:song|track)", said):
            self.act("key", ("previous", 1))
            return Result("Going back.", ["Previous track"])
        return None

    def _levels(self, said: str) -> Result | None:
        match = re.fullmatch(r"(?:(?:set|turn|change|put|make) )?(?:the )?(volume|sound|brightness)(?: level)? (?:to |at )?(\d{1,3})(?: ?%| percent)?", said)
        if match:
            what, level = ("brightness" if match.group(1) == "brightness" else "volume"), min(100, int(match.group(2)))
            now = self.act(what, level)
            return Result(f"{what.title()} {now if isinstance(now, int) else level} percent.", [f"Set the {what} to {level} percent"])
        if re.fullmatch(r"(?:what(?:'s| is) the|how (?:loud|high) is the) (?:volume|sound)(?: level)?(?: now| at)?", said):
            return Result(f"The volume is {self.act('volume', None)} percent.")
        up = re.fullmatch(r"(?:(?:turn|make) (?:the |my )?(?:screen|display) )?brighter|(?:turn )?(?:the )?brightness up|(?:increase|raise) (?:the )?(?:screen )?brightness|turn up (?:the )?brightness", said)
        down = re.fullmatch(r"(?:(?:turn|make) (?:the |my )?(?:screen|display) )?(?:dimmer|darker)|(?:turn )?(?:the )?brightness down|(?:dim|darken) (?:the |my )?(?:screen|display)|"
                            r"(?:decrease|lower|reduce) (?:the )?(?:screen )?brightness|turn down (?:the )?brightness", said)
        if up or down:
            current = self.act("brightness", None)
            target = max(0, min(100, (current if isinstance(current, int) else 50) + (20 if up else -20)))
            now = self.act("brightness", target)
            return Result(f"Brightness {now if isinstance(now, int) else target} percent.", ["Changed the screen brightness"])
        return None

    def _weather(self, said: str) -> Result | None:
        match = re.fullmatch(r"(?:what(?:'s| is) the |how(?:'s| is) the |tell me the |check the )?weather(?: like)?(?: today| now| right now| tomorrow)? "
                             r"(?:in|at|for) ([\w .,'-]{2,60}?)(?: today| now| right now| tomorrow)?", said)
        if not match or re.search(r"\band\b|,", match.group(1)):
            return None
        self._say_now("Checking the weather.")
        try:
            lines = str(self.act("weather", match.group(1)) or "").split("\n")
        except ValueError:
            return None   # an unknown place, or the service is down: let the assistant deal with it
        if not lines[0]:
            return None
        later = lines[2] if "tomorrow" in said and len(lines) > 2 else lines[1] if len(lines) > 1 else ""
        return Result((lines[0] + " " + later).strip(), ["Checked the weather"], panel=("weather", {"place": match.group(1)}))

    def _wifi(self, said: str) -> Result | None:
        """"Why is my Wi-Fi slow?": looked at on this computer (jcc/wifi.py), so no AI is needed, which may be what is out of reach."""
        net = r"(?:(?:the |my |our )?(?:home )?(?:wi-? ?fi|internet|network)(?: connection| signal)?)"
        how = r"(?:being |running |going |acting )?(?:(?:so|this|very|really|super|too|a bit|quite) )*(?:slow|bad|terrible|awful|weak|laggy|unstable|spotty|patchy|up)"
        drops = r"(?:keeps? (?:dropping|disconnecting|cutting out|going (?:down|off|out|away)|stopping)(?: out| off)?|(?:is )?dropping(?: out)?)"
        when = r"(?:,? (?:today|now|right now|again|lately|here|in (?:the |my )?(?:\w+ ?){1,2}|upstairs|downstairs))*"
        also = r"(?:[,.;?!]* (?:what(?:'s| is) (?:wrong|going on|the (?:matter|problem))|why(?: is that)?|(?:can|could) you (?:check|look|have a look|take a look)(?: (?:at )?(?:it|that|why))?|check (?:it|why)|help|any idea why))?"
        if system.kind() == "linux" or not re.fullmatch(
                rf"(?:why(?:'s| is) {net} {how}{when}|why does {net} {drops}{when}|{net} (?:is|(?:is|keeps) being|has been|feels|seems) {how}{when}{also}|{net} {drops}{when}{also}|"
                rf"(?:what(?:'s| is) wrong with|check|test|diagnose|look at) {net}(?: for me)?{when}|(?:is|how(?:'s| is)) {net}(?: ok| okay| slow| working| doing)?{when}|"
                rf"how (?:strong|good) is {net}{when})", said.replace("whats ", "what's ")):
            return None
        self._say_now("Checking your Wi-Fi.")
        found = self.act("wifi")
        if found and re.search(rf"{net} {drops}", said):      # (one look sees how it is now, not what cuts it off)
            found = str(found).replace(" If only one site or app is slow, the trouble is most likely there. I did not test the download speed.", "") + " One look cannot show why it drops: ask me again the moment it does."
        return Result(str(found), ["Checked the Wi-Fi"]) if found else None

    def _window(self, said: str) -> Result | None:
        match = re.fullmatch(r"switch (?:back )?(?:over )?to (?:the |my )?(.+?)(?: window| app)?", said)
        if match and len(match.group(1)) <= 40:
            title = self.act("focus", match.group(1))
            if title:
                return Result("Here it is.", ["Switched to " + str(title)[:60]])
            return self._open("open " + match.group(1))
        if re.fullmatch(r"lock(?: (?:the|my|this))?(?: (?:pc|computer|laptop|screen|device))?", said):
            self.act("lock")
            return Result("Locked.", ["Locked the " + system.computer()])
        if re.fullmatch(r"show (?:me )?(?:the |my )?desktop|minimi[sz]e (?:everything|all|all (?:the )?windows)", said):
            self.act("desktop")
            return Result("Done.", ["Showed the desktop"])
        placed = self._placed(said)
        if placed:
            return placed
        # More than one screen: "move this to the other screen", "put Chrome on my laptop screen", "send it to screen 2".
        match = re.fullmatch(r"(?:move|put|send|bring|throw|shift|drag) (?:(this|that|it|this window|that window|the window)|(?:the |my )?(.+?)(?: window| app)?) "
                             r"(?:over )?(?:on ?to|to|on) (?:the |my )?((?:.+ )?(?:screen|monitor|display)(?: (?:number )?\w+)?|laptop)", said)
        if match and len(match.group(2) or "") <= 40:
            moved = self.act("move", (match.group(2) or "", match.group(3)))
            if moved:
                title, target, already = moved
                place = "the laptop screen" if target.get("builtin") else "the main screen" if target.get("main") else f"screen {target['number']}"
                return Result(f"It is already on {place}." if already else f"Moved it to {place}.", ["Moved " + str(title)[:60] + " to " + place])
            if match.group(2):
                return Result(f"I could not find a window called {match.group(2)}.")
        if re.fullmatch(r"(?:how many|which|what) (?:screens|monitors|displays) (?:do i have|are (?:there|connected|plugged in|attached)|have i got)(?: (?:right )?now)?", said):
            from jcc import screens
            found = self.act("screens") or []
            return Result(screens.describe(found).replace("2 screens:", "Two screens:").replace("3 screens:", "Three screens:") if found else "I could not tell which screens are connected.")
        if re.fullmatch(r"(?:take|grab|capture|save) (?:a |one )?(?:screenshot|screen shot|picture of (?:the|my) screen)", said):
            saved = self.act("screenshot")
            return Result("Saved a screenshot to your Pictures folder.", ["Saved " + (Path(saved).name if saved else "a screenshot")], private=True)
        return None

    def _placed(self, said: str) -> Result | None:
        """"Put Spotify on the left half", "make this full screen", "put that behind the others"."""
        from jcc import arrange
        match = re.fullmatch(r"(?:put|move|send|snap|place|drag|make) (this|that|it|this window|that window|the window|(?:the |my )?.{2,40}?)(?: window| app)? "
                             r"((?:(?:on|to|onto|in|into|at|over to) )?(?:the )?(?:left|right|full ?screen|full|maximi[sz]ed|whole screen|behind|back|background)\b.{0,30})", said)
        place = arrange.place_in(match.group(2)) if match else ""
        if not place:
            return None
        name = re.sub(r"^(?:the|my) ", "", match.group(1))
        name = "" if name in ("this", "that", "it", "window", "this window", "that window") else name
        got = self.act("place", (name, place))
        if self._probing:
            return Result("Done.")
        if got is None:
            return Result(f"I could not find a window called {name}." if name else "There is no window to move.")
        title, moved = got
        if not moved:
            return Result(f"{name.title() if name else 'That window'} would not go {arrange.GOES[place]}.")
        return Result({"left": "On the left.", "right": "On the right.", "full": "Full screen.", "behind": "It’s behind the others."}[place],
                      ["Put " + str(title)[:60] + " " + arrange.GOES[place]])

    # ------------------------------------------------------------------ the email on the card (jcc/cards.py)
    def _card(self, said: str) -> Result | None:
        """"Send it", "discard it" and "show me the draft", only while a draft made in this chat is on its card. What goes out is the card's own
        text. Anything else said about it is for the assistant, which can change the draft."""
        order = self.cards.order(said) if self.cards and self.chat and self.cards.writing(self.chat) else ""
        if not order:
            return None
        self.act("card", order)
        if order == "show":
            return Result("Here is the draft.", ["Showed the draft again"])
        return Result("Sending it.", ["Sent the email on the card on its way"]) if order == "send" else Result("Okay, I threw that draft away.", ["Discarded the draft"])

    # ------------------------------------------------------------------ the camera panel (jcc/camera.py)
    def _camera(self, said: str) -> Result | None:
        """The camera on and off, and boxes taken off the picture. What is in front of it is for the assistant to look at."""
        if not self.camera:
            return None
        if re.fullmatch(r"(?:please )?(?:(?:open|start|show|pull up|bring up|turn on|switch on) (?:the |my |up the )?(?:camera|webcam)|(?:turn|switch) (?:the |my )?(?:camera|webcam) on|camera on)(?: please)?", said):
            self.act("camera", "open")
            return Result("Opening the camera.", ["Opened the camera panel"])
        if not self.camera.on:
            return None
        if re.fullmatch(r"(?:please )?(?:(?:close|stop|hide|put away|turn off|switch off) (?:the |my )?(?:camera|webcam)|(?:turn|switch|put) (?:the |my )?(?:camera|webcam) (?:off|away)|camera off)(?: please)?", said):
            self.act("camera", "close")
            return Result("The camera is off.", ["Turned the camera off"])
        names = self.camera.names
        things = r"(?:all )?(?:of )?(?:the |those |these )?(?:boxes|box|labels|highlights|highlighting)"
        match = re.fullmatch(rf"(?:take|clear|remove|get rid of|hide|turn off) (?:off )?{things}(?: off| away)?(?:,? (?:except|but|apart from|except for|but not)(?: for)? (.+))?", said)
        if match and names:
            keep = match.group(1) or ""
            if keep:
                keep = re.sub(r"^(?:for )?(?:the )?(?:box )?(?:on |around )?", "", keep)
        else:
            match = re.fullmatch(r"(?:only keep|keep only|just keep|leave only|only highlight|just highlight) (?:the )?(?:box (?:on|around) )?(.+)", said)
            keep = match.group(1) if match and names else None
        if keep is None:
            match = re.fullmatch(r"(?:take|remove|clear) the (?:box|label|highlight) (?:off|from|on|around) (.+?)(?: off| away)?|unhighlight (.+)", said)
            if not match or not names:
                return None
            from jcc.camera import picks
            if not picks(names, match.group(1) or match.group(2)):
                return None
            self.act("camera", ("", match.group(1) or match.group(2)))
            return Result("", ["Took a box off the camera picture"])
        if keep:
            from jcc.camera import picks
            if not picks(names, keep):
                return None                       # (not one of them: the assistant can look)
        self.act("camera", (keep, ""))
        return Result("", ["Took boxes off the camera picture"])

    # ------------------------------------------------------------------ the panels JARVIS pulls up in Talk (jcc/static/nova-pullup.js)
    def _panels(self, said: str) -> Result | None:
        """Only while talking: what is pulled up is made bigger, put away or brought back, and the everyday ones are opened,
        with no AI asked. "That" is a panel only when one is up; anything else said about "that" goes on as before."""
        if self.panels is None:
            return None
        up, gone = self.panels.get("open") or [], self.panels.get("gone") or []

        def order(verb: str, words: str | None, among: list) -> Result | None:
            words = re.sub(r"^(?:the|my|your) | (?:panel|one|window)$", "", str(words or "").strip())
            words = "" if words in ("that", "it", "this", "them", "panel") else words
            if not among or (words and not any(all(w in str(one) for w in words.split()) for one in among)):
                return None
            return Result("", ui=f"pull:{verb} {words}".strip())
        if up:
            if re.fullmatch(r"(?:put|take|send|clear) (?:(?:it|them|that) all|everything|all of (?:it|them|that|those)|all (?:the |those |these )?panels|(?:the|those|these) panels)(?: away)?|"
                            r"(?:close|hide) (?:all (?:of )?(?:the |those |these )?panels|the panels|them all)|clear the panels", said):
                return Result("", ui="pull:clear")
            match = re.fullmatch(r"(?:give|let) (?:me )?(.+?) (?:back|go|out)(?: to me)?|let go of (.+)|(?:take|get) (.+?) out(?: of (?:the|its|that) panel)?", said)
            apps = [one for one in up if str(one).startswith("app ")]
            if match and apps:
                return order("free", match.group(1) or match.group(2) or match.group(3), apps)
            match = re.fullmatch(r"make (.+?) (?:a (?:bit|little) |much |even )?(?:bigger|larger|big|full ?screen)|(?:enlarge|expand|blow up|zoom in on) (.+)|(bigger|larger)", said)
            if match:
                return order("bigger", match.group(1) or match.group(2), up)
            match = re.fullmatch(r"make (.+?) (?:a (?:bit|little) |much )?(?:smaller|small)(?: again)?|(?:shrink) (.+)|(smaller)", said)
            if match:
                return order("smaller", match.group(1) or match.group(2), up)
            match = re.fullmatch(r"(?:put|take|send) (.+?) (?:away|back)|(?:close|hide|dismiss|put away) (.+)", said)
            if match and not re.fullmatch(r"(?:the )?(?:tab|window|side panel|pane|app|browser tab)", match.group(1) or match.group(2)):
                return order("away", match.group(1) or match.group(2), up)
        if gone:
            match = re.fullmatch(r"(?:bring|get|put) back (.+)|(?:bring|get|pull|put) (.+?) back(?: up)?|show (?:me )?(.+?) again", said)
            if match:
                return order("back", match.group(1) or match.group(2) or match.group(3), gone)
        match = re.fullmatch(r"(?:pull up|bring up|show me|show|put up|let me see) (?:the |my |today'?s )?(.{2,60}?)(?: panel)?(?: for me)?", said)
        return self._pulled(match.group(1)) if match else None

    def _app_panel(self, said: str) -> Result | None:
        """"Open Spotify as a panel", and in Talk or typed "pull up Notepad": an app of this PC, held in a panel (jcc/apppanels.py).
        "Open Spotify" alone opens it as always."""
        if not self.held:
            return None
        said = re.sub(r"[^\w)+#]+$", "", said)            # ("... as a panel!! 🎵")
        match = re.fullmatch(r"(?:please )?(?:open|pull up|bring up|show(?: me)?|put(?: up)?|launch|start|run|hold|get)(?: up)? (?:the |my )?(.{2,60}?)(?: app| application| program| window)?(?: up)? "
                             r"(?:as|in|into|on) (?:a |the |another |its own )?(?:side )?panel(?: (?:here|in here|beside you|next to you|for me))?(?: please)?", said)
        name = match.group(1) if match else ""
        if match and self.panels is not None:
            own = self._pulled(name)               # (the weather, the day: JARVIS has panels of its own for those)
            if own:
                return own
        if not match:
            match = re.fullmatch(r"(?:please )?pull (?:up (?:the |my )?(.+?)(?: app| application| program)?|(?:the |my )?(.+?)(?: app| application| program)? up)(?: for me)?(?: please)?", said) if self.panels is not None or self.typed and self.held.host_can() else None
            name = (match.group(1) or match.group(2)) if match else ""
            site = name in SITES and (self.apps.find(name) or ("",))[0] != ALIASES.get(name, name)       # (as with "open Spotify": the app when it is here)
            if not name or site or re.search(r"\b(?:and|then|after|with|in|on|to|for|from|into|which|that|it|this|file|folder|project|chat|panel|tab|window)\b|,", name) or \
                    re.fullmatch(r"(?:today'?s )?(?:weather|forecast|calendar|schedule|agenda|day|reminders|mail|email|emails|inbox|news|time|date|camera|webcam)(?: today| for today)?", name):
                return None
        if name in ("it", "that", "this") or self._told_about(name):
            return None
        app = self.held.known(name)
        if not app:
            return None                            # (the assistant knows what else may be meant, or asks)
        instead = self.act("panel", name)
        return Result(instead or f"Opening {app[0]}.", [f"Opened {app[0]}" if instead else f"Opening {app[0]} as a panel"], held="" if instead else app[0])

    def _pulled(self, what: str) -> Result | None:
        from jcc import pull
        town = re.fullmatch(r"(?:weather|forecast)(?: (?:in|for|at) ([\w .'-]{2,60}?))?(?: (?:today|now|right now|tomorrow))?", what)
        if town and town.group(1):
            return self._weather("weather in " + town.group(1))
        if town:
            if not pull.last_place(self.cfg):
                return Result("Which town? Say “the weather in Pune”, for example, and I’ll remember it.")
            return Result("Here’s the weather.", ["Pulled up the weather"], panel=("weather", {}))
        if re.fullmatch(r"(?:day|calendar|schedule|agenda|reminders|plan for today|plans for today)(?: today| for today)?", what):
            return Result("Here’s your day.", ["Pulled up your day"], panel=("day", {}))
        if re.fullmatch(r"(?:coding |last |latest )?(?:job|build)(?: progress)?|progress(?: of the (?:job|build))?|(?:coding )?agents", what):
            return Result("Here it is.", ["Pulled up the coding job"], panel=("job", {}))
        shape = re.fullmatch(r"(?:an? )?(?:(?:3d|three d|spinning|turning) )(?:model of (?:an? )?)?([a-z ]{3,24}?)|(?:an? )?([a-z ]{3,24}?) in (?:3d|three d)", what)
        name = pull.shape((shape.group(1) or shape.group(2)) if shape else "")
        return Result("Here you go.", ["Pulled up a shape"], panel=("shape", {"name": name})) if name else None

    # ------------------------------------------------------------------ "get everything ready" (jcc/ready.py)
    def _get_ready(self, said: str) -> Result | None:
        """Opens the apps their owner chose for this. "Add Discord to that" means the list only when it is what was just on
        screen; "my ready list" always does."""
        LIST = r"(?:my |the |that |your )?(?:ready list|list of (?:my )?apps|get(?:ting)? everything ready(?: list)?|everything ready(?: list)?)"
        if re.fullmatch(r"(?:just )?(?:get|make) (?:everything|it all|things|all my (?:apps|stuff)|my (?:apps|stuff|setup|workspace|desk|computer))(?: all)? (?:ready|set up)(?: for me)?|"
                        r"(?:get|set) me (?:all )?(?:set )?up|(?:just )?set (?:everything|it all) up(?: for me)?|open (?:all )?my usual(?: apps| stuff| things)", said):
            rows = self.act("ready", ("run", "", ""))
            return Result("Getting everything ready." if rows or self._probing else "What should I open? Pick it here, and I’ll remember it.", ["Got everything ready" if rows else "Asked what to open"])
        if re.fullmatch(r"(?:show|change|edit|open|set up|let me change)(?: me)? (?:" + LIST + r"|what (?:you open|opens|gets opened)(?: when i say get everything ready)?)", said):
            self.act("ready", ("show", "", ""))
            return Result("Here’s the list.", ["Showed the ready list"])
        add = re.fullmatch(r"(?:add|also open|put) (.{2,80}?) (?:to|on|in) (that|it|the list|that list|" + LIST + r")(?: (?:too|as well))?(?:,? (?:and put it )?((?:on |to )?(?:the )?(?:left|right|full ?screen|behind)\b.{0,24}))?", said)
        off = None if add else re.fullmatch(r"(?:take|remove|drop|delete) (.{2,80}?) (?:off|from|out of) (that|it|the list|that list|" + LIST + r")", said)
        match = add or off
        if not match:
            return None
        if match.group(2) in ("that", "it", "the list", "that list") and not (self.ready and self.ready.recent()):
            return None
        from jcc import arrange
        place = arrange.place_in(add.group(3)) if add and add.group(3) else ""
        one = self.act("ready", ("add" if add else "remove", match.group(1), place)) or {}
        name = one.get("name") or match.group(1).title()
        return Result(f"Added {name}{', ' + arrange.GOES[one['place']] if one.get('place') in arrange.GOES else ''}." if add else f"Took {name} out.",
                      [("Added " if add else "Took out ") + name])

    def _live(self, said: str) -> Result | None:
        """Live mode on and off, by voice or typing (jcc/liveview.py). Turning it on says what it does: from then on what
        the window in front shows goes to the AI with each request."""
        on = LIVE_ON.fullmatch(said)
        off = re.fullmatch(r"(?:turn off|switch off|stop|disable|end|leave|exit|close) (?:the )?live(?: mode| view)?|live(?: mode| view)? off|"
                           r"stop (?:watching|reading|looking at) (?:my |the )?screen|(?:turn|switch) (?:the )?live(?: mode| view)? off", said)
        if not (on or off):
            if re.fullmatch(r"is (?:the )?live (?:mode|view) (?:on|off|running|active)|are you (?:watching|reading) (?:my |the )?screen", said):
                from jcc import assistant
                if assistant.settings(self.cfg).get("live"):
                    return Result("Yes, live mode is on. Say \"live mode off\" to stop.")
                return Result("No, live mode is off. I'm not reading your screen.")
            return None
        if getattr(self, "_probing", False):
            return Result("Done.")
        self.act("live", bool(on))
        if on:
            return Result("Live mode is on. I'm reading the names of the buttons and boxes in the window in front. When you ask for something "
                          "in that window, they go to the AI with your request. Say \"live mode off\" to stop.", ["Turned live mode on"])
        return Result("Live mode is off. I've stopped reading your screen.", ["Turned live mode off"])

    def _page(self, said: str) -> Result | None:
        """What a person does with one key in a browser or on a page, done with that key at once: no AI is asked. (Each of
        these was three to four seconds of thinking, and "scroll down" is not a thing to think about.) In anything but a
        browser the tab and page commands are left to the assistant, which can see what the window is."""
        for pattern, keys, browser, done in PAGE_KEYS:
            if re.fullmatch(pattern, said):
                if getattr(self, "_probing", False):
                    return Result("Done.")
                title = self.act("keys", (keys, browser))
                return Result("Done.", [done + " in " + str(title)[:60]]) if title else None
        return None

    def _open(self, said: str) -> Result | None:
        match = re.fullmatch(r"(?:open|launch|start|run|go to|bring up|pull up|fire up|show me)(?: up)? (?:the |my )?(.+?)(?: app| application| program| website| site)?", said)
        if not match:
            return None
        name = match.group(1).strip()
        if re.search(r"\b(and|then|after|with|in|on|to|for|from|into|which|that|file|folder|project|chat|panel|tab|window)\b|,", name) or len(name) > 40:
            return None
        if re.search(r"\b(?:it|this|these|those|them|one|ones|again|same|last|other|next|previous)\b", name) and name not in BUILT_IN and \
                (self.apps.find(name) or ("",))[0].lower() != name:
            return None        # ("open it", "open the other one", "open that again": the assistant knows what is meant; "This PC" is an app)
        if re.match(r"show me|pull up|bring up", said) and re.fullmatch(r"(?:the |my |today'?s )?(?:weather|forecast|calendar|schedule|agenda|day|reminders|mail|email|emails|inbox|news|time|date)(?: today| for today)?", name):
            return None        # ("show me the weather" wants the weather, not the Weather app)
        if name in BUILT_IN:
            self.act("run", BUILT_IN[name])
            return Result("Opening " + name + ".", ["Opened " + name])
        if self._told_about(name):
            return None        # the user has said something about this one ("open Netflix in the browser"): the assistant knows how they want it
        found = self.apps.find(name)
        if name in SITES and not (found and found[0] == ALIASES.get(name, name)):
            # "Open Google" is the website, not the first app whose name begins with it (Google Chrome).
            self.act("url", SITES[name])
            return Result("Opening " + name.title() + ".", ["Opened " + SITES[name]])
        if found:
            self.act("app", found[1])
            return Result("Opening " + found[0].title() + ".", ["Opened " + found[0].title()])
        if name in FALLBACK and built_in_here(FALLBACK[name]):
            self.act("run", FALLBACK[name])
            return Result("Opening " + name.title() + ".", ["Opened " + name.title()])
        if re.fullmatch(r"(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|in|io|ai|co|edu|gov|app|dev|tv|me|uk|us)(?:/\S*)?", name):
            self.act("url", "https://" + name)
            return Result("Opening " + name + ".", ["Opened " + name])
        return None

    def _told_about(self, name: str) -> bool:
        """Whether the user has told JARVIS something about this app or site (remembered facts). Then the assistant decides."""
        try:
            from jcc import memory
            return any(re.search(r"\b" + re.escape(name) + r"\b", fact, re.I) for fact in memory.facts(self.cfg))
        except (OSError, ValueError):
            return False

    def _search(self, said: str) -> Result | None:
        from jcc.music import VAGUE
        match = re.fullmatch(r"(?:play|put on|watch|show me)(?: me)? (?:a |an |the |some )?(.+?)(?: videos?)? on youtube", said)
        if match and len(match.group(1)) <= 100 and not VAGUE.search(match.group(1)):
            # "Play ..." means play it: the first video starts, instead of a page of results to choose from.
            self._say_now(f"Putting on {self._as_said(match.group(1))}.")
            found = self.act("video", match.group(1))
            if found:
                return Result(f"Playing {found[0][:80]}." if found[0] else f"Playing {match.group(1)} on YouTube.", [f"Opened {found[1]}"])
            self.act("url", SEARCH["youtube"].format(quote(match.group(1))))       # no video could be picked: at least the results are shown
            return Result(f"Here's {match.group(1)} on YouTube.", [f"Searched YouTube for {match.group(1)}"])
        match = re.fullmatch(r"(?:play|put on) (?:the song |the track )?(.+?) (?:on|in|with|using) (?:the )?spotify(?: app)?", said)
        where = "spotify"
        if not match:
            # A song and who it is by, with no place named: it is played where the owner's music is, with no AI in between.
            # (Anything that may be more than a song, or that they have told JARVIS how they want, is the assistant's.)
            match = re.fullmatch(r"(?:play|put on) (?:me )?(?:the song |the track )?((?!(?:an?|some|something|anything|everything|more|one|any|the (?:new|newest|latest|last|first|best|other|one)|(?:songs?|tracks?) by)\b)"
                                 r"(?:(?!\b(?:songs|music|by|and|then|on|in|with|using|from|after|video|film|movie|episode|show|series|book|"
                                 r"audiobook|podcast|playlist|album|game|trailer|next|every|my)\b).)+ by (?:(?!\b(?:then|on|with|using|from|after|at|in)\b).)+)", said)
            if match and any(self._told_about(word) for word in ("spotify", "music", "songs", "youtube")):
                return None
            where = ""
        if match and len(match.group(1)) <= 100:
            if VAGUE.search(match.group(1)):
                return None        # "play it on Spotify": the assistant knows what "it" is
            self._say_now(f"Putting on {self._as_said(match.group(1))}.")
            told = str(self.act("music", (match.group(1), where)) or "")
            playing = re.search(r'(?:Now playing (?:in Spotify|on (YouTube)): |already playing )"(.+)"', told)
            if playing:
                place = playing.group(1) or "Spotify"
                return Result(f"Playing {playing.group(2)} on {place}.", ["Played it " + ("on YouTube" if playing.group(1) else "in Spotify")])
            if not where and "Spotify" not in told:
                return Result(f"I could not find {self._as_said(match.group(1))} to play. Tell me the exact song and artist and I'll try again.",
                              ["Looked for " + match.group(1)])
            return Result(f"I searched Spotify for {match.group(1)}, but it did not start playing. Tell me the exact song and artist and I'll try again.",
                          ["Searched Spotify for " + match.group(1)])
        sites = "|".join(sorted((re.escape(name) for name in SEARCH), key=len, reverse=True))
        match = re.fullmatch(r"(?:search|look up|look for|find)(?: for| up)? (.+?) (?:on|in) (?:the )?(" + sites + r")", said)
        site, query = None, None
        if match:
            query, site = match.group(1), match.group(2)
        else:
            match = re.fullmatch(r"(google|youtube|wikipedia) (.+)", said)
            if match:
                site, query = match.group(1), match.group(2)
        if not site or not query or len(query) > 100 or VAGUE.search(query):
            return None            # ("search for it on Netflix": the assistant knows what "it" is)
        self.act("url", SEARCH[site].format(quote(query)))
        return Result(f"Here's {query} on {site.title()}.", [f"Searched {site.title()} for {query}"])

    def _sums(self, said: str) -> Result | None:
        match = re.fullmatch(r"(?:what(?:'s| is)|calculate|compute|work out|how much is|what does) (.+?)(?: equal| equals| make| come to)?", said)
        if not match and re.fullmatch(r"[\d\s.,+\-*/x×÷^()%]+(?: of [\d.,]+)?", said) and re.search(r"[+*×÷^]|\d\s*x\s*\d|\s[-/]\s|% of ", said):
            match = re.fullmatch(r"(.+)", said)      # just the sum itself (not a date, a phone number or "24/7")
        if not match:
            return None
        if not re.search(r"[-+*/^%x×÷]|\b(?:plus|minus|times|divided|multiplied|over|squared|cubed|percent|of|root|power)\b", match.group(1)):
            return None        # (a number on its own is a question for the assistant)
        root = re.fullmatch(r"(?:the )?(?:square )?root of ([\d.,]+)", match.group(1))
        value = calculate(match.group(1)) if not root else calculate(root.group(1).rstrip(".,") + "**0.5")
        if value is None:
            if re.search(r"(?:/|÷|divided by|over)\s*0+(?:\.0+)?\s*$", match.group(1)):
                return Result("Nothing can be divided by zero.")
            return None
        return Result(f"{match.group(1).strip()} is {value:,}." if isinstance(value, int) else f"{match.group(1).strip()} is {value}.")

    def _notes(self, said: str) -> Result | None:
        match = re.fullmatch(r"(?:make|take|add|write|jot)(?: down)? a (?:quick )?note(?: that| saying| to| about|:)? (.+)", self.cased, re.I) or \
            re.fullmatch(r"note(?: down| that)?:? (.+)", self.cased, re.I)
        if match:
            from jcc import memory
            kept = self._keeps()
            line = "" if self._probing else memory.add_note(self.cfg, match.group(1), kept)
            return Result("Noted, on this computer only." if kept else "Noted.", ["Added a note"], note=line)
        match = re.fullmatch(r"remember (?:that )?(.+)", self.cased, re.I)
        if match and not re.match(r"(to|when|how|what|where|who|the time|our|last|that time)\b", match.group(1), re.I):
            from jcc import memory
            kept = self._keeps()
            if not self._probing:
                fact = memory.remember(self.cfg, match.group(1), kept=kept)
                return Result("I'll remember that, on this computer only." if kept else "I'll remember that.", ["Saved to memory"], fact=fact)
            return Result("I'll remember that.", ["Saved to memory"])
        return None

    def _custom(self, said: str) -> Result | None:
        """How JARVIS itself looks and talks: "make the text bigger", "call yourself Nova", "undo that change"."""
        from jcc import customise
        wanted = customise.phrase(self.cfg, said, self.cased)
        if wanted is None or not customise.plainly(wanted) and self.at_work and self.at_work():
            return None               # (in a chat about something being built, these words are about that: the AI reads them)
        if self._probing:
            return Result("")
        done = customise.undo(self.cfg) if wanted == "undo" else customise.reset(self.cfg) if wanted == "reset" else customise.change(self.cfg, wanted)
        if done is None:
            return Result("There is nothing more to undo: only the last change can be taken back this way. You can change anything in Settings, Make it yours.")
        if self.customised and done["before"]:
            self.customised(done, True)
        return Result(customise.words(done, wanted == "undo"))

    def _ui(self, said: str) -> Result | None:
        match = re.fullmatch(r"(?:open|show)(?: me)? (?:the |my )?(files?|terminal|browser|web|activity|my work|work|preview) (?:panel|pane|tab|view)", said)
        if match:
            return Result("Here you go.", ui="pane:" + PANES[match.group(1)])
        if re.fullmatch(r"(?:start |open |make )?(?:a )?new (?:chat|conversation)", said):
            return Result("New chat.", ui="new-chat")
        match = re.fullmatch(r"(?:switch to |turn on |use |go )?(dark|light)(?: mode| theme)", said)
        if match:
            return Result(match.group(1).title() + " mode.", ui="theme:" + match.group(1))
        if re.fullmatch(r"(?:go |enter |make it )?full ?screen", said):
            return Result("", ui="fullscreen")
        if re.fullmatch(r"(?:close|hide) (?:the |this )?(?:panel|side panel|pane)", said):
            return Result("", ui="close-panel")
        return session_word(said, getattr(self, "asked", False))
