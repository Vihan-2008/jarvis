// Talking over JARVIS: what stops it and what does not, and the names it expects to hear. Pure logic, no microphone.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const voice = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-voice.js'), 'utf8');
const between = (from, to) => voice.slice(voice.indexOf(from), voice.indexOf(to, voice.indexOf(from)));
const line = start => voice.slice(voice.indexOf(start), voice.indexOf('\n', voice.indexOf(start)));

// The barge branch of heard(), afterSpeech() and the weighing of what was said over JARVIS, with the window around them faked.
function room({ working = false, running = false, talking = true, asked = false } = {}) {
  const log = [], timers = [], hints = [];
  let now = 1000000;
  const context = {
    options: { assistant: { name: 'JARVIS' }, hands_free: true }, lastSpoken: '', log, voiceMode: true, confirmOpen: null, wantListen: false,
    interrupting: false, capture: null, leaving: false, phase: 'speaking', quietSince: 0, askedSomething: asked, nameOnlyUntil: 0, startedByYou: false,
    speaker: { hush: () => log.push('hush'), hold: on => log.push('hold:' + on), active: () => talking }, wasSpeaking: true,
    turns: new Map(running ? [['t', {}]] : []), focus: running ? 't' : null, capYou: { textContent: '' },
    noteFalseStart: () => log.push('false start'), carryOn: was => log.push('carry on:' + was), hint: text => hints.push(text), listen: mode => log.push('listen:' + mode),
    interrupt: text => log.push('stop and take: ' + text), wakeHeard: () => {}, words: t => String(t).toLowerCase().split(/\W+/).filter(Boolean),
    setPhase: p => { context.phase = p; }, leave: () => {}, afterSpeechRest: () => {},
    send: (text, spoken, extra) => { log.push('weigh: ' + text + (extra.heard ? ' [heard]' : '')); return Promise.resolve(); },
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; }, clearTimeout: () => {},
    Date: { now: () => now },
  };
  vm.createContext(context);
  vm.runInContext([between('const wakeWord', 'const heardName'), between('function withoutName', '// Dictation'),
    line('const STOP_NOW'), line('const CORRECTS'), 'var overWork = ' + working + ';', between('let overWork', 'const FILLER').replace(/^let overWork = false, /, 'var '), line('const FILLER'),
    between('function afterSpeech', '/* ---------- the core'),
    between('function heard(', '  if (mode === \'dictate\')') + '}',
    'this.say = (text, extra = {}) => heard(text, "barge", extra.noisy, extra.near, extra.faint); this.held = () => heldOver; this.isJudging = () => !!judging; this.called = () => calledAt;'].join('\n'), context);
  const barge = context.heard;
  context.heard = (text, mode, ...rest) => (mode === 'command' ? log.push('heard: ' + text + ' (' + rest[3] + ')') : barge(text, mode, ...rest));
  return Object.assign(context, { timers, hints, later: ms => { now += ms; }, fire: ms => timers.filter(t => t.ms === ms).forEach(t => t.fn()) });
}

test('side talk while JARVIS speaks does not stop it: it keeps talking, and is weighed at most 6 seconds later', () => {
  const r = room();
  r.say('We can sort the post out later');
  assert.deepEqual(r.log, ['hold:false']);
  assert.equal(r.held()[0].text, 'We can sort the post out later');
  assert.equal(r.capYou.textContent, 'We can sort the post out later');
  assert.deepEqual(r.hints, ['Heard that. Say “JARVIS” to cut in now.']);
  r.fire(6000);
  assert.deepEqual(r.log, ['hold:false', 'hold:true', 'weigh: We can sort the post out later [heard]'], 'it pauses where it is and the AI decides');
  assert.ok(r.isJudging());
  r.fire(4000);
  assert.equal(r.log.at(-1), 'hold:false', 'no verdict in 4 seconds: it carries on meanwhile');
  const hum = room(); hum.say('mm-hmm');
  assert.deepEqual([hum.log, hum.hints, hum.timers.length], [['hold:false'], [], 0], 'a sound of agreement is not weighed');
});

test('what sounds like a correction is weighed at once, without cancelling anything', () => {
  for (const said of ['no mum, later', 'Actually I was thinking we go out', 'wait for me']) {
    const r = room(); r.say(said);
    assert.deepEqual(r.log, ['hold:true', 'weigh: ' + said + ' [heard]'], said);
  }
  const busy = room({ running: true }); busy.say('no, I meant the other one');
  assert.deepEqual(busy.log, ['stop and take: no, I meant the other one'], 'while a reply is still being worked on, a correction stops it');
});

test('its name with words, or stop, stops it at once', () => {
  for (const said of ['JARVIS, open the second one', 'stop', 'Okay, stop.', 'please stop', 'ok that\'s enough', 'stop please', 'Jarvis. Enough.']) {
    const r = room(); r.say(said);
    assert.deepEqual(r.log, ['stop and take: ' + said], said);
  }
  for (const said of ['stop it you two', 'pause the film', 'hold on a second']) {
    const r = room(); r.say(said);
    assert.ok(!r.log.some(l => l.startsWith('stop and take')), said);
  }
});

test('what was held is dropped when it is stopped by name', () => {
  const r = room(); r.say('pass me the charger'); r.say('JARVIS, stop');
  assert.equal(r.held().length, 0);
  r.fire(6000);
  assert.ok(!r.log.some(l => l.startsWith('weigh')), 'never sent afterwards');
});

test('its name alone pauses it where it is, without cancelling anything', () => {
  const r = room(); r.say('JARVIS.');
  assert.deepEqual(r.log, ['hold:true']);
  r.fire(5000);
  assert.deepEqual(r.log, ['hold:true', 'hold:false'], 'nothing followed (a noise written as its name): it carries on from the same word');
  const named = room(); named.say('Jarvis'); named.say('open the email from Rohan');
  assert.deepEqual(named.log, ['hold:true', 'stop and take: open the email from Rohan'], 'just after its name, what is said is for it');
  const busy = room({ working: true, running: true }); busy.say('Jarvis');
  assert.deepEqual(busy.log, ['carry on:true'], 'work in progress carries on');
  busy.fire(10000);
  assert.equal(busy.hints.at(-1), '', 'the listening hint goes once the moment has passed');
});

test('side talk while it works is left alone', () => {
  const r = room({ working: true, running: true }); r.say('Hey buddy, can you grab the door');
  assert.deepEqual(r.log, ['carry on:true']);
});

test('once it has finished talking, what was held is looked at: an answer only if said as its question ended', () => {
  const r = room({ talking: false }); r.say('yeah let\'s go');
  assert.deepEqual(r.log, ['hold:false', 'heard: yeah let\'s go (over)'], 'its voice had ended meanwhile: it moves on, never left deaf');
  const early = room({ asked: true }); early.say('yeah let\'s go'); early.later(8000); early.afterSpeech();
  assert.equal(early.log.at(-1), 'heard: yeah let\'s go (over)', 'said 8 seconds before the question: not an answer to it');
  const answer = room({ asked: true }); answer.say('mm-hmm'); answer.later(1000); answer.afterSpeech();
  assert.equal(answer.log.at(-1), 'heard: mm-hmm (answer)', 'a "mm-hmm" as the question ends is a yes');
  const several = room(); several.say('one'); several.say('two'); several.say('three'); several.say('four'); several.afterSpeech();
  assert.equal(several.log.at(-1), 'heard: two\nthree\nfour (over)', 'the last three, in order');
});

test('when other people are talking, nothing said over JARVIS is weighed', () => {
  const r = room(); r.nameOnlyUntil = Infinity; r.say('see you at the station');
  assert.deepEqual([r.log, r.held().length], [["hold:false"], 0]);
});

test('the reply to what was weighed replaces what it was saying; not meant for it, it carries on', () => {
  assert.match(voice, /if \(judging && turn\.id === focus && turn\.text\.slice\(turn\.said\)\.trim\(\)\) \{ endJudging\(false\); speaker\.hush\(\); hint\(''\); \}/);
  assert.match(voice, /const weighed = !!judging; endJudging\(true\);[\s\S]{0,400}if \(weighed && speaker\.active\(\)\) setPhase\('speaking'\);/);
  assert.match(voice, /interrupting = true; dropHeld\(\);/);
});

test('the names JARVIS just said are what the speech service is told to expect', () => {
  const context = { options: { assistant: { name: 'JARVIS' } } };
  vm.createContext(context);
  vm.runInContext(between('const heardName', '// Its name alone') + '\nthis.note = noteNames; this.hint = sayHint;', context);
  context.note('You have two emails from Rohan Mitter. The first is about the Quarterly Plan. Want me to open it?');
  assert.equal(context.hint(), 'Quarterly Plan, Rohan Mitter');
  for (let i = 0; i < 20; i++) context.note('A note from Zed' + 'abcdefghijklmnopqrstuvwxyz'[i] + 'ina Longsurname.');
  assert.ok(context.hint().length <= 190);
  assert.ok(!context.hint().includes('Rohan'), 'only the last few replies');
});

// Overheard and judged not for JARVIS (jcc/decide.py): nothing is said; a middling line shows only a quiet hint on screen.
function leftAloneRoom({ judging = null, talking = false, hands = true } = {}) {
  const log = [], timers = [], hints = [];
  const context = {
    judging, voiceMode: true, options: { hands_free: hands }, muted: false, restBy: 10000, capYou: { textContent: 'no mum' }, capHint: { textContent: '' },
    speaker: { active: () => talking }, endJudging: resume => log.push('end judging:' + resume), notForMe: () => log.push('not for me'),
    hint: text => { hints.push(text); context.capHint.textContent = text; }, setPhase: p => log.push('phase:' + p), listen: (mode, again) => log.push('listen:' + mode + ':' + again),
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; }, clearTimeout: () => {}, Date: { now: () => 1000 },
    speak: () => log.push('SPOKE'),
  };
  vm.createContext(context);
  vm.runInContext(between('let hintClear', '// Something was said after'), context);
  return { context, log, timers, hints, leftAlone: q => vm.runInContext('leftAlone(' + JSON.stringify(q) + ')', context) };
}

test('a line left alone says nothing and listens again', () => {
  const room = leftAloneRoom();
  room.leftAlone('');
  assert.deepEqual(room.log, ['end judging:true', 'not for me', 'listen:command:true']);
  assert.deepEqual(room.hints, []);
  assert.equal(room.context.capYou.textContent, '', 'the words heard are cleared from the screen');
});

test('a middling line shows the quiet hint for a few seconds, never out loud', () => {
  const room = leftAloneRoom();
  room.leftAlone("Not sure that was for me. Start with “JARVIS” if it was.");
  assert.deepEqual(room.hints, ["Not sure that was for me. Start with “JARVIS” if it was."]);
  assert.ok(!room.log.includes('SPOKE'));
  assert.equal(room.timers[0].ms, 6000);
  room.timers[0].fn();
  assert.deepEqual(room.hints.at(-1), '', 'and then it goes');
});

test('weighed while JARVIS was talking: it carries on talking', () => {
  const room = leftAloneRoom({ judging: {}, talking: true });
  room.leftAlone('');
  assert.deepEqual(room.log.at(-1), 'phase:speaking');
});

test('the server saying a line was left alone ends the turn before it starts', () => {
  assert.match(voice, /if \(started\.ignored\) \{ leftAlone\(started\.hint\); return started; \}/);
});
