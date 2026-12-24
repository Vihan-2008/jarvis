"""The notes of the vault in use, for JARVIS's own notes screen (/notes): listed, searched, read, written and linked.

It is the owner reading their own notes in their own window, so private notes are listed and open here too. They are
never in the search index and nothing here hands them to an assistant. Chats, receipts and job notes are JARVIS's own
records: they can be read, not edited. A note with a password or key in it is shown with that part blanked out, and is
not edited here, because saving it would lose what was blanked out."""
import hashlib
import re
import time
from pathlib import Path

from jcc import memory_search, privacy
from jcc.redact import redact
from jcc.vault import atomic_write, parse_frontmatter, scan

RECORDS = ("conversations/", "requests/", "jobs/")             # not in the list of notes: a chat opens as a chat
# Notes JARVIS writes again by itself: an edit would be lost.
WRITTEN = {"system/router rules.md", "system/usage.md", "system/errors.md", "system/memory audit.md", "system/git backup.md", "system/history sync.md"}
# Notes JARVIS looks for by their name: they can be edited, not renamed or deleted.
NEEDED = {"inbox.md", "dashboard.md", "priorities.md", "tasks.md", "notes/quick notes.md", "agents.md", "claude.md", "system/jarvis memory.md"}
PICTURES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif",
            ".bmp": "image/bmp", ".svg": "image/svg+xml"}
SHOWN, MATCHES = 400, 40
LARGEST, LARGEST_PICTURE = 2_000_000, 30_000_000
RESERVED = {"con", "prn", "aux", "nul", *(f"{name}{n}" for name in ("com", "lpt") for n in range(1, 10))}


class Changed(ValueError):
    """The note is not as it was when it was opened."""


def _record(rel: str) -> bool:
    return rel.lower().startswith(RECORDS) or "/jobs/" in rel.lower()


def _path(cfg, rel) -> tuple[str, Path]:
    """A note's own place, checked: inside the vault, a Markdown note, and nothing hidden or linked from elsewhere. Its name
    is given back as the disk has it: "jobs./a.md" is Jobs/a.md to Windows, and what holds for the one holds for the other."""
    rel = str(rel or "").replace("\\", "/")
    parts = rel.split("/")
    root = Path(cfg.vault)
    path = root.joinpath(*parts)
    if not rel.lower().endswith(".md") or any(not p or p.startswith(".") or ":" in p for p in parts) or path.is_symlink() \
            or not (real := path.resolve()).is_relative_to(root.resolve()):
        raise ValueError("That is not one of your notes.")
    return real.relative_to(root.resolve()).as_posix(), path


def _row(rel: str, changed: int) -> dict:
    folder, _, name = rel.rpartition("/")
    return {"path": rel, "title": name[:-3], "folder": folder, "at": changed / 1e9,
            "private": any(p.lower() == "private" for p in folder.split("/"))}


def listing(cfg, query: str = "", folder: str = "") -> dict:
    """The notes, the ones changed last first, or the ones that match. `folder`: only what is in it."""
    every = scan(cfg.vault)
    notes = {rel: at for rel, at in every.items() if not _record(rel) and "/_About " not in rel}
    folders: dict[str, int] = {}
    for rel in notes:
        top = rel.rpartition("/")[0].split("/")[0]
        folders[top] = folders.get(top, 0) + 1
    within = [rel for rel in notes if not folder or rel.startswith(folder + "/")]
    query = " ".join(str(query or "").split())[:200]
    result = {"folders": [{"name": name, "notes": count} for name, count in sorted(folders.items(), key=lambda f: f[0].lower())],
              "count": len(notes), "root": folders.get("", 0)}
    if not query:
        if not folder:                                 # (what JARVIS writes about itself is under System, not among the owner's)
            within = [rel for rel in within if not rel.lower().startswith("system/") or rel.lower() in NEEDED]
        within.sort(key=lambda rel: notes[rel][0], reverse=True)
        return {**result, "notes": [_row(rel, notes[rel][0]) for rel in within[:SHOWN]], "total": len(within)}
    words = query.lower().split()
    named = sorted((rel for rel in within if all(w in rel.lower() for w in words)),
                   key=lambda rel: (not rel.rpartition("/")[2].lower().startswith(query.lower()), -notes[rel][0]))[:MATCHES]
    rows = {rel: _row(rel, notes[rel][0]) for rel in named}
    wanted = memory_search.words_of(query)
    for rel, passage in memory_search.passages(cfg, query, None, MATCHES, lambda rel: not folder or rel.startswith(folder + "/")):
        if rel in every and (rel in notes or re.fullmatch(r"Conversations/[^/]+\.md", rel)):
            row = rows.setdefault(rel, _row(rel, every[rel][0]))
            row["found"] = " ".join(memory_search.around(passage, wanted, 180).split())
            if rel not in notes:
                row["chat"] = rel[14:-3]
    found = list(rows.values())
    for row in found:
        if row.get("chat"):
            fm = privacy.chat_metadata(Path(cfg.vault) / row["path"], cfg.vault) or {}
            row["title"] = str(fm.get("title") or "Chat")[:120]
    return {**result, "notes": found[:MATCHES + 20], "total": len(found)}


def resolve(cfg, name, near: str = "") -> str:
    """The note a [[link]] means: by its whole path, else by its name, the nearest one first."""
    name = str(name or "").replace("\\", "/").split("#")[0].split("|")[0].strip().strip("/")
    if not name:
        return ""
    wanted = (name if name.lower().endswith(".md") else name + ".md").lower()
    every = {rel.lower(): rel for rel in scan(cfg.vault)}
    beside = (near.rpartition("/")[0] + "/" + wanted).lower().lstrip("/")
    if wanted in every or beside in every:
        return every.get(wanted) or every[beside]
    ends = [rel for low, rel in every.items() if low.endswith("/" + wanted)]
    return min(ends, key=lambda rel: (_record(rel), rel.count("/"), len(rel)), default="")


def _why(rel: str, text: str) -> str:
    """Why a note cannot be edited here, or nothing."""
    if _record(rel):
        return "This is JARVIS's own record, so it can only be read."
    if rel.lower() in WRITTEN:
        return "JARVIS writes this note itself, so it can only be read."
    if redact(text) != text:
        return "This note has a password or key in it, which is blanked out here. Open its file to change it."
    return ""


def fixed(rel: str) -> bool:
    """Whether JARVIS needs the note under this name."""
    return _record(rel) or rel.lower() in WRITTEN | NEEDED or bool(re.fullmatch(r"Projects/[^/]+/(Memory|Recent work)\.md", rel, re.I))


def _load(path: Path) -> tuple[bytes, str]:
    data = path.read_bytes()
    return data, data.decode("utf-8-sig").replace("\r\n", "\n")


def _version(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def read(cfg, rel="", name="", near="") -> dict:
    """One note, by its path or by what a link calls it."""
    if name:
        rel = resolve(cfg, name, near)
        if not rel:
            raise ValueError(f"There is no note called “{str(name)[:120]}” yet.")
    rel, path = _path(cfg, rel)
    if not path.is_file():
        raise ValueError("That note is not there any more.")
    row = _row(rel, path.stat().st_mtime_ns)
    if re.fullmatch(r"Conversations/[^/]+\.md", rel):
        return {**row, "chat": path.stem}
    if path.stat().st_size > 60_000_000:
        raise ValueError("That note is too large to show here. Open its file instead.")
    try:
        data, text = _load(path)
    except UnicodeError:
        raise ValueError("That note is not plain text, so it cannot be shown here.") from None
    fm, body = parse_frontmatter(text if not _record(rel) else re.sub(r"(?m)^messages:.*$", "", text, count=1))
    why, cut = _why(rel, text), len(text) > LARGEST
    if cut and not why:
        why = "This note is very long, so only its beginning is shown. Open its file to change it."
    return {**row, "body": redact(body)[:LARGEST if not cut else 400_000], "text": "" if why else text, "version": _version(data), "why": why,
            "private": row["private"] or privacy.withheld(fm), "fixed": fixed(rel), "asks": rel.lower() == "inbox.md"}


def links(cfg, rel) -> dict:
    """The notes that link to this one. (Asked for after the note is on screen: it may have to bring the index up to date.)"""
    rel, _ = _path(cfg, rel)
    return {"links": [{"path": other, "title": other[:-3].rpartition("/")[2]} for other in memory_search.linking(cfg, rel) if not _record(other)][:30]}


def save(cfg, rel, text, version) -> dict:
    """The note as its owner wrote it now, unless it has been changed by something else since it was opened."""
    rel, path = _path(cfg, rel)
    if not isinstance(text, str) or len(text) > LARGEST:
        raise ValueError("That is too long for one note.")
    if not path.is_file():
        raise Changed("This note was deleted or moved while you were writing.")
    data, before = _load(path)
    why = _why(rel, before)
    if why:
        raise ValueError(why)
    if _version(data) != version:
        raise Changed("This note was changed somewhere else while you were writing.")
    text = text.replace("\r\n", "\n")
    if redact(text) != text:
        raise ValueError("This looks like it has a password or key in it. JARVIS does not keep those in notes. Take it out to save.")
    if text != before:
        atomic_write(path, ("\ufeff" if data.startswith(b"\xef\xbb\xbf") else "") + (text.replace("\n", "\r\n") if b"\r\n" in data else text))
    return {"path": rel, "version": _version(path.read_bytes()), "at": time.time(), "private": _row(rel, 0)["private"] or privacy.withheld(parse_frontmatter(text)[0])}


def _name(title) -> str:
    """A title as a file name that works on Windows and on a Mac, and in a [[link]]."""
    name = re.sub(r'[<>:"/\\|?*#^\[\]\x00-\x1f]+', " ", str(title or ""))
    name = " ".join(name.split()).strip(". ")[:120].strip(". ")
    if not name:
        raise ValueError("Give the note a name.")
    if redact(name) != name:
        raise ValueError("Give the note a name without a password or key in it.")
    return name + " note" if name.split(".")[0].lower() in RESERVED else name


def _free(folder: Path, name: str) -> Path:
    return next(p for p in (folder / (name + (f" {n}" if n > 1 else "") + ".md") for n in range(1, 10000)) if not p.exists())


def create(cfg, title, folder="Notes") -> dict:
    name, folder = _name(title), str(folder or "Notes").strip("/")
    if _record(folder + "/") or folder.lower() == "system":
        folder = "Notes"
    _, path = _path(cfg, f"{folder}/{name}.md")
    path = _free(path.parent, name)
    atomic_write(path, f"# {name}\n\n")
    return read(cfg, path.relative_to(cfg.vault).as_posix())


def rename(cfg, rel, title) -> dict:
    """Another name for a note. The notes that link to it follow, where only it can be meant."""
    rel, path = _path(cfg, rel)
    if fixed(rel):
        raise ValueError("JARVIS looks for this note by its name, so it keeps it.")
    if not path.is_file():
        raise ValueError("That note is not there any more.")
    name, old = _name(title), rel[:-3].rpartition("/")[2]
    if name == old:
        return read(cfg, rel)
    alone = sum(1 for other in scan(cfg.vault) if other.rpartition("/")[2].lower() == old.lower() + ".md") == 1
    memory_search.refresh(cfg)                          # (right after an import the index may not know every note yet)
    linking = [rel, *memory_search.linking(cfg, rel, 100_000)]
    new = path.with_name(name + ".md") if name.lower() == old.lower() else _free(path.parent, name)
    path.rename(new)
    fresh = new.relative_to(cfg.vault).as_posix()
    whole, wanted = rel[:-3].lower(), old.lower()

    def follow(m):
        said = m[1].strip().removesuffix(".md")
        low = said.replace("\\", "/").lower()
        if low == whole:
            return "[[" + fresh[:-3] + m[2]
        return "[[" + new.stem + m[2] if low == wanted and alone else m[0]

    for other in linking:
        try:
            target = _path(cfg, other)[1] if other != rel else new
            data, text = _load(target)
            if _why(other, text):
                continue
            save(cfg, other if other != rel else fresh, re.sub(r"\[\[([^\]|#\n]+)([\]|#])", follow, text), _version(data))
        except (OSError, ValueError):
            continue                                   # (that note keeps its old link: nothing in it is lost)
    return read(cfg, fresh)


def remove(cfg, rel) -> dict:
    """To the Recycle Bin or the Trash, from where it can be put back."""
    from jcc import workspace
    rel, path = _path(cfg, rel)
    if fixed(rel):
        raise ValueError("JARVIS needs this note, so it stays. You can empty it instead.")
    if path.is_file() and not workspace.to_trash(path):
        raise ValueError("The note could not be moved to the Recycle Bin, so it is still there.")
    return {"removed": rel}


def picture(cfg, name, near="") -> tuple[str, bytes]:
    """A picture a note shows, by its path or its name."""
    name = str(name or "").replace("\\", "/").split("#")[0].split("|")[0].strip().lstrip("/")
    kind = PICTURES.get(Path(name).suffix.lower())
    root = Path(cfg.vault).resolve()
    if not kind or ":" in name:
        raise ValueError("That is not a picture.")
    for place in ((root / near).parent / name, root / name):
        found = place.resolve()
        if found.is_relative_to(root) and found.is_file():
            break
    else:
        rel = next((rel for rel in scan(root, suffix=Path(name).suffix.lower()) if rel.rpartition("/")[2].lower() == name.rpartition("/")[2].lower()), "")
        found = root / rel
        if not rel:
            raise ValueError("That picture is not in your notes.")
    if any(p.startswith(".") for p in found.relative_to(root).parts) or found.stat().st_size > LARGEST_PICTURE:
        raise ValueError("That picture cannot be shown here.")
    return kind, found.read_bytes()
