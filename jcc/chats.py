"""Project-linked chats. Obsidian Markdown is the source of truth."""
from __future__ import annotations

import os
import re
import json
import threading
import time
from pathlib import Path

from jcc import profiles, receipts
from jcc.config import Config
from jcc.lock import InstanceLock
from jcc.redact import redact
from jcc.vault import Vault, parse_frontmatter, render_note, scan

CHAT_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4,12}$")
RECORD = 24_000                # characters of a chat handed to an AI that takes it up (about 6,000 tokens, paid for once)
UNFINISHED = ("running", "queued")
SHORTENED = "The start of the conversation, each message shortened:"
COMMON = frozenset("the and for you your was were what when where which who how did does that this with from have has had are about "
                   "is it in on of to my me we do be an as at or if so say said tell told earlier before again".split())
_SEEN: dict[str, tuple] = {}   # chat note -> (its signature, the linked note and its signature, what was read, when)


_TEXTS: dict[str, tuple] = {}  # the chats read last: path -> (the file's signature, its text)


def _chat_text(vault: Vault, rel: str) -> str | None:
    """A chat's note. One request reads it several times over, and opening a file just written takes some milliseconds
    each time (it is checked for viruses first), so its text is kept until the file is another one or has changed."""
    path = vault.path(rel)
    try:
        status = path.stat()
    except OSError:
        return vault.read(rel)
    key, signature = str(path), (status.st_mtime_ns, status.st_size, status.st_ino)
    kept = _TEXTS.get(key)
    if kept and kept[0] == signature:
        return kept[1]
    text = vault.read(rel)
    if text is not None:                       # (signed with what the file was before it was read: a newer one is read again)
        _TEXTS.pop(key, None)
        while len(_TEXTS) >= 8:
            _TEXTS.pop(next(iter(_TEXTS), None), None)
        _TEXTS[key] = (signature, text)
    return text


def clip(text: str, most: int) -> str:
    """Text cut to a length: its start and its end, since an answer's point is as often in its last lines as in its first."""
    text = str(text or "").strip()
    if len(text) <= most:
        return text
    end = most // 4
    return text[:most - end - 5].rstrip() + " […] " + text[-end:].lstrip()


def said(message: dict, most: int) -> str:
    """One message of a chat as it is told to an AI: who said it, what it answered, and what was done for it."""
    about, steps = message.get("reply_to"), message.get("steps")
    line = str(message.get("role") or "")
    if isinstance(about, dict) and about.get("text"):
        line += ' (replying to "' + clip(" ".join(str(about["text"]).split()), 200) + '")'
    line += ": " + clip(message.get("content"), most)
    if isinstance(steps, list) and steps and message.get("model") != "instant":
        line += "\n(Done for it: " + "; ".join(str(step) for step in steps[-6:])[:300] + ")"
    if message.get("status") == "cancelled":
        line += "\n(The user stopped this before it was finished.)"
    return line


def outline(rows: list[dict], most: int) -> str:
    """A line for each message. Where even those are too many: the first few, how many are left out, and the latest."""
    lines = [f"{m['role']}: " + clip(" ".join(str(m["content"]).split()), 160) for m in rows]
    if sum(len(line) + 1 for line in lines) <= most:
        return "\n".join(lines)
    start, end, room = [], [], most - 60
    for line in lines[:6]:
        if len(line) + 1 > room // 2:
            break
        start.append(line)
        room -= len(line) + 1
    for line in reversed(lines[len(start):]):
        if len(line) + 1 > room:
            break
        end.insert(0, line)
        room -= len(line) + 1
    return "\n".join([*start, f"({len(lines) - len(start) - len(end)} messages left out here)", *end])


def quoted(chat: dict, wanted) -> dict | None:
    """The message its owner is replying to, as it is kept with the reply: {"role", "text", "receipt"}. Its words are taken
    from the chat itself; from the window comes only which message it is, and which part of it was selected."""
    if not isinstance(wanted, dict):
        return None
    role, receipt, at = wanted.get("role"), str(wanted.get("receipt") or ""), wanted.get("index")
    rows = chat.get("messages") or []
    found = next((m for m in rows if receipt and m.get("receipt") == receipt and m.get("role") == role), None)
    if not found and not receipt and isinstance(at, int) and not isinstance(at, bool) and 0 <= at < len(rows) and rows[at].get("role") == role:
        found = rows[at]                            # (a chat brought in from another app: its messages have no receipt)
    text = str((found or {}).get("content") or "").strip()
    if not text:
        return None
    part = str(wanted.get("part") or "").strip()[:2000]
    plain = lambda words: re.sub(r"[\W_]+", "", words)   # noqa: E731 - (what is selected on the screen has no Markdown in it)
    chosen = bool(part) and plain(part) in plain(text)
    return {"role": found["role"], "text": redact(part if chosen else clip(text, 2000)), **({"receipt": found["receipt"]} if found.get("receipt") else {}),
            **({"part": True} if chosen else {})}


def replying(about: dict | None) -> str:
    """The same, as a coding job is told it."""
    return "The user's request is a reply to this earlier message of the chat:\n<quoted>\n" + str(about["text"]) + "\n</quoted>\n\n" if about else ""


def with_held(rows: list[dict], held) -> list[dict]:
    """The messages of a chat with those answers in place that are not written into its note yet (Assistant._keep)."""
    for late in held:
        rows = [{**m, **late} if m.get("receipt") == late["receipt"] and m["role"] == late["role"] else m for m in rows]
    return rows


def mark_of(cfg, cid: str) -> dict | None:
    """What is written down about a deleted chat (jcc/erase.py); {} for one that is only out of sight, None for a chat that is not deleted."""
    if not CHAT_ID.fullmatch(str(cid or "")):
        return None
    path = cfg.state_dir / "deleted-chats" / cid
    for attempt in range(6):
        try:
            text = path.read_text("utf-8")
            break
        except FileNotFoundError:
            return None
        except PermissionError:                 # (being replaced at this very moment)
            if attempt == 5:
                raise
            time.sleep(0.03 * (attempt + 1))
    try:
        found = json.loads(text) if text.strip() else {}
    except ValueError:
        found = {}
    return found if isinstance(found, dict) else {}


def write_mark(cfg, cid: str, mark: dict) -> None:
    from jcc.vault import atomic_write
    atomic_write(cfg.state_dir / "deleted-chats" / cid, json.dumps(mark))
    if mark.get("state") == "erased":
        _TEXTS.pop(str(cfg.vault / "Conversations" / (cid + ".md")), None)
        _SEEN.pop(str(cfg.vault / "Conversations" / (cid + ".md")), None)


def erased(cfg, cid: str) -> bool:
    """Whether a chat was deleted for good, or is just being: nothing may write it again."""
    return (mark_of(cfg, cid) or {}).get("state") in ("erasing", "erased")


class Busy(ValueError):
    """The chat is being written by something else and did not come free in time. (Nothing is wrong with it: try again.)"""


class _Folders:
    """When each note in a folder last changed, learned from one listing of the folder instead of one question per note."""

    def __init__(self, vault: Path):
        self.vault, self.seen = vault, {}

    def listed(self, note: str) -> bool:
        return note.replace("\\", "/").rpartition("/")[0] in self.seen

    def stamp(self, note: str) -> str:
        folder, _, name = note.replace("\\", "/").rpartition("/")
        table = self.seen.get(folder)
        if table is None:
            table = self.seen[folder] = {}
            try:
                with os.scandir(self.vault / folder) as rows:
                    for row in rows:
                        try:
                            status = row.stat()
                            table[os.path.normcase(row.name)] = f"{status.st_mtime_ns}:{status.st_size}"
                        except OSError:
                            continue
            except OSError:
                pass
        return table.get(os.path.normcase(name), "missing")


def _metadata(path: Path, signature: str, vault: Path, folders: _Folders):
    """The header of a chat note, read again only when the note (or the imported note it points to) has changed.

    Listing chats is asked for every few seconds; reading hundreds of notes each time made the whole app sluggish."""
    from jcc.privacy import chat_metadata
    key = str(path)
    known = _SEEN.get(key)
    if known and known[0] == signature:
        linked, linked_stamp, metadata, at = known[1], known[2], known[3], known[4]
        if metadata is None:
            if time.time() - at < 60:          # hidden (private): look again once a minute in case that changed
                return None
        elif not linked or folders.stamp(linked) == linked_stamp:
            return metadata
    metadata = chat_metadata(path, vault)
    linked = str(metadata.get("imported_note") or "") if metadata else ""
    if linked and not folders.listed(linked):        # its folder is listed before the note is read, so a change in between is never missed
        folders.stamp(linked)
        metadata = chat_metadata(path, vault)
        linked = str(metadata.get("imported_note") or "") if metadata else ""
    if len(_SEEN) > 20000:
        _SEEN.clear()
    _SEEN[key] = (signature, linked, folders.stamp(linked) if linked else "", metadata, time.time())
    return metadata


# The list of chats is kept between starts (conversation-index.json), with what each note said when it was last read. There
# can be thousands of them, in a synced folder: opening every one before the window showed anything took minutes.
LISTED = ("id", "title", "project", "updated", "source", "source_id", "archived", "parent", "kept_from")
READ_AS = 3                      # how the header of a chat is read. One more when that or the privacy rules change: all are then read again
SAVE_EVERY = 20                  # seconds between two savings of the list, while chats are only added or changed
_LISTS: dict[str, "_List"] = {}  # the list of each index file, for the whole program
_LISTS_LOCK = threading.Lock()


class _List:
    def __init__(self, path: Path):
        self.path, self.lock, self.starting = path, threading.Lock(), threading.Lock()
        self.stamp, self.rows, self.saved, self.saved_at = None, {}, {}, 0.0
        self.partial: list[dict] = []          # what a listing that is still going on has so far
        self.last: list[dict] | None = None    # the last whole list
        self.began = self.last_began = 0       # when each of these two was begun (as a file's time)
        self.progress = {"done": 0, "of": 0}   # how many notes that listing has been through
        self.worker = None                     # that listing, when somebody did not wait for it

    def load(self) -> dict:
        """What was kept, read again only when another program (or a test) has written the file."""
        try:
            status = self.path.stat()
            stamp = (status.st_mtime_ns, status.st_size)
        except OSError:
            stamp = None
        if stamp != self.stamp or stamp is None:
            try:
                rows = json.loads(self.path.read_text("utf-8")) if stamp else {}
            except (OSError, ValueError):
                rows = {}
            self.rows = {k: v for k, v in rows.items() if isinstance(v, dict)} if isinstance(rows, dict) else {}
            self.saved, self.stamp = self.rows, stamp
        return self.rows

    def keep(self, rows: dict) -> None:
        from jcc.vault import atomic_write
        self.rows = rows
        if rows == self.saved:
            return
        gone = any(cid not in rows for cid in self.saved)           # deleted, or private now: its title does not stay behind
        few = len(self.saved) > 200 and sum(rows[k] != self.saved.get(k) for k in rows) < 50
        if few and not gone and time.time() - self.saved_at < SAVE_EVERY:
            return
        try:
            atomic_write(self.path, json.dumps(rows))
            status = self.path.stat()
            self.stamp, self.saved, self.saved_at = (status.st_mtime_ns, status.st_size), rows, time.time()
        except (OSError, TypeError):
            pass                 # it only saves reading the notes again: the list itself is ready


def _list_of(path: Path) -> _List:
    with _LISTS_LOCK:
        return _LISTS.setdefault(str(path), _List(path))


class _Listing(threading.Thread):
    """One listing in the background: see Chats.list_soon."""

    def __init__(self, chats):
        super().__init__(daemon=True, name="chat-list")
        self.chats, self.rows, self.problem = chats, [], None

    def run(self):
        try:
            self.rows = self.chats.list()
        except Exception as problem:  # noqa: BLE001 - handed to whoever asked
            self.problem = problem


class Chats:
    def __init__(self, cfg: Config):
        self.cfg, self.vault = cfg, Vault(cfg.vault)

    def get(self, cid: str) -> dict:
        if not CHAT_ID.fullmatch(cid):
            raise ValueError("Invalid chat.")
        text = _chat_text(self.vault, f"Conversations/{cid}.md")
        if text is None:
            raise ValueError("Chat not found.")
        fm, _ = parse_frontmatter(text)
        from jcc.privacy import withheld,note as eligible_note
        # The same rule the list of chats goes by: a chat that is not listed cannot be had by its id either.
        if withheld(fm) or fm.get("imported_note") and eligible_note(self.cfg.vault/str(fm["imported_note"]),self.cfg.vault,explicit=True,headers_only=True) is None:
            raise ValueError("This chat is marked private.")
        return fm

    def is_deleted(self, cid: str) -> bool:
        return bool(CHAT_ID.fullmatch(str(cid or ""))) and (self.cfg.state_dir / "deleted-chats" / cid).exists()

    def withheld(self, cid: str) -> bool:
        """Whether a chat is there but may not be read (it is marked private). Only its header is looked at, and only
        when the note has changed since it was last looked at. A chat that is not there at all is not withheld."""
        if not CHAT_ID.fullmatch(str(cid or "")):
            return False
        path = self.cfg.vault / "Conversations" / (cid + ".md")
        try:
            status = path.stat()
        except OSError:
            return False
        return _metadata(path, f"{status.st_mtime_ns}:{status.st_size}", self.cfg.vault, _Folders(self.cfg.vault)) is None

    def save(self, chat: dict) -> None:
        if erased(self.cfg, chat["id"]):
            raise ValueError("This chat has been deleted for good.")
        chat['has_local_work']=any(m.get('receipt') for m in chat['messages'])
        body = [f"# {chat['title']}", "", f"Project: {chat.get('project') or 'General'}", ""]
        if chat.get("project"):
            body += [f"Memory: [[Projects/{chat['project']}/Memory]]", ""]
        for m in chat["messages"]:
            body += [f"## {m['role'].title()}", "", m["content"], ""]
            if m.get("receipt"):
                body += [f"[[{receipts.receipt_rel(m['receipt']).removesuffix('.md')}|Job details]] · {m.get('status', '')}", ""]
        self.vault.write(f"Conversations/{chat['id']}.md", render_note(chat, "\n".join(body)))

    def create(self, title: str = "New chat", project: str | None = None, parent: str | None = None, by_agent: bool = False) -> dict:
        """A new chat. parent: the Master chat it belongs to (a piece of work the agents do for a request made there).
        by_agent: its name and first words come from an AI that has read the project."""
        if project and project not in self.cfg.projects:
            raise ValueError("Project not found.")
        if parent is not None and not CHAT_ID.fullmatch(str(parent)):
            raise ValueError("Invalid chat.")
        chat = {"id": receipts.new_id(), "title": redact(title.strip()[:100] or "New chat"),
                "project": project, "updated": time.time(), "messages": []}
        if parent:
            chat["parent"] = parent
        if by_agent and project:
            from jcc import phone_rooms
            if phone_rooms.project_keeps(self.cfg, project):
                chat["kept_from"] = phone_rooms.ALL
        self.save(chat)
        return chat

    def deleted_ids(self, since: float = 0):
        """The chats that are deleted; since: only those whose mark was made or changed after that time."""
        try:
            with os.scandir(self.cfg.state_dir / "deleted-chats") as found:
                return {p.name for p in found if CHAT_ID.fullmatch(p.name) and (not since or p.stat().st_mtime >= since)}
        except FileNotFoundError:
            return set()

    def set_deleted(self, cid, deleted):
        """Put a chat out of sight, or back. Nothing is erased by this: its owner's Delete is jcc/erase.py."""
        if not CHAT_ID.fullmatch(cid):
            raise ValueError("Invalid chat.")
        folder = self.cfg.state_dir / "deleted-chats"
        marker = folder / cid
        if deleted:
            self.get(cid)
            folder.mkdir(parents=True, exist_ok=True)
            marker.touch()
            try:                                    # (what JARVIS learned in this chat goes with it: jcc/improve.py)
                from jcc import improve
                improve.of(self.cfg).forget_chat(cid)
            except (OSError, ValueError, improve.sqlite3.Error):
                pass
        else:
            if erased(self.cfg, cid):
                raise ValueError("This chat has been deleted for good, so it cannot be brought back.")
            marker.unlink(missing_ok=True)
        return {"id": cid, "deleted": deleted}

    def _index(self) -> _List:
        return _list_of(self.cfg.state_dir / "conversation-index.json")

    def list(self) -> list[dict]:
        """Every chat that may be shown, newest first. A note is only opened when it is new or has changed."""
        index = self._index()
        with index.lock:                       # two at once (the window and a background job) would each open every note
            try:
                index.began, index.progress = time.time_ns(), {"done": 0, "of": 0}
                index.last, index.last_began = self._read_list(index), index.began
                return index.last[:]
            finally:
                index.partial = []

    def progress(self) -> dict:
        """How far the listing that is going on has come: {"done": notes, "of": notes}."""
        return dict(self._index().progress)

    def list_soon(self, within: float | None = None) -> tuple[list[dict], bool]:
        """The chats for the window, and whether that is all of them. The first time it waits no longer than 0.3 seconds:
        what is there by then is given (the newest are read first), and the rest is read on in the background. After that
        a listing takes a moment, so it is waited for; on a very busy computer the last whole list is shown again."""
        index = self._index()
        end = time.monotonic() + (within if within is not None else 0.3 if index.last is None else 5)
        while True:
            with index.starting:
                joined = index.worker is not None and index.worker.is_alive()
                if not joined:
                    index.worker = _Listing(self)
                    index.worker.start()
                worker = index.worker
            worker.join(max(0.0, end - time.monotonic()))
            if worker.is_alive():
                return self._up_to_now(index), False
            if joined:                         # it began before this question: a chat made since then may not be in it
                continue
            if worker.problem:
                raise worker.problem
            return worker.rows, True

    def _notes(self) -> dict[str, tuple[int, int]]:
        """Every chat note there is with its time and size, from the folder's listing alone (jcc/vault.py; it leaves out links to elsewhere)."""
        return {rel.rpartition("/")[2][:-3]: stamp for rel, stamp in scan(self.cfg.vault, "Conversations").items()
                if rel.count("/") == 1 and CHAT_ID.fullmatch(rel.rpartition("/")[2][:-3])}

    def _up_to_now(self, index: _List) -> list[dict]:
        """What a listing that is still going on has so far, with everything that was made, changed or deleted since it began:
        a chat that was just written must be in the list at once, however long the old ones take."""
        since, rows = (index.last_began, index.last) if index.last is not None else (index.began, index.partial)
        shown = {row["id"]: row for row in rows[:]}
        notes, deleted, folders = self._notes(), self.deleted_ids(), _Folders(self.cfg.vault)
        newest = sorted((cid for cid, stamp in notes.items() if stamp[0] >= since - 2_000_000_000), key=lambda cid: notes[cid][0], reverse=True)
        for cid in newest[:100]:               # (an import can write thousands: those come with the listing)
            try:
                found = None if cid in deleted else self._row(cid, notes[cid], {}, folders)
            except (ValueError, OSError):
                continue                       # (being written at this moment: as it was)
            if found:
                shown[cid] = found[0]
            else:
                shown.pop(cid, None)
        return sorted((row for cid, row in shown.items() if cid in notes and cid not in deleted), key=lambda c: c.get("updated") or 0, reverse=True)

    def _row(self, stem: str, stamp: tuple[int, int], cached: dict, folders: _Folders) -> tuple[dict, dict] | None:
        """One chat as it is listed, and what is kept of it. None: it may not be shown."""
        from jcc.privacy import chat_stays_here
        signature = f"{stamp[0]}:{stamp[1]}"
        kept = cached.get(stem) if (cached.get(stem) or {}).get("signature") == signature else {}
        linked, row = kept.get("linked"), kept.get("row")
        if kept.get("read_as") == READ_AS and isinstance(row, dict) and (not linked or folders.stamp(linked) == kept.get("linked_stamp")):
            return dict(row), kept
        metadata = _metadata(self.cfg.vault / "Conversations" / (stem + ".md"), signature, self.cfg.vault, folders)
        if metadata is None:
            return None
        local = metadata.get("has_local_work")
        if local is None:
            local = kept["has_local_work"] if "has_local_work" in kept else any(m.get("receipt") for m in self.get(stem).get("messages", []))
        row = {k: metadata.get(k) for k in LISTED}
        row["workspace"] = not metadata.get("archived") and (metadata.get("pinned") or not metadata.get("source") or bool(metadata.get("project")) or bool(local))
        row["stays_here"] = chat_stays_here(metadata, self.cfg.vault)          # (kept out of the cloud: not for a phone either)
        kept = {"signature": signature, "has_local_work": bool(local)}
        if not metadata.get("linked_on"):
            linked = str(metadata.get("imported_note") or "")
            kept.update(read_as=READ_AS, row=row, **({"linked": linked, "linked_stamp": folders.stamp(linked)} if linked else {}))
        return dict(row), kept

    def _read_list(self, index: _List) -> list[dict]:
        cached, current, folders = index.load(), {}, _Folders(self.cfg.vault)
        out = index.partial = []
        deleted, notes = self.deleted_ids(), self._notes()
        index.progress["of"] = len(notes)
        kept_at = time.monotonic()
        for stem in sorted(notes, key=lambda cid: notes[cid][0], reverse=True):      # the newest first
            index.progress["done"] += 1
            if stem in deleted:
                continue
            if time.monotonic() - kept_at > 10:                   # JARVIS may be closed before the end: what was read is not read again
                index.keep({**cached, **current})
                kept_at = time.monotonic()
            try:
                found = self._row(stem, notes[stem], cached, folders)
            except (ValueError, OSError):
                continue
            if found:
                out.append(found[0])
                current[stem] = found[1]
        index.keep(current)
        return sorted(out, key=lambda c: c.get("updated") or 0, reverse=True)

    def update(self, cid: str, *, project=None, title=None, message=None, archived=None, careful=None, summary=None, accounts=None, kept_from=None) -> dict:
        lock = InstanceLock(self.cfg.state_dir / f"chat-{cid}.lock")
        if not CHAT_ID.fullmatch(cid):
            raise ValueError("Invalid chat.")
        if message and not kept_from:
            from jcc import phone_rooms
            kept_from = message.get("receipt") if phone_rooms.kept_report(self.cfg, message) else None
        acquired = False
        for _ in range(100):
            if lock.acquire():
                acquired = True
                break
            time.sleep(0.05)
        if not acquired:
            raise Busy("Chat is being updated. Try again.")
        try:
            chat = self.get(cid)
            if project is not None:
                if project != "none" and project not in self.cfg.projects:
                    raise ValueError("Project not found.")
                if chat.get("project") and chat["messages"] and (None if project == "none" else project) != chat.get("project"):
                    raise ValueError("Start a new chat to switch projects after messages have been sent.")
                chat["project"] = None if project == "none" else project
            if title is not None:
                chat["title"] = redact(str(title).strip()[:100] or "New chat")
            if isinstance(careful, dict):
                chat["careful"], chat["own_data"] = careful.get("exposed") is True, careful.get("private") is True
            if kept_from and not chat.get("kept_from"):
                # The first answer made with a note that stays on this computer: from there on this chat is not for a phone.
                chat["kept_from"] = str(kept_from)
            if isinstance(summary, dict):
                # A compacted conversation: what was said up to message number `upto`, in a few lines. The messages stay.
                chat["summary"], chat["summary_upto"] = redact(str(summary.get("text", "")))[:6000], int(summary.get("upto") or 0)
            if archived is not None:
                if not isinstance(archived, bool):
                    raise ValueError("Archive must be true or false.")
                chat["archived"] = archived
                chat["pinned"] = not archived
            if isinstance(accounts, dict):
                chat["accounts"] = profiles.written(accounts)
            if message and message.get("role") == "user" and profiles.with_several():
                chat["accounts"] = profiles.written(profiles.of_chat(chat))      # (it keeps the AI accounts it began with: jcc/profiles.py)
            if message:
                message = dict(message)
                message.setdefault("at", time.time())
                message["content"] = redact(message["content"])
                existing = next((m for m in chat["messages"] if message.get("receipt") and
                                 m.get("receipt") == message["receipt"] and m["role"] == message["role"]), None)
                if existing:
                    if not (existing.get("status") in ("done", "failed", "needs_approval", "paused", "cancelled") and
                            message.get("status") in ("running", "queued") and not message.get("resume_requested")):
                        existing.update(message)
                else:
                    chat["messages"].append(message)
                if chat["title"] == "New chat" and message["role"] == "user":
                    chat["title"] = message["content"][:70]
            chat["updated"] = time.time()
            self.save(chat)
        finally:
            lock.discard()
        if message and chat.get("parent") and message.get("receipt") and message.get("role") == "assistant":
            # A piece of work in a chat of its own: its Master chat hears how it is going (its line and its checklist).
            content = str(message.get("content") or "").split("\n\n", 1)[0][:400]
            try:
                self.update(chat["parent"], message={"role": "assistant", "receipt": message["receipt"], "job": True, "child": cid,
                                                     **{k: message[k] for k in ("status", "agent", "model") if message.get(k)},
                                                     **({"stopped": bool(message["stopped"])} if "stopped" in message else {}),
                                                     "content": content or "Working."}, kept_from=message["receipt"] if chat.get("kept_from") else None)
            except (OSError, ValueError):
                pass
        elif kept_from and chat.get("parent"):
            try:
                self.update(chat["parent"], kept_from=kept_from)
            except (OSError, ValueError):
                pass
        return chat

    def forget(self, cid: str, receipt: str, keep_chat: bool = False) -> bool:
        """Take one exchange out of a chat again (something overheard that was not meant for JARVIS).
        A chat that was only just created for it, and is empty without it, is removed altogether (unless keep_chat). Returns whether the chat is gone."""
        lock = InstanceLock(self.cfg.state_dir / f"chat-{cid}.lock")
        if not CHAT_ID.fullmatch(cid) or not receipt:
            raise ValueError("Invalid chat.")
        for _ in range(100):
            if lock.acquire():
                break
            time.sleep(0.05)
        else:
            raise ValueError("Chat is being updated. Try again.")
        try:
            chat = self.get(cid)
            kept = [m for m in chat["messages"] if m.get("receipt") != receipt]
            if len(kept) == len(chat["messages"]):
                return False
            if not kept and not chat.get("source") and not keep_chat:
                self.vault.path(f"Conversations/{cid}.md").unlink(missing_ok=True)
                return True
            for m in kept:                     # (nor does a reply to it keep its words)
                if isinstance(m.get("reply_to"), dict) and m["reply_to"].get("receipt") == receipt:
                    m.pop("reply_to")
            chat["messages"] = kept
            if chat.get("title") and not any(m["role"] == "user" and m["content"][:70] == chat["title"] for m in kept):
                first = next((m["content"][:70] for m in kept if m["role"] == "user"), "")
                chat["title"] = first or "New chat"
            self.save(chat)
            return False
        finally:
            lock.discard()

    def context(self, cid: str, until: str | None = None, most: int = RECORD, held=()) -> str:
        """What was said in a chat, for an AI that was not there: word for word as far back as `most` characters go, and
        before that a line for each message. until: only what came before the message with this receipt."""
        chat = self.get(cid)
        messages = with_held(chat["messages"], held)
        if until:
            end = next((i for i, m in enumerate(messages) if m.get("receipt") == until and m["role"] == "user"), len(messages))
            messages = messages[:end]
        summary, upto = chat.get("summary") if isinstance(chat.get("summary"), str) else "", 0
        if summary:                                # a compacted conversation: the summary stands for everything up to it
            try:
                upto = int(chat.get("summary_upto") or 0)
            except (TypeError, ValueError):
                upto = 0
            if upto > len(messages):
                summary, upto = "", 0
        rows = [m for m in messages[upto:] if m.get("status") not in UNFINISHED and not m.get("compact") and str(m.get("content") or "").strip()]
        head = "Summary of the conversation so far:\n" + clip(summary, max(1500, most // 3)) if summary else ""
        room = most - len(head)
        full = [said(m, 6000 if len(rows) - i <= 2 else 2500) for i, m in enumerate(rows)]
        if sum(len(line) + 2 for line in full) > room:
            # Too long to hand over whole: the latest word for word, and a line for each of those before.
            left, first = room * 3 // 4, len(full)
            while first and (len(full[first - 1]) + 2 <= left or first == len(full)):
                first -= 1
                full[first] = clip(full[first], left)
                left -= len(full[first]) + 2
            older = outline(rows[:first], room // 4)
            full = ([SHORTENED + "\n" + older] if older else []) + ["Word for word from here:"] + full[first:]
        recent = "\n\n".join(full)
        return "\n\n".join(part for part in (head, ("Since then:\n" if head else "") + recent if recent else "") if part)

    def for_work(self, cid: str, supplied: str = "") -> str:
        """What a coding job is told of the chat it was asked in, with what was attached. The chat comes first: a job takes
        18,000 characters of all this, and a long file used to push the whole conversation out of it."""
        talk = self.context(cid, most=6_000 if supplied.strip() else 16_000)
        return ("<chat-history>\n" + talk + "\n</chat-history>\n\n" + supplied).strip()

    def find(self, cid: str, query: str = "", most: int = 6000) -> str:
        """The messages of a chat that hold these words (its first ones when no words are given), in the order they were said."""
        rows = [m for m in self.get(cid)["messages"] if m.get("status") not in UNFINISHED and not m.get("compact") and str(m.get("content") or "").strip()]
        words = {w for w in re.findall(r"\w{2,}", str(query or "").lower()) if w not in COMMON}
        picked = list(range(min(8, len(rows))))
        if words:
            texts = [str(m["content"]).lower() for m in rows]
            weight = {w: 1.0 / (1 + sum(w in text for text in texts)) for w in words}
            scores = [(sum(weight[w] for w in words if w in text), i) for i, text in enumerate(texts)]
            picked = sorted(i for score, i in sorted(scores, reverse=True)[:6] if score > 0)
            picked = sorted({j for i in picked for j in (i, i + 1 if rows[i]["role"] == "user" else i - 1) if 0 <= j < len(rows)})   # (a question with its answer)
        out, room = [], most
        for i in picked:
            line = f"[{i + 1} of {len(rows)}] " + said(rows[i], 1500)
            if len(line) > room:
                break
            out.append(line)
            room -= len(line) + 2
        return "\n\n".join(out)
