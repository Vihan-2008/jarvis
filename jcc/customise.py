"""How its owner likes JARVIS: colour, text, spacing, movement, name, manner, greeting, buttons, shortcuts and sounds.

Every choice is a plain value from a short, fixed list (or a few words, where words are what is chosen), so nothing kept
here is ever code. All of it is in one file, customise.json, beside JARVIS's other settings, which is what moves with it to
another computer. Three choices are older than this file and stay where the app window reads them before it opens: the
theme, the hologram and the chat view (window-prefs.json). The name is the name of the assistant in use (assistants.json).

What JARVIS may do on this computer, and when it asks first, is no part of this: those settings are not named here, and
neither "back to standard" nor anybody asking for a change can reach them through it (tests/test_customise.py).
"""
from __future__ import annotations

import json
import re
import threading
import time

from jcc import placement
from jcc.redact import redact
from jcc.vault import atomic_write, read_json

FILE = "customise.json"
COLOURS = {"standard": None, "teal": 190, "green": 150, "gold": 90, "amber": 62, "coral": 30, "pink": 355, "violet": 300}   # (hues in OKLCH)
THEMES, VIEWS = ("system", "light", "dark"), ("normal", "verbose")
TEXT, SPACING, MOVEMENT = ("smaller", "standard", "larger", "largest"), ("compact", "standard", "roomy"), ("standard", "less", "none")
MANNERS = {"standard": "", "brief": "Keep every answer as short as it can be while still being complete: usually one or two sentences.",
           "friendly": "Be warm and relaxed, the way a good friend who knows the subject talks.",
           "formal": "Be formal and courteous, in complete sentences, without slang, jokes or emoji.",
           "playful": "Be light-hearted, with a little dry humour where it fits. Never joke about something serious, and never let a joke get in the way of the answer.",
           "patient": "Explain things step by step in plain words, as to someone new to the subject, and say what any special word means."}
GREETINGS, SOUNDS, VOLUMES = ("standard", "hello", "own", "none"), ("standard", "soft", "bright"), ("off", "quiet", "standard", "loud")
# The panels that can have a button at the top right, and what comes standard. Settings always stays there.
BUTTONS = ("files", "terminal", "browser", "preview", "agents", "routines", "activity", "reviewer", "security")
MOST_BUTTONS = 6
STARTERS, MODES = ("ask", "create", "continue"), ("talk", "code", "projects")       # (Chat always stays)
# The shortcuts inside JARVIS's window. Esc, Enter and the emergency stop are not among them: they always do what they do.
KEYS = {"new": "Ctrl+Shift+O", "search": "Ctrl+K", "side": "Ctrl+B", "terminal": "Ctrl+`", "files": "", "browser": "", "talk": "", "settings": "",
        "control": "Ctrl+Shift+P", "keys": "Ctrl+/"}
# From anywhere in Windows: Ctrl+Alt and one key (jcc/tray.py). The emergency stop, Ctrl+Alt+Backspace, cannot be changed.
ANYWHERE = {"open": "J", "talk": "Space", "chat": "C", "dictate": "D"}
KEY = re.compile(r"(?:Ctrl\+(?:Shift\+)?(?:[A-Z0-9]|[`/,.;'\[\]\\]|F(?:[2-9]|1[0-2]))|F(?:[2-9]|10))")
# What these already mean in every window: copying, pasting, undoing, closing, reloading, printing and so on.
TAKEN = frozenset({"Ctrl+" + key for key in "ACVXYZSPRWTNQFH0"} | {"Ctrl+Shift+" + key for key in "CVZIJRTNWQ"} | {"F5", "Ctrl+F4", "Ctrl+F5"})
# Names that would be heard all day, or that already steer a conversation.
NOT_NAMES = frozenset("""stop cancel yes no yeah nope okay hey hello wait pause quiet enough nothing never sleep goodbye bye end exit quit open close
the and you your that this what when where who why how for with from just like know think good right well now here there then they them she him her his
its our one two okay thanks thank please sorry can could will would should send delete pay allow approve confirm continue""".split())
NAME = re.compile(r"[^\W\d_][\w' -]{1,22}[^\W_]")
IN_WINDOW = {"theme": "nv-theme", "hologram": "nv-hologram", "chat_view": "nv-transcript"}
STANDARD = {"theme": "system", "hologram": "", "chat_view": "normal", "colour": "standard", "tint": "match", "text": "standard", "spacing": "standard",
            "movement": "standard", "manner": "standard", "call_me": "", "greeting": "standard", "greeting_text": "", "sounds": "standard",
            "volume": "standard", "buttons": ["files", "terminal", "browser"], "starters": list(STARTERS), "modes": list(MODES), "keys": KEYS, "anywhere": ANYWHERE}
# What may be asked for in words. (Shortcuts are chosen by pressing them, on the page.)
ASKED = ("theme", "colour", "text", "spacing", "movement", "manner", "name", "call_me", "greeting", "greeting_text", "sounds", "volume", "show_button", "hide_button")
UNDO_FOR = 15 * 60

_LOCK = threading.RLock()
_LAST: dict = {}               # where the settings are -> (when, what was there before the last change)


def _copy(value):
    return json.loads(json.dumps(value))


def _words(value, most: int) -> str:
    return redact(" ".join(re.sub(r"[\x00-\x1f\x7f<>{}`]", " ", str(value)).split()))[:most]


def _choice(value, choices, what: str) -> str:
    value = str(value).strip().lower()
    if value not in choices:
        raise ValueError(f"{what} can be " + ", ".join(list(choices)[:-1]) + " or " + list(choices)[-1] + ".")
    return value


def _some(value, choices) -> list[str]:
    """Some of these, in the order given."""
    if not isinstance(value, list) or any(one not in choices for one in value):
        raise ValueError("Invalid request.")
    return list(dict.fromkeys(value))


def _keys(value, standard: dict, right, clash: str) -> dict:
    if not isinstance(value, dict) or set(value) - set(standard):
        raise ValueError("Invalid request.")
    keys = {**standard, **{name: str(key) for name, key in value.items()}}
    used = [key for key in keys.values() if key]
    if any(key and not right(key) for key in keys.values()):
        raise ValueError("That shortcut cannot be used here.")
    if len(set(used)) != len(used):
        raise ValueError(clash)
    return keys


def _clean(name: str, value):
    """The value as it is kept, or ValueError with what to tell its owner."""
    if name == "theme":
        return _choice(value, THEMES, "The theme")
    if name == "chat_view":
        return _choice(value, VIEWS, "The chat view")
    if name == "hologram":
        if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9-]{0,40}", value):
            raise ValueError("Invalid request.")
        return value
    if name == "colour":
        value = str(value).strip().lower()
        if re.fullmatch(r"\d{1,3}", value) and int(value) < 360:
            return str(int(value))
        return _choice(value, COLOURS, "The colour")
    if name == "tint":
        return _choice(value, ("own", "match"), "The hologram's colour")
    if name == "text":
        return _choice(value, TEXT, "The text")
    if name == "spacing":
        return _choice(value, SPACING, "The spacing")
    if name == "movement":
        return _choice(value, MOVEMENT, "The movement")
    if name == "manner":
        return _choice(value, MANNERS, "The way of talking")
    if name == "greeting":
        return _choice(value, GREETINGS, "The greeting")
    if name == "greeting_text":
        return _words(value, 80)
    if name == "sounds":
        return _choice(value, SOUNDS, "The sounds")
    if name == "volume":
        return _choice(value, VOLUMES, "The loudness of the sounds")
    if name == "call_me":
        value = _words(value, 40)
        if value and not NAME.fullmatch(value) and not re.fullmatch(r"[^\W\d_]{1,2}", value):
            raise ValueError("Use letters for what to call you, up to 24 of them.")
        return value
    if name == "buttons":
        if len(_some(value, BUTTONS)) > MOST_BUTTONS:
            raise ValueError(f"There is room for {MOST_BUTTONS} buttons. Take one away first.")
        return _some(value, BUTTONS)
    if name == "starters":
        return _some(value, STARTERS)
    if name == "modes":
        return [one for one in MODES if one in _some(value, MODES)]
    if name == "keys":
        return _keys(value, KEYS, lambda key: KEY.fullmatch(key) and key not in TAKEN, "Two things cannot have the same shortcut.")
    if name == "anywhere":
        return _keys(value, ANYWHERE, lambda key: re.fullmatch(r"[A-Z0-9]|Space", key), "Two things cannot have the same shortcut.")
    raise ValueError("That cannot be changed here.")


def clean_name(value) -> str:
    """A name for the assistant that can also be called out loud. It wakes JARVIS, so it is never an everyday word."""
    name = _words(value, 40)
    if not NAME.fullmatch(name) or len(re.sub(r"[^a-z]", "", name.lower())) < 3:
        raise ValueError("Pick a name of 3 to 24 letters, so it can hear when you call it.")
    if name.lower() in NOT_NAMES:
        raise ValueError(f"“{name}” is a word you say all the time, so it would keep answering by mistake. Pick another name.")
    return name


def _kept(cfg) -> dict:
    """The choices in the file that are still right (one that is not counts as standard)."""
    saved, kept = read_json(cfg.state_dir / FILE, {}), {}
    for name, value in (saved.items() if isinstance(saved, dict) else ()):
        if name in STANDARD and name not in IN_WINDOW:
            try:
                kept[name] = _clean(name, value)
            except (ValueError, TypeError):
                pass
    return kept


def values(cfg) -> dict:
    """Everything as it is now, the name included."""
    from jcc.assistant import active_assistant
    window, found = placement.prefs(cfg), {**_copy(STANDARD), **_kept(cfg)}
    for name, key in IN_WINDOW.items():
        try:
            found[name] = _clean(name, window.get(key, STANDARD[name]))
        except ValueError:
            pass
    return {**found, "name": active_assistant(cfg)["name"]}


def for_page(cfg) -> dict:
    """What a window is given before it opens. `new`: nothing was ever chosen (the window then brings over what it kept itself)."""
    try:
        return {**values(cfg), "new": not (cfg.state_dir / FILE).exists()}
    except (OSError, ValueError):
        return {**_copy(STANDARD), "name": "JARVIS", "new": False}


def change(cfg, wanted, remember: bool = True) -> dict:
    """Change one or more of them: all, or (when one is not right) none. Returns {values, before}: `before` put back is an undo."""
    from jcc import assistant
    if not isinstance(wanted, dict) or not wanted:
        raise ValueError("Invalid request.")
    with _LOCK:
        now = values(cfg)
        name = clean_name(wanted["name"]) if "name" in wanted and wanted["name"] != now["name"] else now["name"]
        clean = {one: _clean(one, value) for one, value in wanted.items() if one != "name"}
        if clean.get("greeting_text") and "greeting" not in clean:
            clean["greeting"] = "own"
        before = {one: now[one] for one in clean if now[one] != clean[one]}
        kept = {one: value for one, value in {**_kept(cfg), **{k: v for k, v in clean.items() if k not in IN_WINDOW}}.items() if value != STANDARD[one]}
        cfg.state_dir.mkdir(parents=True, exist_ok=True)
        atomic_write(cfg.state_dir / FILE, json.dumps(kept, ensure_ascii=False))
        for one, key in IN_WINDOW.items():
            if one in before:
                placement.set_pref(cfg, key, clean[one])
        if name != now["name"]:
            assistant.save_assistant(cfg, {"id": assistant.assistants(cfg)["active"], "name": name})
            before["name"] = now["name"]
        if remember and before:
            _LAST[str(cfg.state_dir)] = (time.time(), before)
        return {"values": values(cfg), "before": before}


def reset(cfg) -> dict:
    """Back to standard: every choice on the page, and nothing else. Assistants its owner made keep their names."""
    from jcc import assistant
    wanted = _copy(STANDARD)
    if assistant.assistants(cfg)["active"] == "jarvis":
        wanted["name"] = "JARVIS"
    return change(cfg, wanted)


def undo(cfg) -> dict | None:
    """The last change taken back; None when there is none, or it is too long ago to be what is meant."""
    at, before = _LAST.pop(str(cfg.state_dir), (0, None))
    return change(cfg, before, remember=False) if before and time.time() - at < UNDO_FOR else None


def anywhere(cfg) -> dict:
    """The keys that go with Ctrl+Alt, for the tray helper: {"open": "J", ...}, "" for one that is switched off."""
    return {**ANYWHERE, **_kept(cfg).get("anywhere", {})}


def prompt(cfg) -> str:
    """What the AI is told about it: the way of talking (fixed sentences) and what to call its owner (letters only)."""
    kept = _kept(cfg)
    told = [MANNERS[kept.get("manner", "standard")], f"The user likes to be called {kept['call_me']}." if kept.get("call_me") else ""]
    return " ".join(one for one in told if one)


# ---------------------------------------------------------------------- asked for in words
SAID = {"theme": {"system": "The theme follows this computer again.", "light": "Light theme.", "dark": "Dark theme."},
        "text": {"smaller": "The text is smaller now.", "standard": "The text is the standard size again.", "larger": "The text is larger now.", "largest": "The text is as large as it goes now."},
        "spacing": {"compact": "Things are closer together now.", "standard": "The spacing is standard again.", "roomy": "There is more room between things now."},
        "movement": {"standard": "Everything moves again.", "less": "The hologram and the background keep still now.", "none": "Nothing moves any more."},
        "manner": {"standard": "I'll talk the way I usually do.", "brief": "I'll keep it short from now on.", "friendly": "I'll be more relaxed from now on.",
                   "formal": "I shall be more formal from now on.", "playful": "I'll be a little more playful from now on.", "patient": "I'll explain things step by step from now on."},
        "greeting": {"standard": "The usual line is back under the message box.", "hello": "I'll greet you by the time of day.", "own": "I'll greet you with your own words.", "none": "No greeting any more."},
        "sounds": {"standard": "The usual sounds are back.", "soft": "Softer sounds.", "bright": "Brighter sounds."},
        "volume": {"off": "My sounds are off. I still show and say what I need to.", "quiet": "My sounds are quieter now.", "standard": "My sounds are at their usual loudness.", "loud": "My sounds are louder now."}}


def words(done: dict, undone: bool = False) -> str:
    """What was changed, in one sentence."""
    if undone:
        return "That is how it was before."
    now, before = done["values"], done["before"]
    if not before:
        return "It is like that already."
    if len(before) > 2:
        return "Everything is back to standard." if now == {**STANDARD, "name": now["name"]} else "Done."
    if "name" in before:
        return f"Call me {now['name']} from now on. “Hey JARVIS” still works too."
    if "call_me" in before:
        return f"I'll call you {now['call_me']}." if now["call_me"] else "I won't use a name for you any more."
    if "colour" in before:
        return "The usual colour is back." if now["colour"] == "standard" else "That is your own colour now." if now["colour"].isdigit() else f"Everything is in {now['colour']} now." if not str(now.get("hologram") or "").startswith("own-") else f"Everything but your own hologram is in {now['colour']} now."
    for one, where in (("buttons", "at the top right"), ("modes", "at the top left"), ("starters", "under the message box")):
        if one in before:
            return f"The buttons {where} are changed."
    if "tint" in before:
        return "The hologram has the colour you chose." if now["tint"] == "match" else "The hologram has its own colours."
    if "chat_view" in before:
        return "Every step is shown now." if now["chat_view"] == "verbose" else "Each piece of work is one line again."
    if "keys" in before or "anywhere" in before:
        return "The shortcuts are changed."
    if "greeting_text" in before and now["greeting"] == "own":
        return SAID["greeting"]["own"]
    return next((SAID[one][now[one]] for one in SAID if one in before), "Done.")


_PLEASE = r"(?:please |can you |could you |i want you to |from now on,? )*"
_UP, _DOWN = r"(?:bigger|larger|big|large|increase|enlarge)", r"(?:smaller|small|decrease|reduce|shrink)"
_TEXT = r"(?:the |your |my |all the |all )?(?:text|text size|font|font size|letters|writing|words)(?: size)?(?: (?:on|in) (?:the |this )?(?:screen|window|app|jarvis))?"
_ON = r"(?:make|set|change|switch|turn|put)"
_IT = r"(?:the |your |jarvis'?s? |its )?(?:accent colou?r|main colou?r|colou?r|colou?rs|theme colou?r|accent|look)"
_COLOUR_WORDS = {"teal": "teal", "turquoise": "teal", "cyan": "teal", "green": "green", "gold": "gold", "golden": "gold", "yellow": "gold", "amber": "amber",
                 "orange": "amber", "coral": "coral", "red": "coral", "pink": "pink", "magenta": "pink", "violet": "violet", "purple": "violet", "blue": "standard"}
_SPOKEN_BUTTON = {"file": "files", "files": "files", "terminal": "terminal", "browser": "browser", "web": "browser", "artifacts": "preview", "preview": "preview",
                  "agents": "agents", "routines": "routines", "activity": "activity", "reviewer": "reviewer", "security": "security"}
_MANNER_WORDS = {"brief": "brief", "briefer": "brief", "short": "brief", "shorter": "brief", "concise": "brief", "friendly": "friendly", "friendlier": "friendly", "casual": "friendly",
                 "relaxed": "friendly", "formal": "formal", "polite": "formal", "playful": "playful", "funny": "playful", "funnier": "playful", "patient": "patient",
                 "normal": "standard", "normally": "standard", "as usual": "standard", "like usual": "standard"}
# "Call me ..." is also how other things begin: a taxi, later, back.
_NOT_ME = frozenset("a an the back later when if once tomorrow tonight today now again at in on by before after maybe crazy old anytime sometime up out over whatever".split())


def step(cfg, name: str, up: bool, choices=TEXT) -> str:
    """The next one along ("bigger"), staying at the end of the list."""
    at = choices.index(values(cfg)[name]) + (1 if up else -1)
    return choices[max(0, min(len(choices) - 1, at))]


def phrase(cfg, said: str, cased: str) -> dict | str | None:
    """A change asked for in plain words: what to change, "undo", "reset", or None when it is about something else.
    said: lower case and without politeness; cased: the same with its own capitals, for names."""
    said = re.sub(r"^" + _PLEASE, "", said)
    full = lambda pattern: re.fullmatch(pattern, said)                                      # noqa: E731
    if full(r"(?:undo|take back|reverse) (?:that|the|the last|my last|that last) (?:change|look|colou?r|customi[sz]ation)(?: (?:to|of) (?:the |your )?look)?"
            r"|change (?:the |your )?(?:look|colou?r|text|name) back"):
        return "undo"
    if full(r"(?:put |set |change |go |reset )?(?:everything |the look |your look |the design |how you look |all my changes )?(?:back )?to (?:the )?standard(?: look| settings)?"
            r"|(?:reset|restore) (?:the |your )?(?:look|look and feel|appearance|customi[sz]ations?)"):
        return "reset"
    if full(r"(?:make|have) " + _TEXT + r" (?:a bit |a little |much |even )?" + _UP + r"|(?:increase|enlarge) " + _TEXT + r"|(?:bigger|larger) (?:text|font|letters)"):
        return {"text": step(cfg, "text", True)}
    if full(r"(?:make|have) " + _TEXT + r" (?:a bit |a little |much |even )?" + _DOWN + r"|(?:decrease|reduce|shrink) " + _TEXT + r"|smaller (?:text|font|letters)"):
        return {"text": step(cfg, "text", False)}
    if full(r"(?:make|set|put) " + _TEXT + r" (?:back to )?(?:normal|standard|the (?:normal|standard|usual) size)(?: again| size)?"):
        return {"text": "standard"}
    match = full(_ON + " " + _IT + r"(?: back)? (?:to )?(\w+)(?: again)?") or full(r"make (?:everything|jarvis|yourself|the app|the window) (\w+)")
    if match and match.group(1) in _COLOUR_WORDS:
        return {"colour": _COLOUR_WORDS[match.group(1)]}
    match = full(_ON + r" the theme (?:to )?(light|dark)") or full(r"follow (?:the )?(system|windows)(?:'s)? theme")
    if match:
        return {"theme": match.group(1) if match.group(1) in THEMES else "system"}
    match = full(r"(?:make|set) (?:the )?(?:spacing|layout|chat list) (?:more )?(compact|tighter|roomy|roomier|standard|normal)")
    if match:
        return {"spacing": {"tighter": "compact", "roomier": "roomy", "normal": "standard"}.get(match.group(1), match.group(1))}
    if full(r"(?:less|reduce(?: the)?|use less) (?:movement|motion|animations?)"):
        return {"movement": "less"}
    if full(r"(?:stop|turn off|switch off|no more|no) (?:all )?(?:the )?(?:movement|motion|animations?)|(?:turn|switch) (?:the )?(?:movement|motion|animations?) off"):
        return {"movement": "none"}
    if full(r"(?:turn on|switch on|bring back) (?:the )?(?:movement|motion|animations?)|(?:turn|switch) (?:the )?(?:movement|motion|animations?)(?: back)? on"):
        return {"movement": "standard"}
    match = full(r"(?:be|talk|speak|sound|answer|be a bit|be a little) (?:a bit |a little )?(?:more |less )?(\w+(?: usual)?)(?: from now on| always| with me from now on)")
    if match and match.group(1) in _MANNER_WORDS and " less " not in said:
        return {"manner": _MANNER_WORDS[match.group(1)]}
    match = re.fullmatch(_PLEASE + r"(?:call yourself|your (?:new )?name is(?: now)?|change your name to|rename yourself(?: to)?|i(?:'ll| will| want to) call you) ([\w' -]{2,24}?)(?: from now on| now)?", cased, re.I)
    if match:
        return {"name": match.group(1)}
    match = re.fullmatch(_PLEASE + r"call me ([^\W\d_][\w'-]{1,22})(?: from now on)?", cased, re.I)
    if match and match.group(1).lower() not in _NOT_ME | NOT_NAMES:
        return {"call_me": match.group(1)}
    if full(r"(?:turn|switch) (?:your|jarvis'?s?|the chime|all your) ?(?:sounds?|chimes?)? off|(?:turn|switch) off (?:your|jarvis'?s?) (?:sounds?|chimes?)"):
        return {"volume": "off"}
    if full(r"(?:turn|switch) (?:your|jarvis'?s?) (?:sounds?|chimes?)(?: back)? on|(?:turn|switch) on (?:your|jarvis'?s?) (?:sounds?|chimes?)"):
        return {"volume": "standard"}
    match = full(r"make (?:your|jarvis'?s?) (?:sounds?|chimes?) (?:a bit |a little )?(louder|quieter|softer|brighter)")
    if match:
        return {"softer": {"sounds": "soft"}, "brighter": {"sounds": "bright"}}.get(match.group(1)) or {"volume": step(cfg, "volume", match.group(1) == "louder", VOLUMES)}
    match = full(r"(hide|remove|take away|show|add|bring back) (?:the )?(\w+) button")
    if match and match.group(2) in _SPOKEN_BUTTON:
        return button(cfg, _SPOKEN_BUTTON[match.group(2)], match.group(1) in ("show", "add", "bring back"))
    return None


def plainly(wanted) -> bool:
    """Whether these words can only be about JARVIS, also in a chat about something being built. ("Make the text bigger" is
    about the website there; "call yourself Nova" is not.)"""
    return isinstance(wanted, dict) and set(wanted) <= {"name", "call_me", "manner", "volume", "sounds"}


def button(cfg, name: str, shown: bool) -> dict:
    now = values(cfg)["buttons"]
    if name not in BUTTONS:
        raise ValueError("The buttons there are: " + ", ".join(BUTTONS) + ".")
    return {"buttons": [one for one in now if one != name] if not shown else now if name in now else [*now, name]}


def asked(cfg, do: str, setting: str, value: str) -> dict | None:
    """What the AI may ask for (the `customise` tool): one of ASKED, undo or reset. None: there was nothing to undo."""
    if do == "undo":
        return undo(cfg)
    if do == "reset":
        return reset(cfg)
    if do not in ("", "set") or setting not in ASKED:
        raise ValueError("That cannot be changed this way. The user can look in Settings, Make it yours.")
    if setting in ("show_button", "hide_button"):
        return change(cfg, button(cfg, value.strip().lower(), setting == "show_button"))
    if setting in ("text", "volume") and value in ("bigger", "louder", "quieter"):
        return change(cfg, {setting: step(cfg, setting, value in ("bigger", "louder"), TEXT if setting == "text" else VOLUMES)})
    return change(cfg, {setting: value})
