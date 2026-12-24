// The hologram maker's list in the window (nova-core.js) and what "Surprise me" can come up with (nova-maker.js).
const test = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const read = name => fs.readFileSync(path.join(__dirname, '..', 'jcc', 'static', name), 'utf8');
const mine = (id, stamp = 1) => ({ id, name: id.slice(4), stamp, settings: { shape: 2, made: 1, around: 0, move: 0, hue: 10, hue2: 20, vivid: 60, glow: 40, ripple: 0, twist: 0, speed: 40 } });

function room(made = [], kept = {}) {
  const context = { console, PREFS: { made, ...kept }, localStorage: { getItem: k => kept[k] ?? null, setItem: (k, v) => { kept[k] = v; } }, matchMedia: () => ({ matches: false, addEventListener() {} }), navigator: {}, performance, setTimeout, clearTimeout,
    requestAnimationFrame: () => 1, cancelAnimationFrame() {}, addEventListener() {}, dispatchEvent() {}, Event: class {}, Image: class {}, location: { search: '', href: 'http://127.0.0.1/' },
    document: { hidden: false, currentScript: null, documentElement: { dataset: {}, style: {} }, body: { classList: { contains: () => false } }, addEventListener() {}, createElement: () => ({ style: {} }), querySelector: () => null } };
  context.window = context; vm.createContext(context); vm.runInContext(read('nova-core.js') + ';window.NovaCore=NovaCore', context); context.kept = kept; return context;
}

test('the ones its owner made are in the list, with their own pictures', () => {
  const { NovaCore: core } = room([mine('own-0000000a', 7)], { 'nv-hologram': 'own-0000000a' });
  assert.strictEqual(core.id, 'own-0000000a'); assert.strictEqual(core.all.length, core.LIST.length + 1); assert.strictEqual(core.all.at(-1).line, 'Made by you');
  assert.match(core.picture('own-0000000a', true), /own-0000000a-day\.webp\?7$/); assert.strictEqual(core.recipe.shape, 2);
});

test('one that is gone gives way to the first, and one chosen in another window is followed', () => {
  const place = room([mine('own-0000000a')], { 'nv-hologram': 'own-0000000a' }), core = place.NovaCore;
  core.keep([]); assert.strictEqual(core.id, 'singularity');
  place.kept['nv-hologram'] = 'own-0000000b'; core.keep([mine('own-0000000b')]); assert.strictEqual(core.id, 'own-0000000b');
  core.keep(null); assert.strictEqual(core.own.length, 0);
});

test('trying settings out changes what is drawn and not what is chosen', () => {
  const { NovaCore: core } = room();
  core.try({ shape: 5 }); assert.strictEqual(core.recipe.shape, 5); assert.strictEqual(core.recipe.glow, 40); assert.strictEqual(core.id, 'singularity');
  core.try(null); assert.strictEqual(core.recipe.shape, 0);
});

test('a surprise is always one that can be kept', () => {
  const place = room(); vm.runInContext(read('nova-maker.js'), place);
  const most = { shape: 6, made: 4, around: 3, move: 3, hue: 359, hue2: 359 };
  for (let i = 0; i < 500; i++) for (const [name, value] of Object.entries(place.NovaMaker.chance())) assert.ok(Number.isInteger(value) && value >= 0 && value <= (most[name] ?? 100), name + ' ' + value);
});

test('words set the numbers, and only those they are about', () => {
  const place = room(); vm.runInContext(read('nova-maker.js'), place);
  const from = { shape: 0, made: 2, around: 1, move: 0, hue: 265, hue2: 190, vivid: 62, glow: 45, ripple: 12, twist: 0, speed: 35 }, say = (text, was = from) => { const s = place.NovaMaker.fromWords(text, was)?.to ?? null; return s && Object.fromEntries(Object.entries(s).filter(([k, v]) => v !== was[k])); };
  const is = (text, want) => assert.strictEqual(JSON.stringify(say(text)), JSON.stringify(want), text);
  is('A slow glass ring in teal, with moons', { shape: 3, made: 1, around: 2, hue: 188, hue2: 200, vivid: 78, ripple: 0, speed: 14 });
  is('golden cube', { shape: 1, made: 0, around: 0, hue: 88, hue2: 75, vivid: 78, ripple: 0 });
  is('blue and pink silk knot', { shape: 4, made: 3, around: 0, hue: 258, hue2: 6, vivid: 78, ripple: 0 });
  is('silver ball', { made: 0, around: 0, vivid: 6, ripple: 0 });
  is('brighter and faster', { glow: 70, speed: 60 });
  is('a gold glass cube', { shape: 1, made: 1, around: 0, hue: 88, hue2: 75, vivid: 78, ripple: 0 });
  is('less bright', { glow: 20 }); is('slower and less bright', { glow: 20, speed: 10 }); is('more twisted', { twist: 25 }); is('not so slow', { speed: 60 });
  is('no rings please, and faster', { around: 0, speed: 60 }); is('without ripples', { ripple: 0 }); is('make it red', { hue: 30, hue2: 26, vivid: 78 });
  assert.strictEqual(place.NovaMaker.fromWords('not shiny', from), null); assert.strictEqual(say('blue, not shiny').made, undefined);
  assert.deepStrictEqual([...place.NovaMaker.fromWords('a pink heart that beats', from).unknown], ['heart', 'beats']);
  assert.deepStrictEqual([...place.NovaMaker.fromWords('a slow glass ring in teal, please', from).unknown], []);
  is('a ball with rings', { ripple: 0 });
  assert.strictEqual(say('my grandmother'), null); assert.strictEqual(say('<script>'), null); assert.strictEqual(say('coloured'), null);
  for (const text of ['brighter', 'dimmer', 'faster']) assert.ok(Object.values(place.NovaMaker.fromWords(text, { ...from, glow: 100, speed: 95 }).to).every(v => v >= 0 && v <= 359));
});
