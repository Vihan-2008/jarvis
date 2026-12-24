// Make it yours in the window: the colours (jcc/static/nova-tones.js) and the shortcuts and greeting (nova-custom.js).
const test = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const at = name => path.join(__dirname, '..', 'jcc', 'static', name), read = name => fs.readFileSync(at(name), 'utf8');

function room(custom = {}) {
  const classes = new Set(), list = { add: c => classes.add(c), remove: c => classes.delete(c), toggle: (c, on) => (on ?? !classes.has(c)) ? classes.add(c) : classes.delete(c), contains: c => classes.has(c) };
  const node = { classList: list, dataset: {}, style: { setProperty() {}, removeProperty() {} } }, kept = {};
  const context = { console, PREFS: { custom }, document: { body: node, documentElement: node, getElementById: () => ({}), querySelector: () => null, styleSheets: [] }, navigator: { platform: 'Win32' },
    localStorage: { getItem: k => kept[k] ?? null, setItem: (k, v) => { kept[k] = v; } }, getComputedStyle: () => ({ getPropertyValue: () => '' }), dispatchEvent() {}, Event: class {}, setTimeout };
  context.window = context; vm.createContext(context);
  for (const name of ['nova-tones.js', 'nova-custom.js']) vm.runInContext(read(name), context);
  return { context, classes, kept, custom: context.NovaCustom, tones: context.NovaTones };
}
// The colours as the style sheet has them, the later ones winning, by night and by day.
function sheet(day) {
  const css = read('nova.css'), found = {};
  for (const [, light, inside] of css.matchAll(/(?:^|\})\s*:root(\[data-theme="light"\])?\{([^}]*)\}/gm)) if (!light || day) for (const [, name, value] of inside.matchAll(/(--[\w-]+):(#[0-9a-f]{3,6})\b/gi)) found[name] = value;
  return found;
}
const press = (key, more = {}) => ({ key, code: '', ctrlKey: true, ...more });

test('every hue there is can be read, by night and by day', () => {
  const { tones } = room();
  for (const day of [false, true]) {
    const has = sheet(day); assert.ok(has['--h-idle'] && has['--surface-2'] && has['--accent-ink'], 'the style sheet still has these names');
    for (let hue = 0; hue < 360; hue++) {
      const now = { ...has, ...tones.turned(has, hue) }, where = (day ? 'day ' : 'night ') + hue;
      for (const under of ['--bg', '--surface', '--surface-2']) {
        assert.ok(tones.contrast(now['--ink'], now[under]) >= 7, where + ' words on ' + under);
        assert.ok(tones.contrast(now['--ink-2'], now[under]) >= 4.5, where + ' quieter words on ' + under);
        assert.ok(tones.contrast(now['--h-idle'], now[under]) >= 4.5, where + ' links on ' + under + ' ' + now['--h-idle']);
      }
      assert.ok(tones.contrast(now['--h-idle'], now['--accent-ink']) >= 4.5, where + ' words on a lit button');
    }
  }
});

test('only a hue from the list or a number is a colour, and the standard look sets nothing', () => {
  const { tones } = room();
  assert.strictEqual(tones.hueOf('standard'), null); assert.strictEqual(tones.hueOf('green'), 150); assert.strictEqual(tones.hueOf('40'), 40);
  for (const wrong of ['360', '-1', 'red', '#fff', undefined, '']) assert.strictEqual(tones.hueOf(wrong), null);
});

test('sizes in the style sheet grow by one number, and only the ones in pixels', () => {
  const { tones } = room();
  assert.strictEqual(tones.sized('14px'), 'calc(14px*var(--text-size,1))');
  assert.strictEqual(tones.sized('clamp(12px,2vw,20px)'), 'calc(clamp(12px,2vw,20px)*var(--text-size,1))');
  for (const other of ['1.2em', 'inherit', '90%', 'calc(14px*var(--text-size,1))']) assert.strictEqual(tones.sized(other), '');
});

test('the colours and the shortcuts are the same ones the app keeps', () => {
  const { tones, custom } = room(), py = fs.readFileSync(path.join(__dirname, '..', 'jcc', 'customise.py'), 'utf8');
  for (const [name, hue] of Object.entries(tones.HUES)) assert.ok(py.includes('"' + name + '": ' + hue), name);
  for (const [id, key] of Object.entries(custom.values.keys)) assert.ok(py.includes('"' + id + '": "' + key + '"'), id + ' ' + key);
});

test('the usual shortcuts work, and a changed one takes the place of the old', () => {
  const usual = room().custom;
  assert.strictEqual(usual.keyFor(press('k')), 'search'); assert.strictEqual(usual.keyFor(press('O', { shiftKey: true })), 'new'); assert.strictEqual(usual.keyFor(press('k', { ctrlKey: false, metaKey: true })), 'search');
  assert.strictEqual(usual.keyFor(press('/', { shiftKey: true, code: 'Digit7' })), 'keys', 'a sign that needs Shift on this keyboard is still that sign');
  for (const none of [press('k', { ctrlKey: false }), press('k', { altKey: true }), press('K', { shiftKey: true }), press('c')]) assert.strictEqual(usual.keyFor(none), '');
  const mine = room({ keys: { ...usual.values.keys, search: 'Ctrl+J', side: '', files: 'F2' } }).custom;
  assert.strictEqual(mine.keyFor(press('j')), 'search'); assert.strictEqual(mine.keyFor(press('k')), ''); assert.strictEqual(mine.keyFor(press('b')), '');
  assert.strictEqual(mine.keyFor({ key: 'F2', code: 'F2' }), 'files');
  assert.ok(!mine.shortcuts().some(([label]) => /chat list/.test(label)), 'one without keys is not in the list of shortcuts');
});

test('a shortcut that already means something is refused with the reason', () => {
  const { wrong } = room().custom;
  assert.match(wrong('Ctrl+C', 'new'), /every window/); assert.match(wrong('Ctrl+K', 'new'), /Search your chats/); assert.match(wrong('x', 'new'), /Use Ctrl/);
  assert.strictEqual(wrong('Ctrl+K', 'search'), ''); assert.strictEqual(wrong('Ctrl+J', 'new'), '');
});

test('the greeting goes by the clock and the name, or is what its owner wrote', () => {
  const when = hour => new Date(2026, 0, 5, hour);
  const hello = room({ greeting: 'hello', call_me: 'Sam' }).custom;
  assert.match(hello.greeting(when(8)), /^Good morning, Sam\./); assert.match(hello.greeting(when(13)), /^Good afternoon/); assert.match(hello.greeting(when(2)), /^Good evening/);
  assert.strictEqual(room({ greeting: 'own', greeting_text: 'Back to work.' }).custom.greeting(), 'Back to work.');
  assert.strictEqual(room({ greeting: 'none' }).custom.greeting(), '');
});

test('the older layers are told how much may move', () => {
  const none = room({ movement: 'none' }); assert.ok(none.classes.has('quiet')); assert.strictEqual(none.kept['jcc-motion'], 'off');
  const less = room({ movement: 'less' }); assert.ok(!less.classes.has('quiet')); assert.strictEqual(less.kept['jcc-motion'], 'off');
  assert.strictEqual(room().kept['jcc-motion'], 'system');
});

test('the buttons at the top come in the chosen order, and one whose panel is not there is left out', () => {
  const { custom } = room({ buttons: ['agents', 'files', 'security'] });
  assert.deepStrictEqual([...custom.top([{ id: 'files' }, { id: 'terminal' }, { id: 'agents' }])].map(p => p.id), ['agents', 'files']);
});
