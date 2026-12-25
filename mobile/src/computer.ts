import { getRandomBytes } from 'expo-crypto';
import * as Device from 'expo-constants';
import { AppState, Platform } from 'react-native';
import link from '../modules/jarvis-link/src/index.ts';
import { clock, service } from './core/ai.ts';
import type { PairCode } from './core/pair.ts';
import { chats, dropKey, forgetComputer, jobs, keys, messages, projects, secret, setKey, setSetting, settings, told, type Chat, type Job } from './data.ts';
import { Store } from './store.ts';
import { DEVICE } from './device.ts';

/** The paired computer. Kept in the phone's secure store: its key is where it is, and this phone's own key is who asks. */
export type Paired = { computer: string; name: string; where: string; level: string };
export type Ask = { id: string; chat: string; question: string; detail: string; yes: string; no: string; why: string; can: boolean; shown: string };
export type Live = { turn: string; text: string; step: string };
type State = {
  paired: Paired | null; status: 'off' | 'connecting' | 'on'; path: '' | 'direct' | 'relay'; problem: string;
  asks: Ask[]; live: Record<string, Live>; busy: string[]; jarvis: string; caps: string[];
};

const readPaired = (): Paired | null => { try { return JSON.parse(secret.get('computer') ?? 'null'); } catch { return null; } };
export const computer = new Store<State>({ paired: readPaired(), status: 'off', path: '', problem: '', asks: [], live: {}, busy: [], jarvis: '', caps: [] });

/** What the computer said no to, in its own words. */
export class Said extends Error { code: string; constructor(code: string, text: string) { super(text); this.code = code; } }

const hex = (b: Uint8Array) => Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
const bytes = (h: string) => Uint8Array.from(h.match(/../g) ?? [], x => parseInt(x, 16));
/** Who this phone is. While it is paired a key that cannot be read is an error, never a reason to become someone else. */
let mine = '';
function me(): Uint8Array {
  if (!mine) {
    const key = secret.get('phone-key');
    if (key && /^[0-9a-f]{64}$/.test(key)) mine = key;
    else if (computer.now.paired) throw new Error(`This ${DEVICE} could not read its own key. Unlock it and try again.`);
    else { mine = hex(getRandomBytes(32)); secret.set('phone-key', mine); }
  }
  return bytes(mine);
}
export const phoneName = () => (Device.default.deviceName || (Platform.OS === 'ios' ? (DEVICE === 'phone' ? 'iPhone' : DEVICE) : `Android ${DEVICE}`)).slice(0, 60);

// ------------------------------------------------------------------ one request, answered line by line
let count = 0;
const waiting = new Map<string, (line: string) => void>();
link?.addListener('onLine', e => waiting.get(e.req)?.(e.line));

type Going = { done: Promise<void>; cancel: () => void };
function request(to: { computer: string; where: string }, body: object, files: string[], each: (row: any) => void): Going {
  if (!link) return { done: Promise.reject(new Error('This build of the app cannot reach a computer.')), cancel: () => {} };
  const req = `r${++count}`;
  let problem: Said | null = null;
  let over: () => void = () => {};
  const ended = new Promise<void>(r => { over = r; });
  waiting.set(req, line => {
    if (!line) return over();
    let row: any;
    try { row = JSON.parse(line); } catch { return; }
    if (row.error) problem = new Said(String(row.error), String(row.text || 'That did not work on your computer.'));
    else each(row);
  });
  const done = (async () => {
    try {
      await link!.open(me());
      await link!.ask(req, to.computer, to.where, JSON.stringify(body), files);
      await Promise.race([ended, new Promise(r => setTimeout(r, 400))]);
    } catch { if (!problem) throw new Error('Your computer could not be reached.'); }      // (the link's own words help nobody)
    finally { waiting.delete(req); }
    if (problem) throw problem;
  })();
  return { done, cancel: () => { link!.cancel(req).catch(() => {}); } };
}

/** A computer that lost its power says no goodbye, and the link itself needs half a minute to notice. So when an answer is slow,
 *  one small question is asked beside it; without an answer to that either the link is dropped, and whatever waits is kept. */
let testing = false;
async function alive(paired: Paired) {
  if (testing || computer.now.status !== 'on') return;
  testing = true;
  let heard = false;
  const small = request(paired, { v: 1, op: 'hello', name: phoneName() }, [], () => { heard = true; });
  await Promise.race([small.done.catch(() => {}), new Promise(r => setTimeout(r, 4000))]);
  testing = false;
  if (!heard && computer.now.status === 'on' && computer.now.paired?.computer === paired.computer) link?.close().catch(() => {});
}

/** Asks the paired computer for one thing. */
async function ask<T = any>(op: string, body: object = {}, files: string[] = []): Promise<T> {
  const paired = computer.now.paired;
  if (!paired) throw new Error('No computer is connected.');
  let got: any = null;
  const slow = files.length ? undefined : setTimeout(() => { if (!got) alive(paired).catch(() => {}); }, 4000);      // (files take their time)
  try { await request(paired, { v: 1, op, ...body }, files, row => { got = row; }).done; }
  catch (problem) { if (problem instanceof Said && problem.code === 'not_paired' && computer.now.paired?.computer === paired.computer) await forgotten(true); throw problem; }
  finally { clearTimeout(slow); }
  if (!got) throw new Error('Your computer did not answer.');
  return got as T;
}

// ------------------------------------------------------------------ pairing
export function pair(code: PairCode, waits: (match: string) => void): Going {
  let hello: any = null;
  let given = false;
  const going = request({ computer: code.computer, where: '' }, { v: 1, op: 'pair', code: code.code, name: phoneName() }, [], row => {
    if (row.match) waits(String(row.match));
    if (row.state === 'paired') hello = row;
  });
  const done = going.done.catch(problem => {               // (it hangs up on a phone it does not know when no code is open)
    throw problem instanceof Said ? problem : new Error('Your computer did not take that code. Check that it is on, show a new code there and scan it.');
  }).then(async () => {
    if (given) return;
    if (!hello) throw new Error('Your computer did not answer.');
    if (computer.now.paired && computer.now.paired.computer !== code.computer) await forgotten(false);
    remember({ computer: code.computer, name: String(hello.name || 'Your computer'), where: String(hello.where || ''), level: String(hello.level || 'chat') });
    setSetting({ removed: '' });
    connect();
  });
  return { done, cancel: () => { given = true; going.cancel(); } };
}

function remember(paired: Paired) {
  const had = computer.now.paired;
  if (had && JSON.stringify(had) === JSON.stringify(paired)) return;
  secret.set('computer', JSON.stringify(paired));
  computer.set({ paired });
}

/** The pairing is over: the copy of the computer's chats, what waits for it and the keys it handed over go too. */
async function forgotten(byComputer: boolean) {
  const name = computer.now.paired?.name ?? '';
  mine = '';
  watching?.cancel(); watching = null;
  computer.set({ paired: null, status: 'off', path: '', problem: '', asks: [], live: {}, busy: [], caps: [] });
  await Promise.all([secret.drop('computer'), secret.drop('phone-key'), ...keys.now.list.filter(k => !k.own).map(k => dropKey(k.id))]);
  forgetComputer();
  setSetting({ about: '', marks: [], removed: byComputer ? name : '' });
  link?.close().catch(() => {});
}

export async function disconnect() {
  try { await Promise.race([ask('leave'), new Promise((_, no) => setTimeout(no, 5000))]); } catch { /* it is off: it drops this phone when its owner removes it there */ }
  if (computer.now.paired) await forgotten(false);
}

// ------------------------------------------------------------------ staying connected while the app is open
let watching: Going | null = null;
let again: ReturnType<typeof setTimeout> | undefined;
let tries = 0;
let place = { run: '', at: -1 };
let open = AppState.currentState !== 'background';

export function connect(soon = false) {
  clearTimeout(again);
  if (soon) tries = 0;
  if (!computer.now.paired || watching || !open || !link) return;
  computer.set({ status: 'connecting' });
  const mine = watching = request(computer.now.paired, { v: 1, op: 'watch', ...place }, [], row => { if (watching === mine) event(row); });
  mine.done.then(() => null, problem => problem).then(async problem => {
    if (watching !== mine) return;
    watching = null;
    computer.set({ status: 'off', path: '', live: {}, busy: [], asks: [], problem: problem instanceof Error ? problem.message : '' });
    if (problem instanceof Said && problem.code === 'not_paired') return forgotten(true);
    if (open) again = setTimeout(connect, Math.min(60_000, 2000 * 2 ** Math.min(tries++, 5)));
  });
}

function away() {                                           // (the phone stops the link soon after anyway: a clean goodbye)
  open = false; clearTimeout(again);
  const had = watching; watching = null; had?.cancel();
  link?.close().catch(() => {});
  computer.set({ status: 'off', path: '', live: {}, busy: [] });
}
AppState.addEventListener('change', state => {
  if (state === 'active') { open = true; connect(true); }
  if (state === 'background' && !held) away();
});

let held = 0;
/** While JARVIS works in the owner's other apps it is behind them itself, and the link stays open. Gives what lets go of it. */
function hold() {
  let mine = true; held++;
  return () => { if (mine) { mine = false; if (!--held && AppState.currentState === 'background') away(); } };
}
/** Connected and known, or not after a while. */
async function reached(wait: boolean): Promise<boolean> {
  if (!computer.now.paired) return false;
  const is = () => computer.now.status === 'on' && computer.now.caps.length > 0;
  if (is()) return true;
  if (!wait && computer.now.status === 'off') return false;
  connect(true);
  return new Promise(r => {
    const over = (yes: boolean) => { clearTimeout(late); off(); r(yes); };
    const late = setTimeout(() => over(false), 8000), off = computer.watch(() => { if (is()) over(true); });
  });
}

let closing: Promise<unknown> = Promise.resolve();         // (the goodbye of the task before: it would end the first question of the next one)
export type Mind = { name: string; next: (body: object) => Promise<unknown>; over: () => void };
/** The Claude or ChatGPT on the computer, asked for one step at a time, or null when it cannot be: the computer is off, or its JARVIS is
 *  older than this. Which one it is, is settled before the task begins and does not change in the middle. wait: nothing else can do it, so a computer that seems off is tried once more. */
export async function mindThere(wait: boolean): Promise<Mind | null> {
  if (!(await reached(wait)) || !computer.now.caps.includes('hands')) return null;
  const letGo = hold();
  try {
    await closing;
    const who = await ask('hands', { do: 'who' });
    return { name: String(who.name || 'The AI'), next: async body => (await ask('hands', { do: 'step', ai: who.ai, ...body })).step, over: () => {
      let off = () => {};
      closing = Promise.race([ask('hands', { do: 'over' }), new Promise<void>(r => { off = clock.after(5000, r); })]).catch(() => {}).finally(() => { off(); letGo(); });      // (an answer that never comes does not hold the link open)
    } };
  } catch (problem) { letGo(); throw problem; }
}

const without = <T,>(from: Record<string, T>, key: string) => { const { [key]: _, ...rest } = from; return rest; };

function event(e: any) {
  if (typeof e.at === 'number') place = { run: e.run ?? place.run, at: e.at };
  if (e.k === 'open') {
    tries = 0;
    computer.set({ status: 'on', problem: '', busy: e.busy ?? [], asks: e.asks ?? [], live: {} });
    link?.path().then(path => computer.set({ path })).catch(() => {});
    setTimeout(() => link?.path().then(path => computer.set({ path })).catch(() => {}), 4000);
    arrived();
  } else if (e.k === 'start') computer.set(c => ({ busy: [...new Set([...c.busy, e.chat])], live: { ...c.live, [e.chat]: { turn: e.turn, text: '', step: '' } } }));
  else if (e.k === 'text' || e.k === 'step') computer.set(c => {
    const had = c.live[e.chat] ?? { turn: e.turn, text: '', step: '' };
    return { live: { ...c.live, [e.chat]: e.k === 'text' ? { ...had, text: had.text + e.t, step: '' } : { ...had, step: e.t } } };
  });
  else if (e.k === 'done') {
    const known = chats.byRemote(e.chat);
    const over = () => computer.set(c => ({ busy: c.busy.filter(b => b !== e.chat), live: without(c.live, e.chat) }));
    (known ? load(known.id) : refresh()).catch(() => {}).then(over);
    flush();
    carryAll();
  } else if (e.k === 'ask') computer.set(c => ({ asks: [...c.asks.filter(a => a.id !== e.id), e] }));
  else if (e.k === 'answered') computer.set(c => ({ asks: c.asks.filter(a => a.id !== e.id) }));
}

/** Just connected: who we are, the keys and facts for when it is off, its chats, and everything that waited. */
async function arrived() {
  try {
    const hello = await ask('hello', { name: phoneName() });
    const paired = computer.now.paired;
    if (!paired) return;
    remember({ ...paired, name: String(hello.name || paired.name), where: String(hello.where || ''), level: String(hello.level || 'chat') });
    computer.set({ jarvis: String(hello.jarvis || ''), caps: Array.isArray(hello.caps) ? hello.caps.map(String) : [] });
    await forgetGone().catch(() => {});                       // (before anything is sent: nothing goes to a chat that was deleted there)
    await Promise.all([lists(), flush(), handed(), keepAll(), carryAll(), ask('facts').then(f => { if (f.facts !== settings.now.about) setSetting({ about: String(f.facts || '') }); })]);
  } catch { /* the next connection tries again */ }
}

async function handed() {
  const got: { id: string; key: string; model: string }[] = (await ask('keys')).keys ?? [];
  const mine = new Map(keys.now.list.map(k => [k.id, k]));
  for (const k of got) if (service(k.id) && k.key && !mine.get(k.id)?.own) setKey(k.id, k.key, false, k.model);
  for (const k of keys.now.list) if (!k.own && !got.some(g => g.id === k.id)) await dropKey(k.id);
}

async function forgetGone() {
  const held = chats.remotes();
  if (held.length) chats.gone((await ask('gone', { ids: held })).gone);
}
export async function refresh() { await forgetGone(); await lists(); }      // (first what may not be here goes, then anything else comes)
let freshAt = 0;
/** The list as it is on the computer now, asked for while it is looked at. Only what changed is sent. */
export function freshen() {
  if (computer.now.status !== 'on' || Date.now() - freshAt < 4000) return;
  freshAt = Date.now();
  forgetGone().then(everything).catch(() => {});
}
async function lists() {
  chats.fromComputer((await ask('chats', { most: 200 })).chats);           // (the newest at once; all the others follow)
  await everything();
  fill().catch(() => {});
}

/** The whole list, in parts: only those that changed since the last time are sent. */
async function everything() {
  const paired = computer.now.paired;
  if (!paired) return;
  const marks = [...settings.now.marks];
  let got = 0;
  try {
    await request(paired, { v: 1, op: 'list', have: marks }, [], row => {
      if (row.projects) return projects.fromComputer(row.projects);
      if (typeof row.part !== 'number') return;
      for (let i = 0; i < row.chats.length; i += 200) chats.fromComputer(row.chats.slice(i, i + 200), false);
      marks[row.part] = row.mark;
      if (++got % 8 === 0) told();
    }).done;
  } catch (problem) { if (!(problem instanceof Said && problem.code === 'unknown')) throw problem; }      // (an older JARVIS: only the newest)
  finally { if (got && computer.now.paired) { setSetting({ marks: Array.from(marks, m => m ?? '') }); told(); } }
}

let filling = false;
/** The words of the newest chats, so that they can be read and carried on with the computer off. */
async function fill() {
  if (filling) return;
  filling = true;
  try { for (const id of chats.toFill(100)) { if (computer.now.status !== 'on') break; await load(id).catch(() => {}); } }
  finally { filling = false; }
}

/** The newest part of a computer's chat, or the part before what is already here. */
export async function load(id: string, older = false) {
  const chat = chats.get(id);
  if (!chat?.remote || chat.home !== 'computer') return;
  const first = older ? messages.list(id)[0]?.n ?? 0 : undefined;
  if (first === 0) return;
  try {
    const got = await ask('chat', { id: chat.remote, most: 40, ...(first === undefined ? {} : { before: first }) });
    messages.fromComputer(id, got.from, got.messages, !older);
    if (!older) chats.filled(id, chat.updated);
    if (got.title && got.title !== chat.title) chats.change(id, { title: got.title });
  } catch (problem) { if (problem instanceof Said && problem.code === 'gone') chats.gone([chat.remote]); throw problem; }
}

// ------------------------------------------------------------------ messages for the computer: written down first, then sent
let sending = false;
let more = false;
/** Sends what waits, oldest first. Each has its own number, so one that arrived but was not confirmed is not run twice. */
export async function flush(): Promise<void> {
  if (sending) { more = true; return; }
  sending = true;
  try {
    const held = new Set<string>();
    for (const job of jobs.all()) {
      if (!computer.now.paired || computer.now.status !== 'on') break;
      if (job.problem || held.has(job.chat)) continue;
      const chat = chats.get(job.chat);
      if (!chat) { jobs.done(job); continue; }
      if (chat.remote && computer.now.busy.includes(chat.remote)) { held.add(chat.id); continue; }
      if (messages.away(chat.id).length) {                   // (what was said here meanwhile comes before it)
        try { await carry(chat.id); } catch { held.add(chat.id); continue; }
        if (!chats.get(chat.id)?.remote) { held.add(chat.id); more = true; continue; }
      }
      try {
        const got = await ask('say', { id: job.id, text: job.text, chat: chat.remote, ...(chat.remote ? {} : { project: chat.project }), ...(job.about ? { reply_to: { receipt: job.about.job, role: job.about.role, index: job.about.n } } : {}), files: job.files.map(f => ({ name: f.name, mime: f.mime, size: f.size })) }, job.files.map(f => f.uri));
        if (got.chat && got.chat !== chat.remote) {
          const twin = chats.byRemote(got.chat);              // (its answer started before this was known)
          if (twin && twin.id !== chat.id) chats.remove(twin.id);
          chats.change(chat.id, { remote: got.chat });
        }
        await load(chat.id).catch(() => {});
        jobs.done(job);
        held.add(chat.id);
      } catch (problem) {
        if (!(problem instanceof Said)) break;                 // the link went: it waits, and is tried on the next connection
        if (problem.code === 'busy') held.add(chat.id);
        else if (problem.code === 'not_paired') break;
        else jobs.problem(job, problem.message);
      }
    }
  } finally { sending = false; }
  if (more) { more = false; return flush(); }
}

export function sayToComputer(chat: Chat, text: string, files: Job['files'], about: Job['about'] = null) { jobs.add(chat.id, text, files, about); connect(true); flush(); }
export function tryAgain(job: Job) { jobs.problem(job, ''); connect(true); flush(); }
export const stopComputer = (remote: string) => ask('stop', { chat: remote });

/** Chats held on this phone are written into the computer's list too, when the owner wants that. */
export async function keepAll() {
  if (!settings.now.keep) return;
  for (const id of chats.toKeep()) await keepOne(id);
}
/** Everything said on this phone in the computer's own chats while it was off. */
async function carryAll() { for (const id of messages.chatsAway()) await carry(id).catch(() => {}); }
/** Adds what was said here in one of the computer's chats to the end of that chat there. Each message has a number of its own,
 *  so sending it again when nobody confirmed it adds nothing twice. */
async function carry(id: string) {
  const chat = chats.get(id), away = messages.away(id);
  if (!chat?.remote || !away.length || computer.now.status !== 'on') return;
  const said = away.filter(m => m.text && m.status !== 'failed');
  try { await ask('keep', { id: chat.id, chat: chat.remote, messages: said.map(m => ({ id: m.job, role: m.role, text: m.text.slice(0, 60_000), at: m.at })) }); }
  catch (problem) { if (problem instanceof Said && problem.code === 'gone') chats.gone([chat.remote]); throw problem; }
  await load(id);
  messages.handedOver(id, away);
}
export async function keepOne(id: string) {
  const chat = chats.get(id);
  if (chat?.home === 'computer') return carry(id);
  if (!settings.now.keep || computer.now.status !== 'on' || !chat || chat.kept < 0) return;
  const all = messages.list(id).filter(m => m.status === 'done' && m.text);
  if (all.length <= chat.kept) return;
  const got = await ask('keep', { id: chat.id, title: chat.title, project: chat.project, messages: all.map(m => ({ role: m.role, text: m.text.slice(0, 60_000), at: m.at })) });
  if (!chats.get(id)) { if (got.chat) chats.letGo(got.chat); return; }      // (deleted here meanwhile: the copy does not come back as a chat)
  if ((chats.get(id)?.kept ?? -1) < 0) return;                // (meanwhile it became one that stays here)
  if (got.gone) return chats.change(id, { kept: -1 });         // (deleted there: it stays only here)
  const twin = chats.byRemote(got.chat);
  if (twin && twin.id !== id) chats.remove(twin.id);
  chats.change(id, { remote: got.chat, kept: got.have });
}

/** A new name, or into and out of the archive. The computer's own chats are changed there: shown at once, put back if it says no. */
export async function change(chat: Chat, to: { title?: string; archived?: boolean }) {
  const here = { ...(to.title === undefined ? {} : { title: to.title }), ...(to.archived === undefined ? {} : { older: Number(to.archived) }) };
  chats.change(chat.id, here);
  if (chat.home !== 'computer' || !chat.remote) return;
  try { await ask('change', { chat: chat.remote, ...to }); }
  catch (problem) {
    if (problem instanceof Said && problem.code === 'gone') chats.gone([chat.remote]);
    else chats.change(chat.id, { title: chat.title, older: chat.older });
    throw problem;
  }
}

/** What else the computer shows a phone it lets use it: notes, files, routines and code jobs. Read there each time, never kept here. */
export const look = <T,>(op: 'notes' | 'note' | 'files' | 'routines' | 'jobs' | 'job', body: object = {}) => ask<T>(op, body);

/** Yes or no to exactly the question that was shown. */
export async function answer(to: Ask, yes: boolean) {
  try { await ask('answer', { id: to.id, yes, shown: to.shown }); }
  catch (problem) { if (!(problem instanceof Said && problem.code === 'over')) throw problem; }
  computer.set(c => ({ asks: c.asks.filter(a => a.id !== to.id) }));
}
