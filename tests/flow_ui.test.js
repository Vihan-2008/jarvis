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
console.log('flow_ui: ok');
