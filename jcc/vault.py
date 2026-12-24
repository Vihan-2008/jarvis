"""Vault file access. All writes go through redaction; Private/ notes are never released for AI use."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jcc.redact import redact

FOLDERS = ["Requests", "Reports", "Research", "Conversations", "Jobs", "System", "Private"]
_FM = re.compile(r"\A\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)


class PrivateNoteError(PermissionError):
    """Raised when code tries to hand a Private/ note to an AI model."""


@dataclass
class Note:
    path: Path
    rel: str
    frontmatter: dict[str, Any]
    body: str


def yaml_value(v: Any) -> str:
    """Render a value as YAML. JSON scalars/lists are valid YAML, and quoting blocks injection."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, (list, tuple)):
        return json.dumps([redact(str(x)) if isinstance(x, str) else x for x in v],
                          ensure_ascii=False)
    return json.dumps(redact(str(v)), ensure_ascii=False)


def render_note(frontmatter: dict[str, Any], body: str) -> str:
    lines = ["---"] + [f"{k}: {yaml_value(v)}" for k, v in frontmatter.items()] + ["---", ""]
    return "\n".join(lines) + redact(body).rstrip() + "\n"


_PRIVACY = re.compile(r"""[\s"'-]*(private|ai_context|cloud_sync)["']?\s*:(.*)""", re.I)


def _privacy_lines(lines) -> dict[str, Any]:
    """What a header that is not written as it should be says about privacy: that is never passed over (jcc/privacy.py)."""
    return {m[1].lower(): m[2].strip() for m in map(_PRIVACY.match, lines) if m}


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    m = _FM.match(text)
    if not m:
        if text[:20].lstrip("\ufeff").partition("\n")[0].strip() != "---":
            return {}, text
        lines = text[:20_000].splitlines()[1:200]                      # (a header that is never closed)
        return _privacy_lines(lines[:next((n for n, line in enumerate(lines) if line.strip() == "---"), None)]), text
    fm: dict[str, Any] = {}
    for line in m.group(1).splitlines():
        if ":" not in line or line.startswith((" ", "-", "#")):
            for k, v in _privacy_lines([line]).items():
                fm.setdefault(k, v)
            continue
        k, _, v = line.partition(":")
        v = v.strip()
        try:
            fm[k.strip()] = json.loads(v) if v else ""
        except json.JSONDecodeError:
            fm[k.strip()] = v.strip("'\"")
    return fm, text[m.end():]


_KEPT: dict[tuple[str, str], tuple[tuple[int, int], Any]] = {}      # (note, how it is read) -> (its signature, what was read)


def _kept(path: Path, how: str, read) -> dict[str, Any]:
    """What `read` makes of a file, worked out again only when the file has changed.

    The window asks every few seconds for lists made from hundreds of small files, nearly all of them finished jobs that
    never change again. A file written in the last two seconds is not kept: a second change within the same tick of the
    clock could look like the first."""
    status = path.stat()
    key, signature = (str(path), how), (status.st_mtime_ns, status.st_size)
    known = _KEPT.get(key)
    if known is None or known[0] != signature:
        known = (signature, read(path.read_text("utf-8")))
        if abs(time.time() - status.st_mtime) > 2:
            if len(_KEPT) > 5000:
                _KEPT.clear()
            _KEPT[key] = known
    return dict(known[1]) if isinstance(known[1], dict) else known[1]


def header(path: Path) -> dict[str, Any]:
    """A note's front matter (see _kept). Raises OSError or ValueError when the note cannot be read."""
    return _kept(path, "header", lambda text: parse_frontmatter(text)[0])


def record(path: Path) -> Any:
    """What a small JSON file holds (see _kept). Raises OSError or ValueError when it cannot be read."""
    return _kept(path, "json", json.loads)


def read_json(path, default):
    """What a saved JSON file holds, or `default` if it is missing, half-written, damaged, or not the kind of thing expected.

    The app has to keep working when one of its files, or another program's, cannot be read at the moment."""
    try:
        value = json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        return default
    return value if default is None or isinstance(value, type(default)) else default


def scan(root, folder: str = "", suffix: str = ".md") -> dict[str, tuple[int, int]]:
    """Every note under `root` (or one folder in it) with when it changed and its size, from the folder listings alone:
    thousands of notes take well under a tenth of a second, where asking for each file by itself takes seconds. Private
    notes are in it (the caller leaves them out: jcc/privacy.py); hidden folders and links to elsewhere are not."""
    root = str(root)
    found, left = {}, [(os.path.join(root, *folder.split("/")) if folder else root, folder + "/" if folder else "")]
    while left:
        place, before = left.pop()
        try:
            with os.scandir(place) as rows:
                for row in rows:
                    if row.name.startswith("."):
                        continue
                    try:
                        if row.is_symlink() or getattr(row, "is_junction", bool)():
                            continue
                        if row.is_dir(follow_symlinks=False):
                            left.append((row.path, before + row.name + "/"))
                        elif row.name.lower().endswith(suffix):
                            status = row.stat(follow_symlinks=False)
                            found[before + row.name] = (status.st_mtime_ns, status.st_size)
                    except OSError:
                        continue
        except OSError:
            continue
    return found


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".md")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(redact(text))
        # On Windows a file cannot be replaced at the very moment another program, or another part of JARVIS, is reading
        # it ("Access is denied"). It is free again a moment later, so try a few times before giving up.
        for attempt in range(8):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(0.03 * (attempt + 1))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Vault:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if self.root.resolve() not in p.parents and p != self.root.resolve():
            raise ValueError(f"path escapes the vault: {rel}")
        return p

    def ensure_structure(self) -> None:
        for f in FOLDERS:
            (self.root / f).mkdir(parents=True, exist_ok=True)

    def write(self, rel: str, text: str) -> Path:
        p = self.path(rel)
        atomic_write(p, text)
        return p

    def read(self, rel: str) -> str | None:
        p = self.path(rel)
        for attempt in range(6):
            try:
                return p.read_text("utf-8")
            except FileNotFoundError:
                return None
            except PermissionError:             # (Windows: being replaced or checked at this very moment, see atomic_write)
                if attempt == 5 or p.is_dir():
                    raise
                time.sleep(0.03 * (attempt + 1))

    @staticmethod
    def is_private_rel(rel: str) -> bool:
        return any(p.lower()=='private' for p in rel.replace('\\','/').split('/'))

    def notes(self, skip: tuple[str, ...] = ()) -> list[Note]:
        """The notes that are not private. `skip`: folders to leave out, such as "Conversations/"."""
        out = []
        for rel in sorted(scan(self.root)):
            if skip and rel.startswith(skip):
                continue
            p = self.root / rel
            from jcc.privacy import safe_path, withheld
            if not safe_path(p,self.root):
                continue
            try:
                fm, body = parse_frontmatter(p.read_text("utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
            if withheld(fm):
                continue                              # marked private in its own header: not searched and not quoted, like one in a Private folder
            out.append(Note(p, rel, fm, body))
        return out

    def find_note(self, name: str) -> Note | None:
        """Resolve filenames first, avoiding reads of unrelated archive and private bodies."""
        from jcc.privacy import note
        target=name.strip().strip('[]').split('|')[0].removesuffix('.md').lower()
        if not target:return None
        candidates=[]
        for rel in scan(self.root):
            stem=rel.rsplit('/',1)[-1][:-3].lower()
            score=0 if rel.lower().removesuffix('.md')==target else 1 if stem==target else 2 if target in stem else 3
            if score<3:candidates.append((score,rel))
        for _,rel in sorted(candidates):
            p=self.root/rel
            value=note(p,self.root,explicit=True)
            if value is None:return Note(p,rel,{'private':True},'')
            fm,body=value;return Note(p,rel,fm,body)
        return None

    def note_for_ai(self, name: str) -> Note | None:
        """The ONLY way notes reach an AI model. Private notes are refused."""
        n = self.find_note(name)
        if n is None:
            return None
        from jcc.privacy import withheld
        if self.is_private_rel(n.rel) or withheld(n.frontmatter):
            raise PrivateNoteError(f"{n.rel} is private and is never sent to an AI model")
        return n


class Live(Vault):
    """The vault that is in use, also after its owner has changed to another one (jcc/vaults.py)."""
    def __init__(self, cfg) -> None:
        self.cfg = cfg

    @property
    def root(self) -> Path:
        return Path(self.cfg.vault)
