import { randomUUID } from 'expo-crypto';
import { Directory, File, Paths } from 'expo-file-system';
import * as Secure from 'expo-secure-store';
import { openDatabaseSync } from 'expo-sqlite';
import { SERVICES, titleFrom } from './core/ai.ts';
import { Store } from './store.ts';

/** phone: held and answered here. computer: lives on the paired computer; what is here is a copy to read without it. */
export type Home = 'phone' | 'computer';
export type Chat = { id: string; home: Home; remote: string; title: string; updated: number; kept: number; project: string; parent: string; source: string; older: number };
export type Project = { key: string; name: string };
/** A chat as the computer lists it. */
export type Listed = { id: string; title: string; updated: number; project?: string; parent?: string; source?: string; older?: boolean };
export type Attached = { uri: string; name: string; mime: string; size: number };
/** The earlier message of the same chat that a message is a reply to. */
export type About = { role: 'user' | 'assistant'; text: string; n?: number; job?: string };
export type Message = { chat: string; n: number; role: 'user' | 'assistant'; text: string; at: number; status: string; by: string; files: Attached[]; job: string; about: About | null };
export type Job = { id: string; chat: string; text: string; files: Attached[]; at: number; problem: string; about: About | null };

/** The source of a chat whose messages are done in the owner's other apps. What came of them was read off screens that others wrote on,
 *  so such a chat stays on this phone: it is never given to the computer, whose JARVIS has tools. */
export const APPS = 'Your apps';

const db = openDatabaseSync('jarvis.db');
db.execSync(`
  PRAGMA journal_mode = WAL;
  PRAGMA secure_delete = ON;
  CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, home TEXT NOT NULL, remote TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, updated REAL NOT NULL, kept INTEGER NOT NULL DEFAULT 0);
  CREATE INDEX IF NOT EXISTS chats_updated ON chats (updated DESC);
  CREATE INDEX IF NOT EXISTS chats_remote ON chats (remote);
  CREATE TABLE IF NOT EXISTS messages (chat TEXT NOT NULL, n INTEGER NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL, at REAL NOT NULL, status TEXT NOT NULL DEFAULT '', by TEXT NOT NULL DEFAULT '', files TEXT NOT NULL DEFAULT '[]', job TEXT NOT NULL DEFAULT '', PRIMARY KEY (chat, n)) WITHOUT ROWID;
  CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, chat TEXT NOT NULL, text TEXT NOT NULL, files TEXT NOT NULL, at REAL NOT NULL, problem TEXT NOT NULL DEFAULT '');
  CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
`);

/** What each newer version of the app adds to the tables above, in order. Never change one that has been released: add another. */
const STEPS = [
  "ALTER TABLE messages ADD COLUMN about TEXT NOT NULL DEFAULT 'null'; ALTER TABLE jobs ADD COLUMN about TEXT NOT NULL DEFAULT 'null';",
  `ALTER TABLE chats ADD COLUMN project TEXT NOT NULL DEFAULT ''; ALTER TABLE chats ADD COLUMN parent TEXT NOT NULL DEFAULT ''; ALTER TABLE chats ADD COLUMN source TEXT NOT NULL DEFAULT '';
   ALTER TABLE chats ADD COLUMN older INTEGER NOT NULL DEFAULT 0; ALTER TABLE chats ADD COLUMN seen REAL NOT NULL DEFAULT 0;
   CREATE INDEX chats_project ON chats (project, updated DESC); CREATE TABLE projects (key TEXT PRIMARY KEY, name TEXT NOT NULL);`,
];
for (let at = db.getFirstSync<{ user_version: number }>('PRAGMA user_version')!.user_version; at < STEPS.length; at++)
  db.withTransactionSync(() => db.execSync(`${STEPS[at]} PRAGMA user_version = ${at + 1};`));

export const now = () => Date.now() / 1000;
export const fresh = () => randomUUID();

/** Counts up whenever saved chats, messages or jobs change, so that a screen reads them again. */
export const changes = new Store({ chats: 0, messages: {} as Record<string, number> });
const touched = (chat?: string) => changes.set(c => ({ chats: c.chats + 1, messages: chat ? { ...c.messages, [chat]: (c.messages[chat] ?? 0) + 1 } : c.messages }));

export const told = () => touched();

// ------------------------------------------------------------------ chats
const rowChat = 'SELECT id, home, remote, title, updated, kept, project, parent, source, older FROM chats';
/** Messages this phone wrote into a chat of the computer's while it was off are numbered from here, after all of the computer's own. */
export const AWAY = 1_000_000_000;
export const chats = {
  /** The recent chats, as the computer's own window lists them; a search looks through every chat there is. */
  list: (find = '', most = 400) => find.trim()
    ? db.getAllSync<Chat>(`${rowChat} WHERE title LIKE ? ESCAPE '\\' OR id IN (SELECT chat FROM messages WHERE text LIKE ? ESCAPE '\\') ORDER BY updated DESC LIMIT 100`, ...(() => { const like = `%${find.trim().replace(/[\\%_]/g, '\\$&')}%`; return [like, like]; })())
    : db.getAllSync<Chat>(`${rowChat} WHERE older = 0 AND parent = '' ORDER BY updated DESC LIMIT ?`, most),
  /** Archived, or brought in from another app and never used in JARVIS. */
  older: (most = 400) => db.getAllSync<Chat>(`${rowChat} WHERE older = 1 ORDER BY updated DESC LIMIT ?`, most),
  countOlder: () => db.getFirstSync<{ n: number }>('SELECT COUNT(*) AS n FROM chats WHERE older = 1')!.n,
  inProject: (project: string, most = 400) => db.getAllSync<Chat>(`${rowChat} WHERE project = ? AND older = 0 ORDER BY updated DESC LIMIT ?`, project, most),
  /** The newest of the computer's chats whose words are not here yet as they are now. */
  toFill: (most: number) => db.getAllSync<{ id: string }>("SELECT id FROM (SELECT id, seen, updated FROM chats WHERE home = 'computer' AND remote != '' AND older = 0 ORDER BY updated DESC LIMIT ?) WHERE seen < updated", most).map(r => r.id),
  filled(id: string, updated: number) { db.runSync('UPDATE chats SET seen = ? WHERE id = ?', updated, id); },
  get: (id: string) => db.getFirstSync<Chat>(`${rowChat} WHERE id = ?`, id),
  byRemote: (remote: string) => db.getFirstSync<Chat>(`${rowChat} WHERE remote = ?`, remote),
  add(home: Home, title: string, project = ''): Chat {
    const chat: Chat = { id: fresh(), home, remote: '', title, updated: now(), kept: 0, project, parent: '', source: '', older: 0 };
    db.runSync('INSERT INTO chats (id, home, title, updated, project) VALUES (?, ?, ?, ?, ?)', chat.id, home, title, chat.updated, project);
    touched();
    return chat;
  },
  change(id: string, to: Partial<Omit<Chat, 'id'>>) {
    const names = Object.keys(to) as (keyof typeof to)[];
    if (!names.length) return;
    db.runSync(`UPDATE chats SET ${names.map(n => `${n} = ?`).join(', ')} WHERE id = ?`, ...names.map(n => to[n]!), id);
    touched(id);
  },
  /** A chat deleted here whose copy stays on the computer: it does not come back from there, unless it is gone on with there later. */
  letGo(remote: string, gone = true) {
    if (gone) db.runSync('INSERT OR REPLACE INTO settings (name, value) VALUES (?, ?)', `letgo.${remote}`, String(now() + 120));      // (the copy may still be on its way, and the two clocks differ a little)
    else db.runSync('DELETE FROM settings WHERE name = ?', `letgo.${remote}`);
  },
  remove(id: string) {
    const chat = chats.get(id);
    if (chat?.home === 'phone' && chat.remote) chats.letGo(chat.remote);
    messages.list(id).forEach(m => m.files.forEach(dropFile));
    jobs.of(id).forEach(j => j.files.forEach(dropFile));
    db.withTransactionSync(() => { for (const t of ['messages', 'jobs']) db.runSync(`DELETE FROM ${t} WHERE chat = ?`, id); db.runSync('DELETE FROM chats WHERE id = ?', id); });
    touched(id);
  },
  /** This phone's chats with something the computer has not been given yet. */
  toKeep: () => db.getAllSync<{ id: string }>("SELECT c.id FROM chats c JOIN messages m ON m.chat = c.id AND m.status = 'done' AND m.text != '' WHERE c.home = 'phone' AND c.kept >= 0 GROUP BY c.id HAVING COUNT(*) > c.kept").map(r => r.id),
  remotes: () => db.getAllSync<{ remote: string }>("SELECT remote FROM chats WHERE home = 'computer' AND remote != ''").map(r => r.remote),
  /** Chats as the computer has them now. Chats kept from this phone are shown once, as this phone's own. */
  fromComputer(rows: Listed[], tell = true) {
    db.withTransactionSync(() => {
      const known = new Map(db.getAllSync<Chat>(`${rowChat} WHERE remote IN (${rows.map(() => '?').join(',')})`, ...rows.map(r => r.id)).map(c => [c.remote, c]));
      const letGo = new Map(db.getAllSync<{ name: string; value: string }>("SELECT name, value FROM settings WHERE name LIKE 'letgo.%'").map(r => [r.name.slice(6), Number(r.value)]));
      for (const row of rows) {
        if (letGo.has(row.id)) { if (row.updated <= letGo.get(row.id)!) continue; chats.letGo(row.id, false); }
        const had = known.get(row.id), id = had?.id ?? fresh();
        const to = { title: row.title, updated: row.updated, project: row.project ?? had?.project ?? '', parent: row.parent ?? had?.parent ?? '', source: row.source ?? had?.source ?? '', older: Number(row.older ?? had?.older ?? 0) };
        if (!had) db.runSync("INSERT INTO chats (id, home, remote, title, updated) VALUES (?, 'computer', ?, ?, ?)", id, row.id, row.title, row.updated);
        else if (had.home !== 'computer') { to.updated = Math.max(had.updated, row.updated); }
        if (!had || (Object.keys(to) as (keyof typeof to)[]).some(k => had[k] !== to[k]))
          db.runSync('UPDATE chats SET title = ?, updated = ?, project = ?, parent = ?, source = ?, older = ? WHERE id = ?', to.title, to.updated, to.project, to.parent, to.source, to.older, id);
      }
    });
    if (tell) touched();
  },
  /** Deleted on the computer, or marked private there: nothing of it stays here. What its owner wrote here since, and the
   *  computer has not had, is not lost: a message still waiting becomes the start of a new chat, and what was said on this
   *  phone alone becomes a chat of this phone's, never sent anywhere. Neither has a word of the old one. */
  gone(remotes: string[]) {
    for (const remote of remotes) {
      const c = chats.byRemote(remote);
      if (c?.home !== 'computer') continue;
      const away = messages.away(c.id);
      if (away.length) {
        const own = chats.add('phone', titleFrom(away[0].text));
        db.withTransactionSync(() => {
          db.runSync("UPDATE messages SET chat = ?, n = n - ?, about = 'null' WHERE chat = ? AND n >= ?", own.id, AWAY, c.id, AWAY);
          db.runSync('UPDATE chats SET kept = -1 WHERE id = ?', own.id);
        });
      }
      const [first] = jobs.of(c.id);
      if (!first) { chats.remove(c.id); continue; }
      db.withTransactionSync(() => {
        db.runSync('DELETE FROM messages WHERE chat = ?', c.id);
        db.runSync("UPDATE jobs SET about = 'null' WHERE chat = ?", c.id);
        db.runSync("UPDATE chats SET remote = '', project = '', seen = 0, title = ? WHERE id = ?", titleFrom(first.text), c.id);
      });
      touched(c.id);
    }
  },
};

// ------------------------------------------------------------------ messages
const folder = new Directory(Paths.document, 'sent');
/** (The app's own folder moves when an iPhone updates the app, so a file is found by its name.) */
const filesOf = (saved: string): Attached[] => (JSON.parse(saved) as Attached[]).map(f => ({ ...f, uri: new File(folder, f.uri.split('/').pop()!).uri }));
type Row = Omit<Message, 'files' | 'about'> & { files: string; about: string };
const read = (r: Row): Message => ({ ...r, files: filesOf(r.files), about: JSON.parse(r.about) });
export const messages = {
  list: (chat: string) => db.getAllSync<Row>('SELECT * FROM messages WHERE chat = ? ORDER BY n', chat).map(read),
  add(chat: string, m: { role: Message['role']; text: string; status?: string; by?: string; files?: Attached[]; about?: About | null }): number {
    const away = chats.get(chat)?.home === 'computer';       // (said here while the computer is off: it gets a number of its own to be sent under)
    const n = Math.max(away ? AWAY : 0, (db.getFirstSync<{ n: number | null }>('SELECT MAX(n) AS n FROM messages WHERE chat = ?', chat)?.n ?? -1) + 1);
    db.runSync('INSERT INTO messages (chat, n, role, text, at, status, by, files, about, job) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', chat, n, m.role, m.text, now(), m.status ?? 'done', m.by ?? '', JSON.stringify(m.files ?? []), JSON.stringify(m.about ?? null), away ? fresh() : '');
    db.runSync('UPDATE chats SET updated = ?, older = 0 WHERE id = ?', now(), chat);
    touched(chat);
    return n;
  },
  dropFrom(chat: string, n: number) { db.runSync('DELETE FROM messages WHERE chat = ? AND n >= ?', chat, n); touched(chat); },
  /** What was said on this phone in a chat of the computer's, that the computer has not had yet. */
  away: (chat: string) => db.getAllSync<Row>('SELECT * FROM messages WHERE chat = ? AND n >= ? ORDER BY n', chat, AWAY).map(read),
  chatsAway: () => db.getAllSync<{ chat: string }>('SELECT DISTINCT chat FROM messages WHERE n >= ?', AWAY).map(r => r.chat),
  handedOver(chat: string, sent: Message[]) {
    for (const m of sent) { db.runSync('DELETE FROM messages WHERE chat = ? AND n = ? AND job = ?', chat, m.n, m.job); m.files.forEach(dropFile); }
    touched(chat);
  },
  /** A stretch of a chat as the computer has it now, from its message number `from`; `end`: nothing comes after it. */
  fromComputer(chat: string, from: number, rows: { role: string; text: string; at: number; status: string; model: string; id: string; about?: About }[], end: boolean) {
    db.withTransactionSync(() => {
      if (end) db.runSync('DELETE FROM messages WHERE chat = ? AND n >= ? AND n < ?', chat, from + rows.length, AWAY);
      rows.forEach((m, i) => db.runSync('INSERT OR REPLACE INTO messages (chat, n, role, text, at, status, by, job, about) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', chat, from + i, m.role, m.text, m.at, m.status, m.model, m.id, JSON.stringify(m.about ?? null)));
    });
    touched(chat);
  },
};

export const projects = {
  list: () => db.getAllSync<Project>('SELECT key, name FROM projects ORDER BY name COLLATE NOCASE'),
  name: (key: string) => db.getFirstSync<Project>('SELECT key, name FROM projects WHERE key = ?', key)?.name ?? key,
  fromComputer(all: Project[]) {
    if (JSON.stringify([...all].sort((a, b) => (a.key < b.key ? -1 : 1))) === JSON.stringify(projects.list().sort((a, b) => (a.key < b.key ? -1 : 1)))) return;
    db.withTransactionSync(() => { db.runSync('DELETE FROM projects'); for (const p of all) db.runSync('INSERT OR REPLACE INTO projects (key, name) VALUES (?, ?)', p.key, p.name); });
    touched();
  },
};

// ------------------------------------------------------------------ work waiting for the computer
type JobRow = Omit<Job, 'files' | 'about'> & { files: string; about: string };
const readJob = (r: JobRow): Job => ({ ...r, files: filesOf(r.files), about: JSON.parse(r.about) });
export const jobs = {
  all: () => db.getAllSync<JobRow>('SELECT * FROM jobs ORDER BY at').map(readJob),
  of: (chat: string) => db.getAllSync<JobRow>('SELECT * FROM jobs WHERE chat = ? ORDER BY at', chat).map(readJob),
  add(chat: string, text: string, files: Attached[], about: About | null = null): Job {
    const job: Job = { id: fresh(), chat, text, files, at: now(), problem: '', about };
    db.runSync('INSERT INTO jobs (id, chat, text, files, at, about) VALUES (?, ?, ?, ?, ?, ?)', job.id, chat, text, JSON.stringify(files), job.at, JSON.stringify(about));
    db.runSync('UPDATE chats SET updated = ?, older = 0 WHERE id = ?', job.at, chat);
    touched(chat);
    return job;
  },
  problem(job: Job, text: string) { db.runSync('UPDATE jobs SET problem = ? WHERE id = ?', text, job.id); touched(job.chat); },
  done(job: Job) { db.runSync('DELETE FROM jobs WHERE id = ?', job.id); job.files.forEach(dropFile); touched(job.chat); },
};

// ------------------------------------------------------------------ files that go with a message
/** A picked file belongs to the picker and may vanish: this keeps the app's own copy until it is no longer needed. */
export function keepFile(from: { uri: string; name: string; mime: string }): Attached {
  if (!folder.exists) folder.create({ intermediates: true });
  const end = /\.[A-Za-z0-9]{1,8}$/.exec(from.name)?.[0] ?? '';
  const to = new File(folder, fresh() + end);
  new File(from.uri).copySync(to);
  return { uri: to.uri, name: from.name, mime: from.mime, size: to.size ?? 0 };
}
export function dropFile(file: Attached) { try { const f = new File(file.uri); if (f.exists) f.delete(); } catch { /* already gone */ } }

// ------------------------------------------------------------------ settings
export type Settings = {
  theme: 'system' | 'dark' | 'light'; ai: string; models: Record<string, string>; voice: string; rate: number; lock: boolean; keep: boolean; started: boolean; place: Home; about: string; link: string; removed: string; marks: string[];
};
const plain: Settings = { theme: 'system', ai: '', models: {}, voice: '', rate: 1, lock: false, keep: true, started: false, place: 'computer', about: '', link: '', removed: '', marks: [] };
const saved = Object.fromEntries(db.getAllSync<{ name: string; value: string }>('SELECT name, value FROM settings').map(r => [r.name, JSON.parse(r.value)]));
export const settings = new Store<Settings>({ ...plain, ...saved });
export function setSetting(change: Partial<Settings>) {
  for (const [name, value] of Object.entries(change)) db.runSync('INSERT OR REPLACE INTO settings (name, value) VALUES (?, ?)', name, JSON.stringify(value));
  settings.set(change);
}

// ------------------------------------------------------------------ secrets: only ever in this phone's own secure store
const only = { keychainAccessible: Secure.WHEN_UNLOCKED_THIS_DEVICE_ONLY };
export const secret = {
  get: (name: string) => { try { return Secure.getItem(name, only); } catch { return null; } },
  set: (name: string, value: string) => Secure.setItem(name, value, only),
  drop: (name: string) => Secure.deleteItemAsync(name, only).catch(() => {}),
};

/** An AI key: typed in here, or handed over by the computer (and taken back with the pairing). */
export type Key = { id: string; own: boolean; model: string };
const readKeys = (): Key[] => SERVICES.flatMap(s => { const got = secret.get('ai.' + s.id); return got ? [{ id: s.id, own: JSON.parse(got).own === true, model: String(JSON.parse(got).model ?? '') }] : []; });
export const keys = new Store({ list: readKeys() });
export const keyOf = (id: string): string => { const got = secret.get('ai.' + id); return got ? String(JSON.parse(got).key) : ''; };
export function setKey(id: string, key: string, own: boolean, model = '') { secret.set('ai.' + id, JSON.stringify({ key, own, model })); keys.set({ list: readKeys() }); }
export async function dropKey(id: string) { await secret.drop('ai.' + id); keys.set({ list: readKeys() }); }

export function forgetComputer() {
  db.withTransactionSync(() => {
    db.runSync("DELETE FROM messages WHERE chat IN (SELECT id FROM chats WHERE home = 'computer')");
    db.runSync('DELETE FROM jobs');
    db.runSync("DELETE FROM chats WHERE home = 'computer'");
    db.runSync("DELETE FROM settings WHERE name LIKE 'letgo.%'");
    db.runSync("UPDATE chats SET remote = '', kept = MIN(kept, 0), project = '', older = 0 WHERE home = 'phone'");
    db.runSync('DELETE FROM projects');
  });
  db.execSync('PRAGMA wal_checkpoint(TRUNCATE)');
  touched();
}
export function eraseChats() {
  for (const c of db.getAllSync<Chat>(`${rowChat} WHERE home = 'phone'`)) chats.remove(c.id);
  db.execSync('PRAGMA wal_checkpoint(TRUNCATE)');
}
