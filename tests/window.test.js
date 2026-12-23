// JARVIS's own app window (jcc/window): where its windows go, and how it makes sure it is talking to JARVIS.
const test = require('node:test'), assert = require('node:assert'), fs = require('fs'), os = require('os'), path = require('path'), http = require('http'), crypto = require('crypto');
const place = require('../jcc/window/place.js'), { Service } = require('../jcc/window/service.js');
const BIG = { x: 0, y: 0, width: 1920, height: 1040 }, SECOND = { x: 1920, y: 0, width: 1280, height: 984 };

test('the window program starts: nothing in it is used before it is there', () => {
  const load = `
    const Module = require('module'), real = Module._load;
    const any = () => new Proxy(function () {}, { get: (_, name) => name === 'then' ? undefined : any(), apply: () => any(), construct: () => any() });
    const app = new Proxy({}, { get: (_, name) => name === 'requestSingleInstanceLock' ? () => true : name === 'whenReady' ? () => new Promise(() => {}) : any() });
    Module._load = (name, ...rest) => name === 'electron' ? new Proxy({}, { get: (_, part) => part === 'app' ? app : any() }) : real(name, ...rest);
    require(${JSON.stringify(path.join(__dirname, '..', 'jcc', 'window', 'main.js'))}); console.log('started'); process.exit(0);`;
  const state = fs.mkdtempSync(path.join(os.tmpdir(), 'jarvis-window-'));
  const ran = require('child_process').spawnSync(process.execPath, ['-e', load, '--', '--jarvis-state=' + state, '--jarvis-port=1'], { encoding: 'utf8', timeout: 20000 });
  fs.rmSync(state, { recursive: true, force: true });
  assert.equal(ran.stdout.trim(), 'started', ran.stderr);
});
test('the first time the window stands in the middle, and fills a small screen', () => {
  assert.deepEqual(place.main({}, [BIG]), { x: 320, y: 90, width: 1280, height: 860, max: false });
  assert.equal(place.main({}, [{ x: 0, y: 0, width: 1280, height: 680 }]).max, true);
});
test('it comes back where it was, on the screen it was on', () => {
  const saved = { x: 2000, y: 50, width: 1100, height: 700, max: false };
  assert.deepEqual(place.main(saved, [BIG, SECOND]), saved);
  const alone = place.main(saved, [BIG]);                                        // (that screen is gone)
  assert.ok(alone.x + alone.width <= 1920 && alone.y >= 0);
});
test('nonsense in the file is no place', () => {
  for (const saved of [null, [], { x: 'a' }, { x: 1, y: 1, width: 5, height: 5 }]) assert.equal(place.main(saved, [BIG]).width, 1280);
});
test('the listening window keeps its distance from the corner, wholly on the screen', () => {
  assert.deepEqual(place.panel(BIG, null), { x: 1920 - 400 - 12, y: 1040 - 88 - 12, width: 400, height: 88 });
  const put = place.panel(SECOND, [5000, 40]);
  assert.equal(put.x, 1920);
  assert.deepEqual(place.gapOf(BIG, place.panel(BIG, [70, 90])), [70, 90]);
});
test('the capsule grows upwards with what it says, and its foot stays put', () => {
  const low = place.panel(BIG, [12, 12]), tall = place.panel(BIG, [12, 12], 210);
  assert.equal(tall.height, 210);
  assert.equal(tall.y + tall.height, low.y + low.height);
  assert.equal(place.panel(BIG, null, 5000).height, 560);
  assert.equal(place.panel(BIG, null, 0).height, 88);
  assert.ok(place.panel({ x: 0, y: 0, width: 800, height: 200 }, null, 320).y >= 0);
});
test('the Chat bar grows with what is typed, within limits', () => {
  assert.equal(place.bar(BIG).height, 60);
  assert.equal(place.bar(BIG, 5000).height, 460);
  assert.ok(place.bar({ x: 0, y: 0, width: 800, height: 500 }, 460).y >= 0);
});

test('only the real JARVIS is believed', async t => {
  const state = fs.mkdtempSync(path.join(os.tmpdir(), 'jarvis-window-'));
  t.after(() => fs.rmSync(state, { recursive: true, force: true }));
  let sign = word => crypto.createHmac('sha256', 'the-key').update('jarvis-shell:' + word).digest('hex');
  const server = http.createServer((request, answer) => { let raw = ''; request.on('data', d => raw += d); request.on('end', () => answer.end(JSON.stringify({ proof: sign(JSON.parse(raw).word) }))); });
  await new Promise(done => server.listen(0, '127.0.0.1', done));
  t.after(() => server.close());
  const service = new Service(state, server.address().port);
  assert.equal(await service.hello(), '', 'no key, no JARVIS');
  fs.writeFileSync(path.join(state, 'tray-key'), 'the-key');
  assert.match(await service.hello(), /^[0-9a-f]{12}$/);
  sign = () => 'ab'.repeat(32);
  assert.equal(await service.hello(), '', 'a stranger on the port is not shown');
});
