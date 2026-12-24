// Another app over its panel (nova-apps.js): when it may be seen, and where. Its window lies over whatever JARVIS draws,
// so "may it be seen here?" is what keeps a question, Stop and the message box in reach.
const { test } = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, '../jcc/static/' + name), 'utf8'), H = require('../jcc/static/nova-apps.js');
const box = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height });
const ROOM = box(0, 0, 1280, 800), BODY = box(180, 130, 770, 320), IN = (r, x, y) => x >= r.left && x < r.right && y >= r.top && y < r.bottom;
const free = (r, { room = ROOM, keep = [], over = [] } = {}) => H.free(r, room, keep, (x, y) => over.some(o => IN(o, x, y)) ? 'other' : 'body', top => top === 'body');

test('with nothing in the way it is seen', () => assert.ok(free(BODY)));

test('the smallest button on top of it anywhere, also at an edge, sends it out of sight', () => {
  for (let x = BODY.left - 20; x < BODY.right; x += 37) for (let y = BODY.top - 20; y < BODY.bottom; y += 29) assert.ok(!free(BODY, { over: [box(x, y, 28, 28)] }), `${x},${y}`);
  assert.ok(free(BODY, { over: [box(BODY.right + 1, BODY.top, 28, 28)] }), 'beside it is no reason');
});

test('Mute, Stop, the message box and a question are never under it, also where the panel itself lies over them', () => {
  assert.ok(!free(BODY, { keep: [box(400, 445, 300, 40)] }));
  assert.ok(free(BODY, { keep: [box(400, 451, 300, 40), box(0, 0, 0, 0)] }), 'what is not shown does not count');
});

test('half scrolled away, or too small to use, it is not seen', () => {
  assert.ok(!free(BODY, { room: box(170, 200, 800, 400) })); assert.ok(!free(box(180, 130, 770, 30)));
});

test('its place in the window is in whole pixels of the screen, with no gap at the far edges', () => {
  assert.deepEqual(H.frame(box(10.4, 20.4, 100.4, 50.4), 1), [10, 20, 101, 51]);
  for (const scale of [1, 1.25, 1.5, 1.75, 2]) { const r = box(33.3, 71.7, 640.2, 377.7), [x, y, w, h] = H.frame(r, scale); assert.ok(Math.abs(x + w - r.right * scale) <= .5 && Math.abs(y + h - r.bottom * scale) <= .5 && [x, y, w, h].every(Number.isInteger)); }
});

test('it is wired in: the page loads it, the voice passes its news on, and what must stay in reach is named', () => {
  const code = read('nova-apps.js'); assert.match(read('desktop.html'), /nova-camera\.js"><\/script><script src="\/nova-apps\.js/); assert.match(read('nova-voice.js'), /k === 'app'.*N\.apps\?\.hear/);
  const reach = code.match(/REACH = '([^']+)'/)[1].split(','); for (const one of ['.nv-voice-keys', '.composer', '.nv-asks']) assert.ok(reach.includes(one), one);
  for (const one of ['nv-voice-keys', 'nv-asks']) assert.ok(read('nova-voice.js').includes(one) || read('nova-permissions.js').includes(one), one + ' is still called that');
  assert.match(code, /do: 'fresh'/, 'a page that loads again gives everything back'); assert.doesNotMatch(code, /innerHTML/, 'a name of an app is never markup');
});

test('the side column is as wide in the styles as in the code', () => {
  const wide = read('nova-pullup.js').match(/const BESIDE = (\d+)/)[1]; assert.match(read('nova-pullup.css'), new RegExp(`nv-app-wide[^}]*\\.composer-wrap\\{[^}]*width:${wide}px`));
});
