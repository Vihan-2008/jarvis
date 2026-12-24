/* /phone: the JARVIS app for iPhone and Android (jcc/phone_link.py). One code to scan, one yes here, and each phone's
   own line: what it may do on this computer, which AI keys it was handed, and Remove. The older phone page
   (nova-phone.js) is offered only to someone who has it set up. */
(() => {
'use strict';
const N = window.Nova; if (!N || !N.localReply || document.body.classList.contains('nv-mini')) return;
const { notify } = N;
const say = text => (typeof toast === 'function' ? toast(text) : notify(text));
const oldCard = N.phoneCommand;
const LEVEL = { chat: 'Chats only', computer: 'Can use this computer' };
const LEVELS = [
  ['computer', 'Chats and this computer', 'Open apps, find files and use the screen, read and write your notes, and see your projects, routines and code jobs. Commands ask first, on the phone or here. JARVIS’s own tools leave private notes out, but commands you approve can read any file. Paying, deleting and installing can only be approved here.'],
  ['chat', 'Chats only', 'Ask and read from the phone. It cannot open or change anything on this computer without a yes here.']];
let card = null, adding = null, asking = null, serial = 0;

const link = url => (N.openWeb ? N.openWeb(url) : api('/api/browser/open', { query: url }).catch(error => say(error.message)));
const day = seconds => {
  const when = new Date(seconds * 1000), now = new Date();
  if (when.toDateString() === now.toDateString()) return 'today';
  return when.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: when.getFullYear() === now.getFullYear() ? undefined : 'numeric' });
};
const named = d => { const h = d.querySelector('h2'); h.id = 'nv-pa-' + (++serial); d.setAttribute('aria-labelledby', h.id); return d; };
const levels = chosen => '<fieldset class="nv-pa-levels"><legend>What this phone can do</legend>' + LEVELS.map(([id, title, text]) =>
  '<label><input type="radio" name="level" value="' + id + '"' + (id === chosen ? ' checked' : '') + '><span><b>' + title + '</b><small>' + text + '</small></span></label>').join('') + '</fieldset>';
const keys = (can, on) => (can.length ? '<fieldset class="nv-pa-keys"><legend>When this computer is off</legend><p class="small">The phone answers by itself with the AI keys you tick. One is enough. They are copied to the phone, encrypted.</p>' +
  can.map(k => '<label><input type="checkbox" name="key" value="' + esc(k.id) + '"' + (on.includes(k.id) ? ' checked' : '') + '><span>' + esc(k.name) + '</span></label>').join('') + '</fieldset>' : '');
// One key is all the phone needs to answer by itself: a free one it knows first, or else the first there is.
const enough = can => { const one = ['gemini', 'groq'].find(id => can.some(k => k.id === id)) || can[0]?.id; return one ? [one] : []; };
const ticked = d => [...d.querySelectorAll('input[name=key]:checked')].map(i => i.value);

async function phoneCommand() {
  let data;
  try { data = await api('/api/phone', { action: 'app_show' }); } catch (error) { return say(error.message); }
  card = N.localReply('Phone', '');
  draw(data);
}

function draw(data) {
  if (!card) return;
  const box = card.querySelector('.content');
  box.classList.add('nv-phone');
  const rows = data.phones.map(p => '<li><span class="nv-dot' + (p.online ? ' done' : '') + '" aria-hidden="true"></span><b>' + esc(p.name) + '</b><small>' +
    esc([p.online ? 'Connected now' : p.seen ? 'Last connected ' + day(p.seen) : '', LEVEL[p.level] || ''].filter(Boolean).join(' · ')) + '</small>' +
    '<span class="nv-pa-does"><button class="plain" type="button" data-change="' + esc(p.id) + '" aria-label="Change what ' + esc(p.name) + ' can do">Change</button>' +
    '<button class="plain" type="button" data-remove="' + esc(p.id) + '" aria-label="Remove ' + esc(p.name) + '">Remove</button></span></li>').join('');
  const trouble = data.phones.length && data.status === 'off' ? '<p class="nv-site-state bad" role="alert">Phones cannot reach this computer right now' + (data.problem ? ': ' + esc(data.problem) : '.') + '</p>' : '';
  box.innerHTML = (rows ? trouble + '<ul class="nv-worklist">' + rows + '</ul>'
    : '<p>The JARVIS app for iPhone and Android. It works by itself, and connected to this computer it has your chats here and can use it for you.</p>') +
    (data.supported ? '' : '<p class="small">' + esc(data.no_build) + '</p>') +
    '<div class="actions nv-pa-actions">' + (data.supported ? '<button class="primary" type="button" data-add>Add a phone</button>' : '') +
    '<button class="plain" type="button" data-get>Get the app</button></div>' +
    '<p class="small">' + esc(data.privacy) + '</p>' +
    (data.old_page ? '<p class="small">The older phone page is still set up. <button class="nv-text-btn" type="button" data-old>Manage it</button></p>' : '');
  const by = (selector, act) => box.querySelectorAll(selector).forEach(b => { b.onclick = () => act(b); });
  by('[data-add]', () => addPhone());
  by('[data-get]', () => link(data.get_app));
  by('[data-old]', () => oldCard?.());
  by('[data-change]', b => change(data, data.phones.find(p => p.id === b.dataset.change)));
  by('[data-remove]', async b => {
    const phone = data.phones.find(p => p.id === b.dataset.remove);
    if (!(await N.confirmBox({ title: 'Remove ' + phone.name + '?', text: 'It loses this computer at once, and forgets your chats here and any AI keys it was given the next time it is opened.' +
      (phone.keys.length ? ' If the phone is lost, also replace those keys where you got them.' : ''), ok: 'Remove', cancel: 'Keep', danger: true }))) return;
    b.disabled = true;
    try { draw(await api('/api/phone', { action: 'app_remove', phone: phone.id })); notify(phone.name + ' was removed.'); } catch (error) { b.disabled = false; say(error.message); }
  });
}

function change(data, phone) {
  if (!phone) return;
  const d = named(N.dialog('<h2>' + esc(phone.name) + '</h2>' + levels(phone.level) + keys(data.can, phone.keys) +
    '<div class="actions"><button class="plain" type="button" data-no>Cancel</button><button class="primary" type="button" data-yes>Save</button></div>', 'nv-pa nv-phone'));
  d.querySelector('[data-no]').onclick = () => d.close();
  d.querySelector('[data-yes]').onclick = async e => {
    const button = e.currentTarget; button.disabled = true;
    try {
      draw(await api('/api/phone', { action: 'app_change', phone: phone.id, level: d.querySelector('input[name=level]:checked').value, ...(data.can.length ? { keys: ticked(d) } : {}) }));
      d.close(); notify('Saved.');
    } catch (error) { button.disabled = false; say(error.message); }
  };
  d.querySelector('input[name=level]:checked')?.focus();
}

/* One code does both: the phone's camera opens the page with the app, and the app's own scanner pairs with it. */
function addPhone() {
  if (adding?.open) return;
  const d = adding = named(N.dialog('<h2>Add a phone</h2><div data-part></div>', 'nv-pa nv-phone'));
  const part = d.querySelector('[data-part]');
  let timer = 0;
  d.addEventListener('close', () => { clearInterval(timer); if (adding === d) adding = null; if (!asking) api('/api/phone', { action: 'app_cancel' }).catch(() => {}); });
  const over = (text, again) => {
    clearInterval(timer);
    part.innerHTML = '<p role="alert">' + esc(text) + '</p><div class="actions"><button class="plain" type="button" data-close>Close</button><button class="primary" type="button" data-again>' + again + '</button></div>';
    part.querySelector('[data-close]').onclick = () => d.close();
    part.querySelector('[data-again]').onclick = open;
    part.querySelector('[data-again]').focus();
  };
  const open = async () => {
    part.innerHTML = '<div class="nv-pa-qr" aria-hidden="true"></div><p role="status">Getting the code ready. The first time takes a few seconds, and your computer may ask about its firewall. It works with either answer.</p>';
    let got;
    try { got = await api('/api/phone', { action: 'app_add' }); } catch (error) { return d.open && over(error.message, 'Try again'); }
    if (!d.open) return void api('/api/phone', { action: 'app_cancel' }).catch(() => {});
    part.innerHTML = '<div class="nv-pa-qr">' + got.qr + '</div><p>Scan this with your phone. If JARVIS is not on it yet, the page that opens shows how to get it.</p>' +
      '<p class="small">Already have the app? Open it and press Connect my computer. <span data-left></span></p>' +
      '<div class="actions"><button class="plain" type="button" data-copy>Copy link instead</button><button class="plain" type="button" data-close>Cancel</button></div>';
    part.querySelector('[data-copy]').onclick = () => navigator.clipboard.writeText(got.link).then(() => notify('Copied. Send it only to yourself: it is the key to pairing.'), () => say('Copy did not work.'));
    part.querySelector('[data-close]').onclick = () => d.close();
    part.querySelector('[data-close]').focus();
    const left = part.querySelector('[data-left]');
    const tick = () => {
      const s = Math.max(0, got.until - Math.floor(Date.now() / 1000));
      if (!s) return over('That code ran out.', 'New code');
      left.textContent = 'This code works for ' + (s >= 60 ? Math.ceil(s / 60) + ' min.' : s + ' s.');
    };
    clearInterval(timer); tick(); timer = setInterval(tick, 1000);
  };
  open();
}

/* A phone showed the right code. Only this window can say yes, and only after choosing what the phone may do. */
async function phoneAppPair(event) {
  if (asking?.open) return;
  let data = { can: [] };
  try { data = await api('/api/phone', { action: 'app_show' }); } catch { /* asked without the keys: they can be ticked later */ }
  if (data.waiting && data.waiting.match !== event.match || asking?.open) return;
  const name = String(event.name || 'A phone');
  const d = asking = named(N.dialog('<h2>Pair ' + esc(name) + '?</h2><p>Check that your phone shows this number.</p><p class="nv-pa-match" aria-label="' + String(event.match).split('').join(' ') + '">' + esc(event.match) + '</p>' +
    levels('') + keys(data.can, enough(data.can)) +
    '<div class="actions"><button class="plain" type="button" data-no>Not my phone</button><button class="primary" type="button" data-yes disabled>Pair</button></div>', 'nv-ask nv-pa nv-phone'));
  adding?.close();
  const yes = d.querySelector('[data-yes]');
  d.querySelectorAll('input[name=level]').forEach(i => { i.onchange = () => { yes.disabled = false; }; });
  d.addEventListener('cancel', e => e.preventDefault());
  d.addEventListener('close', () => { if (asking === d) asking = null; });
  const answer = async ok => {
    yes.disabled = d.querySelector('[data-no]').disabled = true;
    try {
      const got = await api('/api/phone', { action: 'app_answer', yes: ok, match: event.match, level: d.querySelector('input[name=level]:checked')?.value || 'chat', keys: ticked(d) });
      d.close(); draw(got);
      notify(ok ? name + ' is paired.' : 'Not paired. That code no longer works.');
    } catch (error) { d.close(); say(error.message); }
  };
  yes.onclick = () => answer(true);
  d.querySelector('[data-no]').onclick = () => answer(false);
  d.querySelector('[data-no]').focus();
}
function phoneAppPairOver(event) { if (asking?.open && !event.paired) { asking.close(); notify('The phone stopped waiting. Add it again when you are ready.'); } }

N.phoneCommand = phoneCommand;
N.phoneAppPair = phoneAppPair;
N.phoneAppPairOver = phoneAppPairOver;
})();
