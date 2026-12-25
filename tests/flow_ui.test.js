// How a reply is drawn while it is written (jcc/static/nova-flow.js): node tests/flow_ui.test.js
'use strict';
const assert = require('node:assert'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const code = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-flow.js'), 'utf8');

class Node {
  constructor(html) { this.html = html; this.classList = { set: new Set(), add(n) { this.set.add(n); } }; }
  get textContent() { return this.html; }
  isEqualNode(other) { return this.html === other.html; }
  remove() { this.parent.childNodes.splice(this.parent.childNodes.indexOf(this), 1); }
}
class Box {
  constructor() { this.childNodes = []; }
  get children() { return this.childNodes; }
  get lastChild() { return this.childNodes.at(-1); }
  get textContent() { return this.childNodes.map(n => n.html).join(''); }
  append(node) { node.parent = this; this.childNodes.push(node); }
}
function window_({ reduced = false, classes = [] } = {}) {
  let now = 0; const frames = [], heard = {};
  const world = {
    document: { hidden: false, body: { classList: { contains: n => classes.includes(n) } }, createElement: () => ({ content: new Box(), set innerHTML(html) { this.content.childNodes = html.split('|').filter(Boolean).map(h => new Node(h)); } }) },
    matchMedia: () => ({ matches: reduced }), performance: { now: () => now }, requestAnimationFrame: f => frames.push(f), cancelAnimationFrame: id => { frames[id - 1] = null; },
    addEventListener: (name, f) => { heard[name] = f; }, Math, Map, Array, Promise,
  };
  world.window = world; vm.runInNewContext(code, world);
  const run = ms => { for (const end = now + ms; now < end;) { now += 16; const due = frames.map((f, i) => [f, i]).filter(([f]) => f); due.forEach(([f, i]) => { frames[i] = null; f(now); }); } };
  return { flow: world.NovaFlow, run, heard };
}

{ // Only what changed is drawn again.
  const { flow } = window_(), reply = new Box();
  flow.paint(reply, 'one|two|thr'); const [one, two] = reply.childNodes;
  flow.paint(reply, 'one|two|three|four');
  assert.deepEqual(reply.childNodes.map(n => n.html), ['one', 'two', 'three', 'four']);
  assert.equal(reply.childNodes[0], one); assert.equal(reply.childNodes[1], two);
  flow.paint(reply, 'one|other'); assert.deepEqual(reply.childNodes.map(n => n.html), ['one', 'other']);
  flow.paint(reply, ''); assert.equal(reply.childNodes.length, 0);
}
{ // A step that was there already does not come in again.
  const { flow } = window_(), list = new Box();
  flow.steps(list, 'read'); flow.steps(list, 'read|moved');
  assert.deepEqual(list.children.map(n => n.classList.set.has('nv-still')), [true, false]);
}
{ // The view glides to the end, and a scroll by hand takes over at once.
  const { flow, run, heard } = window_(), box = { scrollHeight: 1400, clientHeight: 800, scrollTop: 300 };
  flow.glide(box); assert.equal(box.scrollTop, 300); run(64); assert(box.scrollTop > 300 && box.scrollTop < 600);
  run(1500); assert.equal(box.scrollTop, 600); assert(!flow.gliding);
  box.scrollHeight = 1600; flow.glide(box); run(32); heard.wheel(); const here = box.scrollTop; run(500); assert.equal(box.scrollTop, here);
}
for (const quiet of [{ reduced: true }, { classes: ['nv-lite'] }, { classes: ['quiet'] }]) { // With less motion it is simply there.
  const { flow } = window_(quiet), box = { scrollHeight: 1400, clientHeight: 800, scrollTop: 300 };
  flow.glide(box); assert.equal(box.scrollTop, 600);
  flow.sent({ animate() { assert.fail('moved'); }, getBoundingClientRect() {} }, box);
}
{ // An answer that arrives in lumps flows in evenly, in whole words, and its end is called once, when the last word stands.
  const { flow, run } = window_(), long = Array.from({ length: 200 }, (_, i) => 'word' + i).join(' '), node = new Box(), seen = []; let ends = 0;
  node.isConnected = true; node.classList = { toggle() {}, remove() {} };
  const say = (text, over) => flow.write('a', { node, text, over, html: (cut, whole) => { seen.push(cut); assert(whole || !cut || /\s/.test(text[cut.length] ?? ' '), 'cut inside a word'); return cut; }, done: () => ends++ });
  for (let i = 1; i <= 10; i++) { say(long.slice(0, Math.ceil(long.length * i / 10)), i === 10); assert.equal(ends, 0); run(400); }
  run(2500); assert.equal(ends, 1); assert.equal(node.textContent, long); assert(!flow.writing('a'));
  assert(Math.max(...seen.map((t, i) => t.length - (seen[i - 1]?.length ?? 0))) <= 16);
}
{ // A last word that may still grow waits; an answer written differently after all goes on from where the two part.
  const { flow, run } = window_(), node = new Box(); node.isConnected = true; node.classList = { toggle() {}, remove() {} };
  const say = (text, over = false) => flow.write('b', { node, text, over, html: cut => cut });
  say('Hello wor'); run(3000); assert.equal(node.textContent, 'Hello');
  say('Hello world and all'); run(3000); assert.equal(node.textContent, 'Hello world and');
  say('Hello there', true); run(3000); assert.equal(node.textContent, 'Hello there');
}
{ // With less motion all of it is there at once.
  const { flow } = window_({ reduced: true }), node = new Box(); node.isConnected = true; node.classList = { toggle() {}, remove() {} }; let ends = 0;
  flow.write('c', { node, text: 'All of it', over: true, html: cut => cut, done: () => ends++ }); assert.equal(node.textContent, 'All of it'); assert.equal(ends, 1);
}
{ // No marks flash up before their other half has come.
  const { flow } = window_();
  for (const [cut, shown] of [['You have **two', 'You have **two**'], ['You have **', 'You have '], ['Run `npm', 'Run `npm`'], ['See [the page](https://a.b/c', 'See the page'], ['See [the', 'See the'], ['See ![a cat](jarvis-im', 'See '], ['Note [[My day', 'Note My day'],
    ['Done **well** now', 'Done **well** now'], ['```js\nlet a = `x', '```js\nlet a = `x']]) assert.equal(flow.mend(cut), shown);
}
console.log('flow_ui: ok');
