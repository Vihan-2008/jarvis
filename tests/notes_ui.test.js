// The notes screen and the card that brings notes over (jcc/static/nova-notes.js), with the chat's own formatter
// (nova-rich.js). A stand-in page: no browser, no screen, no files.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, '../jcc/static', name), 'utf8'), code = read('nova-notes.js'), rich = read('nova-rich.js');
const EVIL = '<img src=x onerror=alert(1)>';

class Node {
  constructor(html = '') {
    this.dataset = {}; this.kids = new Map(); this.handlers = {}; this.html = html; this.value = ''; this.attrs = {}; this.appended = []; this.classes = new Set(); this.textContent = ''; this.style = {}; this.isConnected = true; this.scrollHeight = 10;
    this.classList = { contains: c => this.classes.has(c), add: c => this.classes.add(c), remove: c => this.classes.delete(c), toggle: (c, on) => (on ? this.classes.add(c) : this.classes.delete(c)) };
  }
  set innerHTML(v) { this.html = String(v); this.kids = new Map(); this.appended = []; } get innerHTML() { return this.html; }
  querySelector(sel) { if (!this.kids.has(sel)) this.kids.set(sel, new Node()); return this.kids.get(sel); }
  querySelectorAll() { return []; }
  addEventListener(name, fn) { (this.handlers[name] ||= []).push(fn); }
  setAttribute(k, v) { this.attrs[k] = String(v); } removeAttribute(k) { delete this.attrs[k]; } getAttribute(k) { return this.attrs[k] ?? null; }
  append(...n) { this.appended.push(...n); } prepend(n) { this.appended.unshift(n); } contains() { return false; }
  replaceChildren() { this.innerHTML = ''; } focus() {} setSelectionRange() {} closest() { return null; }
  get text() { return this.html + this.appended.map(n => (n && n.text) || '').join(''); }
  async fire(name, event) { for (const fn of this.handlers[name] || []) await fn(event); }
}
const wait = (ms = 0) => new Promise(r => setTimeout(r, ms));
const NOTE = more => ({ path: 'Home/Plan.md', title: 'Plan', folder: 'Home', at: 1, private: false, body: 'hello', text: 'hello', version: 'v1', why: '', fixed: false, asks: false, ...more });
const VAULT = more => ({ own: true, path: 'C:/notes', name: 'Notes', obsidian: false, backup: false, fixed: false, running: false, import: {}, found: [{ path: 'C:/My vault', name: 'My ' + EVIL, notes: 12 }], ...more });

function setup(answers = {}, { yes = true } = {}) {
  const calls = [], said = [], asked = [], opened = [], center = new Node(), settings = new Node(), panes = [], docs = {}, keys = {};
  const document = { body: new Node(), documentElement: new Node(), activeElement: null, querySelector: sel => sel === '.center' ? center : null, querySelectorAll: () => [],
    getElementById: id => id === 'settings-body' ? settings : null, addEventListener: (name, fn) => { docs[name] = fn; } };
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const window = { NovaNoteLink: name => 'obsidian://open?file=' + encodeURIComponent(name), openChat: async id => opened.push(id) };
  const ctx = vm.createContext({ window, document, navigator: { platform: 'Win32' }, console, setTimeout, clearTimeout, esc, innerWidth: 1200, TOKEN: 't', Date, Math, JSON,
    toast: text => said.push(text), addEventListener: (name, fn) => { keys[name] = fn; }, refresh: async () => {}, openChat: id => window.openChat(id),
    api: async (route, body) => { calls.push({ route, ...body }); const a = answers[body.action]; const got = typeof a === 'function' ? a(body) : a; if (got instanceof Error) throw got; return got ?? { notes: [], folders: [], links: [], total: 0 }; } });
  ctx.globalThis = ctx; ctx.self = window; window.window = window;
  vm.runInContext(rich, ctx);
  const box = window.NovaRich || ctx.NovaRich;
  window.Nova = { icon: n => '<svg data-i="' + n + '"></svg>', el: (tag, attrs = {}, html = '') => { const n = new Node(html); n.tag = tag; n.cls = attrs.class || ''; n.id = attrs.id || ''; panes.push(n); return n; },
    dialog: () => new Node(), notify: text => said.push(text), confirmBox: async what => { asked.push(what.title); return yes; }, ask: async () => 'New name', rich: box.rich, openPop() {}, item() {}, closeGallery() {}, closePanel() {} };
  vm.runInContext(code, ctx);
  const view = panes.find(n => n.id === 'nv-notes'), page = view.querySelector('.nv-nt-page');
  const press = async (node, data) => { const b = new Node(); Object.assign(b.dataset, data); b.closest = () => b; await node.fire('click', { target: b }); await wait(); };
  return { N: window.Nova, window, calls, said, asked, opened, view, page, settings, panes, docs, press, last: action => calls.filter(c => c.action === action).at(-1) };
}

test('one press imports from the vault that was found, and says it is a copy', async () => {
  const s = setup({ found: VAULT(), import: VAULT({ running: true, import: { state: 'copying', done: 3, total: 12 } }), status: VAULT({ running: true, import: { state: 'copying', done: 5, total: 12 } }) });
  s.window.mountMemorySettings(); await wait();
  const card = s.settings.appended[0];
  assert.match(card.html, /This is a copy: nothing in Obsidian changes/); assert.match(card.html, /private are not copied/);
  assert.ok(!card.html.includes(EVIL));
  await s.press(card, { v: 'import' });
  assert.equal(s.last('import').path, 'C:/My vault');
  assert.match(card.querySelector('p').textContent, /3 of 12/);
  card.isConnected = false;
});

test('with no vault found the same button asks for its folder, and nothing starts when none is chosen', async () => {
  const s = setup({ found: VAULT({ found: [] }), browse: { path: '' } });
  s.window.mountMemorySettings(); await wait();
  await s.press(s.settings.appended[0], { v: 'import' });
  assert.ok(s.last('browse')); assert.equal(s.last('import'), undefined);
});

test('an import that is over says what came, what stayed behind and what went wrong', async () => {
  const run = { at: Date.now() / 1000, name: 'Mine', state: 'done', added: 1200, updated: 0, files: 2, private: 3, private_files: 0, both: 1, failed: 0 };
  let s = setup({ found: VAULT({ import: run }) }); s.window.mountMemorySettings(); await wait();
  assert.match(s.settings.appended[0].html, /Brought in 1,200 notes and 2 pictures and files from “Mine”/); assert.match(s.settings.appended[0].html, /3 private notes and files were not copied/);
  s = setup({ found: VAULT({ import: { ...run, state: 'failed', error: EVIL } }) }); s.window.mountMemorySettings(); await wait();
  assert.match(s.settings.appended[0].html, /did not finish/); assert.ok(!s.settings.appended[0].html.includes(EVIL));
});

test('a note is drawn with its links inside JARVIS, its boxes and its pictures, and nothing in it can run', async () => {
  const body = 'see [[Other note|that one]]\n\n- [x] done\n- [ ] open\n\n' + EVIL + '\n\n![[pic one.png]]\n\n```\n- [ ] not a box\n```';
  const s = setup({ read: NOTE({ body, text: body }) });
  await s.N.openNotes('Plan');
  const html = s.page.text;
  assert.match(html, /href="#note=Other%20note"/); assert.ok(!html.includes('obsidian:')); assert.ok(!html.includes(EVIL));
  assert.equal(html.match(/data-task=/g).length, 2); assert.match(html, /data-task="2"[^>]*checked/); assert.match(html, /data-jarvis-image="0000000000000000"/); assert.match(html, /not a box/);
  assert.equal(s.window.NovaNoteLink('x'), 'obsidian://open?file=x');                    // (put back for the chat)
});

test('what is typed is saved by itself; a note changed elsewhere is not written over', async () => {
  let clash = false;
  const s = setup({ read: NOTE(), save: () => clash ? { changed: 'This note was changed somewhere else.' } : { path: 'Home/Plan.md', version: 'v2', at: 2, private: false } });
  await s.N.openNotes('Plan'); await s.press(s.view, { n: 'edit' });
  const area = s.panes.filter(n => n.tag === 'textarea').at(-1); area.value = 'hello there'; area.oninput(); await wait(1000);
  assert.deepEqual([s.last('save').text, s.last('save').version], ['hello there', 'v1']);
  clash = true; area.value = 'mine'; area.oninput(); await wait(1000);
  assert.equal(s.last('save').version, 'v2'); assert.match(s.page.querySelector('.nv-nt-say').html, /changed somewhere else/); assert.match(s.page.querySelector('.nv-nt-saved').textContent, /Not saved/);
});

test('the Inbox is only saved with Done, because JARVIS starts on what is in it', async () => {
  const s = setup({ read: NOTE({ path: 'Inbox.md', title: 'Inbox', asks: true, fixed: true }), save: { version: 'v2' } });
  await s.N.openNotes('Inbox'); await s.press(s.view, { n: 'edit' });
  const area = s.panes.filter(n => n.tag === 'textarea').at(-1); area.value = '- [ ] half a req'; area.oninput(); await wait(1000);
  assert.equal(s.last('save'), undefined);
  await s.press(s.view, { n: 'done' }); assert.equal(s.last('save').text, '- [ ] half a req');
});

test('a link to a chat opens the chat, and a link to nothing offers to make the note', async () => {
  let s = setup({ read: { path: 'Conversations/c1.md', chat: 'c1' } });
  await s.N.openNotes('c1'); await wait(); assert.deepEqual(s.opened, ['c1']);
  s = setup({ read: new Error('There is no note called “x”.') });
  await s.N.openNotes('x'); assert.match(s.said[0], /no note called/);
});
