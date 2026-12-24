/* Settings shows each section at once from what it last held, and reads it again behind that (sectionReads, nova-voice.js). */
const test = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-voice.js'), 'utf8').replace(/\r\n/g, '\n');
const body = source.slice(source.indexOf('function sectionReads('), source.indexOf('\nconst READS ='));
const sectionReads = new Function(body + '; return sectionReads;')();
const later = () => { let done, fail; const promise = new Promise((yes, no) => { done = yes; fail = no; }); return { promise, done, fail }; };
const calm = () => new Promise(resolve => setImmediate(resolve));

function page() {
  const waiting = [], drawn = [], failed = [], at = { here: true, used: false };
  const reads = sectionReads({ a: () => { const w = later(); waiting.push(w); return w.promise; } });
  const open = coming => reads.read('a', { coming, here: () => at.here, used: () => at.used, draw: d => drawn.push(d.n), fail: e => failed.push(e.message) });
  return { reads, waiting, drawn, failed, at, open };
}

test('the first time it waits for the answer; opened again, the last one is there at once', async () => {
  const p = page();
  p.open(true); await calm(); assert.deepStrictEqual(p.drawn, []);
  p.waiting[0].done({ n: 1 }); await calm(); assert.deepStrictEqual(p.drawn, [1]);
  p.open(true); assert.deepStrictEqual(p.drawn, [1, 1], 'without waiting for anything'); await calm();
  p.waiting[1].done({ n: 1 }); await calm(); assert.deepStrictEqual(p.drawn, [1, 1], 'nothing changed: not drawn again');
  p.open(true); await calm(); p.waiting[2].done({ n: 2 }); await calm(); assert.deepStrictEqual(p.drawn, [1, 1, 1, 2]);
});

test('what somebody has begun to use is not drawn over, and another section never is', async () => {
  const p = page(); p.reads.last.set('a', { n: 1 });
  p.open(true); await calm(); p.at.used = true; p.waiting[0].done({ n: 2 }); await calm(); assert.deepStrictEqual(p.drawn, [1]);
  assert.strictEqual(p.reads.last.get('a').n, 2, 'kept for the next time');
  p.at.used = false; p.open(true); await calm(); p.at.here = false; p.waiting[1].done({ n: 3 }); await calm(); assert.deepStrictEqual(p.drawn, [1, 2]);
});

test('after a press only a fresh answer is drawn, and an older one that comes late is not', async () => {
  const p = page(); p.reads.last.set('a', { n: 1 });
  p.open(true); await calm(); p.at.used = true;
  p.open(false); await calm(); assert.deepStrictEqual(p.drawn, [1], 'the old state is not shown as the result of the press');
  p.waiting[1].done({ n: 5 }); await calm(); p.waiting[0].done({ n: 1 }); await calm();
  assert.deepStrictEqual(p.drawn, [1, 5]); assert.strictEqual(p.reads.last.get('a').n, 5);
});

test('a failure is said only when there is nothing to show, and warming asks once', async () => {
  const p = page();
  p.open(true); await calm(); p.waiting[0].fail(Error('away')); await calm(); assert.deepStrictEqual(p.failed, ['away']);
  const warm = p.reads.warm(['a']); await calm(); p.open(true); await calm(); assert.strictEqual(p.waiting.length, 2, 'the one on its way is shared');
  p.waiting[1].done({ n: 7 }); await warm; await calm(); assert.deepStrictEqual(p.drawn, [7]);
  await p.reads.warm(['a']); assert.strictEqual(p.waiting.length, 2);
  p.open(true); await calm(); p.waiting[2].fail(Error('away')); await calm(); assert.deepStrictEqual([p.drawn, p.failed], [[7, 7], ['away']]);
});

test('a section never shows a guess: until the settings are known, it says that JARVIS is starting', () => {
  assert.match(source, /if \(!optionsKnown && NEEDS_OPTIONS\.has\(name\)\)/);
  assert.match(source, /options = data\.settings; knowOptions\(\);/);
  const open = source.slice(source.indexOf("async function openSettings("), source.indexOf("async function openSettings(") + 200);
  assert.doesNotMatch(open, /await/, 'the page is drawn before anything is asked');
});
