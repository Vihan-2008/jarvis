// Which voice says a sentence, in what order, and when JARVIS's own voice is fetched. The window around it is faked: no sound.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const voice = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-voice.js'), 'utf8');
const between = (from, to) => { const a = voice.indexOf(from), b = voice.indexOf(to, a); assert.ok(a >= 0 && b > a, from); return voice.slice(a, b); };
const settle = async () => { for (let i = 0; i < 20; i += 1) await new Promise(done => setImmediate(done)); };

function room({ own = { available: true, ready: true, fetching: null, size: 227e6 }, settings = {}, speak = 'browser', kept = { 'nv-welcomed': '1' }, language = 'en-US', fail = () => false, chosen = false, mini = false } = {}) {
  const log = [], timers = [], lines = [];
  const context = { N: {}, times: [],
    speech: { own, speak, settings: { speak: 'auto', language: 'en', ...settings }, pcm_rate: 24000 }, store: { get: (k, d) => kept[k] ?? d, set: (k, v) => { kept[k] = v; } },
    navigator: { language }, MINI: mini, options: {}, TOKEN: 't', lastSpoken: '', wasSpeaking: false, phase: 'idle', voiceMode: false, kick: 0, animate() {}, settle() {}, setPhase() {},
    notify: text => log.push('notice: ' + text), AbortController, AbortSignal, Event, console,
    window: { speechSynthesis: {}, dispatchEvent() {} },
    SpeechSynthesisUtterance: function (text) { this.text = text; },
    speechSynthesis: { getVoices: () => [], cancel() {}, speak: u => { log.push('window: ' + u.text); lines.push(u); } },
    A: { speakerChosen: chosen, playing: false, speaking() { return this.playing; }, pcm(piece) { log.push('own: ' + Buffer.from(piece).toString()); this.playing = true; }, hush() { this.playing = false; }, hold() {}, whenHeard(fn) { context.whenHeard = fn; } },
    waits: 0, heardAt: 0, wordsShow() { context.shown = log.length; },
    fetch: async (url, { body }) => {
      const asked = JSON.parse(body), bad = fail(asked);
      let sent = false;
      return { ok: !bad, json: async () => ({ error: 'no' }), headers: { get: () => 'audio/L16' },
        body: { getReader: () => ({ read: async () => (sent ? { done: true } : (sent = true, { done: false, value: Buffer.from((asked.own ? '' : asked.local ? 'local ' : 'eleven ') + asked.text) })) }) } };
    },
    api: async (url, body) => { if (body?.action === 'heard') { context.times.push(body); return {}; } log.push('asked: ' + (body ? body.action + ' ' + body.pack : 'status')); return { own: context.next || context.speech.own }; },
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; }, clearTimeout: id => { if (id) timers[id - 1] = null; }, Date,
  };
  vm.createContext(context);
  vm.runInContext(between('const putThere', '// (The small window may be showing') + '\nthis.speaker = speaker; this.ownSync = ownSync; this.ownWanted = ownWanted; this.ownWarm = ownWarm;', context);
  context.quiet = () => { context.A.playing = false; context.speaker.next(); };
  return Object.assign(context, { log, timers, lines, kept });
}
const said = r => r.log.filter(l => !l.startsWith('asked'));

test('a new user who uses JARVIS in English hears its own voice', async () => {
  const r = room(); r.speaker.say('Good morning.'); await settle();
  assert.deepEqual(said(r), ['own: Good morning.']);
});

test('it is started as you begin to speak, and only where it is the voice that answers', () => {
  const r = room(); r.ownWarm(); assert.deepEqual(r.log, ['asked: warm undefined']);
  for (const other of [{ kept: { 'nv-voice-name': 'x' } }, { own: { available: true, ready: false } }]) { const o = room(other); o.ownWarm(); assert.deepEqual(o.log, []); }
  assert.match(voice, /onStart: [^\n]*mode === 'command'\) \{[^}]*refreshBrain\(\) \}; ownWarm\(\);/);
});

test('a voice that somebody chose stays: from the list, by its speed, or with an ElevenLabs key', async () => {
  for (const kept of [{ 'nv-voice-name': 'Microsoft Ryan' }, { 'nv-voice-rate': '0.9' }]) {
    const r = room({ kept }); r.speaker.say('Hello.'); await settle();
    assert.deepEqual(said(r), ['window: Hello.']);
  }
  assert.equal(room({ kept: { 'nv-voice-name': 'x', 'nv-voice-rate': '0.9', 'nv-voice-auto': '1' } }).ownWanted(), true);      // Automatic, chosen in Settings, stays Automatic
  const e = room({ speak: 'eleven' }); e.speaker.say('Hello.'); await settle();
  assert.deepEqual(said(e), ['own: eleven Hello.']);
  const b = room({ settings: { speak: 'browser' } }); b.speaker.say('Hello.'); await settle();
  assert.deepEqual(said(b), ['window: Hello.']);
});

test('other languages keep the voice they had, unless JARVIS’s own voice was picked', () => {
  assert.equal(room({ settings: { language: 'hi' } }).ownWanted(), false);
  assert.equal(room({ settings: { language: 'auto' } }).ownWanted(), false);
  assert.equal(room({ language: 'fr-FR' }).ownWanted(), false);
  assert.equal(room({ language: 'fr-FR', settings: { speak: 'jarvis', language: 'fr' }, kept: { 'nv-voice-name': 'x' } }).ownWanted(), true);
});

test('a sentence in another script is said by the window’s voice, in its place, and never over the others', async () => {
  const r = room(); r.speaker.say('It means hello.'); r.speaker.say('\u0928\u092e\u0938\u094d\u0924\u0947'); r.speaker.say('Say it slowly.'); await settle();
  assert.deepEqual(said(r), ['own: It means hello.']);
  r.quiet(); await settle();
  assert.deepEqual(said(r).slice(1), ['window: \u0928\u092e\u0938\u094d\u0924\u0947']);
  r.lines[0].onend(); await settle();
  assert.deepEqual(said(r).slice(2), ['own: Say it slowly.']);
});

test('when its own voice cannot speak, the voice used before takes over quietly, on the speakers that were chosen', async () => {
  const r = room({ fail: asked => asked.own }); r.speaker.say('One.'); await settle(); r.lines[0].onend(); r.speaker.say('Two.'); await settle();
  assert.deepEqual(said(r), ['window: One.', 'window: Two.']);
  const c = room({ fail: asked => asked.own, chosen: true }); c.speaker.say('One.'); await settle();
  assert.deepEqual(said(c), ['own: local One.']);
});

test('it is fetched once setup is over, without a word when that fails, and never where it would not be used', async () => {
  const none = { available: true, ready: false, fetching: null, size: 227e6 }, next = r => { const at = r.timers.findIndex(t => t); const t = r.timers[at]; r.timers[at] = null; return t; };
  const r = room({ own: none }); r.ownSync(); let t = next(r); assert.equal(t.ms, 20000);
  r.next = { ...none, fetching: { done: 0, total: 1, error: 'offline' } }; t.fn(); await settle();
  assert.deepEqual(r.log, ['asked: models speak']);
  assert.equal(next(r).ms, 60000);
  const early = room({ own: none, kept: { 'nv-start-open': '1' } }); early.ownSync(); assert.equal(next(early).ms, 60000); assert.deepEqual(early.log, []);
  for (const how of [{ kept: { 'nv-voice-name': 'x', 'nv-welcomed': '1' } }, { speak: 'eleven' }, { mini: true }, { settings: { language: 'hi' } }]) {
    const q = room({ own: none, ...how }); q.ownSync(); assert.equal(q.timers.length, 0);
  }
});

test('the words wait for the first sound of the voice, and only times are written down', async () => {
  const r = room({ speak: 'eleven' }); r.waits = 1;
  r.speaker.say('Private words. '); await settle();
  assert.deepEqual(said(r), ['own: eleven Private words.']);
  assert.equal(r.shown, undefined, 'the sound has come, but the speakers are still starting'); r.whenHeard(); assert.equal(r.shown, 1);
  assert.equal(r.times.length, 1); assert.deepEqual(Object.keys(r.times[0]).sort(), ['action', 'first', 'got', 'sound', 'voice']);
  assert.equal(r.times[0].first, true); assert.ok(!JSON.stringify(r.times).includes('Private'));
});

test('the words are held back only while something is going to be said, and never for long', () => {
  const timers = [], marks = new Set(), context = { voiceMode: true, options: { speak: true }, phase: 'speaking', setPhase() {}, Date, clearTimeout() {}, setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    captions: { classList: { add: c => marks.add(c), remove: c => marks.delete(c) } } };
  vm.createContext(context); vm.runInContext(between('let waits = 0', '// The connection to ElevenLabs') + '\nthis.wait = wordsWait; this.show = wordsShow;', context);
  context.wait(); assert.ok(marks.has('waits')); assert.ok(timers[0].ms <= 3500); timers[0].fn(); assert.ok(!marks.has('waits'));
  context.wait(); assert.ok(!marks.has('waits'), 'once an answer is under way, the rest of it does not wait');
  for (const quiet of [{ voiceMode: false }, { options: { speak: false } }]) { const c = { ...context, ...quiet }; vm.createContext(c); vm.runInContext(between('let waits = 0', '// The connection to ElevenLabs') + '\nthis.wait = wordsWait;', c); c.wait(); assert.ok(!marks.has('waits')); }
});

test('neither a noise nor a listening service that fails throws away an answer that is on its way', () => {
  const at = ({ active = false, turn = null, confirm = null, voiceMode = true }) => { const c = { speaker: { active: () => active }, turns: new Map(turn ? [[1, turn]] : []), focus: turn ? 1 : null, confirmOpen: confirm, voiceMode };
    vm.createContext(c); return vm.runInContext(between('const answering', 'const working') + '\nanswering()', c); };
  assert.equal(at({ active: true }), true); assert.equal(at({ turn: { spoken: true } }), true, 'whatever the window shows meanwhile');
  assert.equal(at({}), false); assert.equal(at({ turn: { spoken: false } }), false);
  assert.equal(at({ active: true, confirm: {} }), false, 'a yes or no it waits for is still listened to');
  assert.match(voice, /if \(!text\) \{[^\n]*\n\s*if \(answering\(\)\) return/);
  assert.match(voice, /engineDown\[how\] = [^\n]*answering\(\)\) return[^\n]*return listen\(mode\)/);
});
