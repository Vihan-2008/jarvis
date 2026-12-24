// Send feedback (feedback.js): what is sent, and what happens when it cannot be. Stand-ins only: nothing is sent.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../jcc/static/feedback.js'), 'utf8').replace(/\r\n/g, '\n');
const KEY = '11111111-2222-4333-8444-555555555555';

// A page with just what the form touches. `answers` are what the two addresses reply with.
function page({ from = '', framed = false, key = KEY, settings = null, reply = { ok: true, status: 200, json: { success: true } } } = {}) {
  const parts = {}, sent = [], told = [], part = name => parts[name] ??= {
    value: '', textContent: '', hidden: false, checked: name === '#fb-from', disabled: false, readOnly: false, attributes: {}, heard: {},
    setAttribute(k, v) { this.attributes[k] = v; }, removeAttribute(k) { delete this.attributes[k]; }, addEventListener(on, f) { this.heard[on] = f; },
    focus() { parts.focused = name; }, select() {}, checkValidity() { return /^\S+@\S+$/.test(this.value); }, querySelector: s => part(name + ' ' + s), get nextElementSibling() { return part(name + '+'); } };
  part('[name=kind]:checked').value = 'Problem';
  const place = { dataset: { settings: 'https://site/settings.json', from, ...(framed ? { framed: '' } : {}) }, set innerHTML(html) { parts.html = html; }, getBoundingClientRect: () => ({ height: 500 }),
    querySelector: s => (s === '[data-issue]' && framed ? null : part(s)) };
  const context = { document: { getElementById: () => place, documentElement: { dataset: {}, style: {} } }, parent: { postMessage: m => told.push(m.feedback) }, addEventListener() {}, AbortController, setTimeout: () => 0, clearTimeout() {}, FormData,
    fetch: async (where, options) => { sent.push([where, options.body ? Object.fromEntries(options.body) : null]); return where.endsWith('settings.json') ? settings || { ok: true, json: async () => ({ visits: '', feedback: key }) } : { ...reply, json: async () => reply.json }; } };
  vm.createContext(context); vm.runInContext(source, context);
  return { part, parts, sent, told, press: () => part('form').heard.submit({ preventDefault() {} }) };
}

test('exactly the words, what they are about and the version go, and only when Send is pressed', async () => {
  const p = page({ from: 'JARVIS 1.3.0 on Windows', framed: true }); p.part('#fb-words').value = '  It blinks ';
  assert.deepEqual(p.sent, []);
  await p.press();
  assert.deepEqual(p.sent.map(([where]) => where), ['https://site/settings.json', 'https://api.web3forms.com/submit']);
  assert.deepEqual(p.sent[1][1], { access_key: KEY, subject: 'JARVIS feedback: Problem', from_name: 'JARVIS feedback', about: 'Problem', message: 'It blinks', sent_from: 'JARVIS 1.3.0 on Windows' });
  assert.equal(p.part('.fb-thanks').hidden, false); assert.equal(p.part('#fb-words').value, '');
});

test('the version is left out when its box is unticked', async () => {
  const p = page({ from: 'JARVIS 1.3.0 on Windows', framed: true }); p.part('#fb-words').value = 'Hello'; p.part('#fb-from').checked = false;
  await p.press();
  assert.equal(p.sent[1][1].sent_from, 'the app');
});

test('an empty message or a wrong e-mail address sends nothing', async () => {
  const p = page(); await p.press();
  assert.match(p.part('#fb-wrong').textContent, /few words/); assert.equal(p.parts.focused, '#fb-words');
  p.part('#fb-words').value = 'Hello'; p.part('#fb-mail').value = 'nobody'; await p.press();
  assert.match(p.part('#fb-mail-wrong').textContent, /e-mail/); assert.deepEqual(p.sent, []);
});

test('when the website has no settings yet, the internet connection is not blamed', async () => {
  const p = page({ settings: { ok: false, status: 404 } }); p.part('#fb-words').value = 'Hello'; await p.press();
  assert.match(p.parts['.fb-failed p'].textContent, /not working at the moment/); assert.equal(p.sent.length, 1);
});

test('without a key, or when it is refused, the words stay and GitHub is offered without the e-mail address', async () => {
  for (const set of [{ key: '' }, { reply: { ok: false, status: 429, json: {} } }, { reply: { ok: true, status: 200, json: { success: false } } }]) {
    const p = page({ ...set, framed: true, from: 'JARVIS 1.3.0 on a Mac' }); p.part('#fb-words').value = 'It blinks\nthen stops'; p.part('#fb-mail').value = 'someone@example.com';
    await p.press();
    assert.equal(p.part('.fb-failed').hidden, false); assert.equal(p.part('#fb-words').value, 'It blinks\nthen stops'); assert.equal(p.part('[type=submit]').disabled, false);
    const link = new URL(p.told.findLast(m => m.failed).failed);
    assert.equal(link.origin + link.pathname, 'https://github.com/Vihan-2008/jarvis/issues/new'); assert.equal(link.searchParams.get('title'), 'Problem: It blinks');
    assert.doesNotMatch(link.href, /someone/); if (set.key === '') assert.equal(p.sent.length, 1, 'nothing goes to the mail service');
  }
});

test('the GitHub post follows what is changed after sending failed', async () => {
  const p = page({ key: '', framed: true, from: 'JARVIS 1.3.0 on Windows' }); p.part('#fb-words').value = 'Call 555 0100'; await p.press();
  p.part('#fb-words').value = 'Only an idea'; p.part('#fb-from').checked = false; p.part('form').heard.input();
  const link = new URL(p.told.findLast(m => m.failed).failed);
  assert.equal(link.searchParams.get('title'), 'Problem: Only an idea'); assert.equal(link.searchParams.get('body'), 'Only an idea');
});

test('a message that reaches the limit says so', () => {
  const p = page(), say = n => { p.part('#fb-words').value = 'a'.repeat(n); p.part('form').heard.input(); return p.part('#fb-room').textContent; };
  assert.equal(say(3000), ''); assert.equal(say(3999), '1 character left'); assert.match(say(4000), /full.*4,000/);
});

test('a very long message still makes a GitHub address that opens', async () => {
  const p = page({ key: '', framed: true }); p.part('#fb-words').value = 'é'.repeat(4000); await p.press();
  assert.ok(p.told.findLast(m => m.failed).failed.length < 7000);
});
