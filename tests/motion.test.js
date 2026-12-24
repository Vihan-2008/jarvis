/* The two springs everything moves by (nova.css, nova-motion.js), and how a button gives under the finger. */
const test = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const at = name => fs.readFileSync(path.join(__dirname, '../jcc/static', name), 'utf8').replace(/\r\n/g, '\n');
const css = at('nova.css'), points = name => css.match(new RegExp('\\n  --' + name + ':linear\\(([^)]*)\\)'))[1].split(',').map(Number);

test('the curves in the stylesheet are the springs they are said to be', () => {
  const spring = z => { const far = z >= 1 ? 9.23 : -Math.log(.002) / z, w = Math.sqrt(1 - z * z);
    return Array.from({ length: 29 }, (_, i) => { const t = far * i / 28; return z >= 1 ? 1 - (1 + t) * Math.exp(-t) : 1 - Math.exp(-z * t) * (Math.cos(w * t) + z / w * Math.sin(w * t)); }); };
  for (const [name, damping] of [['ease', 1], ['pop', .7]]) {
    const drawn = points(name), meant = spring(damping); assert.equal(drawn.length, 29); assert.equal(drawn[0], 0); assert.equal(drawn.at(-1), 1);
    drawn.forEach((v, i) => assert(Math.abs(v - meant[i]) < .003, name + ' at ' + i + ': ' + v + ', not ' + meant[i]));
  }
  assert(Math.max(...points('ease')) <= 1, 'what slides never goes past its end: a gap would show behind it');
});

function world({ calm = false } = {}) {
  const heard = {}, moves = [];
  const button = { scale: 'none', disabled: false, isConnected: true, getAttribute: () => null, closest() { return this; }, getBoundingClientRect: () => ({ width: 36, height: 36 }),
    animate(frames, how) { const m = { frames, how, cancelled: false, cancel() { this.cancelled = true; } }; moves.push(m); return m; } };
  const window = {}, box = { window, performance, Number, Math, parseFloat, CSS: { supports: () => true }, matchMedia: () => ({ matches: calm }), document: { documentElement: { root: 1 }, body: { classList: { contains: () => false } } },
    getComputedStyle: node => node.root ? { getPropertyValue: name => name === '--mid' ? '.42s' : 'linear(0,1)' } : { scale: node.scale }, addEventListener: (name, fn) => { heard[name] = fn; } };
  vm.runInNewContext(at('nova-motion.js'), box);
  return { heard, moves, button, press: more => heard.pointerdown({ button: 0, isPrimary: true, target: button, ...more }), motion: window.NovaMotion };
}

test('a button goes in at once when it is pressed, and springs back when it is let go', () => {
  const w = world(); w.press(); assert.equal(w.moves.length, 1); assert.deepEqual([w.moves[0].frames[1].scale, w.moves[0].how.duration], [0.9, 90]);
  w.button.scale = '0.9'; w.heard.pointerup(); assert(w.moves[0].cancelled); assert.equal(w.moves.length, 2);
  assert.deepEqual(Array.from(w.moves[1].frames, f => f.scale), [0.9, 1]); assert.equal(w.moves[1].how.duration, 420);
  w.heard.pointerup(); assert.equal(w.moves.length, 2, 'let go once');
});
test('a quick tap still goes all the way in, so that it is seen', () => {
  const w = world(); w.press(); w.button.scale = '0.98'; w.heard.pointerup(); assert.deepEqual(Array.from(w.moves[1].frames, f => f.scale), [0.98, 0.9, 1]);
});
test('pressed again on its way back, it goes on from where it is', () => {
  const w = world(); w.press(); w.button.scale = '0.95'; w.press(); assert.equal(w.moves.at(-1).frames[0].scale, 0.95);
});
test('nothing moves for a switched-off button, the other mouse button, or somebody who asked for less movement', () => {
  const off = world(); off.button.disabled = true; off.press(); const right = world(); right.press({ button: 2 }); const calm = world({ calm: true }); calm.press();
  assert.deepEqual([off, right, calm].map(w => w.moves.length), [0, 0, 0]);
});
test('every page that has the window has its movements', () => {
  assert.match(at('desktop.html'), /src="\/nova-motion\.js"/); assert.match(fs.readFileSync(path.join(__dirname, '../jcc/gui.py'), 'utf8'), /"\/nova-motion\.js"/);
});
test('what the first message needs is drawn beforehand, too faint to see and out of the way', () => {
  const rule = css.match(/\n\.nv-practice\{([^}]*)\}/)[1]; assert.match(rule, /opacity:\.004/); assert.match(rule, /pointer-events:none/); assert.match(css, /\.nv-practice \.box\{\n  background:linear/);
  const code = at('nova-motion.js'); assert.match(code, /stage\.inert = true/); assert.match(code, /stage\.remove\(\)/);
});
test('touching the hologram makes it answer, and what is pressed on top of it does not', () => {
  const nova = at('nova.js'), start = nova.indexOf("addEventListener('click', event => {\n  if (!body.classList.contains('nv-home')"), code = nova.slice(start, nova.indexOf('\n});', start) + 4);
  let hear, count = 0; const on = new Set(['nv-home']), stage = { firstChild: { animate() {} }, getBoundingClientRect: () => ({ x: 0, y: 0, width: 400, height: 400 }) };
  vm.runInNewContext(code, { addEventListener: (_, fn) => { hear = fn; }, body: { classList: { contains: c => on.has(c) } }, stage, Math, window: { NovaCore: { pulse() { count++; } }, NovaMotion: { calm: () => false } } });
  const click = (x, y, over = null) => hear({ clientX: x, clientY: y, target: { closest: () => over } });
  click(210, 190); assert.equal(count, 1); click(390, 200); click(200, 200, {}); on.clear(); click(200, 200); assert.equal(count, 1);
});
test('while a reply is written, half a table and a list mark without words are held back', () => {
  const nova = at('nova.js'), start = nova.indexOf('function soFar(text)'), soFar = vm.runInNewContext('(' + nova.slice(start, nova.indexOf('\n}\n', start) + 2) + ')');
  const table = '| When | What |\n|---|---|\n| Mon | Slides |';
  assert.equal(soFar('Here:\n\n| When | Wh'), 'Here:\n'); assert.equal(soFar('Here:\n\n| When | What |\n|--'), 'Here:\n');
  assert.equal(soFar('Here:\n\n' + table), 'Here:\n\n' + table); assert.equal(soFar('- one\n-'), '- one'); assert.equal(soFar('- one\n- t'), '- one\n- t');
  assert.equal(soFar('```\n| a'), '```\n| a'); assert.equal(soFar(''), '');
});
