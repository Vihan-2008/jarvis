// Keeping a box on its thing (nova-camera.js), on made-up pictures: it follows, it lets go when the thing is gone, and a
// name from a model is never markup.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const code = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-camera.js'), 'utf8'), T = require('../jcc/static/nova-camera.js');
const W = 240, H = 135;
// A table with a grain, and things on it: each {x, y, s, look} in pixels, drawn as a pattern of its own.
function scene(things, light = 0) {
  const rgba = new Uint8ClampedArray(W * H * 4); let seed = 7; const noise = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    let v = 120 + 14 * Math.sin(y / 5) + 6 * Math.sin(x / 23) + noise() * 8;
    for (const t of things) { const u = (x - t.x) / t.s, w = (y - t.y) / t.s; if (Math.abs(u) < .5 && Math.abs(w) < .5) v = 110 + 90 * Math.sin(u * 9 * t.look) * Math.cos(w * 7 + t.look) + noise() * 6; }
    rgba.fill(Math.max(0, Math.min(255, v + light)), (y * W + x) * 4, (y * W + x) * 4 + 3);
  }
  return T.gray(W, H, rgba);
}
const box = t => ({ x: (t.x - t.s / 2) / W, y: (t.y - t.s / 2) / H, w: t.s / W, h: t.s / H });
const mug = { x: 70, y: 60, s: 34, look: 1 }, phone = { x: 160, y: 70, s: 30, look: 2.3 };

test('a box stays on its thing while it moves and the light changes', () => {
  const still = scene([mug, phone]), t = T.start('mug', box(mug), still, still); let at = { ...mug };
  for (let i = 1; i <= 40; i++) { at = { ...mug, x: 70 + 45 * Math.sin(i / 9), y: 60 + 20 * Math.sin(i / 6) }; assert.ok(T.step(t, scene([at, phone], i)), 'step ' + i); }
  assert.ok(Math.hypot(t.x - at.x, t.y - at.y) < 4, `${t.x},${t.y} for ${at.x},${at.y}`); assert.ok(Math.abs(t.w - mug.s) < 6, 'and keeps its size');
});

test('it is found where it is now, not where it was on the still', () => {
  const moved = { ...mug, x: 130, y: 90 }, t = T.start('mug', box(mug), scene([mug]), scene([moved])); assert.ok(t && Math.hypot(t.x - 130, t.y - 90) < 3);
});

test('while the AI took its time it is followed through the pictures in between, past another just like it', () => {
  const path = i => ({ ...mug, x: 40 + i * 4 }), twin = { ...mug, x: 40, y: 104 }, last = 38, trail = []; for (let i = 1; i < last; i++) trail.push(scene([path(i), ...(i > 6 ? [twin] : [])]));
  const still = scene([path(0)]), now = scene([path(last), twin]);
  const t = T.start('mug', box(path(0)), still, now, trail); assert.ok(t && Math.hypot(t.x - path(last).x, t.y - 60) < 3, 'on the one that was asked about');
  assert.equal(T.start('mug', box(path(0)), still, scene([]), trail.slice(0, 5).concat(Array(8).fill(scene([])))), null, 'gone meanwhile is gone');
});

test('gone, it loses its box, and another thing does not get it', () => {
  const still = scene([mug, phone]); assert.equal(T.start('mug', box(mug), still, scene([phone])), null);
  const t = T.start('mug', box(mug), still, still); let steps = 0; while (T.step(t, scene([phone])) && steps < 30) steps++; assert.ok(steps < 8, 'within a second');
});

test('hidden for a moment, it keeps it', () => {
  const still = scene([mug]), t = T.start('mug', box(mug), still, still); for (let i = 0; i < 3; i++) assert.ok(T.step(t, scene([]))); assert.ok(T.step(t, still)); assert.equal(t.bad, 0); assert.ok(Math.hypot(t.x - mug.x, t.y - mug.y) < 3);
});

test('a hand that passes in front does not take the box along', () => {
  const keys = { ...mug, x: 90, y: 70, s: 50 }, hand = x => ({ x, y: 80, s: 44, look: .2 }), still = scene([keys, hand(124)]), trail = []; for (let i = 1; i < 14; i++) trail.push(scene([keys, hand(124 + i * 6)]));
  const now = scene([keys, hand(215)]), t = T.start('keys', box(keys), still, now, trail); assert.ok(!t || Math.hypot(t.x - 90, t.y - 70) < 5, 'on its thing or nowhere');
  const live = T.start('keys', box(keys), scene([keys]), scene([keys])); for (let x = 20; x < 220; x += 5) if (!T.step(live, scene([keys, hand(x)]))) return; assert.ok(Math.hypot(live.x - 90, live.y - 70) < 5);
});

test('lost on the way, it is not given to something that only looks much like it', () => {
  const still = scene([mug]), away = Array.from({ length: 12 }, () => scene([])); assert.equal(T.start('mug', box(mug), still, scene([{ ...mug, x: 150, look: 1.12 }]), away), null);
  const back = T.start('mug', box(mug), still, scene([{ ...mug, x: 120 }]), away); assert.ok(back && Math.hypot(back.x - 120, back.y - 60) < 4, 'the thing itself, put back elsewhere, is');
});

test('names go in as text, and the camera is let go everywhere it has to be', () => {
  assert.ok(!/innerHTML/.test(code), 'nothing here is markup'); assert.match(code, /node\('span', '', row\.name\)/);
  assert.match(code, /visibilitychange/); assert.match(code, /pagehide/); assert.match(code, /audio: false/);
  const main = fs.readFileSync(path.join(__dirname, '../jcc/window/main.js'), 'utf8');
  assert.match(main, /'lock-screen', 'suspend'\]\) powerMonitor\.on\(what, noCamera\)/); assert.match(main, /hide\|minimize\/\.test\(what\)\) noCamera\(\)/);
});

test('only JARVIS\'s own page in its main window may use the camera', () => {
  const main = fs.readFileSync(path.join(__dirname, '../jcc/window/main.js'), 'utf8'), from = main.indexOf('function rules()'), rules = main.slice(from, main.indexOf("all.on('will-download'", from)) + '}';
  const page = { getURL: () => 'http://127.0.0.1:8765/' }, other = { getURL: () => 'http://127.0.0.1:8765/' }; let ask, check;
  const context = { URL, WINDOWS: true, windows: { main: { webContents: page } }, alive: w => !!w, ours: a => String(a).startsWith('http://127.0.0.1:8765'), session: { defaultSession: { setDisplayMediaRequestHandler: () => {}, setPermissionRequestHandler: f => { ask = f; }, setPermissionCheckHandler: f => { check = f; } } } };
  vm.createContext(context); vm.runInContext(rules + ';rules()', context);
  const may = (who, url, types = ['video'], top = true) => { let said; ask(who, 'media', v => { said = v; }, { requestingUrl: url, isMainFrame: top, mediaTypes: types }); return said; }, home = 'http://127.0.0.1:8765/';
  assert.equal(may(page, home), true); assert.equal(may(page, home, ['audio']), true); assert.equal(may(other, home, ['audio']), true);
  for (const [who, url, top] of [[other, home, true], [page, home, false], [page, home + 'preview/x', true], [page, 'https://evil.test/', true]]) assert.equal(may(who, url, ['video'], top), false, url);
  assert.equal(check(page, 'media', home, { isMainFrame: true, mediaType: 'video' }), true); assert.equal(check(other, 'media', home, { isMainFrame: true, mediaType: 'video' }), false); assert.equal(check(null, 'media', home, { isMainFrame: true, mediaType: 'video' }), false);
});

test('what the panel cuts off altogether has no name left hanging at its edge', () => {
  assert.ok(T.shows(20, 100, 400)); assert.ok(T.shows(-60, 100, 400), 'half in sight still counts'); assert.ok(T.shows(380, 100, 400)); assert.ok(T.shows(50, 9, 400), 'a small thing in full');
  assert.ok(!T.shows(400, 100, 400)); assert.ok(!T.shows(-95, 100, 400), 'a sliver does not'); assert.ok(!T.shows(-200, 100, 400));
  assert.match(code, /classList\.toggle\('aside'/); assert.match(fs.readFileSync(path.join(__dirname, '../jcc/static/nova-camera.css'), 'utf8'), /\.aside\)\{opacity:0\}/);
});
