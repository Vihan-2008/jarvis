// Changes to a chat show before the server answers, and are undone if it refuses.
const { test } = require('node:test'), assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path');
const nova = fs.readFileSync(path.join(__dirname, '../jcc/static/nova.js'), 'utf8').replace(/\r\n/g, '\n');

function chatList(answer) {
  const c = { state: { chats: [{ id: 'a', title: 'Old' }, { id: 'b', title: 'Other' }] }, polling: false, seen: [], toasts: [], starred: new Set(), listSig: '', setTimeout, answer,
    toast: t => c.toasts.push(t), renderLists: () => c.seen.push(c.state.chats.map(x => (c.starred.has(x.id) ? '*' : '') + x.title).join()) };
  vm.createContext(c);
  vm.runInContext(nova.slice(nova.indexOf('const changing = new Map()'), nova.indexOf('async function renameChat')) +
    nova.slice(nova.indexOf('async function setStar'), nova.indexOf('// "Delete project"')) +
    '\nasync function refresh() { state = { chats: asChanged(await answer()) }; renderLists(); }\nObject.assign(this, { changeChat, asChanged, setStar });', c);
  return c;
}

test('a change shows before the server answers, also while an older list arrives', async () => {
  let saved = [{ id: 'a', title: 'Old' }, { id: 'b', title: 'Other' }], allow;
  const c = chatList(async () => saved);
  const done = c.changeChat('a', x => ({ ...x, title: 'New' }), () => new Promise(ok => { allow = ok; }));
  assert.deepEqual(c.seen, ['New,Other']);
  assert.equal(c.asChanged(saved)[0].title, 'New');
  saved = [{ id: 'a', title: 'New' }, saved[1]]; allow();
  assert.equal(await done, true);
  assert.equal(c.seen.at(-1), 'New,Other'); assert.deepEqual(c.toasts, []);
  assert.equal(c.asChanged([{ id: 'a', title: 'Later' }])[0].title, 'Later');
});

test('a refused change is undone and says so', async () => {
  const c = chatList(async () => [{ id: 'a', title: 'Old' }, { id: 'b', title: 'Other' }]);
  assert.equal(await c.changeChat('a', () => null, async () => { throw new Error('Not now.'); }), false);
  assert.deepEqual(c.seen, ['Other', 'Old,Other', 'Old,Other']);
  assert.deepEqual(c.toasts, ['Not now.']);
});

test('a star shows at once and goes out again if it could not be saved', async () => {
  const c = chatList(async () => []);
  c.api = async () => ({ chats: [] });
  const saving = c.setStar('a', true);
  assert.deepEqual(c.seen, ['*Old,Other']);
  await saving; assert.equal(c.starred.has('a'), true);
  c.api = async () => { throw new Error('Not now.'); };
  await assert.rejects(c.setStar('b', true), /Not now/);
  assert.equal(c.starred.has('b'), false); assert.equal(c.seen.at(-1), '*Old,Other');
});
