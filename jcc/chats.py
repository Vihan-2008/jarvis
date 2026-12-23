"""Project-linked chats. Obsidian Markdown is the source of truth."""
from __future__ import annotations

import os
import re
import json
import threading
import time
from pathlib import Path

from jcc import receipts
from jcc.config import Config
from jcc.lock import InstanceLock
from jcc.redact import redact
from jcc.vault import Vault, parse_frontmatter, render_note, scan

CHAT_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4,12}$")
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
LISTED = ("id", "title", "project", "updated", "source", "source_id", "archived", "parent")
READ_AS = 1                      # how the header of a chat is read. One more when that or the privacy rules change: all are then read again
SAVE_EVERY = 20                  # seconds between two savings of the list, while chats are only added or changed
_LISTS: dict[str, "_List"] = {}  # the list of each index file, for the whole program
_LISTS_LOCK = threading.Lock()


class _List:
    def __init__(self, path: Path):
        self.path, self.lock, self.starting = path, threading.Lock(), threading.Lock()
        self.stamp, self.rows, self.saved, self.saved_at = None, {}, {}, 0.0
        self.partial: list[dict] = []          # what a listing that is still going on has so far
        self.last: list[dict] | None = None    # the last whole list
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
        chat['has_local_work']=any(m.get('receipt') for m in chat['messages'])
        body = [f"# {chat['title']}", "", f"Project: {chat.get('project') or 'General'}", ""]
        if chat.get("project"):
            body += [f"Memory: [[Projects/{chat['project']}/Memory]]", ""]
        for m in chat["messages"]:
            body += [f"## {m['role'].title()}", "", m["content"], ""]
            if m.get("receipt"):
                body += [f"[[{receipts.receipt_rel(m['receipt']).removesuffix('.md')}|Job details]] · {m.get('status', '')}", ""]
        self.vault.write(f"Conversations/{chat['id']}.md", render_note(chat, "\n".join(body)))

    def create(self, title: str = "New chat", project: str | None = None, parent: str | None = None) -> dict:
        """A new chat. parent: the Master chat it belongs to (a piece of work the agents do for a request made there)."""
        if project and project not in self.cfg.projects:
            raise ValueError("Project not found.")
        if parent is not None and not CHAT_ID.fullmatch(str(parent)):
            raise ValueError("Invalid chat.")
        chat = {"id": receipts.new_id(), "title": redact(title.strip()[:100] or "New chat"),
                "project": project, "updated": time.time(), "messages": []}
        if parent:
            chat["parent"] = parent
        self.save(chat)
        return chat

    def deleted_ids(self):
        folder = self.cfg.state_dir / "deleted-chats"
        return {p.name for p in folder.glob("*") if CHAT_ID.fullmatch(p.name)}

    def set_deleted(self, cid, deleted):
        if not CHAT_ID.fullmatch(cid):
            raise ValueError("Invalid chat.")
        folder = self.cfg.state_dir / "deleted-chats"
        marker = folder / cid
        if deleted:
            self.get(cid)
            folder.mkdir(parents=True, exist_ok=True)
            marker.touch()
        else:
            marker.unlink(missing_ok=True)
        return {"id": cid, "deleted": deleted}

    def _index(self) -> _List:
        return _list_of(self.cfg.state_dir / "conversation-index.json")

    def list(self) -> list[dict]:
        """Every chat that may be shown, newest first. A note is only opened when it is new or has changed."""
        index = self._index()
        with index.lock:                       # two at once (the window and a background job) would each open every note
            try:
                index.last = self._read_list(index)
                return index.last[:]
            finally:
                index.partial = []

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
                if index.last is not None:
                    return index.last[:], False
                return sorted(index.partial[:], key=lambda c: c.get("updated") or 0, reverse=True), False
            if joined:                         # it began before this question: a chat made since then may not be in it
                continue
            if worker.problem:
                raise worker.problem
            return worker.rows, True

    def _read_list(self, index: _List) -> list[dict]:
        cached, current, folders = index.load(), {}, _Folders(self.cfg.vault)
        out = index.partial = []
        deleted = self.deleted_ids()
        # From the folder's listing alone (jcc/vault.py; it leaves out links to elsewhere). The newest are read first.
        notes = {rel.rpartition("/")[2][:-3]: stamp for rel, stamp in scan(self.cfg.vault, "Conversations").items()
                 if rel.count("/") == 1 and CHAT_ID.fullmatch(rel.rpartition("/")[2][:-3])}
        kept_at = time.monotonic()
        for stem, (changed, size) in sorted(notes.items(), key=lambda n: n[1][0], reverse=True):
            if stem in deleted:
                continue
            path = self.cfg.vault / "Conversations" / (stem + ".md")
            try:
                signature = f"{changed}:{size}"
                kept = cached.get(stem) if (cached.get(stem) or {}).get("signature") == signature else {}
                linked, row = kept.get("linked"), kept.get("row")
                if not (kept.get("read_as") == READ_AS and isinstance(row, dict)
                        and (not linked or folders.stamp(linked) == kept.get("linked_stamp"))):
                    if time.monotonic() - kept_at > 10:       # JARVIS may be closed before the end: what was read is not read again
                        index.keep({**cached, **current})
                        kept_at = time.monotonic()
                    metadata = _metadata(path, signature, self.cfg.vault, folders)
                    if metadata is None:
                        continue
                    local = metadata.get("has_local_work")
                    if local is None:
                        local = kept["has_local_work"] if "has_local_work" in kept else any(m.get("receipt") for m in self.get(stem).get("messages", []))
                    row = {k: metadata.get(k) for k in LISTED}
                    row["workspace"] = not metadata.get("archived") and (metadata.get("pinned") or not metadata.get("source") or bool(metadata.get("project")) or bool(local))
                    kept = {"signature": signature, "has_local_work": bool(local)}
                    if not metadata.get("linked_on"):
                        linked = str(metadata.get("imported_note") or "")
                        kept.update(read_as=READ_AS, row=row, **({"linked": linked, "linked_stamp": folders.stamp(linked)} if linked else {}))
                out.append(dict(row))
                current[stem] = kept
            except (ValueError, OSError):
                continue
        index.keep(current)
        return sorted(out, key=lambda c: c.get("updated") or 0, reverse=True)

    def update(self, cid: str, *, project=None, title=None, message=None, archived=None, careful=None, summary=None) -> dict:
        lock = InstanceLock(self.cfg.state_dir / f"chat-{cid}.lock")
        if not CHAT_ID.fullmatch(cid):
            raise ValueError("Invalid chat.")
        acquired = False
        for _ in range(100):
            if lock.acquire():
                acquired = True
                break
            time.sleep(0.05)
        if not acquired:
            raise ValueError("Chat is being updated. Try again.")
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
            if isinstance(summary, dict):
                # A compacted conversation: what was said up to message number `upto`, in a few lines. The messages stay.
                chat["summary"], chat["summary_upto"] = redact(str(summary.get("text", "")))[:6000], int(summary.get("upto") or 0)
            if archived is not None:
                if not isinstance(archived, bool):
                    raise ValueError("Archive must be true or false.")
                chat["archived"] = archived
                chat["pinned"] = not archived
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
                                                     "content": content or "Working."})
            except (OSError, ValueError):
                pass
        return chat

    def forget(self, cid: str, receipt: str) -> bool:
        """Take one exchange out of a chat again (something overheard that was not meant for JARVIS).
        A chat that was only just created for it, and is empty without it, is removed altogether. Returns whether the chat is gone."""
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
            if not kept and not chat.get("source"):
                self.vault.path(f"Conversations/{cid}.md").unlink(missing_ok=True)
                return True
            chat["messages"] = kept
            if chat.get("title") and not any(m["role"] == "user" and m["content"][:70] == chat["title"] for m in kept):
                first = next((m["content"][:70] for m in kept if m["role"] == "user"), "")
                chat["title"] = first or "New chat"
            self.save(chat)
            return False
        finally:
            lock.discard()

    def context(self, cid: str, until: str | None = None) -> str:
        chat = self.get(cid)
        messages = chat["messages"]
        if until:
            end = next((i for i, m in enumerate(messages) if m.get("receipt") == until and m["role"] == "user"), len(messages))
            messages = messages[:end]
        summary = chat.get("summary") if isinstance(chat.get("summary"), str) else ""
        if summary and not until:
            # A compacted conversation: the summary stands for everything up to it; only what came after is quoted.
            try:
                upto = int(chat.get("summary_upto") or 0)
            except (TypeError, ValueError):
                upto = 0
            later = [m for m in messages[upto:] if m.get("status") not in ("running", "queued") and not m.get("compact")][-4:]
            recent = "\n\n".join(f"{m['role']}: {m['content'][:900]}" for m in later)[-2400:]
            return "Summary of the conversation so far:\n" + summary[:3000] + ("\n\nSince then:\n" + recent if recent else "")
        messages = [m for m in messages if m.get("status") not in ("running", "queued")][-4:]
        return "\n\n".join(f"{m['role']}: {m['content'][:900]}" for m in messages)[-2400:]
