/* The cover: what the app window shows from its first moment, over the real page, until that page is ready (main.js
   `cover` and `lift`). It looks like the page did, and the message box in it works: what is typed goes to the page. */
'use strict';
const shell = window.jarvisCover, root = document.documentElement, say = document.getElementById('cover-say');
const { look, light, typed, problem } = shell.start();
if (light) root.dataset.theme = 'light';
let box = null, send = false, pressed = '', composing = false, taken = null, waits = [], settled = false;

function dress() {
  if (!look?.html) return;
  const sheets = (look.sheets || []).filter(name => /^\/[\w-]+\.css$/.test(name));
  for (const name of sheets) document.head.insertBefore(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: '../static' + name }), document.head.querySelector('style'));
  const files = text => text.replace(/(["'(]|&quot;)(?:http:\/\/127\.0\.0\.1:\d+)?\/(holo\/[\w-]+?)(?:-day)?\.webp/g, (_, before, name) => before + '../static/' + name + (light ? '-day' : '') + '.webp').replace(/(["'])\/logo\.png/g, '$1../static/logo.png');
  root.className = look.root + ' nv-settling'; root.style.cssText = look.style;
  const page = new DOMParser().parseFromString(files(look.html), 'text/html');
  document.body.className = look.body;
  document.body.prepend(...page.body.children);
  box = document.getElementById('message');
}
dress();

function place() {
  const form = document.getElementById('composer'); if (!form) return;
  const r = form.getBoundingClientRect(), below = innerHeight - r.bottom;
  if (say.classList.contains('bad') || below < say.offsetHeight + 16) { say.style.top = 'auto'; say.style.bottom = innerHeight - r.top + 14 + 'px'; }
  else { say.style.bottom = 'auto'; say.style.top = r.bottom + 12 + 'px'; }
}
function tell(text) { if (say.classList.contains('bad') && !text.why) return; say.textContent = text; place(); }
const quiet = () => send ? 'This is sent as soon as JARVIS is ready.' : settled ? (box ? 'JARVIS is getting ready. You can already type.' : 'JARVIS is getting ready.') : '';

if (box) {
  const form = document.getElementById('composer'), grow = () => {
    box.style.height = ''; if (box.value) { box.style.height = 'auto'; box.style.height = Math.min(box.scrollHeight, innerHeight * 0.38) + 'px'; }
    form.classList.toggle('nv-nodraft', !box.value.trim()); place();
  };
  box.value = typed || ''; grow();
  const changed = () => { if (taken === null && send) { send = false; tell(quiet()); } grow(); shell.typed(box.value); };
  box.addEventListener('input', changed);
  box.addEventListener('compositionstart', () => { composing = true; });
  box.addEventListener('compositionend', () => { composing = false; setTimeout(() => { for (const go of waits.splice(0)) go(); }, 0); });
  const submit = () => { if (box.value.trim()) { send = true; tell(quiet()); } };
  box.addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); submit(); } });
  form.addEventListener('submit', event => { event.preventDefault(); submit(); });
  box.focus(); box.setSelectionRange(box.value.length, box.value.length);
}
/* A button pressed already is pressed again in the real page. */
document.addEventListener('click', event => {
  const b = event.target.closest?.('button'); if (!b || say.contains(b) || b.type === 'submit') return;
  event.preventDefault();
  pressed = b.id ? '#' + CSS.escape(b.id) : b.dataset.mode ? '[data-mode="' + CSS.escape(b.dataset.mode) + '"]' : '';
});
addEventListener('resize', place);

function wrong(why) {
  if (!why) { say.className = ''; tell(quiet()); return; }
  say.className = 'bad'; say.replaceChildren();
  const name = document.createElement('b'), text = document.createElement('div'), again = document.createElement('button');
  name.textContent = 'JARVIS did not start'; text.textContent = why; again.textContent = 'Try again'; again.type = 'button';
  again.onclick = () => shell.retry();
  say.append(name, text, again); place();
}
window.cover = {
  wrong,
  /* What was typed, once no word is half put together (Japanese, Chinese). `last`: the page has the keyboard now. */
  take: async last => {
    if (composing) await new Promise(go => waits.push(go));
    const now = { text: box ? box.value : '', at: box ? box.selectionStart : 0, send, pressed };
    if (last) { root.classList.add('cover-gone'); taken = now.text; }
    return now;
  },
  late: () => taken !== null && box && box.value.startsWith(taken) ? box.value.slice(taken.length) : '',
};
if (problem) wrong(problem);
setTimeout(() => { settled = true; tell(quiet()); }, box ? 4000 : 700);
