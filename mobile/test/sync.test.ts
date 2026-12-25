import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { test } from 'node:test';
import './stand-in.ts';

// ------------------------------------------------------------------ an app that was installed before, with something in it
const db = new DatabaseSync(':memory:');
(globalThis as any).db = db;
db.exec(`
  CREATE TABLE chats (id TEXT PRIMARY KEY, home TEXT NOT NULL, remote TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, updated REAL NOT NULL, kept INTEGER NOT NULL DEFAULT 0);
  CREATE TABLE messages (chat TEXT NOT NULL, n INTEGER NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL, at REAL NOT NULL, status TEXT NOT NULL DEFAULT '', by TEXT NOT NULL DEFAULT '', files TEXT NOT NULL DEFAULT '[]', job TEXT NOT NULL DEFAULT '', PRIMARY KEY (chat, n)) WITHOUT ROWID;
  CREATE TABLE jobs (id TEXT PRIMARY KEY, chat TEXT NOT NULL, text TEXT NOT NULL, files TEXT NOT NULL, at REAL NOT NULL, problem TEXT NOT NULL DEFAULT '');
  INSERT INTO chats (id, home, title, updated) VALUES ('old-chat', 'phone', 'From the first version', 5);
  INSERT INTO messages (chat, n, role, text, at, status) VALUES ('old-chat', 0, 'user', 'Still here', 5, 'done');
`);

// ------------------------------------------------------------------ a computer that keeps chats the way jcc/phone_link.py does
type Line = { role: string; text: string; phone_id?: string };
type Far = { id: string; title: string; updated: number; project: string; parent: string; source: string; older: boolean; messages: Line[] };
const far = { chats: new Map<string, Far>(), projects: [{ key: 'trip', name: 'Trip' }], asked: [] as any[], loseReply: '', on: true };
const add = (id: string, more: Partial<Far> = {}) => far.chats.set(id, { id, title: `Chat ${id}`, updated: 1000 + far.chats.size, project: '', parent: '', source: '', older: false, messages: [{ role: 'user', text: `Hello from ${id}` }], ...more });
const row = ({ messages: _, ...c }: Far) => c;
const known = (id: string) => { const c = far.chats.get(id); if (!c) throw { error: 'gone', text: 'That chat is not on your computer any more.' }; return c; };
const answers: Record<string, (q: any) => any[]> = {
  hello: () => [{ name: 'Test computer', where: '', level: 'chat' }], facts: () => [{ facts: '' }], keys: () => [{ keys: [] }],
  gone: q => [{ gone: q.ids.filter((i: string) => !far.chats.has(i)) }],
  chats: q => [{ chats: [...far.chats.values()].filter(c => !c.older && !c.parent).sort((a, b) => b.updated - a.updated).slice(0, q.most).map(row) }],
  list: q => {
    const parts = Array.from({ length: 4 }, (_, i) => [...far.chats.values()].filter(c => c.id.charCodeAt(0) % 4 === i).map(row));
    return [{ projects: far.projects }, ...parts.map((chats, part) => ({ part, mark: JSON.stringify(chats), chats })).filter(p => q.have[p.part] !== p.mark)];
  },
  chat: q => { const c = known(q.id); return [{ title: c.title, from: 0, messages: c.messages.map(m => ({ role: m.role, text: m.text, at: 1, status: 'done', model: '', id: '' })) }]; },
  change: q => { const c = known(q.chat); if (q.title) c.title = q.title; if (q.archived !== undefined) c.older = q.archived; return [{ title: c.title, archived: c.older }]; },
  keep: q => {
    const c = known(q.chat), had = new Set(c.messages.map(m => m.phone_id));
    const fresh = q.messages.filter((m: any) => !had.has(m.id));
    c.messages.push(...fresh.map((m: any) => ({ role: m.role, text: m.text, phone_id: m.id })));
    return [{ chat: c.id, added: fresh.length }];
  },
  say: q => { const c = q.chat ? known(q.chat) : (add('new-one', { title: 'New', project: q.project ?? '', messages: [] }), known('new-one')); c.messages.push({ role: 'user', text: q.text }); return [{ chat: c.id, receipt: 'r1' }]; },
};
let line: (e: { req: string; line: string }) => void, hangUp: () => void = () => {}, watching = '';
(globalThis as any).link = {
  addListener: (_: string, to: typeof line) => { line = to; }, open: async () => '', path: async () => 'direct', close: async () => {}, cancel: async () => {},
  async ask(req: string, _to: string, _where: string, header: string) {
    if (!far.on) throw new Error('unreachable');
    const q = JSON.parse(header);
    if (q.op === 'watch') { watching = req; line({ req, line: JSON.stringify({ k: 'open', run: 'a', at: 0, busy: [], asks: [] }) }); await new Promise<void>((_, no) => { hangUp = () => no(new Error('off')); }); return; }
    far.asked.push(q);
    let rows: any[];
    try { rows = answers[q.op](q); } catch (e) { rows = [e]; }
    if (far.loseReply === q.op && q.chat) { far.loseReply = ''; throw new Error('cut off'); }
    rows.forEach(r => line({ req, line: JSON.stringify(r) })); line({ req, line: '' });
  },
};

const secure = await import('expo-secure-store' as string);
secure.setItem('computer', JSON.stringify({ computer: 'c'.repeat(64), name: 'Test computer', where: '', level: 'chat' }));
secure.setItem('phone-key', 'ab'.repeat(32));
const { AWAY, chats, jobs, messages, projects, settings } = await import('../src/data.ts');
const { change, computer, connect, refresh } = await import('../src/computer.ts');

const settle = () => new Promise(r => setTimeout(r, 400));
async function on() { far.on = true; far.asked = []; connect(true); await settle(); assert.equal(computer.now.status, 'on', computer.now.problem); }
async function off() { far.on = false; hangUp(); await settle(); assert.equal(computer.now.status, 'off'); }
const words = (chat: string) => messages.list(chat).map(m => m.text);

test('an app from before gets everything new, and keeps what it had', () => {
  assert.deepEqual(chats.list().map(c => c.title), ['From the first version']);
  assert.deepEqual(words('old-chat'), ['Still here']);
});

test('every chat and project comes, each in its place, and the second time only what changed', async () => {
  for (let i = 0; i < 700; i++) add(`${'abcd'[i % 4]}${i}`, { older: i % 2 === 1 });
  add('in-trip', { project: 'trip' }); add('child', { parent: 'a0' });
  await on();
  assert.equal(chats.remotes().length, 702);
  assert.equal(chats.countOlder(), 350);
  assert.deepEqual(projects.list().map(p => ({ ...p })), [{ key: 'trip', name: 'Trip' }]);
  assert.deepEqual(chats.inProject('trip').map(c => c.remote), ['in-trip']);
  assert.ok(!chats.list().some(c => c.remote === 'child' || c.older));
  assert.ok(chats.toFill(100).length === 0, 'the newest can be read with the computer off');
  const marks = settings.now.marks;
  known('a4').title = 'Renamed there';
  await refresh();
  assert.equal(chats.byRemote('a4')!.title, 'Renamed there');
  assert.equal(settings.now.marks.filter((m, i) => m !== marks[i]).length, 1);
});

test('what was said on both sides while apart ends up once in the same chat, also when the reply was lost', async () => {
  const id = chats.byRemote('in-trip')!.id;
  await off();
  messages.add(id, { role: 'user', text: 'Said on the phone' });
  messages.add(id, { role: 'assistant', text: 'Answered on the phone' });
  assert.deepEqual(messages.away(id).map(m => m.n), [AWAY, AWAY + 1]);
  known('in-trip').messages.push({ role: 'user', text: 'Said at the computer' });
  far.loseReply = 'keep';
  await on();
  assert.equal(messages.away(id).length, 2, 'not confirmed, so still kept here');
  await off(); await on();
  const all = ['Hello from in-trip', 'Said at the computer', 'Said on the phone', 'Answered on the phone'];
  assert.deepEqual(known('in-trip').messages.map(m => m.text), all);
  assert.deepEqual(words(id), all);
  assert.equal(messages.away(id).length, 0);
});

test('a message that waits goes after what was said meanwhile', async () => {
  const c = chats.byRemote('a0')!;
  await off();
  messages.add(c.id, { role: 'user', text: 'First' });
  jobs.add(c.id, 'Second', []);
  await on(); await settle();
  assert.deepEqual(known('a0').messages.map(m => m.text), ['Hello from a0', 'First', 'Second']);
  assert.equal(jobs.of(c.id).length, 0);
});

test('a chat deleted there goes from here, and only the owner\'s own words from this phone stay', async () => {
  const id = chats.byRemote('a8')!.id;
  await off();
  messages.add(id, { role: 'user', text: 'My own question' });
  far.chats.delete('a8');
  await on();
  assert.equal(chats.byRemote('a8'), null);
  assert.equal(chats.get(id), null);
  const own = chats.list('My own question');
  assert.equal(own.length, 1);
  assert.deepEqual([own[0].home, own[0].remote, own[0].project], ['phone', '', '']);
  assert.deepEqual(words(own[0].id), ['My own question']);
  assert.equal(chats.list('Hello from a8').length, 0);
  assert.ok(!far.asked.some(q => q.op === 'keep' && JSON.stringify(q).includes('My own question')), 'never sent anywhere');
});

test('a chat deleted here does not come back from its copy there, until it is gone on with there', async () => {
  const chat = chats.add('phone', 'Let go'); chats.change(chat.id, { remote: 'copy', kept: 1 });
  add('copy', { title: 'Let go', updated: 5 });
  chats.remove(chat.id);
  await refresh();
  assert.equal(chats.byRemote('copy'), null);
  known('copy').updated = Date.now() / 1000 + 600; known('copy').title = 'Gone on with';
  await refresh();
  assert.equal(chats.byRemote('copy')!.title, 'Gone on with');
});

test('a new name shows at once, and goes back when the computer cannot take it', async () => {
  const c = chats.byRemote('b1') ?? chats.byRemote('a12')!;
  const doing = change(c, { title: 'My name' });
  assert.equal(chats.get(c.id)!.title, 'My name');
  await doing;
  assert.equal(known(c.remote).title, 'My name');
  await off();
  await assert.rejects(change(chats.get(c.id)!, { title: 'Another' }));
  assert.equal(chats.get(c.id)!.title, 'My name');
  await on();
  await change(chats.get(c.id)!, { archived: true });
  assert.equal(chats.get(c.id)!.older, 1);
  assert.equal(known(c.remote).older, true);
});

test('a chat started in a project while the computer was off begins in it there', async () => {
  await off();
  const c = chats.add('computer', 'Packing', 'trip');
  jobs.add(c.id, 'What do I pack?', []);
  await on(); await settle();
  assert.equal(known('new-one').project, 'trip');
  assert.equal(chats.byRemote('new-one')!.id, c.id);
  await off();
});
test.after(() => setTimeout(() => process.exit(), 50));
