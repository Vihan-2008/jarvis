/* Several accounts of one AI, a work and a personal one (jcc/profiles.py): the list in Settings, AI models & accounts, and
   the account a chat uses in the menu beside the message box. Its owner chooses; nothing here ever changes an account by
   itself, and none is offered as a way past a usage limit. */
(() => {
'use strict';
const N = window.Nova; if (!N) return;
const say = text => (typeof toast === 'function' ? toast(text) : N.notify(text));
const NAMES = { claude: 'Claude', codex: 'ChatGPT' }, TOOLS = { claude: 'Claude Code', codex: 'Codex' };
const nameOf = (id, services = []) => NAMES[id] || (services.find(s => s.id === id)?.name || id).split(' (')[0];
const ask = payload => api('/api/ai-accounts', payload);

/* ---------- Settings ---------- */
const standing = (id, a) => a.note ? 'Its plan does not work here' : a.signed_in ? (TOOLS[id] ? 'Signed in' + (a.plan ? ' · ' + a.plan[0].toUpperCase() + a.plan.slice(1) + ' plan' : '') : 'Key saved') : TOOLS[id] ? 'Not signed in' : 'No key';
function accountRow(id, a) {
  const at = ' data-ai="' + esc(id) + '" data-account="' + esc(a.id) + '"', named = what => ' aria-label="' + esc(what + ' ' + a.name) + '"';
  return '<li class="nv-acct"><label class="nv-acct-pick"><input type="radio" name="nv-acct-' + esc(id) + '"' + at + (a.in_use ? ' checked' : '') + '><span><b>' + esc(a.name) + '</b><small class="' + (a.signed_in && !a.note ? 'ok' : '') + '">' +
    esc(standing(id, a)) + (a.in_use ? ' · Used for new chats' : '') + '</small></span></label><div class="nv-acct-do">' +
    (TOOLS[id] && !a.signed_in ? '<button class="primary" type="button" data-do="sign_in"' + at + named('Sign in to') + '>Sign in</button>' : '') +
    '<button class="plain" type="button" data-do="rename"' + at + named('Rename') + '>Rename</button>' +
    (a.id ? '<button class="plain" type="button" data-do="remove"' + at + named('Remove') + '>Remove</button>' : '') + '</div></li>';
}
const ruleHtml = ai => esc(ai.rule) + '. <a href="' + esc(ai.link) + '" target="_blank" rel="noopener">Read its terms</a>';
function severalHtml(ais, services = []) {
  const many = Object.entries(ais).filter(([, ai]) => ai.accounts.length > 1);
  return '<p class="small">Keep a work and a personal account apart. You choose which one new chats use, and each chat keeps the account it began with. JARVIS never changes accounts by itself at a usage limit, because an account used to get around a limit can be closed. ' +
    'It waits for the reset, or another AI answers.</p>' +
    many.map(([id, ai]) => '<fieldset class="nv-accts"><legend>' + esc(nameOf(id, services)) + '</legend><ul>' + ai.accounts.map(a => accountRow(id, a)).join('') + '</ul><p class="small">' + ruleHtml(ai) + '</p></fieldset>').join('') +
    '<button class="plain" type="button" data-add>Add another account…</button>' +
    (many.length ? '<p class="small">Your notes and what JARVIS remembers about you are shared by all your accounts.</p>' : '');
}
N.severalAccounts = async (spot, services, changed) => {
  if (!spot) return;
  let ais;
  const again = async focus => { await N.severalAccounts(spot, services, changed); (focus && spot.querySelector(focus) || spot.querySelector('[data-add]'))?.focus(); changed?.(); chatOf = null; N.modelLabel?.(); };
  try { ais = (await ask({ action: 'list' })).ais; } catch (error) { if (spot.isConnected) spot.innerHTML = '<p class="small" role="alert">' + esc(error.message) + '</p>'; return; }
  if (!spot.isConnected) return;
  spot.innerHTML = severalHtml(ais, services);
  const find = b => ais[b.dataset.ai].accounts.find(a => a.id === b.dataset.account);
  const here = b => '[data-ai="' + b.dataset.ai + '"][data-account="' + b.dataset.account + '"]';
  spot.querySelector('[data-add]').onclick = () => addAccount(ais, services, (id, row) => TOOLS[id] ? again().then(() => signIn(id, row.id, spot, again)) : again());
  spot.querySelectorAll('input[type=radio]').forEach(r => r.onchange = async () => {
    try { const got = await ask({ action: 'use', id: r.dataset.ai, account: r.dataset.account }); N.notify('New chats use ' + nameOf(r.dataset.ai, services) + ' “' + got.name + '”. Chats you already have keep theirs.'); }
    catch (error) { say(error.message); }
    again('input' + here(r));
  });
  spot.querySelectorAll('[data-do]').forEach(b => b.onclick = async () => {
    const id = b.dataset.ai, row = find(b), ai = nameOf(id, services);
    if (b.dataset.do === 'sign_in') return signIn(id, row.id, spot, again);
    if (b.dataset.do === 'rename') {
      const name = await N.ask({ title: 'Rename this account', label: 'What do you call it?', value: row.name }); if (!name) return;
      try { await ask({ action: 'rename', id, account: row.id, name }); } catch (error) { say(error.message); }
      return again('[data-do=rename]' + here(b));
    }
    if (!(await N.confirmBox({ title: 'Remove ' + ai + ' “' + row.name + '”?', text: (TOOLS[id] ? 'JARVIS signs out of it on this computer.' : 'Its key is deleted from this computer.') + ' Its chats stay, but each needs another account before it can go on, also where a request is waiting.', ok: 'Remove', danger: true }))) return;
    b.disabled = true; b.textContent = 'Removing…';
    try { await ask({ action: 'remove', id, account: row.id }); N.notify('Removed ' + ai + ' “' + row.name + '”.'); } catch (error) { say(error.message); }
    again();
  });
};
async function signIn(id, account, spot, again) {
  const at = '[data-ai="' + id + '"][data-account="' + account + '"]', button = spot.querySelector('[data-do=sign_in]' + at); if (!button) return;
  const asked = '/api/accounts';
  button.disabled = true; button.textContent = 'Opening…';
  try {
    await api(asked, { action: 'sign_in', id, account });
    N.notify('Sign in on the page that opens in your browser. If it shows your other account, sign out of that there first.');
  } catch (error) { say(error.message); button.disabled = false; button.textContent = 'Sign in'; return; }
  button.disabled = false; button.textContent = 'Start again'; const how = button.closest('li')?.querySelector('small'); if (how) how.textContent = 'Waiting for you to sign in, in your browser';
  const mine = button.dataset.run = String(Date.now());
  const end = await N.watchSignIn(id, () => button.isConnected && button.dataset.run === mine, null, account); if (!end) return;
  if (end.state === 'done') { await api(asked, { action: 'status', id, account }).catch(() => {}); N.notify('Signed in.'); return again('input' + at); }
  if (end.why) say(end.why);
  button.textContent = 'Try again';
}
function addAccount(ais, services, done) {
  const can = Object.entries(ais).filter(([, ai]) => ai.several), only = Object.entries(ais).filter(([, ai]) => !ai.several);
  const d = N.dialog('<form><h2>Add another account</h2><label>AI<select data-ai>' + can.map(([id]) => '<option value="' + esc(id) + '">' + esc(nameOf(id, services)) + '</option>').join('') + '</select></label>' +
    '<label>What do you call it?<input data-name maxlength="40" autocomplete="off" placeholder="Work"></label><label data-key-row>Its key<input data-key type="password" maxlength="400" autocomplete="off" spellcheck="false" placeholder="Paste the key here"></label>' +
    '<p class="small" data-rule></p>' + (only.length ? '<p class="small">' + esc(only.map(([id]) => nameOf(id, services)).join(' and ')) + (only.length === 1 ? ' allows' : ' allow') + ' only one account for each person.</p>' : '') +
    '<p class="small nv-acct-bad" role="alert"></p><div class="actions"><button class="plain" type="button" data-no>Cancel</button><button class="primary" data-yes></button></div></form>');
  const [ai, name, key, yes, bad] = ['[data-ai]', '[data-name]', '[data-key]', '[data-yes]', '.nv-acct-bad'].map(s => d.querySelector(s));
  const words = () => TOOLS[ai.value] ? 'Add and sign in' : 'Add';
  const show = () => { d.querySelector('[data-key-row]').hidden = !!TOOLS[ai.value]; d.querySelector('[data-rule]').innerHTML = ruleHtml(ais[ai.value]); yes.textContent = words(); bad.textContent = ''; };
  ai.onchange = show; show(); name.focus();
  d.querySelector('[data-no]').onclick = () => d.close();
  d.querySelector('form').onsubmit = async event => {
    event.preventDefault();
    if (!name.value.trim()) { bad.textContent = 'Give it a name first, such as Work.'; return name.focus(); }
    if (!TOOLS[ai.value] && !key.value.trim()) { bad.textContent = 'Paste its key first.'; return key.focus(); }
    yes.disabled = true; yes.textContent = TOOLS[ai.value] ? 'Adding…' : 'Checking the key…'; bad.textContent = '';
    try { const row = await ask({ action: 'add', id: ai.value, name: name.value, key: TOOLS[ai.value] ? '' : key.value.trim() }); d.close(); done(ai.value, row); }
    catch (error) { bad.textContent = error.message; yes.disabled = false; yes.textContent = words(); }
  };
}

/* ---------- the account a chat uses ---------- */
let chatOf = null, chatAis = [];
const open = () => (typeof current === 'undefined' ? '' : current) || '';
async function readChat() {
  const chat = chatOf = open();
  try { const got = (await ask({ action: 'chat', chat })).ais || []; if (chat === chatOf) { chatAis = got; N.modelLabel?.(); } } catch { if (chat === chatOf) chatAis = []; }
}
// The name of the account that answers here, for the button beside the message box. '' when that AI has only one.
N.accountTag = service => {
  if (chatOf !== open()) { chatAis = []; readChat(); }
  return chatAis.find(a => a.id === (service === 'chatgpt' ? 'codex' : service))?.name || '';
};
// Another chat was opened (or this one was, after a reload): the button says that chat's account, without waiting for its
// menu to be opened. (A comparison of two short strings, a little over once a second.)
const follow = setInterval(() => { if (chatOf !== null && chatOf !== open() && !document.hidden) N.modelLabel?.(); }, 800);
follow?.unref?.();      // (where this runs outside a window, as in its tests, it keeps nothing waiting)
N.accountRows = async (menu, services, drawn) => {
  await readChat(); if (!menu.isConnected) return [];
  drawn();
  return chatAis;
};
N.accountGroups = (group, services) => {
  const chat = open();
  for (const ai of chatAis) {
    const name = nameOf(ai.id, services), g = group(name + (chat ? ' account in this chat' : ' account for new chats'), 'account-' + ai.id);
    for (const a of ai.accounts) {
      const on = a.id === ai.account, b = N.item(g, a.name, '', () => on ? null : chooseHere(chat, ai, a, name), { tick: on });
      b.setAttribute('role', 'menuitemradio'); b.setAttribute('aria-checked', String(on)); b.dataset.brain = 'account:' + ai.id + ':' + a.id;
    }
    if (!ai.here) g.append(Object.assign(document.createElement('p'), { className: 'small nv-acct-gone', textContent: '“' + ai.name + '” was removed. Pick another one.' }));
  }
};
async function chooseHere(chat, ai, a, name) {
  // (said before the question, not after a yes: while this chat waits for a limit its account stays)
  if (chat) { try { const held = ((await ask({ action: 'chat', chat })).ais || []).find(x => x.id === ai.id)?.held; if (held) { say(held); return document.getElementById('nv-model')?.focus(); } } catch { /* the move itself says what is wrong */ } }
  if (chat && !(await N.confirmBox({ title: 'Answer this chat with ' + name + ' “' + a.name + '”?', text: 'What was said in this chat is sent to that account from here on. The chat says that you changed it.', ok: 'Use “' + a.name + '”' }))) return document.getElementById('nv-model')?.focus();
  try {
    await ask(chat ? { action: 'move', chat, id: ai.id, account: a.id } : { action: 'use', id: ai.id, account: a.id });
    chatOf = null; N.modelLabel?.();
    if (chat && open() === chat) openChat(chat).catch(() => {}); else if (!chat) N.notify('New chats use ' + name + ' “' + a.name + '”.');
  } catch (error) { say(error.message); }
}
N.accountsTest = { severalHtml, accountRow };
})();
