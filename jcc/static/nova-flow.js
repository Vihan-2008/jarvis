/* How a conversation moves: an answer flows in word by word at an even pace, whatever lumps it arrives in, each word
   fading in where it stands. The view glides after it, what you send rises out of the message box, and only what changed is
   drawn again.

   write(key, {node, text, over, html, moved, done})
                       all of an answer so far; it is let onto the page evenly. html(cut, whole) turns text into html, moved()
                       is called when the page grew, done() when the last word of a finished answer (over) stands.
   adopt(key, node)    the row was drawn again while its answer comes in: the text on the page takes the place of `node`.
   paint(node, html)   put new html into a reply. Paragraphs that did not change stay as they are, so a long reply costs
                       no more to write than a short one, a selection in it is kept, and code blocks do not flicker.
   steps(list, html)   the same for a job's steps: only a step that is new comes in.
   glide(box)          follow the end of the conversation smoothly. Scrolling, touching or typing takes over at once.
   sent(node, box)     the message just sent rises from the message box.

   The words fade in with highlights (CSS.highlights), which add nothing to the page itself. Where the
   browser has none, or with reduced motion, quiet or lite, the words are simply there. */
window.NovaFlow = (() => {
  'use strict';
  const body = document.body, reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const calm = () => reduced.matches || ['quiet', 'orb-still', 'nv-lite'].some(name => body.classList.contains(name));

  /* ---- draw only what changed ---- */
  const sheet = document.createElement('template');
  function patch(node, html) {
    sheet.innerHTML = html;
    const next = [...sheet.content.childNodes]; let same = 0;
    while (same < next.length && same < node.childNodes.length && node.childNodes[same].isEqualNode(next[same])) same++;
    while (node.childNodes.length > same) node.lastChild.remove();
    for (let i = same; i < next.length; i++) node.append(next[i]);
  }

  /* ---- new words, fading in ---- */
  const PACE = { base: 55, behind: 0.5, gather: 0.2, fade: 280 };      // letters a second at the least; seconds to catch up in; seconds in which the pace changes; ms a word takes
  const BANDS = 12, LIFE = PACE.fade, SPREAD = 200, canLight = typeof Highlight === 'function' && !!window.CSS?.highlights;
  const bands = canLight ? Array.from({ length: BANDS }, (_, i) => { const h = new Highlight(); CSS.highlights.set('nv-new-' + i, h); return h; }) : [];
  const replies = new Map();                 // reply -> { length, words: [{ from, to, at, range, band }] }
  let frame = 0;
  const drop = word => { if (word.band >= 0) bands[word.band].delete(word.range); word.band = -1; };
  function place(node, words) {              // the words' places in the page, found again after each drawing
    const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT); let at = 0, i = 0, text, open = null;
    for (const word of words) { drop(word); word.range = null; }
    while ((i < words.length || open) && (text = walk.nextNode())) {
      const end = at + text.data.length;
      // (a word can go on in the next piece of text: a bold one and the comma after it)
      if (open) { open.range.setEnd(text, Math.min(text.data.length, open.to - at)); if (open.to <= end) open = null; }
      while (i < words.length && words[i].from < end) {
        const word = words[i++], range = document.createRange();
        range.setStart(text, Math.max(0, word.from - at)); range.setEnd(text, Math.min(text.data.length, word.to - at)); word.range = range;
        if (word.to > end) open = word;
      }
      at = end;
    }
  }
  function light() {
    frame = 0; const now = performance.now();
    for (const [node, reply] of replies) {
      if (!node.isConnected) { reply.words.forEach(drop); replies.delete(node); continue; }
      reply.words = reply.words.filter(word => {
        const age = now - word.at, band = age < 0 ? 0 : Math.floor(age / LIFE * BANDS);
        if (band >= BANDS || !word.range) { drop(word); return false; }
        if (band !== word.band) { drop(word); word.band = band; bands[band].add(word.range); }
        return true;
      });
    }
    if ([...replies.values()].some(reply => reply.words.length)) frame = requestAnimationFrame(light);
  }
  // What stands in a frame of its own (code, a table, a picture) comes in softly too. It is drawn anew while it grows, so
  // each new drawing goes on where the last one was.
  function frames(node, reply, now) {
    [...node.children].forEach((part, i) => {
      if (/^(P|UL|OL|H\d|HR|BLOCKQUOTE)$/.test(part.tagName)) return;
      const age = now - (reply.boxes[i] ??= now);
      if (age < LIFE && !part.getAnimations?.().length) { const come = part.animate?.([{ opacity: 0 }, { opacity: 1 }], { duration: LIFE, easing: 'ease-out' }); if (come) come.currentTime = age; }
    });
  }
  function paint(node, html) {
    if (!canLight || calm() || document.hidden) { patch(node, html); const reply = replies.get(node); if (reply) { reply.words.forEach(drop); replies.delete(node); } return; }
    const reply = replies.get(node) || { length: node.textContent.length, words: [], boxes: [...node.children].map(() => -LIFE) };
    patch(node, html);
    const text = node.textContent, now = performance.now();
    if (text.length > reply.length) {
      const fresh = [...text.slice(reply.length).matchAll(/\S+\s*/g)].slice(-80), gap = Math.min(26, SPREAD / (fresh.length || 1));
      fresh.forEach((m, i) => reply.words.push({ from: reply.length + m.index, to: reply.length + m.index + m[0].length, at: now + i * gap, range: null, band: -1 }));
    } else reply.words = reply.words.filter(word => word.to <= text.length || (drop(word), false));
    reply.length = text.length; replies.set(node, reply);
    place(node, reply.words); frames(node, reply, now);
    if (frame) cancelAnimationFrame(frame);
    light();
  }

  /* ---- the pace of an answer ---- */
  // `front` runs ahead evenly, `shown` is the end of the last whole word behind it. The last word may still be growing, so
  // it waits for a space, or for the end.
  const begin = (there, at) => ({ front: there, speed: 0, at, shown: there });
  function move(f, text, over, now) {
    const dt = Math.min(0.05, Math.max(0, (now - f.at) / 1000)), had = Math.min(f.shown, text.length), from = Math.min(f.front, text.length), waits = text.length - from;
    const want = waits > 0 ? Math.max(PACE.base, waits / PACE.behind) : 0;
    const speed = f.speed + (want - f.speed) * (1 - Math.exp(-dt / PACE.gather)), front = Math.min(text.length, from + speed * dt);
    let shown = Math.floor(front);
    if (!(over && front >= text.length)) while (shown > had && !(/\s/.test(text[shown] ?? '') && /\S/.test(text[shown - 1]))) shown--;
    return { front, speed, at: now, shown };
  }
  // The end of a text that breaks off anywhere: no marks are seen before their other half has come.
  function mend(text) {
    if ((text.match(/^[ \t]*```/gm)?.length ?? 0) % 2) return text;
    const start = text.lastIndexOf('\n') + 1;
    let line = text.slice(start).replace(/!\[[^\]\n]*(?:\]\([^)\s]*)?$/, '').replace(/\[([^\]\n]+)\]\([^)\s]*$/, '$1').replace(/\[{1,2}([^\[\]\n]*)\]?$/, '$1');
    for (const mark of ['`', '**', '~~']) if ((line.split(mark).length - 1) % 2) line = line.trimEnd().endsWith(mark) ? line.trimEnd().slice(0, -mark.length) : line.trimEnd() + mark;
    return text.slice(0, start) + line;
  }
  const runs = new Map(); let beat = 0;
  const rested = run => run.f.front >= run.text.length && (!run.over || run.f.shown >= run.text.length);
  function show(run, whole) {
    paint(run.node, whole ? run.html(run.text, true) : run.html(mend(run.text.slice(0, run.f.shown)), false));
    run.drawn = run.f.shown; run.moved?.();
  }
  function finish(key, run) { runs.delete(key); run.node.classList.remove('nv-rests'); show(run, true); run.done?.(); }
  function tick(now) {
    beat = 0; let going = false;
    for (const [key, run] of runs) {
      if (!run.node.isConnected) { runs.delete(key); continue; }
      run.f = move(run.f, run.text, run.over, now);
      if (run.over && rested(run)) { finish(key, run); continue; }
      if (run.f.shown !== run.drawn) show(run, false);
      const rests = rested(run); run.node.classList.toggle('nv-rests', rests);
      going ||= !rests;
    }
    if (going) beat = requestAnimationFrame(tick);
  }
  function write(key, { node, text, over = false, from = 0, html, moved, done }) {
    const now = performance.now(); let run = runs.get(key);
    if (!run) { run = { f: begin(Math.min(from, text.length), now), text, over, drawn: -1 }; runs.set(key, run); }
    else if (!text.startsWith(run.text.slice(0, run.f.shown))) {      // (it was written differently after all: on from where the two part)
      let same = 0; while (same < run.f.shown && text[same] === run.text[same]) same++;
      while (same > 0 && !/\s/.test(text[same - 1])) same--;
      run.f.shown = run.f.front = same;
    }
    if (rested(run) || !beat) run.f.at = now;                          // (a pause is not made up for)
    Object.assign(run, { node, text, over, html, moved, done });
    if (calm() || document.hidden) { run.f.front = run.f.shown = text.length; if (over) finish(key, run); else show(run, false); return; }
    if (!beat) beat = requestAnimationFrame(tick);
  }
  function adopt(key, node) { const run = runs.get(key); if (!run || !node || node === run.node) return !!run; node.replaceWith(run.node); return true; }
  // Nobody looks: everything there is stands at once, and nothing is caught up with later.
  document.addEventListener?.('visibilitychange', () => { if (document.hidden) for (const [key, run] of [...runs]) { run.f.front = run.f.shown = run.text.length; if (run.over) finish(key, run); else show(run, false); } });

  /* ---- a job's steps ---- */
  function steps(list, html) {
    const had = list.children.length; patch(list, html);
    // (Drawn again for another reason than a new step: nothing comes in twice.)
    [...list.children].forEach((step, i) => { if (i < had) step.classList.add('nv-still'); });
  }

  /* ---- the view follows ---- */
  let going = null;
  const stop = () => { if (going) cancelAnimationFrame(going.id); going = null; };
  for (const what of ['wheel', 'touchstart', 'pointerdown', 'keydown']) addEventListener(what, stop, { passive: true, capture: true });
  function glide(box) {
    const end = () => box.scrollHeight - box.clientHeight;
    if (calm() || document.hidden || end() - box.scrollTop > box.clientHeight * 1.5) { stop(); box.scrollTop = end(); return; }
    if (going?.box === box || end() - box.scrollTop < 1) return;
    stop();
    // A spring that settles in 0.4 seconds and does not go past its end. It keeps its speed when the end moves on.
    const run = going = { box, id: 0, at: box.scrollTop, speed: 0, last: performance.now() }, w = 2 * Math.PI / 0.4;
    const step = now => {
      if (going !== run) return;
      const t = Math.min(50, Math.max(0, now - run.last)) / 1000, off = run.at - end(), b = run.speed + w * off, e = Math.exp(-w * t); run.last = now;
      const left = (off + b * t) * e; run.speed = (b - w * (off + b * t)) * e; run.at = end() + left;
      if (Math.abs(left) < 0.6 && Math.abs(run.speed) < 12) { box.scrollTop = end(); going = null; return; }
      box.scrollTop = run.at; run.id = requestAnimationFrame(step);
    };
    run.id = requestAnimationFrame(step);
  }

  /* ---- what you send ---- */
  function sent(node, box) {
    if (calm() || !node.animate) return;
    const from = Math.min(150, Math.max(24, box.getBoundingClientRect().bottom - node.getBoundingClientRect().top));
    node.animate([{ transform: 'translateY(' + from + 'px) scale(.97)', opacity: 0 }, { opacity: 1, offset: 0.35 }, { transform: 'none', opacity: 1 }],
      { duration: 520, easing: window.NovaMotion?.pop || 'cubic-bezier(.2,.9,.25,1)' });
  }
  return { PACE, mend, paint, write, adopt, drop: key => runs.delete(key), writing: key => runs.has(key), steps, glide, sent, stop, get gliding() { return !!going; } };
})();
