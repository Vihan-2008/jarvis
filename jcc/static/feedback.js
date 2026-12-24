/* The feedback form, the same one in the app and on the website (scripts/site_release.py copies it there).
   Nothing leaves before Send is pressed, and what goes with the words is listed above that button. It goes by e-mail to
   the maker of JARVIS through Web3Forms. Its key is no secret: all it can do is send that e-mail. The key is read from
   the website's settings.json when Send is pressed, so it can be replaced without a new version of the app.

   In the app this runs in a sealed frame of its own (jcc/gui.py, FEEDBACK_POLICY): it cannot see a chat, a file or the
   app's token, and the app's own page stays unable to reach the internet. */
(() => {
'use strict';
const place = document.getElementById('feedback'); if (!place) return;
const FORM = 'https://api.web3forms.com/submit', ISSUES = 'https://github.com/Vihan-2008/jarvis/issues/new', MOST = 4000;
const KEY = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const { settings, from = '' } = place.dataset, framed = 'framed' in place.dataset;      // from: "JARVIS 1.3.0 on Windows", in the app only
const KINDS = [['Problem', 'Something is wrong', 'What did you do, and what happened instead?'], ['Idea', 'I have an idea', 'What would you like JARVIS to do?'],
  ['Praise', 'Something I like', 'What works well for you?']];
const tell = message => { if (framed) parent.postMessage({ feedback: message }, '*'); };

place.innerHTML = '<form class="fb" novalidate>' +
  '<fieldset class="fb-kinds"><legend>What is it about?</legend>' + KINDS.map(([id, label], i) => '<label><input type="radio" name="kind" value="' + id + '"' + (i ? '' : ' checked') + '><span>' + label + '</span></label>').join('') + '</fieldset>' +
  '<label class="fb-field" for="fb-words"><span>Your message</span></label><textarea id="fb-words" rows="5" maxlength="' + MOST + '" required aria-describedby="fb-wrong fb-room"></textarea>' +
  '<p class="fb-room" id="fb-room" role="status"></p>' +
  '<p class="fb-wrong" id="fb-wrong" role="alert"></p>' +
  '<label class="fb-field" for="fb-mail"><span>Your e-mail <small>Only if you want an answer</small></span></label><input id="fb-mail" type="email" autocomplete="email" maxlength="200" aria-describedby="fb-mail-wrong">' +
  '<p class="fb-wrong" id="fb-mail-wrong" role="alert"></p>' +
  '<label class="fb-trap" aria-hidden="true">Leave this empty <input type="checkbox" name="botcheck" tabindex="-1"></label>' +
  '<div class="fb-goes"><b>What is sent</b><ul><li>Your message, what it is about, and that it comes from ' + (from ? 'the app' : 'this website') + '</li><li data-mail hidden></li>' +
  (from ? '<li><label><input type="checkbox" id="fb-from" checked> <span></span></label></li>' : '') + '</ul>' +
  '<p>Nothing else: no chats, notes or files. It goes by e-mail to the maker of JARVIS and is not made public. Web3Forms, the service that carries it, sees your IP address, as any website does.</p></div>' +
  '<div class="fb-end"><button class="btn primary" type="submit">Send</button><p class="fb-state" role="status"></p></div>' +
  '<div class="fb-failed" hidden><p></p><div class="actions"><button class="btn" type="button" data-copy>Copy my message</button>' +
  (framed ? '' : '<a class="btn" data-issue target="_blank" rel="noopener">Post it on GitHub</a>') + '</div><p class="fb-public">GitHub is public and needs a free account. Your e-mail is left out.</p></div></form>' +
  '<div class="fb-thanks" tabindex="-1" hidden><h2>Thank you</h2><p></p><button class="btn" type="button">Write another</button></div>';

const $ = s => place.querySelector(s), form = $('form'), words = $('#fb-words'), mail = $('#fb-mail'), send = $('[type=submit]'), state = $('.fb-state'), failed = $('.fb-failed'), thanks = $('.fb-thanks');
const kind = () => $('[name=kind]:checked').value;
if (from) $('#fb-from').nextElementSibling.textContent = from;
// Said only near the end: nothing may be cut off without a word.
const room = () => {
  const left = MOST - words.value.length, box = $('#fb-room');
  box.textContent = left > 400 ? '' : left > 0 ? left + (left === 1 ? ' character' : ' characters') + ' left' : 'The message is full. Only the first ' + MOST.toLocaleString('en') + ' characters fit, so check how it ends.';
};
const hint = () => { words.placeholder = KINDS.find(([id]) => id === kind())[2]; };
const grown = () => tell({ height: Math.ceil(place.getBoundingClientRect().height) });
const mailOk = () => !mail.value.trim() || mail.checkValidity();

function wrong(input, box, text) { box.textContent = text; if (text) { input.setAttribute('aria-invalid', 'true'); input.focus(); } else input.removeAttribute('aria-invalid'); }
/* Everything that is sent, and nothing that is not here is. */
function letter(key) {
  const data = new FormData(), put = (name, value) => { if (value) data.append(name, value); };
  put('access_key', key); put('subject', 'JARVIS feedback: ' + kind()); put('from_name', 'JARVIS feedback');
  put('about', kind()); put('message', words.value.trim()); put('email', mail.value.trim());
  put('sent_from', from ? ($('#fb-from').checked ? from : 'the app') : 'the website');
  if ($('[name=botcheck]').checked) put('botcheck', 'true');
  return data;
}
function issue() {
  const text = words.value.trim(), first = text.split('\n')[0], at = ISSUES + '?title=' + encodeURIComponent(kind() + ': ' + (first.length > 70 ? first.slice(0, 70) + '…' : first));
  const whole = at + '&body=' + encodeURIComponent(text + (from && $('#fb-from').checked ? '\n\n' + from : ''));
  return whole.length < 7000 ? whole : at;
}
function offer() { const link = issue(), a = $('[data-issue]'); if (a) a.href = link; tell({ failed: link }); }
function fail(text) { failed.querySelector('p').textContent = text; failed.hidden = false; offer(); grown(); }
const within = (ms, work) => { const stop = new AbortController(), late = setTimeout(() => stop.abort(), ms); return work(stop.signal).finally(() => clearTimeout(late)); };

form.addEventListener('submit', async event => {
  event.preventDefault(); if (send.disabled) return;
  wrong(mail, $('#fb-mail-wrong'), mailOk() ? '' : 'That does not look like an e-mail address. Correct it, or leave it empty.');
  wrong(words, $('#fb-wrong'), words.value.trim() ? '' : 'Write a few words first.');
  grown(); if (!words.value.trim() || !mailOk()) return;
  send.disabled = true; words.readOnly = mail.readOnly = true; failed.hidden = true; tell({ failed: '' }); state.textContent = 'Sending…';
  let why = 'It could not be sent. Check your internet connection and press Send again. Your message is still here.';
  try {
    const set = await within(15000, signal => fetch(settings, { cache: 'no-store', credentials: 'omit', signal }).then(r => (r.ok ? r.json().catch(() => ({})) : {})));
    if (!KEY.test(set.feedback || '')) { why = 'Sending from here is not working at the moment. Your message is still here.'; throw Error('no key'); }
    const got = await within(30000, signal => fetch(FORM, { method: 'POST', headers: { Accept: 'application/json' }, body: letter(set.feedback), credentials: 'omit', signal }));
    const said = await got.json().catch(() => ({}));
    if (!got.ok || said.success !== true) {
      why = got.status === 429 ? 'Too much feedback is arriving just now. Try again later. Your message is still here.' : 'The mail service did not take it. Your message is still here.';
      throw Error('refused');
    }
    const answer = mail.value.trim();
    thanks.querySelector('p').textContent = answer ? 'Your message was sent. If it needs an answer, it comes to ' + answer + '.' : 'Your message was sent.';
    form.hidden = true; thanks.hidden = false; words.value = ''; room(); thanks.focus(); tell({ sent: true });
  } catch { fail(why); }
  state.textContent = ''; send.disabled = false; words.readOnly = mail.readOnly = false; grown();
});
form.addEventListener('input', () => {
  hint(); room(); if (!failed.hidden) offer();                               // (the GitHub post is what the form says now, not what it said when sending failed)
  const row = $('[data-mail]'); row.hidden = !mail.value.trim(); row.textContent = 'Your e-mail address, for an answer';
  if (words.value.trim()) wrong(words, $('#fb-wrong'), ''); if (mailOk()) wrong(mail, $('#fb-mail-wrong'), ''); grown();
});
thanks.querySelector('button').addEventListener('click', () => { thanks.hidden = true; form.hidden = false; words.focus(); grown(); });
$('[data-copy]').addEventListener('click', event => {
  const button = event.currentTarget; words.focus({ preventScroll: true }); words.select();
  const copied = document.execCommand('copy'); button.textContent = copied ? 'Copied' : 'Copy it from the box'; if (copied) button.focus({ preventScroll: true }); setTimeout(() => { button.textContent = 'Copy my message'; }, 2500);
});
hint();
if (framed) {
  addEventListener('message', event => {
    if (event.source !== parent || !event.data?.open) return;
    const root = document.documentElement; root.dataset.theme = event.data.open === 'light' ? 'light' : 'dark';
    for (const [name, colour] of Object.entries(event.data.colours || {})) if (/^[a-z0-9-]+$/.test(name) && colour) root.style.setProperty('--' + name, colour);
    if (form.hidden) { thanks.hidden = true; form.hidden = false; }                     // (sent last time: a new one starts)
    words.focus(); grown();
  });
  addEventListener('keydown', event => { if (event.key === 'Escape') tell({ close: true }); });
  addEventListener('resize', grown); tell({ ready: true }); grown();
}
})();
