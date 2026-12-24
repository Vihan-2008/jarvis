"""What else of this computer's JARVIS the phone app shows: the notes, a project's files, the routines, and the code jobs.

Only for a phone its owner lets use this computer (the level "computer" in jcc/phone_link.py), looked up for every request.
A phone reads here, starts and stops what is already set up, and nothing more:
- notes are read and written, except the private ones and those kept out of the cloud, which a phone is never told of, and
  except writing in what JARVIS itself goes by: the open boxes of Inbox.md are carried out, and the System notes, AGENTS and
  CLAUDE are taken as instructions, all with the owner's own rights;
- files are read only, through the same guard as the window's own Files tab, and notes kept private or out of the cloud stay here;
- a routine can be started, paused and stopped, never written: its words run with its owner's own rights;
- a job can be paused, resumed and stopped. A question it asks its owner, and a change that waits for a review, are shown and
  answered at the computer: such a question can be about anything, so no rule here could tell what a yes would allow.

Accepted: a second name for a file made outside JARVIS (a hard link) is a file of its own here, judged by that name and by its own
header. A note in a folder "Private" that is also hard linked as Notes/open.md is therefore shown. Only someone who can already
write in the vault can make one.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from jcc.redact import redact
from jcc.vault import Vault, header

TEXT_MOST = 200_000         # characters of one file or one job's changes
JOBS_MOST = 60


def _allowed(row: dict) -> None:
    from jcc.phone_link import Refused
    if row.get("level") != "computer":
        raise Refused("level", "Your computer lets this phone chat only. To see this here, open /phone in JARVIS on the computer and let this phone use it.")


def _real(root: Path, rel) -> tuple[str, Path] | None:
    """A path a phone named, as the disk itself has it, or None when nothing is there or it leaves the folder. Every rule below
    goes by this and never by what was asked for: "jobs/x.md", "b.md." and "b.md::$DATA" can all be another way to the same file."""
    rel = str(rel or "").replace("\\", "/")
    if ":" in rel or any(ord(c) < 32 for c in rel):
        return None
    try:
        root = Path(root).resolve(strict=True)
        path = (root / rel).resolve(strict=True)
        return path.relative_to(root).as_posix(), path
    except (OSError, ValueError):
        return None


def _markdown(name: str) -> bool:
    return name.lower().endswith((".md", ".markdown"))


def _for_phones(path: Path, root: Path) -> bool:
    """Whether a Markdown file's header lets it leave this computer."""
    from jcc import privacy
    return privacy.note(path, root, cloud=True, explicit=True, headers_only=True) is not None


def files(hub, row: dict, request: dict) -> dict:
    """A folder of a project, or one text file in it."""
    from jcc import workspace
    from jcc.workbench import Workbench
    _allowed(row)
    workspace.refresh(hub.cfg)
    key = str(request.get("project") or "")
    if key not in hub.cfg.projects:
        raise ValueError("That project is not on your computer any more.")
    root = hub.cfg.projects[key].path.resolve()
    found = _real(root, request.get("path"))
    if not found:
        raise ValueError("That is not there, or it is kept on the computer only.")
    rel, path = found
    if path.is_file() and _markdown(path.name) and not _for_phones(path, root):
        raise ValueError("That is not there, or it is kept on the computer only.")
    got = Workbench(hub.cfg).files(key, rel)
    if "entries" in got:
        return {"path": rel, "entries": [e for e in got["entries"] if e["directory"] or not _markdown(e["name"]) or _for_phones(root / e["path"], root)]}
    return {"path": rel, "text": got["text"][:TEXT_MOST], "cut": len(got["text"]) > TEXT_MOST}


# Lists of the owner's own that JARVIS needs under their name: to be written in all the same.
OWN_LISTS = {"dashboard.md", "priorities.md", "tasks.md", "notes/quick notes.md"}


# JARVIS's own records. A phone has them as chats and jobs, with the rules those have, and never as notes.
RECORDS = {"jobs", "requests", "conversations"}
# What an AI takes as its instructions, or JARVIS carries out, wherever it is.
INSTRUCTIONS = {"inbox.md", "agents.md", "agents.override.md", "claude.md", "claude.local.md", "gemini.md"}
MADE_IN = "Notes/From my phone"      # (a folder of its own: a second "Peru" elsewhere, perhaps a private one, is never given away by a number)
NOT_HERE = "That note is not there, or it is kept on the computer only."


def _note(cfg, rel) -> tuple[str, Path] | None:
    """A note a phone may know of, under its real name, or None."""
    found = _real(cfg.vault, rel)
    if not found:
        return None
    rel, path = found
    folders = [p.lower() for p in rel.split("/")[:-1]]
    if not path.is_file() or not rel.lower().endswith(".md") or any(p == "private" or p in RECORDS or p.startswith(".") for p in folders):
        return None
    return found if _for_phones(path, Path(cfg.vault).resolve()) else None


def _writable(rel: str) -> bool:
    """rel: a real name (_note)."""
    from jcc import notes
    low = rel.lower()
    if low.startswith("system/") or low.rpartition("/")[2] in INSTRUCTIONS or RECORDS & set(low.split("/")[:-1]):
        return False
    return low in OWN_LISTS or not notes.fixed(rel) and not notes.fixed(low)


def notes(hub, row: dict, request: dict) -> dict:
    """The list of notes, or what a search finds in them."""
    from jcc import notes as kept
    _allowed(row)
    got = kept.listing(hub.cfg, str(request.get("query") or "")[:200])
    rows = [n for n in got["notes"] if not n.get("chat") and not n["private"] and _note(hub.cfg, n["path"])]
    return {"notes": [{"path": n["path"], "title": redact(n["title"])[:120], "folder": n["folder"], "at": n["at"], "found": redact(n.get("found") or "")[:300]} for n in rows]}


def note(hub, row: dict, request: dict) -> dict:
    """One note, by its path or by what a link calls it. With "text": written as its owner has it now. With "title": a new one."""
    from jcc import notes as kept
    from jcc.phone_link import Refused
    _allowed(row)
    cfg, rel = hub.cfg, str(request.get("path") or "")
    if request.get("title") is not None:
        name = kept._name(request["title"])                # (the name it would really get)
        if name.lower() + ".md" in INSTRUCTIONS:
            raise ValueError("JARVIS uses that name itself. Give the note another one.")
        rel = kept.create(cfg, name, MADE_IN)["path"]
    elif request.get("name"):
        rel = kept.resolve(cfg, str(request["name"]), str(request.get("near") or ""))
    found = _note(cfg, rel)
    if not found:
        raise ValueError(NOT_HERE)
    rel = found[0]
    if request.get("text") is not None:
        if not _writable(rel):
            raise ValueError("JARVIS goes by this note, so it can only be changed at the computer.")
        try:
            kept.save(cfg, rel, request["text"], request.get("version"))
        except kept.Changed as problem:
            raise Refused("changed", str(problem)) from None
        if not _note(cfg, rel):                    # (its owner just made it private)
            return {"path": rel, "private": True}
    got = kept.read(cfg, rel)
    why = got["why"] or ("" if _writable(rel) else "JARVIS goes by this note, so it can only be changed at the computer.")
    if len(got["body"]) > TEXT_MOST or len(got["text"]) > TEXT_MOST:
        why = "This note is very long, so only its beginning is shown. Open it at the computer to change it."
    return {"path": rel, "title": got["title"], "folder": got["folder"], "at": got["at"], "body": got["body"][:TEXT_MOST], "text": "" if why else got["text"],
            "version": got["version"], "why": why}


def _seen(hub, chat: str, job: str = "") -> bool:
    """Whether what belongs to this chat may be shown on a phone (work with no chat of its own, or whose chat a phone may see).
    job: the work it is asked of, which was asked for before its own report could mark the chat."""
    return not chat or hub._visible(chat) and hub.assistant.kept_from(chat) in ("", job)      # (work asked for in a chat that used a kept note can repeat it)


def routines(hub, row: dict, request: dict) -> dict:
    from jcc import routines as kept
    _allowed(row)
    act, ident = request.get("do"), request.get("id")
    if act:
        one = kept.get(hub.cfg, ident)
        if one.get("chat") and (hub.cfg.vault / "Conversations" / (str(one["chat"]) + ".md")).exists() and not _seen(hub, str(one["chat"])):
            raise ValueError("That routine is kept on the computer only.")
        send = getattr(hub.assistant, "routine_send", None)
        if act == "pause":
            kept.pause(hub.cfg, ident)
        elif act == "resume":
            kept.resume(hub.cfg, ident)
        elif act == "cancel":
            kept.cancel(hub.cfg, ident)
        elif act in ("run", "retry") and send:
            (kept.run_now if act == "run" else kept.retry)(hub.cfg, ident, send)
        else:
            raise ValueError("That cannot be done from a phone.")
    rows = []
    for one in kept.listing(hub.cfg):
        chat = str(one.get("chat") or "")
        gone = bool(chat) and not (hub.cfg.vault / "Conversations" / (chat + ".md")).exists()      # (a new chat is made at its next run)
        if not gone and not _seen(hub, chat):
            continue
        last = one.get("last") or {}
        rows.append({"id": one["id"], "name": redact(str(one.get("name") or "Routine"))[:100], "what": redact(str(one.get("what") or ""))[:2000],
                     "when": one["in_words"], "state": one["state"], "on": bool(one.get("enabled")), "next": one.get("next"),
                     "project": one.get("project") or "", "chat": "" if gone else chat,
                     "last": {"state": last.get("state"), "at": last.get("started")} if last else None,
                     "can_cancel": one["can_cancel"], "can_retry": one["can_retry"]})
    return {"routines": rows, "now": time.time()}


_LEAVE_OUT = {".git", "node_modules", "__pycache__", "venv", ".venv"}
_CLOSED = {"private", "credentials", "secrets"}      # (folders whose files are never shown: jcc/privacy.py safe_path)
_ABOUT_PRIVACY = r"""^[[:space:]"'-]*(private|ai_context|cloud_sync|imported_note)["']?[[:space:]]*:"""
MOST_FILES = 50_000


def _kept(fm: dict) -> bool:
    from jcc import privacy
    return privacy.withheld(fm) or privacy.stays_here(fm) or bool(fm.get("imported_note"))


def _kept_in_folder(root: Path) -> bool:
    """Whether a note that stays on this computer is anywhere in a folder as it is now."""
    count = 0
    for at, folders, names in os.walk(root):
        folders[:] = [f for f in folders if f.lower() not in _LEAVE_OUT]
        count += len(names)
        if count > MOST_FILES or names and _CLOSED & {p.lower() for p in Path(at).relative_to(root).parts}:
            return True
        if any(_markdown(n) and _kept(header(Path(at) / n)) for n in names):
            return True
    return False


def _kept_in_version(root: Path, version: str) -> bool:
    """The same for a version Git holds: a job may have renamed the note since, or changed what its header says."""
    from jcc import projects
    from jcc.vault import parse_frontmatter
    names = projects.git(["ls-tree", "-r", "--name-only", "-z", version], root).split("\0")
    if any(_CLOSED & {p.lower() for p in n.split("/")[:-1]} for n in names):
        return True
    if not any(_markdown(n) for n in names):
        return False
    try:
        found = projects.git(["grep", "-l", "-z", "-i", "-E", "-e", _ABOUT_PRIVACY, version, "--", ":(top,icase)*.md", ":(top,icase)*.markdown"], root)
    except projects.GitError as problem:
        if not str(problem).endswith("failed: "):      # (Git says nothing at all when it simply found none)
            raise
        return False
    return any(_kept(parse_frontmatter(projects.git(["show", name], root))[0]) for name in found.split("\0") if name)


KEPT_WORK = "This can only be read on your computer, because the project has notes that stay there."
_KEEPS: dict[str, tuple[float, bool]] = {}      # project folder -> (when it was gone through, whether it holds such a note)


def project_of(cfg, ident: str) -> str:
    try:
        return str(header(cfg.vault / "Jobs" / (ident + ".md")).get("project_key") or "")
    except (OSError, ValueError):
        return "?"


_OWN: dict[tuple[str, str], tuple] = {}         # chat file -> (its stamp, when it was looked at, the answer it is kept from)


def kept_report(cfg, message: dict) -> bool:
    """Whether a message of a chat is what coding agents say of a project with notes that stay here: an agent reads all of it."""
    rid = str(message.get("receipt") or "")
    return (message.get("role") == "assistant" and not message.get("fast") and message.get("status") not in ("running", "queued") and bool(re.fullmatch(r"[\w-]{1,80}", rid))
            and (cfg.vault / "Jobs" / (rid + ".md")).is_file() and job_keeps(cfg, rid))


def job_keeps(cfg, rid: str) -> bool:
    """Whether the agents of a job were given a note that stays here: in their project, or with what the job was told."""
    if project_keeps(cfg, project_of(cfg, rid)):
        return True
    try:
        told = str(json.loads((cfg.jobs_root / rid / "job.json").read_text("utf-8")).get("context") or "")
    except (OSError, ValueError, AttributeError):
        return False                          # (tidied away since: what it was is written in the chat as its report arrives)
    return source_stays(cfg, re.findall(r"^Source: \[\[([^\]]+)\]\]", told, re.M))


def source_stays(cfg, names, chat: str = "") -> bool:
    """Whether one of these notes, by their names or places in the vault, stays here."""
    for name in dict.fromkeys(str(n).strip().removesuffix(".md") for n in names):
        if not name:
            continue
        path = cfg.vault / (name + ".md")
        found = None if path.is_file() else Vault(cfg.vault).find_note(name)
        if (path.is_file() or found) and stays(cfg, found.path if found else path, chat):
            return True
    return False


def stays(cfg, path, chat: str = "") -> bool:
    """Whether what a file says may not reach a phone. As for a file asked for from a phone (phone.kept_here), except that
    another chat, or a record of one, only counts when that chat stays here itself."""
    from jcc import phone, privacy
    real = phone.real_path(path, cfg.vault)
    rel = phone.in_vault(real, cfg.vault) if real else None
    folders = {p.lower() for p in (rel or "").split("/")[:-1]}
    if folders & RECORDS:
        other = Path(rel).stem
        if "conversations" not in folders:
            found = privacy.note(real, cfg.vault, cloud=True, explicit=True, headers_only=True)
            other = str(found[0].get("chat_id") or "") if found else ""
            if not found or not other:
                return not found
        if other == chat:
            return False
        told = privacy.chat_metadata(Path(cfg.vault) / "Conversations" / (other + ".md"), cfg.vault)
        return bool(kept_from(cfg, other)) or told is None or privacy.chat_stays_here(told, cfg.vault)
    return phone.kept_here(path, cfg.vault, chat)


def _own_kept(cfg, chat: str) -> tuple[str, str]:
    """(from which answer on this chat itself holds the words of a note that stays here, the chat it belongs to)."""
    path = cfg.vault / "Conversations" / (chat + ".md")
    try:
        if not path.exists():
            return "", ""
        found, key = path.stat(), (str(cfg.vault), chat)
        stamp, at, answer = _OWN.get(key, (None, 0.0, ("", "")))
        if stamp == (found.st_mtime_ns, found.st_size) and 0 <= time.monotonic() - at < 5:
            return answer
        fm = header(path)
        rows, mark = [m for m in fm.get("messages") or [] if isinstance(m, dict)], str(fm.get("kept_from") or "")
        ids = [str(m.get("receipt") or "") for m in rows if m.get("role") == "assistant" and (mark and m.get("receipt") == mark or kept_report(cfg, m))]
        answer = (mark if mark == ALL or mark and mark not in ids else ids[0] if ids else "", str(fm.get("parent") or ""))
    except (OSError, ValueError, AttributeError):
        return "unknown", ""                  # (not known to be free of one, so taken not to be)
    if len(_OWN) > 4000:
        _OWN.clear()
    _OWN[key] = ((found.st_mtime_ns, found.st_size), time.monotonic(), answer)
    return answer


ALL = "all"                                     # (kept_from: no part of the chat is for a phone)


def kept_from(cfg, chat: str) -> str:
    """The one rule for what of a chat a phone may have: "" (all of it), or the answer from which on none of it. ALL: nothing,
    which goes for a copy of such a chat, and for work started from one. Everything that shows, copies, hands on or reads a chat
    for a phone asks this."""
    own, parent = _own_kept(cfg, chat)
    seen = {chat}
    while parent and parent not in seen and len(seen) < 8:
        seen.add(parent)
        found, parent = _own_kept(cfg, parent)
        if found and found != own:            # (the same: the report of this very work, which was written after what is said here)
            return ALL
    return own


def project_keeps(cfg, key: str) -> bool:
    """Whether a project's folder or its main version holds a note that stays here. Gone through again after half a minute."""
    from jcc import projects
    if not key:
        return False                          # (work without a project reads none)
    project = cfg.projects.get(key)
    if not project:
        return True
    at, found = _KEEPS.get(str(project.path), (0.0, False))
    if not 0 <= time.monotonic() - at < 30 or not at:
        try:
            found = _kept_in_folder(project.path) or (project.path / ".git").exists() and _kept_in_version(project.path, project.base_branch)
        except (OSError, ValueError, projects.GitError):
            found = True
        _KEEPS[str(project.path)] = (time.monotonic(), found)
    return found


def _task(hub, fm: dict, keeps: bool) -> str:
    """What a job was asked. Written by an AI (work in a chat of its own, or in none) in a project with kept notes: not shown."""
    if keeps:
        try:
            chat = str(fm.get("chat_id") or "")
            if not chat or header(hub.cfg.vault / "Conversations" / (chat + ".md")).get("parent"):
                return "Work whose words stay on your computer"
        except (OSError, ValueError):
            return "Work whose words stay on your computer"
    return redact(str(fm.get("task") or ""))


def _held(hub, ident: str, fm: dict) -> bool:
    """Whether a note that stays on this computer is, or was, in the project of a job. An agent reads the whole project, so such
    a note's words can be in any file it wrote, under any name, and in what it asks. In doubt it is held back."""
    try:
        from jcc import projects
        if job_keeps(hub.cfg, ident):
            return True
        project = hub.cfg.projects[fm.get("project_key")]
        repo = hub.cfg.jobs_root / ident / "repo"
        if repo.exists():
            root, ends = repo, [project.base_branch, "HEAD"]
        else:
            merged = str(fm["merged"])
            root, ends = project.path, [merged + "^1", merged + "^2", merged]
        exact = [projects.git(["rev-parse", "--verify", "--end-of-options", e + "^{commit}"], root).strip() for e in ends]
        versions = {*exact, projects.git(["merge-base", *exact[:2]], root).strip()}
        return any(_kept_in_folder(Path(r)) for r in {root, project.path}) or any(_kept_in_version(root, v) for v in versions)
    except Exception:  # noqa: BLE001 - whatever could not be looked at is not known to be free of such a note
        return True


def _changes(got: dict, held: bool) -> dict:
    """What a job changed, as a phone may have it."""
    held = held and bool(got["files"] or got["diff"].strip())
    return {"files": [] if held else got["files"], "diff": "" if held else got["diff"][:TEXT_MOST], "held": held}


def jobs(hub, row: dict, request: dict) -> dict:
    """The newest code jobs, whatever became of them."""
    _allowed(row)
    folder, rows = hub.cfg.vault / "Jobs", []
    for path in sorted(folder.glob("*.md"), reverse=True)[:JOBS_MOST] if folder.is_dir() else []:
        try:
            fm = header(path)
        except (OSError, ValueError):
            continue                               # (being written this moment: it is there the next time)
        chat = str(fm.get("chat_id") or "")
        if not _for_phones(path, hub.cfg.vault) or not _seen(hub, chat, path.stem):
            continue
        rows.append({"id": str(fm.get("id") or path.stem), "task": " ".join(_task(hub, fm, project_keeps(hub.cfg, str(fm.get("project_key") or ""))).split())[:300], "status": str(fm.get("status") or ""),
                     "agent": str(fm.get("agent") or (fm.get("agents_planned") or [""])[0]), "project": str(fm.get("project_key") or ""), "chat": chat,
                     "asks": bool(fm.get("asked"))})
    return {"jobs": rows}


def job(hub, row: dict, request: dict) -> dict:
    """One job: what it changed, and what it asks. With "do": pause, resume or cancel it."""
    from jcc import job_control, review
    _allowed(row)
    ident = str(request.get("id") or "")
    if not job_control.ID.fullmatch(ident):
        raise ValueError("Job not found.")
    path = hub.cfg.vault / "Jobs" / (ident + ".md")
    fm = header(path) if path.is_file() else {}
    if not fm or not _for_phones(path, hub.cfg.vault) or not _seen(hub, str(fm.get("chat_id") or ""), ident):
        raise ValueError("Job not found.")
    act = request.get("do")
    if act:
        if act not in ("pause", "resume", "cancel"):
            raise ValueError("That can only be done at the computer.")
        if job_control.apply(hub.cfg, ident, act).get("status") == "queued":
            from jcc import watcher
            watcher.RETRY_SOON.set()
        fm = header(path)
    got, asked = review.details(hub.cfg, ident), job_control.asked(hub.cfg, ident)
    held = _held(hub, ident, fm) if asked or got["files"] or got["diff"].strip() else project_keeps(hub.cfg, str(fm.get("project_key") or ""))
    return {"id": ident, "task": _task(hub, {**fm, "task": got.get("task") or ""}, held)[:4000], "status": str(fm.get("status") or ""), **_changes(got, held),
            "question": "" if not asked else KEPT_WORK if held else asked["text"], "review": got["can_merge"], "chat": str(fm.get("chat_id") or ""), "project": str(fm.get("project_key") or "")}
