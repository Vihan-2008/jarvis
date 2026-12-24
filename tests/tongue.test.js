// The voice of JARVIS's own window on Windows (jcc/static/nova-tongue.js): Edge's natural voices through the service, the
// window's own voice when they cannot be had, and nothing at all in a browser.
const test = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '..', 'jcc', 'static', 'nova-tongue.js'), 'utf8');
const wait = ms => new Promise(r => setTimeout(r, ms));

function room({ shell = true, platform = 'Win32', answer = () => 'start\nword\nend\n', natural = [{ name: 'Ava (Natural)', lang: 'en-US' }] } = {}) {
  const sent = [], plain = [], david = { name: 'David', lang: 'en-US', localService: true };
  const own = { getVoices: () => [david], speak(u) { plain.push(u.text); setTimeout(() => { u.onstart?.(); u.onend?.(); }, 1); }, cancel() {}, pause() {}, resume() {} };
  const context = { console, setTimeout: (f, ms) => { const t = setTimeout(f, ms); t.unref?.(); return t; }, TextDecoder, TOKEN: 't', navigator: { platform, language: 'en-US' },
    localStorage: { getItem: () => null, setItem() {} }, speechSynthesis: own, SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
    fetch: async (url, { body }) => { const told = JSON.parse(body); sent.push(told);
      if (told.action === 'voices') return new Response(JSON.stringify({ voices: natural }));
      if (told.action === 'say') return new Response(await answer(told));
      await wait(told.action === 'cancel' ? 20 : 0); sent.push({ action: told.action + ' done' }); return new Response('{}'); } };
  if (shell) context.jarvisShell = {};
  context.window = context; vm.createContext(context); vm.runInContext(source, context);
  const say = (text, more = {}) => new Promise(done => { const u = new context.SpeechSynthesisUtterance(text), heard = []; Object.assign(u, more);
    u.onstart = () => heard.push('start'); u.onboundary = () => heard.push('word'); u.onend = () => done([...heard, 'end']); u.onerror = e => done([...heard, 'error ' + e.error]); context.speechSynthesis.speak(u); });
  return { context, own, sent, plain, david, say, voice: context.speechSynthesis };
}

test('in a browser, and on a Mac, speaking is left exactly as it is', () => {
  for (const where of [{ shell: false }, { platform: 'MacIntel' }]) { const r = room(where); assert.strictEqual(r.voice, r.own); }
});

test('a sentence is said by Edge, and the window hears how it goes', async () => {
  const r = room();
  assert.deepStrictEqual(await r.say('Hello'), ['start', 'word', 'end']);
  assert.deepStrictEqual(r.plain, []);
  assert.strictEqual(r.sent[0].lang, 'en-US');
});

test('when Edge cannot say it, the window says it itself, once', async () => {
  const r = room({ answer: () => 'error\n' });
  assert.deepStrictEqual(await r.say('Hello'), ['start', 'end']);
  assert.deepStrictEqual(r.plain, ['Hello']);
});

test('a sentence that broke off half way is not said again from the start', async () => {
  const r = room({ answer: () => 'start\nword\nerror\n' });
  assert.deepStrictEqual(await r.say('Hello'), ['start', 'word', 'error broken']);
  assert.deepStrictEqual(r.plain, []);
});

test('one of Windows’ own voices, when chosen, is used and not replaced', async () => {
  const r = room();
  await r.say('Hello', { voice: r.david });
  assert.deepStrictEqual(r.plain, ['Hello']);
  assert.ok(!r.sent.some(s => s.action === 'say'));
});

test('sentences keep their order, and the next is asked for while one is spoken', async () => {
  const r = room({ answer: async told => { await wait(told.text === 'one' ? 30 : 1); return 'start\nend\n'; } }), order = [];
  const all = ['one', 'two', 'three'].map(t => r.say(t).then(() => order.push(t)));
  await wait(10);
  assert.deepStrictEqual(r.sent.map(s => s.text), ['one', 'two']);
  await Promise.all(all);
  assert.deepStrictEqual(order, ['one', 'two', 'three']);
});

test('a sentence asked for right after a cancel waits until the cancel has arrived', async () => {
  const r = room({ answer: async told => { if (told.text === 'old') await wait(500); return 'start\nend\n'; } });
  const old = r.say('old'); await wait(5);
  r.voice.cancel();
  assert.deepStrictEqual(await old, ['error canceled']);
  assert.deepStrictEqual(await r.say('new'), ['start', 'end']);
  const order = r.sent.map(s => s.text || s.action);
  assert.ok(order.indexOf('cancel done') < order.indexOf('new'), order.join());
});

test('the voices are not known until asked for, and then the natural ones come first', async () => {
  const r = room();
  assert.strictEqual(r.voice.unknown, true);
  await r.voice.look();
  assert.strictEqual(r.voice.unknown, false);
  assert.deepStrictEqual(Array.from(r.voice.getVoices(), v => v.name), ['Ava (Natural)', 'David']);
});

test('with no Edge on the computer only Windows’ voices are listed', async () => {
  const r = room({ natural: [] });
  await r.voice.look();
  assert.deepStrictEqual(Array.from(r.voice.getVoices(), v => v.name), ['David']);
});
