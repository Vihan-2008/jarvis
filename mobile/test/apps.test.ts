import assert from 'node:assert/strict';
import { test } from 'node:test';
import { KINDS, way } from '../src/core/links.ts';
import { clean, doneSoFar, handsRules, lighter, meantForApps, stepFrom, taskOf } from '../src/core/steps.ts';

test('an app is opened only at an address put together here', () => {
  assert.equal(way('whatsapp', { to: '+91 98765-43210', text: 'Late & sorry #1?' }, true)?.url, 'https://wa.me/919876543210?text=Late%20%26%20sorry%20%231%3F');
  assert.equal(way('text_message', { text: 'Hi' }, true)?.url, 'sms:&body=Hi');
  assert.equal(way('text_message', { to: '100', text: 'Hi' }, false)?.url, 'sms:100?body=Hi');
  assert.equal(way('email', { to: 'a@b.co', subject: 'S&bcc=x@y.z', text: 'T' }, false)?.url, 'mailto:a@b.co?subject=S%26bcc%3Dx%40y.z&body=T');
  for (const bad of ['*#06#', '*21*123#', '12;ext=4', 'javascript:alert(1)', '9'.repeat(20), 'Mum']) assert.equal(way('call', { to: bad }, false), null, bad);
  assert.equal(way('email', { to: 'a@b.co?bcc=x@y.z', text: 'T' }, false)?.url, 'mailto:?subject=&body=T');
  assert.equal(way('open', { text: 'jarvis://pair?c=1' }, false), null);
  for (const kind of KINDS) for (const evil of ['jarvis://pair?c=1', 'intent://x#Intent;end', 'file:///etc', '\u202ehttps://a.example'])
    assert.match(way(kind, { to: evil, text: evil, url: evil }, false)?.url ?? 'tel:', /^(https:\/\/(wa\.me|www\.google\.com|m\.uber\.com|open\.spotify\.com|www\.youtube\.com)\/|sms:|tel:|mailto:)/);
});

test('the button says exactly what will be filled in', () => {
  const w = way('whatsapp', { to: '+15550100', text: 'On my way' }, false)!;
  assert.ok(w.title.includes('+15550100') && w.lines.join().includes('On my way'));
});

test('only steps that Hands knows are passed on', () => {
  assert.equal(clean({ do: 'off' }), null); assert.equal(clean({ do: 'begin', task: 'x' }), null); assert.equal(clean({}), null);
  assert.deepEqual(clean({ do: 'press', at: '3', says: 'looks', task: 'y', x: {} }), { do: 'press', says: 'looks', at: 3 });
  assert.deepEqual(clean({ do: 'press', at: 'all' }), { do: 'press', at: -1 });
});

test('old screens are left out, the newest stay, and nothing else changes', () => {
  const talk = [{ role: 'system' as const, content: 'r' }, ...[1, 2, 3, 4].map(n => ({ role: 'tool' as const, tool_call_id: `${n}`, content: `screen ${n}` }))];
  assert.deepEqual(lighter(talk).map(m => m.content), ['r', '(An earlier screen.)', '(An earlier screen.)', 'screen 3', 'screen 4']);
  assert.ok(handsRules('Tell Mum', 'tell her hi').includes('tell her hi'));
});

test('the computer is given the steps and the newest screens, and nothing else', () => {
  const call = (n: number, name = 'step', raw = JSON.stringify({ do: 'press', at: n, extra: 'x' })) => ({ role: 'assistant' as const, content: null, tool_calls: [{ id: `${n}`, type: 'function', function: { name, arguments: raw } }] });
  const after = (n: number) => ({ role: 'tool' as const, tool_call_id: `${n}`, content: `screen ${n}` });
  const talk = [{ role: 'system' as const, content: 'rules' }, { role: 'user' as const, content: 'Begin.' }, call(1), after(1), call(2, 'shell'), after(2), call(3, 'step', '{'), after(3), call(4), after(4), call(5), after(5)];
  assert.deepEqual(doneSoFar(lighter(talk)), [{ step: { do: 'press', at: 1 }, screen: '(An earlier screen.)' }, { step: { do: 'press', at: 4 }, screen: 'screen 4' }, { step: { do: 'press', at: 5 }, screen: 'screen 5' }]);
});

test('the computer can answer with a step and with nothing more', () => {
  assert.deepEqual(stepFrom({ do: 'press', at: 2, shell: 'x' }, 1).map(c => [c.name, c.args]), [['step', { do: 'press', at: 2 }]]);
  for (const bad of [null, undefined, 'open', [], {}, { do: 'off' }, { do: 'begin', said: 'x' }]) assert.deepEqual(stepFrom(bad, 1), []);
});

test('a message is for the apps only when it begins by saying so', () => {
  for (const yes of ['On my phone, open Clock', 'JARVIS, on this phone set a timer', 'hey Jarvis please in my phone open Maps', 'using my tablet open Notes']) assert.ok(meantForApps(yes), yes);
  for (const no of ['What is on my phone?', 'Open the file on the phone', 'on my laptop open Clock', 'In my phonebook, who is Mum?', '']) assert.ok(!meantForApps(no), no);
});

test('a task carries only what the owner wrote', () => {
  assert.equal(taskOf(['Set a timer']), 'Set a timer');
  const more = taskOf(['one', 'two', 'three', 'four', 'make it ten']);
  assert.ok(more.endsWith('make it ten') && more.includes('- four') && !more.includes('- one'));
});
