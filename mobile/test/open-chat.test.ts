import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire, stripTypeScriptTypes } from 'node:module';
import test from 'node:test';

const need = createRequire(import.meta.url), at = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');

/** A hook as the app runs it, after the React compiler, with what it kept from one drawing to the next. Its store is the real one. */
function compiled(source: string) {
  const { code } = need('@babel/core').transformSync(stripTypeScriptTypes(source), { filename: 'hook.js', babelrc: false, configFile: false, plugins: [['babel-plugin-react-compiler', { panicThreshold: 'all_errors' }]] });
  const store = stripTypeScriptTypes(at('src/store.ts'), { mode: 'transform' }).replace(/^import .*$/gm, '').replace(/^export /gm, '');
  const kept: unknown[] = Array(20).fill(Symbol.for('react.memo_cache_sentinel')), refs = { current: null };
  assert.match(code, /compiler-runtime/, 'the compiler has to have worked on it, or this proves nothing');
  const body = `const useRef = () => refs, useSyncExternalStore = (watch, now) => now();\n${store}\nconst changes = new Store({ chats: 0 });\n${code.replace(/^import .*$/gm, '').replace(/^export /gm, '')}\nreturn { changes, useChat };`;
  return new Function('refs', '_c', 'chats', body).bind(null, refs, () => kept);
}

function after(source: string) {
  let row = { id: 'a', remote: '', title: 'New chat' };
  const { changes, useChat } = compiled(source)({ get: () => row });
  assert.equal(useChat('a').remote, '');
  row = { id: 'a', remote: 'c1', title: 'The picnic' }; changes.set({ chats: 1 });
  return useChat('a');
}

test('an open chat learns that the computer has it, so Stop is there while it answers', () => { assert.equal(after(at('src/ui/useChat.ts')).remote, 'c1'); });
test('an open chat shows its new name at once', () => { assert.equal(after(at('src/ui/useChat.ts')).title, 'The picnic'); });
test('this test sees the fault it is for: a chat read beside the store stays as it was', () => {
  assert.equal(after("export function useChat(id) { useStore(changes, c => c.chats); const chat = id ? chats.get(id) : null; return chat; }").remote, '');
});
test('the chat screen takes its chat from there', () => {
  const home = at('app/(main)/index.tsx');
  assert.match(home, /useChat\(id\)/); assert.doesNotMatch(home, /chats\.get\(/);
});
