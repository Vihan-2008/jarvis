// The song visualiser (jcc/static/nova-music.js): what it makes of sound, when it listens, and that it lets go again.
const { test } = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const read = (...name) => fs.readFileSync(path.join(__dirname, '../jcc', ...name), 'utf8');

function page({ on = null, system = 'win32', hidden = false, still = false, refuse = false } = {}) {
  const kept = new Map(on === null ? [] : [['nv-visualiser', on]]), did = { asked: 0, stopped: [], meter: 0, aborted: 0, told: [] }, heard = {};
  const track = kind => ({ kind, readyState: 'live', stop() { did.stopped.push(kind); } });
  const video = track('video'), audio = track('audio');
  const context = { console, Math, Float32Array, Uint8Array, Number, Error, Promise, performance, setTimeout: () => 0, clearTimeout() {}, TextDecoder, TOKEN: 't',
    AbortController: class { signal = {}; abort() { did.aborted++; } }, MutationObserver: class { observe() {} }, MediaStream: class {},
    AudioContext: class { sampleRate = 48000; createAnalyser() { return { frequencyBinCount: 1024, getByteFrequencyData: b => b.fill(0) }; } createMediaStreamSource() { return { connect: to => { did.connected = to; } }; } close() { did.stopped.push('context'); return Promise.resolve(); } },
    fetch: async () => { did.meter++; return { ok: true, body: { getReader: () => ({ read: () => new Promise(() => {}) }) } }; },
    navigator: { mediaDevices: { getDisplayMedia: async () => { did.asked++; if (refuse) throw Error('no'); return { getVideoTracks: () => [video], getAudioTracks: () => [audio], removeTrack() {} }; } } },
    localStorage: { getItem: k => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v) }, addEventListener: (k, f) => { heard[k] = f; },
    document: { hidden, body: { classList: { contains: () => false } }, addEventListener: (k, f) => { heard[k] = f; } } };
  context.window = { NovaCore: { music: tell => did.told.push(tell) }, jarvisShell: system && { system }, matchMedia: () => ({ matches: still, addEventListener() {} }) };
  vm.createContext(context); vm.runInContext(read('static', 'nova-music.js'), context);
  return { music: context.window.NovaMusic, did, heard, document: context.document, kept };
}
const settle = () => new Promise(done => setTimeout(done, 5));

test('a low note stands at the front and a high one at the back', () => {
  const { music } = page();
  for (const [hertz, low, high] of [[60, 0, 6], [440, 11, 15], [5000, 26, 28]]) {
    const bins = new Uint8Array(1024); bins[Math.round(hertz / (24000 / 1024))] = 255;
    const bars = [...music.spectrum(bins, 48000)], top = bars.indexOf(Math.max(...bars));
    assert.ok(top >= low && top <= high, hertz + ' Hz is at bar ' + top);
  }
});
test('quiet music moves it as much as loud music, and silence leaves it at rest', () => {
  const { music } = page(), at = volume => { const move = music.mover(); let last; for (let i = 0; i < 60; i++) last = move(new Float32Array(32).fill(volume), 1 / 60); return last.level; };
  assert.ok(Math.abs(at(0.9) - at(0.05)) < 0.05);
  const move = music.mover(); assert.equal(move(new Float32Array(32), 1 / 60), null);
  move(new Float32Array(32).fill(0.5), 1 / 60);
  assert.ok(move(new Float32Array(32), 1 / 60), 'a short pause in a song does not switch it off');
  for (let i = 0; i < 60; i++) move(new Float32Array(32), 1 / 60);
  assert.equal(move(new Float32Array(32), 1 / 60), null);
});
test('with loudness only, a beat travels back around the ring', () => {
  const { music } = page(), back = music.trail(0.05); let line = back(1, 0.01);
  assert.ok(line[0] > 0.9); for (let i = 0; i < 10; i++) line = back(0, 0.05);
  const at = [...line].indexOf(Math.max(...line)); assert.ok(at >= 9 && at <= 11, 'after half a second it is at bar ' + at);
});
test('it listens to nothing until it is switched on, or while nobody can see it, or where motion is unwanted', async () => {
  for (const how of [{}, { on: '0' }]) { const { did } = page(how); await settle(); assert.deepEqual([did.asked, did.meter], [0, 0]); }
  for (const how of [{ hidden: true }, { still: true }]) { const { music, did } = page(how); music.set(true); await settle(); assert.deepEqual([did.asked, did.meter], [0, 0]); }
});
test('it keeps the sound only, plays nothing, and lets go when it is switched off or hidden', async () => {
  const { music, did, heard, document } = page(); music.set(true); await settle();
  assert.equal(music.source, 'sound'); assert.deepEqual(did.stopped, ['video']); assert.equal(did.connected.frequencyBinCount, 1024, 'the sound goes to the measuring and nowhere else');
  document.hidden = true; heard.visibilitychange(); assert.equal(music.source, ''); assert.deepEqual(did.stopped, ['video', 'audio', 'context']);
  assert.equal(did.told.at(-1), null);
});
test('in a browser, on a Mac, or when the sound is refused, it follows the loudness instead', async () => {
  for (const how of [{ system: '' }, { system: 'darwin' }, { refuse: true }]) {
    const { music, did } = page(how); music.set(true); await settle();
    assert.equal(music.source, 'level'); assert.equal(did.meter, 1); music.set(false); assert.equal(did.aborted, 1);
  }
});
test('the window lets only its own page hear the speakers, and never gives it the screen', () => {
  const code = read('window', 'main.js'), from = code.indexOf('setDisplayMediaRequestHandler'), part = code.slice(from, code.indexOf('setPermissionRequestHandler', from));
  const run = (frame, { windows = true, audio = true } = {}) => {
    let given, handler; const main = { mainFrame: { frameTreeNodeId: 1 } };
    new Function('all', 'windows', 'alive', 'WINDOWS', 'ours', 'listener', 'all.' + part.slice(0, part.lastIndexOf('all.')))(
      { setDisplayMediaRequestHandler: f => { handler = f; } }, { main: { webContents: main } }, () => true, windows, () => true, (page, address) => windows && address.startsWith('http://127.0.0.1:1/') && page === main);
    handler({ frame, audioRequested: audio }, answer => { given = answer; }); return given;
  };
  const own = { frameTreeNodeId: 1, url: 'http://127.0.0.1:1/' };
  assert.deepEqual(run(own), { video: own, audio: 'loopback' });
  assert.equal(run({ frameTreeNodeId: 2, url: 'http://127.0.0.1:1/preview/a' }), null);
  assert.equal(run({ frameTreeNodeId: 1, url: 'https://example.com/' }), null);
  assert.equal(run(own, { windows: false }), null); assert.equal(run(own, { audio: false }), null); assert.equal(run(null), null);
});
