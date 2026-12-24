// Moving to another computer (jcc/static/nova-move.js). A stand-in page: no browser, no files.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const code = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-move.js'), 'utf8'), EVIL = '<img src=x onerror=alert(1)>';

class Node {
  constructor(html = '') { this.html = html; this.kids = new Map(); this.on = {}; this.dataset = {}; this.value = ''; this.checked = false; this.isConnected = true; this.textContent = ''; }
  set innerHTML(v) { this.html = String(v); this.kids = new Map(); } get innerHTML() { return this.html; }
  querySelector(s) { if (s === '[data-going]' && !this.html.includes('data-going')) return null; if (!this.kids.has(s)) this.kids.set(s, new Node()); return this.kids.get(s); }
  querySelectorAll() { return []; } addEventListener(n, f) { (this.on[n] ||= []).push(f); } setAttribute() {} removeAttribute() {} focus() {}
  async fire(n, e) { for (const f of this.on[n] || []) await f(e); } close() { this.closed = true; void this.fire('close', {}); }
}
const wait = (ms = 0) => new Promise(r => setTimeout(r, ms));
function setup(answers) {
  const calls = [], said = [], dialogs = [], esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const document = { body: { classList: { contains: () => false } }, getElementById: () => null }, window = {}, location = { reload() { calls.push({ action: 'RELOAD' }); } };
  window.Nova = { icon: () => '', el: () => new Node(), notify: t => said.push(t), dialog: () => { const d = new Node(); dialogs.push(d); return d; } };
  vm.runInNewContext(code, { window, document, location, navigator: {}, esc, setTimeout, clearTimeout, Date, Math, console,
    api: async (route, body) => { calls.push(body); const a = answers[body.action], got = typeof a === 'function' ? a(body) : a; if (got instanceof Error) throw got; return got ?? { state: 'idle' }; } });
  const N = window.Nova, box = () => dialogs.at(-1).querySelector('.nv-mv');
  const press = async what => { const b = { dataset: { m: what } }; await dialogs.at(-1).fire('click', { target: { closest: () => b } }); await wait(5); };
  const send = async fields => { const form = new Node(); for (const [k, v] of Object.entries(fields)) { const n = new Node(); if (typeof v === 'boolean') n.checked = v; else n.value = v; form.kids.set('[name=' + k + ']', n); } await dialogs.at(-1).fire('submit', { preventDefault() {}, target: form }); await wait(5); };
  return { N, calls, said, dialogs, box, press, send, last: a => calls.filter(c => c.action === a).at(-1) };
}
const COUNTS = { chats: 3, notes: 2, files: 0, private: 4, large: 0 };
const READY = { state: 'ready', counts: { ...COUNTS, things: 0, skills: 0, both: 1, refused: 0 }, lists: { reminders: 0, routines: 1, steps: 0, commands: 0, learned: 0, projects: 0 }, both: ['Notes/' + EVIL], fresh: false, projects: [],
  from: { computer: EVIL, system: 'Mac', at: 1 }, follow: [{ title: 'Your commands', rows: ['/x: ' + EVIL] }] };

test('private things are taken only when that box is ticked', async () => {
  const s = setup({ look: { state: 'asked', counts: COUNTS, size_open: 5e6 }, save: { state: 'saved', file: 'J.jarvis', folder: 'E:/', size: 9, code: 'AAAAA-BBBBB', counts: COUNTS } });
  s.N.move('out'); await wait(5);
  assert.match(s.box().html, /Also take 4 private things/); assert.doesNotMatch(s.box().html, /name="private" checked/);
  await s.send({ folder: 'E:/', private: false });
  assert.deepEqual({ ...s.last('save') }, { action: 'save', path: 'E:/', private: false });
  assert.match(s.box().html, /AAAAA-BBBBB/); assert.match(s.box().html, /nobody can open the file/);
  await s.press('kept'); assert.ok(s.last('forget')); assert.ok(s.dialogs[0].closed); assert.equal(s.calls.at(-1).action, 'forget');
});

test('a file from someone else shows its words as words, and what would be followed can be read first', async () => {
  const s = setup({ open: READY, bring: { state: 'done', last: { at: 1, notes: { added: 5, both: 1 }, added: {}, off: ['1 routine is paused'], left: [EVIL], projects: [{ name: 'Shed', path: EVIL, here: false }], signins: ['ChatGPT'], refused: 0 } } });
  s.N.move('in'); await wait(5);
  await s.send({ file: 'E:/J.jarvis', code: 'aaaaa' });
  assert.equal(s.last('open').path, 'E:/J.jarvis');
  assert.ok(!s.box().html.includes(EVIL)); assert.match(s.box().html, /Read what JARVIS would remember and follow/); assert.match(s.box().html, /1 note is different here/);
  assert.doesNotMatch(s.box().html, /name="settings" checked/);        // (this computer is in use: its own settings stay unless asked)
  await s.send({ settings: false, private: false });
  assert.deepEqual({ ...s.last('bring') }, { action: 'bring', settings: false, private: false });
  assert.ok(!s.box().html.includes(EVIL)); assert.match(s.box().html, /not found on this computer/); assert.match(s.box().html, /ChatGPT/);
  assert.match(s.box().html, /Look at what JARVIS may do/);
  await s.press('finish'); await wait(5); assert.ok(s.last('forget')); assert.ok(s.last('RELOAD'));
});

test('a move that was cut off is carried on, and a mistake is said where it was made', async () => {
  let waiting = true;
  const s = setup({ status: () => ({ state: 'idle', waiting }), bring: () => { waiting = false; return { state: 'done', last: { at: 1 } }; } });
  s.N.move('in'); await wait(5);
  assert.match(s.box().html, /Nothing is lost/); await s.press('on'); assert.match(s.box().html, /Everything is here/);
  s.dialogs[0].close(); await wait(5); assert.ok(s.last('RELOAD'));          // (closed with Esc: the next one starts from its beginning)
  const t = setup({ open: new Error('There is a typing mistake in group 2 of the code.') });
  t.N.move('in'); await wait(5); await t.send({ file: 'x', code: 'y' });
  assert.match(t.box().querySelector('.nv-mv-bad').textContent, /group 2/);
});
