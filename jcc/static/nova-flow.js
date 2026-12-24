/* How a conversation moves: new words come in lit and settle into ink, the view glides after them, what you send rises
   out of the message box, and only what changed is drawn again.

   paint(node, html)   put new html into a reply. Paragraphs that did not change stay as they are, so a long reply costs
                       no more to write than a short one, a selection in it is kept, and code blocks do not flicker.
   steps(list, html)   the same for a job's steps: only a step that is new comes in.
   glide(box)          follow the end of the conversation smoothly. Scrolling, touching or typing takes over at once.
   sent(node, box)     the message just sent rises from the message box.

   The light on new words is painted with highlights (CSS.highlights), which add nothing to the page itself. Where the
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

  /* ---- new words, lit ---- */
  const BANDS = 5, LIFE = 420, SPREAD = 200, canLight = typeof Highlight === 'function' && !!window.CSS?.highlights;
  const bands = canLight ? Array.from({ length: BANDS }, (_, i) => { const h = new Highlight(); CSS.highlights.set('nv-new-' + i, h); return h; }) : [];
  const replies = new Map();                 // reply -> { length, words: [{ from, to, at, range, band }] }
  let frame = 0;
  const drop = word => { if (word.band >= 0) bands[word.band].delete(word.range); word.band = -1; };
  function place(node, words) {              // the words' places in the page, found again after each drawing
    const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT); let at = 0, i = 0, text;
    for (const word of words) drop(word);
    while (i < words.length && (text = walk.nextNode())) {
      const end = at + text.data.length;
      while (i < words.length && words[i].from < end) {
        const word = words[i++], range = document.createRange();
        range.setStart(text, Math.max(0, word.from - at)); range.setEnd(text, Math.min(text.data.length, word.to - at)); word.range = range;
      }
      at = end;
    }
    for (; i < words.length; i++) words[i].range = null;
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
  function paint(node, html) {
    if (!canLight || calm() || document.hidden) { patch(node, html); const reply = replies.get(node); if (reply) { reply.words.forEach(drop); replies.delete(node); } return; }
    const reply = replies.get(node) || { length: node.textContent.length, words: [] };
    patch(node, html);
    const text = node.textContent, now = performance.now();
    if (text.length > reply.length) {
      const fresh = [...text.slice(reply.length).matchAll(/\s*\S+\s*/g)].slice(-80), gap = Math.min(26, SPREAD / (fresh.length || 1));
      fresh.forEach((m, i) => reply.words.push({ from: reply.length + m.index, to: reply.length + m.index + m[0].length, at: now + i * gap, range: null, band: -1 }));
    } else reply.words = reply.words.filter(word => word.to <= text.length || (drop(word), false));
    reply.length = text.length; replies.set(node, reply);
    place(node, reply.words);
    if (frame) cancelAnimationFrame(frame);
    light();
  }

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
    const run = going = { box, id: 0, at: box.scrollTop, last: performance.now() };
    const step = now => {
      if (going !== run) return;
      const left = end() - run.at; run.at += left * (1 - Math.exp(-Math.min(50, Math.max(0, now - run.last)) / 80)); run.last = now;
      if (left < 0.6) { box.scrollTop = end(); going = null; return; }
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
  return { paint, steps, glide, sent, stop, get gliding() { return !!going; } };
})();
