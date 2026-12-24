/* The owner's notes, in JARVIS itself (jcc/notes.py, jcc/vaults.py): read, searched and written without another app.
   /notes fills the middle of the window, as Artifacts does. What is written is saved by itself a moment after typing
   stops; the Inbox only with Done, because JARVIS starts on what is in it. The card in Settings, Chats & memory, says
   where the notes are kept and brings them over from Obsidian. */
(() => {
'use strict';
const N = window.Nova; if (!N || !N.dialog || document.body.classList.contains('nv-mini')) return;
const { icon, el, notify, confirmBox, ask } = N;
const body = document.body, center = document.querySelector('.center'); if (!center) return;
const count = (n, one, many) => (Number(n) || 0).toLocaleString() + ' ' + (Number(n) === 1 ? one : many);
const when = at => { const s = Math.max(0, Date.now() / 1000 - at), d = new Date(at * 1000); return s < 60 ? 'just now' : s < 3600 ? Math.round(s / 60) + ' min ago' : s < 86400 ? Math.round(s / 3600) + ' h ago'
  : d.toLocaleDateString([], { day: 'numeric', month: 'short', ...(d.getFullYear() === new Date().getFullYear() ? {} : { year: 'numeric' }) }); };
const notes = (action, more = {}) => api('/api/notes', { action, ...more }), vault = (action, more = {}) => api('/api/vault', { action, ...more });
const outside = window.NovaNoteLink;                       // (how a note is opened where Obsidian has the vault)

/* ---------------------------------------------------------------- where the notes are, and bringing them over */
const cards = new Set();
const GOING = { looking: 'Looking through your notes…', copying: 'Copying your notes…', waiting: 'Copied. Waiting for JARVIS to finish what it is doing…', finishing: 'Almost done…' };
function went(run) {
  if (!run || !run.at) return '';
  const added = (run.added || 0) + (run.updated || 0), left = [];
  if (run.state === 'failed') return '<p class="nv-nt-went bad">The import did not finish. ' + esc(run.error || '') + ' Press the button to carry on from where it stopped.</p>';
  if (run.state === 'stopped') return '<p class="nv-nt-went">The import was stopped. What was copied is kept; press the button to carry on.</p>';
  if (run.state !== 'done') return '';
  if (run.private || run.private_files) left.push(count((run.private || 0) + (run.private_files || 0), 'private note or file was', 'private notes and files were') + ' not copied.');
  if (run.both) left.push(count(run.both, 'note has', 'notes have') + ' two versions; the second is marked “from Obsidian”.');
  if (run.failed) left.push(count(run.failed, 'note', 'notes') + ' could not be read and stayed behind.');
  return '<p class="nv-nt-went ok">' + (added || run.files ? 'Brought in ' + count(added, 'note', 'notes') + (run.files ? ' and ' + count(run.files, 'picture or file', 'pictures and files') : '') + ' from “' + esc(run.name) + '”, ' + esc(when(run.at)) + '.'
    : '“' + esc(run.name) + '” was checked ' + esc(when(run.at)) + ': everything is already here.') + (left.length ? ' ' + left.map(esc).join(' ') : '') + '</p>';
}
function drawCard(card, got) {
  const { box, short } = card, found = got.found || card.found || [], run = got.import || {}; card.found = found; card.now = got;
  if (got.running) {
    const part = run.state === 'copying' && run.total ? Math.min(100, Math.round(100 * run.done / run.total)) : null;
    if (!box.querySelector('.nv-nt-run')) box.innerHTML = '<h3>Importing your notes</h3><div class="nv-nt-run"><p role="status"></p><progress max="100"></progress></div><div class="settings-buttons"><button class="plain" type="button" data-v="stop">Stop</button></div>';
    box.querySelector('p').textContent = (GOING[run.state] || 'Working…') + (part === null ? '' : ' ' + Number(run.done).toLocaleString() + ' of ' + Number(run.total).toLocaleString());
    const bar = box.querySelector('progress'); if (part === null) bar.removeAttribute('value'); else bar.value = part;
    clearTimeout(card.next); card.next = setTimeout(() => refreshCard(card), 600); return;
  }
  const chosen = found.length ? (found.length > 1 ? '<label>Vault<select data-vault>' + found.map(v => '<option value="' + esc(v.path) + '">' + esc(v.name) + ' (' + esc(count(v.notes, 'note', 'notes')) + ')</option>').join('') + '</select></label>'
    : '<p>Found “' + esc(found[0].name) + '” with ' + esc(count(found[0].notes, 'note', 'notes')) + '.</p>') : '';
  const kept = '<p>This is a copy: nothing in Obsidian changes. Notes in a Private folder or marked private are not copied.</p>';
  const importing = '<h4>Bring your notes over from Obsidian</h4>' + chosen + kept + went(run) + '<div class="settings-buttons"><button class="primary" type="button" data-v="import">' + icon('down') + 'Import from Obsidian</button>' +
    (found.length ? '<button class="plain" type="button" data-v="other">Choose another folder…</button>' : '') + '</div>';
  if (short) { box.innerHTML = importing; return; }
  const place = '<div class="settings-path">' + esc(got.path) + '</div>', open = '<button class="plain" type="button" data-v="notes">Open notes</button><button class="plain" type="button" data-v="open">Show folder</button>';
  if (got.fixed) box.innerHTML = '<h3>Your notes</h3><p>This copy of JARVIS was started with a notes folder of its own choosing, so it cannot be changed here.</p>' + place + '<div class="settings-buttons">' + open + '</div>';
  else if (got.own) box.innerHTML = '<h3>Your notes</h3><p>Your notes, chats and what JARVIS remembers are kept in its own folder on this computer. No other app is needed.</p>' + place + '<div class="settings-buttons">' + open + '</div>' + importing +
    '<h4>Prefer to write in Obsidian?</h4><p>JARVIS can keep its notes in an Obsidian vault instead. What is in its own folder now stays there.</p><div class="settings-buttons"><button class="plain" type="button" data-v="use">Use an Obsidian vault…</button></div>';
  else box.innerHTML = '<h3>Your notes</h3><p>JARVIS keeps its notes in ' + (got.obsidian ? 'your Obsidian vault' : 'the folder') + ' “' + esc(got.name) + '”.</p>' + place + '<div class="settings-buttons">' + open + '</div>' +
    '<h4>Use JARVIS without Obsidian</h4><p>Your notes and chats are copied into JARVIS, which uses that copy from then on. “' + esc(got.name) + '” stays exactly as it is. Notes in a Private folder or marked private are not copied.' + (got.backup ? ' The GitHub backup stays with “' + esc(got.name) + '” and does not cover the copy.' : '') + '</p>' + went(run) +
    '<div class="settings-buttons"><button class="primary" type="button" data-v="import">' + icon('down') + (got.obsidian ? 'Import from Obsidian' : 'Import into JARVIS') + '</button><button class="plain" type="button" data-v="own">' + (got.kept ? 'Go back to JARVIS’s own notes' : 'Start with empty notes instead') + '</button></div>';
}
async function refreshCard(card, looking) {
  if (!card.box.isConnected) { cards.delete(card); return; }
  const was = card.now?.running;
  try { let got = await vault(looking ? 'found' : 'status'); if (was && !got.running) { got = await vault('found'); } drawCard(card, got); }
  catch (error) { if (!card.now) card.box.innerHTML = '<h3>Your notes</h3><p class="error">' + esc(error.message) + '</p><div class="settings-buttons"><button class="plain" type="button" data-v="again">Try again</button></div>'; else { clearTimeout(card.next); card.next = setTimeout(() => refreshCard(card), 3000); } }
}
function vaultCard(box, short = false) {
  const card = { box, short, found: null, now: null, next: 0 }; cards.add(card);
  box.classList.add('nv-nt-card'); box.innerHTML = (short ? '' : '<h3>Your notes</h3>') + '<p class="small"><i class="nv-spin"></i> Looking…</p>';
  box.addEventListener('click', async e => {
    const b = e.target.closest('[data-v]'); if (!b) return;
    const what = b.dataset.v; if (what === 'again') return void refreshCard(card, true);
    const buttons = [...box.querySelectorAll('button')]; buttons.forEach(x => { x.disabled = true; });
    try {
      if (what === 'notes') { box.closest('dialog')?.close(); await openNotes(); }
      else if (what === 'open') await vault('open');
      else if (what === 'stop') drawCard(card, await vault('stop'));
      else if (what === 'import' || what === 'other') {
        let path = what === 'other' ? '' : card.now.own ? box.querySelector('[data-vault]')?.value || card.found[0]?.path || '' : card.now.path;
        if (!path) path = (await vault('browse')).path;
        if (path) drawCard(card, await vault('import', { path }));
      } else if (what === 'own') {
        if (await confirmBox({ title: card.now.kept ? 'Go back to JARVIS’s own notes?' : 'Start with empty notes?', text: 'JARVIS stops using “' + card.now.name + '” and ' + (card.now.kept ? 'goes back to the notes in its own folder.' : 'starts with empty notes of its own.') + ' Your chats and what JARVIS remembers stay in “' + card.now.name + '”; you can bring them over later.', ok: card.now.kept ? 'Go back' : 'Start empty' })) { await vault('use', { path: '' }); await refreshCard(card, true); }
      } else if (what === 'use') {
        const path = await pickVault(card.found); if (path) { await vault('use', { path }); await refreshCard(card, true); notify('JARVIS now keeps its notes in that vault.'); }
      }
    } catch (error) { toast(error.message); }
    buttons.forEach(x => { x.disabled = false; });
  });
  refreshCard(card, true); return card;
}
function pickVault(found) {
  return new Promise(resolve => {
    const d = N.dialog('<form method="dialog"><h2>Use an Obsidian vault</h2><p>JARVIS will read and write its notes, chats and memory there. What is in JARVIS’s own folder now stays there and is not copied.</p>' +
      (found.length ? '<label>Vault<select>' + found.map(v => '<option value="' + esc(v.path) + '">' + esc(v.name) + '</option>').join('') + '<option value="">Another folder…</option></select></label>' : '') +
      '<div class="actions"><button type="button" class="plain">Cancel</button><button class="primary">' + (found.length ? 'Use this vault' : 'Choose its folder…') + '</button></div></form>');
    let done = false; const finish = v => { if (!done) { done = true; resolve(v); } if (d.open) d.close(); };
    d.querySelector('.plain').onclick = () => finish('');
    d.querySelector('form').onsubmit = async e => { e.preventDefault(); let path = d.querySelector('select')?.value || ''; if (!path) try { path = (await vault('browse')).path; } catch (error) { toast(error.message); } if (path) finish(path); };
    d.addEventListener('close', () => finish(''));
  });
}
// The card is the first thing under Settings, Chats & memory.
const earlierMount = window.mountMemorySettings;
window.mountMemorySettings = () => { const box = el('div', { class: 'settings-box', id: 'vault-settings' }); document.getElementById('settings-body').prepend(box); vaultCard(box); earlierMount?.(); };

/* ---------------------------------------------------------------- the notes themselves */
const view = el('section', { id: 'nv-notes', class: 'nv-notes hidden', 'aria-label': 'Notes' },
  '<div class="nv-nt-side"><div class="nv-nt-head"><h1>Notes</h1><button type="button" class="nv-icon" data-n="new" aria-label="New note" data-tip="New note">' + icon('plus') + '</button>' +
  '<button type="button" class="nv-icon" data-n="menu" aria-label="More for your notes" data-tip="Import, folder">' + icon('more') + '</button><button type="button" class="nv-icon" data-n="close" aria-label="Close notes" data-tip="Back to the chat">' + icon('x') + '</button></div>' +
  '<div class="nv-nt-find"><input type="search" maxlength="200" placeholder="Search notes and chats" aria-label="Search notes and chats"><select aria-label="Folder"></select></div><div class="nv-nt-list" role="list"></div></div>' +
  '<div class="nv-nt-main"><div class="nv-nt-page"></div></div>');
center.append(view);
const list = view.querySelector('.nv-nt-list'), search = view.querySelector('input'), folderPick = view.querySelector('.nv-nt-find select'), page = view.querySelector('.nv-nt-page');
let open = false, listed = 0, opening = 0, folder = '', note = null, area = null, typed = 0, saving = null, saveable = false;

async function load(quiet) {
  const mine = ++listed, query = search.value.trim();
  let got; try { got = await notes('list', { query, folder }); } catch (error) { if (mine === listed && !quiet) list.innerHTML = '<p class="nv-nt-none">' + esc(error.message) + '</p>'; return; }
  if (mine !== listed) return;
  const names = got.folders.filter(f => f.name);
  if (folder && !names.some(f => f.name === folder)) folder = '';
  folderPick.innerHTML = '<option value="">All folders</option>' + names.map(f => '<option value="' + esc(f.name) + '">' + esc(f.name) + ' (' + Number(f.notes).toLocaleString() + ')</option>').join(''); folderPick.value = folder;
  const at = list.scrollTop;
  list.innerHTML = got.notes.map(row => '<div role="listitem"><button type="button" class="nv-nt-row" data-note="' + esc(row.path) + '"' + (row.chat ? ' data-chat="' + esc(row.chat) + '"' : '') + '><b>' + (row.private ? '<span class="nv-nt-lock" aria-label="Private">' + icon('shield') + '</span>' : row.chat ? icon('chat') : '') + '<span>' + esc(row.title) + '</span></b>' +
    (row.found ? '<span class="nv-nt-found">' + esc(row.found) + '</span>' : '') + '<small>' + esc([row.chat ? 'Chat' : row.folder, when(row.at)].filter(Boolean).join(' · ')) + '</small></button></div>').join('') ||
    '<p class="nv-nt-none">' + (query ? 'Nothing matches “' + esc(query) + '”.' : 'No notes here yet.') + '</p>';
  if (!query && got.total > got.notes.length) list.append(el('p', { class: 'nv-nt-none' }, 'These are the latest ' + got.notes.length + ' of ' + Number(got.total).toLocaleString() + '. Search to find the others.'));
  if (quiet) list.scrollTop = at; mark();
}
const mark = () => list.querySelectorAll('.nv-nt-row').forEach(b => { const on = !!note && b.dataset.note === note.path; b.classList.toggle('on', on); if (on) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current'); });

function start() {
  note = null; area = null; view.classList.remove('nv-nt-reading'); mark();
  page.innerHTML = '<div class="nv-nt-start"><h2>Your notes, kept on this computer</h2><p>Pick a note on the left, or write a new one. JARVIS uses what is here to answer you. Its own search and note tools leave out notes in a Private folder or marked private, but commands and coding agents it runs can see any file you can.</p><div class="settings-buttons"><button class="primary" type="button" data-n="new">' + icon('plus') + 'New note</button></div><div class="nv-nt-offer"></div></div>';
  vault('status').then(got => { const offer = page.querySelector('.nv-nt-offer'); if (offer && got.own && !got.fixed && (got.running || !got.import?.at || got.import.state !== 'done')) vaultCard(offer, true); }).catch(() => {});
}

// Obsidian's ways of writing, turned into what the chat's own formatter knows: pictures, embedded notes, boxes to tick.
const shown = new Map();
function render(text) {
  const pictures = []; let fence = '';
  const hold = (name, alt) => { pictures.push(name); return '![' + String(alt || name).replace(/[[\]]/g, '') + '](jarvis-image:' + (pictures.length - 1).toString(16).padStart(16, '0') + ')'; };
  let begun = false;                                       // (a first heading that only says the note's name again is left out)
  const lines = text.split('\n').map((line, n) => {
    if (!begun && line.trim()) { begun = true; if (line.replace(/^#\s+/, '').trim() === note.title && line.startsWith('#')) return ''; }
    const f = line.match(/^\s*(```|~~~)/); if (f) { fence = fence ? '' : f[1]; return line.replace('~~~', '```'); } if (fence) return line;
    return line.replace(/^(\s*(?:[-*+]|\d+[.)])\s+)\[([ xX])\]\s/, (_, before, on) => before + '\u0002' + n + (on === ' ' ? 'o' : 'x') + '\u0002 ').replace(/^#{5,6}\s/, '#### ')
      .replace(/!\[\[([^\]|]+\.(?:png|jpe?g|gif|webp|avif|bmp|svg))(?:\|([^\]]*))?\]\]/gi, (_, name) => hold(name)).replace(/!\[\[/g, '[[')
      .replace(/!\[([^\]]*)\]\(<?(?!https?:|jarvis-image:)([^)>\s]+(?: [^)>"]+)?)>?(?:\s+"[^"]*")?\)/g, (_, alt, name) => { try { return hold(decodeURIComponent(name), alt); } catch { return hold(name, alt); } });
  });
  window.NovaNoteLink = name => '#note=' + encodeURIComponent(name);
  let html; try { html = N.rich(lines.join('\n')); } finally { window.NovaNoteLink = outside; }
  html = html.replace(/\u0002(\d+)([ox])\u0002/g, (_, n, on) => '<input type="checkbox" data-task="' + n + '" aria-label="Done"' + (on === 'x' ? ' checked' : '') + '>');
  const out = el('div', { class: 'content nv-nt-text' }, html);
  out.querySelectorAll('li > input[data-task]').forEach(b => { b.parentElement.classList.add('nv-nt-task'); b.disabled = !!note.why || note.asks; });
  out.querySelectorAll('img[data-jarvis-image]').forEach(async img => {
    const name = pictures[parseInt(img.dataset.jarvisImage, 16)]; img.removeAttribute('data-jarvis-image'); img.loading = 'lazy'; if (!name) return;
    const key = note.path + '\n' + name;
    try { if (!shown.has(key)) { const got = await notes('picture', { name, near: note.path }); if (shown.size > 40) shown.clear(); shown.set(key, 'data:' + got.mime + ';base64,' + got.data); } img.src = shown.get(key); }
    catch { img.replaceWith(el('span', { class: 'nv-nt-gone' }, 'Picture not found: ' + esc(name))); }
  });
  return out;
}
function draw(editing) {
  view.classList.add('nv-nt-reading'); mark();
  page.innerHTML = '<header class="nv-nt-top"><button type="button" class="nv-icon nv-nt-back" data-n="back" aria-label="Back to the list">' + icon('chev') + '</button><div class="nv-nt-name"><h2>' + esc(note.title) + '</h2><p>' + esc([note.folder, note.private ? 'JARVIS’s own tools leave this note out' : ''].filter(Boolean).join(' · ')) + '<span class="nv-nt-saved" role="status"></span></p></div>' +
    (note.why ? '' : '<button type="button" class="' + (editing ? 'primary' : 'plain') + '" data-n="' + (editing ? 'done' : 'edit') + '">' + (editing ? 'Done' : icon('edit') + 'Edit') + '</button>') + '<button type="button" class="nv-icon" data-n="more" aria-label="More for this note">' + icon('more') + '</button></header><div class="nv-nt-say" role="alert"></div>';
  area = null;
  if (note.why) say(note.why);
  if (editing) {
    area = el('textarea', { class: 'nv-nt-edit', 'aria-label': 'The text of ' + note.title, spellcheck: 'true' }); area.value = note.text; page.append(area);
    if (note.asks) say('JARVIS starts on every open box here when you press Done.');
    const fit = () => { const top = view.querySelector('.nv-nt-main').scrollTop; area.style.height = 'auto'; area.style.height = area.scrollHeight + 4 + 'px'; view.querySelector('.nv-nt-main').scrollTop = top; };
    fit(); area.focus({ preventScroll: true }); area.setSelectionRange(area.value.length, area.value.length);
    area.oninput = () => { fit(); clearTimeout(typed); if (note.asks) return saved('Not saved yet'); saved('Saving…'); typed = setTimeout(flush, 900); };
    return;
  }
  if (note.body.trim()) page.append(render(note.body));
  else page.append(el('p', { class: 'nv-nt-none' }, 'This note is empty.'));
  const mine = note;
  notes('links', { path: note.path }).then(({ links }) => { if (note === mine && !area && links.length && !page.querySelector('.nv-nt-links')) page.append(el('section', { class: 'nv-nt-links' }, '<h3>Linked from</h3><div>' + links.map(l => '<button type="button" class="plain" data-note="' + esc(l.path) + '">' + esc(l.title) + '</button>').join('') + '</div>')); }).catch(() => {});
}
const saved = text => { const s = page.querySelector('.nv-nt-saved'); if (s) s.textContent = text ? ' · ' + text : ''; };
const say = html => { const s = page.querySelector('.nv-nt-say'); if (s) s.innerHTML = typeof html === 'string' && html ? '<p>' + esc(html) + '</p>' : ''; };

// Save what is on screen. True: there is nothing left to save.
async function put(text) {
  const mine = note, before = mine.text; if (text === before) return true;
  while (saving) await saving;
  let told; saving = new Promise(r => { told = r; });
  try {
    const got = await notes('save', { path: mine.path, text, version: mine.version });
    if (got.changed) {
      if (note === mine) { saved('Not saved'); say(got.changed); page.querySelector('.nv-nt-say p')?.append(el('span', { class: 'nv-nt-both' }, '<button type="button" class="plain" data-n="theirs">Show the other version</button><button type="button" class="plain" data-n="mine">Keep mine as a new note</button>')); }
      return false;
    }
    mine.text = text; mine.version = got.version; mine.private = got.private; if (note === mine) { saved('Saved'); say(note.asks && area ? 'JARVIS starts on every open box here when you press Done.' : ''); }
    return true;
  } catch (error) { if (note === mine) { saved('Not saved'); say(error.message); } return false; }
  finally { saving = null; told(); }
}
async function flush() { clearTimeout(typed); return !area || !note ? true : put(area.value); }
// Before going to something else. What is in the Inbox is its owner's to send, so it is asked about.
async function leave() {
  if (!area || !note || area.value === note.text) return true;
  if (note.asks && !(await confirmBox({ title: 'Send this to JARVIS?', text: 'Your Inbox has changes that are not saved. JARVIS starts on its open boxes when they are.', ok: 'Save and start', cancel: 'Leave them out' }))) return true;
  if (await flush()) return true;
  return confirmBox({ title: 'Leave without saving?', text: 'What you wrote in “' + note.title + '” could not be saved.', ok: 'Leave without saving', cancel: 'Keep writing', danger: true });
}
async function show(asked, editing) {
  const mine = ++opening; if (!(await leave())) return;
  let got; try { got = await notes('read', asked); } catch (error) {
    if (mine !== opening) return;
    if (asked.name) notify(error.message, 'Create it', () => create(asked.name.split('/').pop())); else { toast(error.message); load(true); } return;
  }
  if (mine !== opening) return;
  if (got.chat) return void openChat(got.chat).catch(() => toast('That chat is no longer there.'));
  if (!open) reveal();
  note = got; draw(editing); view.querySelector('.nv-nt-main').scrollTop = 0; if (!editing) page.querySelector('h2')?.setAttribute('tabindex', '-1');
}
async function read(editing) {              // the same note again, as it is on the computer now
  const mine = note; try { const got = await notes('read', { path: mine.path }); if (note !== mine) return; note = got; draw(editing); load(true); } catch (error) { toast(error.message); }
}
async function create(title) {
  if (!title) title = await ask({ title: 'New note', label: 'Its name', placeholder: 'For example: Ideas for the garden', ok: 'Create' });
  if (!title || !(await leave())) return;
  try { const got = await notes('new', { title, folder: folder || 'Notes' }); if (!open) reveal(); opening++; search.value = ''; note = got; draw(true); load(); } catch (error) { toast(error.message); }
}
function reveal() {
  open = true; N.closeGallery?.(); view.classList.remove('hidden'); body.classList.add('nv-notes-on'); load();
  if (innerWidth < 1100) N.closePanel?.();
}
async function openNotes(name) {
  if (name) return show({ name, near: note?.path || '' });
  if (open) return; reveal(); start(); if (innerWidth > 760) search.focus();
}
async function closeNotes(force) {
  if (!open || (!force && !(await leave()))) return !open;
  if (force) flush(); open = false; opening++; note = null; area = null; view.classList.add('hidden'); body.classList.remove('nv-notes-on'); return true;
}
N.openNotes = openNotes; N.closeNotes = () => closeNotes();

view.addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.chat) { if (await closeNotes()) openChat(b.dataset.chat).catch(() => toast('That chat is no longer there.')); return; }
  if (b.dataset.note) return void show({ path: b.dataset.note });
  const what = b.dataset.n; if (!what) return;
  if (what === 'close') closeNotes();
  else if (what === 'back') { if (await leave()) { start(); list.querySelector('.nv-nt-row')?.focus(); } }
  else if (what === 'new') create();
  else if (what === 'edit') draw(true);
  else if (what === 'done') { b.disabled = true; if (await flush()) await read(false); b.disabled = false; }
  else if (what === 'theirs') { area = null; await read(true); }
  else if (what === 'mine') { const text = area?.value || ''; try { const got = await notes('new', { title: note.title + ' (mine)', folder: note.folder || 'Notes' }); area = null; note = got; if (await put(text)) await read(true); } catch (error) { toast(error.message); } }
  else if (what === 'menu') N.openPop(b, p => { N.item(p, 'Import from Obsidian', 'down', () => { leave().then(ok => { if (ok) { start(); page.querySelector('.nv-nt-offer').replaceChildren(); vault('status').then(got => vaultCard(page.querySelector('.nv-nt-offer'), got.own && !got.fixed)).catch(error => toast(error.message)); view.classList.add('nv-nt-reading'); } }); });
    N.item(p, 'Show the notes folder', 'folder', () => vault('open')); N.item(p, 'Where notes are kept', 'gear', () => N.voiceSettings?.('memory')); }, { right: true });
  else if (what === 'more') N.openPop(b, p => {
    if (window.state?.vault?.obsidian || outside('x').startsWith('obsidian:')) N.item(p, 'Open in Obsidian', 'arrow', () => { location.href = outside(note.path.replace(/\.md$/, '')); });
    N.item(p, 'Show its file', 'folder', () => notes('reveal', { path: note.path }));
    if (note.fixed) return;
    N.item(p, 'Rename', 'edit', async () => { const title = await ask({ title: 'Rename note', label: 'Its name', value: note.title, ok: 'Rename' }); if (!title || !(await flush())) return; note = await notes('rename', { path: note.path, title }); draw(!!area); load(true); });
    p.append(el('hr'));
    N.item(p, 'Delete', 'trash', async () => { if (!(await confirmBox({ title: 'Delete “' + note.title + '”?', text: 'It goes to the ' + (/Mac/.test(navigator.platform) ? 'Trash' : 'Recycle Bin') + ', where you can get it back.', ok: 'Delete', danger: true }))) return;
      clearTimeout(typed); if (saving) await saving; await notes('remove', { path: note.path }); area = null; start(); load(true); notify('Deleted.'); }, { danger: true });
  }, { right: true });
});
// A box ticked while reading: shown at once, and put back if it could not be saved.
page.addEventListener('change', async e => {
  const b = e.target.closest('input[data-task]'); if (!b || !note || area) return;
  const at = note.text.length - note.body.length, lines = note.text.slice(at).split('\n'), n = Number(b.dataset.task);
  lines[n] = lines[n].replace(/\[[ xX]\]/, b.checked ? '[x]' : '[ ]');
  const next = note.text.slice(0, at) + lines.join('\n');
  if (await put(next)) note.body = lines.join('\n'); else b.checked = !b.checked;
});
let typing = 0;
search.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(load, 180); });
search.addEventListener('keydown', e => { if (e.key === 'Escape' && search.value) { e.stopPropagation(); search.value = ''; load(); } else if (e.key === 'ArrowDown') { e.preventDefault(); list.querySelector('.nv-nt-row')?.focus(); } });
list.addEventListener('keydown', e => { if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return; const rows = [...list.querySelectorAll('.nv-nt-row')], at = rows.indexOf(document.activeElement); if (at < 0) return; e.preventDefault(); if (e.key === 'ArrowUp' && !at) search.focus(); else rows[at + (e.key === 'ArrowDown' ? 1 : -1)]?.focus(); });
folderPick.onchange = () => { folder = folderPick.value; load(); };
addEventListener('keydown', e => {
  if (!open || document.querySelector('dialog[open], .nv-pop')) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's' && area) { e.preventDefault(); if (!note.asks) flush(); }
  else if (e.key === 'Escape' && !e.defaultPrevented) { if (area) view.querySelector('[data-n="done"]')?.click(); else closeNotes(); }
});

/* ---- links to notes, wherever they are, and what puts the conversation back ---- */
document.addEventListener('click', e => {
  const a = e.target.closest?.('a[href^="#note="]'); if (!a) return;
  e.preventDefault(); let name; try { name = decodeURIComponent(a.getAttribute('href').slice(6)); } catch { return; }
  const near = view.contains(a) ? note?.path || '' : ''; document.querySelectorAll('dialog[open]').forEach(d => d.close()); show({ name, near });
});
const earlier = window.openChat;
if (typeof earlier === 'function') window.openChat = async (...args) => { if (open && !(await closeNotes())) return; return earlier(...args); };
document.getElementById('sidebar')?.addEventListener('click', e => { if (open && !e.target.closest('#search') && e.target.closest('button, a, [role="button"], li')) closeNotes(true); }, true);
document.querySelector('.nv-modes')?.addEventListener('click', () => closeNotes(true), true);
addEventListener('pagehide', () => { if (area && note && !note.asks && area.value !== note.text) fetch('/api/notes', { method: 'POST', keepalive: true, headers: { 'X-JCC-Token': TOKEN, 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'save', path: note.path, text: area.value, version: note.version }) }).catch(() => {}); });
// The notes were brought over, or are kept somewhere else now: everything that lists them looks again.
N.vaultChanged = async () => { for (const card of cards) refreshCard(card, true); if (open) { await load(true); if (note && !area) { const mine = note; try { const got = await notes('read', { path: mine.path }); if (note === mine) { note = got; draw(false); } } catch { if (note === mine) start(); } } } if (typeof refresh === 'function') refresh().catch?.(() => {}); };
})();
