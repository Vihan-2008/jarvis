/* Getting started: the first minutes in JARVIS, as a card in the chat. Shown once, the first time JARVIS opens, and again
   with /setup, Settings › Advanced › Getting started, or "Connect an AI" under a request that needed one.
   One step is shown at a time: connect an AI (a question needs one), try it, talk to it, and on a Mac what macOS has to
   allow. A step is ticked when it worked, not when its button was pressed. Every step can be skipped. */
(() => {
'use strict';
const N = window.Nova, A = window.NovaAudio; if (!N || !N.localReply || document.body.classList.contains('nv-mini')) return;
const { icon, notify, store } = N;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const MAC = /Mac/i.test(navigator.platform || '') || /Mac OS X/.test(navigator.userAgent || '');
const STEPS = [['ai', 'Connect an AI'], ['try', 'Try it'], ['talk', 'Talk to it'], ...(MAC ? [['allow', 'Allow control']] : [])];
const PATIENCE = 15 * 60000, EVERY = 4000;      // how long a sign-in is waited for, and the pause between two looks
// What to try first. Without an AI: things JARVIS does by itself.
const WITH_AI = ['What can you do for me?', 'Write a short thank-you note to a colleague', 'open calculator'];
const WITHOUT = ['open calculator', 'what is 18% of 240', 'set a timer for 1 minute'];
let card = null, content = null, step = 'ai', timer = 0, meterTimer = 0, conn = null, drawn = '';
let accounts = null, gemini = null, problem = '', keyOpen = false, asked = 0;
const waiting = new Map();       // account being signed in to -> { installing, slow, stop }

const isDone = id => !!store.get('nv-start-' + id, '');
const mark = id => { if (!isDone(id)) store.set('nv-start-' + id, '1'); };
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

/* Wait for a sign-in to finish: the tool is asked again and again, one look at a time, until it says yes. Settings uses it
   too. `alive` says whether anyone is still waiting. Returns the account, or null when it was given up. */
N.watchAccount = async (id, alive) => {
  const until = Date.now() + PATIENCE;
  while (alive() && Date.now() < until) {
    await new Promise(done => setTimeout(done, EVERY));
    if (!alive()) return null;
    try { const row = (await api('/api/accounts', { action: 'status', id, fresh: true })).accounts[0]; if (row?.signed_in) return row; } catch {}
  }
  return null;
};

/* ---------- the steps ---------- */
function accountRow(id, name, about) {
  const a = accounts?.find(x => x.id === id), wait = waiting.get(id);
  let state = '', button = '';
  if (!accounts) state = '<small class="nv-start-state"><i class="nv-spin"></i>Checking…</small>';
  else if (a && works(a)) state = '<small class="nv-start-state ok">' + icon('check') + 'Connected</small>';
  else if (a?.signed_in) state = '<small class="nv-start-state bad">You are signed in, but Claude’s free plan does not work with JARVIS. Use ChatGPT or Gemini instead.</small>';
  else if (wait) {
    state = '<small class="nv-start-state">' + (wait.slow ? 'Still not signed in. Start again if the page was closed.' : '<i class="nv-spin"></i>' + (wait.installing
      ? 'Installing in the window that opened. A sign-in page then opens in your browser. This can take a few minutes.'
      : 'Sign in on the page that opened in your browser. This card notices when you are done.')) + '</small>';
    button = '<button class="plain" type="button" data-account="' + id + '">Start again</button>';
  } else if (a && !a.installed && !a.can_install) state = '<small class="nv-start-state">' + esc(a.install) + '</small>';
  else if (a) button = '<button class="plain" type="button" data-account="' + id + '">' + (a.installed ? 'Sign in' : 'Install and sign in') + '<span class="nv-sr"> to ' + name + '</span></button>';
  return '<li><div><b>' + name + '</b><small>' + about + '</small>' + state + '</div>' + button + '</li>';
}
function geminiRow() {
  const on = gemini?.connected;
  return '<li><div><b>Gemini</b><small>Google’s AI, with a free key and no subscription.</small>' + (on ? '<small class="nv-start-state ok">' + icon('check') + 'Connected</small>' : '') + '</div>' +
    (on || keyOpen || !gemini ? '' : '<button class="plain" type="button" data-key-open>Add a free key</button>') +
    (keyOpen && !on ? '<form class="nv-start-key" data-key-form><p>Open Google’s page, press Create API key, and paste the key here. <a href="' + esc(gemini.get) + '" target="_blank" rel="noopener">Get a free key</a></p>' +
      '<div><input type="password" autocomplete="off" spellcheck="false" placeholder="Paste the key here" aria-label="Gemini key"><button class="primary" type="submit">Connect</button></div>' +
      '<p class="nv-start-problem" role="alert"></p></form>' : '') + '</li>';
}
const PANES = {
  ai: () => ['Choose the AI that answers you', unanswered() ? 'What you asked needs one. Pick any of these, and JARVIS can then answer it.' : 'Questions, writing and building things need one. Pick any of these; you can add more later.',
    (problem ? '<p class="nv-start-problem" role="alert">' + esc(problem) + '</p>' : '') +
    '<ul class="nv-start-ais">' + accountRow('codex', 'ChatGPT', 'Your ChatGPT account. A free one works.') + accountRow('claude', 'Claude', 'Your Claude account. Needs a paid plan, such as Pro or Max.') + geminiRow() + '</ul>' +
    '<p class="nv-start-note">Opening apps, timers and sums work without an AI. <button class="nv-start-link" type="button" data-more>See every AI service</button></p>'],
  try: () => ['Ask for something', hasAI() ? 'Press one, or type your own in the box below.' : 'These work without an AI. Press one, or type it in the box below.',
    '<div class="nv-start-tries">' + (hasAI() && unanswered() ? '<button class="primary" type="button" data-try="' + esc(unanswered()) + '">Ask again: ' + esc(unanswered().slice(0, 60)) + (unanswered().length > 60 ? '…' : '') + '</button>' : '') + (hasAI() ? WITH_AI : WITHOUT).map(t => '<button class="plain" type="button" data-try="' + esc(t) + '">' + esc(t[0].toUpperCase() + t.slice(1)) + '</button>').join('') + '</div>' +
    '<p class="nv-start-note" data-tried role="status"></p>'],
  talk: () => ['Talk to JARVIS', 'Test the microphone first: press the button and speak, and the bar moves when JARVIS hears you.',
    '<div class="nv-start-do"><button class="plain" type="button" data-mic>' + icon('mic') + '<span>Test the microphone</span></button><div class="nv-meter hidden" aria-hidden="true"><i></i></div></div>' +
    '<p class="nv-start-note" data-heard role="status"></p>' +
    '<p data-hey>Then say <b>“Hey JARVIS”</b> and what you need, such as “Hey JARVIS, open calculator”. Say <b>“Sleep JARVIS”</b> when you are done.</p>' +
    '<p class="nv-start-note"><span data-wake></span> <button class="nv-start-link" type="button" data-voice>Voice settings</button></p>'],
  allow: () => ['Let JARVIS work in other apps', 'macOS asks for this once. It is only for clicking and typing in other apps, and for seeing the screen.', '<ul class="nv-start-ais" data-perms></ul>'],
};

/* ---------- drawing ---------- */
function draw(focus) {
  if (!content) return;
  const [title, about, inside] = PANES[step](), at = STEPS.findIndex(([id]) => id === step), last = at === STEPS.length - 1;
  const html = '<ol class="nv-start-path">' + STEPS.map(([id, name], i) => '<li><button type="button" data-go="' + id + '"' + (id === step ? ' aria-current="step"' : '') + (isDone(id) ? ' class="done"' : '') + '><span class="nv-start-tick">' +
      (isDone(id) ? icon('check') : i + 1) + '</span>' + name + (isDone(id) ? '<span class="nv-sr"> (done)</span>' : '') + '</button></li>').join('') + '</ol>' +
    '<section aria-labelledby="nv-start-title"><h3 id="nv-start-title" tabindex="-1">' + title + '</h3><p>' + about + '</p>' + inside + '</section>' +
    '<div class="nv-start-foot"><button class="' + (isDone(step) ? 'primary' : 'plain') + '" type="button" data-next>' + (last ? 'Finish' : isDone(step) ? 'Next' : 'Skip for now') + '</button></div>';
  if (html !== drawn) {
    // What is being typed or focused is kept when the card is drawn again under it.
    const typed = content.querySelector('.nv-start-key input'), value = typed?.value || '', on = document.activeElement, held = content.contains(on) && !focus ? (on.getAttributeNames().filter(n => n.startsWith('data-')).map(n => '[' + n + '="' + CSS.escape(on.getAttribute(n)) + '"]')[0] || (on === typed ? '.nv-start-key input' : '')) : '';
    content.innerHTML = drawn = html;
    const again = content.querySelector('.nv-start-key input'); if (again) again.value = value;
    if (held) content.querySelector(held)?.focus({ preventScroll: true });
  }
  if (focus) content.querySelector('#nv-start-title').focus({ preventScroll: true });
  drawTalk(); drawPerms();
}
function go(id, focus = true) {
  step = id; stopMeter(); draw(focus);
  if (card) N.showTop(card);      // (replies below it had pushed its top out of sight)
  if (id === 'talk' || id === 'allow') look(); }
function next() { const at = STEPS.findIndex(([id]) => id === step); if (at === STEPS.length - 1) return finish(true); go(STEPS[at + 1][0]); }

function drawTalk() {
  const wake = content?.querySelector('[data-wake]'); if (!wake || !conn) return;
  const helper = (conn.items || []).find(i => i.id === 'helper');
  // Told to say its name only while it can hear it.
  content.querySelector('[data-hey]').hidden = !!helper && !/listening for/i.test(helper.status || '');
  const hears = /(?:is|running,) listening for/i.test(helper?.status || '');
  wake.textContent = !helper ? '' : helper.state === 'problem' && !hears ? 'JARVIS cannot hear its name right now. ' + 'Close JARVIS and open it again from ' + (MAC ? 'Applications' : 'the Start menu') + ', or press the microphone beside the box below.'
    : /listening for/i.test(helper.status || '') ? 'JARVIS is listening for its name.' : 'JARVIS is not listening for its name. Press the microphone beside the box below, or turn it on in Voice settings.';
}
function drawPerms() {
  const perms = content?.querySelector('[data-perms]'); if (!perms) return;
  if (!conn) { perms.innerHTML = '<li><small class="nv-start-state"><i class="nv-spin"></i>Checking…</small></li>'; return; }
  const mine = (conn.items || []).filter(i => String(i.id).startsWith('mac-'));
  perms.innerHTML = mine.map(i => '<li><div><b>' + esc(i.name.replace(' (macOS)', '')) + '</b><small>' + esc(i.about) + '</small><small class="nv-start-state' + (i.state === 'ok' ? ' ok">' + icon('check') + 'Allowed' : '">' + esc(i.status)) + '</small></div>' +
    (i.state === 'ok' ? '' : '<button class="plain" type="button" data-open-mac="' + (i.id === 'mac-screen' ? 'screen' : 'accessibility') + '">Open System Settings</button><button class="plain" type="button" data-check>Check again</button>') + '</li>').join('') || '<li><small>Nothing to allow here.</small></li>';
  if (mine.every(i => i.state === 'ok') && !isDone('allow')) { mark('allow'); draw(); }
}

/* ---------- what is connected ---------- */
async function look() { try { conn = await api('/api/connections'); } catch { conn = conn || { items: [] }; } if (content) { drawTalk(); drawPerms(); } }
async function readAIs(fresh) {
  const [a, s] = await Promise.allSettled([api('/api/accounts', { action: 'status', fresh: !!fresh }), api('/api/providers', { action: 'list' })]);
  problem = a.status === 'rejected' ? 'JARVIS could not check your accounts: ' + (a.reason?.message || 'try again').replace(/\.+$/, '') + '.' : '';
  accounts = a.status === 'fulfilled' ? a.value.accounts : accounts || [];
  if (s.status === 'fulfilled') { const items = s.value.items || [], g = items.find(x => x.id === 'gemini'); gemini = { ...g, any: items.some(x => x.connected && x.tools !== false) }; }
  if (hasAI()) mark('ai');
  draw();
}
async function connected(name) {
  problem = ''; notify(name + ' is connected.'); await readAIs(false); N.loadServices?.();
  if (content && step === 'ai') go('try');
}
async function signIn(id) {
  const a = accounts?.find(x => x.id === id); if (!a || Date.now() - (waiting.get(id)?.since || 0) < 2000) return;      // (a double click is one click)
  const mine = { installing: !a.installed, slow: false, since: Date.now() }; waiting.set(id, mine); problem = ''; draw();
  const alive = () => !!content && waiting.get(id) === mine;
  try { await api('/api/accounts', { action: a.installed ? 'sign_in' : 'install', id }); }
  catch (error) { if (alive()) { waiting.delete(id); problem = error.message; draw(); } return; }
  const row = await N.watchAccount(id, alive);
  if (!alive()) return;
  if (!row) { mine.slow = true; return draw(); }
  waiting.delete(id); accounts = accounts.map(x => x.id === id ? row : x);
  if (works(row)) return connected(a.name);
  draw();
}
async function saveKey(form) {
  const input = form.querySelector('input'), button = form.querySelector('button'), said = form.querySelector('.nv-start-problem');
  if (!input.value.trim()) { said.textContent = 'Paste the key first.'; return input.focus(); }
  button.disabled = true; button.textContent = 'Checking…'; said.textContent = '';
  try { await api('/api/providers', { action: 'connect', id: 'gemini', key: input.value, address: '', name: '' }); await readAIs(false);
    if (!gemini?.connected) throw new Error('The key could not be saved. Try again.');
    keyOpen = false;
    await connected('Gemini'); }
  catch (error) {
    // (the card may have been drawn again meanwhile, so the form is looked up afresh)
    const now = content?.querySelector('.nv-start-key'); if (!now) return;
    now.querySelector('button').disabled = false; now.querySelector('button').textContent = 'Connect'; now.querySelector('.nv-start-problem').textContent = error.message; now.querySelector('input').focus();
  }
}

/* ---------- trying it ---------- */
// The step is done when a reply came, not when the request was sent.
function follow() {
  if (!asked || !content) return;
  const reply = ((typeof chat !== 'undefined' && chat?.messages) || []).at(-1), said = content.querySelector('[data-tried]');
  if (reply?.role !== 'assistant' || (reply.at || 0) * 1000 < asked - 2000) return;
  if (reply.status === 'failed') { asked = 0; if (reply.needs === 'ai') place(); if (said) said.textContent = 'That did not work. The reply in the chat says why.'; return; }
  if (reply.status && reply.status !== 'done') return;
  asked = 0; mark('try'); if (step === 'try') { draw(); const line = content.querySelector('[data-tried]'); if (line) line.textContent = 'That worked. Ask for anything else the same way.'; }
}

/* ---------- the microphone ---------- */
function stopMeter() { clearInterval(meterTimer); meterTimer = 0; }
async function testMic(button) {
  if (meterTimer || !A) return;
  const meter = content.querySelector('.nv-meter'), label = button.querySelector('span'), said = content.querySelector('[data-heard]');
  try { await A.micStart(); } catch (error) { said.textContent = error.message || 'The microphone could not be opened.'; return; }
  const stop = A.hear(() => {}), until = Date.now() + 8000; let heard = 0;
  meter.classList.remove('hidden'); label.textContent = 'Speak now…'; said.textContent = '';
  meterTimer = setInterval(() => {
    const level = A.micLevel || 0; if (level > 0.01) heard++;
    meter.firstElementChild.style.width = Math.min(100, Math.round(Math.sqrt(level) * 260)) + '%';
    if (Date.now() < until && meter.isConnected) return;
    stopMeter(); try { stop?.(); } catch {}
    if (!meter.isConnected) return;
    if (heard > 5) { mark('talk'); draw(); } else { meter.classList.add('hidden'); label.textContent = 'Test again'; }
    content.querySelector('[data-heard]').textContent = heard > 5 ? 'JARVIS hears you.' : 'Nothing was heard. Check that the microphone is not muted, and that the right one is chosen in Voice settings.';
  }, 60);
}

/* ---------- the card ---------- */
// Shown again if the chat was redrawn under it, until it is finished. What was asked comes first: the card goes above the
// conversation then, and below it only when connecting an AI is what has to happen next.
function place() {
  const rows = (typeof chat !== 'undefined' && chat?.messages) || [], thread = card?.parentElement; if (!thread || !rows.length) return;
  if (rows.at(-1).needs === 'ai') { if (card.nextElementSibling) thread.append(card); N.showEnd(); } else { if (card.previousElementSibling) thread.prepend(card); N.showEnd(); }
}
function attach(asked) {
  if (card?.isConnected) return;
  card = N.localReply('Getting started', '');
  card.classList.add('nv-start-card');
  card.querySelector('.content').append(content);
  card.querySelector('.nv-local-head button').onclick = () => finish();
  if (!asked) place();
}
function finish(whole) {
  const left = STEPS.some(([id]) => !isDone(id));
  store.set('nv-started', '1'); store.set('nv-start-open', ''); clearInterval(timer); timer = 0; stopMeter(); waiting.clear(); asked = 0; keyOpen = false;
  card?.remove(); card = null; content = null; drawn = ''; N.refreshMode?.();
  if (whole) { notify('You are ready. Type / to see what JARVIS can do, or /setup to come back here.'); document.getElementById('message')?.focus(); }
  else if (left) notify('Type /setup to come back to Getting started.');
}
function guide(at) {
  const wanted = STEPS.some(([id]) => id === at) ? at : '';
  if (content && card?.isConnected) { if (wanted) go(wanted); N.showTop(card); return; }
  content = document.createElement('div'); content.className = 'nv-start'; step = wanted || STEPS.find(([id]) => !isDone(id))?.[0] || 'ai';
  content.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.matches('[data-next]')) return next();
    if (b.dataset.go) return go(b.dataset.go);
    if (b.dataset.account) return void signIn(b.dataset.account);
    if (b.matches('[data-key-open]')) { keyOpen = true; draw(); return content.querySelector('.nv-start-key input')?.focus(); }
    if (b.matches('[data-more]')) return void N.voiceSettings?.('models');
    if (b.dataset.try) { asked = Date.now(); N.setDraft(b.dataset.try); document.getElementById('send')?.click(); return; }
    if (b.matches('[data-mic]')) return void testMic(b);
    if (b.matches('[data-voice]')) return void N.voiceSettings?.('voice');
    if (b.matches('[data-open-mac]')) return void api('/api/connections', { action: 'mac_settings', which: b.dataset.openMac }).catch(error => notify(error.message));
    if (b.matches('[data-check]')) { b.disabled = true; b.textContent = 'Checking…'; return void look(); }
  });
  content.addEventListener('submit', e => { e.preventDefault(); e.stopPropagation(); void saveKey(e.target); });
  store.set('nv-start-open', '1'); draw(); attach(true); readAIs(false); look();
  if (!wanted) setTimeout(() => { if (card?.isConnected) N.showTop(card); }, 80);      // (under a long chat it would open behind the message box)
  else setTimeout(() => { if (content) go(step); }, 80);      // (asked for: brought into view, and the keyboard goes to it)
  clearInterval(timer); let ticks = 0;
  timer = setInterval(() => { if (!content) return; attach(); follow(); if (++ticks % 10 === 0 && document.visibilityState === 'visible' && (step === 'talk' || step === 'allow')) look(); }, 1500);
}
// A request typed by hand while the card is open counts too.
document.addEventListener('submit', e => { if (content && e.target.id === 'composer') asked = Date.now(); }, true);
// Connected in Settings meanwhile: the card says so when Settings is closed.
document.addEventListener('close', () => { if (content && step === 'ai') void readAIs(false); }, true);

N.gettingStarted = guide;
// The first time JARVIS opens (someone who saw the older welcome note has seen enough of it).
// and again after a reload that came while the card was still open.
if (store.get('nv-start-open', '') || (!store.get('nv-started', '') && !store.get('nv-welcomed', ''))) setTimeout(guide, 900);
})();
