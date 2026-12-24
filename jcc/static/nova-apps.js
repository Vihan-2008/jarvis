/* Another app of this computer as a panel in Talk: "open Spotify as a panel", "pull up Notepad", "give it back".

   The app keeps its own window, and the system shows that window over the body of the panel (jcc/appkeep.py). Nothing drawn
   by this page can lie over it. So this file says where the body is and, above all, whether anything of JARVIS's is in the
   way: a question, a menu, another panel, the edge of the room there is. While something is, or while the panel moves, the
   app goes under JARVIS's window and what is written here in its place can be seen. */
'use strict';
/* ---------- may the app be seen there? ---------- */
const NovaHeld = (() => {
  // Points over a rectangle, close enough that no button fits between them; the edges count as well.
  function spots(r, step = 24) {
    const line = (from, long) => { const n = Math.max(1, Math.ceil((long - 4) / step)); return Array.from({ length: n + 1 }, (_, i) => from + 2 + i * (long - 4) / n); };
    return line(r.left, r.width).flatMap(x => line(r.top, r.height).map(y => [x, y]));
  }
  const meet = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
  // Wholly inside the room it has, clear of what must stay in reach also where the panel lies over that (keep), and nothing
  // of JARVIS's on top anywhere. at(x, y) says what is on top at a point; mine says whether that is the panel's body.
  function free(r, room, keep, at, mine) {
    if (r.width < 40 || r.height < 40 || r.left < room.left - 1 || r.top < room.top - 1 || r.right > room.right + 1 || r.bottom > room.bottom + 1) return false;
    if (keep.some(k => k.width > 0 && k.height > 0 && meet(r, k))) return false;
    return spots(r).every(([x, y]) => mine(at(x, y)));
  }
  // In the screen's own pixels, inside the window.
  const frame = (r, scale) => [r.left, r.top, r.right, r.bottom].map(v => Math.round(v * scale)).map((v, i, all) => i < 2 ? v : v - all[i - 2]);
  return { spots, free, frame };
})();
if (typeof module === 'object') module.exports = NovaHeld;

(() => {
const N = globalThis.window?.Nova, up = N?.pullup; if (!up?.kinds) return;
const { el, icon, notify } = N, { node, button } = up, SETTLED = 90, REACH = '.nv-voice-keys,.composer,.nv-asks,dialog[open]';        // (this long in one place before the app is laid over it)
const held = new Map(); let count = 0, turning = 0;
const send = (it, what, more = {}) => up.ask('app', { do: what, id: it.id, ...more });

// What stands in the panel while the app is not over it.
function rest(it, text, ...more) { it.p.body.replaceChildren(node('p', 'nv-app-rest', text), ...more); }
function waiting(it) { up.wait(it.p, 'Opening ' + it.app); it.p.note.textContent = ''; }

function look(it, now = performance.now()) {
  const p = it.p, r = p.body.getBoundingClientRect(), room = p.el.closest('.narrow')?.getBoundingClientRect() || { left: 0, top: 0, right: innerWidth, bottom: innerHeight }, frame = NovaHeld.frame(r, devicePixelRatio), key = frame.join();
  if (key !== it.key || p.big !== it.big) { it.key = key; it.big = p.big; it.at = now; }        // (made bigger: it is about to move)
  const still = p.el.classList.contains('in') && !p.el.matches('.out,.held') && !document.hidden && getComputedStyle(p.el).opacity === '1';
  const show = still && now - it.at >= SETTLED && NovaHeld.free(r, room, [...document.querySelectorAll(REACH)].map(e => e.getBoundingClientRect()), (x, y) => document.elementFromPoint(x, y), top => !!top && (top === p.el || p.body.contains(top)));
  // While the panel moves or is covered, the app goes out of sight where it is; the new place is sent when the panel has come to rest.
  const go = show ? !it.show || key !== it.sent : it.show || still && now - it.at >= SETTLED && key !== it.sent; if (!go) return;
  if (show || !it.show || !it.frame) { it.frame = frame; it.sent = key; }
  it.show = show; it.next = { frame: it.frame, show, n: ++it.n }; pass(it);
}
// One at a time, and always the newest.
async function pass(it) {
  if (it.busy) return; it.busy = true;
  try { while (it.next && !it.over) { const next = it.next; it.next = null; await send(it, 'frame', next); } } catch { } finally { it.busy = false; }
}
const all = () => { for (const it of held.values()) look(it); };
function watch() { if (held.size && !turning) turning = setInterval(all, 60); else if (!held.size) { clearInterval(turning); turning = 0; } }

function end(it, how) {
  if (it.over) return; it.over = true; clearTimeout(it.late); held.delete(it.id); it.seen.disconnect(); watch();
  if (how) send(it, 'give', { how }).catch(() => {});
}
// Put away in any way there is (its button, by voice, leaving Talk): the panel's element says so.
function begin(p) {
  const it = p.app = { p, id: 'a' + Date.now().toString(36) + '-' + ++count, app: p.args.app, n: 0, key: '', at: 0, sent: '', show: false, how: 'behind', seen: new MutationObserver(() => { if (!p.live) end(it, it.how); else look(it); }) };
  it.seen.observe(p.el, { attributes: true, attributeFilter: ['class'] }); held.set(it.id, it);
  const back = it.back = el('button', { type: 'button', class: 'nv-app-back', data: { tip: 'It goes back to where it was, in its own window' } }); back.textContent = 'Give window back'; back.onclick = () => give(p);
  p.name.after(back); p.shutB.dataset.tip = 'Put away. The app stays open'; p.shutB.setAttribute('aria-label', 'Put away ' + it.app + '. It stays open');
  watch(); return it;
}
function give(p) { if (p.app) p.app.how = 'front'; p.shutB.click(); }

up.kinds.app = {
  skin: 'app', beside: true, key: a => String(a.app || '').toLowerCase(), title: a => a.app || 'App', words: 'app window program', free: give,
  async fill(p, mine) {
    if (p.app && !p.app.over) return look(p.app);                 // (asked for again: it comes to the front, with its app)
    const it = begin(p); waiting(it);
    try { const got = await send(it, 'want', { app: it.app }); if (mine() && got.app !== it.app) { it.app = got.app; up.rename(p, got.app); } }
    catch (error) { end(it); it.back.remove(); throw error; }
    look(it);
  },
};

async function open(app) { if (!up.talking()) { if (document.body.classList.contains('nv-mini')) return; await N.setVoice?.(true); } up.open('app', { app }); }
const small = it => { if (!it.over) send(it, 'give', { how: 'front', why: 'size' }).catch(() => {}); };        // (no panel here is large enough for it)
const larger = it => { if (!it.p.big) it.p.bigB.click(); };
N.apps = {
  hear(event) {
    if (event.do === 'open') return void open(event.app);
    // It could not be held after all: the chat was put right. (Leaving Talk reads the chat again by itself.)
    if (event.do === 'chat') { eventsCache.delete(event.receipt); if (event.chat === current && !up.talking()) openChat(current).catch(() => {}); return; }
    const it = held.get(event.id); if (!it) return;
    if (event.do === 'held') { it.grown = true; clearTimeout(it.late); it.p.note.textContent = ''; rest(it, it.app + ' is open behind this. It shows here once nothing covers this panel.'); }
    else if (event.do === 'big') {
      // The first time the panel grows for it. Made smaller later, it says why the app is not there.
      if (!it.p.big && !it.grown) { it.grown = true; larger(it); it.late = setTimeout(small, 2000, it); }
      else if (it.p.big || !it.p.el.offsetWidth) small(it);
      else rest(it, it.app + ' needs more room than this.', button('Make it bigger', () => larger(it), 'nv-pull-main'));
    }
    else if (event.do === 'max') larger(it);
    else if (event.do === 'asks') { up.open('app', it.p.args); notify(it.app + ' is asking you something.'); }
    else if (event.do === 'gone') { const p = it.p; end(it); if (p.live) p.shutB.click(); if (event.text) { notify(event.text); N.sayNext?.(event.text); } }
  },
  held: () => [...held.values()].map(it => ({ id: it.id, app: it.app, show: it.show, frame: it.sent })),
};
// At once when something opens over them; the clock above sees the rest.
new MutationObserver(all).observe(document.body, { childList: true, attributes: true, attributeFilter: ['class'] });
for (const what of ['scroll', 'resize']) addEventListener(what, all, { capture: true, passive: true });
document.addEventListener('visibilitychange', all);
up.ask('app', { do: 'fresh' }).catch(() => {});
setTimeout(() => up.ask('app', { do: 'wanted' }).then(got => { if (got?.wanted) open(got.wanted); }).catch(() => {}), 1200);      // (this window was opened to show it)
})();
