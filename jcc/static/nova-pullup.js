/* What JARVIS pulls up while you talk: a coding job, the weather, your day, something it made, a picture, a 3D shape.

   In Talk nothing takes the place of the conversation. The figure steps aside to the bottom right corner, a panel grows
   out of it, and listening, speaking and the captions carry on underneath. Put away, a panel goes back into the figure,
   and with the last one gone the figure returns to the middle. The window alone knows which panels are open: the app says
   what to pull up (events "panel" and "ready", and the spoken commands "pull:..."), and what is in it is read from here.
   Whatever a panel shows came from a model, a website or an account: it goes in as text, or into the sealed frame. */
'use strict';
(() => {
const N = window.Nova; if (!N || new URLSearchParams(location.search).has('mini')) return;      // (the small window has no room for panels)
const { el, icon, notify } = N, body = document.body, MOST = 4;
const esc = text => String(text ?? '').replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
const talking = () => body.classList.contains('nv-voice') && !body.classList.contains('nv-mini');
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches || body.classList.contains('quiet');
const calm = () => still() || body.classList.contains('nv-lite') || body.classList.contains('orb-still');
const ask = (what, more = {}) => api('/api/pull', { what, ...more });
const node = (tag, name, text) => { const made = el(tag, name ? { class: name } : {}); if (text !== undefined) made.textContent = text; return made; };
const button = (label, press, name = 'nv-pull-do') => { const b = el('button', { type: 'button', class: name }); b.textContent = label; b.onclick = () => press(b); return b; };

// The camera (nova-camera.js) lies under everything else, so the other panels can open on top of it.
const layer = el('div', { id: 'nv-pullups' }), below = el('div', { id: 'nv-under' }); body.append(layer, below);
for (const what of ['wheel', 'pointerdown', 'touchstart', 'focusin']) layer.addEventListener(what, () => { fresh = null; }, { capture: true, passive: true });
const over = () => panels.filter(p => !p.def.under), wide = p => p.def.under && (p.big || narrow);
const stage = document.getElementById('nv-stage'), main = document.querySelector('main.center'), wrap = document.querySelector('.composer-wrap'), root = document.documentElement;
let panels = [], gone = [], top = 1, home = [0, 0], area = [0, 0], narrow = false, fresh = null;

/* ---------- where things go ---------- */
// x, y, width and height as shares of the room there is, then the tilt in degrees; one row for each number of panels.
const SLOTS = { 1: [[.13, .05, .64, .9, 4]], 2: [[.03, .16, .46, .78, 5], [.52, .04, .45, .74, -5]], 3: [[.03, .02, .455, .47, 5], [.515, .02, .455, .47, -5], [.03, .52, .455, .47, 5]],
  4: [[.03, .02, .455, .47, 5], [.515, .02, .455, .47, -5], [.03, .52, .455, .47, 5], [.515, .52, .455, .47, -5]] };
// Side by side, for a window too short for two rows of anything worth reading.
const row = count => Array.from({ length: count }, (_, i) => [.012 + i * .988 / count, .02, .976 / count - .012, .96, i % 2 ? -3 : 3]);
const BESIDE = 364;          // (nova-pullup.css has it too)
const px = value => Math.round(value) + 'px';
function place() {
  const count = panels.length, cam = panels.find(p => p.def.under); body.classList.toggle('nv-cam-up', !!cam); if (!cam) body.classList.remove('nv-cam-big');
  if (body.classList.contains('nv-pulled') !== !!count) body.classList.toggle('nv-pulled', !!count);
  if (!count || !main || !wrap) return body.classList.remove('nv-app-wide', 'nv-pull-tight');
  const m = main.getBoundingClientRect(), bar = parseFloat(getComputedStyle(root).getPropertyValue('--top-h')) || 52, typed = wrap.getBoundingClientRect();
  // (Made smaller at once, the window still has the old room above the message box, which pushes it out at the bottom: reckon from where it comes to rest.)
  const floor = Math.min(typed.top, m.bottom - typed.height) - 20;
  // Another app made big (nova-apps.js) gets the height of the window: the words, the buttons and the message box stand in a column beside it.
  const beside = m.width >= 1000 && panels.some(p => p.def.beside && p.big) ? BESIDE : 0; body.classList.toggle('nv-app-wide', !!beside);
  narrow = m.width < 720; body.classList.toggle('nv-cam-big', !!cam && wide(cam));
  // (In the smallest window the words give way, the buttons under them never do.)
  // The words keep the height they need, just above the buttons (nova-pullup.css has the same two heights); the panels have the rest.
  // Over the large camera they are one strip (nova-camera.css), and the figure is smaller: the picture is what counts.
  // A question of JARVIS's takes a good part of the height: the words then have no more than they need, and where even that is too much only what was said is left.
  const strip = !!cam && wide(cam), at = m.top + bar + 4, card = wrap.querySelector('.nv-asks')?.getBoundingClientRect(), asked = !!card?.height && !narrow && !strip;
  const usual = strip ? (narrow ? 112 : 66) : beside ? (asked ? 160 : 236) : innerHeight < 660 ? 118 : innerHeight < 820 ? 152 : 188, tight = asked && !beside && floor - usual - 8 - at < 150, words = tight ? 98 : usual;
  body.classList.toggle('nv-pull-tight', tight); let y = at, h = beside ? m.bottom - 12 - y : Math.max(Math.min(150, floor - 56 - y), floor - words - 8 - y); const x = m.left + 12, w = m.width - 24 - beside;
  root.style.setProperty('--pull-words', px(floor - words - m.top - bar));
  Object.assign(below.style, { left: px(x), top: px(y), width: px(w), height: px(h) });
  if (cam && wide(cam)) { y += 50; h = Math.max(150, h - 50); }          // (the camera's own buttons stay in reach under other panels)
  Object.assign(layer.style, { left: px(x), top: px(y), width: px(w), height: px(h) }); area = [w, h];
  layer.classList.toggle('narrow', narrow);
  // The figure: about 250 pixels in the bottom right corner where there is room beside the message box, else beside the words.
  const box = wrap.querySelector('.composer')?.getBoundingClientRect(), free = box?.width ? m.right - Math.max(box.right, asked ? card.right : 0) - 20 : 0, corner = !narrow && !beside && free >= 170;
  const size = narrow ? (words < 188 ? 52 : 76) : corner ? Math.min(strip ? 150 : 250, free, innerHeight * .34) : beside ? Math.max(60, Math.min(170, floor - words - at - 12)) : Math.min(words, 170), fx = beside ? m.right - beside / 2 : m.right - size / 2 - (narrow ? 8 : 12), fy = beside ? at + size / 2 + Math.max(0, Math.min(20, floor - words - at - size)) : corner ? innerHeight - size / 2 - 12 : narrow ? floor - words + (strip ? -28 : words < 188 ? 16 : 26) : floor - size / 2;
  for (const [name, value] of [['--pull-x', px(fx)], ['--pull-y', px(fy)], ['--pull-s', (size / (stage?.offsetWidth || 420)).toFixed(4)], ['--pull-side', px(corner || narrow || beside ? 0 : size + 20)], ['--pull-word', px(narrow && !strip ? size * .8 : 0)]]) root.style.setProperty(name, value);
  home = [fx - x, fy - y]; const shown = panels.filter(p => !wide(p)), some = shown.length, flat = some > 2 && w / some >= 230 && h < (some === 3 && w / some >= 380 ? 620 : 460), slots = flat ? row(some) : SLOTS[some]; layer.classList.toggle('one-big', !narrow && over().some(p => p.big));
  if (cam && wide(cam)) Object.assign(cam.el.style, { left: 0, top: 0, width: px(w), height: px(innerHeight - at - 12) });
  shown.forEach((p, i) => {
    const [a, b, c, d, tilt] = slots[i], s = p.el.style;
    s.setProperty('--ry', (p.big ? 0 : tilt) + 'deg');
    if (narrow) for (const side of ['left', 'top', 'width', 'height']) s[side] = '';
    else if (p.big && beside && p.def.beside) Object.assign(s, { left: 0, top: 0, width: px(w), height: px(h) });
    else if (p.big) Object.assign(s, { left: px(w * .04), top: px(h * .01), width: px(w * .92), height: px(h * .98) });
    else {
      // No taller than what is in it: a short list in a tall empty box reads as something missing.
      const tall = Math.min(h * d, p.def.fits ? Math.max(200, p.tall || 0) : h * d), high = some > 2 && !flat ? h * b : h * b + (h * d - tall) / 2;
      Object.assign(s, { width: px(w * c), height: px(tall), left: px(p.moved ? Math.min(w - w * c, Math.max(-60, p.moved[0])) : w * a), top: px(p.moved ? Math.max(0, Math.min(h - 50, p.moved[1])) : high) });
      // Dragged, it stops above the buttons and the message box: they stay in reach.
      const left = parseFloat(s.left) + x; if (p.moved && !beside && box?.width && left < box.right && left + w * c > box.left) s.top = px(Math.max(0, Math.min(parseFloat(s.top), floor - 54 - y - tall)));
    }
    aim(p);
  });
  show();
  // (made small and dragged under the words, the camera needs them on a ground of their own as well)
  if (cam && !wide(cam)) body.classList.toggle('nv-cam-big', parseFloat(cam.el.style.top) + parseFloat(cam.el.style.height) > h);
}
// One under the other, in a narrow window: the one just asked for stands with its name at the top, also while it fills, until you scroll or press something.
function show() { if (narrow && fresh?.live && fresh.el.classList.contains('in')) layer.scrollTo?.({ top: fresh.el.offsetTop, behavior: calm() ? 'auto' : 'smooth' }); }
// A panel grows out of the figure and goes back into it, from wherever it is.
function aim(p) {
  const s = p.el.style;
  s.setProperty('--fx', narrow ? '0px' : px(home[0] - parseFloat(s.left) - parseFloat(s.width) / 2)); s.setProperty('--fy', narrow ? '40px' : px(home[1] - parseFloat(s.top) - parseFloat(s.height) / 2));
}
// How tall a panel would be if it showed everything (its rows, not the box they are in).
function measure(p) {
  const last = p.body.lastElementChild; if (!p.def.fits || !last) return;
  const tall = Math.ceil(last.offsetTop + last.offsetHeight + 24); if (Math.abs(tall - (p.tall || 0)) > 3) { p.tall = tall; place(); }
}
const lift = p => { if (p.z !== top) p.el.style.zIndex = p.z = ++top; };

/* ---------- opening and putting away ---------- */
function pull(kind, args = {}) {
  const def = KINDS[kind]; if (!def) return null;
  const id = kind + ':' + (def.key ? def.key(args) : '');
  let p = panels.find(q => q.id === id);
  const large = def.under ? null : over().find(q => q.big && q !== p); if (large) size(large, false);         // (else the one asked for would stay behind it)
  if (p) { p.args = args; lift(p); if (!def.under) fresh = p; fill(p); show(); return p; }
  if (over().length >= MOST && !def.under) {
    const go = over().find(q => !q.moved && !q.def.busy?.(q)) || over().find(q => !q.def.busy?.(q));
    if (!go) { notify('Four jobs are on screen already. Put one away to see another.'); return null; }
    away(go);
  }
  const first = !panels.length, title = def.title(args), note = node('span', 'nv-pull-note'), name = node('b', '', title);
  const card = el('section', { class: 'nv-pull ' + (def.skin || ''), 'aria-label': title }), head = node('header', 'nv-pull-head'), inside = el('div', { class: 'nv-pull-body', role: 'group', 'aria-label': 'What it shows' });
  const bigB = el('button', { type: 'button', 'aria-label': 'Make bigger', 'aria-pressed': 'false', data: { tip: 'Make bigger' } }, icon('full')), shutB = el('button', { type: 'button', 'aria-label': 'Put away', data: { tip: 'Put away' } }, icon('x'));
  head.append(name, note, bigB, shutB); card.append(head, inside);
  p = { id, kind, def, args, title, el: card, body: inside, name, note, bigB, shutB, big: false, moved: null, live: true, off: null, z: 0 };
  gone = gone.filter(q => q.id !== id); panels.push(p); if (!def.under) fresh = p; (def.under ? below : layer).append(card); lift(p); if (def.under) size(p, true); else place();
  bigB.onclick = () => size(p, !p.big); shutB.onclick = () => { const held = card.contains(document.activeElement); away(p); if (held) (panels.at(-1)?.el.querySelector('header button:last-child') || document.querySelector('.nv-voice-keys button'))?.focus(); };
  card.addEventListener('pointerdown', () => lift(p), true); drag(p, head);
  if (def.fits) { const seen = new MutationObserver(() => measure(p)); seen.observe(inside, { childList: true, subtree: true, characterData: true }); }
  fill(p); void card.offsetWidth;
  // The figure sets off first; the panel follows out of it.
  setTimeout(() => { if (p.live) { card.classList.add('in'); show(); } }, still() ? 0 : first ? 180 : 20);
  return p;
}
function away(p, quiet) {
  if (!p?.live) return;
  p.live = false; p.off?.(); p.off = null; panels = panels.filter(q => q !== p);
  gone = [...gone.filter(q => q.id !== p.id), { id: p.id, kind: p.kind, args: p.args, title: p.title }].slice(-8);
  aim(p); p.el.classList.add('out'); p.el.inert = true;
  setTimeout(() => p.el.remove(), still() || quiet ? 0 : 460); place();
}
const clear = quiet => { for (const p of [...panels]) away(p, quiet); };
function size(p, big) {
  for (const q of p.def.under ? [p] : over()) { q.big = q === p && big; q.el.classList.toggle('big', q.big); const says = q.big ? 'Make smaller' : 'Make bigger'; q.bigB.setAttribute('aria-pressed', String(q.big)); q.bigB.setAttribute('aria-label', says); q.bigB.dataset.tip = says; q.bigB.innerHTML = icon(q.big ? 'less' : 'full'); }
  if (big) lift(p); place();
}
function drag(p, head) {
  head.addEventListener('pointerdown', e => {
    if (narrow || p.big || e.button || e.target.closest('button')) return;
    const x = e.clientX - p.el.offsetLeft, y = e.clientY - p.el.offsetTop, from = [e.clientX, e.clientY]; let going = false;
    head.setPointerCapture(e.pointerId);
    head.onpointermove = m => {
      if (!going && Math.hypot(m.clientX - from[0], m.clientY - from[1]) < 4) return;
      going = true; p.el.classList.add('held'); layer.classList.add('moving'); p.moved = [m.clientX - x, m.clientY - y]; place();
    };
    head.onpointerup = head.onpointercancel = () => { head.onpointermove = head.onpointerup = head.onpointercancel = null; p.el.classList.remove('held'); layer.classList.remove('moving'); };
  });
  head.addEventListener('dblclick', e => { if (!e.target.closest('button')) size(p, !p.big); });
}

/* ---------- filling a panel ---------- */
// While its content is on the way it says so; when it cannot be had it says why, with a way to try again.
function wait(p, text) { p.body.replaceChildren(Object.assign(node('p', 'nv-pull-wait'), { innerHTML: '<i class="nv-pull-spin"></i>' })); p.body.firstChild.append(text); }
function trouble(p, text, again = true) { p.note.textContent = ''; p.body.classList.remove('full'); const line = node('p', 'nv-pull-sorry', text); p.body.replaceChildren(line); if (again) p.body.append(button('Try again', () => fill(p))); }
function rename(p, title) { p.title = title; p.name.textContent = title; p.el.setAttribute('aria-label', title); }
async function fill(p) {
  p.off?.(); p.off = null; const turn = p.turn = (p.turn || 0) + 1;
  try { await p.def.fill(p, () => p.live && p.turn === turn); } catch (error) { if (p.live && p.turn === turn) trouble(p, error.message || 'That did not work.'); }
}
const KINDS = {
  weather: {
    skin: 'sky', fits: true, key: a => String(a.place || '').toLowerCase(), title: a => a.place ? 'Weather in ' + a.place : 'Weather', words: 'weather forecast',
    async fill(p, mine) {
      if (!p.body.childElementCount) wait(p, 'Getting the forecast');
      const w = await ask('weather', { place: p.args.place || '' }); if (!mine()) return;
      p.args = { ...p.args, place: p.args.place || w.short }; rename(p, w.short); p.note.textContent = 'Now';
      const now = node('div', 'now'), words = node('p', '', w.now.words[0].toUpperCase() + w.now.words.slice(1) + ', feels like ' + w.now.feels + '°'); now.append(node('strong', '', w.now.temp + '°'), words);
      if (w.later) words.append(el('br'), w.later);
      const low = Math.min(...w.hours.map(h => h.temp)), span = Math.max(1, Math.max(...w.hours.map(h => h.temp)) - low), hours = node('div', 'hours');
      for (const h of w.hours) { const one = node('div', '', h.temp + '°'), tall = node('i'); tall.style.height = 24 + (h.temp - low) / span * 44 + 'px'; one.append(tall, node('span', '', h.at)); hours.append(one); }
      const days = node('ul', 'days'); for (const d of w.days) { const one = node('li'); one.append(node('b', '', d.name), node('span', '', d.words + (d.rain >= 20 ? ', ' + d.rain + '% rain' : '')), node('span', '', d.low + '° to ' + d.high + '°')); days.append(one); }
      p.body.replaceChildren(now, hours, days);
    },
  },
  day: {
    skin: 'paper', fits: true, title: () => 'Your day', words: 'day calendar schedule agenda reminders today',
    async fill(p, mine) {
      if (!p.body.childElementCount) wait(p, 'Looking at your day');
      const d = await ask('day'); if (!mine()) return;
      p.note.textContent = d.date; let rows = d.items; const list = node('ul', 'day'), foot = node('div', 'nv-pull-foot'); p.body.replaceChildren(list, foot);
      const show = () => {
        list.replaceChildren(...rows.map(r => { const one = node('li'), what = node('div', '', r.title); if (r.note) what.append(node('small', '', r.note)); one.append(node('time', '', r.at || 'All day'), what); return one; }));
        list.hidden = !rows.length;
      };
      const say = (text, ...more) => foot.replaceChildren(node('p', 'nv-pull-hint', text), ...more), connect = button('Connect a calendar', () => N.voiceSettings?.('connect'));
      show();
      if (d.calendar === 'none') return say((rows.length ? 'Only your reminders and timers are shown. ' : 'No reminders today. ') + 'Connect Google, Microsoft or Outlook to see your calendar here.', connect);
      foot.innerHTML = '<p class="nv-pull-wait"><i class="nv-pull-spin"></i>Reading your calendar</p>';
      try {
        const got = await ask('calendar'); if (!mine()) return;
        rows = [...rows, ...got.items].sort((a, b) => (a.at || '').localeCompare(b.at || '')); show();
        if (got.problem) say(got.problem); else foot.replaceChildren(...(rows.length ? [] : [node('p', 'nv-pull-hint', 'Nothing in your calendar today, and no reminders.')]));
      } catch (error) { if (mine()) say('Your calendar could not be read: ' + error.message, button('Try again', () => fill(p))); }
    },
  },
  job: {
    fits: true,
    key: a => a.id || 'latest', title: a => a.title || 'Coding job', words: 'job build coding code agent agents work task project',
    busy: p => !!N.jobLook?.(p.args.id)?.live,
    async fill(p, mine) {
      const look = N.jobLook?.(p.args.id);
      if (!look && p.args.id) return void wait(p, 'Starting');      // (it shows as soon as the chat has it: jobs() below)
      if (!look) return void trouble(p, 'No coding job in this conversation yet. Ask me to build something.', false);
      if (!p.args.id) { p.args = { ...p.args, id: look.id }; p.id = 'job:' + look.id; }
      if (look.title) rename(p, look.title);
      p.note.textContent = look.word; p.drawn = '';
      const log = node('ol', 'log'), end = node('div', 'nv-pull-foot'); p.body.replaceChildren(log, end); p.redraw = () => {
        const now = N.jobLook(p.args.id); if (!now || !mine()) return;
        const sig = JSON.stringify([now.word, now.live, now.steps.length, now.steps.at(-1), now.text.length]); if (sig === p.drawn) return; p.drawn = sig;
        const near = p.body.scrollHeight - p.body.scrollTop - p.body.clientHeight < 60, steps = now.steps.length ? now.steps : [{ text: now.live ? 'Getting started' : 'No steps were kept for this job' }];
        p.note.textContent = now.word;
        // Only what changed is touched, so a step that is still going keeps turning.
        while (log.childElementCount > steps.length) log.lastChild.remove();
        steps.forEach((step, i) => {
          let row = log.children[i]; if (!row) { row = node('li'); row.append(node('i'), node('span'), node('time')); log.append(row); }
          const over = !now.live || i < steps.length - 1; if (row.children[1].textContent !== step.text) row.children[1].textContent = step.text;
          row.className = over ? 'ok' : ''; row.children[2].textContent = step.at ? new Date(step.at * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';
        });
        end.replaceChildren();
        if (now.live) end.append(button('Stop this job', b => { b.disabled = true; N.stopJob(now.id).catch(error => { b.disabled = false; notify(error.message); }); }));
        else { const told = node('div', 'nv-pull-told'); told.innerHTML = N.rich(now.text); if (now.text) end.append(told); if (now.changes) end.append(Object.assign(node('div', 'nv-pull-changes'), { innerHTML: now.changes })); end.append(button('Show it in the chat', () => N.setVoice?.(false))); }
        if (near) p.body.scrollTop = p.body.scrollHeight;
      };
      p.redraw();
    },
  },
  made: {
    key: a => (a.id || (a.kind + '\n' + a.title)).toLowerCase(), title: a => a.title || 'Made by JARVIS', words: 'page website app document chart graph slides sheet whiteboard diagram drawing artifact',
    async fill(p, mine) {
      if (p.args.code === undefined) {
        wait(p, 'Opening it'); const got = await ask('made', { id: p.args.id || '', name: p.args.name || '' }); if (!mine()) return;
        p.args = { ...p.args, ...got }; rename(p, got.title);
      }
      p.note.textContent = N.madeInto(p.body, p.args);
    },
  },
  picture: {
    key: a => a.id, title: a => a.title || 'Your picture', words: 'picture image photo drawing',
    async fill(p) { const img = el('img', { alt: p.args.title || 'The picture JARVIS made', data: { jarvisImage: p.args.id } }); p.body.classList.add('full'); p.body.replaceChildren(img); await N.hydratePictures(p.body); if (!img.getAttribute('src')) trouble(p, 'That picture could not be opened.'); },
  },
  shape: {
    skin: 'space', key: a => NovaShapes.named(a.name), title: a => NovaShapes.title(a.name), words: 'shape 3d model',
    async fill(p) {
      const canvas = el('canvas', { tabIndex: 0, role: 'img', 'aria-label': p.title + '. Drag it, or use the arrow keys, to turn it.' });
      p.body.classList.add('full'); p.body.replaceChildren(canvas); p.note.textContent = 'Drag to turn'; p.off = NovaShapes.draw(canvas, p.args.name, calm());
    },
  },
  // Files, Terminal, Browser and the like: the app's own panel, lent to this one for as long as it is up.
  pane: {
    skin: 'tool', key: a => a.id, title: a => N.paneDef(a.id)?.label || 'Panel', words: 'files terminal browser panel',
    async fill(p) {
      const def = N.paneDef(p.args.id), was = def.node.className; p.body.classList.add('full'); def.node.classList.remove('hidden', 'tool-content'); def.node.classList.add('nv-in-pull'); p.body.replaceChildren(def.node);
      p.off = () => { if (!p.el.contains(def.node)) return; def.node.className = was; def.node.classList.add('hidden', 'tool-content'); N.panel.append(def.node); };
      await def.show?.();
    },
  },
};

/* ---------- told from outside ---------- */
const says = p => (p.kind + ' ' + KINDS[p.kind].words + ' ' + p.title).toLowerCase();
const meant = (list, words) => { const all = String(words || '').toLowerCase().split(/\s+/).filter(Boolean); return [...list].reverse().find(p => all.every(word => says(p).includes(word))); };
const inFront = () => [...panels].sort((a, b) => a.z - b.z);
const VERBS = {
  bigger: words => { const p = meant(inFront(), words); if (p) size(p, true); }, smaller: words => { const p = meant(words ? panels : panels.filter(q => q.big), words); if (p) size(p, false); },
  free: words => { const p = meant(inFront().filter(q => q.def.free), words); if (p) p.def.free(p); },
  away: words => away(meant(inFront(), words)), clear: () => clear(), back: words => { const was = meant(gone, words); if (was) pull(was.kind, was.args); },
};
N.pullup = {
  kinds: KINDS, ask, button, node, trouble, wait, talking, clear, rename,
  retitle(kind, title) { for (const p of panels) if (p.kind === kind) rename(p, title); },
  open: (kind, args) => pull(kind, args),
  refresh(kind) { for (const p of panels) if (p.kind === kind) fill(p); },
  has: kind => panels.some(p => p.kind === kind),
  close: kind => { for (const p of panels.filter(q => q.kind === kind)) away(p); },
  tell(order) { const [, verb, words] = /^(\S+)\s*([\s\S]*)$/.exec(order) || []; VERBS[verb]?.(words); },
  // Which panels are up and which were, so that "make that bigger" is only taken for a panel when there is one.
  said: () => talking() ? { open: inFront().map(says), gone: gone.map(says) } : null,
  hear(event) { if (event.k === 'panel' && talking() && (!event.chat || !N.chatNow?.() || event.chat === N.chatNow())) pull(event.kind, event.args || {}); else if (event.k === 'ready') N.readyHear?.(event); },
  jobs() { for (const p of panels) if (p.kind === 'job') if (p.redraw) p.redraw(); else if (N.jobLook?.(p.args.id)) fill(p); },
  // Something the reply made, or a panel asked for: true when it was pulled up here and nothing else has to open.
  made(one) { return talking() && !!pull('made', { kind: one.kind, title: one.name, lang: one.lang, code: one.code }); },
  pane(id) { if (!talking() || !N.paneDef(id)?.node || id === 'preview') return false; return !!pull('pane', { id }); },
  // Esc: what JARVIS is saying or doing stops first, as its Stop button says. Then the panels, then Talk itself.
  escape(working) {
    if (!panels.length) return false;
    const held = panels.find(p => p.el.contains(document.activeElement)), big = over().find(p => p.big);
    if (working && !held) return false;
    if (big) size(big, false); else if (held) held.el.querySelector('header button:last-child').click(); else if (over().length) for (const p of over()) away(p); else clear();
    return true;
  },
  owns: target => !!target && (layer.contains(target) || below.contains(target)),
};
new MutationObserver(() => { if (panels.length && !talking()) clear(true); }).observe(body, { attributes: true, attributeFilter: ['class'] });
addEventListener('resize', place);
if (window.ResizeObserver) { const seen = new ResizeObserver(() => { if (panels.length) place(); }); for (const it of [main, wrap]) if (it) seen.observe(it); }
})();
