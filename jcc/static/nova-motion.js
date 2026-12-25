/* How the window moves: two springs, written once in nova.css (--ease and --pop), and every button giving a little under
   the finger the moment it is pressed.

   --ease  a spring that settles without going past its end. Whatever slides, opens, closes or changes size.
   --pop   a spring that goes a touch past its end and comes back. What arrives once: a message sent, a button let go.

   Both start from rest, so nothing jumps off. A movement that is turned round half way carries on from where it is. */
window.NovaMotion = (() => {
  'use strict';
  const root = document.documentElement, reduced = matchMedia('(prefers-reduced-motion: reduce)'), known = {};
  // (Read once: the curves are the same as long as the window is open.)
  const read = name => known[name] ??= getComputedStyle(root).getPropertyValue(name).trim();
  const spring = (name, plain) => { const curve = read(name); return curve && CSS.supports('transition-timing-function', curve) ? curve : plain; };
  const time = (name, plain) => { const t = read(name); return t ? parseFloat(t) * (t.endsWith('ms') ? 1 : 1000) : plain; };
  const motion = {
    get ease() { return spring('--ease', 'cubic-bezier(.22,1,.36,1)'); },
    get pop() { return spring('--pop', 'cubic-bezier(.2,.9,.25,1)'); },
    time, calm: () => reduced.matches || document.body.classList.contains('quiet'),
  };

  /* ---- pressing ---- */
  const PRESSED = 'button, [role="button"], a.plain, a.primary, summary';
  // Its edges come in by about the same distance whatever its size, so a wide row does not lurch and an icon is felt.
  const depth = box => Math.max(0.9, 1 - 5 / Math.max(box.width, box.height, 1));
  let held = null;
  const now = node => { const s = parseFloat(getComputedStyle(node).scale); return Number.isFinite(s) ? s : 1; };
  function press(event) {
    if (event.button || !event.isPrimary || motion.calm()) return;
    const node = event.target.closest?.(PRESSED);
    if (!node || !node.animate || node.disabled || node.getAttribute('aria-disabled') === 'true') return;
    letGo();
    const from = now(node), to = depth(node.getBoundingClientRect());
    held?.move.cancel();
    held = { node, to, move: node.animate([{ scale: from }, { scale: to }], { duration: 90, easing: 'cubic-bezier(.2,0,.2,1)', fill: 'forwards' }) };
  }
  function letGo() {
    if (!held) return;
    const { node, to, move } = held, from = now(node); held = null; move.cancel();
    // A quick tap is let go before it has gone all the way in: it still goes there first, so that it is seen.
    const frames = from > to + 0.004 ? [{ scale: from, easing: 'ease-out' }, { scale: to, offset: 0.12, easing: motion.pop }, { scale: 1 }] : [{ scale: from, easing: motion.pop }, { scale: 1 }];
    if (node.isConnected) node.animate(frames, { duration: time('--mid', 420) });
  }
  addEventListener('pointerdown', press, { capture: true, passive: true });
  for (const what of ['pointerup', 'pointercancel', 'dragstart', 'blur']) addEventListener(what, letGo, { capture: true, passive: true });

  /* ---- a list that is drawn again ---- */
  /* Call it before, and what it gives back after: what was on screen glides from where it was, even half way through an earlier
     glide, and what is new fades in. What cannot be seen is left alone. */
  motion.reorder = (box, wanted, name) => {
    if (motion.calm() || document.hidden || document.body.classList.contains('nv-lite')) return null;
    const lines = () => [...box.querySelectorAll(wanted)], seen = place => place.bottom > 0 && place.top < innerHeight && place.height > 0;
    if (!lines()[0]?.checkVisibility?.({ visibilityProperty: true, opacityProperty: true })) return null;
    const old = new Map(lines().map(node => [name(node), node.getBoundingClientRect().top]));
    return () => {
      const moves = [];
      for (const node of lines()) {
        const place = node.getBoundingClientRect(), was = old.get(name(node));
        if (was === undefined ? seen(place) : Math.abs(was - place.top) > 0.5 && (seen(place) || (was > 0 && was < innerHeight))) moves.push([node, was === undefined ? null : was - place.top]);
      }
      if (moves.length > 80) return;
      for (const [node, by] of moves) {
        if (by === null) node.animate([{ opacity: 0, translate: '0 -6px' }, { opacity: 1, translate: '0 0' }], { duration: time('--mid', 420), easing: motion.ease });
        else node.animate([{ translate: '0 ' + Math.max(-innerHeight, Math.min(innerHeight, by)) + 'px' }, { translate: '0 0' }], { duration: time('--mid', 420), easing: motion.ease });
      }
    };
  };

  /* ---- practice ---- */
  // Each kind of gradient is drawn once while nothing else is going on, one after the other and too faint to see (see
  // .nv-practice in nova.css), so that the first message does not wait for the graphics card.
  const PIECES = [
    '<div class="box"></div>',
    '<details class="nv-work live nv-pending" open><summary><i class="nv-core"><svg viewBox="0 0 22 22"><circle class="r1" cx="11" cy="11" r="9.2"/><circle class="r2" cx="11" cy="11" r="5.3"/><circle class="d" cx="11" cy="11" r="2"/></svg></i><b>Thinking</b><i class="nv-trace"></i></summary></details>',
    '<div class="nt-veil" style="opacity:1;position:absolute;inset:0"></div>',
    '<div class="nt-sheet" style="opacity:1;position:absolute;inset:0"></div><div class="nt-edge" style="opacity:1;position:absolute;inset:0"></div>',
    '<div class="words"><p>Words <b>in</b> <code>every</code> weight</p><p>that come in lit</p><table><tr><th>One</th><td>Two</td></tr></table></div>',
  ];
  let typed = 0;
  function practise(left) {
    const body = document.body;
    if (!left.length || body.classList.contains('nv-working') || motion.calm()) return;
    if (document.hidden || performance.now() - typed < 1500) { setTimeout(practise, 1000, left); return; }     // (never while somebody types)
    const stage = document.createElement('div');
    stage.className = 'nv-practice'; stage.setAttribute('aria-hidden', 'true'); stage.inert = true; stage.innerHTML = left[0]; body.append(stage);
    setTimeout(() => { stage.remove(); setTimeout(practise, 150, left.slice(1)); }, 350);
  }
  addEventListener('keydown', () => { typed = performance.now(); }, { capture: true, passive: true });
  addEventListener('load', () => setTimeout(practise, 2000, PIECES));
  return motion;
})();
