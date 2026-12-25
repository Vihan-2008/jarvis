/* Moving to another computer (jcc/moving.py): everything in one protected file, and bringing that in on the other one.
   Opened from Settings (Chats & memory), from first-time setup, and with /move. What the service is doing is the only
   state there is: closed and opened again, the box shows where things are. */
(() => {
'use strict';
const N = window.Nova; if (!N || !N.dialog || document.body.classList.contains('nv-mini')) return;
const { icon, el, notify } = N;
const move = (action, more = {}) => api('/api/move', { action, ...more });
const count = (n, one, many) => (Number(n) || 0).toLocaleString() + ' ' + (Number(n) === 1 ? one : many);
const size = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n >= 1e6 ? Math.round(n / 1e6) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB';
const and = rows => rows.length > 1 ? rows.slice(0, -1).join(', ') + ' and ' + rows.at(-1) : rows[0] || '';
const list = rows => '<ul>' + rows.map(r => '<li>' + esc(r) + '</li>').join('') + '</ul>';
const more = (title, rows) => rows.length ? '<details><summary>' + esc(title) + '</summary>' + list(rows) + '</details>' : '';
const GOING = { counting: 'Looking at what there is to take…', saving: 'Saving…', checking: 'Reading the file back to be sure it is whole…', reading: 'Checking the file from beginning to end…', copying: 'Unpacking…', joining: 'Putting everything in its place…', skills: 'Checking the skills that came along…' };
const STOPS = ['counting', 'saving', 'checking', 'reading', 'copying'];
const HERE = ['ready', 'copying', 'joining', 'skills', 'done', 'reading'];          // (states that belong to bringing in)
const box = (name, title, about, on) => '<label class="nv-mv-check"><input type="checkbox" name="' + name + '"' + (on ? ' checked' : '') + '><span><b>' + esc(title) + '</b><small>' + esc(about) + '</small></span></label>';
const place = (name, label, value, hint) => '<label>' + label + '<span class="nv-mv-pick"><input name="' + name + '" spellcheck="false" autocomplete="off" value="' + esc(value) + '" placeholder="' + hint + '"><button class="plain" type="button" data-m="' + name + '">Choose…</button></span></label>';
const acts = (...all) => '<div class="actions">' + all.filter(Boolean).join('') + '</div>';
const button = (what, label, main) => '<button type="button" class="' + (main ? 'primary' : 'plain') + '" data-m="' + what + '">' + label + '</button>';
const bad = text => '<p class="nv-mv-bad" role="alert">' + esc(text || '') + '</p>';
let open = null;

/* ---------- what each moment looks like ---------- */
function taking(got) {
  const c = got.counts, what = and([count(c.chats, 'chat', 'chats'), count(c.notes, 'note', 'notes'), ...(c.files ? [count(c.files, 'file', 'files')] : [])]);
  return '<h2 tabindex="-1">Take JARVIS to another computer</h2><p>One protected file with your ' + esc(what) + ', what I remember, your projects’ chats, settings, look, skills, reminders and routines. Nothing changes here.</p>' +
    '<form>' + place('folder', 'Where to save it', open.folder || '', 'A USB drive or your cloud folder') +
    (c.private ? box('private', 'Also take ' + count(c.private, 'private thing', 'private things'), 'Notes marked private or kept on this computer, and chats that used them. Without this they stay here.', false) : '') +
    '<p class="small">About ' + size(got.size_open) + '. Sign-ins, keys, your voice and paired phones are never in the file.' + (c.large ? ' ' + esc(count(c.large, 'very large file stays', 'very large files stay')) + ' here.' : '') + '</p>' +
    bad(open.error) + acts(button('close', 'Cancel'), '<button class="primary">Save the file</button>') + '</form>';
}
function saved(got) {
  return '<h2 tabindex="-1">Your file is ready</h2><p>“' + esc(got.file) + '” (' + size(got.size) + ') is in ' + esc(got.folder) + '.</p>' +
    '<p>This code opens it. Write it down or take a photo of it now:</p><output class="nv-mv-code" aria-label="Code">' + esc(got.code) + '</output>' +
    '<p class="nv-mv-warn">Without the code nobody can open the file, not even JARVIS. If you lose it, save a new file from this computer. Do not keep the code next to the file.</p>' +
    (got.skipped ? '<p>' + esc(count(got.skipped, 'file', 'files')) + ' could not be read and stayed here.</p>' : '') +
    '<h3>On the other computer</h3><ol><li>Install JARVIS and open it.</li><li>Choose <b>I’m moving from another computer</b>.</li><li>Pick the file and type the code.</li></ol>' +
    acts(button('copy', 'Copy the code'), button('kept', 'I have the code', true));
}
function choosing() {
  return '<h2 tabindex="-1">Bring JARVIS over</h2><p>On your other computer, open Settings, Chats &amp; memory, and press <b>Save a file to move</b>. Then choose that file here.</p>' +
    '<form>' + place('file', 'The file', open.file || '', 'JARVIS ….jarvis') +
    '<label>Its code<input name="code" class="nv-mv-type" spellcheck="false" autocomplete="off" autocapitalize="characters" maxlength="60" placeholder="XXXXX-XXXXX-XXXXX-XXXXX-XXXXX" value="' + esc(open.code || '') + '"></label>' +
    bad(open.error) + acts(button('close', 'Cancel'), '<button class="primary">Open the file</button>') + '</form>';
}
function showing(got) {
  const c = got.counts, l = got.lists, from = got.from, lines = [];
  const say = (n, one, many) => { if (n) lines.push(count(n, one, many)); };
  say(c.chats, 'chat', 'chats'); say(c.notes, 'note', 'notes'); say(c.files, 'file', 'files'); say(c.things, 'page or picture', 'pages and pictures'); say(l.projects, 'project with its threads', 'projects with their threads');
  say(l.reminders, 'reminder', 'reminders'); say(l.routines, 'paused routine', 'paused routines'); say(l.steps, 'automatic step (switched off)', 'automatic steps (switched off)'); say(l.commands, 'command of yours', 'commands of yours'); say(l.holograms, 'hologram you made', 'holograms you made'); say(c.skills, 'skill pack (switched off)', 'skill packs (switched off)'); say(l.learned, 'thing learned from you', 'things learned from you');
  const when = from.at ? new Date(from.at * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '';
  return '<form><h2 tabindex="-1">This is what the file holds</h2><p>From “' + esc(from.computer || 'another computer') + '”' + (from.system ? ' (' + esc(from.system) + ')' : '') + (when ? ', saved ' + esc(when) : '') + '. Nothing has been brought in yet.</p>' + (lines.length ? '<p class="nv-mv-holds">' + esc(and(lines)) + '.</p>' : '<p>There is almost nothing in it.</p>') +
    '<p>' + (got.before ? 'This file was brought in here before. Only what is missing comes in: what you changed or deleted here since stays as it is.' : c.both ? esc(count(c.both, 'note is', 'notes are')) + ' different here. Both are kept; the one from the file is marked “from your other computer”.' : 'Nothing that is here already is replaced.') + '</p>' + more('Notes that are different here', got.both || []) +
    ((got.follow || []).length ? '<details><summary>Read what JARVIS would remember and follow</summary><div class="nv-mv-follow">' + got.follow.map(f => '<h3>' + esc(f.title) + '</h3>' + list(f.rows)).join('') + '</div></details>' : '') +
    (c.refused ? '<p class="nv-mv-warn">' + esc(count(c.refused, 'thing', 'things')) + ' in the file will be left out, because JARVIS does not take that kind of file.</p>' : '') +
    box('settings', 'Use the settings and look from that computer', got.fresh ? 'Voice, model, theme and how JARVIS talks to you.' : 'They replace the ones you chose here: voice, model, theme and how JARVIS talks to you.', got.fresh) +
    (c.private ? box('private', 'Also bring in ' + count(c.private, 'private thing', 'private things'), 'They stay private here too.', false) : '') +
    '<p class="small">Only bring in a file you made yourself: JARVIS will remember what is in it.</p>' + bad(open.error) + acts(button('forget', 'Cancel'), '<button class="primary">Bring it in</button>') + '</form>';
}
function finished(got) {
  const r = got.last || {}, a = r.added || {}, n = r.notes || {}, came = (n.added || 0) + (n.updated || 0), all = came + (n.same || 0);
  const also = [[a.hq, 'project with its threads', 'projects with their threads'], [a.things, 'page or picture', 'pages and pictures'], [a.reminders, 'reminder', 'reminders'], [a.learned, 'thing learned from you', 'things learned from you'], [a.holograms, 'hologram you made', 'holograms you made'], [a.skills, 'skill pack', 'skill packs']].filter(x => x[0]).map(x => count(...x));
  if (r.looks) also.push('your settings and look');
  const places = (r.projects || []).map(p => p.name + ': ' + p.path + (p.here ? '' : ' (not found on this computer)'));
  return '<h2 tabindex="-1">' + (r.stayed ? 'Your things are here' : 'Everything is here') + '</h2><p>' + (came || n.files ? esc(and([count(all, 'note or chat', 'notes and chats'), ...(n.files ? [count(n.files, 'file', 'files')] : [])])) + ' from your other computer ' + (all + (n.files || 0) === 1 ? 'is' : 'are') + ' here' + (n.same ? ', ' + esc(count(n.same, 'of which was here already', 'of which were here already')) : '') + (n.both ? ', ' + esc(count(n.both, 'as a second version next to yours', 'as second versions next to yours')) : '') + '.' : 'Your notes and chats were here already.') + (also.length ? ' Also ' + esc(and(also)) + '.' : '') + '</p>' +
    (r.stayed ? '<p>' + esc(count(r.stayed, 'private thing was', 'private things were')) + ' left out, as you chose. To have them, bring the file in again and tick that box.</p>' : '') +
    '<h3>Look at what JARVIS may do</h3><p>How much it asks first, whether it may control this computer, and Live mode did not come over. Choose that again in Settings, Assistant.</p>' +
    ((r.signins || []).length ? '<h3>Sign in again</h3><p>Sign-ins stay on the computer they were made on. You had:</p>' + list(r.signins) : '') +
    (places.length ? '<h3>Open your project folders again</h3><p>Copy the folders over yourself, then add each one under Projects.</p>' + list(places) : '') +
    ((r.off || []).length ? '<h3>Switch on when you are ready</h3>' + list(r.off) : '') +
    ((r.left || []).length || r.refused || n.failed ? '<h3>What did not come over</h3>' + list([...(r.left || []), ...(r.refused || n.failed ? [count((r.refused || 0) + (n.failed || 0), 'file that JARVIS does not take or could not write', 'files that JARVIS does not take or could not write')] : [])]) : '') +
    acts(button('finish', 'Done', true));
}
function going(got) {
  const part = got.total && got.state !== 'joining' ? Math.min(100, Math.round(100 * got.done / got.total)) : null;
  if (!open.box.querySelector('[data-going]')) {
    draw('<h2 tabindex="-1">' + (HERE.includes(got.state) ? 'Bringing JARVIS over' : 'Take JARVIS to another computer') + '</h2><div data-going><p role="status"></p><progress max="100" aria-label="How far it is"></progress></div>' + acts('<button type="button" class="plain" data-m="stop">Stop</button>'));
  }
  const said = open.box.querySelector('[role=status]'), words = GOING[got.state] || 'Working…'; if (said.textContent !== words) said.textContent = words;
  const bar = open.box.querySelector('progress'); if (part === null) bar.removeAttribute('value'); else bar.value = part;
  open.box.querySelector('[data-m=stop]').hidden = !STOPS.includes(got.state);
}

/* ---------- the box ---------- */
function draw(html) { open.box.innerHTML = html; open.drawn = ''; open.box.scrollTop = 0; open.box.querySelector('h2')?.focus({ preventScroll: true }); }
function paint(got) {
  if (!open) return;
  open.now = got; clearTimeout(open.next);
  if (got.running) { going(got); open.next = setTimeout(look, 400); return; }
  open.done = false;
  const failed = got.state === 'failed' ? got.error : got.state === 'stopped' ? 'Stopped. Nothing was changed.' : '';
  if (failed && !open.shown) { open.shown = true; open.error = failed; }
  if (got.waiting) return draw('<h2 tabindex="-1">The move is not finished</h2><p>JARVIS was interrupted while it was putting things in their place. Nothing is lost, and nothing comes in twice.</p>' + bad(open.error) + acts(button('close', 'Later'), button('on', 'Carry on', true)));
  if (got.state === 'saved') return draw(saved(got));
  if (got.state === 'ready') return draw(showing(got));
  if (got.state === 'done' || open.way === 'in' && got.last?.at) { open.done = true; return draw(finished(got)); }
  if (!open.way) return draw('<h2 tabindex="-1">Move to another computer</h2><p>Which computer is this?</p>' + acts(button('new', 'The new one'), button('old', 'The one I have used until now', true)));
  if (open.way === 'in') return draw(choosing());
  if (got.state === 'asked') { open.asked = got; return draw(taking(got)); }
  if (open.asked) return draw(taking(open.asked));
  if (failed) return draw('<h2 tabindex="-1">Take JARVIS to another computer</h2>' + bad(open.error) + acts(button('close', 'Close'), button('again', 'Try again', true)));
  void run('look');
}
async function look() { if (!open) return; try { paint(await move('status')); } catch { if (open) open.next = setTimeout(look, 2000); } }
async function run(action, extra) {
  open.error = ''; open.shown = false;
  const was = open, on = document.activeElement, buttons = [...open.box.querySelectorAll('button')]; buttons.forEach(b => { b.disabled = true; });
  try { const got = await move(action, extra); if (open === was) paint(got); return true; }
  catch (error) { if (open !== was) return false; open.error = error.message; buttons.forEach(b => { b.disabled = false; }); const said = open.box.querySelector('.nv-mv-bad'); if (said) said.textContent = error.message; else notify(error.message);
    const again = action === 'open' ? open.box.querySelector('[name=code]') : on; if (again?.isConnected) again.focus?.(); return false; }
}
// The computer's own window for choosing; where it does not open, the path can be typed.
async function choose(what) {
  const input = open.box.querySelector('[name=' + what + ']'); if (!input) return '';
  const pick = open.box.querySelector('[data-m=' + what + ']'); pick.disabled = true;
  try { const got = (await move(what === 'file' ? 'pick' : 'folder')).path; if (got && open) { open[what] = input.value = got; const said = open.box.querySelector('.nv-mv-bad'); if (said) said.textContent = ''; } }
  catch (error) { const said = open?.box.querySelector('.nv-mv-bad'); if (said) said.textContent = what === 'file' ? 'The window for choosing a file did not open. Type where the file is instead.' : error.message; }
  pick.disabled = false; return input.value;
}
async function press(what) {
  if (what === 'close') return open.dialog.close();
  if (what === 'folder' || what === 'file') { await choose(what); return void open?.box.querySelector('[name=' + (what === 'file' ? 'code' : 'folder') + ']')?.focus(); }
  if (what === 'copy') { try { await navigator.clipboard.writeText(open.now.code); notify('The code is copied.'); } catch { notify('It could not be copied. Write it down instead.'); } return; }
  if (what === 'kept' || what === 'forget') return void away(() => open?.dialog.close());
  if (what === 'new' || what === 'old') { open.way = what === 'new' ? 'in' : 'out'; return paint({ ...open.now }); }
  if (what === 'again') return void run('look');
  if (what === 'stop') return void run('stop');
  if (what === 'on') return void run('bring', {});
  // Chats, notes and the look are read anew. Setup, when it is open, goes on where it was.
  if (what === 'finish') return open.dialog.close();
}
// Puts away what is shown, and draws nothing in its place.
async function away(then) { try { await move('forget'); then(); } catch (error) { notify(error.message); } }
async function send(form) {
  const value = name => form.querySelector('[name=' + name + ']')?.value.trim() || '', on = name => !!form.querySelector('[name=' + name + ']')?.checked;
  if (open.now.state === 'ready') return void run('bring', { settings: on('settings'), private: on('private') });
  if (open.way === 'in') {
    const file = value('file') || await choose('file'); if (!file || !open) return;
    open.file = file; open.code = value('code'); await run('open', { path: file, code: open.code }); return;
  }
  const wanted = on('private'), folder = value('folder') || await choose('folder'); if (!folder || !open) return;
  open.folder = folder; await run('save', { path: folder, private: wanted });
}
/* way: "out" saves a file, "in" brings one in; without one it asks. */
N.move = way => {
  if (open) return;
  const dialog = N.dialog('<div class="nv-mv"><p class="small" role="status"><i class="nv-spin"></i> One moment…</p></div>', 'nv-move'), mine = open = { dialog, box: dialog.querySelector('.nv-mv'), way, now: {}, next: 0 };
  dialog.setAttribute('aria-label', way === 'in' ? 'Bring JARVIS over' : 'Take JARVIS to another computer');
  dialog.addEventListener('click', e => { const b = e.target.closest('[data-m]'); if (b) void press(b.dataset.m); });
  dialog.addEventListener('submit', e => { e.preventDefault(); void send(e.target); });
  dialog.addEventListener('close', () => { clearTimeout(mine.next); if (open === mine) open = null;
    // (However the last screen is closed, it was seen. First-time setup says that the things are here.)
    if (mine.done) return void away(() => { try { sessionStorage.setItem('nv-moved', '1'); } catch {} location.reload(); });
    for (const c of cards) void c(); });
  void move('status').then(got => {
    if (open !== mine) return;
    // (A file that was shown and never brought in, or a way that was left: this starts from its own beginning.)
    if (!got.running && !got.waiting && ['ready', 'asked', 'failed', 'stopped'].includes(got.state) && (way !== 'in' || !HERE.includes(got.state))) got = { ...got, state: 'idle' };
    paint(got);
  }).catch(error => { if (open === mine) mine.box.innerHTML = '<h2 tabindex="-1">That did not work</h2><p>' + esc(error.message) + '</p>' + acts(button('close', 'Close')); });
};

/* ---------- the card in Settings, under the notes ---------- */
const cards = new Set();
function card(spot) {
  const fill = async () => {
    if (!spot.isConnected) return void cards.delete(fill);
    let got = {}; try { got = await move('status'); } catch {}
    const words = got.running && got.state !== 'counting' ? ['It is going on now.', 'Show how far it is', HERE.includes(got.state) ? 'in' : 'out'] : got.waiting ? ['The last move is not finished. Nothing is lost.', 'Carry on…', 'in'] : got.state === 'saved' ? ['Your file is saved. Its code is shown until you say you have it, or JARVIS is closed.', 'Show the code', 'out'] : null;
    const held = spot.contains(document.activeElement);
    spot.innerHTML = '<h3>Move to another computer</h3><p>Save everything in one protected file, then open it in JARVIS on the other computer. It works between Windows and Mac.</p>' + (words ? '<p>' + words[0] + '</p>' : '') + '<div class="settings-buttons">' +
      (words ? '<button class="primary" type="button" data-way="' + words[2] + '">' + words[1] + '</button>' : '<button class="primary" type="button" data-way="out">' + icon('down') + 'Save a file to move…</button><button class="plain" type="button" data-way="in">Bring in a file…</button>') + '</div>';
    if (held) spot.querySelector('button').focus();
  };
  spot.addEventListener('click', e => { const b = e.target.closest('[data-way]'); if (b) N.move(b.dataset.way); });
  cards.add(fill); void fill();
}
const earlier = window.mountMemorySettings;
window.mountMemorySettings = () => { earlier?.(); const spot = el('div', { class: 'settings-box nv-nt-card', id: 'move-settings' }), notes = document.getElementById('vault-settings'); if (notes) notes.after(spot); else document.getElementById('settings-body').prepend(spot); card(spot); };
})();
