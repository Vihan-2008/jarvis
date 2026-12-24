/* The capsule: the small window that shows JARVIS at work while its own window is out of sight (jcc/glance.py says when).

   One window, four things it can say, the most urgent first: a question to answer, a spoken conversation (its words are
   nova-voice.js's captions), how the last request ended, or what is being done now. It is as tall as what it says. */
'use strict';
(() => {
const N = window.Nova, parts = N?.miniParts; if (!parts) return;
const { bar, openB, endB, captions, api, icon, el, body, heldHere } = parts;
const work = new Map();                       // the requests being worked on: id -> { id, chat, step, at }
let held = null;                               // the card that is up (nova-cards.js): an answer, or an email draft
let asked = null, ended = null, clock = 0, shown = '', halting = '', wrong = '', wrongTimer = 0;

const glass = el('div', { class: 'nv-cap-glass', 'aria-hidden': 'true' });
const say = el('div', { class: 'nv-cap-say', role: 'status' }, '<p class="what"><span></span></p><p class="more"></p>');
const card = el('div', { class: 'nv-cap-ask', role: 'alertdialog', 'aria-label': 'JARVIS needs your answer' });
body.prepend(glass); body.append(say, card);
const what = say.querySelector('.what'), more = say.querySelector('.more');
const button = (name, label, tip, press) => { const b = el('button', { class: 'nv-icon', type: 'button', 'aria-label': label, title: tip }, icon(name)); b.onclick = press; return b; };
const stopB = button('stop', 'Stop', 'Stop this', () => {
  const now = latest(); if (!now) return;
  stopB.disabled = true; put(what, 'Stopping…');
  halting = now.id; draw();
  api('/api/voice', { action: 'stop', chat: now.chat }).catch(() => { stopB.disabled = false; shown = halting = ''; trouble('JARVIS did not get that. Try again.'); });
});
const awayB = button('x', 'Hide', 'Hide. JARVIS carries on.', () => api('/api/window', { mini: 'dismiss' }).catch(() => {}));
endB.title = 'End this conversation'; openB.title = 'Open JARVIS';
bar.append(stopB, awayB);

const latest = () => [...work.values()].sort((a, b) => b.touched - a.touched)[0];
const time = seconds => seconds < 60 ? Math.round(seconds) + ' seconds' : Math.floor(seconds / 60) + ' min ' + String(Math.round(seconds % 60)).padStart(2, '0') + ' s';
const running = seconds => Math.floor(seconds / 60) + ':' + String(Math.floor(seconds % 60)).padStart(2, '0');
/* A press that did not reach JARVIS says so, where the smaller words are. */
function trouble(text) {
  wrong = text; clearTimeout(wrongTimer); wrongTimer = setTimeout(() => { wrong = ''; draw(); longer(); }, 6000);
  draw(); longer();
}
/* New words rise into place; the same words stay still. */
function put(line, text) {
  if (line.dataset.text === text) return;
  line.dataset.text = text;
  const fresh = document.createElement('span'); fresh.textContent = text; line.replaceChildren(fresh);
}
function view() {
  if (asked) return 'ask';
  if (held) return 'card';
  if (heldHere()) return 'voice';
  if (work.size) return 'work';
  return ended ? 'end' : 'voice';
}
function draw() {
  const now = view();
  if (body.dataset.cap !== now) body.dataset.cap = now;
  body.classList.toggle('nv-cap-bad', now === 'end' && ended.status === 'failed');
  if (now === 'work') {
    const it = latest(), key = it.id + it.step;
    if (key !== shown) { shown = key; stopB.disabled = false; put(what, it.step || 'Thinking…'); }
    const seconds = (Date.now() - it.at) / 1000;
    more.textContent = wrong ? wrong : halting === it.id ? 'It ends after the step it is on.' : (work.size > 1 ? work.size + ' chats at work' : 'Working') + (seconds >= 5 ? ' · ' + running(seconds) : '');
  } else if (now === 'end') {
    shown = '';
    put(what, ended.status === 'failed' ? 'That did not work' : 'Done');
    more.textContent = ended.status === 'failed' ? 'Click to see why.' : (ended.seconds >= 1 ? 'Took ' + time(ended.seconds) + '. ' : '') + 'Click to see it.';
  }
  if (held) held.doing(work.size ? (latest().step || 'Thinking') + '…' : { listening: 'Listening…', speaking: 'Speaking…' }[captions.dataset.phase] || '');
  clearInterval(clock); clock = now === 'work' ? setInterval(draw, 1000) : 0;
  fit();
}
/* As tall as what it says, with the hologram's head at its own size in the round place on the left. */
const stage = document.getElementById('nv-stage');
function fit() {
  if (stage?.offsetWidth) stage.style.setProperty('--cap-s', ((body.dataset.cap === 'card' ? 26 : 50) / stage.offsetWidth).toFixed(4));
  const now = body.dataset.cap, part = now === 'ask' ? card : now === 'card' ? held.box : now === 'voice' ? captions : say;
  window.jarvisShell?.high?.(part.offsetHeight + 48);
}
/* Nobody says yes to what they cannot see: words that go on below the edge are pointed out, until they were scrolled to. */
function longer() {
  const hidden = [...card.querySelectorAll('.words,.q,.detail')].some(node => node.scrollHeight - node.scrollTop - node.clientHeight > 6);
  card.classList.toggle('more', hidden || !!wrong);
  const below = card.querySelector('.below'), yes = card.querySelector('.primary'); if (!below) return;
  below.textContent = wrong || 'Scroll to read all of it';
  // Where the window cannot grow, what is asked for may not show at all: yes waits until it was scrolled through.
  if (!hidden || document.documentElement.dataset.shell) card.dataset.read = '1';
  yes.disabled = !card.dataset.read;
}
card.addEventListener('scroll', longer, true); addEventListener('resize', longer);
new ResizeObserver(fit).observe(say); new ResizeObserver(fit).observe(captions); if (stage) new ResizeObserver(fit).observe(stage); new ResizeObserver(fit).observe(card);
new MutationObserver(draw).observe(captions, { attributes: true, attributeFilter: ['data-phase'] });

const seen = new ResizeObserver(fit);
const chatNow = () => asked?.chat || latest()?.chat || ended?.chat || '';
function open() {
  const chat = chatNow();
  if (chat) { try { localStorage.setItem('jcc-chat', chat); } catch {} }      // (an app window that has to be opened first starts at it)
  return api('/api/window', { show: 'main', chat }).catch(() => {});
}
/* A press on it opens JARVIS where this is happening. (Taken hold of and moved, it is only moved: nova-voice.js.) */
let from = null;
addEventListener('pointerdown', e => { from = e.button === 0 && !e.target.closest('button,.nv-cap-ask,.nv-cap-card') ? [e.clientX, e.clientY] : null; });
addEventListener('pointerup', e => { if (from && Math.hypot(e.clientX - from[0], e.clientY - from[1]) <= 4) open(); from = null; });
/* Gone again: an ending has been seen. */
addEventListener('nv-cap-out', () => setTimeout(() => { if (!document.documentElement.classList.contains('nv-cap-in')) { ended = null; draw(); } }, 260));

N.capsule = {
  open, trouble,
  begin(rows) { for (const r of rows || []) if (!r.compact) work.set(r.id, { id: r.id, chat: r.chat, step: r.step || '', at: Date.now() - (r.seconds || 0) * 1000, touched: Date.now() }); draw(); },
  hear(event) {
    const it = work.get(event.id);
    if (event.k === 'start') { if (event.compact || event.model === 'compact') return; ended = null; work.set(event.id, { id: event.id, chat: event.chat, step: '', at: Date.now(), touched: Date.now() }); }
    else if (event.k === 'step' && it) { it.step = event.t; it.touched = Date.now(); }
    else if (event.k === 'done') {
      work.delete(event.id); if (!it) return;
      if (['done', 'failed'].includes(event.status) && !work.size) ended = { chat: event.chat, status: event.status, seconds: event.seconds || 0 };
    } else return;
    draw();
  },
  /* A question: the same words and answers as its card in the chat. A press that lands as the card appears does not count. */
  ask(event, own, answer) {
    asked = { id: event.id, chat: event.chat };
    const at = Date.now(), line = (tag, name, text) => { const node = document.createElement(tag); node.className = name; node.textContent = text; return node; };
    const no = line('button', 'plain', own ? own.no : 'No'), yes = line('button', 'primary', own ? own.yes : 'Yes, do it'), keys = line('div', 'keys', '');
    no.onclick = () => { if (Date.now() - at > 500) answer(false); }; yes.onclick = () => { if (Date.now() - at > 500) answer(true); };
    keys.append(line('span', 'below', 'Scroll to read all of it'), no, yes);
    const words = line('div', 'words', ''); words.append(line('p', 'q', event.question));
    if (event.detail) words.append(line('pre', 'detail', event.detail));
    if (own?.why || event.kind === 'careful') words.append(line('p', 'why', own?.why || 'This chat has read something from outside, which can hide instructions. So JARVIS asks first.'));
    card.replaceChildren(words, keys); delete card.dataset.read; wrong = '';
    draw(); longer();
  },
  card(next) {
    if (held) { seen.disconnect(); held.box.remove(); }
    held = next; if (held) { body.append(held.box); seen.observe(held.box); }
    draw();
  },
  unask(id) { if (asked?.id === id) { asked = null; shown = ''; draw(); } },
};
window.NovaCore?.set({ badge: true });
draw();
})();
