// Deleting a chat, and Deleted chats (jcc/static/nova.js): nothing is called gone before the app says that it is.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, '../jcc/static/' + name), 'utf8').replace(/\r\n/g, '\n');
const nova = read('nova.js'), part = nova.slice(nova.indexOf('const OUT_OF_REACH ='), nova.indexOf('function exportChat(c) {'));

function setup(answers, sure = true) {
  const node = () => ({ onclick: null, focus() {}, textContent: '', disabled: false, parentElement: null, addEventListener() {}, setAttribute() {}, removeAttribute() {}, querySelector: () => node(), querySelectorAll: () => [] });
  const body = { ...node(), innerHTML: '', all: null, querySelector(s) { if (s !== '[data-earlier]' || !this.innerHTML.includes('data-earlier')) return null; this.all = node(); this.all.parentElement = node(); return this.all; } };
  const said = [], asked = [], sent = [];
  const context = { said, state: { chats: [] }, current: '', Date, window: { forgetJarvisDraft: key => said.push('draft ' + key) }, setTimeout() {}, setInterval() {}, localStorage: { rows: {}, getItem(k) { return this.rows[k] || null; }, setItem(k, v) { this.rows[k] = v; }, removeItem() {} }, queueKey: id => 'q' + id,
    esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])),
    dialog: () => ({ ...node(), open: true, close() {}, querySelector: s => s === '[data-body]' ? body : node() }),
    api: async (_, payload) => { sent.push(payload); const next = answers[payload.action].shift(); if (next instanceof Error) throw next; return next; },
    confirmBox: async q => { asked.push(q); return sure; }, notify: t => said.push(t), toast: t => said.push('problem: ' + t), refresh: async () => {} };
  vm.createContext(context);
  vm.runInContext(part + '\nthis.all = { timeLeft, showDeleted, madeWords };', context);
  return { ...context.all, body, said, asked, sent };
}
const tick = () => new Promise(r => setTimeout(r, 5));

test('how long a chat can still be brought back is said in plain words', () => {
  const { timeLeft } = setup({});
  assert.equal(timeLeft(86400, 0), 'Deleted for good in 24 hours');
  assert.equal(timeLeft(5400, 0), 'Deleted for good in 2 hours');
  assert.equal(timeLeft(1800, 0), 'Deleted for good in 30 minutes');
  assert.equal(timeLeft(70, 0), 'Deleted for good in 1 minute');
  assert.equal(timeLeft(0, 0), 'Being deleted for good');
});

test('chats deleted earlier go only when their owner presses the one button and says yes', async () => {
  const before = { chats: [{ id: 'a', title: '<b>Old</b>', until: 0 }, { id: 'b', title: 'New', until: 9e9 }], earlier: 1, finishing: 0 };
  const no = setup({ deleted: [before] }, false);
  await no.showDeleted();
  assert.ok(!no.body.innerHTML.includes('<b>Old</b></b>') && no.body.innerHTML.includes('&lt;b&gt;Old')); 
  no.body.all.onclick(); await tick();
  assert.deepEqual(no.sent.map(p => p.action), ['deleted'], 'nothing is sent on Cancel');
  const yes = setup({ deleted: [before, { chats: [before.chats[1]], earlier: 0, finishing: 0 }], erase: [{ erased: 1, waiting: 0, why: '' }] });
  await yes.showDeleted(); yes.body.all.onclick(); await tick();
  assert.equal(yes.sent[1].ids, 'earlier');
  assert.deepEqual(yes.said, ['draft jcc-draft-a', '1 chat deleted for good.']);
  assert.match(yes.asked[0].text, /can’t be undone/);
});

test('one that could not be finished is not called deleted', async () => {
  const now = { chats: [{ id: 'a', title: 'Old', until: 0 }], earlier: 1, finishing: 0 };
  const s = setup({ deleted: [now, { chats: [], earlier: 0, finishing: 1 }], erase: [{ erased: 0, waiting: 1, why: 'A file is in use.' }] });
  await s.showDeleted(); s.body.all.onclick(); await tick();
  assert.equal(s.said.at(-1), '1 chat not deleted yet. A file is in use.');
  assert.match(s.body.innerHTML, /1 chat is still being deleted/); assert.match(s.body.innerHTML, /There are no deleted chats/);
  const failed = setup({ deleted: [now, now], erase: [new Error('No answer.')] });
  await failed.showDeleted(); failed.body.all.onclick(); await tick();
  assert.equal(failed.said.at(-1), 'problem: No answer.'); assert.match(failed.body.innerHTML, /Old/);
});

test('what stays of a deleted chat is counted in plain words', () => {
  const { madeWords } = setup({});
  assert.equal(madeWords({ reminders: 1, timers: 0, notes: 0 }), '1 reminder');
  assert.equal(madeWords({ reminders: 2, timers: 1, notes: 3 }), '2 reminders, 1 timer and 3 quick notes');
  assert.equal(madeWords({ reminders: 0, timers: 0, notes: 0 }), ''); assert.equal(madeWords(null), '');
});
