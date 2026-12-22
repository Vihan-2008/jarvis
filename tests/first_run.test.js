// Getting started (nova-start.js): waiting for a sign-in to finish. Stand-ins only: nothing is signed in to.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-start.js'), 'utf8');
const between = (from, to) => source.slice(source.indexOf(from), source.indexOf(to, source.indexOf(from)));

// The clock is a stand-in: each wait passes at once and moves it on.
function watcher(answer) {
  const asked = [], clock = { now: 0 };
  const context = { N: {}, Date: { now: () => clock.now }, setTimeout: (done, ms) => { clock.now += ms; done(); }, api: async (where, body) => { asked.push(body); return answer(asked.length); } };
  vm.createContext(context); vm.runInContext(between('const PATIENCE', '\n') + '\n' + between('N.watchAccount', '\n/* ----------'), context);
  return { watch: context.N.watchAccount, asked, clock };
}

test('a sign-in that takes ten minutes is still noticed', async () => {
  const w = watcher(n => ({ accounts: [{ id: 'codex', signed_in: n === 150 }] }));
  assert.equal((await w.watch('codex', () => true)).signed_in, true);
  assert.equal(w.clock.now, 600000);
  assert.equal(JSON.stringify(w.asked[0]), JSON.stringify({ action: 'status', id: 'codex', fresh: true }), 'only that account is asked');
});

test('one failed look does not end the wait, and closing the card does', async () => {
  const w = watcher(n => { if (n === 1) throw new Error('away for a moment'); return { accounts: [{ id: 'claude', signed_in: n === 3 }] }; });
  assert.equal((await w.watch('claude', () => true)).id, 'claude');
  const closed = watcher(() => ({ accounts: [{ signed_in: true }] }));
  assert.equal(await closed.watch('claude', () => false), null);
  assert.equal(closed.asked.length, 0);
});

test('it gives up in the end, so the card can say so', async () => {
  const w = watcher(() => ({ accounts: [{ signed_in: false }] }));
  assert.equal(await w.watch('codex', () => true), null);
  assert.ok(w.asked.length < 300);
});

test('a question left without an answer is offered again until it has been answered', () => {
  const ask = messages => { const context = { chat: { messages } }; vm.createContext(context); vm.runInContext(between('const unanswered', 'const hasAI') + ';out = unanswered()', context); return context.out; };
  const said = content => ({ role: 'user', content }), needs = { role: 'assistant', status: 'failed', needs: 'ai' }, failed = { role: 'assistant', status: 'failed' }, done = { role: 'assistant', status: 'done' };
  assert.equal(ask([said('Why is the sky blue?'), needs]), 'Why is the sky blue?');
  assert.equal(ask([said('Why is the sky blue?'), needs, said('Why is the sky blue?'), failed, said('open calculator'), done]), 'Why is the sky blue?', 'something else was done meanwhile');
  assert.equal(ask([said('Why is the sky blue?'), needs, said('Why is the sky blue?'), done]), '');
  assert.equal(ask([]), '');
});

test('Shift+Tab goes round the modes without ever turning all asking off', async () => {
  const modes = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-permissions.js'), 'utf8').replace(/\r\n/g, '\n'), cut = (from, to) => modes.slice(modes.indexOf(from), modes.indexOf(to, modes.indexOf(from)));
  const context = { info: { mode: 'sending' }, toast() {} }; context.setMode = async id => { context.info.mode = id; };
  vm.createContext(context); vm.runInContext(cut('const ORDER', '\n') + '\n' + cut('const ROUND', '\n\n') + '\nthis.cycle = cycle;', context);
  const seen = []; for (let i = 0; i < 5; i++) { context.cycle(); await null; seen.push(context.info.mode); }
  assert.deepEqual(seen, ['all', 'edits', 'plan', 'sending', 'all']);
  context.info.mode = 'bypass'; context.cycle(); await null;
  assert.equal(context.info.mode, 'sending', 'and it leads out of Bypass');
});

test('the website, the guide and the app say the same about how often it looks for updates', () => {
  const read = name => fs.readFileSync(path.join(__dirname, '..', name), 'utf8');
  assert.match(read('jcc/updates.py'), /PEEK = 600\.0/);
  for (const page of ['website/index.html', 'website/download.html', 'website/features.html', 'docs/INSTALL.md', 'jcc/static/nova-voice.js']) assert.match(read(page), /every ten minutes/, page);
});
