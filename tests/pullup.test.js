// What JARVIS pulls up while you talk (nova-pullup.js) and the shapes it draws (nova-shapes.js). A stand-in page: no
// browser and no screen, only which panels are up, what the words do to them, and that nothing from outside is markup.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, '../jcc/static', name), 'utf8');
const EVIL = '<img src=x onerror=alert(1)>', later = (ms = 0) => new Promise(resolve => setTimeout(resolve, ms));

class Node {
  constructor(tag = 'div') { this.tag = tag; this.children = []; this.words = ''; this.markup = ''; this.attrs = {}; this.dataset = {}; this.on = {}; this.parent = null; this.offsetWidth = 420; this.offsetHeight = 100; this.offsetTop = 0;
    const names = new Set(); this.classList = { add: (...n) => n.forEach(x => names.add(x)), remove: (...n) => n.forEach(x => names.delete(x)), contains: n => names.has(n), toggle: (n, on = !names.has(n)) => (on ? names.add(n) : names.delete(n), on) };
    this.style = { setProperty(k, v) { this[k] = v; } }; }
  set className(v) { for (const n of String(v).split(/\s+/)) if (n) this.classList.add(n); } get className() { return ''; }
  set textContent(v) { this.children = []; this.words = String(v); } get textContent() { return this.words + this.children.map(c => c.textContent).join(' '); }
  set innerHTML(v) { this.children = []; this.markup = v; } get innerHTML() { return this.markup; }
  append(...all) { for (const one of all) { const n = typeof one === 'string' ? Object.assign(new Node('#'), { words: one }) : one; n.parent = this; this.children.push(n); } }
  replaceChildren(...all) { this.children = []; this.words = ''; this.append(...all); } remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); }
  setAttribute(k, v) { this.attrs[k] = v; } getAttribute(k) { return this.attrs[k] ?? null; } addEventListener(k, fn) { this.on[k] = fn; } focus() { this.doc.activeElement = this; } click() { this.onclick?.(); }
  contains(n) { for (; n; n = n.parent) if (n === this) return true; return false; } getBoundingClientRect() { return this.box || { left: 0, top: 0, right: 1280, bottom: 800, width: 1280, height: 800 }; } scrollIntoView() {}
  querySelector() { return this.all().filter(n => n.tag === 'button').at(this.tag === 'section' ? 1 : -1) || null; } all() { return this.children.flatMap(c => [c, ...c.all()]); }
  get firstChild() { return this.children[0]; } get lastElementChild() { return this.children.at(-1); } get childElementCount() { return this.children.length; }
}
function page({ jobs = {}, answers = {}, pushed = 700 } = {}) {
  const body = new Node('body'), doc = { body, documentElement: new Node(), activeElement: null, getElementById: () => new Node(), querySelector: q => q === '.composer-wrap' ? Object.assign(new Node(), { box: { top: pushed, right: 1000, width: 700, height: 100 } }) : new Node() };
  Node.prototype.doc = doc; body.classList.add('nv-voice');
  const told = [], N = { notify: t => told.push(t), icon: name => '<svg ' + name + '>', rich: t => 'rich:' + t, jobLook: id => jobs[id], stopJob: async () => {}, madeInto: (into, one) => { into.made = one; return 'Page'; }, chatNow: () => 'c1', paneDef: () => null,
    el: (tag, attrs = {}, ...kids) => { const n = new Node(tag); for (const [k, v] of Object.entries(attrs)) if (k === 'class') n.className = v; else if (k === 'data') n.dataset = v; else n.setAttribute(k, v); n.append(...kids); return n; } };
  let watch = () => {};
  const context = { window: { Nova: N }, document: doc, location: { search: '' }, URLSearchParams, innerHeight: 800, matchMedia: () => ({ matches: true }), getComputedStyle: () => ({ getPropertyValue: () => '52px' }), addEventListener() {}, setTimeout, console,
    MutationObserver: class { constructor(fn) { this.fn = fn; } observe(on) { if (on === body) watch = this.fn; } }, api: async (_, ask) => { const got = answers[ask.what]; if (got instanceof Error) throw got; return got; } };
  vm.createContext(context); vm.runInContext(read('nova-shapes.js'), context); context.NovaShapes = context.window.NovaShapes; vm.runInContext(read('nova-pullup.js'), context);
  const layer = body.children[0], up = () => N.pullup.said().open;
  return { N, P: N.pullup, body, doc, layer, up, told, leave: () => { body.classList.remove('nv-voice'); watch(); } };
}
const made = (n, title = 'Page ' + n) => ({ kind: 'html', name: title, lang: 'html', code: '<p>' + n });

test('four at once, then the oldest makes room, but never a coding job that is still going', () => {
  const p = page({ jobs: { a: { id: 'a', live: true, word: 'Working', title: 'Tip page', steps: [], text: '' } } });
  p.P.open('job', { id: 'a' }); for (const n of [1, 2, 3]) p.P.made(made(n));
  assert.equal(p.up().length, 4);
  p.P.made(made(4));
  assert.equal(p.up().length, 4); assert.ok(p.up().some(s => s.includes('tip page')), 'the job stays'); assert.ok(!p.up().some(s => s.includes('page 1')), 'the oldest of the others went');
  p.P.made(made(4)); assert.equal(p.up().length, 4, 'the same thing twice is one panel');
});

test('what is said finds the right panel, and "that" is the last one used', () => {
  const p = page(); p.P.made(made(1, 'Tip calculator')); p.P.made(made(2, 'Sales chart'));
  p.P.tell('bigger'); assert.ok(p.layer.children[1].classList.contains('big'));
  p.P.tell('bigger tip'); assert.ok(p.layer.children[0].classList.contains('big')); assert.ok(!p.layer.children[1].classList.contains('big'), 'one is big at a time');
  p.P.tell('smaller'); assert.ok(!p.layer.children[0].classList.contains('big'));
  p.P.tell('away sales'); assert.equal(p.up().length, 1); p.P.tell('back sales'); assert.equal(p.up().length, 2);
  p.P.tell('clear'); assert.equal(p.up().length, 0); assert.ok(!p.body.classList.contains('nv-pulled'), 'the figure goes back to the middle');
});

test('Esc: what JARVIS is doing first, then a big panel, then the panels, then Talk itself', () => {
  const p = page(); assert.equal(p.P.escape(false), false, 'no panels: Talk has the key');
  p.P.made(made(1)); p.P.made(made(2)); p.P.tell('bigger');
  assert.equal(p.P.escape(true), false, 'it is speaking: that stops first');
  assert.equal(p.P.escape(false), true); assert.equal(p.up().length, 2, 'only made smaller');
  p.layer.children[0].children[0].focus(); assert.equal(p.P.escape(true), true); assert.equal(p.up().length, 1, 'the one being used goes, even while it speaks');
  p.doc.activeElement = null; assert.equal(p.P.escape(false), true); assert.equal(p.up().length, 0);
});

test('only in Talk, only for this conversation, and all put away when Talk ends', () => {
  const p = page(); p.P.hear({ k: 'panel', chat: 'other', kind: 'made', args: { ...made(1), title: 'x' } }); assert.equal(p.up().length, 0);
  p.P.hear({ k: 'panel', chat: 'c1', kind: 'made', args: { ...made(1), title: 'x' } }); assert.equal(p.up().length, 1);
  p.leave(); assert.equal(p.P.has('made'), false); assert.equal(p.P.said(), null); assert.equal(p.P.made(made(2)), false, 'outside Talk it opens in the side panel as before');
});

test('names, forecasts and calendars from outside are text and never markup', async () => {
  const p = page({ answers: { weather: { short: EVIL, now: { temp: 20, feels: 20, words: EVIL }, later: EVIL, hours: [{ at: EVIL, temp: 20 }], days: [{ name: EVIL, words: EVIL, rain: 90, low: 1, high: 2 }] },
    day: { date: 'Today', calendar: 'online', items: [] }, calendar: { items: [{ at: '09:00', title: EVIL, note: EVIL }], problem: '' } } });
  p.P.open('weather', { place: EVIL }); p.P.open('day'); p.P.made(made(1, EVIL)); await later(5);
  const nodes = p.layer.all(); assert.ok(p.layer.textContent.split(EVIL).length > 7, 'it is shown, as text');
  for (const n of nodes) assert.ok(!n.markup.includes('onerror'), 'and is never markup');
});

test('what cannot be had is said, with a way to try again', async () => {
  const p = page({ answers: { weather: new Error('The weather service did not answer.') } }); p.P.open('weather', { place: 'Pune' }); await later(5);
  assert.match(p.layer.textContent, /did not answer/); assert.match(p.layer.textContent, /Try again/);
  p.P.open('job'); await later(5); assert.match(p.layer.textContent, /No coding job in this conversation yet/);
});

test('an enlarged panel shows how to go back, as a picture and not as its markup', () => {
  const p = page(); p.P.made(made(1, 'Tip calculator')); const button = p.layer.all().find(n => n.attrs['aria-label'] === 'Make bigger');
  button.onclick(); assert.equal(button.attrs['aria-label'], 'Make smaller'); assert.equal(button.innerHTML, '<svg less>'); assert.ok(!button.textContent.includes('<svg'));
  button.onclick(); assert.equal(button.attrs['aria-label'], 'Make bigger'); assert.equal(button.innerHTML, '<svg full>');
});

test('asking for one that is behind an enlarged one brings it into sight', () => {
  const p = page(), labels = () => p.layer.all().filter(n => /^Make /.test(n.attrs['aria-label'] || '')).map(n => n.attrs['aria-label']); p.P.made(made(1)); p.P.made(made(2));
  p.layer.all().filter(n => n.attrs['aria-label'] === 'Make bigger')[1].onclick(); assert.deepEqual(labels(), ['Make bigger', 'Make smaller']);
  p.P.made(made(2)); assert.deepEqual(labels(), ['Make bigger', 'Make smaller'], 'the enlarged one itself stays enlarged');
  p.P.made(made(1)); assert.deepEqual(labels(), ['Make bigger', 'Make bigger']);
});

test('beside the camera: other panels leave its buttons free, none can be dragged off, and its dark plates go with it', () => {
  const p = page(); p.P.kinds.camera = { title: () => 'Camera', under: true, draw() {} }; const below = p.body.children.find(n => n !== p.layer && n.attrs?.id === 'nv-under') || p.body.children[1];
  p.P.open('camera'); assert.ok(p.body.classList.contains('nv-cam-big')); assert.ok(parseFloat(p.layer.style.top) >= parseFloat(below.style.top) + 44, 'the others start under its buttons');
  p.P.made(made(1)); const panel = p.layer.children.at(-1), head = panel.children[0]; head.setPointerCapture = () => {};
  panel.offsetLeft = panel.offsetTop = 0; head.on.pointerdown({ button: 0, clientX: 0, clientY: 0, pointerId: 1, target: { closest: () => null } }); head.onpointermove({ clientX: 5000, clientY: 60 }); head.onpointerup();
  assert.ok(parseFloat(panel.style.left) + parseFloat(panel.style.width) <= parseFloat(p.layer.style.width) + 1, 'its buttons stay in the window');
  p.P.clear(); assert.ok(!p.body.classList.contains('nv-cam-big') && !p.body.classList.contains('nv-cam-up'));
});

test('every shape is whole: its faces use points it has, and it fits the picture', () => {
  const context = { console }; context.window = context.globalThis = context; vm.createContext(context); vm.runInContext(read('nova-shapes.js'), context);
  const S = context.NovaShapes, names = Object.keys(S.SHAPES); assert.ok(names.length >= 11);
  for (const name of names) {
    const { points, faces } = S.SHAPES[name][1](); assert.ok(faces.length >= 5, name);
    for (const f of faces) for (const i of f) assert.ok(points[i], name);
    for (const [p] of points) assert.ok(p.every(Number.isFinite) && Math.hypot(...p) < 1.6, name);
  }
  assert.equal(S.named('a donut'), 'ring'); assert.equal(S.title('ring'), 'Ring');
});

test('in a narrow window the one just asked for stands with its name in sight, until you scroll yourself', async () => {
  const p = page(), at = [], main = Node.prototype.getBoundingClientRect; Node.prototype.getBoundingClientRect = function () { return this.box || { left: 0, top: 0, right: 480, bottom: 800, width: 480, height: 700 }; };
  try {
    p.layer.scrollTo = where => at.push(where.top); p.P.made(made(1)); p.P.made(made(2)); p.layer.children.forEach((card, i) => { card.offsetTop = i * 300; });
    await later(260); assert.equal(at.at(-1), 300, 'the new one');
    p.P.made(made(1)); assert.equal(at.at(-1), 0, 'one that was open already is brought back into sight');
    p.P.made(made(3)); await later(260); let before = at.length; p.P.tell('away page 2'); assert.ok(at.length > before, 'things move about: it is kept in sight');
    p.layer.on.wheel(); before = at.length; p.P.tell('away page 1'); assert.deepEqual([at.length, p.up().length], [before, 1], 'you scrolled: it stays where you are');
  } finally { Node.prototype.getBoundingClientRect = main; }
});

test('a window made smaller at once does not leave the words on the message box, which the old room had pushed down', () => {
  const words = pushed => { const p = page({ pushed }); p.N.pullup.open('weather', { quiet: true }); return p.doc.documentElement.style['--pull-words']; };
  assert.ok(words(700)); assert.equal(words(1000), words(700)); assert.notEqual(words(600), words(700));      // (a box that stands higher still counts)
});
