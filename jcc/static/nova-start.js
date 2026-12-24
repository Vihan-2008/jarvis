/* Setup: the first minutes in JARVIS. It fills the window and asks one thing at a time: which AI answers, whether to talk,
   and on a Mac whether JARVIS may press buttons. Shown the first time JARVIS opens, and again with /setup, Settings ›
   Advanced › Getting started, or "Connect an AI" under a request that needed one. Every question can be skipped, and a
   screen moves on when the thing worked, not when its button was pressed. */
(() => {
'use strict';
const N = window.Nova, A = window.NovaAudio; if (!N || document.body.classList.contains('nv-mini')) return;
const { icon, notify, store } = N, body = document.body, root = document.documentElement;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const MAC = /Mac/i.test(navigator.platform || '') || /Mac OS X/.test(navigator.userAgent || '');
const EVERY = 1000;      // the pause between two looks at a sign-in
const STEPS = ['ai', 'talk', ...(MAC ? ['control'] : []), 'ready'];
const PART = { sign: 'ai', key: 'ai', own: 'ai', hear: 'talk' };      // screens that belong to a question
const AIS = [['codex', 'ChatGPT', 'A free account works'], ['claude', 'Claude', 'Needs a paid plan, such as Pro'], ['gemini', 'Gemini', 'A free key from Google'], ['own', 'On this computer', 'Free and private']];
let layer = null, ask = null, screen = '', round = 0, asleep = [], before = null;
let accounts = null, gemini = null, own = null, loaded = null, only = false, stopHearing = null, joined = '', ownPick = '', shownAt = 0;

const mark = id => { if (!store.get('nv-start-' + id, '')) store.set('nv-start-' + id, '1'); };
const isDone = id => !!store.get('nv-start-' + id, '');
const works = a => a.signed_in && !a.note;       // (a free Claude plan signs in but cannot be used: its note says why)
// The question that could not be answered because no AI was connected, until it has been.
const unanswered = () => {
  let said = '', open = '';
  for (const m of (typeof chat !== 'undefined' && chat?.messages) || []) {
    if (m.role === 'user') said = String(m.content || '').split('\n\nAttached: ')[0];
    else if (m.needs === 'ai') open = said;
    else if (said === open && (m.status || 'done') === 'done') open = '';
  }
  return open;
};
const hasAI = () => !!(accounts?.some(works) || gemini?.any);
const ready = id => id === 'gemini' ? !!gemini?.connected : id === 'own' ? !!own?.on : !!accounts?.some(a => a.id === id && works(a));
const nameOf = id => AIS.find(a => a[0] === id)[1];
const rest = ms => new Promise(done => setTimeout(done, ms));

/* Wait for a sign-in to end: the service is asked how it goes, one look at a time. Settings uses it too. `alive` says
   whether anyone is still waiting, `each` hears every answer. Returns the last answer, or null when it was given up. */
N.watchSignIn = async (id, alive, each, account) => {
  while (alive()) {
    await new Promise(done => setTimeout(done, EVERY));
    if (!alive()) return null;
    try {
      const now = await api('/api/accounts', { action: 'progress', id, ...(account === undefined ? {} : { account }) }); if (!alive()) return null;
      each?.(now);
      if (!['installing', 'opening', 'waiting'].includes(now.state)) return now;
    } catch {}
  }
  return null;
};

/* The AI that runs on this computer (jcc/ownai.py), while it is on its way: every listener hears how far it is, and the
   owner is told once when it is here, wherever they are by then. Setup and Settings both use it. */
const watchers = new Set(); let watching = false;
N.ownFar = now => (now.done / 1e9).toFixed(1) + ' of ' + (now.size / 1e9).toFixed(1) + ' GB';
N.watchOwnAI = async each => {
  if (each) watchers.add(each);
  if (watching) return; watching = true;
  try {
    for (;;) {
      await rest(EVERY); let now;
      try { now = await api('/api/providers', { action: 'own', do: 'status' }); } catch { continue; }
      if (!now.fetching) { if (now.came) { await N.loadServices?.(); if (!layer || screen !== 'own') notify('The AI on this computer is ready.'); } else if (now.error && (!layer || screen !== 'own')) notify(now.error); }
      for (const one of [...watchers]) one(now);
      if (!now.fetching) return;
    }
  } finally { watching = false; watchers.clear(); }
};

/* ---------- one screen ---------- */
// Draws a screen and returns "is it still the one shown?", which everything that waits asks before it changes anything.
function show(id, title, text, inside = '', quiet = false) {
  if (id !== 'hear') quietEars();
  const mine = ++round, moved = screen !== id; screen = id; if (moved) shownAt = Date.now();
  if (!moved && quiet) ask.classList.remove('new'); else { ask.classList.remove('new'); void ask.offsetWidth; ask.classList.add('new'); }
  ask.innerHTML = '<h2 id="nv-setup-title" tabindex="-1">' + title + '</h2><p>' + text + '</p>' + inside;
  const at = STEPS.indexOf(PART[id] || id);
  const dots = layer.querySelector('.nv-setup-dots'); dots.innerHTML = STEPS.map((_, i) => '<li' + (i <= at ? ' class="on"' : '') + '></li>').join('');
  dots.setAttribute('aria-label', 'Step ' + (at + 1) + ' of ' + STEPS.length); dots.hidden = only;
  layer.querySelector('[data-skip]').hidden = id === 'ready'; layer.querySelector('[data-back]').hidden = only || !['talk', 'hear', 'control', 'ready'].includes(id);
  layer.querySelector('.nv-setup-main').scrollTop = 0;
  if (!quiet) ask.querySelector('h2').focus({ preventScroll: true });
  return () => !!layer && round === mine;
}
const act = (what, label, kind = '') => '<button type="button" class="' + kind + '" data-do="' + what + '">' + label + '</button>';
const acts = (...all) => '<div class="nv-setup-acts">' + all.join('') + '</div>';
const row = (data, name, about, good) => '<li><button type="button" ' + data + '><span><b>' + esc(name) + '</b><small' + (good ? ' class="ok"' : '') + '>' + esc(about) + '</small></span>' + icon(good ? 'check' : 'chev') + '</button></li>';
const WAIT = '<div class="nv-setup-wait" aria-hidden="true"><i></i></div>';
// The next question, or the end when setup was only opened to connect an AI.
function next(after) {
  if (after === 'ai') return only ? readyScreen() : talk();
  if (after === 'talk' && MAC) return control();
  return readyScreen();
}

/* ---------- who answers ---------- */
async function readAIs() {
  const [a, s] = await Promise.allSettled([api('/api/accounts', { action: 'status' }), api('/api/providers', { action: 'list' })]);
  accounts = a.status === 'fulfilled' ? a.value.accounts : accounts || [];
  if (s.status === 'fulfilled') { const items = s.value.items || []; gemini = { ...items.find(x => x.id === 'gemini'), any: items.some(x => x.connected && x.tools !== false) }; own = { ...s.value.own, on: !!items.find(x => x.id === 'own')?.connected }; if (own.fetching) void N.watchOwnAI(); }
  if (hasAI()) mark('ai');
}
function aiRows() {
  const line = ([id, name, about]) => {
    const a = accounts?.find(x => x.id === id), good = ready(id);
    const text = good ? 'Ready to use' : id === 'own' ? (own?.fetching || own?.done ? N.ownFar(own) + ' downloaded' : about + (own?.size_said ? '. ' + own.size_said + ' to download' : '')) : a?.signed_in ? 'Signed in, but its free plan does not work here' : a && !a.installed && !a.can_install ? a.install : about;
    return row('data-ai="' + id + '"', name, text, good);
  };
  // (Where it cannot run it is not offered, and the line under the choices says why.)
  return AIS.filter(([id]) => id !== 'own' || own?.can).sort((a, b) => ready(b[0]) - ready(a[0])).map(line).join('');
}
const aiNote = () => own?.why_not ? '<p class="nv-setup-note">' + esc(own.why_not) + '</p>' : '';
// (Somebody who has JARVIS on another computer brings everything over first; then only the sign-ins are left.)
const aiEnd = () => acts(hasAI() ? act('ai-on', 'Continue', 'go') : act('ai-skip', 'Go on without an AI', 'txt'), only || moved() ? '' : act('move', 'I’m moving from another computer', 'txt'));
const moved = () => { try { return sessionStorage.getItem('nv-moved') === '1'; } catch { return false; } };
function chooseAI() {
  const here = show('ai', 'Who should answer you?', unanswered() ? 'What you asked needs an AI. Choose one, and I can answer it.' : moved() ? 'Your things are here. Sign-ins stay on the computer they were made on, so sign in again here.' : 'I think with an AI you choose. You can add more later.',
    '<ul class="nv-setup-list">' + aiRows() + '</ul><div data-end>' + aiNote() + aiEnd() + '</div>');
  const was = ask.querySelector('ul').innerHTML;
  loaded = readAIs(); loaded.then(() => {
    if (!here() || aiRows() === was && !own?.why_not) return;
    const on = document.activeElement?.dataset?.ai;      // (drawn again under the keyboard: it stays where it was)
    ask.querySelector('ul').innerHTML = aiRows(); ask.querySelector('[data-end]').innerHTML = aiNote() + aiEnd();
    if (on) ask.querySelector('[data-ai="' + on + '"]')?.focus();
  });
}
async function pick(id, button) {
  if (!accounts || !gemini) { button.disabled = true; await loaded; if (!button.isConnected) button = ask?.querySelector('[data-ai="' + id + '"]'); if (!button || screen !== 'ai') return; button.disabled = false; }
  if (ready(id)) return next('ai');
  if (id === 'gemini') return askKey();
  if (id === 'own') return ownAI();
  const a = accounts.find(x => x.id === id);
  if (!a) return failed(id, 'JARVIS could not look at your accounts just now.');
  if (a.note) return failed(id, a.note, true);
  if (!a.installed && !a.can_install) return failed(id, a.install);
  signIn(id, !a.installed);
}
// The AI that runs on this computer: what it is, how large, and what it cannot do, before anything is fetched. Where the
// computer can run more than one, the one that suits it is chosen already.
const ownModel = () => own.models?.find(m => m.id === ownPick) || own.models?.find(m => m.id === own.model) || own;
const ownWord = m => m.done ? 'Continue the download' : 'Download ' + esc(m.size_said);
const ownNote = m => m.done ? N.ownFar(m) + ' is already here.' : '';
function ownAI() {
  if (own.fetching) return ownComing();
  const now = ownModel(), several = own.models?.length > 1;
  show('own', 'An AI on this computer', 'It is free and needs no account. What you ask it stays on this computer.',
    '<p>' + esc(own.cannot) + '</p>' + (several ? '<div class="nv-setup-own" role="radiogroup" aria-label="Which one">' + own.models.map(m => '<label><input type="radio" name="own" value="' + esc(m.id) + '"' + (m === now ? ' checked' : '') + '><span><b>' + esc(m.title) + (m.best ? ' <em>Suits this computer</em>' : '') + '</b><small>' + esc(m.about) + '</small></span><small>' + esc(m.size_said) + '</small></label>').join('') + '</div>' : '') +
    '<p class="nv-setup-bad" role="alert">' + esc(own.error || '') + '</p>' + acts(act('own-get', ownWord(now), 'go'), act('other', 'Choose another AI', 'txt')) + '<p class="nv-setup-note" data-have>' + ownNote(now) + '</p>');
  ask.querySelectorAll('[name=own]').forEach(one => one.onchange = () => { ownPick = one.value; const m = ownModel(); ask.querySelector('.go').innerHTML = ownWord(m); ask.querySelector('[data-have]').textContent = ownNote(m); ask.querySelector('.nv-setup-bad').textContent = ''; });
}
async function ownGet(button) {
  button.disabled = true; const was = round;
  try { own = { ...own, ...(await api('/api/providers', { action: 'own', do: 'fetch', model: ownModel().id || '' })) }; } catch (error) { if (layer && round === was) { button.disabled = false; ask.querySelector('.nv-setup-bad').textContent = error.message; } return; }
  if (layer && round === was) ownComing();
}
function ownComing() {
  const here = show('own', 'It is downloading', 'You do not have to wait. I will use it as soon as it is here.',
    '<div class="nv-setup-far" role="progressbar" aria-label="Download" aria-valuemin="0" aria-valuemax="100"><i></i></div><p class="nv-setup-note" data-far></p>' + acts(act('ai-on', 'Continue', 'go'), act('own-stop', 'Stop the download', 'txt')));
  const draw = now => {
    if (!here()) return false;
    own = { ...own, ...now }; const part = Math.min(100, Math.round(100 * own.done / own.size)), bar = ask.querySelector('.nv-setup-far');
    bar.setAttribute('aria-valuenow', part); bar.firstChild.style.transform = 'scaleX(' + part / 100 + ')'; ask.querySelector('[data-far]').textContent = own.done >= own.size ? 'Checking it…' : N.ownFar(own);
    return true;
  };
  draw(own);
  void N.watchOwnAI(async now => {
    if (!draw(now) || now.fetching) return;
    if (!now.ready) return void ownAI();
    await readAIs(); if (here()) { joined = 'The AI on this computer'; next('ai'); }
  });
}
async function ownStop(button) { button.disabled = true; try { own = { ...own, ...(await api('/api/providers', { action: 'own', do: 'pause' })) }; } catch (error) { notify(error.message); } if (screen === 'own') ownAI(); }
async function signIn(id, install, going) {
  const name = nameOf(id), choose = act('other', 'Choose another', 'txt');
  let here = null, drawn = '';
  const draw = now => {
    const state = now.state === 'installing' ? 'installing' : now.state === 'waiting' ? 'waiting' : 'opening', key = state + now.page + now.code;
    if (key === drawn) return; const first = !drawn; drawn = key;
    const quiet = !first && state !== 'waiting';
    if (state === 'installing') here = show('sign', 'Getting ' + name + ' ready', 'I am fetching what it needs from its maker. This happens once and can take a few minutes.', WAIT + acts(choose), quiet);
    else if (state === 'opening') here = show('sign', 'Opening the sign-in page', 'It opens in your browser in a moment.', WAIT + acts(choose), quiet);
    else here = show('sign', 'Sign in to ' + name + ' in your browser', 'The page is open. Come back when you are done and I will carry on by myself.',
      WAIT + acts(now.page ? act('page', 'Open the page again') : '', choose, now.code ? act('code', 'The page shows a code', 'txt') : ''));
  };
  draw({ state: install ? 'installing' : 'opening' });
  ask.dataset.id = id;
  const mine = ask.dataset.run = String(Date.now()), alive = () => !!layer && screen === 'sign' && ask.dataset.run === mine;
  if (!going) {
    try { await api('/api/accounts', { action: install ? 'install' : 'sign_in', id }); }
    catch (error) { if (alive()) failed(id, error.message); return; }
  }
  const end = await N.watchSignIn(id, alive, now => { if (['installing', 'opening', 'waiting'].includes(now.state)) { if (!ask.querySelector('[data-code]')) draw(now); } });
  if (!end) return;
  if (end.state !== 'done') return failed(id, end.why || 'The page was closed before it was done. Nothing was changed.');
  await readAIs(); if (!alive()) return;
  N.loadServices?.();
  const a = accounts.find(x => x.id === id);
  if (a?.note) return failed(id, a.note, true);
  joined = name; next('ai');
}
function failed(id, why, plan) {
  show('sign', plan ? 'That plan does not work here' : 'That sign-in didn’t finish', esc(why), acts(plan ? '' : act('again', 'Try again', 'go'), act('other', 'Choose another AI', plan ? 'go' : ''), act('ai-skip', 'Go on without an AI', 'txt')));
  ask.dataset.id = id; ask.dataset.run = '';
}
function askCode() {
  if (ask.querySelector('[data-code]')) return;
  const form = document.createElement('form'); form.className = 'nv-setup-key'; form.dataset.code = '';
  form.innerHTML = '<input type="text" autocomplete="off" spellcheck="false" placeholder="Paste the code here" aria-label="The code the page shows"><button class="go" type="submit">Continue</button>';
  ask.querySelector('.nv-setup-acts').before(form); form.after(Object.assign(document.createElement('p'), { className: 'nv-setup-bad' })); ask.querySelector('.nv-setup-bad').setAttribute('role', 'alert');
  ask.querySelector('[data-do=code]')?.remove(); form.querySelector('input').focus();
}
function askKey() {
  show('key', 'Paste your Gemini key', 'Google gives you one for free. It is saved only on this computer.',
    '<ul class="nv-setup-list"><li><button type="button" data-do="key-page"><span><b>Get a free key</b><small>Opens Google AI Studio. Press Create API key there, then copy it.</small></span>' + icon('arrow') + '</button></li></ul>' +
    '<form class="nv-setup-key" data-key><input type="password" autocomplete="off" spellcheck="false" placeholder="Paste the key here" aria-label="Gemini key"><button class="go" type="submit">Check the key</button></form>' +
    '<p class="nv-setup-bad" role="alert"></p>' + acts(act('other', 'Choose another', 'txt')));
}
async function sent(form) {
  const input = form.querySelector('input'), button = form.querySelector('button'), said = ask.querySelector('.nv-setup-bad'), words = button.textContent, here = () => form.isConnected;
  if (!input.value.trim()) { said.textContent = form.matches('[data-key]') ? 'Paste the key first.' : 'Paste the code first.'; return input.focus(); }
  button.disabled = true; button.textContent = 'Checking…'; said.textContent = '';
  try {
    if (form.matches('[data-code]')) { await api('/api/accounts', { action: 'code', id: ask.dataset.id, code: input.value }); return; }
    await api('/api/providers', { action: 'connect', id: 'gemini', key: input.value.trim(), address: '', name: '' }); await readAIs();
    if (!gemini?.connected) throw new Error('The key could not be saved. Try again.');
    N.loadServices?.(); if (here()) { joined = 'Gemini'; next('ai'); }
  } catch (error) { if (here()) { button.disabled = false; button.textContent = words; said.textContent = error.message.replace('the service\u2019s website', 'Google AI Studio').replace("the service's website", 'Google AI Studio'); input.focus(); input.select(); } }
}

/* ---------- talking ---------- */
// Said once, on the screen after it: the AI that was just connected.
function connected() { const name = joined; joined = ''; return name ? '<span class="nv-setup-ok">' + icon('check') + name + (name === 'The AI on this computer' ? ' is ready.' : ' is connected.') + '</span>' : ''; }
function talk() {
  show('talk', 'Want to talk to me?', connected() + 'For that I need your microphone. Until you say “Hey JARVIS”, that name is all I listen for.', acts(act('mic', 'Turn on the microphone', 'go'), act('talk-skip', 'Not now', 'txt')));
}
function quietEars() { if (!stopHearing) return; const stop = stopHearing; stopHearing = null; stop(); body.classList.remove('nv-setup-hears'); N.micSync?.(); }
async function hear(button) {
  if (button) { button.disabled = true; button.textContent = 'Turning it on…'; }
  const was = round;
  try { await A.micStart(); } catch (error) { if (layer && round === was) deaf(error.message); return; }
  if (!layer || round !== was) return void N.micSync?.();
  const here = show('hear', 'Say “Hey JARVIS”', 'Say it out loud, the way you would to a person.', '<div class="nv-setup-meter" aria-hidden="true">' + '<i></i>'.repeat(15) + '</div><p role="status"></p>' + acts(act('talk-skip', 'Continue without talking', 'txt')));
  const bars = [...ask.querySelectorAll('.nv-setup-meter i')], said = ask.querySelector('[role=status]'), levels = bars.map(() => 0), began = Date.now();
  let heard = 0, told = '';
  const tell = (what, words) => { if (told === what || told === 'name' || !here()) return; told = what; said.textContent = words; if (what !== 'nothing') { ask.querySelector('.nv-setup-acts').innerHTML = act('talk-on', 'Continue', 'go'); mark('talk'); } };
  const named = () => tell('name', 'That’s me. I can hear you.');
  const unhear = A.hear(() => {});
  window.addEventListener('nova-named', named); body.classList.add('nv-setup-hears');
  const timer = setInterval(() => {
    const level = A.micLevel || 0; if (level > 0.012) heard++;
    levels.shift(); levels.push(level); bars.forEach((bar, i) => { bar.style.transform = 'scaleY(' + Math.max(0.1, Math.min(1, Math.sqrt(levels[i]) * 2.6)).toFixed(2) + ')'; });
    if (heard > 8) tell('voice', 'I can hear you.');
    else if (Date.now() - began > 12000) tell('nothing', 'Nothing yet. Check that the microphone is not muted, then say it again.');
  }, 70);
  stopHearing = () => { clearInterval(timer); window.removeEventListener('nova-named', named); try { unhear?.(); } catch {} };
  N.hearName?.().catch(error => { if (here()) notify(error.message); });
}
// The microphone is kept from JARVIS (or there is none): it is tried again quietly, so switching it on is enough.
async function deaf(why) {
  const none = /No microphone was found/.test(why), busy = /Another app/.test(why);
  const here = show('hear', 'I can’t hear you yet', none ? 'I can’t find a microphone. Plug one in and I will notice.' : busy ? 'The microphone could not be opened. Another app may be using it.' :
    (MAC ? 'macOS' : 'Windows') + ' is keeping the microphone from JARVIS. Switch it on in the settings and I will notice.', acts(none || busy ? '' : act('mic-settings', 'Open microphone settings', 'go'), act('talk-skip', 'Continue without talking', none || busy ? 'go' : 'txt')));
  while (here()) { await rest(2500); if (!here()) return; try { await A.micStart(); if (here()) return void hear(); N.micSync?.(); return; } catch {} }
}

/* ---------- a Mac: pressing buttons in other apps ---------- */
const allowed = async () => { try { return ((await api('/api/connections')).items || []).find(i => i.id === 'mac-accessibility')?.state === 'ok'; } catch { return false; } };
async function control() {
  const here = show('control', 'Let me press buttons for you', 'To use apps for you, I need Accessibility on this Mac. Switch JARVIS on in the window that opens.', acts(act('mac-settings', 'Open System Settings', 'go'), act('control-skip', 'Not now', 'txt')));
  while (here()) { if (await allowed()) { if (here()) { mark('control'); next('control'); } return; } await rest(2000); }
}

/* ---------- ready ---------- */
function readyScreen() {
  const open = hasAI() && unanswered(), able = hasAI(), short = open.length > 70 ? open.slice(0, 70) + '…' : open;
  const tries = [...(open ? [[open, 'Ask again: ' + short, 'It can be answered now']] : []), ['open the calculator', 'Open the calculator', 'Happens right away'],
    able ? ['What can you do?', 'What can you do?', 'I tell you what I can help with'] : ['what is 18% of 240', 'What is 18% of 240?', 'Works without an AI'], ['set a timer for 10 minutes', 'Set a timer for 10 minutes', 'Works without an AI']].slice(0, 3);
  show('ready', 'I’m ready', connected() + (able ? 'Try one of these. After that, ask for anything.' : own?.fetching ? 'Try one of these while the AI is downloading. I will tell you when it is here.' : 'Try one of these. For questions and writing, connect an AI later with /setup.'),
    '<ul class="nv-setup-list">' + tries.map(([say, name, about]) => row('data-try="' + esc(say) + '"', name, about)).join('') + '</ul>' + acts(act('start', 'Start using JARVIS', 'go')));
  void readAIs();
}

/* ---------- opening and closing ---------- */
// Where the hologram stands: in the middle of the empty side, or above the question in a narrow window.
function place() {
  if (!layer) return;
  const W = innerWidth, H = innerHeight, size = parseFloat(root.style.getPropertyValue('--stage')) || 420, narrow = W <= 760, top = Math.max(120, Math.min(H * 0.34, 260));
  const fig = narrow ? top - 24 : Math.min(W * 0.4, H * 0.74);
  root.style.setProperty('--su-x', Math.round(narrow ? W / 2 : W * 0.235) + 'px'); root.style.setProperty('--su-y', Math.round(narrow ? top / 2 + 8 : H * 0.51) + 'px'); root.style.setProperty('--su-k', Math.min(1.2, fig / size).toFixed(3));
}
const DO = {
  'own-get': button => void ownGet(button), 'own-stop': button => void ownStop(button), 'ai-skip': () => next('ai'), 'ai-on': () => next('ai'), other: () => { leaveSignIn(); chooseAI(); },
  again: () => pickAgain(), page: () => api('/api/accounts', { action: 'open_page', id: ask.dataset.id }).catch(error => notify(error.message)), code: askCode,
  'key-page': () => api('/api/window', { open: gemini?.get || 'https://aistudio.google.com/apikey' }).catch(error => notify(error.message)),
  mic: button => hear(button), 'mic-settings': () => api('/api/connections', { action: 'mic_settings' }).catch(error => notify(error.message)), 'talk-skip': () => { mark('talk'); next('talk'); }, 'talk-on': () => next('talk'),
  'mac-settings': () => api('/api/connections', { action: 'mac_settings', which: 'accessibility' }).catch(error => notify(error.message)), 'control-skip': () => next('control'),
  start: () => finish(), move: () => N.move('in'),
};
async function pickAgain() { const id = ask.dataset.id; await readAIs(); if (layer && screen === 'sign') { if (ready(id)) return next('ai'); const a = accounts.find(x => x.id === id); a && !a.installed && !a.can_install ? failed(id, a.install) : signIn(id, !!a && !a.installed); } }
// Leaving a sign-in ends it, so no program is left waiting for a page nobody will finish.
function leaveSignIn() { if (screen === 'sign' && ask.dataset.run) api('/api/accounts', { action: 'stop', id: ask.dataset.id }).catch(() => {}); if (ask) ask.dataset.run = ''; }
// One question back. (On the last screen: to the microphone, which is before it on every computer.)
function back() { if (screen === 'talk') chooseAI(); else talk(); }
function finish(say) {
  if (!layer) return;
  leaveSignIn(); quietEars(); round++; screen = '';
  store.set('nv-started', '1'); store.set('nv-start-open', '');
  layer.remove(); layer = ask = null; body.classList.remove('nv-setup', 'nv-setup-hears'); removeEventListener('resize', place);
  for (const node of asleep) node.inert = false; asleep = [];
  N.refreshMode?.();
  if (say) { N.setDraft(say); document.getElementById('send')?.click(); return; }
  if (!hasAI() && !own?.fetching) notify('Type /setup whenever you want to connect an AI.');
  (before?.isConnected && before !== body ? before : document.getElementById('message'))?.focus();
}
async function guide(at) {
  if (layer) return;
  only = at === 'ai'; before = document.activeElement;
  layer = document.createElement('section'); layer.className = 'nv-setup-layer'; layer.setAttribute('role', 'dialog'); layer.setAttribute('aria-modal', 'true'); layer.setAttribute('aria-labelledby', 'nv-setup-title');
  layer.innerHTML = '<div class="nv-setup-bar"></div><div class="nv-setup-main"><div class="nv-setup-ask"></div></div><div class="nv-setup-foot"><button type="button" class="txt" data-back hidden>Back</button><ol class="nv-setup-dots" role="img"></ol><button type="button" class="txt" data-skip>' + (only ? 'Close' : 'Skip setup') + '</button></div>';
  ask = layer.querySelector('.nv-setup-ask');
  layer.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b || b.type === 'submit') return;
    if (e.detail > 1 && Date.now() - shownAt < 500) return;                            // the second press of a double-click belongs to the screen before
    if (b.matches('[data-back]')) return back();
    if (b.matches('[data-skip]')) return finish();
    if (b.dataset.ai) return void pick(b.dataset.ai, b);
    if (b.dataset.try) return finish(b.dataset.try);
    DO[b.dataset.do]?.(b);
  });
  layer.addEventListener('submit', e => { e.preventDefault(); e.stopPropagation(); void sent(e.target); });
  // Nothing behind it can be reached with the keyboard or a screen reader.
  asleep = [...body.children].filter(n => !n.inert && !n.matches('script,style,dialog,.toast,.nv-toast,#toast,#nv-stage,#nv-tip,#nv-window-buttons')); for (const node of asleep) node.inert = true;
  body.append(layer); body.classList.add('nv-setup'); place(); addEventListener('resize', place);
  store.set('nv-start-open', '1');
  // Opened again after a reload in the middle of it: a sign-in that is still going is picked up where it was.
  if (at === 'resume' && isDone('ai')) { loaded = readAIs(); if (isDone('talk')) { await loaded; if (!layer) return; } return isDone('talk') && MAC ? control() : isDone('talk') ? readyScreen() : talk(); }
  chooseAI();
  if (at === 'resume') for (const [id] of AIS.slice(0, 2)) {
    const now = await api('/api/accounts', { action: 'progress', id }).catch(() => null);
    if (layer && screen === 'ai' && ['installing', 'opening', 'waiting'].includes(now?.state)) return void signIn(id, now.state === 'installing', true);
  }
}
N.gettingStarted = guide;
// The first time JARVIS opens (the service says so with "nv-start-open"), and after a reload that came in the middle of it.
if (store.get('nv-start-open', '') || (!store.get('nv-started', '') && !store.get('nv-welcomed', ''))) void guide('resume');
})();
