/* The card: an answer about what is on the screen, or an email JARVIS has drafted (jcc/cards.py holds it).

   The same card in three places: a panel in Talk (nova-pullup.js), a card in the chat, and the capsule over other programs
   (nova-capsule.js), which is only up while JARVIS's own window is out of sight. A draft is kept as it is typed, so every
   place shows the same words, and Send sends exactly what stands on the card it is pressed on. Everything on it came from
   a model, a page or an email: it goes in as text, or through the chat's own Markdown. */
'use strict';
(() => {
const N = window.Nova; if (!N) return;
const { el, icon } = N, up = N.pullup, MINI = document.body.classList.contains('nv-mini') || new URLSearchParams(location.search).has('mini'), WINDOW = 'card-' + Math.random().toString(36).slice(2, 10);
const act = (action, more = {}) => api('/api/card', { action, window: WINDOW, ...more });
const node = (tag, name, text) => { const made = el(tag, name ? { class: name } : {}); if (text !== undefined) made.textContent = text; return made; };
const press = (label, name, does) => { const b = el('button', { type: 'button', class: name }); b.textContent = label; b.onclick = () => does(b); return b; };
const round = (sign, label, does) => { const b = el('button', { type: 'button', class: 'nv-card-round', 'aria-label': label, title: label }, icon(sign)); b.onclick = () => does(b); return b; };
let now = null; const views = new Set();
const title = card => card.kind === 'email' ? (card.state === 'sent' ? 'Email sent' : 'Email draft') : 'Answer';

/* ---------- an answer ---------- */
function answer(card, where) {
  const root = node('div', 'nv-card');
  if (where !== 'cap') root.append(node('p', 'nv-card-q', card.question));
  if (card.answer) { const short = node('div', 'nv-card-short'); short.innerHTML = N.rich(card.answer); root.append(short); }
  if (card.working) { const more = node('div', 'nv-card-more'); more.innerHTML = N.rich(card.working); root.append(more); }
  return { root, card, update() {} };
}

/* ---------- an email ---------- */
const ROWS = [['to', 'To'], ['cc', 'Cc'], ['bcc', 'Bcc'], ['subject', 'Subject']];
function email(card, where) {
  const root = el('form', { class: 'nv-card nv-card-mail', autocomplete: 'off', 'aria-label': 'Email draft' }), at = {}, rows = {}, uid = 'nv-card-' + card.id + '-' + where;
  const copy = (name, label) => round('copy', 'Copy ' + label, async b => {
    try { await holding(() => navigator.clipboard.writeText(at[name].value)); b.innerHTML = icon('check'); b.setAttribute('aria-label', 'Copied'); setTimeout(() => { b.innerHTML = icon('copy'); b.setAttribute('aria-label', 'Copy ' + label); }, 1400); }
    catch { note('That could not be copied.'); }
  });
  const from = el('div', { class: 'nv-card-row', data: { row: 'from' } }), pick = el('select', { id: uid + 'from', name: 'way' });
  from.append(Object.assign(node('label', '', 'From'), { htmlFor: pick.id }), pick);
  for (const [name, label] of ROWS) {
    const row = rows[name] = el('div', { class: 'nv-card-row', data: { row: name } }), box = at[name] = el('input', { id: uid + name, name, type: 'text', spellcheck: name === 'subject' ? 'true' : 'false', maxlength: name === 'subject' ? '300' : '600' });
    row.append(Object.assign(node('label', '', label), { htmlFor: box.id }), box, copy(name, label === 'To' ? 'the address' : label.toLowerCase()));
  }
  const more = press('Cc Bcc', 'nv-card-cc', () => { shut = false; copies(); at.cc.focus(); }); let shut = !card.cc && !card.bcc; rows.to.insertBefore(more, rows.to.lastChild);
  const copies = () => { rows.cc.hidden = rows.bcc.hidden = shut; more.hidden = !shut || view.card.state !== 'writing'; };
  const wrap = node('div', 'nv-card-body'), body = at.body = el('textarea', { name: 'body', 'aria-label': 'Message', maxlength: '6000', rows: '4' }); wrap.append(body, copy('body', 'the message'));
  const says = el('p', { class: 'nv-card-note', role: 'status' }), foot = node('div', 'nv-card-end');
  const drop = press('Discard', 'nv-pull-do', b => { b.disabled = true; act('close', { id: view.card.id }).catch(error => { b.disabled = false; note(error.message); }); });
  const go = press('Send', 'nv-pull-main', () => sendIt()); go.type = 'submit'; foot.append(says, drop, go);
  root.append(from, rows.to, rows.cc, rows.bcc, rows.subject, wrap, foot);
  root.onsubmit = event => { event.preventDefault(); sendIt(); };
  const note = text => { says.textContent = text; };
  const fields = () => ({ ...Object.fromEntries(Object.entries(at).map(([name, box]) => [name, box.value])), way: pick.value });
  let saving = null, again = false;
  // Kept at every change, one after the other: what is on the card is what "send it" sends.
  function keep() {
    if (saving) { again = true; return; }
    const id = view.card.id;
    saving = act('edit', { id, fields: fields() }).then(got => { if (got.card?.id === view.card.id) { view.card = got.card; if (now?.id === got.card.id) now = got.card; state(); } }, error => note('Not kept: ' + error.message)).finally(() => { saving = null; if (again) { again = false; keep(); } });
  }
  async function sendIt() {
    if (go.disabled) return; go.disabled = drop.disabled = true;
    try { await saving; const got = await act('send', { id: view.card.id, fields: fields() }); if (got.card) hear({ card: got.card }); } catch (error) { note(error.message); go.disabled = drop.disabled = false; }
  }
  root.addEventListener('input', keep); pick.addEventListener('change', keep);
  function state() {
    const c = view.card, open = c.state === 'writing';
    for (const box of Object.values(at)) box.readOnly = !open;
    pick.disabled = !open; drop.hidden = c.state === 'sending'; go.hidden = c.state === 'sent' || c.state === 'unsure'; go.disabled = !open || !!c.missing; drop.disabled = false;
    go.textContent = c.state === 'sending' ? 'Sending…' : 'Send'; drop.textContent = open ? 'Discard' : 'Close'; root.dataset.state = c.state;
    note(c.note || (open ? c.missing : '')); copies();
  }
  const view = {
    root, card,
    update(next, mine) {
      view.card = next;
      // (What is being typed in here is newer than what comes back about it.)
      if (!mine) for (const [name, box] of Object.entries(at)) if (box.value !== next[name] && !(document.activeElement === box && saving)) box.value = next[name];
      if (next.cc || next.bcc) shut = false;
      const ways = next.ways || [], want = JSON.stringify(ways);
      if (pick.dataset.ways !== want) {
        pick.dataset.ways = want; pick.replaceChildren(...(ways.length === 1 ? [] : [['', ways.length ? 'Choose an account' : 'No account yet']]).concat(ways.map(w => [w.way, w.label])).map(([value, label]) => { const one = el('option', { value }); one.textContent = label; return one; }));
      }
      if (!mine) pick.value = next.way; state();
    },
  };
  view.update(card); return view;
}
const make = (card, where) => { const view = (card.kind === 'email' ? email : answer)(card, where); view.where = where; views.add(view); return view; };

/* ---------- in JARVIS's own window: a panel in Talk, a card in the chat ---------- */
let inChat = null;
const here = card => !N.chatNow || !card.chat || card.chat === N.chatNow();
function chatCard(card) {
  if (inChat?.view.card.id === card.id && inChat.box.isConnected) return inChat.box.scrollIntoView({ block: 'nearest' });
  const box = N.localReply(title(card), ''), view = make(card, 'chat'); box.classList.add('nv-card-chat'); box.querySelector('.content').append(view.root); inChat = { box, view };
  box.querySelector('.nv-local-head button')?.addEventListener('click', () => views.delete(view));
}
if (!MINI && up?.kinds) up.kinds.card = {
  fits: true, title: a => title(a.card), words: 'answer email mail draft message card worksheet', busy: p => p.args.card.state === 'writing' || p.args.card.state === 'sending',
  fill(p) {
    const card = now?.id === p.args.card.id ? now : p.args.card, view = make(card, 'panel'); up.rename(p, title(card)); p.body.replaceChildren(view.root); p.note.textContent = card.draft ? 'Your email draft is kept' : '';
    p.off = () => { views.delete(view); setTimeout(() => { if (now?.id === card.id && card.draft && !p.live) return void act('close', { id: card.id }).catch(() => {});       // (then the draft behind it comes back)
      if (!up.talking() && now?.id === card.id && now.state === 'writing' && here(now) && ![...views].some(v => v.card.id === card.id)) chatCard(now); }, 0); };
  },
};
function show(card, open) {
  if (up?.talking?.()) { if (here(card) || open) { up.open('card', { card }); if (open && card.kind === 'answer') up.tell('bigger answer'); } return; }
  if (!N.localReply) return;
  if (here(card)) { if (card.kind === 'email' || card.made || open) chatCard(card); } else if (card.kind === 'email') N.notify('I wrote a draft of that email in another chat.');
}

/* ---------- in the capsule, over other programs ---------- */
// It takes the keyboard only when a box in it is pressed, and gives it back to the program underneath straight after.
let typing = false;
const mine = target => !!target?.closest?.('input,textarea,select');
async function keyboard(on) {
  if (!MINI || typing === on) return; typing = on;
  if (on) await api('/api/window', { mini: 'typing', on: true }).catch(() => {});
  window.jarvisShell?.typing?.(on);
  if (!on) { document.activeElement?.blur?.(); setTimeout(() => { if (!typing) api('/api/window', { mini: 'typing', on: false }).catch(() => {}); }, 30); }
}
async function holding(does) {        // (the clipboard is only given to a window that has the keyboard)
  const had = typing || !MINI; if (!had) { await keyboard(true); for (let i = 0; i < 20 && !document.hasFocus(); i++) await new Promise(resolve => setTimeout(resolve, 25)); }
  try { return await does(); } finally { if (!had) keyboard(false); }
}
let cap = null;
function capsule(card) {
  const box = el('section', { class: 'nv-cap-card nv-card-own', role: 'region', 'aria-label': title(card) }), head = node('header', 'nv-card-head'), words = node('div', 'nv-card-words'), foot = el('form', { class: 'nv-card-foot' });
  const view = make(card, 'cap'); head.append(node('p', 'nv-card-q', card.kind === 'email' ? title(card) : card.question));
  head.append(round('full', 'Open in JARVIS', () => { act('open', { id: card.id }).catch(() => {}); api('/api/window', { show: 'main', chat: card.chat }).catch(() => {}); }), round('x', 'Hide', () => { keyboard(false); api('/api/window', { mini: 'dismiss' }).catch(() => {}); if (card.kind === 'answer') act('close', { id: card.id }).catch(() => {}); }));
  words.append(view.root);
  const line = el('input', { type: 'text', 'aria-label': 'Ask a follow-up', placeholder: card.kind === 'email' ? 'Ask for a change, or say it' : 'Ask a follow-up, or say it', maxlength: '4000' }), busy = el('p', { class: 'nv-card-busy', role: 'status' });
  const go = round('up', 'Ask', () => foot.requestSubmit()), halt = round('stop', 'Stop', () => { N.assistantStop?.(); api('/api/voice', { action: 'stop', chat: card.chat }).catch(() => {}); }); go.type = 'submit'; go.onclick = null;
  foot.append(line, busy, go, halt);
  foot.onsubmit = async event => { event.preventDefault(); const text = line.value.trim(); if (!text) return; line.value = ''; keyboard(false); writes(); try { await N.assistantSend(text, { chat: card.chat || null }); } catch { line.value = text; writes(); busy.textContent = 'That did not get through.'; } };
  // Once its owner is in the box, or has words in it, it stays: JARVIS starting to speak or work puts its line there only when the box is not in use.
  // (Gone to another program, the page still calls the box its active one: whether the capsule has the keyboard is asked too.)
  const writes = () => box.classList.toggle('writing', typing && document.activeElement === line || !!line.value);
  for (const what of ['focus', 'blur', 'input']) line.addEventListener(what, writes);
  // (Read here in full where it fits; the button is for the rest of it, in JARVIS's own window.)
  const whole = card.kind === 'answer' && card.working ? press('Open answer', 'nv-pull-do nv-card-open', () => head.querySelector('button').click()) : null;
  box.append(head, words, ...(whole ? [whole] : []), foot);
  box.addEventListener('keydown', event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); head.querySelector('button:last-child').click(); } });
  // (Pressed on, it is not a grip and not a way to open JARVIS: nova-voice.js and nova-capsule.js take hold of the rest.)
  box.addEventListener('pointerdown', event => { if (!event.target.closest('.nv-card-head') || event.target.closest('button')) event.stopPropagation(); if (event.target === line) box.classList.add('writing'); if (mine(event.target)) keyboard(true).then(() => { event.target.focus(); writes(); }); else if (typing && !event.target.closest('button')) keyboard(false); });
  return { box, view, line, writes,
    doing(text) { box.classList.toggle('busy', !!text); busy.textContent = text || ''; } };
}
// (On a Mac every press on the capsule takes it, also one on Yes or Stop: it is given back once the press has done its work.)
const MAC = MINI && /Mac/i.test(navigator.platform || '');
if (MAC) addEventListener('pointerdown', () => { api('/api/window', { mini: 'pressed' }).catch(() => {}); }, true);
if (MAC) addEventListener('pointerup', () => setTimeout(() => {
  if (!typing) api('/api/window', { mini: 'typing', on: false }).catch(() => {});
}, 200));
if (MINI) addEventListener('blur', () => { if (typing) { typing = false; window.jarvisShell?.typing?.(false); cap?.writes(); if (MAC) api('/api/window', { mini: 'typing', on: false }).catch(() => {}); } });

/* ---------- told from outside ---------- */
function hear(event) {
  const card = event.card, was = now;
  if (!card) {
    if (event.id && now && now.id !== event.id) return;
    now = null; for (const view of [...views]) views.delete(view);
    if (MINI) { keyboard(false); cap = null; N.capsule?.card(null); } else { up?.close?.('card'); inChat?.box.remove(); inChat = null; N.homeCheck?.(); }
    return;
  }
  if (was?.id === card.id && card.v < was.v) return;
  now = card;
  if (was?.id === card.id && !event.open) {
    for (const view of views) if (view.card.id === card.id) view.update(card, event.by === WINDOW);
    if (!MINI) { for (const box of [inChat?.box]) if (box) box.querySelector('b').textContent = title(card); up?.retitle?.('card', title(card)); }
    // (A draft JARVIS changed after its panel was put away comes back; its owner's own typing never moves anything.)
    if (!event.by && ![...views].some(v => v.card.id === card.id) && card.state !== 'sending') bring(card);
    return;
  }
  bring(card, event.open);
}
function bring(card, open) {
  if (!MINI) return show(card, open);
  if (cap) views.delete(cap.view);
  keyboard(false); cap = capsule(card); N.capsule?.card(cap);
}
N.cards = { hear, title, now: () => now };
// A window opened, or shown a chat, while a card is up.
const look = () => api('/api/card', { action: 'view' }).then(got => { if (got.card && !now && (MINI || got.card.kind === 'email' && here(got.card))) hear({ card: got.card }); }).catch(() => {});
N.cardsLook = () => { if (now && !MINI && now.kind === 'email' && here(now) && ![...views].some(v => v.card.id === now.id)) show(now); };
setTimeout(look, MINI ? 0 : 900);
})();
