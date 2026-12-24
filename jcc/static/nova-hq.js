/* Projects: the manager at the top, then projects, their threads, and the agents of each thread at work side by side
   (jcc/hq.py). A fourth tab beside Chat and Code: the sidebar becomes the tree and the main area shows the overview, a
   new project, or one thread. Design: docs/design/projects-hq/spec.md. Talks only to this app (/api/hq). */
(() => {
'use strict';
const N = window.Nova; if (!N) return;
const { icon, el, notify } = N;
// Kept on this PC only, as JSON (Nova's store holds strings).
const store = { get(k, d) { try { const v = N.store.get(k, null); return v == null ? d : JSON.parse(v); } catch { return d; } }, set(k, v) { N.store.keep(k, JSON.stringify(v)); } };
const body = document.body;
const SEATS = [['manager', 'Manager', 'Checks plans and results'], ['lead', 'Thread lead', 'Splits and writes up the work'], ['easy', 'Easy task', ''], ['medium', 'Medium task', ''], ['hard', 'Hard task', '']];
const TEAMS = { simple: ['Simple', 'Quick and light. Good for small jobs and questions.'], complex: ['Complex', 'A strong manager and a balanced team. Good for most real work.'],
  advanced: ['Advanced', 'The strongest team in every thread. Uses the most of your allowance.'], custom: ['Custom', 'You pick the model and effort for every seat.'] };
const EFFORT_WORDS = { low: 'Low', medium: 'Medium', high: 'High', xhigh: 'Extra high', max: 'Max' };
const AT_ONCE = 4, REDOS = 3;

// ---------------------------------------------------------------- the tab, the view and the tree
const modes = document.querySelector('.nv-modes');
if (!modes) return;
const tab = el('button', { type: 'button', role: 'tab', 'aria-selected': 'false', data: { mode: 'projects', tip: 'A team for each project: a manager, threads and agents working at once' } }, icon('grid') + '<span>Projects</span>');
modes.append(tab);
modes.setAttribute('aria-label', 'Talk, Chat, Code or Projects');
modes.style.setProperty('--n', String(modes.querySelectorAll('button').length));
window.NovaCustom?.modes();      // (it may be one its owner has hidden)
const view = el('section', { id: 'nv-hq', 'aria-label': 'Projects' });
document.querySelector('main.center').append(view);
const side = el('nav', { id: 'nv-hq-side', 'aria-label': 'Projects' });
const sidebar = document.getElementById('sidebar');
const footer = sidebar.querySelector('.sidebar-footer');
footer ? footer.before(side) : sidebar.append(side);
const live = el('div', { class: 'nv-hq-sr', role: 'status', 'aria-live': 'polite' });
view.append(live);

let asked = -1, lastRun = {}, again = false, data = null, failed = '', where = store.get('nv-hq-where', { kind: 'overview' }), project = null, timer = 0, busy = false, form = null;
const open = new Set(store.get('nv-hq-open', []));
const on = () => body.classList.contains('nv-projects');

let sideBefore = null;
const sideOpen = () => body.classList.contains('nv-side');
const setSide = want => { if (want !== sideOpen()) document.getElementById('nv-side-toggle')?.click(); };
function enter() {
  if (!on()) { sideBefore = sideOpen(); N.leaveNotice?.(); }
  body.classList.add('nv-projects');
  if (innerWidth > 1100) setSide(store.get('nv-hq-side', true) !== false);
  store.set('nv-hq-on', true);
  refresh(true);
}
function leave() {
  if (!on()) return;
  N.leaveNotice?.(); body.classList.remove('nv-projects');
  store.set('nv-hq-on', false);
  clearTimeout(timer);
  if (sideBefore !== null) { const was = sideBefore; sideBefore = null; setSide(was); }
  N.refreshMode?.();
  bgTimer = setTimeout(watch, 3000);
}
document.addEventListener('click', e => { if (on() && e.target.closest?.('#nv-side-toggle')) setTimeout(() => store.set('nv-hq-side', sideOpen()), 0); });
tab.onclick = () => { if (body.classList.contains('nv-voice')) document.getElementById('nv-voice-toggle')?.click(); if (!on()) enter(); };   // (Talk ends first, as it does for Chat and Code)
modes.addEventListener('click', e => { const b = e.target.closest('button'); if (b && b !== tab) leave(); }, true);
window.Nova.projects = { enter, leave, go: target => { go(target); enter(); } };

// ---------------------------------------------------------------- small pieces
const ago = at => { if (!at) return ''; const s = Math.max(0, Math.round(Date.now() / 1000 - at)); return s < 60 ? 'just now' : s < 3600 ? Math.round(s / 60) + ' min ago' : s < 86400 ? Math.round(s / 3600) + ' h ago' : Math.round(s / 86400) + ' d ago'; };
const took = (a, b) => { if (!a) return ''; const s = Math.max(0, Math.round((b || Date.now() / 1000) - a)); return Math.floor(s / 60) + ' min ' + String(s % 60).padStart(2, '0') + ' s'; };
const MARKS = { run: 'Working', mgr: 'With the manager', queue: 'Waiting for a free place', done: 'Finished', fail: 'Stopped' };
const mark = st => st === 'you' ? '<span class="nv-hq-you">Needs you</span>' :
  '<span class="nv-hq-st" data-st="' + st + '" role="img" aria-label="' + MARKS[st] + '">' + (st === 'done' ? '<svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7"/></svg>' : st === 'fail' ? '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>' : '') + '</span>';
// A run's status as one mark.
const runMark = s => ({ planning: 'run', working: 'run', writing: 'run', reviewing_plan: 'mgr', reviewing_result: 'mgr', waiting_owner: 'you', halted: 'you', stopped: 'fail', failed: 'fail', done: 'done' })[s] || '';
const taskMark = s => ({ waiting: 'queue', running: 'run', done: 'done', failed: 'fail' })[s] || 'queue';
const STRIP = { new: '', planning: 'The lead is planning', reviewing_plan: 'The manager is checking the plan', writing: 'The lead is writing up the result',
  reviewing_result: 'The manager is checking the result', waiting_owner: 'Needs you', halted: 'Needs you', stopped: 'Stopped', done: 'Done' };
const diff = d => '<span class="nv-hq-diff" data-d="' + esc(d) + '"><i><b></b><b></b><b></b></i>' + esc(d) + '</span>';
const name = t => String(t || '').replace(/[.!]$/, '');
const short = label => String(label || '').replace(/^Claude\s+/i, '').replace(/\s+\d+(\.\d+)*$/, '');
const model = seat => seat ? '<span class="nv-hq-model">' + esc(short(seat.label)) + (seat.effort ? ' <span>' + esc(seat.effort === 'xhigh' ? 'extra high' : seat.effort) + '</span>' : '') + '</span>' : '';
const rich = text => (window.NovaRich?.rich ? window.NovaRich.rich(String(text || '')) : '<p>' + esc(text).replace(/\n/g, '<br>') + '</p>');
const say = words => { live.textContent = ''; setTimeout(() => { live.textContent = words; }, 30); };

// ---------------------------------------------------------------- reading
const ENDS = { done: ['done', 'Finished'], waiting_owner: ['needs_approval', 'Needs you'], halted: ['failed', 'Stopped'], failed: ['failed', 'Could not finish'] };
let seen = null, bgTimer = 0;
function report(projects) {
  const now = new Map();
  for (const p of projects) for (const t of p.threads) now.set(p.id + '/' + t.id, { p, t });
  if (seen) for (const [key, { p, t }] of now) {
    const was = seen.get(key), end = ENDS[t.status];
    if (!end || was === t.status || (!was && Date.now() / 1000 - Number(t.active || 0) > 120)) continue;   // (a thread first seen long finished is old news)
    const watching = on() && where.kind === 'thread' && where.project === p.id && where.thread === t.id && document.hasFocus();
    if (watching) continue;
    N.finished?.({ id: 'hq:' + key + ':' + t.status + ':' + t.active, title: name(t.title), status: end[0], background: true });
    N.notify(end[1] + ': ' + p.name + ', ' + name(t.title), 'Open', () => N.projects.go({ kind: 'thread', project: p.id, thread: t.id }),
      { stay: t.status !== 'done' });
  }
  seen = new Map([...now].map(([k, v]) => [k, v.t.status]));
}
// Outside the Projects tab the list is still read now and then, so what finishes is reported back.
async function watch() {
  clearTimeout(bgTimer);
  if (on() || new URLSearchParams(location.search).has('mini')) return;
  let working = false;
  try {
    const got = await api('/api/hq', { action: 'list' }); data = got; report(got.projects);
    working = got.projects.some(p => p.threads.some(t => !['done', 'stopped', 'failed', 'waiting_owner', 'halted', 'new'].includes(t.status)));
  } catch {}
  if (!on()) bgTimer = setTimeout(watch, working ? 5000 : 30000);
}
async function refresh(full) {
  clearTimeout(timer);
  if (!on()) return;
  clearTimeout(bgTimer);
  if (busy) { again = again || full || 'soon'; return; }      // (asked again while reading: read once more straight after)
  busy = true;
  let working = false;
  try {
    data = await api('/api/hq', { action: 'list' }); failed = ''; report(data.projects);
    if (where.kind === 'thread' || where.kind === 'project') {
      try { project = await api('/api/hq', { action: 'get', project: where.project }); }
      catch { where = { kind: 'overview' }; project = null; }
    }
    working = data.projects.some(p => p.threads.some(t => ['planning', 'reviewing_plan', 'working', 'writing', 'reviewing_result'].includes(t.status)));
  } catch (error) { failed = error.message || 'It did not answer.'; }
  busy = false;
  const askNow = data ? data.projects.reduce((n, x) => n + x.waiting.length, 0) : 0;
  if (askNow > asked && asked >= 0) say('Something needs you.');
  asked = askNow;
  const runNow = where.kind === 'thread' && mine() ? (project.threads.find(x => x.id === where.thread)?.runs.slice(-1)[0] || {}).status : '';
  const runKey = where.project + '/' + where.thread;
  if (runNow === 'done' && lastRun.key === runKey && lastRun.status && lastRun.status !== 'done') say('The thread is done.');
  lastRun = { key: runKey, status: runNow };
  if (again) { const was = again; again = false; return refresh(was === true || full); }
  draw(full);
  timer = setTimeout(refresh, working ? 2000 : 6000);
}
function go(target) {
  if (target.kind !== 'overview') picking = false;
  where = target; store.set('nv-hq-where', target);
  if (target.project && target.kind === 'thread') open.add(target.project);
  form = null;
  refresh(true);
}

// ---------------------------------------------------------------- drawing
let lastSig = '', lastWhere = '';
const mine = () => project && project.id === where.project;
function draw(full) {
  drawTree();
  const sig = JSON.stringify([where, failed, data, project, form && form.sig]);
  if (!full && sig === lastSig) return;
  lastSig = sig;
  // What is being typed, and where the reader is, are kept while the view is drawn again.
  const scroller = view.querySelector('.nv-hq-scroll'), y = scroller?.scrollTop || 0, atEnd = scroller ? scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 40 : true;
  const typed = view.querySelector('.nv-hq-composer textarea')?.value || '';
  const answers = Object.fromEntries([...view.querySelectorAll('[data-answer-for]')].map(i => [i.dataset.answerFor, i.value]));
  const focused = document.activeElement && view.contains(document.activeElement) ? document.activeElement.dataset.keep || document.activeElement.id : '';
  const openDetails = new Set([...view.querySelectorAll('details[data-key][open]')].map(d => d.dataset.key));
  const closedDetails = new Set([...view.querySelectorAll('details[data-key]:not([open])')].map(d => d.dataset.key));
  if (where.kind === 'new' && form?.node && view.contains(form.node)) return;       // the form is never redrawn under the owner's hands
  const html = failed && !data ? errorView() : !data ? loadingView() : where.kind === 'new' ? '' : where.kind === 'thread' && mine() ? threadView() :
    where.kind === 'project' && mine() ? projectView() : where.project ? loadingView() : overviewView();
  const moved = JSON.stringify(where) !== lastWhere; lastWhere = JSON.stringify(where);
  view.classList.toggle('nv-hq-fresh', moved);
  view.querySelectorAll(':scope > :not([role="status"])').forEach(n => n.remove());
  if (where.kind === 'new' && data) { view.append(newForm()); return; }
  view.insertAdjacentHTML('beforeend', html); figure();
  const box = view.querySelector('.nv-hq-composer textarea');
  if (box) { box.value = typed; fit(box); }
  for (const [k, v] of Object.entries(answers)) { const i = view.querySelector('[data-answer-for="' + CSS.escape(k) + '"]'); if (i) i.value = v; }
  view.querySelectorAll('details[data-key]').forEach(d => { if (openDetails.has(d.dataset.key)) d.open = true; if (closedDetails.has(d.dataset.key)) d.open = false; });
  const next = view.querySelector('.nv-hq-scroll');
  if (next) next.scrollTop = (moved || atEnd) && where.kind === 'thread' ? next.scrollHeight : moved ? 0 : y;
  if (focused) (view.querySelector('[data-keep="' + CSS.escape(focused) + '"]') || document.getElementById(focused))?.focus();
}

// JARVIS on the overview, in the light of the room.
function figure() {
  const c = view.querySelector('.nv-hq-fig canvas');
  if (c) window.NovaCore?.portrait(c);
}
document.querySelector('#nv-stage canvas')?.addEventListener('hologram', figure);
new MutationObserver(figure).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
function composer(placeholder, below = '') {
  return '<div class="nv-hq-cwrap"><form class="nv-hq-composer" data-send><textarea rows="1" data-keep="box" aria-label="' + esc(placeholder) + '" placeholder="' + esc(placeholder) + '"></textarea>' +
    '<button class="nv-hq-send" type="submit" aria-label="Send">' + icon('up') + '</button></form>' + below + '</div>';
}
// A message that names no project, with more than one to choose from: it stays in the box and this row asks where it goes.
let picking = false;
function picker() {
  return '<div class="nv-hq-pick" role="group" aria-labelledby="nv-hq-pick-l"><span id="nv-hq-pick-l">Which project is this for?</span>' +
    data.projects.map(p => '<button class="nv-hq-key small" type="button" data-pick="' + esc(p.id) + '" data-keep="pick-' + esc(p.id) + '">' + esc(p.name) + '</button>').join('') + '</div>';
}
function closePick(focusBox) {
  if (!picking) return;
  picking = false; view.querySelector('.nv-hq-pick')?.remove();
  if (focusBox) view.querySelector('.nv-hq-composer textarea')?.focus();
}
async function sendTo(pid, text) {
  const thread = await api('/api/hq', { action: 'thread', project: pid, text });
  where = { kind: 'thread', project: pid, thread: thread.id }; store.set('nv-hq-where', where); open.add(pid);
}
view.addEventListener('click', async e => {
  const b = e.target.closest('[data-pick]'); if (!b) return;
  const box = view.querySelector('.nv-hq-composer textarea'), text = box?.value.trim();
  if (!text) return closePick(true);
  view.querySelectorAll('[data-pick]').forEach(x => { x.disabled = true; });
  try { await sendTo(b.dataset.pick, text); picking = false; box.value = ''; fit(box); say('Sent. The lead is on it.'); refresh(true); }
  catch (error) { toast(error.message); view.querySelectorAll('[data-pick]').forEach(x => { x.disabled = false; }); }
});
view.addEventListener('keydown', e => {
  if (!e.target.closest?.('.nv-hq-pick')) return;
  const all = [...view.querySelectorAll('[data-pick]')], at = all.indexOf(document.activeElement);
  if (e.key === 'Escape') { e.preventDefault(); closePick(true); }
  else if ((e.key === 'ArrowRight' || e.key === 'ArrowDown' || e.key === 'ArrowLeft' || e.key === 'ArrowUp') && at >= 0) {
    e.preventDefault(); all[(at + (e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : all.length - 1)) % all.length].focus();
  }
});
// An empty box keeps its own height (a narrow layout mid-draw would wrap the placeholder and lock it tall).
function fit(box) { box.style.height = ''; if (box.value && box.clientWidth) { box.style.height = 'auto'; box.style.height = Math.min(160, box.scrollHeight) + 'px'; } }

function loadingView() {
  return '<div class="nv-hq-scroll" aria-busy="true"><div class="nv-hq-in open"><div class="nv-hq-lead"><div class="nv-hq-fig"><canvas></canvas></div><div><h1>Opening your projects.</h1></div></div>' +
    '<div class="nv-hq-list"><div class="nv-hq-skel"></div><div class="nv-hq-skel"></div><div class="nv-hq-skel"></div></div></div></div>';
}
function errorView() {
  return '<div class="nv-hq-scroll"><div class="nv-hq-in open"><div class="nv-hq-lead"><div><h1>I could not open your projects.</h1><p>' + esc(failed) + '</p></div></div>' +
    '<div><button class="nv-hq-key main" type="button" data-act="retry">Try again</button></div></div></div>';
}

// ---- the tree
function drawTree() {
  if (!data) { side.innerHTML = ''; return; }
  const waiting = data.projects.reduce((n, p) => n + p.waiting.length, 0);
  const cur = (kind, p, t) => where.kind === kind && (!p || where.project === p) && (!t || where.thread === t) ? ' aria-current="page"' : '';
  let html = '<ul class="nv-hq-tree" role="tree" aria-label="Projects">' +
    '<li role="treeitem" aria-selected="false"><button class="nv-hq-node" type="button" data-go="overview"' + cur('overview') + ' tabindex="-1">' + icon('grid') + '<span class="t">Overview</span>' + (waiting ? '<span class="nv-hq-you">' + waiting + '</span>' : '') + '</button></li>' +
    '<li role="treeitem" aria-selected="false"><button class="nv-hq-node nv-hq-side-new" type="button" data-go="new"' + cur('new') + ' tabindex="-1">' + icon('plus') + '<span class="t">New project</span></button></li></ul>';
  if (data.projects.length) {
    html += '<h2>Projects</h2><ul class="nv-hq-tree" role="tree" aria-label="Your projects">';
    for (const p of data.projects) {
      const isOpen = open.has(p.id) || p.waiting.length > 0;
      html += '<li role="treeitem" aria-expanded="' + isOpen + '" aria-selected="false"><button class="nv-hq-node" type="button" data-go="project" data-project="' + esc(p.id) + '"' + cur('project', p.id) + ' aria-expanded="' + isOpen + '" tabindex="-1">' +
        '<svg class="i tw" viewBox="0 0 24 24" aria-hidden="true" data-twist><path d="M9 6l6 6-6 6"/></svg><span class="t">' + esc(p.name) + '</span><small>' + esc(TEAMS[p.mode]?.[0] || p.mode) + '</small></button><ul role="group">';
      for (const t of p.threads) {
        const st = runMark(t.status);
        html += '<li role="treeitem" aria-selected="false"><button class="nv-hq-node" type="button" data-go="thread" data-project="' + esc(p.id) + '" data-thread="' + esc(t.id) + '"' + cur('thread', p.id, t.id) + ' tabindex="-1" style="--lv:1">' +
          '<span class="t">' + esc(name(t.title)) + '</span>' + (st ? mark(st) : '') + '</button>';
        if (t.agents.length && !['done', 'stopped'].includes(t.status)) {
          html += '<ul role="group">' + t.agents.map(a => '<li role="treeitem" aria-selected="false"><button class="nv-hq-node agent" type="button" data-go="thread" data-project="' + esc(p.id) + '" data-thread="' + esc(t.id) + '" tabindex="-1" style="--lv:2">' +
            mark(taskMark(a.status)) + '<span class="t">' + esc(a.title) + '</span><small>' + esc(short(a.label)) + '</small></button></li>').join('') + '</ul>';
        }
        html += '</li>';
      }
      html += '</ul></li>';
    }
    html += '</ul>';
  }
  const had = document.activeElement && side.contains(document.activeElement) ? [...side.querySelectorAll('.nv-hq-node')].indexOf(document.activeElement) : -1;
  side.innerHTML = html;
  const nodes = [...side.querySelectorAll('.nv-hq-node')];
  const first = side.querySelector('[aria-current="page"]') || nodes[0];
  if (first) first.tabIndex = 0;
  if (had >= 0 && nodes[had]) { nodes.forEach(n => { n.tabIndex = -1; }); nodes[had].tabIndex = 0; nodes[had].focus(); }
}
side.addEventListener('click', e => {
  const b = e.target.closest('.nv-hq-node'); if (!b) return;
  const pid = b.dataset.project;
  if (e.target.closest('[data-twist]') && pid) { open.has(pid) ? open.delete(pid) : open.add(pid); store.set('nv-hq-open', [...open]); drawTree(); return; }
  if (b.dataset.go === 'project' && pid) { open.add(pid); store.set('nv-hq-open', [...open]); }
  if (innerWidth <= 900) setSide(false);
  go({ kind: b.dataset.go, project: pid, thread: b.dataset.thread });
});
side.addEventListener('keydown', e => {
  const nodes = [...side.querySelectorAll('.nv-hq-node')].filter(n => n.offsetParent);
  const at = nodes.indexOf(document.activeElement); if (at < 0) return;
  const move = n => { if (!n) return; nodes.forEach(x => { x.tabIndex = -1; }); n.tabIndex = 0; n.focus(); e.preventDefault(); };
  const li = document.activeElement.parentElement;
  if (e.key === 'ArrowDown') move(nodes[at + 1]);
  else if (e.key === 'ArrowUp') move(nodes[at - 1]);
  else if (e.key === 'Home') move(nodes[0]);
  else if (e.key === 'End') move(nodes[nodes.length - 1]);
  else if (e.key === 'ArrowRight' && li.getAttribute('aria-expanded') === 'false') { open.add(document.activeElement.dataset.project); store.set('nv-hq-open', [...open]); drawTree(); e.preventDefault(); }
  else if (e.key === 'ArrowRight') move(nodes[at + 1]);
  else if (e.key === 'ArrowLeft' && li.getAttribute('aria-expanded') === 'true') { open.delete(document.activeElement.dataset.project); store.set('nv-hq-open', [...open]); drawTree(); e.preventDefault(); }
  else if (e.key === 'ArrowLeft') move(li.parentElement.closest('li')?.querySelector(':scope > .nv-hq-node'));
});

// ---- the overview
function overviewView() {
  if (!data.projects.length) {
    return '<div class="nv-hq-scroll"><div class="nv-hq-in open"><div class="nv-hq-empty"><div class="nv-hq-fig"><canvas></canvas></div><h1>No projects yet.</h1>' +
      '<p>A project gets a manager, threads for each piece of work, and agents that work at the same time. The manager checks every plan and every result before it counts.</p>' +
      '<button class="nv-hq-key main" type="button" data-go="new">' + icon('plus') + 'New project</button></div></div></div>';
  }
  const waiting = data.projects.flatMap(p => p.waiting.map(w => ({ ...w, project: p })));
  const threads = data.projects.flatMap(p => p.threads);
  const working = threads.filter(t => ['planning', 'working', 'writing'].includes(t.status)).length;
  const checking = threads.filter(t => ['reviewing_plan', 'reviewing_result'].includes(t.status)).length;
  const head = waiting.length ? (waiting.length === 1 ? 'One thing needs you.' : (['', '', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine'][waiting.length] || waiting.length) + ' things need you.') :
    working || checking ? 'Everything is moving.' : threads.length ? 'Nothing is running.' : 'Ready when you are.';
  const idle = threads.length ? 'Everything asked so far is finished. Type below to start something new.' :
    'Your projects are here, each with its own team. Nothing has been asked yet. Type what you need below and the manager takes it from there.';
  const sub = [working ? working + (working === 1 ? ' thread is' : ' threads are') + ' at work' : '', checking ? 'I am checking ' + checking + (checking === 1 ? ' plan or result' : ' plans and results') : ''].filter(Boolean).join(', and ');
  let html = '<div class="nv-hq-scroll"><div class="nv-hq-in open"><div class="nv-hq-lead"><div class="nv-hq-fig"><canvas></canvas></div><div><h1>' + esc(head) + '</h1>' +
    '<p>' + esc(sub ? sub + '.' : idle) + '</p></div></div>';
  if (waiting.length) {
    html += '<section class="nv-hq-sec" aria-label="Needs you"><h2>Needs you</h2>' + waiting.map(w => askCard(w.project, w.thread, w.title, w.ask, w.who, w.stopped)).join('') + '</section>';
  }
  html += '<section class="nv-hq-sec"><h2>Projects<span class="gap"></span><button class="nv-hq-key small" type="button" data-go="new">' + icon('plus') + 'New project</button></h2><div class="nv-hq-list">' +
    data.projects.map(p => {
      const t = p.threads[0], st = t ? runMark(t.status) : '';
      const folder = data.folders.find(f => f.key === p.folder);
      const one = p.threads.length === 1;
      return '<button class="nv-hq-proj" type="button" data-go="' + (one ? 'thread' : 'project') + '" data-project="' + esc(p.id) + '"' + (one ? ' data-thread="' + esc(t.id) + '"' : '') + '>' +
        '<span class="nm"><b>' + esc(p.name) + '</b><small>' + esc(folder ? folder.name : 'No folder') + '</small></span><span class="md">' + esc(TEAMS[p.mode]?.[0] || p.mode) + '</span>' +
        '<span class="now' + (t ? '' : ' idle') + '">' + (st ? mark(st) : '') + '<span>' + esc(t ? (t.status === 'done' ? 'Done: ' + t.title : (t.now || t.title)) : 'Ready. Nothing asked yet.') + '</span></span><span class="when">' + esc(t ? ago(p.active) : '') + '</span></button>';
    }).join('') + '</div></section></div></div>';
  return html + composer('Tell the manager what you need', picking ? picker() : '');
}
function askCard(p, tid, title, question, who, stopped) {
  const pid = p.id, asker = who === 'lead' ? 'thread lead' : 'manager';
  return '<section class="nv-hq-ask" aria-label="' + (stopped ? 'A thread that stopped' : 'A question from the ' + asker) + '"><div class="from">' + (stopped ? 'Stopped' : 'From the ' + asker) + ', in ' + esc(p.name) + ', <button type="button" data-go="thread" data-project="' + esc(pid) + '" data-thread="' + esc(tid) + '">' + esc(name(title)) + '</button></div>' +
    '<p class="q">' + esc(question) + '</p><form class="nv-hq-answer" data-answer' + (stopped ? ' data-stopped' : '') + ' data-project="' + esc(pid) + '" data-thread="' + esc(tid) + '"><input data-answer-for="' + esc(pid + '/' + tid) + '" data-keep="' + esc('ans-' + pid + tid) + '" maxlength="4000" placeholder="' + (stopped ? 'Anything to add? (optional)' : 'Your answer') + '" aria-label="Your answer">' +
    '<button class="nv-hq-key main small" type="submit">' + (stopped ? 'Carry on' : 'Answer') + '</button>' +
    (stopped ? '<button class="nv-hq-key small" type="button" data-act="stop" data-project="' + esc(pid) + '" data-thread="' + esc(tid) + '">Stop here</button>' : '') + '</form></section>';
}

// ---- one project with no thread open
function projectView() {
  const p = project;
  return strip([['Projects', 'overview'], [p.name]], p) + '<div class="nv-hq-scroll"><div class="nv-hq-in"><div class="nv-hq-msg me"><div class="nv-hq-who"><i></i>Manager, ' + esc(short(p.seats?.seats?.manager?.label || '')) + '</div>' +
    '<p class="nv-hq-text">' + (p.threads.length ? 'Pick a thread below, or describe the next piece of work and I will give it a thread of its own.' : 'Describe the first piece of work for ' + esc(p.name) + '. A thread lead splits it into tasks, I check the plan, and the agents get to work.') + '</p></div>' +
    (p.threads.length ? '<section class="nv-hq-sec"><h2>Threads</h2><div class="nv-hq-list">' + [...p.threads].sort((a, b) => (b.active || b.created) - (a.active || a.created)).map(t => {
      const run = t.runs[t.runs.length - 1] || {}, st = runMark(run.status);
      const words = run.status === 'done' ? 'Done' : run.status === 'waiting_owner' ? run.ask : st === 'you' ? run.now : (run.now || STRIP[run.status] || '');
      return '<button class="nv-hq-proj thread" type="button" data-go="thread" data-project="' + esc(p.id) + '" data-thread="' + esc(t.id) + '"><span class="nm"><b>' + esc(name(t.title)) + '</b></span>' +
        '<span class="now">' + (st ? mark(st) : '') + '<span>' + esc(words || '') + '</span></span><span class="when">' + esc(ago(t.active || t.created)) + '</span></button>';
    }).join('') + '</div></section>' : '') +
    teamTable(p) + '<div><button class="nv-hq-key small" type="button" data-act="remove">' + icon('trash') + 'Remove this project</button></div></div></div>' + composer('Describe new work for ' + p.name);
}
function teamTable(p) {
  const seats = p.seats?.seats;
  if (!seats) return p.seats?.error ? '<p class="nv-hq-err">' + esc(p.seats.error) + '</p>' : '';
  return '<details class="nv-hq-plan" data-key="team"><summary><b>Team</b>' + esc(TEAMS[p.mode]?.[0] || p.mode) + ', on ' + esc(providerName(p.seats)) + '</summary><ol>' +
    SEATS.map(([k, name]) => '<li class="nv-hq-task"><span class="n"></span><span>' + esc(name) + '</span><span></span>' + model(seats[k]) + '</li>').join('') + '</ol></details>';
}
const providerName = s => s.provider === 'codex' ? 'ChatGPT' : s.provider === 'mixed' ? 'Claude and ChatGPT' : 'Claude';

function strip(path, p, state) {
  const seats = p.seats || {};
  const prov = seats.provider ? '<span class="nv-hq-chip' + (seats.fallback ? ' fallback' : '') + '">' + (seats.fallback ? 'ChatGPT, standing in for Claude' : esc(providerName(seats))) + '</span>' : '';
  return '<div class="nv-hq-crumb"><nav class="path" aria-label="Where you are">' + path.map(([name, kind, extra], i) => i < path.length - 1 ?
      '<button type="button" data-go="' + kind + '"' + (extra || '') + '>' + esc(name) + '</button><i>/</i>' : '<b>' + esc(name) + '</b>').join('') +
    '<span class="nv-hq-chip">' + esc(TEAMS[p.mode]?.[0] || p.mode) + '</span>' + prov + '</nav><span class="gap"></span>' + (state || '') + '</div>';
}

// ---- a thread
function threadView() {
  const p = project, t = p.id === where.project ? p.threads.find(x => x.id === where.thread) : null;
  if (!t) { where = { kind: 'project', project: p.id }; return projectView(); }
  const run = t.runs[t.runs.length - 1] || {}, tasks = run.plan?.tasks || [];
  const live = tasks.filter(k => k.status === 'running').length, queued = tasks.filter(k => k.status === 'waiting').length;
  let words = run.status === 'working' ? (live ? live + (live === 1 ? ' agent working' : ' agents working') : 'The agents are starting') + (queued ? ', ' + queued + ' waiting' : '') : STRIP[run.status] || '';
  if (run.status === 'working' && run.redos) words = 'Sent back. Round ' + (run.redos + 1) + ' of ' + (REDOS + 1) + '. ' + words;
  const st = runMark(run.status);
  const going = ['planning', 'reviewing_plan', 'working', 'writing', 'reviewing_result', 'waiting_owner', 'halted'].includes(run.status);
  const state = (words ? '<span class="nv-hq-state">' + (st === 'you' ? mark('you') : (st ? mark(st) : '') + esc(words)) + '</span>' : '') +
    (going ? '<button class="nv-hq-chip" type="button" data-act="stop" data-keep="stop">' + icon('square') + 'Stop</button>' : '');
  const seats = run.seats?.seats || p.seats?.seats || {};
  let html = strip([['Projects', 'overview'], [p.name, 'project', ' data-project="' + esc(p.id) + '"'], [name(t.title)]], p, state) + '<div class="nv-hq-scroll"><div class="nv-hq-in">';
  // The conversation, in order. The newest run's plan and agents follow the lead's plan message of that run.
  const plans = t.messages.filter(m => m.role === 'lead' && m.plan), lastAsk = t.messages.filter(m => m.ask).pop();
  const lastPlan = plans[plans.length - 1];
  for (const m of t.messages) {
    if (m.role === 'owner') html += '<div class="nv-hq-msg you">' + esc(m.text) + '</div>';
    else if (m.role === 'lead') {
      html += '<div class="nv-hq-msg me"><div class="nv-hq-who"><i></i>Thread lead, ' + esc(short(seats.lead?.label)) + '</div><div class="nv-hq-text">' + (m.plan ? '<p>' + esc(m.text) + '</p>' : rich(m.text)) + '</div></div>';
      if (m === lastPlan && run.plan) html += planBlock(run, seats) + lanes(run);
    } else if (m.role === 'manager' || m.ask) {
      if (m.ask && run.status === 'waiting_owner' && m === lastAsk) continue;   // (the open question is the card at the end)
      if (m.stage === 'plan' && m.verdict === 'approve') continue;  // (said on the plan's foot line)
      html += verdictCard(m, seats);
    }
  }
  if (run.status === 'waiting_owner' && run.ask) {
    html += '<section class="nv-hq-verdict" data-v="ask" aria-label="The manager needs your decision"><div class="head"><div class="nv-hq-who"><i></i>' + (lastAsk?.role === 'lead' ? 'Thread lead, ' + esc(short(seats.lead?.label)) : 'Manager, ' + esc(short(seats.manager?.label))) + '</div><h3>I need your decision before this goes on.</h3><p>' + esc(run.ask) + '</p></div><div class="nv-hq-acts"><form class="nv-hq-answer" data-answer data-project="' + esc(p.id) + '" data-thread="' + esc(t.id) + '">' +
      '<input data-answer-for="' + esc(p.id + '/' + t.id) + '" data-keep="ans-thread" maxlength="4000" placeholder="Your answer" aria-label="Your answer"><button class="nv-hq-key main small" type="submit">Answer</button></form></div></section>';
  }
  if (run.status === 'halted') {
    html += '<section class="nv-hq-verdict" data-v="ask" aria-label="The thread stopped"><div class="head"><div class="nv-hq-who"><i></i>Manager, ' + esc(short(seats.manager?.label)) + '</div><h3>This thread stopped.</h3><p>' + esc(run.now) + '</p></div>' +
      '<div class="nv-hq-acts"><button class="nv-hq-key main small" type="button" data-act="carry">Carry on</button><button class="nv-hq-key small" type="button" data-act="stop">Stop here</button></div></section>';
  }
  if (run.status === 'stopped') html += '<p class="nv-hq-quiet">' + mark('fail') + esc(run.now || 'Stopped by you.') + ' Send a message to start new work in this thread.</p>';
  if (run.status === 'done' && t.chat) html += '<div><button class="nv-hq-key small" type="button" data-act="work" data-chat="' + esc(t.chat) + '">' + icon('code') + 'See the changes</button></div>';
  html += '</div></div>';
  return html + composer('Message the thread lead');
}
function planBlock(run, seats) {
  const plan = run.plan, tasks = plan.tasks, review = (run.reviews || []).filter(r => r.stage === 'plan').pop();
  const changed = new Set((review?.changes || []).map(c => c.n));
  const agreed = run.approved;
  const head = tasks.length + (tasks.length === 1 ? ' task' : ' tasks') + (agreed && review?.automatic ? ', agreed automatically' : agreed ? ', agreed by the manager' + (changed.size ? ' with ' + (changed.size === 1 ? 'one change' : changed.size + ' changes') : '') : run.status === 'reviewing_plan' ? ', with the manager' : '');
  const foot = agreed ? (review?.notes || 'The manager agreed.') : run.status === 'reviewing_plan' ? 'The manager is checking this plan. No agent starts until it agrees.' : review ? review.notes : '';
  return '<details class="nv-hq-plan" data-key="plan-' + esc(where.thread) + '-' + run.n + (agreed ? '-agreed' : '-checking') + '"' + (agreed ? '' : ' open') + '><summary data-keep="plan"><b>Plan</b>' + esc(head) + '</summary>' + (plan.summary ? '<p class="nv-hq-verdictline">' + esc(plan.summary) + '</p>' : '') + '<ol>' +
    tasks.map(k => '<li class="nv-hq-task' + (changed.has(k.n) ? ' changed' : '') + (k.status === 'dropped' ? ' dropped' : '') + '"><span class="n">' + k.n + '</span><span class="t">' + esc(k.title) +
      (k.status === 'dropped' ? ' <small>Dropped by the manager.</small>' : '') + '</span>' + diff(k.difficulty) + (k.status === 'dropped' ? '<span></span>' : model(k.seat || seats[k.difficulty])) + '</li>').join('') + '</ol>' +
    (foot ? '<div class="nv-hq-verdictline">' + mark(agreed ? 'done' : 'mgr') + '<p><b>Manager:</b> ' + esc(foot) + '</p></div>' : '') + '</details>';
}
function lanes(run) {
  const tasks = (run.plan?.tasks || []).filter(k => k.status !== 'dropped');
  if (!run.approved || !tasks.length) return '';
  const count = s => tasks.filter(k => k.status === s).length;
  const parts = [[count('running'), 'working'], [count('done'), 'finished'], [count('waiting'), 'waiting for a free place'], [count('failed'), 'stopped']].filter(([n]) => n).map(([n, w]) => n + ' ' + w);
  const finished = !['working'].includes(run.status);
  return '<details class="nv-hq-plan nv-hq-lanes" data-key="lanes-' + esc(where.thread) + '-' + run.n + (finished ? '-over' : '-live') + '"' + (finished ? '' : ' open') + '><summary data-keep="lanes"><b>Agents</b>' + esc(parts.join(', ')) + (finished ? '' : '<span class="cap">At most ' + AT_ONCE + ' at once</span>') + '</summary>' +
    tasks.map((k, i) => {
      const st = taskMark(k.status);
      const now = k.status === 'waiting' ? 'Starts when one of the others finishes.' : k.status === 'running' ? (k.now || 'Working.') : String(k.report || '').split('\n').find(Boolean) || (k.status === 'done' ? 'Finished.' : 'Stopped.');
      return '<div class="nv-hq-lane" data-st="' + st + '" style="--k:' + i + '">' + mark(st) + '<span class="name">' + esc(k.title) + '</span><span class="meta">' + diff(k.difficulty) + model(k.seat) + '</span>' +
        '<span class="acts">' + (k.job ? '<button class="nv-icon" type="button" data-act="work" data-keep="lane-' + k.n + '" data-tip="See its work in Code" aria-label="See its work in Code">' + icon('code') + '</button>' : '') + '</span>' +
        '<span class="now">' + esc(now.slice(0, 240)) + '</span><span class="time">' + esc(k.started && k.status !== 'waiting' ? took(k.started, k.finished) : '') + '</span></div>';
    }).join('') + '</details>';
}
function verdictCard(m, seats) {
  const v = m.verdict === 'accept' ? 'ok' : m.verdict === 'redo' ? '' : '';
  const heading = m.ask ? 'I asked you.' : m.verdict === 'accept' ? 'Confirmed. This is ready for you.' : m.verdict === 'redo' ? 'Sent back to the lead.' : m.verdict === 'revise' ? 'Sent the plan back to the lead.' : m.verdict === 'ask_owner' ? 'I asked you.' : 'From the manager';
  const who = m.role === 'lead' ? 'Thread lead, ' + esc(short(seats.lead?.label)) : 'Manager, ' + esc(short(seats.manager?.label));
  return '<section class="nv-hq-verdict"' + (v ? ' data-v="' + v + '"' : '') + '><div class="head"><div class="nv-hq-who"><i></i>' + who + '</div><h3>' + esc(heading) + '</h3>' +
    (m.text && m.text !== heading ? '<p>' + esc(m.text) + '</p>' : '') + '</div>' +
    (m.verdict === 'accept' && project?.folder ? '<div class="nv-hq-next"><p><b>Your review comes last.</b> Code changes still wait for you where your settings ask for a review.</p></div>' : '') + '</section>';
}

// ---- a new project
function newForm() {
  const modes = data.modes.modes, here = data.modes.here || [];
  const usual = modes.complex && !modes.complex.error ? modes.complex : Object.values(modes).find(m => !m.error) || {};
  const fallback = usual.fallback, none = !here.length;
  form = { mode: 'complex', custom: null, sig: Date.now() };
  const node = el('div', { class: 'nv-hq-scroll' });
  const models = data.modes.models;
  const cell = s => s ? '<div class="c" data-seat="' + '">' + esc(short(s.label)) + '<small>' + (s.effort ? esc((EFFORT_WORDS[s.effort] || s.effort).toLowerCase()) + ' effort' : 'no effort setting') + '</small></div>' : '<div class="c unset">Your choice</div>';
  const col = key => {
    const m = modes[key] || {}, seats = m.seats || {};
    return '<label class="nv-hq-col"><input type="radio" name="team" value="' + key + '"' + (key === 'complex' ? ' checked' : '') + (m.error ? ' disabled' : '') + '><div class="hd"><b>' + TEAMS[key][0] + '</b><span>' + esc(m.error || TEAMS[key][1]) + '</span></div>' +
      SEATS.map(([k, name]) => key === 'custom' ? '<div class="c unset" data-custom="' + k + '" data-seat="' + name + '">Your choice</div>' : cell(seats[k]).replace('data-seat=""', 'data-seat="' + name + '"')).join('') + '</label>';
  };
  node.innerHTML = '<div class="nv-hq-in wide"><nav class="nv-hq-back" aria-label="Where you are"><button type="button" data-go="overview">Projects</button><i>/</i><b>New project</b></nav><form class="nv-hq-form" data-create novalidate><header><h1>New project</h1><p>Give it a name, point it at a folder if it has one, and choose its team.</p></header>' +
    '<div class="nv-hq-two"><div class="nv-hq-field"><label for="nv-hq-name">Name</label><input type="text" id="nv-hq-name" maxlength="80" placeholder="For example, Bakery website" autocomplete="off"><small class="nv-hq-err" id="nv-hq-name-err" hidden>Give the project a name.</small></div>' +
    '<div class="nv-hq-field"><label for="nv-hq-folder">Folder</label><select id="nv-hq-folder"><option value="+new">A new folder for it</option><option value="">None, no code</option>' + data.folders.map(f => '<option value="' + esc(f.key) + '">' + esc(f.name) + '</option>').join('') + '</select>' +
    '<small>A new folder gets its own repository and shows in Code too. With None, its agents can read and answer, but they cannot change files.</small></div></div>' +
    '<fieldset class="nv-hq-staff"><legend>Team</legend><p class="help">The manager checks every plan before work starts and every result before it counts as done. Each thread has a lead, and the lead hands each task to an agent chosen by how hard the task is.</p>' +
    (none ? '<div class="nv-hq-prov fallback">' + icon('warn') + '<p><b>Neither Claude nor ChatGPT is connected.</b> Connect one in Settings, under Connections, and the teams fill in.</p></div>' :
      fallback ? '<div class="nv-hq-prov fallback">' + icon('help') + '<p><b>Claude is not connected, so this project will run on ChatGPT.</b> Every seat uses the matching GPT model: GPT Luna in place of Haiku, GPT Sol in place of Sonnet, and GPT Astra in place of Opus. The table below already shows the models that will run.</p></div>' :
      '<div class="nv-hq-prov">' + icon('help') + '<p><b>This project will run on Claude.</b> If Claude is ever not connected, JARVIS uses the matching ChatGPT models and tells you in the thread.</p></div>') +
    '<div class="nv-hq-matrix" role="radiogroup" aria-label="Team"><div class="rows"><div></div>' + SEATS.map(([, name, sub]) => '<div>' + name + (sub ? '<small>' + sub + '</small>' : '') + '</div>').join('') + '</div>' +
    ['simple', 'complex', 'advanced', 'custom'].map(col).join('') + '</div><div class="nv-hq-custom" hidden></div>' +
    '<p class="nv-hq-limits">In every team, at most ' + AT_ONCE + ' agents work at once in a thread, and the manager sends work back at most ' + REDOS + ' times before asking you. You can change the team later. The change applies to new work, and agents already working keep the model they started with.</p></fieldset>' +
    '<p class="nv-hq-err" id="nv-hq-form-err" role="alert" hidden></p><div class="nv-hq-submit"><button class="nv-hq-key main" type="submit">Create project</button><button class="nv-hq-key" type="button" data-go="overview">Cancel</button></div></form></div>';
  form.node = node;
  const customBox = node.querySelector('.nv-hq-custom');
  const drawCustom = () => {
    const start = modes[form.startFrom || 'complex']?.seats || {};
    form.custom = form.custom || Object.fromEntries(SEATS.map(([k]) => [k, { model: start[k]?.id || models[0]?.id || '', effort: start[k]?.effort || '' }]));
    customBox.innerHTML = '<div class="top"><b>Your team</b><label>Start from <select data-start>' + ['simple', 'complex', 'advanced'].filter(k => modes[k]?.seats).map(k => '<option value="' + k + '"' + ((form.startFrom || 'complex') === k ? ' selected' : '') + '>' + TEAMS[k][0] + '</option>').join('') + '</select></label>' +
      '<span>Each seat gets its own model and effort.</span></div>' + SEATS.map(([k, name, sub]) => {
        const choice = form.custom[k], m = models.find(x => x.id === choice.model), efforts = m?.efforts || [];
        return '<div class="nv-hq-seat" role="group" aria-label="' + name + '"><div class="lab"><b>' + name + '</b>' + (sub ? '<small>' + sub + '</small>' : '') + '</div>' +
          '<select data-seat-model="' + k + '" aria-label="Model for ' + name.toLowerCase() + '">' + models.map(x => '<option value="' + esc(x.id) + '"' + (x.id === choice.model ? ' selected' : '') + '>' + esc(x.label) + (x.provider === 'codex' ? ' (ChatGPT)' : '') + '</option>').join('') + '</select>' +
          '<div class="eff">' + (efforts.length ? '<span class="nv-hq-seg" role="group" aria-label="Effort for ' + name.toLowerCase() + '">' + efforts.filter(e => EFFORT_WORDS[e]).map(e => '<button type="button" data-seat-effort="' + k + '" data-effort="' + e + '" aria-pressed="' + (choice.effort === e) + '">' + EFFORT_WORDS[e] + '</button>').join('') + '</span>' :
            '<em>This model has no effort setting.</em>') + '</div></div>';
      }).join('') + (lighterHard() ? '<p class="nv-hq-hint">' + icon('help') + 'Hard tasks get a lighter model than easier ones here. That is allowed, but they may come back weaker.</p>' : '');
    SEATS.forEach(([k]) => { const c = node.querySelector('[data-custom="' + k + '"]'), m = models.find(x => x.id === form.custom[k].model); if (c && m) { c.classList.remove('unset'); c.innerHTML = esc(short(m.label)) + '<small>' + (form.custom[k].effort ? esc((EFFORT_WORDS[form.custom[k].effort] || '').toLowerCase()) + ' effort' : 'no effort setting') + '</small>'; } });
  };
  const rank = id => { const m = models.find(x => x.id === id)?.label?.toLowerCase() || ''; return /fable/.test(m) ? 4 : /opus|astra/.test(m) ? 3 : /sonnet|sol|terra/.test(m) ? 2 : 1; };
  const lighterHard = () => form.custom && (rank(form.custom.hard.model) < rank(form.custom.medium.model) || rank(form.custom.hard.model) < rank(form.custom.easy.model));
  node.addEventListener('change', e => {
    if (e.target.name === 'team') { form.mode = e.target.value; customBox.hidden = form.mode !== 'custom'; if (form.mode === 'custom') drawCustom(); }
    else if (e.target.dataset.start) { form.startFrom = e.target.value; form.custom = null; drawCustom(); }
    else if (e.target.dataset.seatModel) {
      const k = e.target.dataset.seatModel, m = models.find(x => x.id === e.target.value);
      form.custom[k] = { model: e.target.value, effort: m?.efforts?.includes(form.custom[k].effort) ? form.custom[k].effort : (m?.efforts?.includes('medium') ? 'medium' : '') };
      drawCustom(); node.querySelector('[data-seat-model="' + k + '"]')?.focus();
    }
  });
  node.addEventListener('click', e => {
    const b = e.target.closest('[data-seat-effort]'); if (!b) return;
    const k = b.dataset.seatEffort; form.custom[k].effort = b.dataset.effort;
    drawCustom(); node.querySelector('[data-seat-effort="' + k + '"][data-effort="' + b.dataset.effort + '"]')?.focus();
  });
  node.querySelector('form').addEventListener('submit', async e => {
    e.preventDefault();
    const name = node.querySelector('#nv-hq-name'), err = node.querySelector('#nv-hq-name-err'), bad = node.querySelector('#nv-hq-form-err');
    err.hidden = !!name.value.trim(); bad.hidden = true;
    if (!name.value.trim()) { name.focus(); return; }
    const button = e.submitter || node.querySelector('[type=submit]'); button.disabled = true;
    try {
      const made = await api('/api/hq', { action: 'create', name: name.value.trim(), folder: node.querySelector('#nv-hq-folder').value, mode: form.mode, custom: form.mode === 'custom' ? form.custom : null });
      notify('Project created. Describe its first piece of work.');
      open.add(made.id); store.set('nv-hq-open', [...open]);
      go({ kind: 'project', project: made.id });
      setTimeout(() => view.querySelector('.nv-hq-composer textarea')?.focus(), 300);
    } catch (error) { bad.textContent = error.message; bad.hidden = false; button.disabled = false; }
  });
  setTimeout(() => node.querySelector('#nv-hq-name')?.focus(), 50);
  return node;
}

// ---------------------------------------------------------------- acting
view.addEventListener('click', async e => {
  const g = e.target.closest('[data-go]');
  if (g) { e.preventDefault(); return go({ kind: g.dataset.go, project: g.dataset.project, thread: g.dataset.thread }); }
  const a = e.target.closest('[data-act]'); if (!a) return;
  const act = a.dataset.act;
  try {
    if (act === 'retry') return refresh(true);
    if (act === 'stop') {
      if (!(await N.confirmBox({ title: 'Stop this thread?', text: 'Nothing more is planned or started. Coding jobs that are running finish as ordinary jobs.', ok: 'Stop', danger: true }))) return;
      await api('/api/hq', { action: 'stop', project: a.dataset.project || where.project, thread: a.dataset.thread || where.thread }); say('The thread stopped.');
    } else if (act === 'carry') { a.disabled = true; await api('/api/hq', { action: 'start', project: where.project, thread: where.thread }); say('The thread carries on.'); }
    else if (act === 'remove') {
      if (!(await N.confirmBox({ title: 'Remove this project?', text: 'It leaves the Projects tab. Its folder and the work already merged stay as they are.', ok: 'Remove', danger: true }))) return;
      await api('/api/hq', { action: 'remove', project: where.project }); go({ kind: 'overview' }); return;
    } else if (act === 'work') {
      const t = project?.threads.find(x => x.id === where.thread), chat = a.dataset.chat || t?.chat;
      if (!chat) return notify('Its work is not ready to show yet.');
      leave(); modes.querySelector('[data-mode="code"]')?.click(); await openChat(chat);
      return;
    }
    refresh(true);
  } catch (error) { toast(error.message); }
});
view.addEventListener('input', e => { if (e.target.matches('.nv-hq-composer textarea')) { fit(e.target); closePick(false); } });
view.addEventListener('keydown', e => {
  if (e.target.matches('.nv-hq-composer textarea') && e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); e.target.form.requestSubmit(); }
});
view.addEventListener('submit', async e => {
  const f = e.target; e.preventDefault();
  if (f.matches('[data-answer]')) {
    const input = f.querySelector('input'), text = input.value.trim(), stopped = f.matches('[data-stopped]');
    if (!text && !stopped) return input.focus();
    f.querySelectorAll('button,input').forEach(x => { x.disabled = true; });
    try {
      if (text) await api('/api/hq', { action: 'tell', project: f.dataset.project, thread: f.dataset.thread, text });
      else await api('/api/hq', { action: 'start', project: f.dataset.project, thread: f.dataset.thread }); input.value = ''; say('Answered. The thread carries on.'); view.querySelector('.nv-hq-composer textarea')?.focus(); refresh(true); }
    catch (error) { toast(error.message); f.querySelectorAll('button,input').forEach(x => { x.disabled = false; }); }
    return;
  }
  if (!f.matches('[data-send]')) return;
  const box = f.querySelector('textarea'), text = box.value.trim(); if (!text) return;
  const send = f.querySelector('button'); send.disabled = true;
  try {
    if (where.kind === 'thread') await api('/api/hq', { action: 'tell', project: where.project, thread: where.thread, text });
    else {
      let pid = where.project;
      if (!pid) {
        const ps = data?.projects || [];
        if (ps.length === 1) pid = ps[0].id;
        else if (!ps.length) { notify('Create a project first.'); go({ kind: 'new' }); return; }
        else {
          const named = ps.find(p => text.toLowerCase().includes(p.name.toLowerCase()));
          if (!named) {
            picking = true; view.querySelector('.nv-hq-pick')?.remove();
            view.querySelector('.nv-hq-cwrap').insertAdjacentHTML('beforeend', picker());
            view.querySelector('[data-pick]')?.focus(); return;
          }
          pid = named.id;
        }
      }
      await sendTo(pid, text);
    }
    box.value = ''; fit(box); say('Sent. The lead is on it.');
    refresh(true);
  } catch (error) { toast(error.message); }
  finally { send.disabled = false; }
});
document.addEventListener('visibilitychange', () => { if (!document.hidden && on()) refresh(); });
if (store.get('nv-hq-on', false) && !new URLSearchParams(location.search).has('mini')) setTimeout(enter, 0);
else setTimeout(watch, 1500);
})();
