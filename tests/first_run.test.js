// Getting started (nova-start.js): waiting for a sign-in to finish. Stand-ins only: nothing is signed in to.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-start.js'), 'utf8');
const between = (from, to) => source.slice(source.indexOf(from), source.indexOf(to, source.indexOf(from)));

// The clock is a stand-in: each wait passes at once and moves it on.
function watcher(answer) {
  const asked = [], clock = { now: 0 };
  const context = { N: {}, setTimeout: (done, ms) => { clock.now += ms; done(); }, api: async (where, body) => { asked.push(body); return answer(asked.length); } };
  vm.createContext(context); vm.runInContext(between('const EVERY', '\n') + '\n' + between('N.watchSignIn', '\n/* ----------'), context);
  return { watch: context.N.watchSignIn, asked, clock };
}

test('a sign-in that takes ten minutes is still noticed', async () => {
  const w = watcher(n => ({ id: 'codex', state: n === 1 ? 'installing' : n === 600 ? 'done' : 'waiting' })), seen = new Set();
  assert.equal((await w.watch('codex', () => true, now => seen.add(now.state))).state, 'done');
  assert.equal(w.clock.now, 600000);
  assert.deepEqual([...seen], ['installing', 'waiting', 'done']);
  assert.equal(JSON.stringify(w.asked[0]), JSON.stringify({ action: 'progress', id: 'codex' }), 'only that sign-in is asked about');
});

test('one failed look does not end the wait, and leaving the screen does', async () => {
  const w = watcher(n => { if (n === 1) throw new Error('away for a moment'); return { state: n === 3 ? 'done' : 'opening' }; });
  assert.equal((await w.watch('claude', () => true)).state, 'done');
  const closed = watcher(() => ({ state: 'done' }));
  assert.equal(await closed.watch('claude', () => false), null);
  assert.equal(closed.asked.length, 0);
});

test('a sign-in that failed, was stopped or is no longer known ends the wait at once', async () => {
  for (const state of ['failed', 'stopped', '']) {
    const w = watcher(() => ({ state, why: 'why' }));
    assert.equal((await w.watch('codex', () => true)).state, state);
    assert.equal(w.asked.length, 1);
  }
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

test('the microphone stays open while setup listens, even before "Hey JARVIS" is ready on this computer', async () => {
  const voice = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-voice.js'), 'utf8').replace(/\r\n/g, '\n'), from = voice.indexOf('async function micSync()'), code = voice.slice(from, voice.indexOf('\n}\n', from) + 3);
  for (const [setup, on] of [[true, true], [false, false]]) {
    const A = { micOn: true, micStart: async () => { A.micOn = true; }, micStop: () => { A.micOn = false; }, hear: () => () => {} };
    const context = { A, document: { body: { classList: { contains: name => setup && name === 'nv-setup-hears' } } }, voiceMode: false, dictating: false, meterTimer: 0, teaching: null, routed: null, wakeLoop: null,
      wakeWanted: () => true, wakeHere: () => false, engine: () => 'whisper', route() {}, browserWake() {}, tellWaiting() {}, notify() {} };
    vm.createContext(context); await vm.runInContext(code + ';micSync()', context);
    assert.equal(A.micOn, on);
  }
});

test('the second press of a double-click does not answer the next question', () => {
  const press = source.slice(source.indexOf("layer.addEventListener('click'"), source.indexOf("layer.addEventListener('submit'"));
  let listener; const done = [], context = { Date, shownAt: Date.now(), layer: { addEventListener: (_, f) => { listener = f; } }, finish: say => done.push(say), back() {}, pick() {}, DO: {} };
  vm.createContext(context); vm.runInContext(press, context);
  const b = { type: 'button', matches: () => false, dataset: { try: 'What can you do?' } }, target = { closest: () => b };
  listener({ target, detail: 2 }); assert.equal(done.length, 0);
  listener({ target, detail: 1 }); listener({ target, detail: 0 });      // (0: pressed with the keyboard)
  assert.deepEqual(done, ['What can you do?', 'What can you do?']);
  context.shownAt -= 600; listener({ target, detail: 2 });
  assert.equal(done.length, 3, 'quick presses on a screen that has been there a while all count');
});

// The AI that runs on this computer: its download, seen from the window.
const farther = (answers, screen = '') => {
  const told = [], heard = []; let loads = 0;
  const context = { rest: async () => {}, N: { loadServices: async () => { loads++; } }, layer: screen ? {} : null, screen, notify: words => told.push(words), setTimeout: done => done(), api: async () => { const now = answers.shift(); if (!now) throw new Error('away for a moment'); return now; } };
  vm.createContext(context); vm.runInContext(between('const EVERY', '\n') + '\n' + between('const watchers', '\n/* ----------'), context);
  return { N: context.N, told, heard, loads: () => loads };
};
test('the owner is told once when the AI on this computer is here, wherever they are', async () => {
  const w = farther([{ fetching: true, done: 1 }, null, { fetching: false, ready: true, came: true }]);
  const first = w.N.watchOwnAI(now => w.heard.push(now)); await w.N.watchOwnAI(now => w.heard.push(now)); await first;
  assert.deepEqual(w.told, ['The AI on this computer is ready.']); assert.equal(w.loads(), 1); assert.equal(w.heard.length, 4, 'both screens hear every step, through one failed look');
});
test('a download that failed says why, and one that was stopped says nothing', async () => {
  const failed = farther([{ fetching: false, error: 'The download stopped.' }]); await failed.N.watchOwnAI(); assert.deepEqual(failed.told, ['The download stopped.']);
  const stopped = farther([{ fetching: false, error: '', ready: true }]); await stopped.N.watchOwnAI(); assert.deepEqual(stopped.told, [], 'nor when another model is here already');
  const seen = farther([{ fetching: false, error: 'The download stopped.' }], 'own'); await seen.N.watchOwnAI(); assert.deepEqual(seen.told, [], 'the screen says it itself');
});
test('setup offers it only where it can run, and says why where it cannot', () => {
  const rows = own => { const context = { own, N: { ownFar: () => '1.0 of 2.9 GB' }, accounts: [], gemini: null, esc: s => s, row: (data, name, about) => name + ': ' + about + '|', ready: () => false };
    vm.createContext(context); vm.runInContext(between('const AIS', ';') + ';' + between('function aiRows', '\nfunction ').replace(/\r/g, '') + ';out = [aiRows(), aiNote()]', context); return [...context.out]; };
  const [can, none] = rows({ can: true, size_said: '2.9 GB' }); assert.match(can, /On this computer: Free and private\. 2\.9 GB to download/); assert.equal(none, '');
  assert.match(rows({ can: true, fetching: true })[0], /1\.0 of 2\.9 GB downloaded/);
  const [cannot, why] = rows({ can: false, why_not: 'This Mac has an Intel processor.' }); assert.doesNotMatch(cannot, /On this computer/); assert.match(why, /Intel/);
});
