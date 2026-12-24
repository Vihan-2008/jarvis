/* The Chat bar (jcc/mini.py ChatBar, page jcc/static/bar.html): one line to type to JARVIS from anywhere.

   What is typed goes to JARVIS the way the app window's own quick answers do (/api/voice, action "say"), into a chat of
   the bar's own that carries on for as long as it is in use, and the reply is read from the same news the app window
   reads (/api/voice/events). The bar says it is the bar ("kind=bar"), so it is never taken for a JARVIS window: it does
   not keep the wake word listening, take spoken requests, or show notices. Esc, or clicking anywhere else, puts it away;
   the window then gives the keyboard back to the program that had it. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id), body = document.body;
  const WINDOW = 'bar-' + Math.random().toString(36).slice(2, 10);
  const FRESH = 10 * 60000;                                  // away longer than this: the next question starts a new chat
  let chat = '', lastAt = 0, since = -1, mine = '', turns = new Map(), asking = false, hideTimer = 0, sizeAt = 0;

  async function api(path, data) {
    const response = await fetch(path, { method: data === undefined ? 'GET' : 'POST', headers: { 'X-JCC-Token': TOKEN, 'Content-Type': 'application/json' },
      body: data === undefined ? undefined : JSON.stringify(data) });
    const got = await response.json().catch(() => ({}));
    if (!response.ok) throw Error(got.error || 'JARVIS is not answering.');
    return got;
  }
  const tell = data => api('/api/window', data).catch(() => {});

  /* ---- the face: the hologram, in a 48px circle ---- */
  const core = window.NovaCore;
  const flat = () => { const at = $('face').parentNode; if (core) at.style.backgroundImage = 'url("' + core.picture(core.id, document.documentElement.dataset.theme === 'light') + '")'; at.classList.add('flat'); };
  $('face').addEventListener('nohologram', flat);
  if (core && core.mount($('face'))) {
    core.set({ badge: true, light: document.documentElement.dataset.theme === 'light' });
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) core.still(true);
  } else flat();
  function mood(state) {
    body.dataset.holo = state;
    core?.set({ state });
    $('state').textContent = { thinking: 'Thinking', speaking: 'JARVIS', offline: 'Not connected', idle: 'JARVIS' }[state] || 'JARVIS';
  }

  /* ---- how tall the window is: the line, or the line and the reply ---- */
  function fit() {
    const want = body.classList.contains('has') ? Math.ceil($('bar').offsetHeight + $('reply').scrollHeight + 2) : 60;
    if (Math.abs(want - innerHeight) < 4 && Date.now() - sizeAt > 400) return;
    sizeAt = Date.now(); tell({ bar: 'size', high: want });
  }
  new ResizeObserver(() => requestAnimationFrame(fit)).observe($('reply'));

  /* ---- the reply, as plain paragraphs ---- */
  function show(text) {
    const out = $('text'); out.textContent = '';
    for (const part of String(text || '').replace(/\r/g, '').split(/\n{2,}/)) {
      if (!part.trim()) continue;
      const p = document.createElement('p');
      // **bold**, `code` and [links](...) are shown as their words; the app window shows the reply in full.
      const plain = part.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/\*\*([^*]+)\*\*/g, '$1').replace(/^#+\s*/gm, '').replace(/^\s*[-*]\s+/gm, '• ');
      plain.split(/(`[^`]+`)/).forEach(bit => { if (/^`[^`]+`$/.test(bit)) { const c = document.createElement('code'); c.textContent = bit.slice(1, -1); p.append(c); } else p.append(bit); });
      out.append(p);
    }
    fit();
  }

  /* ---- asking ---- */
  $('bar').addEventListener('submit', async event => {
    event.preventDefault();
    const text = $('ask').value.trim(); if (!text || asking) return;
    if (Date.now() - lastAt > FRESH) chat = '';
    asking = true; lastAt = Date.now(); mine = '';
    body.classList.add('has'); mood('thinking'); show(''); $('ask').value = ''; $('ask').placeholder = text;
    core?.pulse();
    try {
      const started = await api('/api/voice', { action: 'say', text, chat: chat || null, spoken: false });
      if (started.chat) chat = started.chat;
      if (started.ui || !started.id) { mood('idle'); show(started.say || started.text || 'Done.'); asking = false; return; }
      mine = started.id;
      const seen = turns.get(mine);                         // (its news may have come before the answer to this request)
      if (seen) take(seen);
    } catch (error) { mood('offline'); show(error.message); asking = false; }
  });
  function take(turn) {
    if (turn.text) { mood('speaking'); show(turn.text); }
    if (turn.done) {
      mood('idle'); asking = false; lastAt = Date.now();
      if (turn.status === 'failed' && !turn.text) show('That did not work. Open it in JARVIS to see why.');
      else if (turn.status === 'cancelled') show(turn.text || 'Stopped.');
      else if (turn.final) show(turn.final);
      turns.delete(turn.id);
    }
  }
  function handle(event) {
    if (event.k === 'holograms') { core?.keep(event.made); return; }                        // (one its owner made was saved or deleted)
    if (event.k === 'customise') { window.NovaTones?.apply(event.values, true); return; }      // (the colour its owner chose: nova-tones.js)
    if (!event.id && event.k !== 'confirm') return;
    if (event.k === 'confirm' && event.chat && event.chat === chat) { mood('idle'); show('JARVIS needs your OK for that. Open it in JARVIS to answer.'); asking = false; return; }
    const turn = turns.get(event.id) || { id: event.id, text: '' };
    if (event.k === 'start') turn.chat = event.chat;
    else if (event.k === 'text') turn.text += event.t || '';
    else if (event.k === 'done') { turn.done = true; turn.status = event.status; turn.final = event.text; }
    else return;
    turns.set(event.id, turn);
    if (turns.size > 40) turns.delete(turns.keys().next().value);
    if (event.id === mine) take(turn);
  }
  async function listen() {
    for (;;) {
      try {
        const news = await api('/api/voice/events?since=' + Math.max(0, since) + '&wait=' + (since < 0 ? 0 : 20) + '&w=' + WINDOW + '&kind=bar');
        if (since >= 0) (news.events || []).forEach(handle);
        since = news.next;
        if (body.dataset.holo === 'offline' && !asking) mood('idle');
      } catch { mood('offline'); await new Promise(r => setTimeout(r, 3000)); }
    }
  }
  listen();

  /* ---- putting it away, and opening the chat in the app ---- */
  const away = () => { tell({ bar: 'hide' }); };
  const open = () => tell({ bar: 'open', chat });
  $('open').onclick = open; $('more').onclick = open;
  $('copy').onclick = () => navigator.clipboard.writeText($('text').innerText).then(() => { $('copy').textContent = 'Copied'; setTimeout(() => { $('copy').textContent = 'Copy'; }, 1400); }).catch(() => {});
  addEventListener('keydown', event => {
    if (event.key === 'Escape') { event.preventDefault(); away(); }
    else if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); if (chat) open(); }
  });
  // Clicked somewhere else: put away (after a moment, so a click that only moved the keyboard about does not).
  addEventListener('blur', () => { clearTimeout(hideTimer); hideTimer = setTimeout(() => { if (!document.hasFocus()) away(); }, 250); });
  addEventListener('focus', () => {
    clearTimeout(hideTimer);
    // Brought up again: the line is ready to type in. A reply from a while ago is not shown again.
    if (!asking && Date.now() - lastAt > FRESH) { body.classList.remove('has'); $('ask').placeholder = 'Ask JARVIS'; mood('idle'); }
    else if (!asking) body.classList.remove('has');
    fit();
    $('ask').focus(); $('ask').select();
  });
  $('ask').focus();
})();
