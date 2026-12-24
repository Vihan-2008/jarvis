// "Answer only my voice": telling whose voice it was never holds anything up, only takes away, and leans towards its owner.
const { test } = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const read = name => fs.readFileSync(path.join(__dirname, '../jcc/static', name), 'utf8');
const voice = read('nova-voice.js'), between = (from, to) => voice.slice(voice.indexOf(from), voice.indexOf(to, voice.indexOf(from)));
const line = start => voice.slice(voice.indexOf(start), voice.indexOf('\n', voice.indexOf(start)));

// (The numbers come from Kaldi's own feature maker, which the model was taught with. The tray helper's are held to the same ones: tests/test_voiceprint.py.)
test('the sound is prepared as the model expects it', () => {
  const c = { self: {}, performance }; vm.createContext(c); vm.runInContext(read('nova-ears-worker.js') + ';this.make = whoseFeatures;', c);
  const [frames, bands] = c.make(Int16Array.from({ length: 8000 }, (_, i) => ((i * 7919) % 2001 - 1000) + Math.floor((i % 1600) * 3 * Math.sin(i * i * 0.00002) + 0.5)));
  assert.equal(frames, 48);
  for (const [f, b, want] of [[0, 0, 2.592], [0, 40, -0.418], [7, 3, 8.071], [20, 79, -0.101], [33, 11, -2.713], [47, 60, 0.066], [47, 20, -0.238]]) assert.ok(Math.abs(bands[f * 80 + b] - want) < 0.002, `${f},${b}: ${bands[f * 80 + b]} and not ${want}`);
});

function screen(over = {}) {
  const log = [], hints = [], notes = [], c = { log, hints, notes, speech: { whisper: 'a service', settings: {} }, localWrites: () => false, A: {}, options: { assistant: { name: 'JARVIS' }, hands_free: true }, voiceMode: true, capture: null,
    restTimer: 0, startedByYou: false, askedSomething: false, quietSince: 0, nameOnlyUntil: 0, overWork: false, capYou: { textContent: '' }, clearTimeout() {}, hint: t => hints.push(t), notify: t => notes.push(t), helperHears: () => false, engineDown: {}, brainAsked: null,
    ownWarm() {}, refreshBrain() {}, inSetup: () => false, turns: new Map(), judge: async () => null, sttPath: () => 'stt', post: async () => ({ text: c.said }), hear: async () => c.said, addressed: t => t, wakeWord: () => /^(?:hey )?jarvis\b(.*)/i,
    withoutName: t => t, setPhase: p => log.push(p), heard: (t, mode) => log.push(mode + ': ' + (t || 'nothing')), noteFalseStart() {}, speaker: { hold() {}, active: () => false }, listen() {}, said: '', answer: { else: true }, asked: 0,
    E: { whose: { on: () => c.on !== false, begin: () => { c.asked++; return c.answer; } } }, ...over };
  c.dual = o => { c.o = o; c.feed = { ears: () => c.ears !== false, again: () => false, finish() {}, reset() {} }; return c.feed; };
  vm.createContext(c);
  vm.runInContext([line('const YES'), line('const NO'), line('const STOP_NOW'), line('const CONTROL_NOW'), between('let earlyTimes', 'let socket = null;')].join('\n') + ';this.make = localCapture; this.press = () => pressAgain();', c);
  c.turn = async (mode, said) => {
    c.said = said; log.length = 0; c.capture = { mode, feed: c.make(mode) };
    c.o.onPause(() => new Int16Array(10), { start: 0, end: 1 }); await c.o.onEnd(new Int16Array(10), 900, { start: 0, end: 1 });
    return log.at(-1);
  };
  return c;
}

test('what someone else says is left alone, and what its owner says is taken', async () => {
  const s = screen();
  assert.equal(await s.turn('command', 'Hey JARVIS, play some music'), 'command: nothing');
  assert.match(s.hints.at(-1), /didn’t sound like you/);
  s.answer = { else: false };
  assert.equal(await s.turn('command', 'Play some music'), 'command: Play some music');
});

test('nothing waits for the answer: not there in time, it counts as the owner', async () => {
  const s = screen(); s.answer = { else: false }; const late = s.answer;
  const taken = s.turn('command', 'Open Notepad'); setTimeout(() => { late.else = true; }, 20);
  assert.equal(await taken, 'command: Open Notepad');
});

test('anyone can stop JARVIS or say no, and a yes in another voice is not taken', async () => {
  const s = screen();
  assert.equal(await s.turn('barge', 'stop'), 'barge: stop');
  assert.equal(await s.turn('command', 'go to sleep'), 'command: go to sleep');
  assert.equal(await s.turn('confirm', 'no, wait'), 'confirm: no, wait');
  assert.equal(await s.turn('confirm', 'yes, do it'), 'confirm: nothing');
  assert.match(s.hints.at(-1), /press Yes/);
  assert.equal(await s.turn('barge', 'and then the hero said'), 'barge: nothing');
});

test('pressing Talk after being left alone takes the next thing said, and only that', async () => {
  const s = screen(); assert.equal(s.press(), false);
  assert.equal(await s.turn('command', 'What time is it'), 'command: nothing', 'opening the conversation with a press lets no TV in');
  s.press();
  assert.equal(await s.turn('command', 'What time is it'), 'command: What time is it');
  assert.equal(await s.turn('command', 'What time is it'), 'command: nothing');
});

test('switched off, dictating, or heard another way, nobody is asked whose voice it was', async () => {
  for (const [mode, over] of [['command', { on: false }], ['dictate', {}], ['command', { ears: false }], ['command', { E: null }]]) {
    const s = screen(over); assert.equal(await s.turn(mode, 'Open Notepad'), mode + ': Open Notepad'); assert.equal(s.asked, 0);
  }
});

test('no two functions of the voice screen share a name (the later one would silently take the place of the first)', () => {
  const names = [...voice.matchAll(/^(?:async )?function (\w+)\(/gm)].map(m => m[1]);
  assert.deepEqual(names.filter((n, i) => names.indexOf(n) !== i), []);
});

test('a TV heard first does not use up the press that opened the conversation', async () => {
  const s = screen({ startedByYou: true, heard: () => { s.startedByYou = false; } });
  await s.turn('command', 'and then the hero said'); assert.equal(s.startedByYou, true);
});

// The window's side of it (nova-ears.js), with the worker and the service faked.
function ears({ print, levels = [[0.8, 0.2], [2, 0.3]], voice = [1, 0], seconds = 2 } = {}) {
  const posts = [], workers = [], c = { posts, workers, console, performance, setInterval, clearInterval, Int16Array, Float32Array, WebAssembly, navigator: {}, TOKEN: 't', dispatchEvent() {}, addEventListener() {}, CustomEvent: class {} };
  c.window = c; c.NovaAudio = { hear: () => () => {} };
  c.fetch = async (url, o) => { const body = JSON.parse(o.body); posts.push(body.action); return { json: async () => (body.action === 'voice-print' ? { print: c.print, levels } : {}) }; };
  c.print = print;
  c.Worker = class { constructor() { workers.push(this); this.got = []; } terminate() { this.gone = true; } postMessage(m) {
    this.got.push(m.type);
    if (m.type === 'load') setImmediate(() => this.onmessage({ data: { type: 'ready' } }));
    if (m.type === 'whose') setImmediate(() => this.onmessage({ data: { type: 'voice', id: m.id, voice: c.voice && Float32Array.from(c.voice), seconds: c.seconds } }));
  } };
  c.voice = voice; c.seconds = seconds;
  vm.createContext(c); vm.runInContext(read('nova-ears.js'), c);
  const here = { hear: { ready: true }, whose: { ready: true } };
  c.sync = async on => { c.NovaEars.sync(here, { wanted: true, wake: false, local: false, whose: on }); for (let i = 0; i < 4; i++) await new Promise(done => setImmediate(done)); };
  c.ask = async () => { const a = c.NovaEars.whose.begin(new Int16Array(100)); assert.equal(a.else, false, 'until it is known, it is the owner'); for (let i = 0; i < 4; i++) await new Promise(done => setImmediate(done)); return a.else; };
  return c;
}

test('someone else is only someone plainly unlike the owner, with enough words to tell', async () => {
  const e = ears({ print: [1, 0] }); await e.sync(true);
  assert.equal(await e.ask(), false, 'the same voice');
  e.voice = [0.25, 0.968]; assert.equal(await e.ask(), true, 'two seconds of a voice unlike it');
  e.seconds = 1; assert.equal(await e.ask(), false, 'after one second it has to be further away than that');
  e.voice = [0.1, 0.995]; assert.equal(await e.ask(), true);
  e.seconds = 0.5; assert.equal(await e.ask(), false, 'too few words to tell');
  e.voice = null; assert.equal(await e.ask(), false, 'no answer');
});

test('switched off, the voice print is let go and its listener is stopped; deleted, nobody is kept out', async () => {
  const e = ears({ print: [1, 0], voice: [0, 1] }); await e.sync(false);
  assert.deepEqual([e.posts, e.workers.length, e.NovaEars.whose.on()], [[], 1, false], 'off: not fetched, and no second listener');
  await e.sync(true); assert.equal(await e.ask(), true);
  await e.sync(false); assert.equal(e.NovaEars.whose.on(), false); assert.equal(e.workers[1].gone, true); assert.equal(await e.ask(), false);
  await e.sync(true); e.print = null; e.NovaEars.whose.fresh(); await e.sync(true); assert.equal(await e.ask(), false);
});
