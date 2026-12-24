/* The thought field: while JARVIS thinks in a chat, the whole chat area lights up behind the conversation.

   A lattice of points (the hologram's own material) joined to their neighbours; rings of light leave the figure and wake
   the lattice as they pass, and small points of light run along the links. The design and its preview are in
   docs/design/hologram-2300/ ("Thought field", direction A).

   Body classes: nv-working (set by nova.js) is on while a reply is live; nv-pondering (set here) is on while that reply
   has no words yet. Pondering is the full effect, words streaming in leave an afterglow, then it fades away. Only in
   Chat (not Talk, not the small window). With reduced motion, or JARVIS's own quiet/lite settings, it is one still frame. */
(() => {
  'use strict';
  const body = document.body, root = document.documentElement;
  const center = document.querySelector('main.center');
  if (!center) return;
  const layer = document.createElement('div');
  layer.id = 'nv-think'; layer.setAttribute('aria-hidden', 'true');
  layer.innerHTML = '<div class="nt-veil"></div><canvas></canvas><div class="nt-sheet"></div><div class="nt-edge"></div>';
  center.prepend(layer);
  const cv = layer.querySelector('canvas'), ctx = cv.getContext('2d');
  if (!ctx) return;

  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const calm = () => reduced.matches || body.classList.contains('quiet') || body.classList.contains('orb-still') || body.classList.contains('nv-lite');
  const light = () => root.dataset.theme === 'light';
  const inChat = () => body.classList.contains('nv-chat') && !body.classList.contains('nv-voice') && !body.classList.contains('nv-mini');
  const mulberry = seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

  /* ---- the field ---- */
  const S = 84, BUCKETS = [0.03, 0.06, 0.1, 0.16, 0.25, 0.37, 0.52, 0.7];
  let W = 0, H = 0, dpr = 1, nodes = [], links = [], waves = [], pulses = [], rnd = mulberry(7);
  let level = 0, target = 0, t = 0, nextWave = 0, nextSpark = 0, origin = { x: 30, y: 26 }, colL = 0, colR = 0, maxR = 1000;
  let glow = null, glowFor = '';

  function build() {
    W = Math.round(center.clientWidth); H = Math.round(center.clientHeight);
    if (!W || !H) return;
    dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    const col = Math.min(W - 48, parseFloat(getComputedStyle(root).getPropertyValue('--col')) || 760);
    colL = (W - col) / 2; colR = colL + col; maxR = Math.hypot(W, H);
    rnd = mulberry(7); nodes = []; links = []; waves = []; pulses = [];
    const rowH = S * 0.866; let row = 0;
    for (let y = -rowH / 2; y < H + rowH; y += rowH, row++)
      for (let x = (row % 2 ? S / 2 : 0) - S / 2; x < W + S; x += S)
        nodes.push({ x0: x + (rnd() - .5) * S * .5, y0: y + (rnd() - .5) * S * .5, x: 0, y: 0, ph: rnd() * 6.283, e: 0, hub: rnd() < .09, out: [] });
    // Neighbours only: the lattice is a grid, so each point is compared with the few in the rows around it.
    const cols = Math.ceil((W + 2 * S) / S) + 1;
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < Math.min(nodes.length, i + cols * 2 + 2); j++) {
      const a = nodes[i], b = nodes[j], d = Math.hypot(a.x0 - b.x0, a.y0 - b.y0);
      if (d < S * 1.22 && rnd() > .3) { const l = { a, b, ph: rnd() * 6.283 }; links.push(l); a.out.push(l); b.out.push(l); }
    }
    place();
    if (calm() && body.classList.contains('nv-pondering')) still();
  }
  function place() { for (const n of nodes) { n.x = n.x0 + Math.sin(t * .31 + n.ph) * 7; n.y = n.y0 + Math.cos(t * .27 + n.ph * 1.7) * 7; } }
  // The reading column is kept quieter than the margins.
  // (With little margin, as when a side panel is open, the column is kept quieter still.)
  const att = x => { const d = x < colL ? colL - x : x > colR ? x - colR : 0, floor = colL < 160 ? .18 : .3; return floor + (1 - floor) * Math.min(1, d / 160); };
  function wave(x, y, opt) { waves.push(Object.assign({ x, y, r: 0, v: 360, band: 130, k: 1 }, opt)); }
  function spark() {
    const n = nodes[Math.floor(rnd() * nodes.length)]; if (!n || !n.out.length) return;
    n.e = Math.max(n.e, .9); const l = n.out[Math.floor(rnd() * n.out.length)];
    pulses.push({ from: n, to: l.a === n ? l.b : l.a, p: 0, hops: 3 + Math.floor(rnd() * 4) });
  }
  function step(dt) {
    t += dt;
    level += (target - level) * (1 - Math.exp(-dt / (target > level ? .45 : .8)));
    if (level < .004 && target === 0) { level = 0; waves.length = 0; pulses.length = 0; for (const n of nodes) n.e = 0; return; }
    place();
    const decay = Math.exp(-dt / 1.15);
    for (const n of nodes) n.e *= decay;
    if (target > .3) {
      if (t >= nextWave) { wave(origin.x, origin.y, {}); nextWave = t + 1.45; }
      if (t >= nextSpark) { spark(); nextSpark = t + .22 + rnd() * .2; }
    } else if (target > 0 && t >= nextSpark) { spark(); nextSpark = t + .7 + rnd() * .5; }
    for (let i = waves.length - 1; i >= 0; i--) {
      const w = waves[i]; w.r += w.v * dt;
      if (w.r > maxR || w.r < 0) { waves.splice(i, 1); continue; }
      for (const n of nodes) { const d = Math.abs(Math.hypot(n.x - w.x, n.y - w.y) - w.r); if (d < w.band) n.e = Math.max(n.e, (1 - d / w.band) * w.k); }
    }
    for (let i = pulses.length - 1; i >= 0; i--) {
      const p = pulses[i]; p.p += dt * 250 / Math.max(30, Math.hypot(p.to.x - p.from.x, p.to.y - p.from.y));
      if (p.p < 1) continue;
      p.to.e = Math.max(p.to.e, .85);
      const next = p.to.out.filter(l => l.a !== p.from && l.b !== p.from);
      if (--p.hops <= 0 || !next.length) { pulses.splice(i, 1); continue; }
      const l = next[Math.floor(rnd() * next.length)]; p.from = p.to; p.to = l.a === p.from ? l.b : l.a; p.p = 0;
    }
  }
  function draw() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    if (level < .004) return;
    const L = light(), base = L ? '106,69,224' : '171,144,255', hot = L ? '47,85,214' : '214,228,255', cy = L ? '11,132,184' : '111,224,255';
    const gain = level;
    ctx.globalCompositeOperation = L ? 'source-over' : 'lighter'; ctx.lineCap = 'round';
    // links, batched by brightness
    const paths = BUCKETS.map(() => []);
    for (const l of links) {
      const e = Math.max(l.a.e, l.b.e), a = gain * att((l.a.x + l.b.x) / 2) * (.045 + .1 * (.5 + .5 * Math.sin(t * 1.3 + l.ph)) + .75 * e * Math.sqrt(e));
      let b = 0; while (b < BUCKETS.length - 1 && a > (BUCKETS[b] + BUCKETS[b + 1]) / 2) b++;
      if (a > .018) paths[b].push(l);
    }
    ctx.lineWidth = 1;
    paths.forEach((list, b) => {
      if (!list.length) return;
      ctx.strokeStyle = 'rgba(' + base + ',' + BUCKETS[b] + ')'; ctx.beginPath();
      for (const l of list) { ctx.moveTo(l.a.x, l.a.y); ctx.lineTo(l.b.x, l.b.y); }
      ctx.stroke();
    });
    // the passing ring itself, very faint
    for (const w of waves) {
      const f = gain * (1 - w.r / maxR) * w.k * (L ? .5 : 1); if (w.r < 4) continue;
      ctx.lineWidth = 70; ctx.strokeStyle = 'rgba(' + base + ',' + (.028 * f) + ')'; ctx.beginPath(); ctx.arc(w.x, w.y, Math.max(36, w.r - 30), 0, 6.283); ctx.stroke();
      ctx.lineWidth = 16; ctx.strokeStyle = 'rgba(' + base + ',' + (.04 * f) + ')'; ctx.beginPath(); ctx.arc(w.x, w.y, w.r, 0, 6.283); ctx.stroke();
      ctx.lineWidth = 1.2; ctx.strokeStyle = 'rgba(' + base + ',' + (.16 * f) + ')'; ctx.beginPath(); ctx.arc(w.x, w.y, w.r + 8, 0, 6.283); ctx.stroke();
    }
    ctx.lineWidth = 1;
    // points; the ones a ring has just woken carry a soft halo (one cached sprite, no shadowBlur)
    if (glowFor !== base) {
      glowFor = base; glow = document.createElement('canvas'); glow.width = glow.height = 48;
      const g = glow.getContext('2d'), gr = g.createRadialGradient(24, 24, 0, 24, 24, 24);
      gr.addColorStop(0, 'rgba(' + base + ',.55)'); gr.addColorStop(.35, 'rgba(' + base + ',.16)'); gr.addColorStop(1, 'rgba(' + base + ',0)');
      g.fillStyle = gr; g.fillRect(0, 0, 48, 48);
    }
    for (const n of nodes) { if (n.e < .3) continue; ctx.globalAlpha = Math.min(1, gain * att(n.x) * n.e * (L ? .7 : 1)); const s = n.hub ? 46 : 30; ctx.drawImage(glow, n.x - s / 2, n.y - s / 2, s, s); }
    ctx.globalAlpha = 1;
    for (const n of nodes) {
      const tw = .5 + .5 * Math.sin(t * 1.7 + n.ph * 3), a = gain * att(n.x) * Math.min(1, .22 + .3 * tw + .75 * n.e), r = (n.hub ? 2 : 1.25) + n.e * .9;
      ctx.fillStyle = 'rgba(' + (n.e > .5 ? hot : base) + ',' + a + ')'; ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, 6.283); ctx.fill();
      if (n.hub && n.e > .12) { ctx.strokeStyle = 'rgba(' + cy + ',' + (a * .55 * n.e) + ')'; ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(n.x, n.y, 5 + (1 - n.e) * 11, 0, 6.283); ctx.stroke(); }
    }
    // travelling points of light
    ctx.lineWidth = 1.8;
    for (const p of pulses) {
      const x = p.from.x + (p.to.x - p.from.x) * p.p, y = p.from.y + (p.to.y - p.from.y) * p.p, d = Math.hypot(p.to.x - p.from.x, p.to.y - p.from.y) || 1;
      const ux = (p.to.x - p.from.x) / d, uy = (p.to.y - p.from.y) / d, tail = Math.min(22, d * p.p), a = gain * att(x) * .8;
      ctx.strokeStyle = 'rgba(' + cy + ',' + a * .7 + ')'; ctx.beginPath(); ctx.moveTo(x - ux * tail, y - uy * tail); ctx.lineTo(x, y); ctx.stroke();
      ctx.fillStyle = 'rgba(' + hot + ',' + Math.min(1, a * 1.2) + ')'; ctx.beginPath(); ctx.arc(x, y, 1.9, 0, 6.283); ctx.fill();
    }
    ctx.globalCompositeOperation = 'source-over';
  }
  // One settled frame, for reduced motion.
  function still() { const keep = target; target = .6; nextWave = 0; for (let i = 0; i < 100; i++) step(1 / 30); level = .6; pulses.length = 0; draw(); target = keep; }

  /* ---- where the rings start: the figure beside the message box, or its head in the corner ---- */
  function findOrigin() {
    const m = center.getBoundingClientRect(), cs = getComputedStyle(root);
    let x = 30, y = 26;
    if (body.classList.contains('nv-beside')) {
      const hx = parseFloat(cs.getPropertyValue('--hx')), hy = parseFloat(cs.getPropertyValue('--hy'));
      const fig = (parseFloat(cs.getPropertyValue('--hscale')) || 0) * (parseFloat(cs.getPropertyValue('--stage')) || 0);
      if (hx && hy) { x = hx; y = hy - fig * .17; }
    }
    origin = { x: x - m.left, y: y - m.top };
    layer.style.setProperty('--ox', (origin.x / Math.max(1, W) * 100).toFixed(1) + '%');
    layer.style.setProperty('--oy', (origin.y / Math.max(1, H) * 100).toFixed(1) + '%');
  }
  function from(selector, dy = 0) {
    const n = document.querySelector(selector); if (!n) return null;
    const r = n.getBoundingClientRect(), m = center.getBoundingClientRect();
    return r.width ? { x: r.left - m.left + (dy ? 0 : r.width / 2), y: r.top - m.top + (dy || r.height / 2) } : null;
  }

  /* ---- the state: pondering, streaming, idle ---- */
  let pondering = false, since = 0, raf = 0, last = 0, acc = 0;
  function lastReply() {
    const all = document.querySelectorAll('#messages .nv-thread > .nv-msg');
    const end = all[all.length - 1];
    return end && end.classList.contains('assistant') ? end : null;
  }
  function sync() {
    const working = inChat() && body.classList.contains('nv-working');
    const reply = inChat() ? lastReply() : null;
    const content = reply?.querySelector('.content');
    // Only the reply being written now counts: a job left running further up the chat does not keep the field lit.
    const live = working && !!reply?.querySelector('.nv-work.live');
    const now = live && !(content && content.textContent.trim());
    if (now !== pondering) {
      pondering = now; body.classList.toggle('nv-pondering', now);
      if (now) {
        since = performance.now(); if (W !== Math.round(center.clientWidth) || H !== Math.round(center.clientHeight)) build(); findOrigin();
        if (calm()) still();                                                  // (one settled frame, drawn once)
        if (!calm()) { const s = from('#send'); if (s) wave(s.x, s.y, { v: 640, band: 110 }); nextWave = t + .9; nextSpark = t + .3; }
      } else if (!calm() && level > .05 && content) {
        const p = from('#messages .nv-thread > .nv-msg:last-child .content', 12);
        if (p) wave(p.x, p.y, { r: 820, v: -950, band: 110 });                 // one ring closes on the reply's first line
      }
    }
    target = pondering ? 1 : live ? .3 : 0;
    if (calm()) {
      layer.toggleAttribute('data-on', pondering);
      return;
    }
    if (target > 0 || level > .004) start();
  }
  // The longer it thinks, the calmer the field (coding jobs can run for minutes).
  function ponderTarget() { const s = (performance.now() - since) / 1000; return s < 8 ? 1 : s < 20 ? 1 - .4 * (s - 8) / 12 : s < 60 ? .6 - .25 * (s - 20) / 40 : .35; }
  function start() { if (!raf && !document.hidden) { last = performance.now(); raf = requestAnimationFrame(frame); } }
  function frame(now) {
    raf = 0;
    const dt = Math.min(.1, (now - last) / 1000); last = now;
    if (pondering) target = ponderTarget();
    if (!inChat() || calm()) target = 0;
    step(dt);
    layer.toggleAttribute('data-on', level > .004);
    acc += dt; if (acc >= 1 / 31) { acc = 0; draw(); }                    // drawn at about 30 frames a second
    if (level > .004 || target > 0) raf = requestAnimationFrame(frame);
    else draw();
  }

  let queued = 0;
  const soon = () => { if (!queued) queued = requestAnimationFrame(() => { queued = 0; sync(); }); };
  new MutationObserver(soon).observe(body, { attributes: true, attributeFilter: ['class'] });
  new MutationObserver(() => { if (calm() && pondering) still(); else if (level > .004) draw(); }).observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  const box = document.getElementById('messages');
  if (box) new MutationObserver(soon).observe(box, { childList: true, subtree: true, characterData: true });
  // Made again once the size has held for a moment, not on every step of the sidebar or a panel sliding in.
  let settle = 0;
  new ResizeObserver(() => { clearTimeout(settle); settle = setTimeout(() => { build(); findOrigin(); if (!calm()) draw(); }, 120); }).observe(center);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) sync(); });
  reduced.addEventListener?.('change', sync);
  build(); sync();
  window.NovaThink = { sync, get level() { return level; }, get pondering() { return pondering; } };
})();
