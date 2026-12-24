"""Deleting a chat for good: its note and everything else JARVIS keeps on this computer because of it.

`delete` puts a chat under Deleted chats, where it can be brought back for a day. When the day is over (`sweep`, once a
minute and when JARVIS starts), or at once when its owner says so (`now`), it is erased. What stays behind are the bare
numbers of the chat and of its requests, so that no import, unfinished answer or second copy of the program writes it again.

Chats that were deleted before this existed, or that went with a project, carry an empty mark. They are never erased by
themselves: Deleted chats offers it with one button.

An erasure first reads from the chat what belongs to it and writes that down in the mark, as numbers only and never as
words. Each step may run twice, and the chat's note goes last. If a file is in use, or the computer is switched off half
way, the next sweep goes on from there.

What cannot be reached from here is said to the owner in the window and in docs/GUIDE.md: what the AI company keeps, copies
made by OneDrive, Obsidian, a Git backup or an export, chats held on the phone itself, and changes made in projects."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from jcc import memory, receipts
from jcc.chats import CHAT_ID, Chats, mark_of, write_mark
from jcc.lock import InstanceLock
from jcc.reminders import Reminders
from jcc.vault import Vault, atomic_write, parse_frontmatter, read_json, render_note

UNDO = 24 * 3600                          # seconds in which a deleted chat can be brought back
JOB_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{4,12}")
PICTURE = re.compile(r"jarvis-image:([0-9a-f]{16})")
ATTACHED = re.compile(r"[0-9a-f]{64}(?:\.(?:png|jpg))?")
GOING = ("queued", "running")             # a job that is being worked on, or is about to be
OPEN = ("paused", "needs_approval")       # ...or that holds changes to a project nobody has decided about
GONE = "This was deleted with its chat."
_busy = threading.Lock()                  # one erasure at a time in this program (and `erase.lock` between programs)


class Busy(ValueError):
    """The chat cannot go yet, and why."""


# ---------------------------------------------------------------------------------------------- what is deleted

def _hidden(chat: dict) -> bool:
    """A copy of JARVIS's own talk with its AI that was put out of sight by itself. Its owner never deleted it."""
    from jcc.local_history import OWN_MARKS
    return chat.get("source") == "Claude Code local" and str(chat.get("title") or "").lstrip().startswith(OWN_MARKS)


def _pieces(cfg) -> dict[str, list[str]]:
    """The chats of the pieces of work done for a chat, which no list shows by themselves: {chat: [theirs]}."""
    chats, found = Chats(cfg), {}
    for one, above in [*((row["id"], row.get("parent")) for row in chats.list()), *((one, (mark_of(cfg, one) or {}).get("with")) for one in chats.deleted_ids())]:
        if above and one not in found.setdefault(str(above), []):
            found[str(above)].append(str(one))
    return found


def _chat(cfg, cid: str) -> dict:
    """A chat as its note has it, also one marked private since: this is only to find what has to go. {}: there is no note.
    A note that cannot be read just now is an error, and never taken for an empty one."""
    text = Vault(cfg.vault).read(f"Conversations/{cid}.md")
    return parse_frontmatter(text)[0] if text is not None else {}


def _messages(cfg, cids) -> list[dict]:
    return [m for cid in cids for m in _chat(cfg, cid).get("messages") or [] if isinstance(m, dict)]


def _job(cfg, rid: str) -> dict | None:
    if not JOB_ID.fullmatch(rid):
        return None
    text = Vault(cfg.vault).read(f"Jobs/{rid}.md")
    return parse_frontmatter(text)[0] if text is not None else None


def _in_the_way(cfg, cids) -> str:
    """Why these chats cannot be deleted at this moment ("" when they can)."""
    for rid in {str(m.get("receipt") or "") for m in _messages(cfg, cids)}:
        fm = _job(cfg, rid)
        if not fm or fm.get("chat_id") and fm["chat_id"] not in cids:
            continue
        if fm.get("status") in GOING:
            return "The coding agents are still working in this chat. Stop them first, then delete it."
        if fm.get("status") in OPEN and fm.get("project_key") and (cfg.jobs_root / rid / "repo").is_dir():
            return "Work done in this chat has changes you have not kept or thrown away yet. Decide that first, then delete it."
    return ""


def made_in(cfg, cid: str) -> dict:
    """How many reminders, timers and quick notes were made in a chat. They stay when it is deleted, unless its owner says otherwise."""
    cids = [cid, *_pieces(cfg).get(cid, [])]
    kinds = [row.get("kind") for row in Reminders(cfg).of_chats(cids) if not row.get("held")]
    return {"reminders": sum(kind != "timer" for kind in kinds), "timers": kinds.count("timer"), "notes": len(memory.notes_of(cfg, cids))}


def delete(cfg, cid: str, assistant=None, now: float | None = None, also: bool = False) -> dict:
    """Its owner deletes a chat. Until `until` it can be brought back. also: with the reminders, timers and quick notes made in
    it. Those reminders are silent from now on; the notes go when the chat goes for good."""
    chats = Chats(cfg)
    chats.get(cid)
    cids = [cid, *_pieces(cfg).get(cid, [])]
    why = _in_the_way(cfg, cids)
    if why:
        raise Busy(why)
    if assistant is not None:
        assistant.leave_chats(cids)
    until = (time.time() if now is None else now) + UNDO
    for one in cids:
        chats.set_deleted(one, True)
        write_mark(cfg, one, {"state": "undo", "until": until, "vault": str(cfg.vault), **({"with": cid} if one != cid else {}), **({"also": True} if also else {})})
    if also:
        Reminders(cfg).hold(cids, True)
    return {"id": cid, "deleted": True, "until": until}


def restore(cfg, cid: str) -> dict:
    """Bring a deleted chat back, with the chats of its pieces of work."""
    chats = Chats(cfg)
    if (mark_of(cfg, cid) or {}).get("state") in ("erasing", "erased"):
        raise ValueError("This chat has been deleted for good, so it cannot be brought back.")
    with _busy:
        back = [one for one in chats.deleted_ids() if one == cid or (mark_of(cfg, one) or {}).get("with") == cid]
        for one in back:
            chats.set_deleted(one, False)
        Reminders(cfg).hold(back, False)
    return {"id": cid, "deleted": False}


def requests_gone(cfg) -> set[str]:
    """The numbers of the requests of all erased chats, for an import that may meet their notes again."""
    return {str(rid) for cid in Chats(cfg).deleted_ids() for rid in (mark_of(cfg, cid) or {}).get("requests") or []}


def listing(cfg) -> dict:
    """What Deleted chats shows. `until`: when a chat goes for good; 0 for one that stays until its owner says so."""
    chats, rows, finishing = Chats(cfg), [], 0
    for cid in sorted(chats.deleted_ids(), reverse=True):
        mark = mark_of(cfg, cid) or {}
        if mark.get("state") == "erasing":
            finishing += not mark.get("with")
            continue
        if mark.get("state") == "erased" or mark.get("with"):
            continue
        try:
            chat = _chat(cfg, cid)
        except (ValueError, OSError):
            continue
        if chat and not _hidden(chat):
            private = chat.get("private") or not str(chat.get("title") or "").strip()
            rows.append({"id": cid, "title": "A private chat" if private else str(chat["title"]), "until": mark.get("until") or 0})
    rows.sort(key=lambda row: row["until"] or float("inf"))              # (what goes first stands first)
    return {"chats": rows, "earlier": sum(not row["until"] for row in rows), "finishing": finishing}


# ---------------------------------------------------------------------------------------------- erasing

def now(cfg, cids, assistant=None) -> dict:
    """Erase deleted chats at once. `cids` may be "earlier": all those that have no day set.
    {"erased": how many are gone, "waiting": how many could not be finished yet, "why": what is in the way}."""
    if cids == "earlier":
        cids = [row["id"] for row in listing(cfg)["chats"] if not row["until"]]
    elif not isinstance(cids, list) or not cids or not all(isinstance(c, str) and CHAT_ID.fullmatch(c) for c in cids):
        raise ValueError("Choose the chats to delete.")
    marked = Chats(cfg).deleted_ids()
    if any(cid not in marked for cid in cids):
        raise ValueError("Only a chat under Deleted chats can be deleted for good.")
    return _erase_all(cfg, cids, assistant)


def sweep(cfg, assistant=None, clock=time.time) -> dict:
    """Erase what its owner deleted more than a day ago, and finish what was begun."""
    due = []
    for cid in Chats(cfg).deleted_ids():
        mark = mark_of(cfg, cid) or {}
        if mark.get("with") or mark.get("vault", str(cfg.vault)) != str(cfg.vault):
            continue                       # (it goes with its Master chat; or it is in the other vault, and waits for that one)
        if mark.get("state") == "erasing" or mark.get("state") == "undo" and clock() >= float(mark.get("until") or 0):
            due.append(cid)
    done = _erase_all(cfg, due, assistant) if due else {"erased": 0, "waiting": 0, "why": ""}
    _tell_hindsight(cfg)
    return done


def _erase_all(cfg, cids: list[str], assistant) -> dict:
    erased, waiting, why = 0, 0, ""
    with _busy:
        between = InstanceLock(cfg.state_dir / "erase.lock")
        if not between.acquire():
            raise Busy("JARVIS is already deleting. Try again in a moment.")
        try:
            groups, used, pieces = {}, None, _pieces(cfg)
            for cid in cids:
                mark = mark_of(cfg, cid) or {}
                if mark.get("state") == "erased":
                    continue
                group = mark["work"]["chats"] if mark.get("state") == "erasing" else [cid, *pieces.get(cid, [])]
                if assistant is not None and not assistant.leave_chats(group):
                    waiting, why = waiting + 1, "JARVIS is still answering in this chat."     # (what it writes now would be left behind)
                    continue
                if mark.get("state") != "erasing":
                    try:
                        stopped, work = _in_the_way(cfg, group), _belongings(cfg, group)
                    except (OSError, ValueError):
                        stopped = "Its note is in use by another program or cannot be read."
                    if stopped:
                        waiting, why = waiting + 1, stopped
                        continue
                    work["also"] = bool(mark.get("also"))
                    mark = {"state": "erasing", "vault": str(cfg.vault), "work": work}
                    for one in group[1:]:
                        write_mark(cfg, one, {"state": "erasing", "with": cid, "vault": str(cfg.vault)})
                    write_mark(cfg, cid, mark)
                groups[cid] = mark["work"]
            if any(work["pictures"] or work["files"] for work in groups.values()):
                used = _in_use(cfg, {one for work in groups.values() for one in work["chats"]}, {rid for work in groups.values() for rid in work["jobs"]})
            for cid, work in groups.items():
                problems = _erase(cfg, work, used or set())
                if problems:
                    waiting, why = waiting + 1, why or "A file is in use by another program."
                    continue
                for one in [*work["chats"][1:], *work["copies"], cid]:
                    write_mark(cfg, one, {"state": "erased", **({"requests": work["receipts"]} if one == cid and work["receipts"] else {})})
                erased += 1
            if erased:
                Chats(cfg).list()                    # (its row, with the title, leaves the kept list of chats)
                _clean_index(cfg)
        finally:
            between.discard()
    return {"erased": erased, "waiting": waiting, "why": why}


def _belongings(cfg, cids: list[str]) -> dict:
    """What there is of these chats besides their notes, as numbers and never as words."""
    work = {"chats": cids, "receipts": [], "jobs": [], "pictures": [], "files": [], "reviews": [], "said": [], "asked": [], "times": [], "imported": [], "copies": []}
    for cid in cids:
        chat = _chat(cfg, cid)
        if chat.get("source") and chat.get("source_id"):
            work["imported"].append(hashlib.sha256((str(chat["source"]) + str(chat["source_id"])).encode()).hexdigest()[:24])
        asked = {}
        for m in chat.get("messages") or []:
            at, rid, text = float(m.get("at") or 0), str(m.get("receipt") or ""), str(m.get("content") or "")
            if JOB_ID.fullmatch(rid):
                work["receipts"].append(rid)
            if m.get("role") == "user":
                asked[rid] = at
                work["asked"].append(at)
            elif at and asked.get(rid):
                work["times"].append([asked[rid], at])
            if at:
                work["said"].append([at, _print(text)])
            work["pictures"] += PICTURE.findall(text)
            work["files"] += [str(one) for one in [*(m.get("image_ids") or []), *(m.get("doc_ids") or [])] if ATTACHED.fullmatch(str(one))]
            if re.fullmatch(r"r[\w-]{8,60}", str(m.get("review") or "")):
                work["reviews"].append(m["review"])
    for rid in dict.fromkeys(work["receipts"]):
        fm = _job(cfg, rid)
        if fm is not None and (not fm.get("chat_id") or fm["chat_id"] in cids):
            work["jobs"].append(rid)
            work["files"] += [str(one) for one in [*(fm.get("image_ids") or []), *(fm.get("doc_ids") or [])] if ATTACHED.fullmatch(str(one))]
    for key in ("receipts", "pictures", "files", "reviews"):
        work[key] = list(dict.fromkeys(work[key]))
    return work


def _print(text: str) -> str:
    """The start of a text as a number: enough to know it again in a log, and nothing to read."""
    return hashlib.sha256(" ".join(str(text).split())[:280].lower().encode()).hexdigest()[:24]


def _in_use(cfg, leaving: set, jobs: set) -> set:
    """The pictures and files that other chats and jobs show or used."""
    found = set()
    for folder, going in (("Conversations", leaving), ("Jobs", jobs)):
        for path in (cfg.vault / folder).glob("*.md") if (cfg.vault / folder).is_dir() else []:
            if path.stem not in going:
                text = path.read_text("utf-8", errors="replace")
                found.update(PICTURE.findall(text))
                found.update(ATTACHED.findall(text))
    return found


def _link(path: Path) -> bool:
    """A link of any kind, also what Windows calls a junction."""
    return path.is_symlink() or os.path.isjunction(path) if hasattr(os.path, "isjunction") else path.is_symlink()


def _inside(path: Path, root: Path) -> bool:
    """Whether this very file or folder lies in `root`, with no link on the way that leads elsewhere."""
    try:
        return not _link(path) and path.resolve().is_relative_to(root.resolve()) and path.resolve() != root.resolve()
    except (OSError, ValueError):
        return False


class _Bin:
    """Takes files away, only from the folders that are JARVIS's own, and remembers what would not go."""

    def __init__(self):
        self.problems: list[str] = []

    def take(self, path: Path, root: Path) -> None:
        if not path.exists() and not path.is_symlink():
            return
        if not _inside(path, root):
            return                                   # (a link, or not ours: never followed and never touched)
        for attempt in range(4):
            try:
                if path.is_dir():
                    if attempt:                      # (Git marks its files read-only, and Windows then keeps them)
                        for folder, under, files in os.walk(path):
                            under[:] = [name for name in under if not _link(Path(folder) / name)]
                            for name in [*under, *files]:
                                if not _link(Path(folder) / name):
                                    os.chmod(Path(folder) / name, 0o700)
                    shutil.rmtree(path)
                else:
                    path.unlink(missing_ok=True)
                return
            except OSError as problem:
                if attempt == 3:
                    self.problems.append(type(problem).__name__)
                time.sleep(0.05 * (attempt + 1))

    def do(self, step, *args) -> None:
        try:
            step(*args)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as problem:
            self.problems.append(getattr(step, "__name__", "step") + ": " + type(problem).__name__)


def _erase(cfg, work: dict, used: set) -> list[str]:
    """Every step for one chat (and the chats of its work). Returns what did not work; the chats' notes stay until nothing is left to do."""
    vault, state, jobs_root, bin_ = cfg.vault, cfg.state_dir, cfg.jobs_root, _Bin()
    cids, rids, jobs = set(work["chats"]), work["receipts"], work["jobs"]
    for cid in cids:
        bin_.do(_learned, cfg, cid)
        bin_.take(jobs_root / "chat-sessions" / cid, jobs_root)
        bin_.take(state / "sessions" / f"chat-{cid}.json", state)
    bin_.do(_transcripts, cfg, work, bin_)
    bin_.do(_facts, cfg, cids, set(jobs), bool(work.get("also")))
    bin_.do(_reminders, cfg, cids, bool(work.get("also")))
    bin_.do(_forget_hindsight, cfg, cids)
    for rid in jobs:
        bin_.do(_forget_job, cfg, rid, bin_)
    for rid in rids:
        if rid not in jobs and (vault / "Jobs" / (rid + ".md")).exists():
            continue                                           # (a job that belongs to another chat)
        bin_.take(vault / receipts.receipt_rel(rid), vault)
        if rid not in jobs:
            bin_.take(jobs_root / rid, jobs_root)              # (how an answer came about, line by line: live.jsonl)
    bin_.do(_rows, vault / "System/routing-log.jsonl", lambda row: row.get("id") not in set(rids))
    for ident in work["pictures"]:
        for end in (".jpg", ".png"):
            if ident not in used:
                bin_.take(state / "pictures" / (ident + end), state)
    for ident in work["files"]:
        if ident not in used:
            bin_.take(state / ("image-inputs" if "." in ident else "doc-inputs") / ident, state)
    for ident in work["reviews"]:
        bin_.take(state / "reviews" / (ident + ".json"), state)
        bin_.take(state / "reviews" / ident, state)
    bin_.do(_phone_files, cfg, cids, bin_)
    bin_.do(_undo_records, cfg, cids)
    bin_.do(_made, cfg, cids)
    bin_.do(_organized, cfg, cids)
    bin_.do(_rated, cfg, set(rids))
    bin_.do(_logs, state, work)
    for key in work["imported"]:
        bin_.do(_imported, cfg, key, bin_)
    if not bin_.problems:
        for cid in work["chats"][1:] + [one for one in work["copies"]] + work["chats"][:1]:
            bin_.take(vault / "Conversations" / (cid + ".md"), vault)
    return bin_.problems


def _learned(cfg, cid):
    from jcc import improve
    improve.of(cfg).forget_chat(cid)


def _rows(path: Path, keep) -> None:
    """Rewrite a file of one JSON row a line without those that `keep` turns down. A line that is no JSON stays.
    `keep` may also give back a row to write in place of the one it was shown."""
    if not path.is_file():
        return
    lines, kept = path.read_text("utf-8", errors="replace").splitlines(keepends=True), []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        said = keep(row) if isinstance(row, dict) else True
        if said:
            kept.append(json.dumps(said, ensure_ascii=False) + "\n" if isinstance(said, dict) else line)
    if kept != lines:
        atomic_write(path, "".join(kept))


def _logs(state: Path, work: dict) -> None:
    """The logs that hold words. Their rows do not name the chat: they are known by when it was, and by the words themselves."""
    said = work["said"]

    def near(at) -> set:
        return {mark for then, mark in said if isinstance(at, (int, float)) and abs(at - then) < 180}

    def heard(row):
        about = row.get("context") if isinstance(row.get("context"), dict) else {}
        at = row.get("at")
        # What was heard is written down a moment before it is sent, and not always in the same words ("hey JARVIS, ...").
        if isinstance(at, (int, float)) and any(start - 10 <= at <= start + 2 for start in work["asked"]) or _print(row.get("text") or "") in near(at):
            return False
        # A line that is not this chat's can still quote it: what JARVIS had just said, or what it was working on.
        marks, when = {mark for _, mark in said}, at if isinstance(at, (int, float)) else None
        ago = about.get("seconds_since_jarvis_spoke")
        spoke = when - ago if when is not None and isinstance(ago, (int, float)) else None
        quoted = []
        if about.get("jarvis_last_said") and (_print(about["jarvis_last_said"]) in marks or spoke is not None and any(abs(spoke - end) < 5 for _, end in work["times"])):
            quoted.append("jarvis_last_said")
        if about.get("task") and (_print(about["task"]) in marks or when is not None and any(start - 1 <= when <= end + 1 for start, end in work["times"])):
            quoted.append("task")
        return {**row, "context": {**about, **dict.fromkeys(quoted, "")}} if quoted else True

    def did(row):
        return not (isinstance(row.get("at"), (int, float)) and any(start - 1 <= row["at"] <= end + 1 for start, end in work["times"]))

    from jcc import decide
    with decide.FILES:
        for name in ("decisions.jsonl", "decisions-labels.jsonl"):
            _rows(state / name, heard)
    for name in ("assistant-log.jsonl", "assistant-log.old.jsonl"):
        _rows(state / name, did)


def _reminders(cfg, cids: set, also: bool) -> None:
    Reminders(cfg).chat_gone(cids, also)


def _facts(cfg, cids: set, jobs: set, also: bool) -> None:
    """What was remembered in these chats (and also: what was noted in them), and the lines about their jobs, also in the
    earlier versions that are kept of those notes."""
    lost = memory.from_chats(cfg, cids)
    memory.forget_keys(cfg, lost)
    noted = memory.notes_of(cfg, cids, there=False) if also else set()
    memory.drop_notes(cfg, noted)
    lost |= noted
    vault = Vault(cfg.vault)
    for path in (cfg.vault / "Projects").glob("*/Recent work.md") if jobs else []:
        text = path.read_text("utf-8")
        kept = "".join(line for line in text.splitlines(keepends=True) if not any(rid in line for rid in jobs))
        if kept != text:
            vault.write(path.relative_to(cfg.vault).as_posix(), kept)
    if not lost and not jobs:
        return memory.forget_note_origins(cfg, cids)
    folder = cfg.state_dir / "memory-versions"
    for path in folder.glob("*-*.json") if folder.is_dir() else []:
        version = read_json(path, {})
        lines = str(version.get("body") or "").splitlines(keepends=True)
        kept = [line for line in lines if not any(rid in line for rid in jobs) and memory.origin_key(line.strip().removeprefix("- ")) not in lost]
        if len(kept) != len(lines):
            atomic_write(path, json.dumps({**version, "body": "".join(kept)}))
    memory.forget_note_origins(cfg, cids)
    memory.forget_origins(cfg, cids)                 # (last: they are what names the facts, should this have to be done again)


def _forget_job(cfg, rid: str, bin_: _Bin) -> None:
    """A job that only talked goes whole. One that worked in a project keeps what is needed to look at the change and undo
    it (which project, which commit, the copy with changes in it); the words of the request go."""
    vault, folder = Vault(cfg.vault), cfg.jobs_root / rid
    fm = _job(cfg, rid) or {}
    key = "" if fm.get("project_key") in (None, "none") else str(fm["project_key"])
    copy = folder / "repo"
    if folder.is_dir() and _inside(folder, cfg.jobs_root):
        for path in folder.iterdir():
            if path.name not in ("repo", "job.lock", "metrics.json") or not key:
                bin_.take(path, cfg.jobs_root)
        if not key or not copy.exists():
            bin_.take(folder, cfg.jobs_root)
    bin_.take(cfg.state_dir / "sessions" / f"job-{rid}.json", cfg.state_dir)
    for path in (cfg.vault / "Projects").glob(f"*/Jobs/{rid}.md"):
        bin_.take(path, cfg.vault)
    if key:
        kept = {k: fm[k] for k in ("id", "kind", "project", "project_key", "status", "merged", "undone_by", "branch", "agent", "model", "started", "finished", "created") if fm.get(k)}
        vault.write(f"Jobs/{rid}.md", render_note({**kept, "task": GONE}, "# Coding job\n\n" + GONE))
    else:
        bin_.take(cfg.vault / "Jobs" / (rid + ".md"), cfg.vault)


def homes(cfg) -> list[tuple[str, Path]]:
    """Where Claude Code and Codex keep their own records of the work JARVIS gave them. (Tests name a folder of their own.)
    Each account added in JARVIS has a folder of its own in JARVIS's data, with its records in it."""
    more = cfg.state_dir / "ai-accounts"
    return [*_usual_homes(), *(("Claude Code local", one / "projects") for one in more.glob("claude/*")), *(("Codex local", one / "sessions") for one in more.glob("codex/*"))]


def _usual_homes() -> list[tuple[str, Path]]:
    if os.environ.get("JCC_AGENT_HOMES"):
        root = Path(os.environ["JCC_AGENT_HOMES"])
        return [("Claude Code local", root / "claude" / "projects"), ("Codex local", root / "codex" / "sessions")]
    return [("Claude Code local", Path.home() / ".claude" / "projects"),
            ("Codex local", Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions")]


def _where(path: Path) -> str:
    """The folder a recorded session worked in, as its first lines say."""
    try:
        with path.open(encoding="utf-8", errors="replace") as lines:
            for _, line in zip(range(12), lines):
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                about = row.get("payload") if isinstance(row, dict) and isinstance(row.get("payload"), dict) else row
                if isinstance(about, dict) and isinstance(about.get("cwd"), str):
                    return about["cwd"]
    except OSError:
        pass
    return ""


def _transcripts(cfg, work: dict, bin_: _Bin) -> None:
    """The records the coding agents kept of this chat, and the copies JARVIS made of those. Only sessions that ran in this
    chat's own folders under JARVIS's jobs folder: every other session belongs to its owner and is left alone."""
    mine = [cfg.jobs_root / "chat-sessions" / cid for cid in work["chats"]] + [cfg.jobs_root / rid for rid in work["jobs"]]
    places = [os.path.normcase(os.path.abspath(p)) for p in mine]
    if not places:
        return

    def ours(path: Path) -> bool:
        cwd = _where(path)
        at = os.path.normcase(os.path.abspath(cwd)) if cwd else ""
        return bool(at) and any(at == place or at.startswith(place + os.sep) for place in places)

    found, all_homes = [], homes(cfg)
    for claude, projects in [home for home in all_homes if home[0] == "Claude Code local" and home[1].is_dir()]:
        names = tuple(re.sub(r"[^A-Za-z0-9]", "-", str(p)).lower() for p in mine)
        for folder in projects.iterdir():
            if folder.is_dir() and folder.name.lower().startswith(names):
                found += [(claude, path, projects) for path in folder.glob("*.jsonl") if ours(path)]
    for codex, days in [home for home in all_homes if home[0] == "Codex local" and home[1].is_dir()]:
        wanted = set()
        for at in {rid[:8] for rid in work["jobs"]} | {datetime.fromtimestamp(end).strftime("%Y%m%d") for _, end in work["times"]}:
            try:
                day = datetime.strptime(at, "%Y%m%d")
            except ValueError:
                continue
            wanted |= {(day + timedelta(days=n)).strftime("%Y/%m/%d") for n in (-1, 0, 1, 2)}
        for day in wanted:
            found += [(codex, path, days) for path in (days / day).glob("*.jsonl") if ours(path)]
    # The copies are written down before their originals go, so that they are still known if this has to be done again.
    for source, path, _ in found:
        copy = _copy_id(source, path.stem)
        if copy not in work["copies"]:
            work["copies"].append(copy)
            work["imported"].append(hashlib.sha256((source + path.stem).encode()).hexdigest()[:24])
    if found:
        write_mark(cfg, work["chats"][0], {"state": "erasing", "vault": str(cfg.vault), "work": work})
        for copy in work["copies"]:
            write_mark(cfg, copy, {"state": "erasing", "with": work["chats"][0], "vault": str(cfg.vault)})
    for _, path, root in found:
        bin_.take(path.with_suffix(""), root)                    # (its helpers' sessions, in a folder of the same name)
        bin_.take(path, root)
        if path.parent != root and not any(path.parent.iterdir()):
            bin_.take(path.parent, root)


def _copy_id(source: str, identity: str) -> str:
    from jcc.history import mirror_id
    return mirror_id(source, identity)


def _imported(cfg, key: str, bin_: _Bin) -> None:
    """The saved original of a chat that came from another app, its earlier versions, and its line in the list of them."""
    from jcc import history
    for folder in ("Imported", "Local"):
        for path in (cfg.vault / "Conversations" / folder).glob(f"*/{key}.md"):
            bin_.take(path, cfg.vault)
    for path in (cfg.state_dir / "import-versions").glob(key + "-*.md"):
        bin_.take(path, cfg.state_dir)
    index = cfg.vault / history.INDEX
    if index.is_file():
        text = index.read_text("utf-8")
        kept = "".join(line for line in text.splitlines(keepends=True) if key not in line)
        if kept != text:
            atomic_write(index, kept)


def _undo_records(cfg, cids: set) -> None:
    """What was kept for "undo that" in these chats (earlier text of boxes, clipboard contents): gone at once, not binned."""
    from jcc import undo
    undo.forget(cfg, cids)


def _phone_files(cfg, cids: set, bin_: _Bin) -> None:
    folder = cfg.state_dir / "phone-files"
    for path in folder.iterdir() if folder.is_dir() else []:
        note = path / ".chat"
        if note.is_file() and note.read_text("utf-8").strip() in cids:
            bin_.take(path, cfg.state_dir)


def _made(cfg, cids: set) -> None:
    from jcc import artifacts
    artifacts.forget_chats(cfg, cids)


def _organized(cfg, cids: set) -> None:
    path, lock = cfg.state_dir / "library.json", InstanceLock(cfg.state_dir / "library.lock")
    if not path.is_file():
        return
    if not lock.acquire():
        raise ValueError("library")
    try:
        kept = json.loads(path.read_text("utf-8"))
        if cids & set(kept.get("chats") or {}):
            kept["chats"] = {cid: row for cid, row in kept["chats"].items() if cid not in cids}
            atomic_write(path, json.dumps(kept))
    finally:
        lock.release()
    # The restore points of the settings have a copy of the same list: folders and tags are words of the owner's too.
    for point in (cfg.state_dir / "restore-points").glob("*.json"):
        value = read_json(point, {})
        copy = (value.get("files") or {}).get("library.json") if isinstance(value, dict) else None
        if copy and any(cid in copy.get("content", "") for cid in cids):
            kept = json.loads(copy["content"])
            kept["chats"] = {cid: row for cid, row in (kept.get("chats") or {}).items() if cid not in cids}
            copy["content"] = json.dumps(kept)
            copy["sha256"] = hashlib.sha256(copy["content"].encode()).hexdigest()
            atomic_write(point, json.dumps(value))


def _rated(cfg, rids: set) -> None:
    path = cfg.state_dir / "job-feedback.json"
    rows = read_json(path, {})
    if isinstance(rows, dict) and rids & set(rows):
        atomic_write(path, json.dumps({rid: value for rid, value in rows.items() if rid not in rids}))


# ---------------------------------------------------------------------------------------------- the owner's memory server

def _forget_hindsight(cfg, cids: set) -> None:
    from jcc import hindsight
    hindsight.forget_chats(cfg, cids)


def _tell_hindsight(cfg) -> None:
    from jcc import hindsight
    hindsight.send_forgets(cfg)


def _clean_index(cfg) -> None:
    from jcc import memory_search
    try:
        memory_search.purge(cfg)
    except (OSError, sqlite3.Error):
        pass                                 # (the note is out of every search already; the next erasure clears the space it took)
