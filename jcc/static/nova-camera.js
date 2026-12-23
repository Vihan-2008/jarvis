/* The camera as a panel in Talk: "open the camera", "what's this?", "highlight the mug", "take the boxes off".

   The live picture stays in this window. JARVIS gets one still, and only when something was asked about it (jcc/camera.py);
   it answers with names and boxes, and from then on the boxes are kept on their things here, by looking for the same patch
   of the picture close to where it was last. A thing that cannot be found again loses its box: better none than a wrong one.
   The camera is off until it is asked for, and off again when the panel closes, Talk ends, the PC is locked or JARVIS goes
   out of sight. Names came from a model that looked at a picture, so they are text and nothing else. */
'use strict';
/* ---------- keeping a box on its thing ---------- */
const NovaTrack = (() => {
  const SIDE = 15, SPOTS = SIDE * SIDE;
  // One picture as brightness, {w, h, d}; from the canvas's own red, green, blue and see-through values.
  function gray(w, h, rgba) { const d = new Float32Array(w * h); for (let i = 0, j = 0; i < d.length; i++, j += 4) d[i] = rgba[j] * .3 + rgba[j + 1] * .59 + rgba[j + 2] * .11; return { w, h, d }; }
  // The box read at 15 by 15 places, with its average and how much it varies. x, y is its middle, in pixels.
  function patch(p, x, y, w, h, into = new Float32Array(SPOTS)) {
    let sum = 0, squares = 0, k = 0;
    for (let r = 0; r < SIDE; r++) {
      const at = Math.min(p.h - 1, Math.max(0, Math.round(y + (r / (SIDE - 1) - .5) * h))) * p.w;
      for (let c = 0; c < SIDE; c++) { const v = p.d[at + Math.min(p.w - 1, Math.max(0, Math.round(x + (c / (SIDE - 1) - .5) * w)))]; into[k++] = v; sum += v; squares += v * v; }
    }
    const mean = sum / SPOTS; return { d: into, mean, dev: Math.sqrt(Math.max(0, squares / SPOTS - mean * mean)) };
  }
  // How alike two are, 1 being the same: by their pattern, so a lamp or the camera's own brightness makes no difference. A
  // plain thing has no pattern to go by; there it is the brightness itself.
  const PLAIN = 4;
  function alike(a, b) {
    if (a.dev < PLAIN || b.dev < PLAIN) return a.dev < PLAIN && b.dev < PLAIN ? 1 - Math.min(1, Math.abs(a.mean - b.mean) / 24) : 0;
    let s = 0; for (let i = 0; i < SPOTS; i++) s += (a.d[i] - a.mean) * (b.d[i] - b.mean); return s / (SPOTS * a.dev * b.dev);
  }
  const spare = new Float32Array(SPOTS);
  // The best place for a pattern within `reach` pixels of where it was: every second pixel first, then the ones around it.
  function find(p, t, x, y, w, h, reach) {
    let best = { score: -1, x, y, w, h };
    const look = (cx, cy, cw, ch) => {
      if (cx < 0 || cy < 0 || cx > p.w || cy > p.h) return;
      const score = alike(t, patch(p, cx, cy, cw, ch, spare)) - .0006 * Math.hypot(cx - x, cy - y); if (score > best.score) best = { score, x: cx, y: cy, w: cw, h: ch };      // (between two alike, the nearer)
    };
    for (let dy = -reach; dy <= reach; dy += 2) for (let dx = -reach; dx <= reach; dx += 2) look(x + dx, y + dy, w, h);
    const near = { ...best }; for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) look(near.x + dx, near.y + dy, w, h);
    const now = { ...best }; for (const s of [.95, 1.05]) look(now.x, now.y, w * s, h * s);
    return best;
  }
  const GOOD = .82, SURE = .74, HELD = .62, PATIENCE = 5;
  // A thing begins with how it looked on the still that was asked about; the picture has moved on since, so it is looked for wider.
  // With the pictures in between (trail) it is followed through them, which finds what went further than one look can tell.
  function start(name, box, still, now, trail = []) {
    if (trail.length) { const t = start(name, box, still, still); if (t && trail.every(p => step(t, p)) && step(t, now) && !t.bad) return t; }
    const w = box.w * still.w, h = box.h * still.h, x = (box.x + box.w / 2) * still.w, y = (box.y + box.h / 2) * still.h, first = patch(still, x, y, w, h);
    let at = find(now, first, x, y, w, h, 24);
    if (at.score < GOOD) { const far = find(now, first, x, y, w, h, Math.round(now.w / 2)); if (far.score > Math.max(SURE, at.score)) at = far; }      // (moved a long way meanwhile: only when there is little doubt)
    if (at.score < HELD) return null;
    return { name, first, look: first, x: at.x, y: at.y, w, h, most: w * 2, least: w / 2, vx: 0, vy: 0, bad: 0 };
  }
  // One step on. True while it is still there; after a few pictures without it, false.
  function step(t, p) {
    let at = find(p, t.look, t.x + t.vx, t.y + t.vy, t.w, t.h, t.bad ? 16 : 10);
    if (at.score < HELD) { const again = find(p, t.first, t.x, t.y, t.w, t.h, 18); if (again.score > at.score) at = again; }
    if (at.score < HELD || at.x < 0 || at.y < 0 || at.x > p.w || at.y > p.h) { t.vx = t.vy = 0; return ++t.bad < PATIENCE; }
    t.vx = (at.x - t.x) * .6; t.vy = (at.y - t.y) * .6; t.x = at.x; t.y = at.y; if (at.w > t.least && at.w < t.most) { t.w += (at.w - t.w) * .5; t.h += (at.h - t.h) * .5; } t.bad = 0;
    // It learns slowly how the thing looks now (it turns, the light changes), and never from a doubtful match.
    if (at.score > GOOD) { const seen = patch(p, t.x, t.y, t.w, t.h), mixed = new Float32Array(SPOTS); let sum = 0, squares = 0; for (let i = 0; i < SPOTS; i++) { const v = t.look.d[i] * .92 + seen.d[i] * .08; mixed[i] = v; sum += v; squares += v * v; } const mean = sum / SPOTS; t.look = { d: mixed, mean, dev: Math.sqrt(Math.max(0, squares / SPOTS - mean * mean)) }; }
    return true;
  }
  return { gray, patch, alike, find, start, step };
})();
if (typeof module !== 'undefined') module.exports = NovaTrack;

(() => {
if (typeof window === 'undefined') return;
const N = window.Nova, up = N?.pullup; if (!up?.kinds) return;
const { el, icon } = N, { node, button } = up, body = document.body, EVERY = 80, SMALL = 240;
const TRAIL = 80;       // (about 13 seconds of small pictures at most)
const post = (action, more = {}) => api('/api/camera', { action, ...more }).catch(() => null);
let live = null;        // {p, stream, video, track, ctx, boxes, stills, timer, spent, ticks}

const WHY = {
  NotAllowedError: 'JARVIS may not use the camera. On Windows, allow it under Settings, Privacy & security, Camera. On a Mac, under System Settings, Privacy & Security, Camera.',
  NotFoundError: 'No camera was found on this computer.', OverconstrainedError: 'That camera is not there any more.', NotReadableError: 'Another app is using the camera. Close it there, then try again.',
};
const kept = (k, v) => v === undefined ? N.store?.get(k, '') || '' : (N.store?.set(k, v), '');

/* ---------- on and off ---------- */
async function fill(p, mine) {
  up.wait(p, 'Starting the camera'); p.body.classList.add('full'); p.note.textContent = '';
  let stream, chosen = kept('nv-camera');
  const want = id => navigator.mediaDevices.getUserMedia({ audio: false, video: { width: { ideal: 1280 }, height: { ideal: 720 }, ...(id ? { deviceId: { exact: id } } : {}) } });
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw Object.assign(new Error(), { name: 'NotFoundError' });
    try { stream = await want(chosen); } catch (error) { if (!chosen || error.name === 'NotAllowedError') throw error; kept('nv-camera', ''); stream = await want(''); }
  } catch (error) { const why = WHY[error.name] || 'The camera could not be started.'; if (mine()) { idle(p, why, 'Try again'); tell(why); } return; }
  // (Closed, locked or put out of sight while it was starting: it goes off again at once.)
  if (!mine() || document.hidden) { for (const t of stream.getTracks()) t.stop(); if (mine()) idle(p); return; }
  const video = el('video', { muted: true, playsInline: true, autoplay: true }), view = node('div', 'nv-cam-view'), marks = node('div', 'nv-cam-marks'), box = node('div', 'nv-cam'), small = el('canvas');
  video.srcObject = stream; view.append(video, marks); box.append(view, node('i', 'nv-cam-line')); p.body.replaceChildren(box);
  const me = live = { p, stream, video, view, marks, box, small, ctx: null, boxes: [], stills: new Map(), timer: 0, spent: 0, ticks: 0, flipped: kept('nv-camera-flip') === '1' };
  p.off = () => { p.off = null; stop(me); };
  stream.getVideoTracks()[0].addEventListener('ended', () => { if (live === me) { stop(me); idle(p, 'The camera was unplugged or taken by another app.'); } });
  await video.play().catch(() => {}); if (live !== me) return;
  p.note.textContent = 'On'; p.el.classList.add('live'); p.shutB.setAttribute('aria-label', 'Turn the camera off'); p.shutB.dataset.tip = 'Turn the camera off'; flip(me); lay(); new ResizeObserver(lay).observe(box); await tools(me); tell();
}
function stop(me) {
  for (const t of me.stream.getTracks()) t.stop();                 // (this is what puts the light out)
  me.video.srcObject = null; clearInterval(me.timer); clearInterval(me.trailing); me.trail = null; me.boxes = []; me.stills.clear(); me.tools?.remove(); me.p.el.classList.remove('live'); if (live === me) live = null; tell();
}
function idle(p, why = 'The camera is off.', again = 'Turn it on') {
  p.note.textContent = 'Off'; p.shutB.setAttribute('aria-label', 'Put away'); p.shutB.dataset.tip = 'Put away'; const line = node('div', 'nv-cam-idle'); line.append(node('p', '', why), button(again, () => up.refresh('camera'))); p.body.replaceChildren(line);
}
const off = () => { const me = live; if (!me) return; me.p.off = null; stop(me); idle(me.p, 'The camera went off while JARVIS was out of sight.'); };
const tell = problem => post('state', { on: !!live, names: live ? live.boxes.map(b => b.name) : [], ...(problem ? { problem } : {}) });

/* ---------- its buttons: which camera, and the picture the other way round ---------- */
async function tools(me) {
  const all = (await navigator.mediaDevices.enumerateDevices().catch(() => [])).filter(d => d.kind === 'videoinput'); if (live !== me) return;
  const row = me.tools = node('span', 'nv-cam-tools');
  if (all.length > 1) {
    const pick = el('select', { 'aria-label': 'Camera' }), now = me.stream.getVideoTracks()[0].getSettings?.().deviceId;
    all.forEach((d, i) => { const one = el('option', { value: d.deviceId }); one.textContent = d.label || 'Camera ' + (i + 1); pick.append(one); }); pick.value = all.some(d => d.deviceId === now) ? now : all[0].deviceId;
    pick.onchange = () => { kept('nv-camera', pick.value); up.refresh('camera'); }; row.append(pick);
  }
  const turn = el('button', { type: 'button', class: 'nv-cam-flip', 'aria-pressed': String(me.flipped) }); turn.textContent = 'Mirror'; turn.onclick = () => { me.flipped = !me.flipped; kept('nv-camera-flip', me.flipped ? '1' : '0'); turn.setAttribute('aria-pressed', String(me.flipped)); flip(me); };
  row.append(turn); me.p.el.querySelector('header').insertBefore(row, me.p.bigB);
}
function flip(me) { me.view.classList.toggle('flipped', me.flipped); draw(me); }
// The picture fills its panel; what is cut off is cut off evenly, and the boxes are measured on the picture and not on the panel.
function lay() {
  const me = live; if (!me) return; const vw = me.video.videoWidth || 16, vh = me.video.videoHeight || 9, w = me.box.clientWidth, h = me.box.clientHeight, s = Math.max(w / vw, h / vh);
  Object.assign(me.view.style, { width: vw * s + 'px', height: vh * s + 'px', left: (w - vw * s) / 2 + 'px', top: (h - vh * s) / 2 + 'px' }); me.seen = [(w - vw * s) / 2, vw * s, w, (h - vh * s) / 2, vh * s]; draw(me);
}

/* ---------- one still, when it is asked for ---------- */
function small(me) {
  const vw = me.video.videoWidth, vh = me.video.videoHeight; if (!vw) return null;
  if (!me.ctx) { me.small.width = SMALL; me.small.height = Math.round(SMALL * vh / vw); me.ctx = me.small.getContext('2d', { willReadFrequently: true }); }
  const { width, height } = me.small; me.ctx.drawImage(me.video, 0, 0, width, height); return NovaTrack.gray(width, height, me.ctx.getImageData(0, 0, width, height).data);
}
function still(id) {
  const me = live, seen = me && small(me); if (!seen) return post('still', { id, data: '' });
  const s = Math.min(1, 1280 / me.video.videoWidth), c = el('canvas'); c.width = Math.round(me.video.videoWidth * s); c.height = Math.round(me.video.videoHeight * s); c.getContext('2d').drawImage(me.video, 0, 0, c.width, c.height);
  me.stills.set(id, seen); if (me.stills.size > 4) me.stills.delete(me.stills.keys().next().value);
  // While the AI thinks, the small grey pictures are kept (here, for some seconds): its boxes are then followed up to now.
  clearInterval(me.trailing); const trail = me.trail = { id, all: [] }; me.trailing = setInterval(() => { const p = small(me); if (p) trail.all.push(p); if (trail.all.length >= TRAIL) clearInterval(me.trailing); }, EVERY * 2);
  me.box.classList.remove('looked'); void me.box.offsetWidth; me.box.classList.add('looked');       // (seen by its owner too: a moment's brightening)
  return post('still', { id, data: c.toDataURL('image/jpeg', .82).split(',')[1] || '' });
}

/* ---------- the boxes ---------- */
function mark(id, from, rows) {
  const me = live, now = me && small(me), then = me?.stills.get(from) || now, lost = []; if (!now) return post('marked', { id, lost: rows.map(r => r.name) });
  const trail = me.trail?.id === from ? me.trail.all : []; clearInterval(me.trailing); me.trail = null;
  for (const row of rows) {
    const t = NovaTrack.start(row.name, row, then, now, trail); if (!t) { lost.push(row.name); continue; }
    // The same thing highlighted again takes the place of its old box; two mugs in one go are two.
    const old = me.boxes.find(b => b.name === row.name && !rows.includes(b.row)); if (old) drop(me, old);
    t.row = row; t.el = node('div', 'nv-cam-box'); t.tag = node('span', '', row.name); t.el.append(t.tag); me.marks.append(t.el); t.wide = t.tag.offsetWidth; me.boxes.push(t);
  }
  draw(me); if (me.boxes.length && !me.timer) me.timer = setInterval(() => follow(me), EVERY); tell(); return post('marked', { id, lost });
}
function drop(me, t) { me.boxes = me.boxes.filter(b => b !== t); t.el.classList.add('out'); setTimeout(() => t.el.remove(), 420); if (!me.boxes.length) { clearInterval(me.timer); me.timer = 0; } }
function follow(me) {
  if (live !== me || !me.boxes.length) return; const began = performance.now(), now = small(me); if (!now) return;
  const lost = me.boxes.filter(t => !NovaTrack.step(t, now)); for (const t of lost) drop(me, t);
  draw(me); me.spent += performance.now() - began; me.ticks++;
  if (lost.length) { tell(); me.p.note.textContent = 'On. Lost sight of ' + lost.map(t => t.name).join(', ') + '.'; clearTimeout(me.said); me.said = setTimeout(() => { if (live === me) me.p.note.textContent = 'On'; }, 6000); }
}
function draw(me) {
  const w = me.small.width, h = me.small.height;
  for (const t of me.boxes) { const left = me.flipped ? w - t.x - t.w / 2 : t.x - t.w / 2, top = t.y - t.h / 2; Object.assign(t.el.style, { left: left / w * 100 + '%', top: top / h * 100 + '%', width: t.w / w * 100 + '%', height: t.h / h * 100 + '%' }); t.el.classList.toggle('low', me.seen ? me.seen[3] + top / h * me.seen[4] < 38 : top / h < .09);
    // (A thing half out of the panel keeps its name in sight.)
    if (me.seen) { const at = me.seen[0] + left / w * me.seen[1]; t.tag.style.translate = Math.max(0, 10 - at) + Math.min(0, me.seen[2] - 10 - t.wide - Math.max(10, at)) + 'px'; }
    t.el.classList.toggle('unsure', t.bad > 1); }
}
function unmark(names) { const me = live; if (!me) return; for (const t of [...me.boxes]) if (names.includes(t.name)) drop(me, t); tell(); }

/* ---------- told from outside ---------- */
up.kinds.camera = { skin: 'cam', under: true, key: () => '', title: () => 'Camera', words: 'camera webcam', busy: () => true, fill };
async function open() { if (!up.talking()) { if (document.body.classList.contains('nv-mini')) return; await N.setVoice?.(true); } if (live) tell(); else up.open('camera'); }
N.camera = {
  off, open, live: () => live && { boxes: live.boxes.map(b => ({ name: b.name, x: b.x / live.small.width, y: b.y / live.small.height, w: b.w / live.small.width, h: b.h / live.small.height, bad: b.bad })), spent: live.spent, ticks: live.ticks },
  hear(event) { if (event.do === 'open') open(); else if (event.do === 'close') up.close('camera'); else if (event.do === 'still') { if (live) still(event.id); } else if (event.do === 'mark') { if (live) mark(event.id, event.still, event.boxes || []); } else if (event.do === 'unmark') unmark(event.names || []); },
};
document.addEventListener('visibilitychange', () => { if (document.hidden) off(); });
addEventListener('pagehide', off);
setTimeout(() => post('wanted').then(got => { if (got?.wanted) open(); }), 1200);        // (this window was opened to show it)
})();
