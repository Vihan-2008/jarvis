/* Make it yours: everything about JARVIS that its owner can change without files or code (jcc/customise.py keeps it).
   Loaded before nova.js, which asks it for the shortcuts and the buttons; Settings shows its page (nova-voice.js).

   A change shows at once and is then saved; when it cannot be saved it is taken back, and the reason is said. Every
   change can be undone from the notice that names it, each row has its own way back, and one button puts all of it back
   to standard. What JARVIS may do, and when it asks first, is not here: that is Settings, Assistant.

   The hologram creator has its place under the holograms: window.NovaCustom.holoMaker = { title, line, open }. */
window.NovaCustom = (() => {
  'use strict';
  const T = window.NovaTones, body = document.body, root = document.documentElement;
  const KEYS = [['new', 'New chat', 'Ctrl+Shift+O'], ['search', 'Search your chats', 'Ctrl+K'], ['side', 'Show or hide the chat list', 'Ctrl+B'], ['terminal', 'Open the terminal', 'Ctrl+`'],
    ['files', 'Open your files', ''], ['browser', 'Open the browser', ''], ['talk', 'Talk to JARVIS, or stop talking', ''], ['settings', 'Open Settings', ''], ['control', 'Open the control centre', 'Ctrl+Shift+P'], ['keys', 'Show the list of shortcuts', 'Ctrl+/']];
  const ANYWHERE = [['open', 'Open JARVIS', 'J'], ['talk', 'Talk to JARVIS', 'Space'], ['chat', 'Open the Chat bar', 'C'], ['dictate', 'Dictate into the app you are using', 'D']];
  const STANDARD = { theme: 'system', hologram: '', chat_view: 'normal', colour: 'standard', tint: 'match', text: 'standard', spacing: 'standard', movement: 'standard', manner: 'standard', call_me: '',
    greeting: 'standard', greeting_text: '', sounds: 'standard', volume: 'standard', buttons: ['files', 'terminal', 'browser'], starters: ['ask', 'create', 'continue'], modes: ['talk', 'code', 'projects'],
    keys: Object.fromEntries(KEYS.map(([id, , key]) => [id, key])), anywhere: Object.fromEntries(ANYWHERE.map(([id, , key]) => [id, key])), name: 'JARVIS' };
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b), first = (typeof PREFS === 'object' && PREFS && PREFS.custom) || {};
  let values = { ...STANDARD, ...first }, N = null, page = null, saves = 0, waiting = 0;

  /* ---------- shortcuts ---------- */
  const SIGNS = "`/,.;'[]\\", CODES = { Backquote: '`', Slash: '/', Comma: ',', Period: '.', Semicolon: ';', Quote: "'", BracketLeft: '[', BracketRight: ']', Backslash: '\\' };
  const TAKEN = new Set([...[...'ACVXYZSPRWTNQFH0'].map(k => 'Ctrl+' + k), ...[...'CVZIJRTNWQ'].map(k => 'Ctrl+Shift+' + k), 'F5', 'Ctrl+F4', 'Ctrl+F5']);
  // The ways one press can be written: a sign that needs Shift on this keyboard is still that sign.
  function written(e) {
    const mod = e.ctrlKey || e.metaKey, key = String(e.key || '');
    if (e.altKey) return [];
    if (/^F([1-9]|1[0-2])$/.test(key)) return e.shiftKey ? [] : [(mod ? 'Ctrl+' : '') + key];
    if (!mod) return [];
    const shift = e.shiftKey ? 'Shift+' : '', out = [];
    if (/^[a-z]$/i.test(key)) out.push('Ctrl+' + shift + key.toUpperCase());
    else if (/^Digit\d$/.test(e.code || '')) out.push('Ctrl+' + shift + e.code.slice(5));
    if (key.length === 1 && SIGNS.includes(key)) out.push('Ctrl+' + key);
    if (CODES[e.code] && !/^[a-z]$/i.test(key)) out.push('Ctrl+' + shift + CODES[e.code]);
    return out;
  }
  const keyFor = e => { const ways = written(e); return ways.length ? KEYS.map(([id]) => id).find(id => values.keys[id] && ways.includes(values.keys[id])) || '' : ''; };
  const spaced = key => key.replace(/\+/g, ' + ');
  const shortcuts = () => KEYS.filter(([id]) => values.keys[id]).map(([id, label]) => [label, spaced(values.keys[id])]);
  // Why a press cannot be a shortcut here ('' when it can).
  function wrong(key, id) {
    if (!/^(?:Ctrl\+(?:Shift\+)?(?:[A-Z0-9]|[`/,.;'[\]\\]|F(?:[2-9]|1[0-2]))|F(?:[2-9]|10))$/.test(key)) return 'Use Ctrl with a letter, a number or a sign, or one of F2 to F10.';
    if (TAKEN.has(key)) return spaced(key) + ' already means something in every window. Pick another one.';
    const other = KEYS.find(([one]) => one !== id && values.keys[one] === key);
    return other ? spaced(key) + ' is already “' + other[1] + '”. Pick another one, or change that one first.' : '';
  }

  /* ---------- what is on the window ---------- */
  const top = panes => values.buttons.map(id => panes.find(p => p.id === id)).filter(Boolean);
  function greeting(now = new Date()) {
    if (values.greeting === 'none') return '';
    if (values.greeting === 'own') return values.greeting_text;
    const hour = now.getHours(), when = hour >= 5 && hour < 12 ? 'Good morning' : hour >= 12 && hour < 18 ? 'Good afternoon' : 'Good evening';
    return when + (values.call_me ? ', ' + values.call_me : '') + '. What would you like to do?';
  }
  let usualLine = null;
  function home() {
    const box = document.querySelector('.nv-suggest'), line = box?.querySelector('p'); if (!line) return;
    usualLine ??= line.innerHTML;
    if (values.greeting === 'standard') line.innerHTML = usualLine; else line.textContent = greeting();
    line.classList.toggle('hidden', !line.textContent); line.classList.toggle('nv-greets', values.greeting !== 'standard');
    for (const b of box.querySelectorAll('[data-easy-start]')) b.classList.toggle('hidden', !values.starters.includes(b.dataset.easyStart));
    for (const id of values.starters) { const b = box.querySelector('[data-easy-start="' + id + '"]'); if (b) box.append(b); }
  }
  function modes() {
    const strip = document.querySelector('.nv-modes'); if (!strip) return;
    for (const id of STANDARD.modes) { const b = strip.querySelector('[data-mode="' + id + '"]'); if (b) b.hidden = !values.modes.includes(id); }
    const on = strip.querySelector('button.on'); if (on?.hidden) strip.querySelector('[data-mode="chat"]')?.click();
    N?.markModes?.();
  }
  // The older layers of the window read these three from the browser's own store, again and again: they are told the same.
  function movement() {
    try { localStorage.setItem('jcc-appearance', values.movement === 'none' ? 'quiet' : 'horizon'); localStorage.setItem('jcc-motion', values.movement === 'standard' ? 'system' : 'off'); localStorage.setItem('jcc-text-size', 'standard'); } catch {}
    body.classList.remove('large-text'); body.classList.toggle('quiet', values.movement === 'none');
    dispatchEvent(new Event('resize'));
  }
  /* The hologram in the chosen colour: its picture says which hue it has by itself, and it is turned from that to the chosen one. */
  const hues = new Map();
  function hueIn(address) {
    if (!hues.has(address)) hues.set(address, new Promise(done => {
      const picture = new Image(); picture.onerror = () => done(null);
      picture.onload = () => {
        const c = document.createElement('canvas'); c.width = c.height = 48; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(picture, 0, 0, 48, 48);
        const d = g.getImageData(0, 0, 48, 48).data; let x = 0, y = 0;
        for (let i = 0; i < d.length; i += 4) { const [h, s, v] = hsv(d[i], d[i + 1], d[i + 2]), w = s * v * d[i + 3]; x += w * Math.cos(h); y += w * Math.sin(h); }
        done(Math.hypot(x, y) < 1 ? null : Math.atan2(y, x) * 180 / Math.PI);
      };
      picture.src = address;
    }));
    return hues.get(address);
  }
  function hsv(r, g, b) { const most = Math.max(r, g, b), d = most - Math.min(r, g, b); return [Math.PI / 3 * (!d ? 0 : most === r ? (g - b) / d : most === g ? 2 + (b - r) / d : 4 + (r - g) / d), most ? d / most : 0, most / 255]; }
  async function tint() {
    const core = window.NovaCore, wanted = values.tint === 'match' && values.colour !== 'standard' && !core?.id.startsWith('own-') && !window.NovaMaker?.on;      // (one its owner made has the colours it was given)
    if (!wanted || !core) { root.style.removeProperty('--holo-turn'); root.classList.remove('nv-tinted'); return; }
    const own = await hueIn(core.picture(core.id, root.dataset.theme === 'light')), light = getComputedStyle(root).getPropertyValue('--h-idle').trim(), m = /^#(..)(..)(..)$/.exec(light);
    if (own === null || !m || values.tint !== 'match' || values.colour === 'standard') return;
    const to = hsv(...m.slice(1).map(v => parseInt(v, 16)))[0] * 180 / Math.PI;
    root.style.setProperty('--holo-turn', Math.round(to - own) + 'deg'); root.classList.add('nv-tinted');
  }

  function show(was) {
    T.apply(values);
    if (!was || was.movement !== values.movement) movement();
    if (!N) return;
    if (was && was.theme !== values.theme) N.showTheme(values.theme);
    if (was && was.hologram !== values.hologram) { const id = values.hologram || window.NovaCore?.LIST[0]?.id; N.store.keep('nv-hologram', id); window.NovaCore?.choose(id); }
    if (was && was.chat_view !== values.chat_view) { N.store.keep('nv-transcript', values.chat_view); N.refreshMode?.(); }
    if (!was || !same(was.buttons, values.buttons) || !same(was.keys, values.keys)) N.drawTopButtons();
    const mark = (at, id) => { const node = document.querySelector(at); if (node) { if (values.keys[id]) node.dataset.key = values.keys[id]; else delete node.dataset.key; } };
    mark('#search', 'search'); mark('#nv-side-toggle', 'side'); mark('#nv-new', 'new');
    const name = document.querySelector('#nv-account b'); if (name) name.textContent = values.name;
    home(); modes(); tint();
  }
  // Three of them can also be changed elsewhere (the menu by the account, the holograms): as they are now.
  const now = () => N ? { ...values, theme: N.store.get('nv-theme', 'system'), chat_view: N.store.get('nv-transcript', 'normal'), hologram: N.store.get('nv-hologram', '') } : values;
  function take(next) { const was = now(); values = { ...values, ...next }; show(was); if (page && !page.pane.isConnected) page = null; page?.redraw(); }

  /* ---------- a change: shown, saved, and undone on request ---------- */
  // What was done, with its way back. On the page it stands at its top (a notice outside a dialog cannot be pressed while the
  // dialog is open) and stays until the next change; anywhere else it is the usual notice.
  let news = null;
  function tell(said, back) {
    const undo = back && Object.keys(back).length ? () => change(back, { said: 'That is how it was before.' }) : null;
    if (page?.pane.isConnected && page.pane.querySelector('.nv-own-news')) { news = { said, undo }; drawNews(); } else N.notify(said, undo && 'Undo', undo);
  }
  function drawNews() {
    const line = page?.pane.querySelector('.nv-own-news'); if (!line || !news) return; const held = line.contains(document.activeElement);
    line.textContent = news.said + ' '; line.classList.add('on');
    if (news.undo) { const b = document.createElement('button'); b.type = 'button'; b.className = 'link'; b.dataset.f = 'undo'; b.textContent = 'Undo'; b.onclick = news.undo; line.append(b); }
    if (held) (line.querySelector('button') || page.pane.querySelector('[data-part][tabindex="0"]'))?.focus({ preventScroll: true });
  }
  async function change(wanted, options = {}) {
    const was = now(), mine = ++saves; waiting++;
    if (!('name' in wanted)) take(wanted);                    // (a name is checked first: not every word can be one)
    try {
      const done = await window.api('/api/customise', options.reset ? { action: 'reset' } : { action: 'set', values: wanted });
      waiting--; if (mine === saves) take(done.values);
      const back = done.before;
      if (Object.keys(back).length && !options.quiet) tell(options.said || done.said, back);
      return true;
    } catch (error) { waiting--; if (mine === saves) take(was); options.failed ? options.failed(error.message) : tell(error.message); return false; }
  }
  // Changed somewhere else: in another window of JARVIS, or by asking for it.
  function heard(event) {
    if (!waiting) take(event.values);
    if (event.say) tell(event.say, event.before);
  }

  /* ---------- the page in Settings ---------- */
  const esc = text => String(text).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
  const PARTS = [['look', 'Look'], ['self', 'Personality'], ['buttons', 'Buttons'], ['keys', 'Shortcuts']];
  const COLOURS = [['standard', 'Ice blue'], ['teal', 'Teal'], ['green', 'Green'], ['gold', 'Gold'], ['amber', 'Amber'], ['coral', 'Coral'], ['pink', 'Pink'], ['violet', 'Violet']];
  const BUTTONS = { files: 'Files', terminal: 'Terminal', browser: 'Browser', preview: 'Artifacts', agents: 'Agents', routines: 'Routines', activity: 'Activity', reviewer: 'Reviewer', security: 'Security' };
  const STARTERS = { ask: 'Ask a question', create: 'Create something', continue: 'Continue a project' };
  const MANNERS = [['standard', 'Standard'], ['brief', 'Brief: as short as it can be'], ['friendly', 'Friendly: warm and relaxed'], ['formal', 'Formal: courteous, no slang'], ['playful', 'Playful: a little dry humour'], ['patient', 'Patient: step by step, plain words']];
  let part = 'look';
  function open(pane, extra) {
    part = PARTS.some(([id]) => id === extra.part) ? extra.part : 'look';
    const icon = window.NovaIcon;
    const back = (name, label) => same(now()[name], STANDARD[name]) ? '' : '<button type="button" class="nv-icon nv-own-back" data-back="' + name + '" data-f="back-' + name + '" aria-label="' + label + ': back to standard" data-tip="Back to standard">' + icon('retry') + '</button>';
    const line = (name, label, note, control) => '<div class="nv-field nv-own-row"><span id="own-' + name + '">' + label + (note ? '<small>' + note + '</small>' : '') + '</span><div class="nv-own-do">' + back(name, label) + control + '</div></div>';
    const seg = (name, choices, value = now()[name]) => '<div class="nv-segrow" role="radiogroup" aria-labelledby="own-' + name + '" data-pick="' + name + '">' + choices.map(([v, label]) =>
      '<button type="button" role="radio" data-v="' + v + '" data-f="' + name + '-' + v + '" class="' + (v === value ? 'on' : '') + '" aria-checked="' + (v === value) + '" tabindex="' + (v === value ? 0 : -1) + '">' + label + '</button>').join('') + '</div>';
    const list = (name, choices) => '<select data-pick="' + name + '" data-f="' + name + '" aria-labelledby="own-' + name + '">' + choices.map(([v, label]) => '<option value="' + v + '"' + (v === now()[name] ? ' selected' : '') + '>' + esc(label) + '</option>').join('') + '</select>';
    const text = (name, most, placeholder) => '<input type="text" data-text="' + name + '" data-f="' + name + '" maxlength="' + most + '" placeholder="' + esc(placeholder) + '" value="' + esc(now()[name]) + '" aria-labelledby="own-' + name + '" aria-describedby="own-' + name + '-wrong" autocomplete="off" spellcheck="false">';
    const problem = name => '<p class="nv-own-wrong" id="own-' + name + '-wrong" role="alert" hidden></p>';

    function look() {
      const hue = T.hueOf(now().colour), own = /^\d+$/.test(now().colour), swatch = h => h === null ? '#8fb0ff' : T.hex(0.76, 0.13, h);
      return line('theme', 'Theme', 'Follow this computer, or always light or dark.', seg('theme', [['system', 'System'], ['light', 'Light'], ['dark', 'Dark']])) +
        '<div class="nv-own-colour">' + line('colour', 'Colour', 'The light in the window. Words stay easy to read in all of them.', '<div class="nv-own-dots" role="radiogroup" aria-labelledby="own-colour" data-pick="colour">' +
          [...COLOURS.map(([v, label]) => [v, label, swatch(v === 'standard' ? null : T.HUES[v]), now().colour === v]), [own ? now().colour : '220', 'Your own', '', own]].map(([v, label, shade, on]) =>
            '<button type="button" role="radio" data-v="' + v + '" data-f="colour-' + label + '" aria-label="' + label + '" data-tip="' + label + '" aria-checked="' + on + '" tabindex="' + (on ? 0 : -1) + '"' + (shade ? ' style="--dot:' + shade + '"' : ' class="any"') + '></button>').join('') + '</div>') +
          (own ? '<label class="nv-own-hue"><span>Slide to your colour</span><input type="range" min="0" max="359" value="' + hue + '" data-hue data-f="hue" aria-valuetext="Hue ' + hue + ' of 359"></label>' : '') + '</div>' +
        (now().colour === 'standard' ? '' : line('tint', 'The hologram', 'In the colour you chose, or its own colours.', seg('tint', [['match', 'Matching'], ['own', 'Its own']]))) +
        line('text', 'Text size', '', seg('text', [['smaller', 'Smaller'], ['standard', 'Standard'], ['larger', 'Larger'], ['largest', 'Largest']])) +
        line('spacing', 'Spacing', 'How close together chats, messages and settings are.', seg('spacing', [['compact', 'Compact'], ['standard', 'Standard'], ['roomy', 'Roomy']])) +
        line('movement', 'Movement', 'Less keeps the hologram and the background still. None stops every movement.', seg('movement', [['standard', 'Standard'], ['less', 'Less'], ['none', 'None']])) +
        line('chat_view', 'Chat view', 'Normal shows each piece of work as one line you can open; Verbose shows every step.', seg('chat_view', [['normal', 'Normal'], ['verbose', 'Verbose']])) +
        '<div class="nv-field"><span id="own-visualiser">Song visualiser<small>The hologram moves with the music this computer plays. The sound is only measured here: it is never recorded or sent.</small></span>' + seg('visualiser', [['off', 'Off'], ['on', 'On']], window.NovaMusic?.on ? 'on' : 'off') + '</div>' +
        '<div class="nv-field nv-holo-field"><span id="nv-holo-label">Hologram<small>What JARVIS looks like, in this window and in the Chat bar.</small></span></div><div class="nv-holos" role="radiogroup" aria-labelledby="nv-holo-label"></div><div id="nv-holo-maker"></div>';
    }
    function self() {
      const g = now().greeting;
      return line('name', 'Its name', 'What you call it, and what it calls itself. “Hey JARVIS” always works too.', text('name', 24, 'JARVIS')) + problem('name') +
        line('call_me', 'What it calls you', 'Leave it empty for no name.', text('call_me', 24, 'Your name')) + problem('call_me') +
        line('manner', 'How it talks', 'For your next message on.', list('manner', MANNERS)) +
        line('greeting', 'Greeting', 'The line under the message box when JARVIS opens.', list('greeting', [['standard', 'What JARVIS can do'], ['hello', 'Good morning, by the time of day'], ['own', 'Your own words'], ['none', 'No greeting']])) +
        (g === 'own' ? line('greeting_text', 'Your greeting', '', text('greeting_text', 80, 'For example: Back to work.')) : '') +
        '<h3>Sounds</h3>' + line('volume', 'Loudness', 'The short chimes for listening, finished and reminders. The voice has its own settings.', seg('volume', [['off', 'Off'], ['quiet', 'Quiet'], ['standard', 'Standard'], ['loud', 'Loud']])) +
        (now().volume === 'off' ? '' : line('sounds', 'Kind', 'You hear each one as you pick it.', seg('sounds', [['standard', 'Standard'], ['soft', 'Soft'], ['bright', 'Bright']]))) +
        '<p class="small">Which sounds there are, and when, is under <button type="button" class="link" data-go="mods">Commands and alerts</button>. More assistants, each with a role and a voice, are under <button type="button" class="link" data-go="people">Assistants</button>.</p>';
    }
    const ordered = (name, labels, chosen, locked = '') => '<ul class="nv-own-list" data-order="' + name + '">' + [...chosen, ...Object.keys(labels).filter(id => !chosen.includes(id))].map(id => {
      const on = chosen.includes(id), at = chosen.indexOf(id);
      return '<li class="' + (on ? 'on' : '') + '"><label><input type="checkbox" data-shown="' + id + '" data-f="' + name + '-' + id + '"' + (on ? ' checked' : '') + '> <span>' + labels[id] + '</span></label>' + (on ? '<span class="nv-own-moves">' +
        '<button type="button" class="nv-icon" data-move="-1" data-id="' + id + '" data-f="' + name + '-up-' + id + '" aria-label="Move ' + labels[id] + ' earlier"' + (at ? '' : ' disabled') + '>' + icon('up') + '</button>' +
        '<button type="button" class="nv-icon down" data-move="1" data-id="' + id + '" data-f="' + name + '-down-' + id + '" aria-label="Move ' + labels[id] + ' later"' + (at < chosen.length - 1 ? '' : ' disabled') + '>' + icon('up') + '</button></span>' : '') + '</li>'; }).join('') + locked + '</ul>';
    function buttons() {
      const head = (name, label, note) => '<div class="nv-own-head"><span><b>' + label + '</b><small>' + note + '</small></span>' + back(name, label) + '</div>';
      return head('buttons', 'At the top right', 'Tick up to six, and move them into the order you like. Everything stays reachable by typing / in the message box.') +
        ordered('buttons', BUTTONS, now().buttons, '<li class="on fixed"><label><input type="checkbox" checked disabled> <span>Settings<small>Always here, so you can find your way back</small></span></label></li>') +
        head('modes', 'At the top left', 'The ways of working you use.') +
        '<ul class="nv-own-list" data-order="modes">' + [['talk', 'Talk'], ['chat', 'Chat'], ['code', 'Code'], ['projects', 'Projects']].map(([id, label]) => '<li class="on' + (id === 'chat' ? ' fixed' : '') + '"><label><input type="checkbox" ' + (id === 'chat' ? 'checked disabled' :
          'data-shown="' + id + '" data-f="modes-' + id + '"' + (now().modes.includes(id) ? ' checked' : '')) + '> <span>' + label + (id === 'chat' ? '<small>Always here</small>' : '') + '</span></label></li>').join('') + '</ul>' +
        head('starters', 'Under the message box', 'The buttons to start with when no chat is open.') + ordered('starters', STARTERS, now().starters);
    }
    function keys() {
      const mac = /Mac/.test(navigator.platform), windows = /Win/.test(navigator.platform) || root.dataset.allKeys === '1';
      const letters = ['Space', ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'];
      return '<div class="nv-own-head"><span><b>In JARVIS’s window</b><small>Press a shortcut to change it, then press the new keys. Esc keeps the old one; Backspace leaves it without one.</small></span>' + back('keys', 'Shortcuts') + '</div>' +
        '<ul class="nv-own-keys">' + KEYS.map(([id, label]) => '<li><span>' + label + '<small class="nv-own-why" data-why="' + id + '" role="alert" hidden></small></span><button type="button" class="nv-own-key" data-key-for="' + id + '" data-f="key-' + id + '" aria-label="' + label + ': ' + (values.keys[id] ? spaced(values.keys[id]) : 'none') + '. Change it"><kbd>' + (values.keys[id] ? esc(spaced(values.keys[id])) : 'None') + '</kbd></button></li>').join('') + '</ul>' +
        (windows ? '<div class="nv-own-head"><span><b>From anywhere in Windows</b><small>Hold Ctrl and Alt, and press this key. If another app already has it, JARVIS takes the next free one, and Voice shows which.</small></span>' + back('anywhere', 'Shortcuts from anywhere') + '</div><ul class="nv-own-keys">' +
          ANYWHERE.map(([id, label]) => '<li><span id="any-' + id + '">' + label + '</span><label class="nv-own-any">Ctrl + Alt + <select data-any="' + id + '" data-f="any-' + id + '" aria-labelledby="any-' + id + '">' +
            letters.map(k => '<option value="' + k + '"' + (values.anywhere[id] === k ? ' selected' : '') + (ANYWHERE.some(([o]) => o !== id && values.anywhere[o] === k) ? ' disabled' : '') + '>' + k + '</option>').join('') + '<option value=""' + (values.anywhere[id] ? '' : ' selected') + '>Off</option></select></label></li>').join('') +
          '<li class="fixed"><span>Stop everything JARVIS is doing<small>Always the same, so it works when you need it</small></span><kbd>Ctrl + Alt + Backspace</kbd></li></ul>' : '') +
        '<p class="small">' + (mac ? 'On this Mac, Command does the same as Ctrl. ' : '') + 'Enter sends, Shift + Enter starts a new line and Esc stops a reply. Those always stay.</p>';
    }

    const DRAW = { look, self, buttons, keys };
    // Never between a press and its release: what is being pressed would be gone before it counts as pressed. And not under
    // somebody who is typing or sliding: it is drawn when they leave.
    let down = false, late = false;
    const settle = () => { if (late && !down && pane.isConnected) { late = false; redraw(); } };
    pane.addEventListener('pointerdown', () => { down = true; const up = () => { removeEventListener('pointerup', up, true); removeEventListener('pointercancel', up, true); setTimeout(() => { down = false; settle(); }); }; addEventListener('pointerup', up, true); addEventListener('pointercancel', up, true); }, true);
    pane.addEventListener('focusout', () => setTimeout(settle));
    function redraw(focus = '') {
      if (!pane.querySelector('.nv-own-top') && page && page.redraw === redraw) return;      // (another section of Settings is on screen now)
      const held = pane.contains(document.activeElement) ? document.activeElement : null, at = focus || held?.dataset?.f || '';
      if (!focus && (down || held?.matches('input[type=text],[data-hue],.nv-own-key.asks'))) { late = true; live(); return; }
      const scroll = pane.scrollTop, grid = part === 'look' && pane.querySelector('.nv-holos');
      pane.innerHTML = '<div class="nv-own-top"><div class="nv-segrow" role="tablist" aria-label="Make it yours">' + PARTS.map(([id, label]) => '<button type="button" role="tab" data-part="' + id + '" data-f="part-' + id + '" class="' + (id === part ? 'on' : '') + '" aria-selected="' + (id === part) + '" tabindex="' + (id === part ? 0 : -1) + '">' + label + '</button>').join('') +
        '</div><button type="button" class="plain" data-reset data-f="reset"' + (Object.keys(STANDARD).every(name => same(now()[name], STANDARD[name]) || name === 'hologram' && now().hologram === window.NovaCore?.LIST[0]?.id) ? ' disabled' : '') + '>Back to standard</button></div>' +
        '<p class="nv-own-news" role="status">Changes show at once. You can also just ask: “make the text bigger”, “call yourself Nova”.</p>' + DRAW[part]();
      if (part === 'look') {
        const place = pane.querySelector('.nv-holos'); if (grid) place.replaceWith(grid); else extra.holograms(place);      // (kept: its pictures are not fetched again)
        const maker = api.holoMaker, slot = pane.querySelector('#nv-holo-maker');
        if (maker) { slot.innerHTML = '<button type="button" class="nv-own-make" data-f="make">' + icon('plus') + '<span><b>' + esc(maker.title || 'Make your own') + '</b><small>' + esc(maker.line || '') + '</small></span></button>'; slot.firstChild.onclick = () => maker.open(extra); maker.under?.(slot, pane.querySelector('.nv-holos'), extra); }
      }
      wire(); if (page) drawNews(); pane.scrollTop = scroll;
      if (at) (pane.querySelector('[data-f="' + CSS.escape(at) + '"]:not([disabled])') || pane.querySelector('[data-part][tabindex="0"]')).focus({ preventScroll: true });      // (what was pressed may have had its use)
    }
    const live = () => { const hue = pane.querySelector('[data-hue]'); if (hue) hue.setAttribute('aria-valuetext', 'Hue ' + hue.value + ' of 359'); };
    const all = at => pane.querySelectorAll(at);
    const wrongAt = (name, said) => { const p = pane.querySelector('#own-' + name + '-wrong'); if (p) { p.textContent = said; p.hidden = !said; } pane.querySelector('[data-text="' + name + '"]')?.setAttribute('aria-invalid', String(!!said)); };
    // Why keys were refused stands at the shortcut itself; what was said before about another change goes.
    function refused(id, said) {
      for (const why of all('.nv-own-why')) { why.textContent = why.dataset.why === id ? said : ''; why.hidden = !why.textContent; }
      const line = pane.querySelector('.nv-own-news'); if (said && line) { news = null; line.textContent = 'Nothing is changed yet.'; line.classList.remove('on'); }
      if (said) pane.querySelector('[data-why="' + id + '"]')?.closest('li').scrollIntoView({ block: 'nearest' });
    }
    function set(name, value) {
      if (name === 'visualiser') { window.NovaMusic?.set(value === 'on'); news = { said: 'The song visualiser is ' + value + '.' }; return redraw(); }
      change({ [name]: value }).then(ok => { if (ok && (name === 'sounds' || name === 'volume')) window.NovaAudio?.chime('done'); });
    }
    // One of several: the arrow keys move between them, as in any such row.
    function row(group, buttons, choose) {
      buttons.forEach((b, i) => { b.onclick = () => choose(b); b.onkeydown = e => {
        const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!by) return;
        e.preventDefault(); const to = buttons[(i + by + buttons.length) % buttons.length]; to.focus(); choose(to); }; });
    }
    function wire() {
      row(null, [...all('[data-part]')], b => { part = b.dataset.part; pane.scrollTop = 0; redraw('part-' + part); });
      pane.querySelector('[data-reset]').onclick = () => change(Object.fromEntries(Object.entries(STANDARD).filter(([name]) => name !== 'name')), { reset: true });
      all('[data-back]').forEach(b => b.onclick = () => { const name = b.dataset.back; change({ [name]: STANDARD[name] }).then(() => pane.querySelector('[data-pick="' + name + '"] [tabindex="0"],[data-f="' + name + '"],[data-order="' + name + '"] input')?.focus({ preventScroll: true })); });
      all('div[data-pick]').forEach(group => row(group, [...group.children], b => { if (b.getAttribute('aria-checked') !== 'true') set(group.dataset.pick, b.dataset.v); }));
      all('select[data-pick]').forEach(s => s.onchange = () => { if (s.dataset.pick === 'greeting' && s.value === 'own') change({ greeting: 'own' }, { quiet: true }).then(() => pane.querySelector('[data-text="greeting_text"]')?.focus()); else set(s.dataset.pick, s.value); });
      const hue = pane.querySelector('[data-hue]');
      if (hue) { let soon = 0; hue.oninput = () => { values = { ...values, colour: hue.value }; T.apply(values); tint(); live(); clearTimeout(soon); soon = setTimeout(() => change({ colour: hue.value }, { quiet: true }), 350); }; }
      all('[data-text]').forEach(input => {
        const name = input.dataset.text, save = () => {
          const value = input.value.trim(); if (value === now()[name] || (name === 'name' && !value)) { input.value = now()[name]; return wrongAt(name, ''); }
          change({ [name]: value }, { failed: said => wrongAt(name, said) }).then(ok => { if (ok) wrongAt(name, ''); });
        };
        input.onblur = save; input.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); save(); } };
      });
      all('[data-order]').forEach(box => {
        const name = box.dataset.order;
        box.querySelectorAll('[data-shown]').forEach(tick => tick.onchange = () => { const id = tick.dataset.shown; change({ [name]: tick.checked ? [...now()[name], id] : now()[name].filter(one => one !== id) }); });
        box.querySelectorAll('[data-move]').forEach(b => b.onclick = async () => {
          const list = [...now()[name]], at = list.indexOf(b.dataset.id), to = at + Number(b.dataset.move); [list[at], list[to]] = [list[to], list[at]];
          await change({ [name]: list }, { quiet: true });
          if (document.activeElement === document.body || !pane.contains(document.activeElement)) (pane.querySelector('[data-f="' + b.dataset.f + '"]:not([disabled])') || pane.querySelector('[data-move][data-id="' + b.dataset.id + '"]:not([disabled])'))?.focus();
        });
      });
      all('[data-any]').forEach(s => s.onchange = () => change({ anywhere: { ...values.anywhere, [s.dataset.any]: s.value } }));
      all('[data-key-for]').forEach(b => b.onclick = () => record(b));
      all('[data-go]').forEach(b => b.onclick = () => extra.go(b.dataset.go));
    }
    // A new shortcut is the next thing pressed. It is caught before the window takes it for the one it was.
    function record(b) {
      const id = b.dataset.keyFor, face = b.querySelector('kbd'), was = face.textContent;
      b.classList.add('asks'); face.textContent = 'Press the new keys'; refused(id, '');
      const over = () => { removeEventListener('keydown', press, true); b.removeEventListener('blur', leave); b.classList.remove('asks'); face.textContent = was; };
      const leave = () => over();
      const press = e => {
        if (e.key === 'Tab') return over();
        e.preventDefault(); e.stopImmediatePropagation();
        if (['Control', 'Shift', 'Alt', 'Meta', 'AltGraph'].includes(e.key)) return;
        if (e.key === 'Escape') return over();
        const key = e.key === 'Backspace' || e.key === 'Delete' ? '' : written(e)[0] || 'x', said = key && wrong(key, id);
        if (said) return refused(id, said);
        over(); refused(id, ''); change({ keys: { ...values.keys, [id]: key } }, { said: key ? spaced(key) + ' is the shortcut now.' : 'That shortcut is gone.' });
      };
      addEventListener('keydown', press, true); b.addEventListener('blur', leave);
    }
    page = null; news = null; redraw(); page = { pane, redraw };
  }

  /* ---------- the start ---------- */
  // Chosen in this window before there was one place for it (Everyday use had three of these): brought over once.
  let old = null;
  if (first.new) try {
    old = { ...(localStorage.getItem('jcc-text-size') === 'large' ? { text: 'larger' } : {}), ...(localStorage.getItem('jcc-appearance') === 'quiet' ? { movement: 'none' } : localStorage.getItem('jcc-motion') === 'off' ? { movement: 'less' } : {}) };
    if (Object.keys(old).length) { values = { ...values, ...old }; T.apply(values); } else old = null;
  } catch {}
  movement();
  // nova.js says when its window stands.
  function ready(nova) {
    N = nova; show(null);
    const face = document.querySelector('#nv-stage canvas'); for (const what of ['hologram', 'nohologram']) face?.addEventListener(what, tint);
    new MutationObserver(tint).observe(root, { attributes: true, attributeFilter: ['data-theme'] });
    document.addEventListener('visibilitychange', () => { if (!document.hidden && values.greeting === 'hello') home(); });
    if (old) { window.api('/api/customise', { action: 'set', values: old }).then(done => take(done.values)).catch(() => {}); }
  }
  const api = { open, ready, heard, modes, change, keyFor, written, wrong, shortcuts, top, greeting, holoMaker: null, get values() { return values; } };
  return api;
})();
