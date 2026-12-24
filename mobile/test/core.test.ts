import assert from 'node:assert/strict';
import { test } from 'node:test';
import { AiError, Answer, chatModels, clock, explain, heard, oneAnswers, pickModel, pickModels, recent, replying, service, titleFrom } from '../src/core/ai.ts';
import { blocks, plainWords, safeLink, sentences, spans, spoken } from '../src/core/blocks.ts';
import { readPairCode } from '../src/core/pair.ts';
import { byDay, reminderAt } from '../src/core/when.ts';

const KEY = 'ab'.repeat(32), CODE = '0f'.repeat(16);

test('a pairing code is read from every place it can come from, and nothing else is', () => {
  for (const text of [`https://vihan-2008.github.io/jarvis/phone/#${KEY}.${CODE}`, `jarvis://pair?c=${KEY}.${CODE}`, ` ${KEY.toUpperCase()}.${CODE}\n`])
    assert.deepEqual(readPairCode(text), { computer: KEY, code: CODE });
  for (const text of ['', 'https://example.com', `${KEY}.${CODE}0`, `${KEY}${CODE}`, `a${KEY}.${CODE}`]) assert.equal(readPairCode(text), null, text);
});

test('an answer cut into pieces anywhere comes out whole', () => {
  const lines = ['data: {"choices":[{"delta":{"content":"Hé"}}]}', '', ': hi', 'data: {"choices":[{"delta":{"content":"llo"},"finish_reason":"stop"}]}', 'data: [DONE]', ''].join('\r\n');
  for (let size = 1; size < 30; size++) {
    const a = new Answer();
    let said = '';
    for (let i = 0; i < lines.length; i += size) said += a.take(lines.slice(i, i + size));
    said += a.end();
    assert.equal(said, 'Héllo'); assert.equal(a.text, 'Héllo'); assert.equal(a.why, 'stop');
  }
});

test('tools are put together from pieces, and bad arguments do no harm', () => {
  const a = new Answer();
  a.take('data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"x","function":{"name":"web_search","arguments":"{\\"q"}}]}}]}\n');
  a.take('data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\\":\\"rain\\"}"}},{"index":1,"id":"y","function":{"name":"b","arguments":"[1"}}]}}]}\n');
  assert.deepEqual(a.calls().map(c => [c.id, c.name, c.args]), [['x', 'web_search', { q: 'rain' }], ['y', 'b', {}]]);
  a.take('data: {"error":{"message":"quota"}}\n');
  assert.equal(a.trouble, 'quota');
});

test('the model is the one chosen, or the best the service has', () => {
  const g = service('gemini')!;
  assert.equal(pickModel(g, ['models/gemini-embedding-001', 'models/gemini-3-pro', 'models/gemini-flash-latest']), 'gemini-flash-latest');
  assert.equal(pickModel(g, ['models/gemini-3-pro'], 'gemini-3-pro'), 'gemini-3-pro');
  assert.equal(pickModel(g, ['models/gemini-3-pro'], 'gone'), 'gemini-3-pro');
  assert.equal(pickModel(g, [], 'gemini-x'), 'gemini-x');
  assert.equal(explain('Groq', 429, '').limit, true); assert.equal(explain('Groq', 400, 'bad').limit, false); assert.match(explain('Gemini', 400, 'API key not valid').message, /key/);
});

test('a long chat keeps its newest part, and always the last message', () => {
  const m = [{ text: 'a'.repeat(50) }, { text: 'b'.repeat(50) }, { text: 'c'.repeat(500) }];
  assert.equal(recent(m, 100).length, 1); assert.equal(recent(m, 550).length, 2);
  assert.equal(titleFrom('  Plan a trip\nto Goa'), 'Plan a trip'); assert.ok(titleFrom('word '.repeat(40)).length <= 50); assert.equal(titleFrom('  '), 'New chat');
});

test('markdown becomes blocks', () => {
  const got = blocks('# Hi\nOne **two** `x*y*`\n\n- a\n  - b\n1. c\n\n```py\nprint(1)\n\n```\n> q\n> r\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n---');
  assert.deepEqual(got.map(b => b.kind), ['head', 'text', 'item', 'item', 'item', 'code', 'quote', 'table', 'rule']);
  assert.deepEqual(got[1], { kind: 'text', spans: [{ text: 'One ' }, { text: 'two', bold: true }, { text: ' ' }, { text: 'x*y*', code: true }] });
  assert.equal((got[3] as any).depth, 1); assert.equal((got[5] as any).text, 'print(1)\n');
  assert.equal(blocks('```\nstill being written')[0].kind, 'code');
  assert.deepEqual(spans('snake_case_name 2 * 3 * 4'), [{ text: 'snake_case_name 2 * 3 * 4' }]);
});

test('only plain addresses can be opened', () => {
  assert.equal(safeLink('javascript:alert(1)'), ''); assert.equal(safeLink('jarvis://pair?c=1'), ''); assert.equal(safeLink('file:///etc'), '');
  assert.equal(spans('[a](jarvis://pair)')[0].link, undefined);
  assert.equal(spans('see https://a.b/c.')[1].link, 'https://a.b/c');
});

test('a link to another note is one only in a note, and what was written everywhere else', () => {
  assert.deepEqual(spans('See [[Trips/Peru#Food|the trip]] now')[1], { text: '[[Trips/Peru#Food|the trip]]', note: { name: 'Trips/Peru', label: 'the trip' } });
  assert.equal(plainWords('a [[1, 2], [3, 4]] b [[Peru]]'), 'a [[1, 2], [3, 4]] b [[Peru]]');
  assert.equal(spans('`[[ -f x ]]`')[0].note, undefined);
});

test('what is said aloud is whole sentences without marks', () => {
  assert.deepEqual(sentences('Hello there. How are', false), { ready: ['Hello there.'], rest: ' How are' });
  assert.deepEqual(sentences(' How are', true).ready, [' How are']);
  assert.deepEqual(sentences('See:\n```\na. b. c', false).ready, ['See:\n']);
  assert.equal(spoken('**Hi** [there](https://a.b)\n```\nx\n```'), 'Hi there\nThe code is on the screen.');
});

test('chats fall under the right day, and reminders need a real time ahead', () => {
  const now = new Date(2026, 11, 23, 12), at = (d: number, h = 9) => new Date(2026, 11, d, h).getTime() / 1000;
  assert.deepEqual(byDay([{ updated: at(1) }, { updated: at(23, 0) }, { updated: at(22, 23) }, { updated: at(20) }], now).map(g => g.title).slice(0, 3), ['Today', 'Yesterday', 'This week']);
  assert.equal(reminderAt('soon'), null); assert.equal(reminderAt('2020-01-01T00:00:00Z'), null); assert.ok(reminderAt(new Date(Date.now() + 60_000).toISOString()));
});

test('a reply tells the AI which message it is about, and shows it as plain words', () => {
  assert.equal(replying(null), '');
  assert.match(replying({ role: 'assistant', text: 'Soup or pasta' }), /a message of yours[^]*<quoted>\nSoup or pasta\n<\/quoted>/);
  assert.match(replying({ role: 'user', text: 'x'.repeat(9000) }), /^.{0,300}the user’s own[^]{0,2300}$/s);
  assert.equal(plainWords('## Dinner\n\n- **Soup**\n- [pasta](https://example.com)\n\n```\nmy_code\n```'), 'Dinner Soup pasta my_code');
});

test('a silent or full model makes room for the next, and is not waited for again', async () => {
  const g = service('gemini')!, has = ['models/gemini-2.5-flash-preview-tts', 'models/gemini-2.5-flash', 'models/gemini-3-pro-image', 'models/gemini-flash-lite-latest', 'models/gemini-flash-latest'];
  assert.deepEqual(chatModels(has), ['gemini-2.5-flash', 'gemini-flash-lite-latest', 'gemini-flash-latest']);
  assert.deepEqual(pickModels(g, has), ['gemini-flash-latest', 'gemini-flash-lite-latest', 'gemini-2.5-flash']);
  assert.deepEqual(pickModels(g, has, 'gemini-2.5-flash', 1), ['gemini-2.5-flash']);
  let clock = 0;
  const asked: string[] = [], ask = async (m: string) => { asked.push(m); if (m === 'a') throw explain('X', 503, ''); return m; };
  assert.equal(await oneAnswers('x', ['a', 'b'], ask, () => clock), 'b');
  assert.equal(await oneAnswers('x', ['a', 'b'], ask, () => clock), 'b');
  assert.deepEqual(asked, ['a', 'b', 'b']);
  clock = 11 * 60_000;
  await oneAnswers('x', ['a', 'b'], ask, () => clock);
  assert.deepEqual(asked.slice(3), ['a', 'b']);
  await assert.rejects(oneAnswers('y', ['a'], ask), /having trouble/);
  const wrong: string[] = [];
  await assert.rejects(oneAnswers('z', ['a', 'b'], async m => { wrong.push(m); throw explain('X', 401, ''); }), /did not accept its key/);
  assert.deepEqual(wrong, ['a'], 'a refused key is refused by every model');
});

test('silence ends a question, words keep it going, and Stop is not silence', async () => {
  const never = () => new Promise<string>(() => {}), silence = () => new AiError('silent', true, true), stop = new AbortController();
  await assert.rejects(heard(stop.signal, 20, silence, never), /silent/);
  assert.equal(await heard(stop.signal, 30, silence, async (_, came) => { came(); await new Promise(r => setTimeout(r, 80)); return 'late but talking'; }), 'late but talking');
  const waits = heard(stop.signal, 5000, silence, never);
  stop.abort();
  await assert.rejects(waits, /stopped/);
  await assert.rejects(heard(stop.signal, 5000, silence, never), /stopped/);
});

test('the wait goes by the clock that is lent to it, and one clock is enough for many words', async () => {
  const own = clock.after, runs: { then: () => void; on: boolean }[] = [];
  clock.after = (_, then) => { const one = { then, on: true }; runs.push(one); return () => { one.on = false; }; };
  try {
    const waits = heard(new AbortController().signal, 5, () => new AiError('silent', true, true), (_, came) => { for (let n = 0; n < 300; n++) came(); return new Promise<string>(() => {}); });
    assert.equal(runs.length, 1);
    const early = Date.now; Date.now = () => early() + 1000;
    try { runs[0].then(); } finally { Date.now = early; }
    assert.equal(runs.length, 2, 'words came, so it waits on');
    const real = Date.now; Date.now = () => real() + 61_000;
    try { runs[1].then(); } finally { Date.now = real; }
    await assert.rejects(waits, /silent/);
  } finally { clock.after = own; }
});
