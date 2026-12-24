"""Which vault JARVIS keeps its notes in, and bringing notes over from Obsidian.

JARVIS has a vault of its own: a folder of plain Markdown notes beside its data (config.own_vault). It needs no other
program. Its owner can use an Obsidian vault instead (`choose`), and can bring the notes of one over with one press
(`start`). That is a copy: nothing in the Obsidian vault is ever changed, moved or deleted.

Private notes stay behind. jcc/privacy.py decides what is private, the same way as for everything else: what is in a
Private folder, or marked `private: true`, is not copied, and only how many there were is said, never their names.

Pressing it again brings only what is new or changed since. What the owner changed or deleted in JARVIS in the meantime
is left as they left it. What was done is kept in `.jarvis/import.json` inside JARVIS's own vault."""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from jcc import memory_search, privacy
from jcc.chats import erased
from jcc.history import IMPORTED
from jcc.config import CHOSEN_VAULT, own_vault
from jcc.vault import Vault, atomic_write, parse_frontmatter, read_json, scan

FROM = " (from Obsidian)"
RECORD = ".jarvis/import.json"
LAST = "vault-import.json"                  # in the data folder: how the last import went, for the window
MERGED = ("System/JARVIS Memory.md", "Notes/Quick notes.md", "System/JARVIS Memory (this computer).md", "Notes/Quick notes (this computer).md")          # lists: lines are added to the ones that are there
# Notes JARVIS writes by itself, about this copy of itself: its own are kept.
MADE_HERE = {"system/router rules.md", "system/usage.md", "system/errors.md", "system/memory audit.md", "system/git backup.md",
             "system/history sync.md", "system/setup guide.md", "system/jarvis guide.md", "system/jarvis voice and pc control.md", "start here.md"}
FILES = set(".png .jpg .jpeg .gif .webp .svg .bmp .avif .heic .pdf .mp3 .wav .m4a .ogg .flac .mp4 .mov .webm .canvas .csv .txt .docx .xlsx .pptx .epub".split())
LARGEST = 200_000_000                       # a single file: larger ones (films) stay where they are
LARGEST_NOTE = 64_000_000
WAITING = ("queued", "running", "paused", "needs_approval")
FINISHED = ("done", "failed", "cancelled")
WORKERS = 8
GOING = ("looking", "copying", "waiting", "finishing")


# ---------------------------------------------------------------------------------------------- which vault is in use

def own(cfg) -> Path:
    return own_vault(cfg.state_dir)


def _same(a, b) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def is_own(cfg) -> bool:
    return _same(cfg.vault, own(cfg))


def _registry() -> Path:
    if os.environ.get("JCC_OBSIDIAN_HOME"):                       # (a test or a preview never looks at the real list)
        return Path(os.environ["JCC_OBSIDIAN_HOME"]) / "obsidian.json"
    if os.name == "nt":
        home = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        home = Path.home() / "Library" / "Application Support"
    else:
        home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return home / "obsidian" / "obsidian.json"


def known() -> list[Path]:
    """The vaults Obsidian has on this computer, the one used last first (its own list of them, which it keeps in a file)."""
    listed = read_json(_registry(), {}).get("vaults")
    rows = [row for row in listed.values() if isinstance(row, dict) and row.get("path")] if isinstance(listed, dict) else []
    rows.sort(key=lambda row: row["ts"] if isinstance(row.get("ts"), (int, float)) else 0, reverse=True)
    return [Path(str(row["path"])) for row in rows if os.path.isdir(str(row["path"]))]


def in_obsidian(cfg) -> bool:
    """Whether Obsidian can open the vault in use: a link to it then opens Obsidian, otherwise the note opens in JARVIS."""
    return not is_own(cfg) and any(_same(cfg.vault, place) for place in known())


def found(cfg) -> list[dict]:
    """The vaults that can be brought over, most likely first: the one in use, then Obsidian's own list."""
    places = ([] if is_own(cfg) else [Path(cfg.vault)]) + known()
    rows, seen = [], []
    for place in places:
        if any(_same(place, other) for other in seen) or _same(place, own(cfg)) or not place.is_dir():
            continue
        seen.append(place)
        rows.append({"path": str(place), "name": place.name, "current": _same(place, cfg.vault), "notes": len(scan(place))})
    return rows


def check(cfg, folder) -> Path:
    """The folder as a vault that can be used or brought over, or why not."""
    text = str(folder or "").strip().strip('"')
    if not text:
        raise ValueError("Choose the folder of your Obsidian vault.")
    place = Path(os.path.abspath(os.path.expanduser(text)))
    if not place.is_dir():
        raise ValueError("That folder is not there any more. Choose the folder of your Obsidian vault.")
    real, home = Path(os.path.realpath(place)), Path(os.path.realpath(Path.home()))
    if real == Path(real.anchor) or home.is_relative_to(real):
        raise ValueError("That is more than a vault. Choose the vault's own folder.")
    for kept in (own(cfg), Path(cfg.state_dir)):
        kept = Path(os.path.realpath(kept))
        if real.is_relative_to(kept) or kept.is_relative_to(real):
            raise ValueError("That folder is JARVIS's own. Choose the folder of your Obsidian vault.")
    return place


def follow(cfg) -> None:
    """Use the vault that is chosen now. (JARVIS's helper programs keep running while it is changed in the window.)"""
    if os.environ.get("JCC_VAULT"):
        return
    chosen = read_json(Path(cfg.state_dir) / CHOSEN_VAULT, {}).get("vault")
    if isinstance(chosen, str):
        cfg.vault = Path(chosen) if chosen else own(cfg)


def _use(cfg, place: Path | None) -> None:
    if os.environ.get("JCC_VAULT"):
        raise ValueError("The notes folder of this copy is fixed by the setting JCC_VAULT.")
    atomic_write(Path(cfg.state_dir) / CHOSEN_VAULT, json.dumps({"vault": str(place) if place else ""}, ensure_ascii=False))
    cfg.vault = place or own(cfg)


def prepare(cfg) -> None:
    """The folders and first notes JARVIS expects in the vault in use. Nothing that is there is overwritten."""
    from jcc.initialize import ensure_notes
    from jcc.setup_vault import setup
    setup(cfg)
    ensure_notes(cfg)


def choose(cfg, folder, busy=None) -> dict:
    """Keep notes in an Obsidian vault (`folder`), or in JARVIS's own ("")."""
    if RUN.active():
        raise ValueError("Your notes are being brought over. Wait until that is finished.")
    place = check(cfg, folder) if folder else None
    reason = busy() if busy else ""
    if reason:
        raise ValueError(reason)
    if place and not _same(place, cfg.vault):
        _guard_inbox(place)
    _use(cfg, place)
    prepare(cfg)
    return status(cfg)


def _guard_inbox(place: Path) -> None:
    """JARVIS carries out the open boxes in Inbox.md. An Inbox.md that was in a vault before JARVIS is its owner's own
    list, so it must not be started on: JARVIS cannot use that vault until the note has another name."""
    inbox = place / "Inbox.md"
    if (place / "System" / "Router Rules.md").is_file() or not inbox.is_file():
        return                                     # (JARVIS has used this vault before: it is the Inbox it knows)
    try:
        text = inbox.read_text("utf-8", errors="replace")
    except OSError as problem:
        raise ValueError("Inbox.md in that vault could not be read, so nothing was changed.") from problem
    if re.search(r"^\s*- \[ \] \S", text, re.M):
        raise ValueError("That vault has an Inbox.md with open boxes, and JARVIS would start doing them. Give that note another name in Obsidian, then try again.")


# --------------------------------------------------------------------------------------------------- looking things up

def recall(cfg, query: str, chat: str = "", phone: bool = False, used=None) -> str:
    """What the notes and earlier chats say about this, then what Hindsight says where its owner connected that.

    chat: the chat that asks, which is left out (it is being read already). phone: asked from a phone, which is told no
    more here than it may read itself: no other chats, and nothing kept from leaving this computer.
    used: called with the names of the notes the answer is made from, before it is given."""
    from jcc import hindsight
    from jcc import phone as phones
    query = " ".join(str(query or "").split())[:500]
    if len(query) < 2:
        raise ValueError("Say what to look for in your memory.")

    def allowed(rel):
        if chat and rel == f"Conversations/{chat}.md":
            return False
        return not phone or not phones.private_rel(cfg.vault, rel, "")

    text = memory_search.recall(cfg, query, 6, allowed)
    if used:
        used([rel + ".md" for rel in re.findall(r"^- \[\[(.+?)\]\]: ", text, re.M)])
    if hindsight.connected(cfg) and not phone:      # (it holds every chat, and cannot say which of them stay here)
        try:
            more = hindsight.recall(cfg, query)
        except (ValueError, OSError):             # (what is on this computer is still an answer)
            if not text:
                raise
            more = ""
        text = "\n".join(part for part in (text, more) if part)
    return text


# ------------------------------------------------------------------------------------------------------- bringing over

class Stopped(Exception):
    pass


class Carried:
    """Notes that came from the owner's other computer (jcc/moving.py), waiting in a folder of JARVIS's own. What may be
    private in them was asked and sorted out before they got there. They go into the vault in use. Nothing in it is ever
    taken out or written over because of them, whoever made the file they came in."""
    suffix = " (from your other computer)"

    def __init__(self, target: Path, key: str):
        self.target, self.key = Path(target), key


class Run:
    """The import that is going on, if any. There is one at a time."""

    def __init__(self):
        self.lock, self.thread, self.stop, self.now = threading.Lock(), None, threading.Event(), {}

    def active(self) -> bool:
        return bool(self.thread and self.thread.is_alive())


RUN = Run()


def status(cfg) -> dict:
    """For the window: where the notes are, and how the import is going or went."""
    going = dict(RUN.now) if RUN.active() else read_json(Path(cfg.state_dir) / LAST, {})
    running = going.get("state") in GOING and RUN.active()
    mine = is_own(cfg)
    kept = 0 if mine or running else sum(1 for rel in scan(own(cfg)) if rel.lower() not in MADE_HERE)      # what waits in JARVIS's own vault
    return {"own": mine, "kept": kept, "path": str(cfg.vault), "name": Path(cfg.vault).name, "own_path": str(own(cfg)), "obsidian": in_obsidian(cfg),
            "backup": (Path(cfg.state_dir) / "github.json").exists(), "fixed": bool(os.environ.get("JCC_VAULT")),
            "running": running, "import": going}


def start(cfg, folder, busy=None, done=None) -> dict:
    """Bring the notes of a vault over, in the background. If it is the vault JARVIS uses now, JARVIS uses its own
    from then on. busy(): why JARVIS cannot change vaults this moment, or "". done(): told when it is finished."""
    source = check(cfg, folder)
    moving = _same(source, cfg.vault)
    if moving and os.environ.get("JCC_VAULT"):
        raise ValueError("The notes folder of this copy is fixed by the setting JCC_VAULT.")
    with RUN.lock:
        if RUN.active():
            raise ValueError("Your notes are already being brought over.")
        RUN.stop.clear()
        RUN.now = {"state": "looking", "name": source.name, "path": str(source), "done": 0, "total": 0, "moved": moving}

        def work():
            try:
                _whole(cfg, source, moving, busy)
                RUN.now["state"] = "done"
            except Stopped:
                RUN.now["state"] = "stopped"
            except Exception as problem:  # noqa: BLE001 - whatever it was, the window has to say that it did not finish
                RUN.now.update(state="failed", error=str(problem)[:300] if isinstance(problem, (ValueError, OSError)) else type(problem).__name__)
            RUN.now["at"] = time.time()
            try:
                atomic_write(Path(cfg.state_dir) / LAST, json.dumps(RUN.now))
            except OSError:
                pass
            if done:
                done()
        RUN.thread = threading.Thread(target=work, name="vault-import", daemon=True)
        RUN.thread.start()
    return status(cfg)


def cancel(cfg) -> dict:
    """Stop at the next note. What is already copied stays; pressing import again carries on from there."""
    RUN.stop.set()
    return status(cfg)


def _whole(cfg, source: Path, moving: bool, busy) -> None:
    result = bring(cfg, source, moving, RUN.now, RUN.stop)
    if moving:
        while busy and busy():                       # a job or an answer writes to the vault it began in: let it finish there
            RUN.now["state"] = "waiting"
            if RUN.stop.wait(1):
                raise Stopped
        RUN.now["state"] = "finishing"
        result = _sum(result, bring(cfg, source, moving, {}, threading.Event()))        # what changed while it was copied
        _use(cfg, None)
        result = _sum(result, bring(cfg, source, moving, {}, threading.Event()))        # ... and in the moment of changing over
    if is_own(cfg):
        prepare(cfg)
        threading.Thread(target=memory_search._quietly, args=(cfg,), name="notes-index", daemon=True).start()       # (the notes are there now; search need not be waited for)
    RUN.now.update(result)


def _sum(first: dict, second: dict) -> dict:
    """Two passes as one result: counts of what was done add up; what was left out is as the last pass found it."""
    return {**second, **{key: first[key] + second[key] for key in ("added", "updated", "files", "both")}}


def _print(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


_LINKED = re.compile(r"\[\[([^\]|#\n]+)|\]\(<?([^)>\n]+)")


def _linked(text: str) -> set[str]:
    """The names of the files a note shows or links to."""
    from urllib.parse import unquote
    names = set()
    for wiki, web in _LINKED.findall(text):
        name = (wiki or unquote(web.split(' "')[0])).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].strip().lower()
        if "." in name:
            names.add(name)
    return names


def _write(path: Path, data: bytes, stamp: int) -> None:
    """The bytes as they are, all or nothing, with the time the original was changed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(data)
        os.utime(temporary, ns=(stamp, stamp))
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _aside(rel: str, suffix: str = FROM) -> str:
    stem, dot, end = rel.rpartition(".")
    return stem + suffix + dot + end


def _unfinished(rel: str, text: str, carried) -> bool:
    """Whether a note is a piece of work that JARVIS would start here. The whole header is read, however long it is, and
    the folder's name counts however it is written: that is how the queue finds them (jcc/task_queue.py)."""
    if not rel.casefold().startswith(("jobs/", "requests/")):
        return False
    status = parse_frontmatter(text)[0].get("status")
    return status not in FINISHED if carried else status in WAITING


def _closed(text: str) -> bool:
    """Whether a note's own header keeps it from being read or from leaving this computer."""
    header = parse_frontmatter(text)[0]
    return privacy.withheld(header) or privacy.stays_here(header)


def _goes_on(mine: str, theirs: str) -> str:
    """How two saved chats with the same id belong together: "same" (theirs has nothing new), "longer" (theirs is mine and
    what was said after it), or "" (they went different ways)."""
    def said(text):
        rows = parse_frontmatter(text)[0].get("messages")
        return [(m.get("role"), m.get("content")) for m in rows if isinstance(m, dict)] if isinstance(rows, list) else None
    ours, other = said(mine), said(theirs)
    if ours is None or other is None or _closed(mine) != _closed(theirs):
        return ""
    return "same" if ours[:len(other)] == other else "longer" if other[:len(ours)] == ours else ""


def _marks(text: str) -> dict[str, str]:
    """The lines ("- ...") of a list, by a short mark of each."""
    lines = [line.rstrip() for line in text.splitlines() if line.startswith("- ") and line[2:].strip()]
    return {_print(line.lower().encode())[:12]: line for line in lines}


def _merge(mine: str, theirs: str, before: set[str]) -> tuple[str, set[str]]:
    """The lines of their list that are new, put above mine (they are older), and the marks of the lines that were added.
    `before`: marks of the lines seen earlier, so one the owner has since taken out does not come back."""
    marks = _marks(theirs)
    have = {line.rstrip().lower() for line in mine.splitlines()}
    new = [line for mark, line in marks.items() if mark not in before and line.lower() not in have]
    if new:
        rows = mine.rstrip("\n").split("\n")
        at = next((n for n, row in enumerate(rows) if row.startswith("- ")), None)
        rows = rows + ([""] if rows[-1].strip() else []) + new if at is None else rows[:at] + new + rows[at:]
        mine = "\n".join(rows) + "\n"
    return mine, {_print(line.lower().encode())[:12] for line in new}


def brought(cfg, key: str) -> dict:
    """What came in under this name earlier (see Carried)."""
    every = read_json(Path(cfg.state_dir) / "moved-notes.json", {})
    return every[key] if isinstance(every.get(key), dict) else {}


def made_here(rel: str, text: str) -> bool:
    """A note JARVIS makes by itself in every vault, so it is not taken from one to another."""
    from jcc import setup_vault
    return rel.lower() in MADE_HERE or rel == "Dashboard.md" and _old_dashboard(text) or bool(re.search(r"(^|/)_About [^/]+\.md$", rel)) \
        or text.replace("\r\n", "\n").strip() == {"inbox.md": setup_vault.INBOX, "private/readme.md": setup_vault.PRIVATE}.get(rel.lower(), "\0").strip()


def _untouched(rel: str, data: bytes) -> bool:
    """Whether a note in JARVIS's vault is still the empty one JARVIS put there."""
    from jcc import setup_vault
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").strip()
    first = {"Priorities.md": setup_vault.PRIORITIES, "Tasks.md": setup_vault.TASKS, "Dashboard.md": setup_vault.OWN_DASHBOARD}.get(rel)
    if first is not None:
        return text.split("\n\n## JARVIS workspace\n")[0].strip() == first.strip()
    if rel.startswith("Projects/") and rel.endswith("/Memory.md"):
        return "\nAdd durable project requirements and decisions here. JARVIS retrieves this note for coding tasks.\n" in text \
            and text.endswith("Deployment, secrets and risk limits remain protected.") and text.count("\n") < 20
    return False


def _old_dashboard(text: str) -> bool:
    """The Dashboard JARVIS made for an Obsidian vault: its tables need an Obsidian plugin, so it is not brought over."""
    from jcc import setup_vault
    plain = lambda t: re.sub(r'`[^`]* ask "your request"`', "", t.replace("\r\n", "\n").split("\n\n## JARVIS workspace\n")[0]).strip()
    return plain(text) in (plain(setup_vault.DASHBOARD), plain(setup_vault.OWN_DASHBOARD), "# Dashboard")


def _other_chat(rel: str, text: str, target: Path) -> tuple[bytes, str]:
    """A second version of a chat, as a chat of its own: its id is made from what is in it, so it is the same one each time."""
    from jcc.vault import render_note
    fm, body = parse_frontmatter(text)
    old = rel.rsplit("/", 1)[-1][:-3]
    fm["id"] = old[:-4] + _print(text.encode())[:4]
    fm["title"] = str(fm.get("title") or "Chat")[:70] + Carried.suffix
    return render_note(fm, body).encode(), "Conversations/" + fm["id"] + ".md"


def _hide(text: str) -> str:
    """The same note, marked private."""
    if text.lstrip("\ufeff").startswith("---"):
        head, _, rest = text.partition("\n")
        return head + "\nprivate: true\n" + rest
    return "---\nprivate: true\n---\n" + text


def bring(cfg, source: Path, moving: bool, now: dict, stop: threading.Event, carried: Carried | None = None) -> dict:
    """One pass: every note and file of `source` that JARVIS's vault does not have yet, or has as it was before."""
    source, target = Path(source), carried.target if carried else own(cfg)
    record_path = Path(cfg.state_dir) / "moved-notes.json" if carried else target / RECORD
    everything = read_json(record_path, {})
    key = carried.key if carried else os.path.normcase(os.path.realpath(source))
    suffix = carried.suffix if carried else FROM
    record = everything.get(key) if isinstance(everything.get(key), dict) else {}
    every = scan(source, suffix="")
    notes = {rel: at for rel, at in every.items() if rel.lower().endswith(".md")}
    others = {rel: at for rel, at in every.items() if os.path.splitext(rel)[1].lower() in FILES}
    count = dict.fromkeys(("added", "updated", "same", "private", "private_files", "failed", "files", "left", "both"), 0)
    # private_links, open_links: the files that private notes show, and that the others do. taken: names given out in this pass.
    lock, private_links, open_links, taken = threading.Lock(), set(), set(), set()
    from jcc.erase import requests_gone
    gone = requests_gone(cfg)

    changed = {rel for rel, at in {**notes, **others}.items() if (record.get(rel) or {}).get("at") != list(at)}
    need = sum({**notes, **others}[rel][1] for rel in changed)
    spot = target
    while not spot.exists():
        spot = spot.parent
    if need and shutil.disk_usage(spot).free < need * 1.1 + 300_000_000:
        raise ValueError(f"There is not enough free space: the notes need about {need / 1e9:.1f} GB. Free some space, then try again.")
    target.mkdir(parents=True, exist_ok=True)
    now.update(state="copying", total=len(notes) + len(others), done=0)

    def add(what, by=1):
        with lock:
            count[what] += by

    def withdraw(rel, entry):
        """A note that was brought over and is private now: JARVIS's copy of it goes too, or, where the owner has
        written in it since, is marked private as well."""
        dest = target / entry["to"]
        if dest.is_file() and "lines" in entry:
            added = set(entry.get("new") or ())
            rows = dest.read_text("utf-8").splitlines(keepends=True)
            atomic_write(dest, "".join(row for row in rows if not added & set(_marks(row))))
        elif dest.is_file():
            data = dest.read_bytes()
            if _print(data) == entry["print"]:
                dest.unlink()
            elif not privacy.withheld(parse_frontmatter(data.decode("utf-8", errors="replace"))[0]):
                atomic_write(dest, _hide(data.decode("utf-8", errors="replace")))
        record.pop(rel, None)

    def free(rel, dest):
        """A name for a note that cannot have its own, because another note has it."""
        stem, dot, end = _aside(rel, suffix).rpartition(".")
        with lock:
            tries = [dest] if dest != rel else []
            tries += [stem + dot + end] + [f"{stem} {n}{dot}{end}" for n in range(2, 1000)]
            dest = next(name for name in tries if name.lower() not in taken and not (target / name).exists())
            taken.add(dest.lower())
            count["both"] += 1
        return dest

    def place(rel, data, at, entry, kind, links=()):
        """Put one file where it belongs, without losing anything that is there."""
        if rel.startswith("Conversations/") and erased(cfg, rel[14:-3] if rel.count("/") == 1 else IMPORTED + Path(rel).stem[:12]):
            return                                             # (deleted for good in JARVIS: a copy does not bring it back)
        if kind == "note" and Path(rel).stem in gone:
            return                                             # (what was asked in such a chat, or the note of its job)
        dest = (entry or {}).get("to") or (_aside(rel, suffix) if rel.lower() == "inbox.md" else rel)       # (Inbox.md is what JARVIS does: never someone's own list)
        path, mark = target / dest, _print(data)
        if entry:
            if not path.is_file():
                record[rel] = {**entry, "at": list(at)}
                return                                         # its owner deleted it in JARVIS: it stays deleted
            current = _print(path.read_bytes())
            if current != entry["print"] and current != mark:  # changed here and there: both are kept
                dest = free(rel, dest)
            _write(target / dest, data, at[0])
            add("updated")
        else:
            current = path.read_bytes() if path.is_file() else None
            if current is not None and _print(current) == mark:
                add("same")
            elif carried and dest == rel and (target / _aside(rel, suffix)).is_file() and _print((target / _aside(rel, suffix)).read_bytes()) == mark:
                dest = _aside(rel, suffix)                     # (put aside before the app was closed in the middle of it)
                add("same")
            else:
                if current is not None and not _untouched(rel, current):
                    dest = free(rel, dest)
                _write(target / dest, data, at[0])
                add("added" if kind == "note" else "files")
        record[rel] = {"at": list(at), "to": dest, "print": mark, **({"links": sorted(links)} if links else {})}

    def note(rel):
        if stop.is_set():
            return
        at, path, entry = notes[rel], source / rel, record.get(rel)
        try:
            if rel not in changed:
                with lock:
                    open_links.update(entry.get("links") or ())
                add("same")
                return
            if not carried and not privacy.safe_path(path, source):
                add("private")
                try:
                    text = path.read_text("utf-8", errors="replace") if at[1] < LARGEST_NOTE else ""
                except OSError:
                    text = ""
                with lock:
                    private_links.update(_linked(text))
                if entry:
                    withdraw(rel, entry)
                return
            if at[1] > LARGEST_NOTE:
                add("failed")
                return
            data = path.read_bytes()
            text = data.decode("utf-8-sig")
            if not carried and not privacy.importable(path, source, text):
                add("private")
                with lock:
                    private_links.update(_linked(text))
                if entry:
                    withdraw(rel, entry)
                return
            if made_here(rel, text):
                add("left")
                return
            if not moving and _unfinished(rel, text, carried):
                add("left")                                    # (unfinished work of another vault would be started again here)
                return
            links = _linked(text) if not rel.startswith(("Conversations/", "Requests/")) else set()
            with lock:
                open_links.update(links)
            if carried and rel.startswith("Conversations/") and not entry and (target / rel).is_file():
                how = _goes_on((target / rel).read_text("utf-8"), text)
                if how:
                    if how == "longer":
                        _write(target / rel, data, at[0])
                    add("updated" if how == "longer" else "same")
                    record[rel] = {"at": list(at), "to": rel, "print": _print((target / rel).read_bytes())}
                    return
                data, rel_new = _other_chat(rel, text, target)     # (the same chat carried on differently on each: both are kept)
                place(rel_new, data, at, None, "note")
                add("both")
                record[rel] = {**record.pop(rel_new), "at": list(at)}
                return
            mine = (target / rel).read_text("utf-8") if rel in MERGED and (target / rel).is_file() else ""
            # (A list that is private or stays on its computer is never poured into one that is not.)
            if rel in MERGED and (not mine or _closed(mine) or not _closed(text)):
                dest = target / rel
                before = set((entry or {}).get("lines") or ())
                joined, new = _merge(mine, text, before) if mine or entry else (text, set(_marks(text)))
                if joined != mine:
                    atomic_write(dest, joined)
                    add("updated" if entry else "added")
                else:
                    add("same")
                record[rel] = {"at": list(at), "to": rel, "print": "", "lines": sorted(before | set(_marks(text))),
                               "new": sorted(new | set((entry or {}).get("new") or ()))}
                return
            place(rel, data, at, entry, "note", links)
        except (OSError, UnicodeError):
            add("failed")
        finally:
            with lock:
                now["done"] = now.get("done", 0) + 1

    def file(rel):
        if stop.is_set():
            return
        at, path = others[rel], source / rel
        try:
            name = rel.rsplit("/", 1)[-1].lower()
            if not carried and (not privacy.safe_path(path, source) or name in private_links and name not in open_links):
                add("private_files")
                if record.get(rel):
                    withdraw(rel, record[rel])
                return
            if rel not in changed:
                return
            if at[1] > LARGEST:
                add("left")
                return
            place(rel, path.read_bytes(), at, record.get(rel), "file")
        except OSError:
            add("failed")
        finally:
            with lock:
                now["done"] = now.get("done", 0) + 1

    try:
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(note, notes))
            list(pool.map(file, others))
        # A note that was brought over and has since been put in a Private folder is not where it was: its copy goes too.
        hidden = set() if carried else {rel.rsplit("/", 1)[-1].lower() for rel in notes if not privacy.safe_path(source / rel, source)}
        for rel in [r for r in record if r not in notes and r not in others and r.rsplit("/", 1)[-1].lower() in hidden]:
            withdraw(rel, record[rel])
    finally:
        everything[key] = record
        atomic_write(record_path, json.dumps(everything))
    if stop.is_set():
        raise Stopped
    now.update(count)
    return count
