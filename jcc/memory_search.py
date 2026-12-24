"""Fast search in the notes, on this computer only: a full-text index that follows the vault. No cloud, no AI.

The index holds notes an assistant may read, passwords and keys masked, in passages of about 1,200 characters. Private
notes, the archives of other apps' chats, receipts and job logs are never in it. Each search first compares the vault's
folder listings with the index and reads only the notes that changed. Where that is more than a few hundred (the first
time, or after thousands of notes were brought over), a search reads the latest of them and the rest follow in the
background, so nothing waits for it."""
import re
import sqlite3
import threading
import time
from jcc.redact import redact
from jcc.vault import scan

STOP = set('the a an and or to of in on for with my this that is are can you please add fix make run tests test what how why '
           'was were did do does i me we it its about when where who which have has had tell know remember there'.split())
NOT_INDEXED = ('Conversations/Imported/', 'Conversations/Local/', 'Requests/', 'Jobs/')
FILE = 'vault-index.sqlite3'
AT_ONCE = 200                                # notes read before what was read is kept, and before a search stops waiting
STEP, OVERLAP, MOST = 1200, 200, 9000          # characters a passage starts after the one before; shared by both; passages of one note


def eligible(path, root):
    rel = path.relative_to(root).as_posix()
    if rel.startswith(NOT_INDEXED) or '/Jobs/' in rel:
        return None
    from jcc.privacy import note                          # (which leaves out private and hidden folders, and links to elsewhere)
    value=note(path,root)
    return value[1] if value and not value[0].get('superseded_by') else None


_OPENING = threading.Lock()


def _open(cfg):
    """The index, made first where there is none. Another program may be making it at that moment, and SQLite does not wait
    for that by itself when it changes to the shared mode: then it is tried again."""
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    until = time.monotonic() + 10
    while True:
        db = sqlite3.connect(cfg.state_dir / FILE, timeout=30)
        try:
            with _OPENING:
                _prepare(cfg, db)
            return db
        except sqlite3.OperationalError as problem:
            db.close()
            if 'locked' not in str(problem) or time.monotonic() > until:
                raise
        except BaseException:
            db.close()
            raise
        time.sleep(0.05)


def _prepare(cfg, db):
    if db.execute("select count(*) from sqlite_master where name in ('files','passages','links')").fetchone()[0] < 3:
        db.execute('pragma journal_mode=wal')           # (a search never waits for another one that is reading)
        db.execute('create table if not exists files(id integer primary key, path text unique, signature text)')
        db.execute('create table if not exists links(source integer, target text)')
        db.execute('create index if not exists links_target on links(target)')
        db.execute('create index if not exists links_source on links(source)')
        db.execute("create virtual table if not exists passages using fts5(title, content, tokenize='porter unicode61 remove_diacritics 2')")
        for old in ('memory-search.sqlite3', 'memory-search.sqlite3-journal'):      # (the index of 1.2, which this one replaces)
            try:
                (cfg.state_dir / old).unlink(missing_ok=True)
            except OSError:
                pass


def _update(db, vault, now):
    """Bring the index closer to `now`, every note there is with its signature: what is gone or changed first, then the
    latest AT_ONCE of the new ones. Returns how many are left. A note's passages are numbered from
    its own number, so they are found again, and taken out, without reading the rest."""
    db.execute('begin immediate')           # another search may be doing the same: wait for it, then see what is left
    known = {path: (ident, signature) for ident, path, signature in db.execute('select id, path, signature from files')}
    changed = sorted((rel for rel in now if known.get(rel, (0, ''))[1] != now[rel]), key=lambda rel: (rel in known, int(now[rel].split(':')[0])), reverse=True)
    left, changed = len(changed[AT_ONCE:]), changed[:AT_ONCE]
    gone = [rel for rel in known if rel not in now]
    for rel in [r for r in changed if r in known] + gone:
        ident = known[rel][0]
        db.execute('delete from passages where rowid between ? and ?', (ident * 10000, ident * 10000 + 9999))
        db.execute('delete from links where source=?', (ident,))
    db.executemany('delete from files where path=?', [(rel,) for rel in gone])
    for rel in changed:
        body = redact(eligible(vault / rel, vault) or '')
        if rel in known:
            ident = known[rel][0]
            db.execute('update files set signature=? where id=?', (now[rel], ident))
        else:
            ident = db.execute('insert into files(path,signature) values (?,?)', (rel, now[rel])).lastrowid
        title = rel[:-3].rsplit('/', 1)[-1]
        # The note is kept whole in the vault; this index holds it in passages of a bounded size.
        db.executemany('insert into passages(rowid,title,content) values (?,?,?)',
                       [(ident * 10000 + n, title, body[at:at + STEP + OVERLAP]) for n, at in enumerate(range(0, len(body), STEP)) if n < MOST])
        targets = {link(t) for t in re.findall(r'\[\[([^\]|#\n]+)', body)}
        db.executemany('insert into links values (?,?)', [(ident, t) for t in targets if t])
    db.commit()
    return left


def link(text):
    """What a [[link]] points to, as it is kept: no folder, no .md, small letters (Obsidian finds a note by its name too)."""
    return text.strip().replace('\\', '/').rstrip('/').rsplit('/', 1)[-1].lower().removesuffix('.md').strip()


def follow(db, vault, whole=False):
    """The index as the vault is now, or, unless `whole`, as near to it as can be without a long wait. Returns how many
    notes are still to be read."""
    now = {rel: f'{changed}:{size}' for rel, (changed, size) in scan(vault).items()
           if not rel.startswith(NOT_INDEXED) and '/Jobs/' not in rel}
    if now != dict(db.execute('select path, signature from files')):
        try:
            left = _update(db, vault, now)
            while left and whole:
                left = _update(db, vault, now)
            return left
        except BaseException:
            db.rollback()
            raise
    return 0


_READING = threading.Lock()


def refresh(cfg):
    """Read every note that is not in the index yet."""
    with _READING:
        db = _open(cfg)
        try:
            follow(db, cfg.vault, whole=True)
        finally:
            db.close()


def _follow(cfg, db):
    """For a search: what changed is read now, a great many new notes in the background. While those are being read, here
    or in one of JARVIS's helper programs, a search uses what is in the index already."""
    if _READING.locked():
        return
    db.execute('pragma busy_timeout=1500')
    try:
        left = follow(db, cfg.vault)
    except sqlite3.OperationalError as problem:
        if 'locked' not in str(problem):
            raise
        return
    if left and not _READING.locked():
        threading.Thread(target=_quietly, args=(cfg,), name='notes-index', daemon=True).start()


def _quietly(cfg):
    try:
        refresh(cfg)
    except (OSError, sqlite3.Error):
        pass                                     # (the next search goes on from there)


def _deleted(cfg):
    """The notes of deleted chats: out of every search from the moment they are deleted, though they can still be brought back."""
    from jcc.chats import Chats
    return {f'Conversations/{cid}.md' for cid in Chats(cfg).deleted_ids()}


def purge(cfg):
    """Take what is gone from the vault out of the index file itself. A database keeps the words of a removed row in its
    free space, and a full-text index until its parts are merged: both are written anew."""
    if not (cfg.state_dir / FILE).is_file():
        return
    with _READING:
        db = _open(cfg)
        try:
            follow(db, cfg.vault, whole=True)
            db.execute("insert into passages(passages) values('optimize')")
            db.commit()
            db.execute('vacuum')
            db.execute('pragma wal_checkpoint(truncate)')
        finally:
            db.close()


def words_of(query):
    return [w for w in dict.fromkeys(re.findall(r'\w[\w-]{2,}|\d{2}', str(query).lower())) if w not in STOP][:12]


def passages(cfg, query, project=None, limit=3, allowed=None):
    """The best passage of each of the notes that match best: (note, passage). The words of a title count more than those
    of the text. `allowed(rel)`: whether a note may be used for this one search."""
    words = words_of(query)
    if not words:
        return []
    db = _open(cfg)
    try:
        _follow(cfg, db)
        expression = ' OR '.join('"' + w.replace('"', '') + '"' for w in words)
        where, args = (' and files.path like ? escape ?', [expression, 'Projects/' + re.sub(r'([\\%_])', r'\\\1', project) + '/%', '\\']) if project else ('', [expression])
        rows = db.execute('select files.path, passages.content from passages join files on files.id = passages.rowid/10000 '
                          'where passages match ?' + where + ' order by bm25(passages, 3.0, 1.0) limit 60', args)
        found, paths, deleted = [], set(), _deleted(cfg)
        for rel, content in rows:
            if rel in deleted or rel in paths or allowed and not allowed(rel):
                continue
            # Recheck privacy now, even when a cached file signature is unchanged.
            path = cfg.vault / rel
            if not path.is_file() or eligible(path, cfg.vault) is None:
                continue
            found.append((rel, content))
            paths.add(rel)
            if len(found) >= limit:
                break
        return found
    finally:
        db.close()


def around(content, words, size=900):
    """The part of a passage where the words are, rather than always its beginning."""
    if len(content) <= size:
        return content
    low = content.lower()
    at = min((low.find(w) for w in words if w in low), default=0)
    start = max(0, min(at - size // 4, len(content) - size))
    return content[start:start + size]


def search(cfg, query, project=None, limit=3):
    words = words_of(query)
    return [(rel, around(content, words)) for rel, content in passages(cfg, query, project, limit)]


def linking(cfg, rel, limit=50):
    """The notes that link to this one."""
    db = _open(cfg)
    try:
        _follow(cfg, db)
        deleted = _deleted(cfg)
        return [row[0] for row in db.execute('select distinct path from links join files on files.id = links.source where target=? and path<>? '
                                             'order by path limit ?', (link(rel), rel, limit)) if row[0] not in deleted]
    finally:
        db.close()


def recall(cfg, query, limit=6, allowed=None):
    """What the notes and earlier chats say about this, as short lines that name the note each comes from."""
    words = words_of(query)
    return '\n'.join('- [[' + rel.removesuffix('.md') + ']]: ' + ' '.join(around(content, words, 420).split())
                     for rel, content in passages(cfg, query, None, limit, allowed))
