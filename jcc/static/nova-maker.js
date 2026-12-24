/* The hologram maker: its owner chooses a shape, what it is made of, its colours, light and movement, and sees it live.
   The page lies over the whole window with the real hologram on it (as setup does). What comes out is a name and eleven
   numbers (jcc/holomaker.py), drawn by holo/own.js; there is no code in a hologram anywhere, so none can be brought in. */
'use strict';
(() => {
  const root = document.documentElement, body = document.body, esc = text => String(text).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
  const PICK = {
    shape: ['Shape', ['Orb', 'Cube', 'Crystal', 'Ring', 'Knot', 'Flower', 'Shell']], made: ['Made of', ['Metal', 'Glass', 'Pearl', 'Threads', 'Sparks']],
    around: ['Around it', ['Nothing', 'Rings', 'Moons', 'Dust']], move: ['Movement', ['Float', 'Turn', 'Breathe', 'Flow']],
  };
  const SLIDE = { hue: 'Main colour', hue2: 'Second colour', vivid: 'Colour strength', glow: 'Glow', ripple: 'Ripples', twist: 'Twist', speed: 'Speed' };
  const PARTS = [['Form', ['shape', 'made', 'around']], ['Colour and light', ['hue', 'hue2', 'vivid', 'glow']], ['Surface', ['ripple', 'twist']], ['Movement', ['move', 'speed']]];
  const START = [
    ['Aurora', { shape: 0, made: 2, around: 1, move: 0, hue: 265, hue2: 190, vivid: 62, glow: 45, ripple: 12, twist: 0, speed: 35 }],
    ['Copper ring', { shape: 3, made: 0, around: 0, move: 0, hue: 50, hue2: 38, vivid: 55, glow: 30, ripple: 0, twist: 0, speed: 40 }],
    ['Ice crystal', { shape: 2, made: 1, around: 3, move: 1, hue: 200, hue2: 230, vivid: 50, glow: 50, ripple: 0, twist: 0, speed: 30 }],
    ['Ember', { shape: 5, made: 4, around: 0, move: 2, hue: 48, hue2: 18, vivid: 85, glow: 65, ripple: 10, twist: 15, speed: 45 }],
    ['Silk knot', { shape: 4, made: 3, around: 0, move: 1, hue: 320, hue2: 250, vivid: 75, glow: 40, ripple: 0, twist: 0, speed: 35 }],
    ['Moonlit', { shape: 0, made: 0, around: 2, move: 0, hue: 215, hue2: 260, vivid: 30, glow: 35, ripple: 0, twist: 0, speed: 40 }],
  ];
  const STATES = [['idle', 'Resting'], ['listening', 'Listening'], ['thinking', 'Thinking'], ['speaking', 'Speaking']];
  const LIMIT = 24;
  let layer = null, now = null, was = '', edits = null, asleep = [], beat = 0, changed = 0, busy = false;
  const core = () => window.NovaCore, N = () => window.Nova, same = () => JSON.stringify([now, layer.querySelector('[data-name]').value.trim()]) === was;

  // A name nobody has to think of first: "My hologram", then "My hologram 2".
  function fresh() {
    const taken = new Set(core().own.map(one => one.name.toLowerCase())); let name = 'My hologram';
    for (let i = 2; taken.has(name.toLowerCase()); i++) name = 'My hologram ' + i;
    return name;
  }
  // Colours that go together: the second one is a step away on the wheel, not anywhere.
  function chance() {
    const n = most => Math.floor(Math.random() * (most + 1)), hue = n(359);
    return { shape: n(6), made: n(4), around: Math.random() < 0.45 ? 0 : 1 + n(2), move: n(3), hue, hue2: (hue + [35, 60, 150, 325][n(3)]) % 360, vivid: 45 + n(45), glow: 25 + n(45), ripple: Math.random() < 0.5 ? 0 : n(60), twist: Math.random() < 0.6 ? 0 : n(60), speed: 25 + n(35) };
  }

  /* ---------- in words ---------- */
  // What the words mean here: each only sets some of the numbers. The first that fits each kind is taken; colours may be two.
  const KINDS = {
    shape: [[3, 'ring|donut|doughnut|torus|halo|hoop|bracelet'], [4, 'knot|knotted|pretzel|infinity|tangle'], [5, 'flower|blossom|petals?|lotus|rose|lily|star|starfish'], [6, 'shell|seashell|snail|spiral|nautilus|swirl'], [1, 'cube|box|block|dice|square'], [2, 'crystal|gem|gemstone|diamond|jewel|ruby|emerald|sapphire|amethyst|rock|stone'], [0, 'orb|ball|sphere|globe|planet|bubble|round|moon|sun|drop|droplet|marble']],
    made: [[1, 'glass|glassy'], [0, 'metal|metallic'], [2, 'pearl|pearly'], [3, 'threads?|threaded'], [4, 'sparks?|sparkling'],      // (a material that is named goes before one that is only meant)
      [3, 'threads?|threaded|silk|silky|woven|yarn|strings?|wires?|fabric|ribbons?'], [4, 'sparks?|sparkling|sparkly|particles|dots|glitter|glittery|embers?|fire|fiery|flames?|stardust|lava'], [2, 'pearl|pearly|opal|milky|porcelain|iridescent|rainbow|soap|candy|cloudy?'], [0, 'metal|metallic|chrome|steel|iron|copper|bronze|brass|gold|golden|silver|platinum|mercury|mirror|shiny|polished'], [1, 'glass|glassy|clear|see-through|transparent|ice|icy|frozen|frosted|water|bubble|diamond|ruby|emerald|sapphire|amethyst']],
    around: [[0, 'nothing around|no rings|no moons|no dust'], [1, 'rings|orbits?'], [2, 'moons|satellites'], [3, 'dust|dusty|haze|mist|cloud of|asteroids']],
    move: [[1, 'turn|turns|turning|spin|spins|spinning|rotate|rotates|rotating'], [2, 'breathe|breathes|breathing|pulse|pulses|pulsing|heartbeat|beating'], [3, 'flow|flows|flowing|liquid|melting|wavy|waves|water|ocean|sea|lava'], [0, 'float|floats|floating|hover|hovers|hovering|drifting']],
  };
  // (hues on the even wheel, OKLCH, as holo/own.js draws them and the sliders show them: red 27, yellow 103, green 145, blue 258)
  const HUES = [[45, 75, 'fire|fiery|lava|flames?|embers?|volcano'], [50, 355, 'sunset|sunrise|dawn'], [160, 300, 'aurora|northern lights'], [225, 258, 'ocean|sea|water|waves'], [145, 125, 'forest|jungle|leaf|nature'], [290, 335, 'galaxy|nebula|cosmic|space'], [200, 330, 'rainbow|opal|iridescent'],
    [215, 235, 'ice|icy|frozen|frosted|sky'], [50, 40, 'copper|bronze|rust'], [88, 75, 'gold|golden|brass|honey|sun|sunny'], [18, 5, 'ruby|crimson|scarlet|blood'], [158, 170, 'emerald|jade|mint'], [262, 250, 'sapphire'], [308, 325, 'amethyst|lavender|lilac'], [30, 26, 'red'], [58, 45, 'orange|amber|peach'], [103, 90, 'yellow|lemon'], [145, 160, 'green|lime'], [188, 200, 'teal|turquoise'], [205, 220, 'cyan|aqua'], [258, 270, 'blue|navy'], [277, 290, 'indigo'], [303, 315, 'purple|violet'], [328, 315, 'magenta|fuchsia'], [6, 354, 'pink'], [32, 20, 'coral']];
  const HOW = [['vivid', 6, 'white|silver|platinum|grey|gray|colou?rless|chrome|steel|iron|mercury'], ['vivid', 32, 'pale|pastel|soft|muted|faded'], ['vivid', 90, 'vivid|neon|bold|intense|rich|colou?rful|rainbow'], ['glow', 78, 'glow|glows|glowing|bright|neon|radiant|shining|blazing|sun'], ['glow', 12, 'dark|dim|matte|no glow'],
    ['ripple', 0, 'smooth|flat|calm surface'], ['ripple', 55, 'ripples?|rippled|rippling|wavy|waves|bumpy|melting|liquid|lumpy|water'], ['twist', 0, 'straight|untwisted'], ['twist', 60, 'twist|twists|twisted|twisting|wrung'], ['speed', 14, 'slow|slowly|calm|calmly|gentle|gently|peaceful|sleepy|lazy'], ['speed', 80, 'fast|quick|quickly|wild|energetic|lively|excited'], ['speed', 0, 'motionless|standing still|frozen in place']];
  const MORE = { glow: ['brighter|more glow', 'dimmer|darker|less glow'], speed: ['faster|quicker', 'slower|calmer'], ripple: ['more ripples?|bumpier|wavier', 'fewer ripples?|less ripples?|smoother'], twist: ['more twist(?:ed)?', 'less twist(?:ed)?'], vivid: ['more colou?r(?:ful)?|stronger colou?rs?', 'paler|softer|less colou?r(?:ful)?'] };
  const NAMES = [[15, 'red'], [50, 'orange'], [75, 'gold'], [97, 'yellow'], [118, 'green'], [172, 'teal'], [215, 'blue'], [280, 'purple'], [318, 'pink'], [370, 'red']];
  const nameOf = hue => hue < 8 ? 'pink' : NAMES.filter(([from]) => hue >= from).at(-1)?.[1] || 'red';
  const FILL = new Set(('a an the and or but of in on at to for from by with as it its it\'s is are be was i i\'d me my we you your that this these those one some any all there then now just please like looks look looking make makes made making show give create want would could can should have has get let turn into very really quite too so much bit little more less not no without never colou?r color colour coloured colored colours colors shape shaped hologram around about over under inside round thing something kind sort').split(' '));
  const spot = (said, words) => said.match(RegExp('(?:^|[^a-z])(' + words + ')(?=$|[^a-z])'));
  const means = word => HOW.find(([, , words]) => spot(word, words));
  /* The settings `from` with what the words ask for: {to, unknown: words that mean nothing here}, or null when none does. */
  function fromWords(text, from) {
    let said = String(text).toLowerCase().replace(/’/g, "'").replace(/\s+/g, ' ').slice(0, 300); const all = said, to = { ...from }, by = {}; let found = 0; const unused = [];
    // "not shiny", "without moons", "less bright", "more twisted": taken first, so the word after it is not read as a wish for it.
    said = said.replace(/(?:^|(?<=[^a-z]))(not|no|without|never|less|fewer|more)(?: (?:too|so|very|any|as|much|a|the))* ([a-z]+)/g, (whole, how, word) => {
      const at = means(word), round = KINDS.around.slice(1).find(([, words]) => spot(word, words)), up = how === 'more';
      if (round && !up) { by.around = 0; found++; return ' '; }
      if (at && (up || how === 'less' || how === 'fewer')) { by[at[0]] = Math.max(0, Math.min(100, from[at[0]] + ((at[1] >= 40) === up ? 25 : -25))); found++; return ' '; }
      if (at) { by[at[0]] = at[1] >= 40 ? { glow: 12, speed: 14, vivid: 32 }[at[0]] || 0 : 60; found++; return ' '; }
      if (up || /^(glow|colou?r|colou?rful|ripples?)$/.test(word)) return whole;             // (MORE knows these)
      unused.push(how + ' ' + word); return ' ';
    });
    if (KINDS.shape.some(([, words]) => spot(said, words))) Object.assign(to, { around: 0, ripple: 0, twist: 0 });      // (a shape is named: this is a new one, not a change to the last)
    for (const [name, choices] of Object.entries(KINDS)) for (const [value, words] of choices) if (spot(said, words)) { to[name] = value; found++; break; }
    const colours = HUES.map(([a, b, words]) => { const at = spot(said, words); return at && { a, b, at: at.index }; }).filter(Boolean).sort((x, y) => x.at - y.at);
    if (colours.length) { found++; to.hue = colours[0].a; to.hue2 = colours[1] ? colours[1].a : colours[0].b; to.vivid = Math.max(to.vivid, 78); }
    for (const [name, value, words] of HOW) if (spot(said, words) && !(name === 'vivid' && value < 10 && colours.length)) { to[name] = value; found++; }
    for (const [name, [up, down]] of Object.entries(MORE)) { const step = spot(said, up) ? 25 : spot(said, down) ? -25 : 0; if (step) { to[name] = Math.max(0, Math.min(100, from[name] + step)); found++; } }
    Object.assign(to, by); if (!found) return null;
    let rest = said; for (const words of [...Object.values(KINDS).flat().map(one => one[1]), ...HUES.map(one => one[2]), ...HOW.map(one => one[2]), ...Object.values(MORE).flat()]) rest = rest.replace(RegExp('(^|[^a-z])(' + words + ')(?=$|[^a-z])', 'g'), '$1');
    for (const word of rest.match(/[a-z][a-z'-]+/g) || []) if (!FILL.has(word) && !unused.includes(word)) unused.push(word);
    return { to, unknown: unused.filter(word => all.includes(word)).slice(0, 3) };
  }
  // What it is now, in a few words, with the amounts that changed: "Glass ring in teal, with moons, floating. Glow is now 70."
  function words(s, before = s) {
    const one = nameOf(s.hue), two = nameOf(s.hue2), far = Math.abs((s.hue - s.hue2 + 540) % 360 - 180) > 40 && one !== two, moved = ['vivid', 'glow', 'ripple', 'twist', 'speed'].filter(name => s[name] !== before[name]);
    const amounts = moved.map((name, i) => (i ? SLIDE[name].toLowerCase() : SLIDE[name]) + (name === 'ripple' && !i ? ' are now ' : i ? ' ' : ' is now ') + s[name]).join(', ');
    return ['Metal', 'Glass', 'Pearl', 'Thread', 'Spark'][s.made] + ' ' + PICK.shape[1][s.shape].toLowerCase() + ' in ' + (s.vivid < 15 ? 'silver' : one + (far ? ' and ' + two : '')) + (s.around ? ', with ' + PICK.around[1][s.around].toLowerCase() : '') + ', ' + ['floating', 'turning', 'breathing', 'flowing'][s.move] + '.' + (amounts ? ' ' + amounts + '.' : '');
  }

  /* ---------- where the hologram stands ---------- */
  function place() {
    const at = layer?.querySelector('.nv-make-room')?.getBoundingClientRect(); if (!at) return;
    const size = parseFloat(root.style.getPropertyValue('--stage')) || 420, high = at.height - 64, fig = Math.max(90, Math.min(at.width * 0.86, high * 0.94, 620));
    root.style.setProperty('--mk-x', Math.round(at.left + at.width / 2) + 'px'); root.style.setProperty('--mk-y', Math.round(at.top + high / 2) + 'px'); root.style.setProperty('--mk-k', (fig / size).toFixed(3));
  }
  // How it looks while JARVIS listens, thinks or speaks. (Speaking has a made-up voice; nothing is said aloud.)
  function pose(state) {
    clearInterval(beat); beat = 0; core().voice(0);
    if (state) body.dataset.makes = state; else delete body.dataset.makes;           // (set for as long as the page is open: Talk without a microphone would dim it)
    body.classList.toggle('nv-make-moved');                                       // (nova.js reads the state anew when a mark changes)
    if (state === 'speaking' || state === 'listening') {
      const still = body.classList.contains('quiet') || body.classList.contains('orb-still') || matchMedia('(prefers-reduced-motion: reduce)').matches;
      if (still) core().voice(0.5); else beat = setInterval(() => { const t = performance.now() / 1000; core().voice(Math.max(0, 0.42 + 0.4 * Math.sin(t * 7.1) * Math.sin(t * 2.3) + 0.12 * Math.sin(t * 17))); }, 50);
    }
    layer?.querySelectorAll('[data-state]').forEach(b => { const on = b.dataset.state === state; b.classList.toggle('on', on); b.setAttribute('aria-checked', String(on)); b.tabIndex = on ? 0 : -1; });
  }

  /* ---------- the controls ---------- */
  const pick = (name, [label, choices]) => '<div class="nv-make-line"><span id="mk-' + name + '">' + label + '</span><div class="nv-make-picks" role="radiogroup" aria-labelledby="mk-' + name + '" data-pick="' + name + '">' +
    choices.map((choice, i) => '<button type="button" role="radio" data-v="' + i + '">' + choice + '</button>').join('') + '</div></div>';
  const slide = name => '<label class="nv-make-line slides' + (name.startsWith('hue') ? ' hues' : '') + '"><span>' + SLIDE[name] + '</span><input type="range" min="0" max="' + (name.startsWith('hue') ? 359 : 100) + '" step="1" data-slide="' + name + '"></label>';
  function show() {
    layer.querySelectorAll('[data-pick] [data-v]').forEach(b => { const on = +b.dataset.v === now[b.parentNode.dataset.pick]; b.classList.toggle('on', on); b.setAttribute('aria-checked', String(on)); b.tabIndex = on ? 0 : -1; });
    layer.querySelectorAll('[data-slide]').forEach(input => {
      const name = input.dataset.slide, hue = name.startsWith('hue'); input.value = now[name]; input.style.setProperty('--at', now[name] / +input.max);
      if (hue) input.style.setProperty('--hue', now[name]); input.setAttribute('aria-valuetext', hue ? 'Hue ' + now[name] + ' of 359' : now[name] + ' percent');
    });
    core().try(now); changed = performance.now();
  }
  function wrong(said) { const p = layer.querySelector('[data-wrong]'); p.textContent = said; p.hidden = !said; }
  function row(buttons, choose) {
    buttons.forEach((b, i) => { b.onclick = () => choose(b); b.onkeydown = e => {
      const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!by) return;
      e.preventDefault(); const to = buttons[(i + by + buttons.length) % buttons.length]; to.focus(); choose(to); }; });
  }

  /* ---------- opening and closing ---------- */
  // `one`: one of its owner's holograms, to change it. Without: a new one.
  function open(extra, one = null) {
    if (layer) return;
    if (!core()?.ok) return void N().notify('This computer cannot draw holograms live, so one cannot be made here.');
    extra?.dialog?.close?.();
    edits = one; now = { ...(one ? one.settings : START[0][1]) };
    layer = document.createElement('section'); layer.className = 'nv-make-layer'; layer.setAttribute('role', 'dialog'); layer.setAttribute('aria-modal', 'true'); layer.setAttribute('aria-labelledby', 'nv-make-title');
    layer.innerHTML = '<div class="nv-make-room"><div class="nv-segrow" role="radiogroup" aria-label="See it while JARVIS is">' + STATES.map(([id, label]) => '<button type="button" role="radio" data-state="' + id + '">' + label + '</button>').join('') + '</div></div>' +
      '<form class="nv-make-side"><header><h2 id="nv-make-title" tabindex="-1">' + (one ? 'Change ' + esc(one.name) : 'Make a hologram') + '</h2></header><div class="nv-make-all">' +
      '<div class="nv-make-say"><label for="nv-make-say">Describe it</label><div><input type="text" id="nv-make-say" maxlength="200" autocomplete="off" placeholder="A slow glass ring in teal, with moons"><button type="button" class="plain" data-say>Show it</button></div><p role="status" data-said></p></div>' +
      (one ? '' : '<fieldset><legend>Start from</legend><div class="nv-make-picks">' + START.map(([name], i) => '<button type="button" data-start="' + i + '">' + name + '</button>').join('') + '<button type="button" data-chance>Surprise me</button></div></fieldset>') +
      PARTS.map(([title, names]) => '<fieldset><legend>' + title + '</legend>' + names.map(name => PICK[name] ? pick(name, PICK[name]) : slide(name)).join('') + '</fieldset>').join('') +
      '</div><footer><label>Name<input type="text" data-name maxlength="' + LIMIT + '" autocomplete="off" spellcheck="false" aria-describedby="nv-make-wrong"></label><p id="nv-make-wrong" data-wrong role="alert" hidden></p>' +
      '<div class="nv-make-acts"><button type="button" class="plain" data-cancel>Cancel</button><button class="primary" data-save>' + (one ? 'Save changes' : 'Save and use') + '</button></div></footer></form>';
    asleep = [...body.children].filter(n => !n.inert && !n.matches('script,style,dialog,.toast,.nv-toast,#toast,#nv-stage,#nv-tip,#nv-window-buttons')); for (const node of asleep) node.inert = true;
    body.append(layer); body.classList.add('nv-make'); place(); addEventListener('resize', place);
    const all = at => [...layer.querySelectorAll(at)], name = layer.querySelector('[data-name]');
    name.value = one ? one.name : fresh(); name.oninput = () => wrong('');
    all('[data-pick]').forEach(group => row([...group.children], b => { now[group.dataset.pick] = +b.dataset.v; show(); }));
    all('[data-slide]').forEach(input => input.oninput = () => { now[input.dataset.slide] = +input.value; show(); });
    all('[data-start]').forEach(b => b.onclick = () => { now = { ...START[+b.dataset.start][1] }; show(); });
    const chances = layer.querySelector('[data-chance]'); if (chances) chances.onclick = () => { now = chance(); show(); };
    const say = layer.querySelector('#nv-make-say'), told = layer.querySelector('[data-said]');
    const tell = () => {
      if (!say.value.trim()) return say.focus();
      const next = fromWords(say.value, now), before = now; if (next) { now = next.to; show(); }
      const but = next?.unknown.length ? ' I could not use “' + next.unknown.join('”, “') + '”.' : '';
      told.textContent = next ? (JSON.stringify(before) === JSON.stringify(now) ? 'It is like that already: ' : '') + words(now, before) + but : 'None of those words is one I know here. Try a shape, a material and a colour.';
    };
    layer.querySelector('[data-say]').onclick = tell; say.oninput = () => { told.textContent = ''; };
    say.onkeydown = event => { if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); tell(); } };
    row(all('[data-state]'), b => pose(b.dataset.state));
    layer.querySelector('[data-cancel]').onclick = () => leave();
    layer.querySelector('form').onsubmit = event => { event.preventDefault(); event.stopPropagation(); void save(); };
    layer.addEventListener('keydown', event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); void leave(); } });
    pose('idle'); show(); was = JSON.stringify([now, name.value.trim()]);
    layer.querySelector('h2').focus({ preventScroll: true });
  }
  async function leave() {
    if (busy) return;
    if (!same() && !await N().confirmBox({ title: 'Leave without saving?', text: edits ? 'Your changes to ' + edits.name + ' will be lost.' : 'This hologram will be lost.', ok: 'Leave', cancel: 'Keep working', danger: true })) return;
    shut();
  }
  function shut(to = '.nv-own-make') {
    if (!layer) return;
    pose(''); core().try(null); layer.remove(); layer = null; edits = null; body.classList.remove('nv-make', 'nv-make-moved'); removeEventListener('resize', place);
    for (const node of asleep) node.inert = false; asleep = [];
    dispatchEvent(new Event('resize')); N().voiceSettings?.('appearance');            // (back to where it was opened from)
    setTimeout(() => { const at = document.querySelector(to); at?.scrollIntoView({ block: 'center' }); at?.focus({ preventScroll: true }); }, 60);
  }
  async function save() {
    if (busy) return;
    const name = layer.querySelector('[data-name]'), button = layer.querySelector('[data-save]');
    if (!name.value.trim()) { wrong('Give your hologram a name.'); return name.focus(); }
    busy = true; button.disabled = true; button.textContent = 'Saving…'; wrong('');
    try {
      pose('idle');
      // Its picture is taken when it has come to rest in the shape and colours last chosen.
      await new Promise(done => setTimeout(done, Math.max(250, 1300 - (performance.now() - changed))));
      const pictures = core().photo(); if (!pictures) throw Error('The hologram is still getting ready. Try again in a moment.');
      const done = await api('/api/holograms', { action: 'save', id: edits ? edits.id : '', name: name.value, settings: now, pictures });
      core().keep(done.made); N().store.set('nv-hologram', done.hologram.id); core().choose(done.hologram.id);
      busy = false; const changes = !!edits; shut('.nv-holos [aria-checked="true"]'); N().notify(changes ? 'Saved ' + done.hologram.name + '.' : 'Saved. JARVIS now looks like ' + done.hologram.name + '.');
    } catch (error) { wrong(error.message); button.disabled = false; button.textContent = edits ? 'Save changes' : 'Save and use'; }
    busy = false;
  }

  /* ---------- in Settings: what can be done with the chosen one, if its owner made it ---------- */
  function under(slot, grid, extra) {
    const line = document.createElement('div'); line.className = 'nv-make-mine'; slot.prepend(line);
    let gone = null;                                                                 // the one deleted last, which can still be brought back from here
    const draw = () => {
      const one = core().own.find(one => one.id === core().id), tint = document.getElementById('own-tint')?.closest('.nv-own-row'); if (tint) tint.style.display = one ? 'none' : '';      // (whose colours are its own)
      if (gone && gone.then === core().id) return; gone = null; if (line.dataset.id === (one ? one.id + one.stamp : '')) return; line.dataset.id = one ? one.id + one.stamp : '';
      line.innerHTML = one ? '<span><b>' + esc(one.name) + '</b><small>Made by you</small></span><button type="button" class="plain" data-change>Change</button><button type="button" class="plain" data-delete>Delete</button>' : '';
      if (!one) return;
      line.querySelector('[data-change]').onclick = () => open(extra, one);
      line.querySelector('[data-delete]').onclick = () => void remove(one, () => {
        gone = { then: core().id }; line.dataset.id = 'gone';
        line.innerHTML = '<span role="status"><b>Deleted ' + esc(one.name) + '</b></span><button type="button" class="plain" data-undo>Undo</button>';
        const undo = line.querySelector('[data-undo]'); undo.onclick = async () => { undo.disabled = true; if (await restore()) { gone = null; draw(); line.querySelector('[data-change]')?.focus(); } else undo.disabled = false; };
        undo.focus({ preventScroll: true });
      });
    };
    grid.addEventListener('drawn', draw); draw();
  }
  // (Undo stands in the page itself: a message at the edge of the window lies behind Settings, where it cannot be pressed.)
  async function remove(one, then) {
    try { follow(await api('/api/holograms', { action: 'remove', id: one.id }), ''); then(); } catch (error) { N().notify(error.message); }
  }
  async function restore() {
    try { const back = await api('/api/holograms', { action: 'restore' }); follow(back, back.used ? back.hologram.id : ''); return true; } catch (error) { N().notify(error.message); return false; }
  }
  // The list as it is now, and the one to use if that changed with it.
  function follow(done, use) {
    if (done.used) N().store.set('nv-hologram', use || core().LIST[0].id);
    core().keep(done.made); dispatchEvent(new Event('nv-holograms'));
  }

  window.NovaMaker = { open, chance, fromWords, START, get on() { return !!layer; }, heard: event => { core()?.keep(event.made); dispatchEvent(new Event('nv-holograms')); } };
  if (window.NovaCustom) window.NovaCustom.holoMaker = { title: 'Make your own', line: 'Describe it, or choose a shape, what it is made of, its colours and how it moves.', open, under };
})();
