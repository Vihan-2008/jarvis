/* The camera as a panel in Talk: "open the camera", "what's this?", "highlight the mug", "take the boxes off".

   The live picture stays in this window. JARVIS gets one still, and only when something was asked about it (jcc/camera.py);
   it answers with names and boxes, and from then on the boxes are kept on their things here, by looking for the same patch
   of the picture close to where it was last. A thing that cannot be found again loses its box: better none than a wrong one.
   The camera is off until it is asked for, and off again when the panel closes, Talk ends, the PC is locked or JARVIS goes
   out of sight. Names came from a model that looked at a picture, so they are text and nothing else. */
'use strict';
/* ---------- keeping a box on its thing ---------- */
const NovaTrack = (() => {
  const SIDE = 12, SPOTS = SIDE * SIDE, OUT = -1e6;
  // One picture as brightness, {w, h, d}; from the canvas's own red, green, blue and see-through values.
  function gray(w, h, rgba) { const d = new Float32Array(w * h); for (let i = 0, j = 0; i < d.length; i++, j += 4) d[i] = rgba[j] * .3 + rgba[j + 1] * .59 + rgba[j + 2] * .11; return { w, h, d }; }
  // Running totals over a picture, made once for each: the average of any rectangle in it is then four look-ups.
  function sums(p) {
    if (p.s) return p.s; const W = p.w + 1, s = p.s = new Int32Array(W * (p.h + 1));
    for (let y = 0; y < p.h; y++) { let row = 0; for (let x = 0; x < p.w; x++) { row += p.d[y * p.w + x] * 16 | 0; s[(y + 1) * W + x + 1] = s[y * W + x + 1] + row; } }
    return s;
  }
  // The box as 12 by 12 squares, each the average of what is in it (single pixels flicker, and miss a key or a line of
  // print between them). x, y is its middle, in pixels. What lies outside the picture is OUT, and counts for nothing.
  const xs = new Int32Array(SIDE + 1);
  function patch(p, x, y, w, h, into = new Float32Array(SPOTS)) {
    const s = sums(p), W = p.w + 1, left = x - w / 2, top = y - h / 2; let k = 0; for (let c = 0; c <= SIDE; c++) xs[c] = Math.round(left + c / SIDE * w);
    for (let r = 0; r < SIDE; r++) {
      const y0 = Math.round(top + r / SIDE * h), y1 = Math.max(y0 + 1, Math.round(top + (r + 1) / SIDE * h)), off = y0 < 0 || y1 > p.h;
      for (let c = 0; c < SIDE; c++) { const x0 = xs[c], x1 = Math.max(x0 + 1, xs[c + 1]); into[k++] = off || x0 < 0 || x1 > p.w ? OUT : (s[y1 * W + x1] - s[y0 * W + x1] - s[y1 * W + x0] + s[y0 * W + x0]) / (16 * (x1 - x0) * (y1 - y0)); }
    }
    return into;
  }
  const varied = a => { let n = 0, s = 0, q = 0; for (const v of a) if (v !== OUT) { n++; s += v; q += v * v; } return n ? Math.sqrt(Math.max(0, q / n - s * s / n / n)) : 0; };
  // How alike two are, 1 being the same: by their pattern, so a lamp or the camera's own brightness makes no difference. A
  // plain thing has no pattern to go by; there it is the brightness itself. Less than half of it in the picture: not alike.
  const PLAIN = 3;
  function alike(a, b) {
    let n = 0, sa = 0, sb = 0, aa = 0, bb = 0, ab = 0; for (let i = 0; i < SPOTS; i++) { const u = a[i], v = b[i]; if (u === OUT || v === OUT) continue; n++; sa += u; sb += v; aa += u * u; bb += v * v; ab += u * v; }
    if (n < SPOTS / 2) return -1; const va = Math.max(0, aa / n - sa * sa / n / n), vb = Math.max(0, bb / n - sb * sb / n / n), least = PLAIN * PLAIN;
    if (va < least || vb < least) return va < least && vb < least ? 1 - Math.min(1, Math.abs(sa - sb) / n / 24) : 0;
    return (ab / n - sa * sb / n / n) / Math.sqrt(va * vb);
  }
  // The least alike of its four halves. When a hand in front of a thing moves on and the box would go with it, the half with
  // the hand still looks right, and the other no longer does.
  const HALVES = [i => i % SIDE < SIDE / 2, i => i % SIDE >= SIDE / 2, i => i < SPOTS / 2, i => i >= SPOTS / 2];
  function halves(a, b) {
    let least = 1;
    for (const inside of HALVES) {
      let n = 0, sa = 0, sb = 0, aa = 0, bb = 0, ab = 0; for (let i = 0; i < SPOTS; i++) { const u = a[i], v = b[i]; if (u === OUT || v === OUT || !inside(i)) continue; n++; sa += u; sb += v; aa += u * u; bb += v * v; ab += u * v; }
      if (n < SPOTS / 5) continue; const va = Math.max(0, aa / n - sa * sa / n / n), vb = Math.max(0, bb / n - sb * sb / n / n); if (va < 25) continue;      // (nothing to see in this half)
      least = Math.min(least, vb < 4 ? 0 : (ab / n - sa * sb / n / n) / Math.sqrt(va * vb));
    }
    return least;
  }
  const spare = new Float32Array(SPOTS), at = (p, x, y, w, h, room, into) => patch(p, x, y, w * room, h * room, into);
  // The best place for a pattern within `reach` pixels of where it was: every second pixel first, then the ones around it.
  function find(p, look, room, x, y, w, h, reach) {
    let best = { score: -1, x, y, w, h };
    const see = (cx, cy, cw, ch) => {
      if (cx < 0 || cy < 0 || cx > p.w || cy > p.h) return;
      const score = alike(look, at(p, cx, cy, cw, ch, room, spare)) - .0006 * Math.hypot(cx - x, cy - y); if (score > best.score) best = { score, x: cx, y: cy, w: cw, h: ch };      // (between two alike, the nearer)
    };
    for (let dy = -reach; dy <= reach; dy += 2) for (let dx = -reach; dx <= reach; dx += 2) see(x + dx, y + dy, w, h);
    const near = { ...best }; for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) see(near.x + dx, near.y + dy, w, h);
    const now = { ...best }; for (const s of [.95, 1.05]) see(now.x, now.y, w * s, h * s);
    return best;
  }
  const GOOD = .82, SURE = .78, HELD = .66, SAME = .5, HALF = .3, JUMP = 4, PATIENCE = 5, STEADY = 3, CERTAIN = .92, WHOLE = .6;
  // A little of what is around it belongs to how a thing looks: its edges are what tell it from the next. A thing with
  // nothing on it (a sheet of paper) has only those, so it gets more.
  const ROOM = 1.06, BARE = 1.25;
  // A thing begins with how it looked on the still that was asked about; the picture has moved on since, so it is looked for wider.
  // With the pictures in between (trail) it is followed through them, which finds what went further than one look can tell. On
  // the way it may be out of sight for a while (a hand passes); what counts is that it is there now, that it has been for a
  // few pictures, and that it still looks like itself.
  function start(name, box, still, now, trail = []) {
    if (trail.length) { const t = start(name, box, still, still); if (t) { t.long = true; for (const p of trail) step(t, p); step(t, now); t.long = false; if (t.held >= Math.min(STEADY, trail.length) && alike(t.first, at(now, t.x, t.y, t.w, t.h, t.room, spare)) >= HELD) return t; } }
    const w = box.w * still.w, h = box.h * still.h, x = (box.x + box.w / 2) * still.w, y = (box.y + box.h / 2) * still.h;
    const room = varied(patch(still, x, y, w * .8, h * .8)) < 14 ? BARE : ROOM, first = at(still, x, y, w, h, room);
    let got = find(now, first, room, x, y, w, h, 24);
    if (got.score < GOOD) { const far = find(now, first, room, x, y, w, h, Math.round(now.w / 2)); if (far.score > Math.max(SURE, got.score)) got = far; }      // (moved a long way meanwhile: only when there is little doubt)
    // (lost on the way and only looked for again: hardly any doubt is allowed, or a hand or its twin would do)
    if (got.score < (trail.length ? CERTAIN : HELD) || (trail.length && halves(first, at(now, got.x, got.y, w, h, room, spare)) < WHOLE)) return null;
    return { name, first, look: first, room, x: got.x, y: got.y, w, h, most: w * 2, least: w / 2, vx: 0, vy: 0, bad: 0, held: 0 };
  }
  // One step on. True while it is still there; after a few pictures without it, false.
  function step(t, p) {
    const x = t.x + t.vx, y = t.y + t.vy; let got = find(p, t.look, t.room, x, y, t.w, t.h, t.bad ? 16 : 10);
    if (got.score < HELD) { const again = find(p, t.first, t.room, t.x, t.y, t.w, t.h, 18); if (again.score > got.score) got = again; }
    // A sudden leap, or being back after a while, takes a surer match than going on as before. And it must still look like the
    // thing on the still, in every half of it: a box never slides over to something else a little at a time.
    const seen = at(p, got.x, got.y, got.w, got.h, t.room), need = t.bad > PATIENCE || Math.hypot(got.x - x, got.y - y) > JUMP ? SURE : HELD;
    if (got.score < need || alike(t.first, seen) < SAME || halves(t.look, seen) < HALF) { t.vx = t.vy = t.held = 0; return ++t.bad < PATIENCE || !!t.long; }
    t.vx = (got.x - t.x) * .6; t.vy = (got.y - t.y) * .6; t.x = got.x; t.y = got.y; if (got.w > t.least && got.w < t.most) { t.w += (got.w - t.w) * .5; t.h += (got.h - t.h) * .5; } t.bad = 0; t.held++;
    // It learns slowly how the thing looks now (it turns, the light changes), and never from a doubtful match.
    if (got.score > GOOD) { const mixed = new Float32Array(SPOTS); for (let i = 0; i < SPOTS; i++) mixed[i] = seen[i] === OUT ? t.look[i] : t.look[i] === OUT ? seen[i] : t.look[i] * .92 + seen[i] * .08; t.look = mixed; }
    return true;
  }
  // Whether enough of it, from one place on and so long, is inside the room there is.
  const shows = (from, long, room) => Math.min(room, from + long) - Math.max(0, from) >= Math.min(16, long);
  return { gray, patch, alike, find, start, step, shows };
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
  Object.assign(me.view.style, { width: vw * s + 'px', height: vh * s + 'px', left: (w - vw * s) / 2 + 'px', top: (h - vh * s) / 2 + 'px' }); me.seen = [(w - vw * s) / 2, vw * s, w, (h - vh * s) / 2, vh * s, h]; draw(me);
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
    // (One that the panel cuts off altogether is followed on, but its name would point at nothing.)
    if (me.seen) t.el.classList.toggle('aside', !NovaTrack.shows(me.seen[0] + left / w * me.seen[1], t.w / w * me.seen[1], me.seen[2]) || !NovaTrack.shows(me.seen[3] + top / h * me.seen[4], t.h / h * me.seen[4], me.seen[5]));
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
