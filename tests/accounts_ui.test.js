/* Several accounts of one AI, and requests that wait for a limit: what the window shows (nova-accounts.js, nova.js, nova-voice.js). */
const test = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, '../jcc/static/' + name), 'utf8').replace(/\r\n/g, '\n');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const nova = read('nova.js'), voice = read('nova-voice.js');

function accounts() {
  const N = {}; new Function('window', 'esc', 'api', read('nova-accounts.js'))({ Nova: N }, esc, () => new Promise(() => {})); return N;
}
const row = (id, name, more = {}) => ({ id, name, in_use: false, signed_in: true, plan: '', note: '', ...more });
const ai = (rows, more = {}) => ({ rule: 'Anthropic does not allow that', link: 'https://www.anthropic.com/legal/aup', several: true, accounts: rows, ...more });

test('the accounts of an AI are listed with how each stands, the rule and its link, and the first one cannot be removed', () => {
  const html = accounts().accountsTest.severalHtml({ claude: ai([row('', 'Home', { in_use: true, plan: 'max' }), row('1a2b3c4d', 'Work', { signed_in: false })]), codex: ai([row('', 'Main account')]) });
  assert.match(html, /<b>Home<\/b><small class="ok">Signed in · Max plan · Used for new chats/);
  assert.match(html, /<b>Work<\/b><small class="">Not signed in</);
  assert.strictEqual((html.match(/data-do="remove"/g) || []).length, 1); assert.match(html, /data-do="remove" data-ai="claude" data-account="1a2b3c4d"/);
  assert.strictEqual((html.match(/data-do="sign_in"/g) || []).length, 1);
  assert.match(html, /href="https:\/\/www\.anthropic\.com\/legal\/aup"/); assert.match(html, /never changes accounts by itself at a usage limit/);
  assert.doesNotMatch(html, /<legend>ChatGPT/, 'one account needs no list');
});
test('a name somebody gave an account stays words', () => {
  const html = accounts().accountsTest.severalHtml({ claude: ai([row('', 'x'), row('1a2b3c4d', '<img src=x onerror=1>"')]) });
  assert.doesNotMatch(html, /<img/); assert.match(html, /&lt;img/);
});

function waits(waitingOf) {
  const from = nova.indexOf('const whenText ='), to = nova.indexOf('function messageHtml(', from);
  return new Function('window', 'esc', 'icon', nova.slice(from, to) + 'return { waitHtml, waitSig, whenText };')({ Nova: { waitingOf } }, esc, () => '');
}
const soon = Date.now() / 1000 + 60, m = { receipt: 'r1', fast: true, status: 'paused', resumes: soon };
test('a waiting request says when it carries on, and how sure that is', () => {
  const w = waits();
  assert.match(w.waitHtml(m, { until: soon, sure: true, auto: true }), /Carries on by itself at .*Try now.*Use another AI.*Cancel/);
  assert.match(w.waitHtml(m, { until: soon, sure: false, auto: true }), /Tries again by itself at about /);
  assert.match(w.waitHtml(m, { until: soon, sure: true, auto: false }), /Paused until you continue it.*>Continue</);
  const behind = w.waitHtml(m, { until: soon, behind: true, auto: true });
  assert.match(behind, /Next, after your earlier request/); assert.doesNotMatch(behind, /Try now|another AI/); assert.match(behind, /Cancel/);
  assert.strictEqual(w.waitHtml(m, null), '', 'nothing waits any more: no card');
  assert.match(w.waitHtml(m, undefined), /Carries on by itself/, 'not known yet: what the message says');
  assert.doesNotMatch(w.waitHtml({ ...m, receipt: '"><b>x' }, undefined), /"><b>x"/);
});
test('the time has its day when it is not today', () => {
  const w = waits(), later = new Date(Date.now() + 2 * 864e5);
  assert.ok(w.whenText(later / 1000).includes(later.toLocaleDateString([], { weekday: 'long' })));
});
test('the card is drawn again when what it says has changed', () => {
  let now = { until: 1, sure: true, behind: true, auto: true }; const w = waits(() => now), was = w.waitSig(m);
  now = { ...now, behind: false }; assert.notStrictEqual(w.waitSig(m), was); assert.strictEqual(w.waitSig({ status: 'done' }), '');
});
test('another AI is offered by the server’s list only, and what is sent to it is said first', () => {
  const part = voice.slice(voice.indexOf('async function anotherAI('), voice.indexOf('N.waitingAction ='));
  assert.match(part, /action: 'waiting_ais'/); assert.match(part, /is sent what was said in this chat/); assert.doesNotMatch(part, /ai-accounts/);
});
