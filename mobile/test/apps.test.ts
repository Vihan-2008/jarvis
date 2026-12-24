import assert from 'node:assert/strict';
import { test } from 'node:test';
import { KINDS, way } from '../src/core/links.ts';
import { clean, handsRules, lighter } from '../src/core/steps.ts';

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
