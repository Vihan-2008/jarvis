// The card (nova-cards.js) in Talk and over other programs. A stand-in page: what is shown, kept and sent, and that nothing
// from a model, a page or an email is ever markup.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const code = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-cards.js'), 'utf8'), later = (ms = 0) => new Promise(resolve => setTimeout(resolve, ms));
const EVIL = '<img src=x onerror=alert(1)>';

class Node {
  constructor(tag, doc) { Object.assign(this, { tag, doc, children: [], words: '', markup: '', attrs: {}, dataset: {}, on: {}, parent: null, value: '', hidden: false, disabled: false }); const names = new Set();
    this.names = names; this.classList = { add: n => names.add(n), contains: n => names.has(n), toggle: (n, on) => on ? names.add(n) : names.delete(n) }; }
  set className(v) { for (const n of String(v).split(/\s+/)) if (n) this.names.add(n); }
  set textContent(v) { this.children = []; this.markup = ''; this.words = String(v); } get textContent() { return this.words + this.children.map(c => c.textContent).join(' '); }
  set innerHTML(v) { this.children = []; this.words = ''; this.markup = v; } get innerHTML() { return this.markup; }
  append(...all) { for (const n of all) { n.parent = this; this.children.push(n); } } insertBefore(n, at) { n.parent = this; this.children.splice(this.children.indexOf(at), 0, n); } get lastChild() { return this.children.at(-1); }
  replaceChildren(...all) { this.children = []; this.append(...all); } remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); }
  click() { this.onclick?.(); } setAttribute(k, v) { this.attrs[k] = v; } addEventListener(k, fn) { (this.on[k] ||= []).push(fn); } fire(k, more = {}) { for (const fn of this.on[k] || []) fn({ target: this, preventDefault() {}, stopPropagation() {}, ...more }); }
  all() { return this.children.flatMap(c => [c, ...c.all()]); } focus() { this.doc.activeElement = this; } blur() { this.doc.activeElement = null; }
  querySelector(q) { const all = this.all(); return q === 'button:last-child' ? all.filter(n => n.tag === 'button').at(-1) : all.find(n => n.tag === q || n.names.has(q.slice(1))); }
  closest() { return ['input', 'textarea', 'select', 'button'].includes(this.tag) ? this : null; } requestSubmit() { this.onsubmit({ preventDefault() {} }); }
}
function page({ mini = false, answer } = {}) {
  const doc = { activeElement: null, hasFocus: () => true }, asked = [], put = [], kinds = {}, keys = []; doc.body = new Node('body', doc); if (mini) doc.body.names.add('nv-mini');
  const N = { icon: name => '<svg ' + name + '>', rich: t => 'rich:' + t, assistantSend: async (text, extra) => { asked.push(['say', text, extra.chat]); }, capsule: { card: c => { N.held = c; } },
    el: (tag, attrs = {}, html) => { const n = new Node(tag, doc); for (const [k, v] of Object.entries(attrs)) if (k === 'class') n.className = v; else n.setAttribute(k, v), k === 'value' && (n.value = v); if (html) n.innerHTML = html; return n; } };
  if (!mini) N.pullup = { kinds, talking: () => true, rename() {}, retitle: (k, t) => put.push(t), close: k => put.push('closed ' + k), tell() {}, open: (kind, args) => { const p = { args, body: new Node('div', doc), note: new Node('i', doc) }; kinds[kind].fill(p); N.panel = p; } };
  const api = async (url, body) => { asked.push([url, body]); if (url === '/api/card' && answer) return answer(body); return { card: null }; };
  const context = { window: { Nova: N, jarvisShell: { typing: on => keys.push(on) } }, document: doc, location: { search: '' }, URLSearchParams, setTimeout, api, addEventListener(what, fn) { if (what === 'blur') N.left = fn; }, navigator: { clipboard: { writeText: async t => asked.push(['copied', t]) } } };
  vm.createContext(context); vm.runInContext(code, context);
  const root = () => (mini ? N.held.view.root : N.panel.body.children[0]), box = name => root().all().find(n => n.attrs.name === name), button = label => root().all().find(n => n.tag === 'button' && (n.words === label || n.attrs['aria-label'] === label));
  return { N, doc, asked, put, keys, root, box, button, note: () => root().querySelector('.nv-card-note').textContent, edits: () => asked.filter(a => a[1]?.action === 'edit') };
}
const mail = (more = {}) => ({ id: 'm1', v: 1, kind: 'email', chat: 'c', state: 'writing', to: '', cc: '', bcc: '', subject: 'Out sick', body: 'I am sick.', way: '', ways: [{ way: 'online', label: 'Work' }, { way: 'app', label: EVIL }], note: '', missing: 'Add who it goes to.', ...more });

test('words from outside are text, or go through the chat\'s own Markdown', () => {
  const p = page(); p.N.cards.hear({ card: { id: 'a', v: 1, kind: 'answer', chat: 'c', question: EVIL, answer: EVIL, working: EVIL } });
  assert.deepEqual(p.root().children.map(n => n.markup), ['', 'rich:' + EVIL, 'rich:' + EVIL]); assert.equal(p.root().children[0].words, EVIL);
  p.N.cards.hear({ card: mail({ subject: EVIL, body: EVIL, note: EVIL }) });
  for (const n of p.root().all()) assert.ok(!n.markup.includes('onerror'), n.tag); assert.equal(p.box('subject').value, EVIL); assert.equal(p.note(), EVIL);
});

test('what is typed is kept, and Send sends what the card shows then', async () => {
  let v = 1; const p = page({ answer: b => b.action === 'edit' || b.action === 'send' ? { card: mail({ ...b.fields, v: ++v, missing: b.fields.to && b.fields.way ? '' : 'x', state: b.action === 'send' ? 'sending' : 'writing' }) } : { card: null } });
  p.N.cards.hear({ card: mail() }); assert.ok(p.button('Send').disabled); assert.equal(p.note(), 'Add who it goes to.');
  p.box('to').value = 'boss@work.test'; p.root().fire('input'); p.box('subject').value = 'Off today'; p.root().fire('input'); p.box('way').value = 'online'; p.root().fire('input'); await later(5);
  assert.equal(p.edits().length, 2, 'one after the other, the last one with everything'); assert.equal(p.edits()[1][1].fields.subject, 'Off today'); assert.ok(!p.button('Send').disabled);
  p.box('body').value = 'Changed at the last moment.'; p.root().requestSubmit(); await later(5);
  const sent = p.asked.filter(a => a[1]?.action === 'send'); assert.equal(sent.length, 1);
  assert.deepEqual({ ...sent[0][1].fields }, { to: 'boss@work.test', cc: '', bcc: '', subject: 'Off today', body: 'Changed at the last moment.', way: 'online' });
  assert.ok(p.button('Sending…').disabled); p.root().requestSubmit(); await later(5); assert.equal(p.asked.filter(a => a[1]?.action === 'send').length, 1, 'pressed twice, sent once');
});

test('an older version never takes the place of a newer one, and a sent one is only read', () => {
  const p = page(); p.N.cards.hear({ card: mail({ v: 5, subject: 'New' }) }); p.N.cards.hear({ card: mail({ v: 4, subject: 'Old' }) }); assert.equal(p.box('subject').value, 'New');
  p.N.cards.hear({ card: mail({ v: 6, state: 'sent', note: 'Sent from Work.' }) }); assert.ok(p.box('body').readOnly); assert.ok(p.button('Send').hidden); assert.equal(p.note(), 'Sent from Work.');
});

test('over other programs it takes the keyboard only while one of its boxes is used', async () => {
  const p = page({ mini: true }); p.N.cards.hear({ card: { id: 'a', v: 1, kind: 'answer', chat: 'c', question: 'q', answer: 'a', working: 'w' } }); assert.deepEqual(p.keys, []);
  const { box, line } = p.N.held; box.fire('pointerdown', { target: line }); await later(5); assert.deepEqual(p.keys, [true]); assert.equal(p.doc.activeElement, line);
  line.value = 'and after that?'; line.parent.requestSubmit(); await later(5); assert.deepEqual(p.keys, [true, false]);
  assert.deepEqual([...p.asked.find(a => a[0] === 'say')], ['say', 'and after that?', 'c'], 'in the same conversation');
  await later(40); assert.deepEqual(p.asked.filter(a => a[1]?.mini === 'typing').map(a => a[1].on), [true, false]);
  box.fire('keydown', { key: 'Escape' }); assert.ok(p.asked.some(a => a[1]?.mini === 'dismiss'));
});

test('hiding a draft over other programs does not throw it away', () => {
  const p = page({ mini: true }); p.N.cards.hear({ card: mail() }); p.N.held.box.fire('keydown', { key: 'Escape' });
  assert.ok(p.asked.some(a => a[1]?.mini === 'dismiss')); assert.ok(!p.asked.some(a => a[1]?.action === 'close'));
});

test('an answer that came over a draft says so, and put away it lets the draft come back', async () => {
  const p = page(), closed = () => p.asked.filter(a => a[1]?.action === 'close').map(a => a[1].id), over = id => ({ card: { id, v: 1, kind: 'answer', chat: 'c', question: 'q', answer: 'a', working: '', draft: id === 'a' } });
  p.N.cards.hear(over('a')); assert.match(p.N.panel.note.textContent, /draft is kept/); p.N.panel.live = true; p.N.panel.off(); await later(5); assert.deepEqual(closed(), [], 'only drawn again');
  p.N.cards.hear(over('b')); assert.equal(p.N.panel.note.textContent, ''); p.N.panel.live = false; p.N.panel.off(); await later(5); assert.deepEqual(closed(), [], 'nothing waits behind this one');
  p.N.cards.hear(over('a')); p.N.panel.live = false; p.N.panel.off(); await later(5); assert.deepEqual(closed(), ['a']);
});

test('over other programs, the voice starting does not take the box away from somebody writing in it', async () => {
  const p = page({ mini: true }); p.N.cards.hear({ card: { id: 'a', v: 1, kind: 'answer', chat: 'c', question: 'q', answer: 'a', working: 'w' } });
  const { box, line } = p.N.held, held = () => box.names.has('writing');
  p.N.held.doing('Speaking…'); assert.ok(box.names.has('busy') && !held(), 'nobody writes: JARVIS says what it is doing there');
  p.N.held.doing(''); box.fire('pointerdown', { target: line }); assert.ok(held(), 'held from the press on, before the keyboard has come'); p.N.held.doing('Speaking…'); await later(5); assert.equal(p.doc.activeElement, line); assert.ok(held());
  p.N.left(); assert.equal(p.doc.activeElement, line); assert.ok(!held(), 'gone to another program with nothing written: JARVIS\'s line is back');
  box.fire('pointerdown', { target: line }); await later(5); line.value = 'and then'; line.fire('input'); p.N.left(); assert.ok(held(), 'words not sent yet stay in sight');
  box.querySelector('.nv-card-foot').requestSubmit(); await later(5); assert.ok(!held()); assert.deepEqual(p.asked.find(a => a[0] === 'say'), ['say', 'and then', 'c']);
  assert.match(fs.readFileSync(path.join(__dirname, '../jcc/static/nova-cards.css'), 'utf8'), /\.busy:not\(\.writing\) \.nv-card-foot input/);
});
