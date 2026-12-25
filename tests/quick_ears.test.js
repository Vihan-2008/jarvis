// How soon JARVIS notices that you have finished, and that it takes the whole of what you said: the listening worker
// (jcc/static/nova-ears-worker.js), its window side and the voice screen, with stand-ins for the speech models.
const { test } = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const read = name => fs.readFileSync(path.join(__dirname, '../jcc/static', name), 'utf8');

// parts: [seconds, loud?]. sure(quiet ms at which it is asked, how often it was asked) stands in for Smart Turn.
async function worker(parts, { sure = () => 0.99, opts = {}, thinks = 0, before } = {}) {
  const out = [], context = { performance, console, Math, Date, Float32Array, Float64Array, Int16Array, BigInt64Array, Uint8Array, Array, TextEncoder, TextDecoder,
    self: { postMessage: m => out.push({ ...m, at: heard }) } };
  let heard = 0, asked = 0, late = null;
  vm.createContext(context);
  context.answer = audio => { asked++; let q = 0; while (q < audio.length && Math.abs(audio[audio.length - 1 - q]) < 0.01) q++; const p = sure(q / 16, asked);
    return thinks ? new Promise(done => { late = { at: heard + thinks, done: () => done(p) }; }) : p; };
  vm.runInContext(read('nova-ears-worker.js') + ';vad = 1; rt = {}; vadRun = async f => { let s = 0; for (const v of f) s += v * v; return s / f.length > 1e-4 ? 0.99 : 0.01; }; finished = async audio => answer(audio);', context);
  const send = data => context.self.onmessage({ data });
  await send({ type: 'mode', mode: 'turn', opts, fresh: true });
  if (before) await before(send);
  for (const [seconds, loud] of parts) for (let i = 0; i < Math.round(seconds * 50); i++) {
    heard += 20;
    if (late && heard >= late.at) { const l = late; late = null; l.done(); }
    await send({ type: 'sound', piece: Int16Array.from({ length: 320 }, (_, j) => loud ? (j % 2 ? 4000 : -4000) : 0) });
    await new Promise(done => setImmediate(done));
  }
  return { out, of: type => out.filter(m => m.type === type), asked: () => asked };
}

test('a finished sentence ends about a fifth of a second after the last word, and its sound is there before that', async () => {
  const { of } = await worker([[1, false], [1.5, true], [2, false]]);
  assert.equal(of('end').length, 1); assert.equal(of('end')[0].reason, 'finished');
  assert.ok(of('end')[0].at - 2500 >= 200 && of('end')[0].at - 2500 <= 280, 'after ' + (of('end')[0].at - 2500) + ' ms');
  assert.ok(of('pause')[0].at - 2500 <= 160, 'the first quiet moment: ' + (of('pause')[0].at - 2500));
  assert.ok(of('pause')[0].sound.length >= 1.5 * 16000);
});

test('an unfinished sentence is given longer, and what is said next belongs to it', async () => {
  const { of } = await worker([[1, false], [1, true], [0.7, false], [1, true], [2, false]], { sure: (_, n) => n <= 3 ? 0.02 : 0.98 });
  assert.equal(of('end').length, 1); assert.equal(of('resume').length, 1); assert.equal(of('pause').length, 2);
  assert.ok(of('end')[0].sound.length > 2.7 * 16000);
});

test('someone who goes straight on while the model is still thinking is not cut off', async () => {
  const { of } = await worker([[1, false], [1, true], [0.24, false], [1, true], [2, false]], { thinks: 300 });
  assert.equal(of('end').length, 1, 'one request, not two');
  assert.ok(of('end')[0].sound.length > 2.2 * 16000);
});

test('a long request is handed on whole, from its first word', async () => {
  const { of } = await worker([[1, false], [20, true], [1, false]]);
  assert.ok(of('end')[0].sound.length >= 20 * 16000, 'only the last ' + of('end')[0].sound.length / 16000 + ' s of 20');
  assert.ok(Math.abs(of('end')[0].sound[16000]) === 4000);
});

test('dictation is ended by the length of the pause alone, without asking the model', async () => {
  const run = await worker([[1, false], [1, true], [1, false], [1, true], [3, false]], { opts: { turnSure: 2, waitMs: 1600, capMs: 2400, maxMs: 60000 } });
  assert.equal(run.of('end').length, 1); assert.equal(run.asked(), 0);
});

test('taken up again after a comma: the rest belongs to it, and if nothing follows it ends within a second', async () => {
  const again = send => send({ type: 'prime', samples: 0, patient: true });
  const alone = await worker([[3, false]], { before: again });
  assert.equal(alone.of('end').length, 1); assert.ok(alone.of('end')[0].at <= 1000); assert.equal(alone.asked(), 0); assert.equal(alone.of('pause').length, 0);
  const more = await worker([[0.6, false], [1, true], [1, false]], { before: again });
  assert.equal(more.of('end').length, 1); assert.ok(more.of('end')[0].sound.length >= 1.6 * 16000);
});

test('the fast transform gives what the plain one gives', () => {
  const context = { self: {}, Math, Float32Array, Float64Array, Int16Array, BigInt64Array, Array, performance };
  vm.createContext(context); vm.runInContext(read('nova-ears-worker.js') + ';this.pair = (a, b) => melPair(a, b, 1); this.hann = hann; this.melBank = melBank;', context);
  const a = Float32Array.from({ length: 400 }, (_, n) => Math.sin(n * 0.31) * 0.4 + Math.sin(n * n / 900) * 0.2), b = Float32Array.from({ length: 400 }, (_, n) => ((n * 7919) % 101) / 101 - 0.5);
  const plain = x => { const power = []; for (let k = 0; k < 201; k++) { let re = 0, im = 0; for (let n = 0; n < 400; n++) { const w = x[n] * context.hann[n], t = 2 * Math.PI * k * n / 400; re += w * Math.cos(t); im -= w * Math.sin(t); } power.push(re * re + im * im); }
    return Array.from({ length: 80 }, (_, m) => power.reduce((s, p, k) => s + p * context.melBank[m * 201 + k], 0)); };
  const got = context.pair(a, b);
  [plain(a), plain(b)].forEach((want, i) => want.forEach((v, m) => assert.ok(Math.abs(got[i][m] - v) <= 1e-4 * Math.max(1, v), `frame ${i}, band ${m}`)));
});

/* ---------- the voice screen ---------- */
const voice = read('nova-voice.js'), between = (from, to) => voice.slice(voice.indexOf(from), voice.indexOf(to, voice.indexOf(from)));
function screen({ judged = {}, texts = [], ...over } = {}) {
  const log = [], c = { log, speech: { whisper: 'a service' }, localWrites: () => false, A: {}, E: null, options: { assistant: { name: 'JARVIS' }, hands_free: true }, voiceMode: true, capture: null, restTimer: 0, startedByYou: false, askedSomething: false, quietSince: 0, nameOnlyUntil: 0,
    overWork: false, capYou: { textContent: '' }, STOP_NOW: /^stop/i, clearTimeout() {}, hint() {}, helperHears: () => false, engineDown: {}, brainAsked: null, ownWarm() {}, usedAt: 0, voiceReady() {}, refreshBrain: () => { log.push('pick read'); return Promise.resolve(); },
    judge: async () => { log.push('is it the PC'); return judged; }, sttPath: () => 'stt', post: async () => { log.push('written down'); return { text: texts.shift() }; },
    hear: async () => { log.push('written down late'); return texts.shift(); }, addressed: t => t, wakeWord: () => /^jarvis\b(.*)/i, withoutName: t => t, setPhase: p => log.push(p), heard: t => log.push('heard: ' + t), notify: t => log.push('notify ' + t), engine: () => '', Date, ...over };
  c.dual = o => { c.on = o; c.feed = { ears: () => true, again: () => { log.push('again'); return true; }, finish: () => log.push('finish'), reset: () => log.push('reset') }; return c.feed; };
  vm.createContext(c); vm.runInContext(between('let earlyTimes', 'let socket = null;') + ';this.make = localCapture;', c);
  c.capture = { mode: 'command', feed: c.make('command') };
  c.settle = async () => { for (let i = 0; i < 5; i++) await new Promise(done => setImmediate(done)); };
  c.pause = () => c.on.onPause(() => new Int16Array(10), { start: 0, end: 1 }); c.end = () => c.on.onEnd(new Int16Array(10), 500, { start: 0, end: 1 });
  return c;
}

test('what you said is written down while it is still being judged whether you have finished', async () => {
  const s = screen({ texts: ['Open Notepad.'] });
  s.on.onStart(); s.pause(); await s.settle();
  assert.deepEqual(s.log, ['pick read', 'is it the PC', 'written down'], 'and a full stop alone does not end it');
  await s.end();
  assert.deepEqual(s.log.slice(3), ['is it the PC', 'thinking', 'heard: Open Notepad.'], 'not sent a second time');
});

test('with no key it is written down early too, on this computer, and nothing is sent', async () => {
  const s = screen({ speech: { whisper: '' }, localWrites: () => true });
  s.E = { write: async (sound, early) => { s.log.push('here, early: ' + early); return 'Open Notepad.'; } };
  s.pause(); await s.settle(); await s.end();
  assert.ok(s.log.includes('here, early: true')); assert.ok(!s.log.includes('written down') && !s.log.includes('written down late'));
  assert.equal(s.log.at(-1), 'heard: Open Notepad.');
  const failed = screen({ speech: { whisper: '' }, localWrites: () => true, texts: ['Open Notepad.'] });
  failed.E = { write: async () => { throw new Error('Left for newer words.'); } };
  failed.pause(); await failed.settle(); await failed.end();
  assert.ok(failed.log.includes('written down late'), 'where that did not work it is written down at the end');
});

test('what was begun at a pause is left when newer words come, and nothing else is', async () => {
  const posted = [], c = { self: {}, performance, MessageChannel, TextEncoder, TextDecoder, Math, Float32Array, Int16Array, Uint8Array, BigInt64Array, BigInt, Array, Map, Promise, Error, console };
  c.self.postMessage = m => posted.push(m); vm.createContext(c);
  let steps = 0;
  c.fake = { enc: { outputNames: ['h'], run: async () => ({ h: 1 }) }, dec: { inputNames: [], outputNames: [], run: async o => { steps++; const l = new Float32Array(4); l[Number(o.input_ids.data[0]) === 1 && !c.long ? 3 : c.long ? 3 : 2] = 1; return { logits: { data: l } }; } } };
  c.Tensor = function (type, data) { this.data = data; };
  vm.runInContext(read('nova-ears-worker.js') + ';rt = { Tensor }; writeLoad = async () => {}; moonEnc = fake.enc; moonDec = fake.dec; moonVocab = ["", "", "", "word"];', c);
  const sound = () => Int16Array.from({ length: 16000 }, (_, i) => 8000 * Math.sin(i / 5));
  const ask = (id, early) => c.self.onmessage({ data: { type: 'write', id, early, sound: sound() } });
  ask(1, true); ask(2, true); ask(3, false); ask(4, false);
  while (posted.length < 4) await new Promise(done => setTimeout(done, 5));
  assert.deepEqual(posted.map(m => [m.id, m.error ? 'left' : m.text]), [[1, 'left'], [2, 'left'], [3, 'word'], [4, 'word']]);
  ask(5, true); while (posted.length < 5) await new Promise(done => setTimeout(done, 5));
  assert.equal(posted[4].text, 'word');
});

test('the PC\'s own sound is never sent to be written down', async () => {
  const s = screen({ judged: { pc: true }, texts: ['a film'] }); s.pause(); await s.settle();
  assert.ok(!s.log.includes('written down')); assert.ok(s.log.includes('reset'));
});

test('in setup the name is answered the moment it is said, and what was said is never written down', async () => {
  let setup = true; const s = screen({ inSetup: () => setup, heardInSetup: () => s.log.push('that is me'), chime: () => s.log.push('chime'), texts: ['Hey JARVIS', 'Hey JARVIS'] });
  s.wake = vm.runInContext(between("localCapture('wake'", 'const ambient').replace(/;[^;]*$/, ''), Object.assign(s, { localCapture: s.make }));
  s.on.onStart(); s.on.onWake(0.9); s.pause(); await s.end(); await s.settle();
  assert.deepEqual(s.log, ['that is me']);
  setup = false; s.on.onWake(0.9); s.pause(); await s.settle();
  assert.ok(s.log.includes('chime') && s.log.includes('written down'), 'outside setup it listens on');
});

test('while other people are talking nothing is sent early either', async () => {
  const s = screen({ helperHears: () => true, nameOnlyUntil: Date.now() + 60000, texts: ['their talk'] }); s.pause(); await s.settle();
  assert.deepEqual(s.log, []);
});

test('going on after a pause: only the whole is used', async () => {
  const s = screen({ texts: ['Set a timer for...', 'Set a timer for ten minutes.'] });
  s.pause(); await s.settle(); s.on.onResume(); s.pause(); await s.end();
  assert.equal(s.log.at(-1), 'heard: Set a timer for ten minutes.'); assert.ok(!s.log.includes('written down late'));
});

test('no more than eight early goes a minute', async () => {
  const s = screen({ texts: Array(20).fill('x') });
  for (let i = 0; i < 12; i++) { s.pause(); await s.settle(); s.on.onResume(); }
  assert.equal(s.log.filter(l => l === 'written down').length, 8);
});

test('a request that stops at a comma is waited for once, and then taken as it is', async () => {
  const s = screen({ texts: ['Find the notes from yesterday,', 'Find the notes from yesterday,'] });
  s.pause(); await s.end();
  assert.deepEqual(s.log.slice(-2), ['again', 'listening']); assert.ok(!s.log.some(l => l.startsWith('heard')));
  await s.end();
  assert.equal(s.log.at(-1), 'heard: Find the notes from yesterday,');
  for (const text of ['Open it.', 'What is that for?', 'Yes', 'Play Salt and Pepper.']) { const one = screen({ texts: [text] }); await one.end(); assert.equal(one.log.at(-1), 'heard: ' + text); }
});

test('a reply of one sentence is spoken as soon as it is written, once', () => {
  const said = [], c = { said, options: { speak: true }, voiceMode: true, MINI: false, judging: null, focus: 't', words: t => t.toLowerCase().match(/[a-z']+/g) || [], speaker: { say: t => said.push(t.trim()) } };
  vm.createContext(c); vm.runInContext(between('const shouldSpeak', 'function settle()') + ';this.go = speakProgress;', c);
  const turn = { id: 't', text: 'It is five past four.', said: 0 };
  c.go(turn, false); assert.deepEqual(said, []);
  c.go(turn, true); c.go(turn, true); assert.deepEqual(said, ['It is five past four.']);
  assert.match(voice, /k === 'said' && turn\) \{[^\n]*\n\s+if \(focus === turn\.id\) speakProgress\(turn, true\)/);
});

test('a message sent while an answer is being written goes back in the box, before what was typed since', () => {
  const code = read('nova.js').match(/if \(\(cid \|\| slot\) === \(current \|\| 'new'\)\) \{ if [^;]*;/)[0] + '}';
  const after = (current, slot, cid, typed) => { const c = { current, slot, cid, text: 'Second', message: { value: typed }, setDraft: t => { c.message.value = t; } }; vm.runInNewContext(code, c); return c.message.value; };
  assert.equal(after('a', 'a', '', ''), 'Second', 'refused before the chat was named');
  assert.equal(after('a', 'a', '', 'Third'), 'Second\nThird');
  assert.equal(after('b', 'a', '', 'Other chat'), 'Other chat', 'another chat is open by now: its box is left alone');
});

test('muted: it never says it is listening, and the button says what a press does', () => {
  const code = read('nova-voice.js'), set = code.match(/function setMuted\(on\) \{[\s\S]*?\n\}/)[0].replace(/\r/g, '');
  const label = { textContent: '' }, muteB = { classList: { toggle() {} }, dataset: {}, querySelector: () => label };
  const c = { muteB, muted: false }; vm.runInNewContext(set, c);
  c.setMuted(true); assert.deepEqual([c.muted, label.textContent, muteB.dataset.tip], [true, 'Unmute', 'Let JARVIS hear you again']);
  c.setMuted(false); assert.deepEqual([c.muted, label.textContent], [false, 'Mute']);
  assert.match(code, /async function listen\([^\n]*\n\s*if \(muted && mode !== 'dictate'\)/);
  assert.equal(code.match(/\bmuted = (?!on\b)/g).length, 1, 'only the first line and setMuted change it');
});
