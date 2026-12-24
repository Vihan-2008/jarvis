/* The look its owner chose (jcc/customise.py), put on before anything is shown: the colour, the size of the text, the
   spacing and how much moves. Loaded by the app window before nova.js, and by the Chat bar.

   Only a hue is chosen, never a colour: the lightness and the strength of every colour stay as the style sheet has them
   (OKLCH), so whatever is picked reads as well as the standard look does, by night and by day. The standard look is the
   style sheet itself: nothing is set for it. */
window.NovaTones = (() => {
  'use strict';
  const HUES = { teal: 190, green: 150, gold: 90, amber: 62, coral: 30, pink: 355, violet: 300 };
  const SIZES = { smaller: 0.92, standard: 1, larger: 1.12, largest: 1.25 };
  // The room (its surfaces and its words) and the light in it. Listening and thinking keep colours of their own: they say something.
  const ROOM = ['--bg', '--bg-2', '--surface', '--surface-2', '--surface-3', '--ink', '--ink-2', '--ink-3', '--space'], LIGHT = ['--h-idle', '--h-speaking', '--h-code'];
  const hueOf = colour => colour === 'standard' || colour === undefined || colour === '' ? null : colour in HUES ? HUES[colour] : Number(colour) >= 0 && Number(colour) < 360 ? Number(colour) : null;

  /* ---- colour: sRGB and OKLCH ---- */
  const linear = v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4, gamma = v => v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055;
  const parse = hex => { const m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(hex).trim()); if (!m) return null; const h = m[1].length === 3 ? [...m[1]].map(c => c + c).join('') : m[1]; return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) / 255); };
  function lch(hex) {
    const [r, g, b] = parse(hex).map(linear);
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b), s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
    return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, Math.hypot(A, B), (Math.atan2(B, A) * 180 / Math.PI + 360) % 360];
  }
  function rgb(L, C, H) {
    const a = C * Math.cos(H * Math.PI / 180), b = C * Math.sin(H * Math.PI / 180);
    const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
    return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s];
  }
  // A colour a screen cannot show is made paler until it can.
  function hex(L, C, H) {
    let out = rgb(L, C, H);
    for (let i = 0; i < 60 && out.some(v => v < -0.0005 || v > 1.0005); i++) { C *= 0.94; out = rgb(L, C, H); }
    return '#' + out.map(v => Math.round(gamma(Math.max(0, Math.min(1, v))) * 255).toString(16).padStart(2, '0')).join('');
  }
  const shine = colour => { const [r, g, b] = parse(colour).map(linear); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  function contrast(a, b) { const x = shine(a), y = shine(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }

  /* The same colours at another hue. `has` is what the style sheet has: {'--bg': '#0a0e1c', ...}. */
  function turned(has, hue) {
    const out = {};
    for (const name of [...ROOM, ...LIGHT]) {
      const from = name === '--h-code' ? has['--h-idle'] : has[name]; if (!parse(from || '')) continue;
      const [L, C] = lch(from); out[name] = hex(L, LIGHT.includes(name) ? C : C * 0.72, hue);      // (large dark surfaces look stronger in any hue but blue)
    }
    // The light is read as words and lies under them: it is moved away from the surfaces until both are easy to read.
    const day = shine(out['--surface'] || has['--surface']) > 0.4;
    for (const name of LIGHT) {
      if (!out[name]) continue;
      let [L, C] = lch(name === '--h-code' ? has['--h-idle'] : has[name]);
      const enough = () => ['--bg', '--surface', '--surface-2'].every(one => !out[one] || contrast(out[name], out[one]) >= 4.6) && (!parse(has['--accent-ink'] || '') || contrast(out[name], has['--accent-ink']) >= 4.6);
      for (let i = 0; i < 40 && !enough(); i++) { L += day ? -0.01 : 0.01; out[name] = hex(L, C, hue); }
    }
    return out;
  }

  /* ---- the size of the text: every size in the style sheets, times one number ---- */
  const TIMES = 'var(--text-size,1)', PX = /(^|[^\w.-])(\d*\.?\d+)px(?=$|[\s/,)])/;
  const sized = value => /^\d*\.?\d+px$/.test(value.trim()) ? 'calc(' + value.trim() + '*' + TIMES + ')' : /^(?:clamp|min|max|calc)\(/.test(value.trim()) && value.includes('px') && !value.includes('--text-size') ? 'calc(' + value.trim() + '*' + TIMES + ')' : '';
  const seen = new WeakSet();
  function scale(rules) {
    for (const rule of rules) {
      const style = rule.style;
      if (style && !seen.has(rule)) {
        seen.add(rule);
        const size = style.getPropertyValue('font-size'), whole = size ? '' : style.getPropertyValue('font');
        if (size && sized(size)) style.setProperty('font-size', sized(size), style.getPropertyPriority('font-size'));
        else if (whole && PX.test(whole) && !whole.includes('--text-size')) style.setProperty('font', whole.replace(PX, (all, before, n) => before + 'calc(' + n + 'px*' + TIMES + ')'), style.getPropertyPriority('font'));
      }
      if (rule.cssRules) scale(rule.cssRules);
    }
  }
  function textSize(root, size) {
    const by = SIZES[size] || 1;
    if (by === 1) { root.style.removeProperty('--text-size'); return; }
    for (const sheet of document.styleSheets) { if (/\/vendor\//.test(sheet.href || '')) continue; try { scale(sheet.cssRules); } catch {} }
    root.style.setProperty('--text-size', String(by));
  }

  /* ---- all of it, on this page ---- */
  let now = {}, on = '';
  function colours(root = document.documentElement) {
    const as = (now.colour || 'standard') + (root.dataset.theme || ''); if (as === on || (!on && hueOf(now.colour) === null)) return;      // (set once: the light fades from one colour to the next)
    on = as;
    for (const name of [...ROOM, ...LIGHT]) root.style.removeProperty(name);
    const hue = hueOf(now.colour); if (hue === null) return;
    const style = getComputedStyle(root), has = {};
    for (const name of [...ROOM, ...LIGHT, '--accent-ink']) has[name] = style.getPropertyValue(name).trim();
    for (const [name, value] of Object.entries(turned(has, hue))) root.style.setProperty(name, value);
  }
  function apply(values, bar = false) {
    const root = document.documentElement; now = values || {};
    colours(root);
    if (bar) return;
    textSize(root, now.text);
    if (now.spacing && now.spacing !== 'standard') root.dataset.spacing = now.spacing; else delete root.dataset.spacing;
  }
  // By day and by night the style sheet has other colours: the chosen hue is put on those.
  if (typeof MutationObserver === 'function' && typeof document === 'object') new MutationObserver(() => colours()).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  return { HUES, SIZES, hueOf, turned, contrast, lch, hex, sized, apply };
})();
if (typeof PREFS === 'object' && PREFS?.custom) window.NovaTones.apply(PREFS.custom, !document.getElementById('messages'));
