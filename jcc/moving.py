"""Moving to another computer: everything JARVIS knows in one protected file, and bringing that in on the other one.

On the old computer `save` writes the file (jcc/movefile.py is its lock) and changes nothing there. On the new one `open_`
reads all of it, checks it to the last byte and says what is in it; only then, on the person's yes, `bring_in` joins it with
what is there.

A file may have been made by someone else, so nothing in it is believed:
- Only the kinds of things listed here are taken, each through the same checks as when it is made by hand in JARVIS.
- Nothing that lets JARVIS do more than it may now comes along: how much it asks, control of the computer, live mode, limits,
  projects' checks. Routines arrive paused, automatic steps off, own pages without the internet, skills off and scanned anew.
- It is written only into JARVIS's data folder and the notes folder in use, under names that were checked.
Sign-ins, keys, the learned voice and paired phones are never put in the file. Private notes, and what stays on its
computer, are put in only after a yes to exactly that, and are asked about again before they are brought in.

If JARVIS is closed in the middle of joining, nothing is lost: every step can be done twice with the same result, and what
was opened waits in move-in/ until `bring_in` is asked for again."""
import base64
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import struct
import threading
import time
import unicodedata
import zlib
from pathlib import Path

from jcc import __version__, movefile, privacy, vaults
from jcc.movefile import MoveError
from jcc.redact import redact
from jcc.vault import atomic_write, parse_frontmatter, read_json, render_note, scan

ENDING = ".jarvis"
FOLDER = "move-in"                          # what was opened, while it is being joined
LAST = "moved.json"                         # how the last one went, for the window
MOST_RECORDS = 400_000
MOST_STATE = 64_000_000                     # the settings and lists, as one text
KINDS = ("note", "file", "artifact", "picture", "image", "skill")
SMALL = {"artifact": 400_000_000, "picture": 12_000_000, "image": 1_000_000, "skill": 5_000_000}
_DONE = {"done", "failed", "cancelled", ""}
_IMAGE = re.compile(r"[0-9a-f]{64}\.(?:png|jpg)")
_PICTURE = re.compile(r"[0-9a-f]{16}\.(?:png|jpg)")
_IDS = re.compile(r"(?<![0-9a-f])(?:[0-9a-f]{64}|[0-9a-f]{16})(?![0-9a-f])")
_CHAT = re.compile(r"Conversations/(\d{8}-\d{6}-[0-9a-f]{4,12})\.md")
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(?:\..*)?", re.I)
_BAD = re.compile(r'[\x00-\x1f\x7f<>:"|?*\\]')
_PACKED = set(".png .jpg .jpeg .gif .webp .avif .heic .mp3 .m4a .ogg .flac .mp4 .mov .webm .docx .xlsx .pptx .epub".split())


# ------------------------------------------------------------------------------------------------------------ the rules

def _name_ok(rel) -> bool:
    """Whether a name from a file is one that can only lead into the folder it is meant for, on Windows and on a Mac."""
    if not isinstance(rel, str) or not 0 < len(rel) <= 400 or unicodedata.normalize("NFC", rel) != rel:
        return False
    return all(part and part[0] != "." and part[-1] not in ". " and not _BAD.search(part) and not _DEVICE.fullmatch(part) for part in rel.split("/"))


def _fit(rel: str) -> str:
    """A name as every computer can have it (a Mac allows some that Windows does not)."""
    parts = []
    for part in unicodedata.normalize("NFC", rel).split("/"):
        part = _BAD.sub("-", part).rstrip(". ") or "-"
        parts.append("_" + part if _DEVICE.fullmatch(part) else part)
    return "/".join(parts)


def _never(rel: str) -> bool:
    """Files that hold keys, wherever they are and whatever was answered."""
    parts = [part.lower() for part in rel.split("/")]
    return any(part in ("credentials", "secrets") or part.startswith(".") for part in parts[:-1]) or parts[-1].startswith(".") \
        or parts[-1] in privacy.SECRET_NAMES or parts[-1].endswith((".pem", ".key", ".p12", ".pfx"))


def _header(text: str) -> dict:
    """A note's header without a chat's messages; one that is never closed is looked at line by line (as privacy.importable does)."""
    lines = text.lstrip("\ufeff").split("\n")
    if lines[0].strip() != "---":
        return {}
    end = next((n for n in range(1, len(lines)) if lines[n].strip() == "---"), None)
    rows = [line.rstrip("\r") for line in lines[1:end if end is not None else 200] if not line.startswith("messages:")]
    return parse_frontmatter("---\n" + "\n".join(row.strip() if end is None else row for row in rows) + "\n---\n")[0]


def _closed(rel: str, text: str) -> bool:
    """Whether a note goes along only on a yes to exactly that: private, or kept on its computer (a chat that used such a
    note says so in `kept_from`)."""
    if any(part.lower() == "private" for part in rel.split("/")):
        return True
    header = _header(text)
    return privacy.withheld(header) or privacy.stays_here(header) or bool(header.get("kept_from"))


def _of_closed(cfg, rel: str, text: str) -> bool:
    """The same on the old computer, where the note a chat or a note was made from can be looked at as well."""
    linked = _header(text).get("imported_note")
    if _closed(rel, text):
        return True
    if not linked:
        return False
    path = Path(cfg.vault) / str(linked)
    return path.is_file() and privacy.note(path, cfg.vault, cloud=True, explicit=True, headers_only=True) is None


def _some(value, most: int) -> list:
    return [row for row in value if isinstance(row, dict)][:most] if isinstance(value, list) else []


def _line(value, most: int) -> str:
    return redact(" ".join(str(value if value is not None else "").split()))[:most]


def _number(value, low: float = 0, high: float = 1e12) -> float:
    return max(low, min(high, float(value))) if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value else low


# ------------------------------------------------------------------------------- settings and lists: out here, in there
# Each part is (what is taken out, what is done with it on the other side). `join` adds and never takes away; done twice it
# changes nothing more. It returns how many were added, and notes for the person in ctx.

class Joining:
    """What the parts tell the person at the end. new: the lines of JARVIS's own lists that this file brought."""

    def __init__(self, settings: bool, alarms=None, new=()):
        self.settings, self.off, self.left, self.alarms, self.new = settings, [], [], alarms or threading.Lock(), set(new)


ASSISTANT = ("model", "research", "standin", "marks", "pace", "speak", "duck", "light", "sleep_minutes", "mail", "advisor", "persona")
SPEECH = ("voice_id", "voice_name", "tts_model", "stt_model", "listen", "speak", "language", "words", "barge_in", "sounds", "duck", "speed")
WINDOW = ("jcc-appearance", "jcc-brain", "jcc-effort", "jcc-model", "jcc-motion", "jcc-prompt-master-auto", "jcc-text-size", "nv-folded", "nv-gal-view",
          "nv-hologram", "nv-hq-side", "nv-light", "nv-panel-w", "nv-side", "nv-term-size", "nv-theme", "nv-transcript", "nv-voice-auto", "nv-voice-name", "nv-voice-rate")


def _settings_out(cfg) -> dict:
    from jcc import assistant, efficiency, learning, placement, prompt_preferences, speech
    said = read_json(Path(cfg.state_dir) / "assistant.json", {})
    heard = read_json(Path(cfg.state_dir) / "speech.json", {})
    mine, voice, window = assistant.settings(cfg), speech.settings(cfg), placement.prefs(cfg)
    out = {"assistant": {k: mine[k] for k in ASSISTANT if k in said and k in mine}, "speech": {k: voice[k] for k in SPEECH if k in heard and k in voice},
           "window": {k: window[k] for k in WINDOW if k in window}}
    for name, file, read in (("efficiency", "efficiency.json", efficiency.settings), ("learning", "assistant-settings.json", learning.settings),
                             ("prompts", "prompt-preferences.json", prompt_preferences.settings)):
        if (Path(cfg.state_dir) / file).is_file():
            out[name] = read(cfg)
    try:
        from jcc import customise
        out["customise"] = read_json(Path(cfg.state_dir) / customise.FILE, {})
    except ImportError:
        pass
    return out


def _settings_in(cfg, value, ctx) -> int:
    """Each setting by itself, through the check that Settings uses, so one that is not understood here holds up no other."""
    if not ctx.settings:
        return 0
    from jcc import assistant, efficiency, learning, placement, prompt_preferences, speech
    done = 0

    def each(name, allowed, use):
        nonlocal done
        rows = value.get(name)
        for key, one in rows.items() if isinstance(rows, dict) else ():
            if key in allowed:
                try:
                    use(key, one)
                    done += 1
                except (ValueError, TypeError, KeyError):
                    continue
    each("assistant", ASSISTANT, lambda k, v: assistant.configure(cfg, {k: v or "off" if k == "advisor" else v}))
    each("speech", SPEECH, lambda k, v: speech.configure(cfg, {k: v}))
    each("window", WINDOW, lambda k, v: placement.set_pref(cfg, k, v))
    each("efficiency", efficiency.DEFAULTS, lambda k, v: efficiency.save(cfg, {**efficiency.settings(cfg), k: v}))
    each("prompts", prompt_preferences.DEFAULTS, lambda k, v: prompt_preferences.configure(cfg, {**prompt_preferences.settings(cfg), k: v}))
    # (Looking at changes before they go in is only ever switched on by a file, never off.)
    each("learning", learning.DEFAULTS, lambda k, v: learning.configure(cfg, {k: v}) if k != "review_before_merge" or v is True else None)
    try:
        from jcc import customise
        each("customise", tuple(value.get("customise") or ()) if isinstance(value.get("customise"), dict) else (), lambda k, v: customise.change(cfg, {k: v}, remember=False))
    except ImportError:
        pass
    return done


def _assistants_out(cfg) -> list:
    from jcc import assistant
    return assistant.assistants(cfg)["items"] if (Path(cfg.state_dir) / "assistants.json").is_file() else []


def _assistants_in(cfg, value, ctx) -> int:
    from jcc import assistant
    have, new = assistant.assistants(cfg), 0
    items, start = have["items"], dict(assistant.DEFAULT_ASSISTANT)
    for row in _some(value, 12):
        row = assistant._clean_assistant(row)
        if not row:
            continue
        if row["id"] == "jarvis":
            if ctx.settings and {**items[0], "id": ""} == {**start, "id": ""} and row != items[0]:
                items[0] = row
                new += 1
        elif any(row["name"] == i["name"] and row["instructions"] == i["instructions"] for i in items):
            continue
        elif len(items) >= 12:
            ctx.left.append(f"The assistant “{row['name']}”: there are twelve here already")
        else:
            row["id"] = row["id"] if all(i["id"] != row["id"] for i in items) else hashlib.sha256(json.dumps(row).encode()).hexdigest()[:8]
            items.append(row)
            new += 1
    if new:
        atomic_write(Path(cfg.state_dir) / "assistants.json", json.dumps({"active": have["active"], "items": items}, ensure_ascii=False))
    return new


def _reminders_out(cfg) -> list:
    rows = read_json(Path(cfg.state_dir) / "reminders.json", [])
    # (One that is held belongs to a chat that was deleted with it.)
    return [{k: r[k] for k in ("text", "due", "kind", "kept", "chat") if k in r} for r in rows if isinstance(r, dict) and not r.get("held")] if isinstance(rows, list) else []


def _reminders_in(cfg, value, ctx) -> int:
    from jcc.chats import Chats
    gone = Chats(cfg).deleted_ids()                          # (one from a chat that was deleted here does not come back)
    value = [row for row in _some(value, 1000) if not (isinstance(row.get("chat"), str) and row["chat"] in gone)]
    from jcc.reminders import MAX_ITEMS
    path, now, new = Path(cfg.state_dir) / "reminders.json", time.time(), []
    with ctx.alarms:                                         # (the clock that announces them writes the same file)
        return _reminders_join(path, now, new, value, ctx, MAX_ITEMS, secrets)


def _reminders_join(path, now, new, value, ctx, MAX_ITEMS, secrets) -> int:
    rows = read_json(path, [])
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    for row in _some(value, MAX_ITEMS):
        text, due = _line(row.get("text"), 200), _number(row.get("due"))
        if not text or not now < due < now + 366 * 86400 or any(r.get("text") == text and abs(_number(r.get("due")) - due) < 1 for r in rows + new):
            continue
        if len(rows) + len(new) >= MAX_ITEMS:
            ctx.left.append(f"The reminder “{text[:60]}”: there are {MAX_ITEMS} here already")
            continue
        new.append({"id": secrets.token_hex(4), "text": text, "due": due, "kind": "timer" if row.get("kind") == "timer" else "reminder", "made": now,
                    **({"kept": True} if row.get("kept") else {}),
                    **({"chat": row["chat"]} if isinstance(row.get("chat"), str) and _CHAT.fullmatch(f"Conversations/{row['chat']}.md") else {})})
    if new:
        atomic_write(path, json.dumps(sorted(rows + new, key=lambda r: _number(r.get("due")))))
    return len(new)


def _ready_out(cfg) -> list:
    from jcc import ready
    return ready.items(cfg)


def _ready_in(cfg, value, ctx) -> int:
    from jcc import ready
    rows = ready.items(cfg)
    before = len(rows)
    for row in _some(value, ready.MOST):
        try:
            row = ready.clean(row, cfg)
        except ready.ReadyError:
            ctx.left.append(f"“{_line(row.get('name'), 60)}” on the get-ready list: it is not here yet")
            continue
        if len(rows) < ready.MOST and not any(ready._same(row, other) for other in rows):
            rows.append(row)
    if len(rows) > before:
        ready.save(cfg, rows)
    return len(rows) - before


def _routines_out(cfg) -> list:
    from jcc import routines
    return [{k: r.get(k) for k in ("name", "what", "project", "mode", "agent", "schedule")} for r in routines._load(cfg, mend=False)]


def _routines_in(cfg, value, ctx) -> int:
    from jcc import routines
    new, now = 0, time.time()
    if not _some(value, 1):
        return 0
    with routines._held(cfg):
        rows = routines._load(cfg)
        for given in _some(value, routines.MOST):
            name = _line(given.get("name"), 60)
            try:
                fields = routines._checked(cfg, {**given, "agent": "auto"})
            except (routines.RoutineError, TypeError, AttributeError):
                ctx.left.append(f"The routine “{name}”" + (": its project is not here yet" if given.get("project") else ""))
                continue
            if any(all(r.get(k) == fields[k] for k in ("name", "what", "schedule")) for r in rows):
                continue
            if len(rows) >= routines.MOST:
                ctx.left.append(f"The routine “{name}”: there are {routines.MOST} here already")
                continue
            rows.append({"id": routines._new_id(rows, now), **fields, "enabled": False, "created": now, "next": None, "chat": "", "last": None, "runs": []})
            new += 1
        if new:
            routines._store(cfg, rows)
            ctx.off.append(f"{new} routine{'s are' if new > 1 else ' is'} paused: type /routines in the message box")
    return new


def _mods_out(cfg) -> dict:
    from jcc import mods
    have, panels = mods.load(cfg), []
    for panel in have["panels"]:
        try:
            panels.append({"name": panel["name"], "html": mods.panel_html(cfg, panel["id"])})
        except mods.ModError:
            continue
    return {"commands": have["commands"], "hooks": have["hooks"], "panels": panels}


def _mods_in(cfg, value, ctx) -> int:
    from jcc import mods
    if not isinstance(value, dict):
        return 0
    new = off = 0
    for row in _some(value.get("commands"), mods.MOST["commands"]):
        have = {c["name"]: c["text"] for c in mods.load(cfg)["commands"]}
        name, text = str(row.get("name") or "").strip().lower(), mods._text(row.get("text"), 6000)
        if name in have and have[name] != text:
            name = name[:26] + "-old"
        if have.get(name) == text or name in have:
            continue
        try:
            mods.save_command(cfg, name, row.get("about"), text)
            new += 1
        except mods.ModError:
            ctx.left.append(f"The command /{_line(name, 32)}")
    saved = mods.load(cfg)
    for row in _some(value.get("hooks"), mods.MOST["hooks"]):
        when, do, text = row.get("when"), row.get("do"), mods._text(row.get("text"), 300)
        if when not in mods.WHEN or do not in mods.DO or not text or any((h["when"], h["do"], h["text"]) == (when, do, text) for h in saved["hooks"]):
            continue
        if do == "command" and (when == "answer" or not re.match(r"^/[a-z0-9][a-z0-9-]{0,30}(\s|$)", text, re.I)) or len(saved["hooks"]) >= mods.MOST["hooks"]:
            ctx.left.append(f"The automatic step “{text[:60]}”")
            continue
        ident = hashlib.sha256(f"{when}|{do}|{text}".encode()).hexdigest()[:8]
        saved["hooks"].append({"id": ident, "when": when, "do": do, "text": text, "on": False})
        off += 1
    if off:
        mods._save(cfg, saved)
        ctx.off.append(f"{off} automatic step{'s are' if off > 1 else ' is'} switched off: Settings, Customize")
    for row in _some(value.get("panels"), mods.MOST["panels"]):
        html = str(row.get("html") or "")
        if any(mods._panel_file(cfg, p["id"]).is_file() and mods.panel_html(cfg, p["id"]) in (html, redact(html)) for p in mods.load(cfg)["panels"]):
            continue
        try:
            mods.save_panel(cfg, row.get("name"), html, online=False)
            new += 1
        except mods.ModError:
            ctx.left.append(f"The page “{_line(row.get('name'), 40)}”")
    return new + off


def _learned_out(cfg) -> dict:
    from jcc import improve
    store = improve.Store(cfg)
    try:
        return {"on": improve.is_on(cfg), "lessons": store.read("select at,chat,kind,asked,said,worked,instant,used,missed,last,edited from lessons order by at"),
                "shortcuts": store.read("select phrase,action,at,used,last,off,chats from shortcuts"),
                "habits": store.read("select phrase,action,at,count,chats from habits")}
    except (improve.sqlite3.Error, OSError):
        return {}


def _learned_in(cfg, value, ctx) -> int:
    from jcc import improve
    if not isinstance(value, dict):
        return 0
    from jcc.chats import Chats
    gone = Chats(cfg).deleted_ids()                          # (what was learned in a chat that was deleted here does not come back)
    store, steps = improve.Store(cfg), []
    have = {(r["asked"], r["said"]) for r in store.read("select asked,said from lessons")}
    phrases = {r["phrase"] for r in store.read("select phrase from shortcuts")}
    habits = {(r["phrase"], r["action"]) for r in store.read("select phrase,action from habits")}
    for row in _some(value.get("lessons"), 2000):
        asked, said, worked = (_line(row.get(k), improve.MOST_TEXT) for k in ("asked", "said", "worked"))
        if not said or (asked, said) in have or str(row.get("chat")) in gone:
            continue
        have.add((asked, said))
        steps.append(("insert into lessons (at,chat,kind,asked,said,worked,instant,used,missed,last,edited) values (?,?,?,?,?,?,?,?,?,?,?)",
                      (_number(row.get("at")), _line(row.get("chat"), 60), _line(row.get("kind"), 40), asked, said, worked, int(bool(row.get("instant"))),
                       int(_number(row.get("used"), 0, 1e6)), int(_number(row.get("missed"), 0, 1e6)), _number(row.get("last")), int(bool(row.get("edited"))))))
    for name, known in (("shortcuts", phrases), ("habits", habits)):
        for row in _some(value.get(name), 2000):
            phrase = _line(row.get("phrase"), 80).lower()
            action = improve.safe_action(row.get("action"))
            key = phrase if name == "shortcuts" else (phrase, json.dumps(action, sort_keys=True))
            if not phrase or not action or key in known or any(cid in str(row.get("chats")) for cid in gone):
                continue
            known.add(key)
            kept, chats = json.dumps(action, sort_keys=True), _line(row.get("chats"), 2000)
            if name == "shortcuts":
                steps.append(("insert into shortcuts (phrase,action,at,used,last,off,chats) values (?,?,?,?,?,?,?)",
                              (phrase, kept, _number(row.get("at")), int(_number(row.get("used"), 0, 1e6)), _number(row.get("last")), int(bool(row.get("off"))), chats)))
            else:
                steps.append(("insert into habits (phrase,action,at,count,chats) values (?,?,?,?,?)", (phrase, kept, _number(row.get("at")), 1, chats)))
    if steps:
        store.write(*steps)
        improve.of(cfg)._load()
    return len(steps)


def _library_out(cfg) -> dict:
    from jcc import library
    return library.preferences(cfg)["chats"]


def _library_in(cfg, value, ctx) -> int:
    """Stars, folders and tags of chats that have none here."""
    from jcc import library
    from jcc.lock import InstanceLock
    if not isinstance(value, dict):
        return 0
    lock = InstanceLock(Path(cfg.state_dir) / "library.lock")
    if not lock.acquire():
        raise MoveError("The list of chats is being saved. Press Carry on.")
    try:
        prefs, new = library.preferences(cfg), 0
        for cid, row in list(value.items())[:20_000]:
            if not isinstance(row, dict) or not _CHAT.fullmatch(f"Conversations/{cid}.md") or prefs["chats"].get(cid) or not (Path(cfg.vault) / f"Conversations/{cid}.md").is_file():
                continue
            tags = [t for t in row.get("tags") or [] if isinstance(t, str) and re.fullmatch(r"[\w -]{1,32}", t)][:12] if isinstance(row.get("tags"), list) else []
            prefs["chats"][cid] = {"folder": _line(row.get("folder"), 60), "tags": tags, "pinned": row.get("pinned") is True}
            new += 1
        if new:
            atomic_write(Path(cfg.state_dir) / "library.json", json.dumps(prefs))
        return new
    finally:
        lock.release()


def _hq_out(cfg) -> list:
    from jcc import hq
    folder = hq._folder(cfg)
    return [read_json(path, {}) for path in sorted(folder.glob("hq-*.json"))] if folder.is_dir() else []


def _hq_in(cfg, value, ctx) -> int:
    """The Projects tab: what was asked and answered in each thread. Everything arrives finished or stopped, with none of
    the plans, models or approvals it had, so nothing carries on by itself."""
    from jcc import hq
    new = 0
    for row in _some(value, 500):
        pid = row.get("id")
        if not isinstance(pid, str) or not hq.PID.fullmatch(pid) or hq._path(cfg, pid).exists() or (hq._folder(cfg) / "removed" / (pid + ".json")).exists():
            continue
        project = {"id": pid, "created": _number(row.get("created")), "name": _line(row.get("name"), 80) or "Project", "about": redact(str(row.get("about") or ""))[:4000],
                   "folder": row.get("folder") if row.get("folder") in cfg.projects else "", "threads": [], "next": 1}
        mode, provider = row.get("mode"), row.get("provider")
        hq._apply_mode(cfg, project, mode if mode in ("simple", "complex", "advanced") else "complex", None, provider if provider in hq.hq_modes.FAMILIES else "auto")
        for one in _some(row.get("threads"), 2000):
            tid = one.get("id")
            if not isinstance(tid, str) or not hq.TID.fullmatch(tid) or any(t["id"] == tid for t in project["threads"]):
                continue
            thread = {"id": tid, "title": _line(one.get("title"), 80) or "Thread", "created": _number(one.get("created")), "active": _number(one.get("active")), "chat": "",
                      "messages": [{"role": m["role"], "text": redact(str(m.get("text") or ""))[:hq.LONGEST], "at": _number(m.get("at"))}
                                   for m in _some(one.get("messages"), 5000) if m.get("role") in ("owner", "lead", "manager")], "runs": []}
            for n, was in enumerate(_some(one.get("runs"), 1000), 1):
                run = hq._new_run(n, redact(str(was.get("request") or ""))[:hq.LONGEST])
                done = was.get("status") in ("done", "failed", "stopped")
                run.update(status=was["status"] if done else "stopped", now="" if done else "This was not finished on your other computer.",
                           result=redact(str(was.get("result") or ""))[:hq.LONGEST], started=_number(was.get("started")))
                thread["runs"].append(run)
            project["threads"].append(thread)
            project["next"] = max(project["next"], int(tid[1:]) + 1)
        hq._folder(cfg).mkdir(parents=True, exist_ok=True)
        hq._save(cfg, project)
        new += 1
    return new


def _projects_out(cfg) -> list:
    return [{"key": key, "name": getattr(p, "name", "") or key, "path": str(p.path)} for key, p in cfg.projects.items()]


def _projects_in(cfg, value, ctx) -> int:
    """Project folders are the person's own files and are not in the file. Which ones there were is said, and nothing is opened."""
    return 0


def _holograms_out(cfg) -> list:
    """The holograms this person made: a name, a few numbers and two small pictures each."""
    try:
        from jcc import holomaker
    except ImportError:                                        # (this JARVIS cannot make any yet)
        return []
    rows = []
    for one in holomaker.made(cfg):
        shots = [holomaker.picture(cfg, f"/holo/{one['id']}{day}.webp") for day in ("", "-day")]
        if all(shots):
            rows.append({**one, "pictures": {name: "data:image/webp;base64," + base64.b64encode(shot).decode() for name, shot in zip(("night", "day"), shots)}})
    return rows


def _holograms_in(cfg, value, ctx) -> int:
    """Each through the checks its own page uses. It keeps its id, so the one that was chosen is still the one."""
    try:
        from jcc import holomaker as own
    except ImportError:
        if value:
            ctx.left.append("Your own holograms: this JARVIS is older than the one they were made with")
        return 0
    new = 0
    for given in _some(value, own.MOST):
        try:
            ident, name, settings = given["id"], own._name(given["name"]), own.clean(given["settings"])
            shots = [own._picture(given["pictures"][which]) for which in ("night", "day")]
            if not isinstance(ident, str) or not own.ID.fullmatch(ident):
                continue
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        with own._LOCK:
            rows = own.made(cfg)
            if any(r["settings"] == settings and r["name"].casefold() == name.casefold() for r in rows):
                continue
            if len(rows) >= own.MOST:
                ctx.left.append(f"The hologram “{name}”: there are {own.MOST} here already")
                continue
            names, plain, n = {r["name"].casefold() for r in rows}, name, 2
            while name.casefold() in names:
                name, n = f"{plain[:own.MOST_NAME - 3].rstrip()} {n}", n + 1
            while any(r["id"] == ident for r in rows):         # (changed on both: both are kept)
                ident = "own-" + secrets.token_hex(4)
            own._pictures(cfg, ident, *shots)
            own._write(cfg, [*rows, {"id": ident, "name": name, "stamp": int(time.time() * 1000), "settings": settings}])
            new += 1
    return new


def _origins_out(cfg) -> dict:
    """Which chat each remembered fact and quick note came from, both as numbers: they go when that chat is deleted."""
    from jcc import memory
    rows = {name: read_json(Path(cfg.state_dir) / file, {}) for name, file in (("facts", memory.ORIGINS), ("notes", memory.NOTE_ORIGINS))}
    return {name: value if isinstance(value, dict) else {} for name, value in rows.items()}


def _origins_in(cfg, value, ctx) -> int:
    """Only for lines that this file brought: it must not be able to tie what was here to a chat of its own."""
    from jcc import memory
    for name, file in (("facts", memory.ORIGINS), ("notes", memory.NOTE_ORIGINS)):
        given, path = value.get(name) if isinstance(value, dict) else None, Path(cfg.state_dir) / file
        known = read_json(path, {})
        known = known if isinstance(known, dict) else {}
        new = {key: cid for key, cid in (given.items() if isinstance(given, dict) else ()) if key in ctx.new and key not in known and isinstance(cid, str)
               and _CHAT.fullmatch(f"Conversations/{cid}.md") and (Path(cfg.vault) / f"Conversations/{cid}.md").is_file()}
        if new:
            atomic_write(path, json.dumps({**known, **new}))
    return 0


def _strip(rel: str, text: str, keys: set, jobs: set = frozenset()) -> str:
    """One of JARVIS's own lists without the lines that belong to chats that were deleted."""
    from jcc import memory
    if rel in vaults.MERGED and keys:
        return "".join(line for line in text.splitlines(keepends=True) if not (line.startswith("- ") and memory.origin_key(line[2:]) in keys))
    if jobs and re.fullmatch(r"Projects/[^/]+/Recent work\.md", rel):
        return "".join(line for line in text.splitlines(keepends=True) if not any(rid in line for rid in jobs))
    return text


def _leaving(cfg, deleted: set) -> tuple[set, set]:
    """What goes with the chats that are deleted but can still be brought back, so none of it goes along: (the numbers of
    their requests and jobs, the keys of what was remembered or noted in them)."""
    from jcc import erase, memory
    from jcc.chats import mark_of
    waiting = {cid: mark for cid in deleted if (mark := mark_of(cfg, cid) or {}).get("state") != "erased"}
    keys = memory.from_chats(cfg, waiting) | memory.notes_of(cfg, {cid for cid, mark in waiting.items() if mark.get("also")}, there=False)
    asked = set(erase.requests_gone(cfg))
    for cid in waiting:
        try:
            work = erase._belongings(cfg, [cid])
        except (OSError, ValueError):                        # (a damaged note must not stand in the way of the move; the chat itself stays behind)
            continue
        asked |= {str(rid) for rid in [*work["receipts"], *work["jobs"], *((waiting[cid].get("work") or {}).get("receipts") or [])]}
    return asked, keys


# (The holograms come first: the settings say which one is in use.)
PARTS = {"holograms": (_holograms_out, _holograms_in), "settings": (_settings_out, _settings_in), "assistants": (_assistants_out, _assistants_in), "commands": (_mods_out, _mods_in),
         "reminders": (_reminders_out, _reminders_in), "ready": (_ready_out, _ready_in), "routines": (_routines_out, _routines_in),
         "learned": (_learned_out, _learned_in), "library": (_library_out, _library_in), "hq": (_hq_out, _hq_in), "projects": (_projects_out, _projects_in),
         "origins": (_origins_out, _origins_in)}


def places(cfg, value) -> list[dict]:
    """The projects of the other computer that are not connected here, and whether their folder is where it was. Only a
    folder on this computer itself is looked for: a name that leads to another machine is never touched."""
    rows = []
    for row in _some(value, 200):
        key, path = _line(row.get("key"), 48), _line(row.get("path"), 400)
        if not key or key in cfg.projects:
            continue
        local = bool(re.match(r"[A-Za-z]:\\(?!\\)", path)) if os.name == "nt" else path.startswith("/") and not path.startswith("//")
        rows.append({"key": key, "name": _line(row.get("name"), 80) or key, "path": path, "here": local and os.path.isdir(path)})
    return rows


def connected(cfg) -> list[str]:
    """What has to be signed in to again on the other computer: names only."""
    names, state = [], Path(cfg.state_dir)

    def add(name):
        if name and name not in names:
            names.append(name)
    try:
        from jcc import accounts
        for row in accounts.status(cfg):
            if row.get("signed_in"):
                add({"codex": "ChatGPT", "claude": "Claude"}.get(row.get("id"), str(row.get("name") or "")))
    except Exception:  # noqa: BLE001 - a list to remind someone never holds up the file
        pass
    try:
        from jcc import providers
        for row in providers.listing(cfg):
            if row.get("connected") and row.get("id") != "own":
                add(str(row.get("name") or row.get("id") or ""))
    except Exception:  # noqa: BLE001
        pass
    for file, name in (("mail-account.json", "Your email"), ("online.json", "Email, calendar and other accounts"), ("connectors.json", "Connectors"),
                       ("github.json", "GitHub"), ("hindsight.json", "Hindsight memory"), ("sites.json", "Your websites"), ("phones.json", "Your phone: pair it again")):
        if read_json(state / file, None):
            add(name)
    if any(state.glob("voice*print*")):
        add("Your voice: teach it again")
    return names


# ------------------------------------------------------------------------------------------------------- what is going on

class Run:
    """There is one at a time, and none while notes come over from Obsidian (vaults.RUN)."""

    def __init__(self):
        self.lock, self.thread, self.stop, self.now = threading.Lock(), None, threading.Event(), {"state": "idle"}
        self.code, self.plan = "", None

    def active(self) -> bool:
        return bool(self.thread and self.thread.is_alive())


RUN = Run()
Stopped = vaults.Stopped


def _begin(state: str, work, done=None, **first) -> None:
    with RUN.lock:
        if RUN.active():
            raise MoveError("That is still going on. Wait until it is finished, or stop it.")
        with vaults.RUN.lock:
            if vaults.RUN.active():
                raise MoveError("Your notes are being brought over from Obsidian. Wait until that is finished.")
            RUN.stop.clear()
            RUN.now = {"state": state, "done": 0, "total": 0, **first}

            def whole():
                try:
                    work()
                except Stopped:
                    RUN.now = {"state": "stopped", "was": state}
                except (ValueError, OSError) as problem:
                    RUN.now = {**first, "state": "failed", "was": state, "error": _say(problem), "code_wrong": isinstance(problem, movefile.WrongCode)}
                except Exception as problem:  # noqa: BLE001 - whatever it was, the window has to say that it did not finish
                    RUN.now = {**first, "state": "failed", "was": state, "error": f"Something went wrong ({type(problem).__name__})."}
                if done:
                    done()
            RUN.thread = vaults.RUN.thread = threading.Thread(target=whole, name="moving", daemon=True)
            RUN.thread.start()


def _say(problem: Exception) -> str:
    import errno
    if isinstance(problem, OSError):
        if problem.errno == errno.ENOSPC:
            return "There is not enough free space there. Free some, or choose another place."
        if problem.errno in (errno.EFBIG, errno.EINVAL):
            return "That drive cannot hold a file this large. Choose another place, or a drive formatted as exFAT."
        if problem.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            return "JARVIS may not write there. Choose another folder."
        return "The drive or folder could not be read or written. Check that it is still connected, then try again."
    return str(problem)[:400]


def status(cfg) -> dict:
    now = dict(RUN.now)
    waiting = _journal(cfg)
    last = read_json(Path(cfg.state_dir) / LAST, {})
    if last.get("projects"):
        last["projects"] = places(cfg, last["projects"])
    return {**now, "running": RUN.active(), "code": RUN.code, "waiting": bool(waiting) and not RUN.active(), "last": last,
            "vault": Path(cfg.vault).name, "own": vaults.is_own(cfg)}


def cancel(cfg) -> dict:
    RUN.stop.set()
    return status(cfg)


def forget(cfg) -> dict:
    """Put away what is shown: the code, a file that was opened and not brought in, how the last one went."""
    if RUN.active():
        raise MoveError("That is still going on. Wait until it is finished, or stop it.")
    RUN.now, RUN.code, RUN.plan = {"state": "idle"}, "", None
    shutil.rmtree(Path(cfg.state_dir) / FOLDER, ignore_errors=True)
    (Path(cfg.state_dir) / LAST).unlink(missing_ok=True)
    return status(cfg)


# --------------------------------------------------------------------------------------------- the old computer: saving

class Gathered:
    """Everything that goes along: which files, and which of them only on a yes."""

    def __init__(self):
        self.files: list[tuple[str, str, Path, bool]] = []        # (kind, name in the file, where it is, only on a yes)
        self.asked, self.keys = set(), set()                      # what belongs to chats that are deleted (_leaving)
        self.state, self.kept = {}, {}                            # the lists, and what of them goes only on a yes
        self.counts = dict.fromkeys(("chats", "notes", "files", "private", "large", "unread", "renamed", "facts"), 0)


def gather(cfg, now: dict | None = None, stop=None) -> Gathered:
    """Look through everything there is. Nothing is changed, and nothing is written."""
    from jcc.chats import Chats
    now, stop, got, vault, state = now if now is not None else {}, stop or threading.Event(), Gathered(), Path(cfg.vault), Path(cfg.state_dir)
    every, deleted, taken = scan(vault, suffix=""), Chats(cfg).deleted_ids(), set()
    notes = [rel for rel in every if rel.lower().endswith(".md")]
    now.update(total=len(notes), done=0)
    got.asked, got.keys = _leaving(cfg, deleted)
    open_ids, shut_ids, shut_chats, open_links, shut_links = set(), set(), set(), set(), set()

    def add(kind, rel, path, shut):
        name = _fit(rel)
        if name.casefold() in taken:
            stem, dot, end = name.rpartition(".")
            name = next(f"{stem} {n}{dot}{end}" for n in range(2, 10_000) if f"{stem} {n}{dot}{end}".casefold() not in taken)
        taken.add(name.casefold())
        got.counts["renamed"] += name != rel
        got.files.append((kind, name, path, shut))

    for rel in notes:
        if stop.is_set():
            raise Stopped
        now["done"] += 1
        chat = _CHAT.fullmatch(rel)
        if _never(rel) or chat and chat[1] in deleted or rel.lower() in vaults.MADE_HERE or re.search(r"(^|/)_About [^/]+\.md$", rel) or Path(rel).stem in got.asked:
            continue
        if every[rel][1] > vaults.LARGEST_NOTE:
            got.counts["large"] += 1
            continue
        try:
            text = _strip(rel, (vault / rel).read_bytes().decode("utf-8-sig"), got.keys, got.asked)
        except (OSError, UnicodeError):
            got.counts["unread"] += 1
            continue
        if vaults._unfinished(rel, text, True) or vaults.made_here(rel, text):
            continue
        shut = _of_closed(cfg, rel, text)
        (shut_ids if shut else open_ids).update(_IDS.findall(text))
        if chat and shut:
            shut_chats.add(chat[1])
        elif not chat:
            (shut_links if shut else open_links).update(vaults._linked(text))
        got.counts["private" if shut else "chats" if chat else "notes"] += 1
        if rel == "System/JARVIS Memory.md" and not shut:
            got.counts["facts"] = len(vaults._marks(text))
        add("note", rel, vault / rel, shut)
    for rel, (_, size) in every.items():
        if rel.lower().endswith(".md") or _never(rel) or os.path.splitext(rel)[1].lower() not in vaults.FILES:
            continue
        if size > vaults.LARGEST:
            got.counts["large"] += 1
            continue
        name = rel.rsplit("/", 1)[-1].lower()
        shut = any(part.lower() == "private" for part in rel.split("/")) or name in shut_links and name not in open_links
        got.counts["private" if shut else "files"] += 1
        add("file", rel, vault / rel, shut)
    for path in sorted((state / "artifacts").glob("art-*.json")):
        record = read_json(path, {})
        chat = str(record.get("chat") or "")
        if chat in deleted or not record.get("versions"):
            continue
        (shut_ids if chat in shut_chats else open_ids).update(_IDS.findall(json.dumps(record["versions"][-1])))
        got.files.append(("artifact", path.name, path, chat in shut_chats))
    for kind, folder, shape in (("picture", "pictures", _PICTURE), ("image", "image-inputs", _IMAGE)):
        for path in sorted((state / folder).glob("*")):
            if shape.fullmatch(path.name) and path.is_file() and not path.is_symlink() and path.stem in open_ids | shut_ids and path.stat().st_size <= SMALL[kind]:
                got.files.append((kind, path.name, path, path.stem not in open_ids))
    try:
        from jcc import skills
        for ident in skills._index(cfg)["packs"]:
            home = skills.root(cfg) / "packs" / ident
            for path in sorted(home.rglob("*")) if home.is_dir() else ():
                rel = ident + "/" + path.relative_to(home).as_posix()
                if path.is_file() and not path.is_symlink() and _name_ok(rel) and path.stat().st_size <= SMALL["skill"]:
                    got.files.append(("skill", rel, path, False))
    except (OSError, ValueError):
        pass
    for name, (out, _) in PARTS.items():
        got.state[name] = out(cfg)
    got.kept["reminders"] = [r for r in got.state["reminders"] if r.get("kept")]
    got.state["reminders"] = [r for r in got.state["reminders"] if not r.get("kept")]
    learned = got.state["learned"]
    for name in ("lessons", "shortcuts", "habits"):
        of = lambda row: {c for c in re.findall(r"\d{8}-\d{6}-[0-9a-f]{4,12}", str(row.get("chat") or "") + str(row.get("chats") or ""))}
        rows = [row for row in learned.get(name) or [] if not of(row) & deleted]
        got.kept.setdefault("learned", {})[name] = [row for row in rows if of(row) & shut_chats]
        learned[name] = [row for row in rows if not of(row) & shut_chats]
    for name, rows in got.state["origins"].items():
        got.kept.setdefault("origins", {})[name] = {key: cid for key, cid in rows.items() if cid in shut_chats}
        got.state["origins"][name] = {key: cid for key, cid in rows.items() if cid not in shut_chats | deleted}
    for one in got.state["reminders"]:                       # (it stays when only its chat was deleted)
        if one.get("chat") in deleted:
            del one["chat"]
    chats = got.state["library"]
    got.kept["library"] = {cid: row for cid, row in chats.items() if cid in shut_chats}
    got.state["library"] = {cid: row for cid, row in chats.items() if cid not in shut_chats | deleted}
    got.counts["private"] += len(got.kept["reminders"])
    return got


def _pack(kind: str, name: str, data: bytes, at: int = 0, shut: bool = False) -> bytes:
    squeeze = os.path.splitext(name)[1].lower() not in _PACKED
    body = zlib.compress(data, 6) if squeeze else data
    head = json.dumps({"k": kind, "n": name, "s": len(data), "p": len(body), "z": squeeze, "t": at, "x": shut}, ensure_ascii=False).encode()
    return struct.pack(">I", len(head)) + head + body


def look(cfg, done=None) -> dict:
    """What would go along, before anything is saved."""
    def work():
        got = gather(cfg, RUN.now, RUN.stop)
        RUN.now = {"state": "asked", "counts": got.counts, "size": _size(got, True), "size_open": _size(got, False)}
    _begin("counting", work, done)
    return status(cfg)


def _size(got: Gathered, private: bool) -> int:
    total = 0
    for _, _, path, shut in got.files:
        try:
            total += path.stat().st_size if private or not shut else 0
        except OSError:
            continue
    return total


def save(cfg, folder, private: bool = False, done=None) -> dict:
    """Write the protected file into `folder`, read it back with its code, and only then give it its name."""
    text = str(folder or "").strip().strip('"')
    if not text:
        raise MoveError("Choose where to save the file: a USB drive, or a folder of your own cloud storage.")
    place = Path(os.path.abspath(os.path.expanduser(text)))
    if not place.is_dir():
        raise MoveError("That folder is not there. Choose another one.")
    real = Path(os.path.realpath(place))
    for kept in (Path(cfg.state_dir), Path(cfg.vault), vaults.own(cfg)):
        if real.is_relative_to(Path(os.path.realpath(kept))):
            raise MoveError("That folder belongs to JARVIS. Choose a USB drive or another folder.")
    code = movefile.new_code()
    from jcc.redact import register_secret
    register_secret(code)
    _begin("saving", lambda: _save(cfg, place, private is True, code), done, folder=str(place))
    return status(cfg)


def _save(cfg, place: Path, private: bool, code: str) -> None:
    now, stop = RUN.now, RUN.stop
    got = gather(cfg, now, stop)
    files = [row for row in got.files if private or not row[3]]
    size = _size(got, private)
    if shutil.disk_usage(place).free < size * 1.05 + 20_000_000:
        raise MoveError(f"There is not enough free space there: this needs about {size / 1e9:.1f} GB. Free some, or choose another place.")
    base = "JARVIS " + time.strftime("%Y-%m-%d")
    final = next(p for n in range(1, 1000) if not (p := place / (base + (f" ({n})" if n > 1 else "") + ENDING)).exists())
    part = final.with_name(final.name + ".part")
    now.update(state="saving", total=len(files), done=0)
    skipped = 0
    state = {"parts": got.state, "kept": got.kept if private else {}}
    about = {"v": 1, "app": __version__, "at": time.time(), "computer": platform.node()[:60], "system": platform.system(), "vault": Path(cfg.vault).name,
             "private": got.counts["private"] if private else 0, "asked": got.counts["private"], "signins": connected(cfg)}
    try:
        with part.open("wb") as stream:
            lock = movefile.Writer(stream, code)
            lock.write(_pack("about", "about", json.dumps(about).encode()))
            data = json.dumps(state, ensure_ascii=False).encode()
            if len(data) > MOST_STATE:
                raise MoveError("JARVIS's own lists are too large for one file.")
            lock.write(_pack("state", "state", data))
            written = 0
            for kind, name, path, shut in files:
                if stop.is_set():
                    raise Stopped
                try:
                    body, at = path.read_bytes(), path.stat().st_mtime_ns
                except OSError:                              # (deleted or moved a moment ago, or a cloud file that would not come down)
                    skipped += 1
                    continue
                if kind == "note" and (got.keys or got.asked) and (name in vaults.MERGED or name.endswith("/Recent work.md")):
                    body = _strip(name, body.decode("utf-8-sig"), got.keys, got.asked).encode()
                if kind == "note" and _of_closed(cfg, name, body.decode("utf-8", errors="replace")) and not shut:
                    skipped += 1                             # (it was marked private while this was being saved)
                    continue
                lock.write(_pack(kind, name, body, at, shut))
                written += 1
                now["done"] += 1
            lock.write(_pack("end", "end", json.dumps({"records": written}).encode()))
            lock.close()
            stream.flush()
            os.fsync(stream.fileno())
        now.update(state="checking", total=part.stat().st_size, done=0)
        with part.open("rb") as stream:                      # what is on the drive now is read back, with the code that is about to be shown
            for _ in _records(stream, code, now, stop):
                pass
        os.replace(part, final)
    finally:
        part.unlink(missing_ok=True)
    RUN.code = code
    RUN.now = {"state": "saved", "file": final.name, "folder": str(place), "size": final.stat().st_size, "counts": got.counts, "private": private, "skipped": skipped + got.counts["unread"]}


# --------------------------------------------------------------------------------------------- the new computer: opening

def _records(stream, code: str, now: dict, stop):
    """Every record of a file: (kind, name, when it was changed, only on a yes, its bytes). Raises when anything about the file
    is not as it should be, and comes to its end only when the whole file was checked."""
    reader = movefile.Reader(stream, code)
    seen, count = set(), 0
    limit = {"about": 1_000_000, "state": MOST_STATE, "end": 1000, "note": vaults.LARGEST_NOTE, "file": vaults.LARGEST, **SMALL}

    def exactly(size):
        data = reader.read(size)
        if len(data) != size:
            raise MoveError(movefile.DAMAGED)
        return data
    while True:
        if stop.is_set():
            raise Stopped
        size = struct.unpack(">I", exactly(4))[0]
        if size > 20_000:
            raise MoveError(movefile.DAMAGED)
        try:
            head = json.loads(exactly(size))
            kind, name, full, packed, at, shut = head["k"], head["n"], head["s"], head["p"], head["t"], head["x"] is True
            whole = all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in (full, packed, at))
        except (ValueError, KeyError, TypeError):
            raise MoveError(movefile.DAMAGED) from None
        if kind not in limit or not whole or full > limit[kind] or packed > full + full // 100 + 1000 or at >= 1 << 63 or not _name_ok(name):
            raise MoveError("This file holds something JARVIS does not put in such a file, so nothing was brought in.")
        key = (kind, name.casefold())
        order = ("about", "state")[count] if count < 2 else None
        if key in seen or count > MOST_RECORDS or order and kind != order or not order and kind in ("about", "state"):
            raise MoveError("This file holds something JARVIS does not put in such a file, so nothing was brought in.")
        seen.add(key)
        data = exactly(packed)
        if head.get("z") is True:
            opener = zlib.decompressobj()
            try:
                data = opener.decompress(data, full + 1)     # (never more than was announced: a small file cannot unfold into a huge one)
            except zlib.error:
                raise MoveError(movefile.DAMAGED) from None
            if not opener.eof or opener.unused_data:
                raise MoveError(movefile.DAMAGED)
        if len(data) != full:
            raise MoveError(movefile.DAMAGED)
        now["done"] = min(now.get("total") or 0, reader.number * movefile.PIECE)
        if kind == "end":
            if reader.read(1) or not reader.ended or _json(data).get("records") != count - 2:
                raise MoveError(movefile.DAMAGED)
            return
        count += 1
        yield kind, name, at, shut, data


def _json(data: bytes) -> dict:
    try:
        value = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        raise MoveError(movefile.DAMAGED) from None
    if not isinstance(value, dict):
        raise MoveError(movefile.DAMAGED)
    return value


def _good(kind: str, name: str, data: bytes) -> bool:
    """Whether a file of JARVIS's own store is what its name says."""
    if kind in ("picture", "image"):
        looks = data[:8] == b"\x89PNG\r\n\x1a\n" if name.endswith(".png") else data[:3] == b"\xff\xd8\xff"
        return looks and bool((_PICTURE if kind == "picture" else _IMAGE).fullmatch(name)) and (kind == "picture" or hashlib.sha256(data).hexdigest() == name[:64])
    if kind == "artifact":
        return _artifact(name, data) is not None
    if kind == "skill":
        return "/" in name
    return not _never(name) and (name.lower().endswith(".md") if kind == "note" else os.path.splitext(name)[1].lower() in vaults.FILES)


def _artifact(name: str, data: bytes) -> dict | None:
    """A page, drawing or sheet JARVIS made, taken apart and put together again from what is known about such a record."""
    from jcc import artifacts as art
    try:
        row = json.loads(data.decode("utf-8"))
        versions = [{"n": n, "at": _number(v.get("at")), "by": "you" if v.get("by") == "you" else "jarvis", "note": _line(v.get("note"), 200), "code": art._text(v["code"])}
                    for n, v in enumerate(_some(row.get("versions"), art.VERSIONS), 1) if isinstance(v.get("code"), str)]
        ident, kind = row["id"], row["kind"]
        if not art.ID.fullmatch(ident) or name != ident + ".json" or kind not in art.NAMES or not versions:
            return None
        lang = row.get("lang") if art.KINDS.get(row.get("lang")) == kind else art.LANGS[kind]
        chat = str(row.get("chat") or "")
        title = art._title(row.get("title"), kind)
        return {"id": ident, "title": title, "name": art._title(row.get("name") or title, kind), "kind": kind, "lang": lang, "created": _number(row.get("created")),
                "chat": chat if _CHAT.fullmatch(f"Conversations/{chat}.md") else "", "key": _line(row.get("key"), 200), "starred": row.get("starred") is True,
                "imported": 0, "versions": versions}
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None


def open_(cfg, path, code, done=None) -> dict:
    """Read a file to its end and say what is in it. Nothing is written anywhere."""
    text = str(path or "").strip().strip('"')
    if not text:
        raise MoveError("Choose the file you saved on your other computer.")
    file = Path(os.path.abspath(os.path.expanduser(text)))
    if _journal(cfg):
        raise MoveError("The last move is not finished. Press Carry on first.")
    if not file.is_file():
        raise MoveError("That file is not there. If it is on a drive, check that it is plugged in.")
    if not movefile.is_one(file):
        raise MoveError("That is not a file JARVIS saved for moving to another computer.")
    movefile.read_code(code)                                 # (a typing mistake is said at once)
    _begin("reading", lambda: _open(cfg, file, str(code)), done, file=file.name, path=str(file))
    return status(cfg)


def _open(cfg, file: Path, code: str) -> None:
    now, stat = RUN.now, file.stat()
    now.update(total=stat.st_size)
    about, state = {}, {}
    count = dict.fromkeys(("chats", "notes", "files", "things", "skills", "same", "both", "private", "refused"), 0)
    said, packs, both = {"facts": []}, set(), []
    sizes = 0
    with file.open("rb") as stream:
        stream.seek(9)
        before = vaults.brought(cfg, "move:" + stream.read(16).hex())       # (what this same file put here earlier)
        stream.seek(0)
        for kind, name, at, shut, data in _records(stream, code, now, RUN.stop):
            if kind == "about":
                about = _json(data)
                continue
            if kind == "state":
                state = _json(data)
                continue
            sizes += len(data)
            if not _good(kind, name, data):
                count["refused"] += 1
                continue
            if kind == "skill":
                packs.add(name.split("/")[0])
            elif kind in ("note", "file"):
                try:
                    if kind == "note" and vaults.made_here(name, data.decode("utf-8-sig")):
                        continue
                    shut = shut or (_closed(name, data.decode("utf-8-sig")) if kind == "note" else "private" in name.lower().split("/"))
                except UnicodeError:
                    count["refused"] += 1
                    continue
                if shut:
                    count["private"] += 1
                else:
                    count["chats" if _CHAT.fullmatch(name) else "notes" if kind == "note" else "files"] += 1
                    if name.casefold() in ("system/jarvis memory.md",):
                        said["facts"] = [line[2:] for line in vaults._marks(data.decode("utf-8-sig")).values()][:400]
                mine = Path(cfg.vault) / name
                if mine.is_file() and name not in before:
                    same = mine.stat().st_size == len(data) and mine.read_bytes() == data
                    count["same"] += same
                    if not same and name not in vaults.MERGED and not vaults._untouched(name, mine.read_bytes()):
                        how = vaults._goes_on(mine.read_text("utf-8", errors="replace"), data.decode("utf-8-sig")) if _CHAT.fullmatch(name) else ""
                        if not how:
                            count["both"] += 1
                            if not shut and len(both) < 100:
                                both.append(name[:-3] if name.endswith(".md") else name)
            else:
                count["private" if shut else "things"] += 1
    parts = state.get("parts") if isinstance(state.get("parts"), dict) else {}
    kept = state.get("kept") if isinstance(state.get("kept"), dict) else {}
    count["private"] += len(_some(kept.get("reminders"), 1000))
    count["skills"] = len(packs)
    RUN.plan = {"file": str(file), "code": code, "stamp": (stat.st_size, stat.st_mtime_ns), "size": sizes, "state": state, "about": about}
    RUN.now = {"state": "ready", "file": file.name, "counts": count, "both": both, "before": bool(before), **_shown(cfg, about, parts, said),
               "from": {"computer": _line(about.get("computer"), 60), "system": {"Darwin": "Mac", "Windows": "Windows", "Linux": "Linux"}.get(about.get("system"), ""),
                        "at": _number(about.get("at"))},
               "fresh": not any((Path(cfg.vault) / "Conversations").glob("*.md"))}


def _shown(cfg, about: dict, parts: dict, said: dict) -> dict:
    """What a person should see before saying yes: how many of each thing, and every text that JARVIS would follow."""
    mods = parts.get("commands") if isinstance(parts.get("commands"), dict) else {}
    learned = parts.get("learned") if isinstance(parts.get("learned"), dict) else {}
    settings = parts.get("settings") if isinstance(parts.get("settings"), dict) else {}
    persona = _line((settings.get("assistant") or {}).get("persona") if isinstance(settings.get("assistant"), dict) else "", 1200)
    rows = {"reminders": _some(parts.get("reminders"), 50), "routines": _some(parts.get("routines"), 50), "commands": _some(mods.get("commands"), 200),
            "steps": _some(mods.get("hooks"), 100), "panels": _some(mods.get("panels"), 100), "learned": _some(learned.get("lessons"), 2000) + _some(learned.get("shortcuts"), 2000),
            "projects": _some(parts.get("hq"), 500), "holograms": _some(parts.get("holograms"), 30), "assistants": [a for a in _some(parts.get("assistants"), 12) if a.get("instructions")]}
    follow = [{"title": "How JARVIS should be", "rows": [persona]}] if persona else []
    for title, lines in (("Remembered about you", said["facts"]), ("Your assistants", [f"{_line(a.get('name'), 40)}: {_line(a.get('instructions'), 400)}" for a in rows["assistants"]]),
                         ("Your commands", [f"/{_line(c.get('name'), 32)}: {_line(c.get('text'), 400)}" for c in rows["commands"]]),
                         ("Learned from your corrections", [_line(r.get("said"), 300) for r in _some(learned.get("lessons"), 2000)]),
                         ("Routines (they arrive paused)", [f"{_line(r.get('name'), 80)}: {_line(r.get('what'), 400)}" for r in rows["routines"]]),
                         ("Automatic steps (they arrive switched off)", [_line(r.get("text"), 300) for r in rows["steps"]])):
        lines = [redact(str(line))[:500] for line in lines if line]
        if lines:
            follow.append({"title": title, "rows": lines[:400]})
    signins = about.get("signins")
    return {"lists": {name: len(value) for name, value in rows.items()}, "follow": follow, "projects": places(cfg, parts.get("projects")),
            "signins": [_line(name, 60) for name in signins if isinstance(name, str)][:40] if isinstance(signins, list) else []}


# -------------------------------------------------------------------------------------------- the new computer: joining

def _journal(cfg) -> dict:
    """The move that is not finished, once everything it needs was put aside. Without that, there is nothing to carry on."""
    value = read_json(Path(cfg.state_dir) / FOLDER / "journal.json", {})
    return value if isinstance(value, dict) and value.get("ready") is True and re.fullmatch(r"[0-9a-f]{32}", str(value.get("id"))) else {}


def tidy(cfg) -> None:
    """At start-up: what was opened but never got as far as a yes, or was cut off while it was put aside, is deleted."""
    folder = Path(cfg.state_dir) / FOLDER
    if folder.exists() and not RUN.active() and not _journal(cfg):
        shutil.rmtree(folder, ignore_errors=True)


def bring_in(cfg, private: bool = False, settings: bool = True, busy=None, done=None, alarms=None) -> dict:
    """The person's yes: join what was opened with what is here. Asked again after an interruption, it carries on."""
    reason = busy() if busy else ""
    if reason:
        raise MoveError(reason)
    journal = _journal(cfg)
    if not journal and not RUN.plan:
        raise MoveError("Open the file again first.")
    _begin("copying", lambda: _bring_in(cfg, journal, private is True, settings is not False, alarms), done)
    return status(cfg)


def _bring_in(cfg, journal: dict, private: bool, settings: bool, alarms=None) -> None:
    home = Path(cfg.state_dir) / FOLDER
    if not journal:
        shutil.rmtree(home, ignore_errors=True)
        try:
            journal = _put_aside(cfg, home, private, settings)
        except BaseException:
            shutil.rmtree(home, ignore_errors=True)
            raise
    RUN.plan = None
    ctx, added = None, {}
    now = RUN.now
    now.update(state="joining", total=0, done=0)
    never = threading.Event()                                # (from here on it is not stopped halfway: it is short, and can be carried on)
    joined = vaults.bring(cfg, home / "notes", False, now, never, vaults.Carried(cfg.vault, "move:" + journal["id"])) if (home / "notes").is_dir() else {}
    now["state"] = "joining"
    ctx = Joining(journal["settings"], alarms, _brought_lines(cfg, journal["id"]))
    added["things"] = _files_in(cfg, home, ctx)
    state = _json((home / "state.json").read_bytes())
    for source in ("parts", "kept"):
        rows = state.get(source)
        for name, (_, join) in PARTS.items():
            if not isinstance(rows, dict) or not rows.get(name):
                continue
            try:
                added[name] = added.get(name, 0) + join(cfg, rows[name], ctx)
            except (ValueError, OSError, TypeError, KeyError, AttributeError, RecursionError) as problem:
                if isinstance(problem, MoveError) or isinstance(problem, OSError):
                    raise
                ctx.left.append({"settings": "Some settings", "learned": "What JARVIS had learned", "hq": "Some of your projects", "holograms": "Your own holograms"}.get(name, "Your " + name))
    now["state"] = "skills"
    added["skills"] = _skills_in(cfg, home, ctx)
    parts = state.get("parts") if isinstance(state.get("parts"), dict) else {}
    result = {"state": "done", "at": time.time(), "notes": joined, "added": added, "off": ctx.off, "left": list(dict.fromkeys(ctx.left))[:200],
              "projects": _some(parts.get("projects"), 200), "signins": journal["signins"], "refused": journal["refused"], "stayed": journal.get("stayed", 0),
              "looks": journal["settings"] and bool(parts.get("settings"))}
    atomic_write(Path(cfg.state_dir) / LAST, json.dumps(result, ensure_ascii=False))
    shutil.rmtree(home, ignore_errors=True)
    if vaults.is_own(cfg):
        vaults.prepare(cfg)
    from jcc import memory_search
    threading.Thread(target=memory_search._quietly, args=(cfg,), name="notes-index", daemon=True).start()
    RUN.now = {"state": "done"}


def _brought_lines(cfg, ident: str) -> set:
    """The keys of the lines in JARVIS's own lists that came in with this file and were not here before."""
    from jcc import memory
    out, before = set(), vaults.brought(cfg, "move:" + ident)
    for rel in vaults.MERGED:
        new, path = set((before.get(rel) or {}).get("new") or ()), Path(cfg.vault) / rel
        if new and path.is_file():
            out |= {memory.origin_key(line[2:]) for mark, line in vaults._marks(path.read_text("utf-8")).items() if mark in new}
    return out


def _put_aside(cfg, home: Path, private: bool, settings: bool) -> dict:
    """Read the file a second time and put what was agreed to in a folder of its own. It counts only once the journal is written."""
    plan, now = RUN.plan, RUN.now
    file = Path(plan["file"])
    stat = file.stat()
    if (stat.st_size, stat.st_mtime_ns) != plan["stamp"]:
        raise MoveError("The file has changed since it was opened. Open it again.")
    if shutil.disk_usage(Path(cfg.state_dir)).free < plan["size"] * 2.2 + 300_000_000:
        raise MoveError(f"There is not enough free space on this computer: this needs about {plan['size'] * 2.2 / 1e9 + .3:.1f} GB. Free some, then try again.")
    now.update(total=stat.st_size, done=0)
    ident, refused, failed, stayed = "", 0, 0, 0
    from jcc.chats import Chats
    gone, lost = Chats(cfg).deleted_ids(), set()
    with file.open("rb") as stream:
        for kind, name, at, shut, data in _records(stream, plan["code"], now, RUN.stop):
            if kind in ("about", "state"):
                if kind == "state":
                    state = _json(data)
                    if state != plan["state"]:
                        raise MoveError("The file has changed since it was opened. Open it again.")
                    if not private:
                        stayed += len(_some((state.get("kept") or {}).get("reminders"), 1000)) if isinstance(state.get("kept"), dict) else 0
                        state["kept"] = {}
                    for source in ("parts", "kept"):         # (what was remembered in a chat that was deleted here does not come back with it)
                        rows = (state.get(source) or {}).get("origins") if isinstance(state.get(source), dict) else None
                        for one in rows.values() if isinstance(rows, dict) else ():
                            lost |= {key for key, cid in one.items() if isinstance(cid, str) and cid in gone} if isinstance(one, dict) else set()
                    _put(home / "state.json", json.dumps(state, ensure_ascii=False).encode())
                continue
            if not _good(kind, name, data):
                refused += 1
                continue
            if kind == "note":
                try:
                    text = data.decode("utf-8-sig")
                except UnicodeError:
                    refused += 1
                    continue
                shut = shut or _closed(name, text)
                if lost and name in vaults.MERGED:
                    data = _strip(name, text, lost).encode()
                if _CHAT.fullmatch(name):
                    data = _settled(name, text, data)
                    if data is None:
                        refused += 1
                        continue
            elif kind == "file":
                shut = shut or "private" in name.lower().split("/")
            if shut and not private:
                stayed += 1
                continue
            place = {"note": "notes", "file": "notes", "artifact": "artifacts", "picture": "pictures", "image": "image-inputs", "skill": "skills"}[kind]
            try:
                vaults._write(home / place / name, data, at)
            except OSError as problem:
                import errno
                if problem.errno == errno.ENOSPC:
                    raise
                failed += 1                                  # (a name too long for this computer, for example)
        stream.seek(9)
        ident = stream.read(16).hex()
    signins = plan["about"].get("signins")
    journal = {"id": ident, "ready": True, "settings": settings, "refused": refused + failed, "stayed": stayed,
               "signins": [_line(n, 60) for n in signins if isinstance(n, str)][:40] if isinstance(signins, list) else []}
    _put(home / "journal.json", json.dumps(journal).encode())
    return journal


def _put(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".new")
    with temporary.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _settled(name: str, text: str, data: bytes) -> bytes | None:
    """A chat in which nothing is still going on: work that had not finished stays on the computer it was started on."""
    try:
        fm, body = parse_frontmatter(text)
    except (ValueError, RecursionError):
        return None
    rows = fm.get("messages")
    if fm.get("id") != _CHAT.fullmatch(name)[1] or not isinstance(rows, list) or not isinstance(fm.get("title"), str) \
            or not all(isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) for m in rows):
        return None
    going = [m for m in rows if str(m.get("status") or "") not in _DONE]
    for message in going:
        message["status"] = "cancelled"
    return render_note(fm, body).encode() if going else data


def _files_in(cfg, home: Path, ctx) -> int:
    """Pages and pictures: each has a name that belongs to it alone, so what is here already is the same thing."""
    from jcc import artifacts
    from jcc.chats import Chats
    state, new = Path(cfg.state_dir), 0
    for folder in ("pictures", "image-inputs"):
        for path in sorted((home / folder).glob("*")):
            if not (state / folder / path.name).exists():
                vaults._write(state / folder / path.name, path.read_bytes(), path.stat().st_mtime_ns)
                new += 1
    changed, gone = False, Chats(cfg).deleted_ids()
    with artifacts._lock:
        for path in sorted((home / "artifacts").glob("*.json")):
            target, record = state / "artifacts" / path.name, _artifact(path.name, path.read_bytes())
            if record and record["chat"] in gone:            # (its chat was deleted here: it does not come back)
                continue
            if target.exists() or record is None:
                if record and read_json(target, {}).get("versions") != record["versions"]:
                    record["id"] = record["id"][:-4] + hashlib.sha256(path.read_bytes()).hexdigest()[:4]       # (changed on both: both are kept)
                    record["title"] = record["title"][:90] + vaults.Carried.suffix
                    target = state / "artifacts" / (record["id"] + ".json")
                    if target.exists():
                        continue
                else:
                    continue
            atomic_write(target, json.dumps(record))
            changed, new = True, new + 1
        if changed:
            (state / "artifacts" / "index.json").unlink(missing_ok=True)       # (it is made again from the records)
    return new


def _skills_in(cfg, home: Path, ctx) -> int:
    """Skill packs go through the same door as any other: scanned here, and kept switched off."""
    from jcc import skills
    new, have = 0, skills._index(cfg)["packs"]
    for folder in sorted((home / "skills").glob("*")) if (home / "skills").is_dir() else ():
        if folder.name in have:
            continue
        try:
            skills.add_pack(cfg, str(folder), folder.name)
            new += 1
        except (ValueError, OSError):
            ctx.left.append(f"The skill pack “{folder.name[:60]}”: add it again under Skills")
    if new:
        ctx.off.append(f"{new} skill pack{'s were' if new > 1 else ' was'} scanned and kept switched off")
    return new
