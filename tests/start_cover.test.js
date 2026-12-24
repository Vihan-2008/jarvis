/* JARVIS's own window from its first moment: where its data is, the cover that stands over the page while JARVIS starts,
   and what is typed on that cover. */
'use strict';
const test = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), os = require('node:os'), path = require('node:path'), vm = require('node:vm');
const root = path.join(__dirname, '..'), read = name => fs.readFileSync(path.join(root, name), 'utf8'), where = require('../jcc/window/where.js');

test('the data and the port are known without Python only when nothing says otherwise', () => {
  const at = fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(), 'jarvis-where-'))), put = (name, text) => { fs.mkdirSync(path.dirname(path.join(at, name)), { recursive: true }); fs.writeFileSync(path.join(at, name), text); };
  try {
    const data = path.join(at, 'data'), env = { LOCALAPPDATA: data }, look = (more = {}) => where(at, { ...env, ...more }, 'win32', at);
    assert.equal(look(), null, 'a copy without its settings file is not guessed at');
    put('config/default.toml', "[paths]\nstate_dir = '%LOCALAPPDATA%/JarvisCommand'\n");
    assert.deepEqual(look(), { state: path.join(data, 'JarvisCommand'), port: 8765 });
    assert.equal(look({ JCC_PORT: '9001' }).port, 9001);
    assert.deepEqual(look({ JCC_STATE_DIR: path.join(at, 'other') }), { state: path.join(at, 'other'), port: 8765 });
    for (const odd of ['relative/place', '%TEMP%/x', '~/x']) assert.equal(look({ JCC_STATE_DIR: odd }), null, odd);
    assert.equal(where(at, {}, 'linux', at), null);
    put('config/local.toml', "[paths]\nstate_dir = 'D:/elsewhere'\n"); assert.equal(look(), null);
    put('config/local.toml', '[voice]\nx = 1\n'); assert.ok(look());
    put('.git', 'x'); assert.equal(look(), null, 'the source code never opens the installed data');
    assert.equal(look({ JCC_STATE_DIR: path.join(data, 'JarvisCommand') }), null, 'also not when it is named');
  } finally { fs.rmSync(at, { recursive: true, force: true }); }
});

test('the window, the cover and the page have one ground colour', () => {
  const css = read('jcc/static/nova.css'), html = read('jcc/window/starting.html'), main = read('jcc/window/main.js');
  const [, dark, light] = css.match(/:root\{--space:(#\w+)\}:root\[data-theme="light"\]\{--space:(#\w+)\}/);
  assert.ok(main.includes(`isLight() ? '${light}' : '${dark}'`));
  assert.ok(html.includes(`:root{--c-bg:${dark};`) && html.includes(`:root[data-theme=light]{--c-bg:${light};`));
});

/* The page's side, with a message box and nothing else. */
function page(draft = '') {
  const did = { sent: 0, notes: 0, kept: 0 }, box = { value: draft, selectionStart: draft.length, focus() {}, dispatchEvent() {}, setSelectionRange(a) { this.selectionStart = a; } };
  const nodes = { message: box, composer: { requestSubmit() { did.sent++; } } }, list = { contains: () => false };
  const context = { document: { body: { classList: list }, documentElement: { classList: list }, getElementById: id => nodes[id] || null, querySelectorAll: () => [], querySelector: () => null, hidden: true }, setTimeout: (go, ms) => setTimeout(go, Math.min(ms, 1)), clearTimeout, state: null,
    Event: class {}, MutationObserver: class { observe() {} }, addEventListener() {} };
  context.window = context; context.jarvisShell = { kind: 'main', keep() { did.kept++; } }; context.Nova = { notify() { did.notes++; } };
  vm.runInNewContext(read('jcc/static/nova-cover.js'), context); return { box, did, context, typed: context.jarvisTyped };
}
const said = (text, more = {}) => ({ text, at: text.length, send: false, pressed: '', ...more }), soon = () => new Promise(go => setTimeout(go, 60));

test('what is typed on the cover goes on in the message box, in order', async () => {
  const { box, did, typed } = page();
  assert.equal(await typed(said('hel'), false), true);
  box.value += 'X'; box.selectionStart = 4;                          // (typed in the page while the cover still had the last word)
  assert.equal(await typed(said('hello'), true), true);
  assert.equal(box.value, 'helloX'); assert.equal(box.selectionStart, 6);
  assert.equal(typed.late(' '), true); assert.equal(box.value, 'hello X', 'a key on its way comes before what was typed after it');
  assert.equal(did.sent, 0);
});

test('Enter on the cover sends once JARVIS is there, and the window is told at once that the words arrived', async () => {
  const { box, did, context, typed } = page();
  await typed(said('hello', { send: true }), false);
  assert.equal(await typed(said('hello', { send: true }), true), true); assert.equal(did.sent, 0, 'not before the page knows its chats');
  context.state = {}; await soon(); assert.equal(did.sent, 1); assert.equal(box.value, 'hello');
});

test('Enter never sends a draft that was in the box already', async () => {
  const { box, did, context, typed } = page('an old draft'); context.state = {};
  await typed(said('new', { send: true }), false); await typed(said('new', { send: true }), true); await soon();
  assert.equal(box.value, 'an old draft\nnew'); assert.deepEqual([did.sent, did.notes], [0, 1]);
});

test('the kept words are let go only when the page says it has them', () => {
  const main = read('jcc/window/main.js'), lift = main.slice(main.indexOf('async function lift('), main.indexOf('const typedFile'));
  assert.equal((lift.match(/wrote\(''\)/g) || []).length, 2); assert.equal((lift.match(/if \(got === true\) wrote\(''\)/g) || []).length, 2);
});

test('the kept look holds no chats, names or words, and the cover takes only its own style sheets', () => {
  const cover = read('jcc/static/nova-cover.js'), start = read('jcc/window/starting.js');
  for (const part of ['.nav-list > *', '#messages > *', 'dialog', 'script', 'iframe', "'chat-title'", "'project-pill'", "'nv-account-state'"]) assert.ok(cover.includes(part), part);
  assert.match(cover, /\^on\|\^\(nonce\|title\|value\|srcset\|href/); assert.ok(start.includes('/^\\/[\\w-]+\\.css$/'));
});
