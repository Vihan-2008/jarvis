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
  return motion;
})();
