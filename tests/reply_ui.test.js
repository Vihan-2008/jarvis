// Replying to one message (jcc/static/nova.js): what is shown above the box and above the message, and what is sent to the app.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const nova = fs.readFileSync(path.join(__dirname, '../jcc/static/nova.js'), 'utf8').replace(/\r\n/g, '\n');
const part = nova.slice(nova.indexOf('const replies = new Map();'), nova.indexOf('function messageHtml('));

function setup(messages, current = 'chat-1', shown) {
  const strip = { classList: { hidden: true, toggle(_, on) { this.hidden = on; } }, innerHTML: '' };
  const message = { attrs: {}, focused: 0, focus() { this.focused++; }, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } };
  const context = { chat: { id: shown, messages }, current, message, rendered: [], pinned: true, stick() {}, syncJump() {}, notify: text => { context.said = text; }, window: {}, setTimeout, requestAnimationFrame: fn => fn(),
    icon: name => '<svg data-i="' + name + '"></svg>', el: () => strip, $: () => ({ prepend() {} }),
    esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])) };
  vm.createContext(context);
  vm.runInContext(part + '\nthis.all = { replies, plainWords, quoteHtml, sentReply, setReply, goToMessage, selectedIn, replying };', context);
  return { ...context.all, strip, message, context };
}
const ROWS = [{ role: 'user', content: 'hi', receipt: 'r1' }, { role: 'assistant', content: '**Hello** there', receipt: 'r1' }, { role: 'user', content: 'old one' }];
const plain = value => JSON.parse(JSON.stringify(value));

test('the message replied to is shown above the box in plain words, and only there', () => {
  const s = setup(ROWS);
  s.setReply({ role: 'assistant', receipt: 'r1', index: 1, text: '## Title\n- **one** `two` [three](https://example.com)' });
  assert.equal(s.strip.classList.hidden, false);
  assert.match(s.strip.innerHTML, /Replying to JARVIS<\/b><span>Title one two three</);
  assert.equal(s.message.attrs['aria-describedby'], 'nv-replying'); assert.equal(s.message.focused, 1);
  s.setReply(null);
  assert.equal(s.strip.classList.hidden, true); assert.deepEqual(s.message.attrs, {});
});

test('hostile words in a quoted message stay words', () => {
  const evil = '<img src=x onerror=alert(1)>" onclick="alert(2)', s = setup(ROWS);
  s.setReply({ role: 'user', receipt: 'r1', index: 0, text: evil });
  for (const html of [s.strip.innerHTML, s.quoteHtml({ role: 'user', text: evil })]) { assert.ok(!html.includes('<img')); assert.ok(!html.includes('" onclick="')); }
  assert.equal(s.quoteHtml(undefined), '');
});

test('the app is told which message it is, and its words only when a part was selected', () => {
  const s = setup(ROWS);
  assert.deepEqual(plain(s.sentReply({ role: 'assistant', receipt: 'r1', index: 1, text: 'Hello there' })), { role: 'assistant', receipt: 'r1', index: 1 });
  assert.deepEqual(plain(s.sentReply({ role: 'assistant', receipt: 'r1', index: 1, text: 'Hello', part: true })), { role: 'assistant', receipt: 'r1', index: 1, part: 'Hello' });
  assert.deepEqual(plain(s.sentReply({ role: 'user', text: 'old one' })), { role: 'user', index: 2 }, 'one without a receipt is found by its words');
  assert.equal(s.sentReply(null), undefined);
});

test('spoken: the reply is let go of only once the AI has it', () => {
  const s = setup(ROWS);
  assert.equal(s.replying(), null);
  s.setReply({ role: 'user', receipt: 'r1', index: 0, text: 'hi' });
  const about = s.replying();
  assert.deepEqual(plain(about.sent), { role: 'user', receipt: 'r1', index: 0 }); assert.ok(s.replies.has('chat-1'));
  about.done(); assert.ok(!s.replies.has('chat-1'));
});

test('while another chat opens, its own quote shows and the messages still on screen are left alone', () => {
  const s = setup(ROWS, 'chat-1', 'chat-1');
  s.setReply({ role: 'user', receipt: 'r1', index: 0, text: 'hi' });
  s.context.current = 'chat-2'; vm.runInContext('all.goToMessage({ role: "user", receipt: "gone" }); drawReply()', s.context);
  assert.equal(s.strip.classList.hidden, true, 'the reply waits in its own chat'); assert.equal(s.context.said, undefined);
  s.context.current = 'chat-1'; vm.runInContext('drawReply()', s.context);
  assert.equal(s.strip.classList.hidden, false);
  assert.match(nova, /\(reply\|edit\|retry\)\$\/\.test\(b\.dataset\.nvAct\) && !onScreen\(\)\) return;/);
  assert.match(fs.readFileSync(path.join(__dirname, '../jcc/static/desktop.html'), 'utf8'), /nv-opening'\);window\.Nova\?\.drawReply\?\.\(\)/);
});

test('a message that is gone says so', () => {
  const s = setup(ROWS); s.goToMessage({ role: 'user', receipt: 'gone', text: 'x' });
  assert.equal(s.context.said, 'That message is no longer in this chat.');
});

test('a slow look at the chat before does not draw over the one just opened', async () => {
  const page = fs.readFileSync(path.join(__dirname, '../jcc/static/desktop.html'), 'utf8'), drawn = [], waiting = {};
  const context = { polling: false, current: 'a', chat: null, renderState() {}, renderChat: c => drawn.push(c), encodeURIComponent, localStorage: { removeItem() { context.dropped = true; } },
    $: () => ({ classList: { add() {}, remove() {} } }), api: url => url === '/api/state' ? Promise.resolve({}) : new Promise((ok, no) => { waiting[url.split('=')[1]] = { ok, no }; }) };
  vm.createContext(context); vm.runInContext(page.match(/async function refresh\(\)\{.*/)[0], context);
  const settle = () => new Promise(resolve => setImmediate(resolve));
  let look = context.refresh(); await settle(); context.current = 'b'; waiting.a.ok({ id: 'a' }); await look;
  assert.deepEqual(drawn, []);
  look = context.refresh(); await settle(); context.current = 'c'; waiting.b.no(new Error('slow')); await look;
  assert.equal(context.current, 'c', 'nor is the new one let go of when the old one fails'); assert.equal(context.dropped, undefined);
  look = context.refresh(); await settle(); waiting.c.ok({ id: 'c' }); await look;
  assert.deepEqual(drawn.map(c => c.id), ['c']);
});
