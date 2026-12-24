/* Settings, AI models & accounts: every row works, and looking for models on this computer comes to an end (nova-voice.js). */
const test = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../jcc/static/nova-voice.js'), 'utf8').replace(/\r\n/g, '\n');
const cut = (from, to) => { const a = source.indexOf(from), b = source.indexOf(to, a); assert(a > 0 && b > a, from); return source.slice(a, b); };
const modelsTab = cut('  async function modelsTab(', '\n  // After connecting or disconnecting one'), drawModels = cut('  function drawModels(', '\n  /* Mods: the owner');

const node = () => ({ dataset: {}, classList: { remove() {} }, querySelectorAll: () => [], remove() {}, focus() {} });
// The page as far as these two need it: the free AI's own row (no id, no Save) and one row for each service.
function page(services) {
  const own = { ...node(), querySelector: () => null }, asked = [];
  const rows = services.map(s => { const parts = { '.nv-keyrow': node(), '[data-save]': node(), '[data-connect]': node() }; return { ...node(), dataset: { id: s.id }, parts, querySelector: q => parts[q] || null }; });
  const pane = { isConnected: true, innerHTML: '', querySelector: () => null,
    querySelectorAll: q => q === '.nv-ai' ? [own, ...rows] : q === '.nv-ai[data-id]' ? rows : [] };
  const nothing = () => {}, text = () => '';
  const open = new Function('pane', 'services', 'loadServices', 'showing', 'options', 'N', 'servicesProblem', 'document', 'esc', 'row', 'pick', 'check', 'brainChoices', 'bind', 'setAssistant', 'drawAccounts', 'drawOwn', 'show', 'api', 'notify', 'toast', 'refreshModels', 'saved', 'drawTakeover',
    modelsTab + '\n' + drawModels + '\nreturn modelsTab;')(pane, services, async look => { asked.push(look); }, 'models', {}, { ownAI: { can: true } }, '', {}, String, text, text, text, text, nothing, nothing, nothing, nothing, nothing, nothing, nothing, nothing, nothing, nothing, nothing);
  return { pane, rows, asked, open };
}

test('a computer with nothing installed: the page is drawn, and the looking ends', async () => {
  const p = page([{ id: 'groq', name: 'Groq', about: '' }, { id: 'ollama', name: 'Ollama', about: '', local: true }]);
  const opening = p.open(); assert.match(p.pane.innerHTML, /Looking for models running on this PC/, 'it says that it is looking');
  await opening; assert.deepStrictEqual(p.asked, [true]);
  assert.doesNotMatch(p.pane.innerHTML, /Looking for models/, 'and stops saying it once it has looked');
  for (const row of p.rows) { assert.equal(typeof row.parts['[data-save]'].onclick, 'function', row.dataset.id); assert.equal(typeof row.parts['[data-connect]'].onclick, 'function', row.dataset.id); }
});
