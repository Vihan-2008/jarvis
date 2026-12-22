/* The Reviewer panel: JARVIS opens what it built and uses it the way a person would (jcc/reviewer.py). Everything a report
   says (titles, steps, addresses, the names of projects) comes from a page or a model: it reaches this window only through
   esc(), and every count only through num(). */
(() => {
'use strict';
const N = window.Nova; if (!N) return;
const { icon, el, notify, registerPane } = N;
const num = v => String(Math.round(Number(v)) || 0);
const clock = at => at ? new Date(at * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '';
const shown = node => !node.classList.contains('hidden') && node.isConnected;
const WORDS = { high: 'Serious', medium: 'Does not work', low: 'Small' };

const node = el('section', { id: 'tool-nvreviewer', class: 'tool-content nv-pane nv-wk hidden' },
  '<div class="tool-heading"><div><h2>Reviewer</h2><p>JARVIS opens what it built, uses it the way a person would, and tells you what is wrong with it.</p></div></div><div id="nv-rev-body" class="nv-wk-body nv-sec"></div>');
N.panel.append(node);
const box = node.querySelector('#nv-rev-body');

let info = null;          // {projects, reviews, auto}
let project = '', asked = '';
let open = '', report = null;
let ticks = new Set(), ticked = '';     // the problems chosen, and the review they were chosen in
let unfolded = new Set(), stopping = '';
let pictures = {};        // finding id -> its picture, while it is shown
let busy = false, timer = 0;

const plural = (n, one, many) => num(n) + ' ' + (Number(n) === 1 ? one : many);

function choose() {
  if (!info.projects.length) return '<div class="settings-box nv-wk-new"><p>The reviewer works on a project. Connect a project folder first (Files, then “Connect a folder”).</p></div>';
  if (!info.projects.some(p => p.key === project)) project = info.projects[0].key;
  const running = !!(report && report.status === 'running');
  return '<div class="settings-box nv-wk-new"><label>Project<select id="nv-rev-project">' + info.projects.map(p => '<option value="' + esc(p.key) + '"' + (p.key === project ? ' selected' : '') + '>' + esc(p.name) + '</option>').join('') + '</select></label>' +
    '<label>What should it be able to do? (optional)<textarea id="nv-rev-asked" rows="2" maxlength="600" placeholder="For example: add an expense, delete it, and see the total">' + esc(asked) + '</textarea></label>' +
    '<p class="small">It uses a closed-off browser without your sign-ins, so it cannot send, buy or change anything outside the page. It opens web pages; it does not start programs or servers.</p>' +
    '<div class="settings-buttons"><button class="primary" id="nv-rev-run"' + (busy || running ? ' disabled' : '') + '>' + icon('eye') + 'Try it as a user</button></div>' +
    '<label class="nv-rev-auto"><input type="checkbox" id="nv-rev-auto"' + (info.auto ? ' checked' : '') + '><span>When a coding job builds a page, try it as a user before saying it is done</span></label></div>';
}

function headline(r) {
  if (r.status === 'works') return '<p class="nv-sec-ok">It works. Nothing went wrong in ' + plural(r.steps, 'step', 'steps') + '.</p>';
  if (r.status === 'problems') return r.findings.every(f => f.severity === 'low') ? '<p class="nv-sec-ok">It works, with ' + plural(r.findings.length, 'small thing', 'small things') + ' to look at.</p>'
    : '<p class="nv-sec-warn">' + plural(r.findings.length, 'problem', 'problems') + ' found. Each one happened again when it was tried a second time.</p>';
  if (r.status === 'stopped') return '<p class="nv-sec-warn">Stopped before it finished. ' + (r.unchecked?.length ? 'It had noticed ' + plural(r.unchecked.length, 'thing', 'things') + ' it had not checked yet: see “What it tried”.' : esc(r.why)) + '</p>';
  return '<p class="nv-sec-warn">Not tried. ' + esc(r.why) + '</p>';
}

function finding(f) {
  return '<div class="nv-sec-find nv-rev-find" data-severity="' + (WORDS[f.severity] ? f.severity : 'medium') + '"><label><input type="checkbox" data-finding="' + esc(f.id) + '"' + (ticks.has(f.id) ? ' checked' : '') + '><b>' + esc(f.title) + '</b></label>' +
    '<small>' + (WORDS[f.severity] || WORDS.medium) + (f.still ? ' · Still there after the fix' : '') + '</small><p class="nv-rev-how">' + esc(f.happened) + '</p>' + (f.expected ? '<p class="nv-rev-how"><b>Expected:</b> ' + esc(f.expected) + '</p>' : '') +
    (f.steps?.length ? '<details data-steps="' + esc(f.id) + '"' + (unfolded.has(f.id) ? ' open' : '') + '><summary>How to see it</summary><ol>' + f.steps.map(s => '<li>' + esc(s) + '</li>').join('') + '</ol></details>' : '') +
    (f.picture ? '<div class="nv-rev-how"><button class="plain" type="button" data-picture="' + esc(f.id) + '">' + icon('cam') + (pictures[f.id] ? 'Hide the picture' : 'Show the picture') + '</button>' +
      (pictures[f.id] ? '<img alt="The page when this happened" src="data:image/jpeg;base64,' + esc(pictures[f.id]) + '">' : '') + '</div>' : '') + '</div>';
}

function details(r) {
  const list = (title, rows) => rows?.length ? '<p class="small">' + title + '</p><ul>' + rows.map(t => '<li>' + esc(t) + '</li>').join('') + '</ul>' : '';
  const inside = list('Tried', r.tried) + list('Not tested, because outside places are switched off here', r.outside) + list('Reported by the page itself', r.errors) + list('Looked wrong once, but did not happen again', r.unsure) + list('Looked wrong, but it was stopped before trying them again', r.unchecked);
  return inside ? '<details class="nv-wk-hand nv-rev-tried"><summary><b>What it tried</b></summary>' + inside + '</details>' : '';
}

function result(r) {
  const head = '<div class="nv-sec-head"><b>' + esc(r.name || 'Review') + '</b><small>' + esc(clock(r.at)) + (r.status === 'running' ? '' : ' · ' + plural(r.steps, 'step', 'steps') + ' · ' + num(r.took) + ' s') + (r.model ? ' · ' + esc(r.model) : '') + '</small></div>';
  if (r.status === 'running') return '<div class="nv-sec-scan">' + head + '<div class="nv-rev-now"><p class="nv-wk-now" role="status"><i class="nv-spin"></i>' + esc(r.now || 'Trying it') + '</p><button class="plain" type="button" id="nv-rev-stop"' + (stopping === r.id ? ' disabled' : '') + '>' + icon('stop') + (stopping === r.id ? 'Stopping' : 'Stop') + '</button></div></div>';
  return '<div class="nv-sec-scan">' + head + headline(r) + r.findings.map(finding).join('') + details(r) +
    (r.findings.length ? '<div class="settings-buttons nv-sec-go"><span class="small">' + num(ticks.size) + ' selected</span><button class="primary" type="button" id="nv-rev-fix"' + (ticks.size && !busy ? '' : ' disabled') + '>' + icon('spark') + 'Fix the selected with JARVIS</button></div>' : '') + '</div>';
}

function past() {
  const say = r => r.status === 'works' ? 'It works' : r.status === 'problems' ? plural(r.problems, 'problem', 'problems') : r.status === 'running' ? 'Running now' : r.status === 'stopped' ? 'Stopped' : 'Not tried';
  const rows = info.reviews.filter(r => r.id !== open).slice(0, 20).map(r => '<button class="nv-wk-row" type="button" data-review="' + esc(r.id) + '"><span class="nv-wk-ico">' + icon('eye') + '</span><span class="nv-wk-main"><b>' + esc(r.name || 'Review') + '</b><small>' + say(r) + (r.job ? ' · after a coding job' : '') + '</small></span>' +
    '<span class="nv-wk-when">' + esc(clock(r.at)) + '</span></button>').join('');
  return rows ? '<h3>Earlier reviews</h3>' + rows : '';
}

function render() {
  const html = choose() + (report ? result(report) : '') + past();
  if (box.dataset.sig === html) return;
  // Drawing again must not take away what is being typed, nor the place of someone going through it with the keyboard.
  const at = document.activeElement, mine = at && box.contains(at), typing = mine && at.id === 'nv-rev-asked' ? [at.selectionStart, at.selectionEnd] : null;
  const same = !mine ? null : at.id ? n => n.id === at.id : n => ['finding', 'picture', 'review'].some(k => at.dataset[k] !== undefined && n.dataset[k] === at.dataset[k]);
  box.dataset.sig = html; box.innerHTML = html;
  const field = same && [...box.querySelectorAll('button,input,select,textarea')].find(same);
  if (field) { field.focus({ preventScroll: true }); if (typing) field.setSelectionRange?.(...typing); }
}

async function show(id) {
  const next = await api('/api/review', { action: 'get', id });
  open = id; report = next;
  if (report.status !== 'running') stopping = '';
  // Everything is ticked when a review is first seen finished, wherever it was opened from; after that the ticks are the owner's.
  const seen = id + (report.status === 'running' ? ' running' : '');
  if (seen !== ticked) { ticked = seen; ticks = new Set(report.findings.map(f => f.id)); pictures = {}; unfolded = new Set(); }
}

// A review opens at its name and result, wherever the list it was chosen from was scrolled to.
const toTop = () => box.querySelector('.nv-sec-head')?.scrollIntoView?.({ block: 'start' });

async function draw() {
  clearTimeout(timer);
  if (!shown(node)) return;
  try {
    const was = report && report.status === 'running';
    if (open) await show(open);
    if (!info || was && report.status !== 'running') info = await api('/api/review', { action: 'list' });
    render();
  } catch (error) { toast(error.message); }
  if (report && report.status === 'running') timer = setTimeout(draw, 1500);
}

box.addEventListener('input', e => { if (e.target.id === 'nv-rev-asked') asked = e.target.value; });
box.addEventListener('change', async e => {
  const t = e.target;
  if (t.id === 'nv-rev-project') project = t.value;
  else if (t.id === 'nv-rev-auto') { try { info.auto = (await api('/api/review', { action: 'settings', auto: t.checked })).auto; } catch (error) { toast(error.message); } box.dataset.sig = ''; render(); }
  else if (t.dataset && t.dataset.finding !== undefined) { if (t.checked) ticks.add(t.dataset.finding); else ticks.delete(t.dataset.finding); render(); }
});

box.addEventListener('toggle', e => {
  const id = e.target.dataset?.steps; if (id === undefined) return;
  if (e.target.open) unfolded.add(id); else unfolded.delete(id);
}, true);

box.addEventListener('click', async e => {
  const at = e.target.closest('button'); if (!at) return;
  try {
    if (at.dataset.review) { await show(at.dataset.review); await draw(); return toTop(); }
    else if (at.dataset.picture) { const f = report.findings.find(x => x.id === at.dataset.picture); if (f && pictures[f.id]) delete pictures[f.id]; else if (f) pictures[f.id] = (await api('/api/review', { action: 'picture', id: open, name: f.picture })).jpeg; }
    else if (at.id === 'nv-rev-run') {
      busy = true; render();
      try { const made = await api('/api/review', { action: 'start', project, asked }); await show(made.id); } finally { busy = false; }
    }
    else if (at.id === 'nv-rev-stop') { stopping = open; render(); await api('/api/review', { action: 'stop', id: open }); }
    else if (at.id === 'nv-rev-fix') {
      if (!ticks.size) return;
      busy = true; render();
      try { const sent = await api('/api/review', { action: 'fix', id: open, findings: [...ticks] }); notify('JARVIS is fixing them.'); return void openChat(sent.chat).catch(error => toast(error.message)); } finally { busy = false; render(); }
    }
    else return;
    await draw();
  } catch (error) { stopping = ''; toast(error.message); render(); }
});

// "See what the reviewer tried", under a finished coding job in the chat.
document.addEventListener('click', e => {
  const at = e.target.closest?.('[data-nv-review]'); if (!at) return;
  open = at.dataset.nvReview; report = null; info = null;
  N.command('review'); void draw().then(toTop);
});

registerPane({ id: 'reviewer', label: 'Reviewer', icon: 'eye', node, tip: 'Try what was built the way a user would, and say what is wrong with it', show: async () => { box.dataset.sig = ''; info = null; await draw(); node.scrollTop = 0; } });
})();
