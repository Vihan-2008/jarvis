// The Reviewer panel (jcc/static/nova-reviewer.js). A stand-in page: no browser, no screen, nothing sent.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const code = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-reviewer.js'), 'utf8');
const EVIL = '<img src=x onerror=alert(1)>', SCRIPT = '"><script>alert(2)</script>';

class Node {
  constructor() { this.dataset = {}; this.kids = new Map(); this.handlers = {}; this.html = ''; this.isConnected = true; this.scrollTop = 9; this.classList = { contains: () => false }; }
  contains() { return false; } querySelectorAll() { return []; }
  set innerHTML(v) { this.html = String(v); } get innerHTML() { return this.html; }
  querySelector(s) { if (!this.kids.has(s)) this.kids.set(s, new Node()); return this.kids.get(s); }
  addEventListener(name, fn) { (this.handlers[name] ||= []).push(fn); }
  append() {} focus() {}
}
function setup(answers) {
  const panes = [], calls = [], said = [], opened = [], commands = [], document = new Node();
  const Nova = { icon: n => '<svg data-i="' + n + '"></svg>', el: () => new Node(), notify: t => said.push(t), registerPane: d => panes.push(d), panel: new Node(), command: n => commands.push(n) };
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const api = async (_a, body) => { calls.push(body); const a = answers[body.action]; if (a instanceof Error) throw a; return typeof a === 'function' ? a(body) : a; };
  const context = { window: { Nova }, document, api, esc, toast: t => said.push('toast: ' + t), openChat: async id => opened.push(id), setTimeout: () => 0, clearTimeout: () => {}, Date, Set };
  vm.createContext(context); vm.runInContext(code, context);
  const box = panes[0].node.querySelector('#nv-rev-body');
  const click = async b => { for (const fn of box.handlers.click) await fn({ target: { closest: () => ({ dataset: {}, ...b }) } }); };
  const change = async t => { for (const fn of box.handlers.change) await fn({ target: { dataset: {}, ...t } }); };
  return { pane: panes[0], box, calls, said, opened, commands, document, click, change };
}
const LIST = { projects: [{ key: 'calc', name: EVIL }], reviews: [{ id: 'r1', name: SCRIPT, status: 'problems', problems: EVIL, at: 1, job: 'x' }], auto: true };
const F = (id, severity) => ({ id, severity, title: EVIL, happened: SCRIPT, expected: EVIL, steps: [SCRIPT], picture: '1a.jpg' });
const REPORT = more => ({ id: 'r1', name: EVIL, at: 1, status: 'problems', why: SCRIPT, now: EVIL, steps: EVIL, took: SCRIPT, model: EVIL, findings: [F('f1', 'high'), F(SCRIPT, EVIL)], tried: [EVIL], outside: [SCRIPT], errors: [EVIL], unsure: [SCRIPT], ...more });
const inert = html => assert.ok(!/<img src=x|<script/i.test(html), html.slice(0, 400));

test('no projects: it says a folder has to be connected first', async () => {
  const s = setup({ list: { projects: [], reviews: [], auto: true } });
  await s.pane.show();
  assert.match(s.box.innerHTML, /Connect a project folder first/);
});

test('hostile words in every field stay words, in every state', async () => {
  for (const status of ['problems', 'works', 'running', 'stopped', 'not_tried']) {
    const s = setup({ list: LIST, get: REPORT({ status }) });
    await s.pane.show(); await s.click({ dataset: { review: 'r1' } });
    inert(s.box.innerHTML);
  }
});

test('it starts on the chosen project and can be stopped while it runs', async () => {
  const s = setup({ list: LIST, start: { id: 'r1' }, get: REPORT({ status: 'running', findings: [] }), stop: {} });
  await s.pane.show(); await s.click({ id: 'nv-rev-run' });
  assert.deepEqual({ ...s.calls.find(c => c.action === 'start') }, { action: 'start', project: 'calc', asked: '' });
  assert.match(s.box.innerHTML, /id="nv-rev-stop"/); assert.match(s.box.innerHTML, /id="nv-rev-run" disabled/);
  await s.click({ id: 'nv-rev-stop' });
  assert.ok(s.calls.some(c => c.action === 'stop' && c.id === 'r1'));
});

test('only the ticked problems are sent to be fixed, and the chat that fixes them opens', async () => {
  const s = setup({ list: LIST, get: REPORT({ findings: [F('f1', 'high'), F('f2', 'low')] }), fix: { chat: 'c9' } });
  await s.pane.show(); await s.click({ dataset: { review: 'r1' } });
  await s.change({ dataset: { finding: 'f2' }, checked: false });
  await s.click({ id: 'nv-rev-fix' });
  assert.deepEqual([...s.calls.find(c => c.action === 'fix').findings], ['f1']);
  assert.deepEqual(s.opened, ['c9']);
});

test('not tried is never shown as working', async () => {
  const s = setup({ list: LIST, get: REPORT({ status: 'not_tried', why: 'It has to be started first.', findings: [] }) });
  await s.pane.show(); await s.click({ dataset: { review: 'r1' } });
  assert.match(s.box.innerHTML, /Not tried\. It has to be started first\./);
  assert.ok(!/It works/.test(s.box.innerHTML));
});

test('stopped early, it says that it had noticed something', async () => {
  const s = setup({ list: LIST, get: REPORT({ status: 'stopped', findings: [], unchecked: [EVIL, SCRIPT] }) });
  await s.pane.show(); await s.click({ dataset: { review: 'r1' } });
  assert.match(s.box.innerHTML, /It had noticed 2 things it had not checked yet/); inert(s.box.innerHTML);
});

test('the button under a finished job opens its review', async () => {
  const s = setup({ list: LIST, get: REPORT() });
  for (const fn of s.document.handlers.click) fn({ target: { closest: () => ({ dataset: { nvReview: 'r1' } }) } });
  await new Promise(r => setImmediate(r));
  assert.deepEqual(s.commands, ['review']);
  assert.ok(s.calls.some(c => c.action === 'get' && c.id === 'r1'));
  assert.match(s.box.innerHTML, />2 selected</);                         // (everything it found is ticked, as when it is opened from the list)
});

test('a review opened from a job after another one has its own ticks, not the last one’s', async () => {
  const s = setup({ list: LIST, get: b => REPORT({ id: b.id, findings: b.id === 'r2' ? [F('f1', 'high'), F('f2', 'low'), F('f3', 'low')] : [F('f1', 'high')] }) });
  await s.pane.show(); await s.click({ dataset: { review: 'r1' } });
  await s.change({ dataset: { finding: 'f1' }, checked: false });
  assert.match(s.box.innerHTML, />0 selected</);
  for (const fn of s.document.handlers.click) fn({ target: { closest: () => ({ dataset: { nvReview: 'r2' } }) } });
  await new Promise(r => setImmediate(r));
  assert.match(s.box.innerHTML, />3 selected</);
});
