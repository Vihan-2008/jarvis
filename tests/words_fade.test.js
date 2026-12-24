// What JARVIS said last (wordsFade in nova-voice.js): it stays long enough to read, then fades. A question stays.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const voice = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-voice.js'), 'utf8').replace(/\r\n/g, '\n');
const from = voice.indexOf("let fading = 0, fadingFor = '';"), code = voice.slice(from, voice.indexOf('\n}\n', voice.indexOf('function wordsFade', from)) + 3);
function screen(said) {
  let now = 0, waiting = []; const marks = new Set(), c = { capMe: { textContent: said }, captions: { classList: { add: m => marks.add(m), remove: m => marks.delete(m) } }, phase: 'speaking', focus: null,
    setTimeout: (run, ms) => { const t = { run, at: now + ms }; waiting.push(t); return t; }, clearTimeout: t => { waiting = waiting.filter(x => x !== t); } };
  vm.createContext(c); vm.runInContext(code, c);
  c.at = seconds => { for (;;) { const due = waiting.filter(t => t.at <= seconds * 1000).sort((a, b) => a.at - b.at)[0]; if (!due) break; waiting = waiting.filter(t => t !== due); now = due.at; due.run(); } now = seconds * 1000; };
  c.go = phase => { c.phase = phase; c.wordsFade(); }; c.marks = marks; return c;
}

test('it stays while it is spoken, and fades a while after, however often listening starts afresh', () => {
  const s = screen('Here is the weather.'); s.go('speaking'); s.at(30); assert.ok(s.capMe.textContent, 'still being said');
  s.go('listening'); for (let t = 33; t < 38; t++) { s.at(t); s.go('listening'); } assert.ok(s.capMe.textContent && !s.marks.has('said'), 'time to read it');
  s.at(38.2); assert.ok(s.marks.has('said'), 'fading'); s.at(39); assert.equal(s.capMe.textContent, ''); assert.ok(!s.marks.has('said'), 'the next words are not faded');
});

test('a long reply gets longer, a question waits, and the next request starts over', () => {
  const long = screen('word '.repeat(40).trim()); long.go('idle'); long.at(15); assert.ok(long.capMe.textContent); long.at(17); assert.equal(long.capMe.textContent, '');
  const asks = screen('Shall I send it?'); asks.go('listening'); asks.at(300); assert.equal(asks.capMe.textContent, 'Shall I send it?');
  const next = screen('Done.'); next.go('listening'); next.at(6); next.go('thinking'); next.at(60); assert.equal(next.capMe.textContent, 'Done.', 'whoever writes the next words clears these');
  const busy = screen('Half a reply'); busy.focus = 'turn'; busy.go('listening'); busy.at(60); assert.ok(busy.capMe.textContent, 'more of it is still coming');
});

test('where nothing can listen yet, it does not go on saying that it speaks', async () => {
  const at = voice.indexOf("async function listen(mode = 'command'"), said = [], c = { muted: false, capture: null, voiceMode: true, dictating: false, stopCapture() {}, engine: () => '', working: () => c.busy, busy: false, notify() {}, setPhase: next => said.push(next) };
  vm.createContext(c); vm.runInContext(voice.slice(at, voice.indexOf('\n}\n', at) + 3), c);
  await c.listen('command'); c.busy = true; await c.listen('command'); await c.listen('dictate');
  assert.deepEqual(said, ['idle', 'thinking'], 'dictating is not a conversation, and changes nothing');
});

test('after a request that was typed while it listened, it says that it listens again', async () => {
  const at = voice.indexOf("async function listen(mode = 'command'"), said = [], c = { muted: false, capture: { mode: 'command' }, voiceMode: true, phase: 'speaking', speaker: { active: () => c.talks }, talks: true, setPhase: next => { said.push(next); c.phase = next; } };
  vm.createContext(c); vm.runInContext(voice.slice(at, voice.indexOf('\n}\n', at) + 3), c);
  await c.listen('command'); assert.deepEqual(said, [], 'still speaking');
  c.talks = false; await c.listen('command'); await c.listen('command'); assert.deepEqual(said, ['listening'], 'said once');
  c.phase = 'thinking'; await c.listen('command'); assert.equal(c.phase, 'thinking', 'work that goes on is not hidden');
});
