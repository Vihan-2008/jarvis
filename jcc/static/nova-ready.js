/* "Get everything ready": its owner's own list of what to open and where each thing goes, and the list ticking off as it
   runs. Nothing is on the list until they put it there. In Talk both are panels (nova-pullup.js); from Settings, /ready or
   a typed message they are a box in the middle. What is chosen is kept by the app (jcc/ready.py) at every change. */
'use strict';
(() => {
const N = window.Nova; if (!N) return;
const { el, icon, notify } = N, up = N.pullup;
if (!up) {      // the small window: it only says how it goes, when it is the one holding the conversation
  N.pullup = { hear: event => { if (event.k === 'ready' && event.say && N.voiceState?.().voiceMode) N.sayNext?.(event.say); }, said: () => null, escape: () => false, owns: () => false, tell() {}, pane: () => false };
  return;
}
const { ask, node, button } = up;
const PLACES = [['left', 'Left half'], ['right', 'Right half'], ['full', 'Full screen'], ['behind', 'Behind'], ['any', 'As it opens']];
const LINK = /^(?:https?:\/\/)?(?:[\w-]+\.)+[a-z]{2,}(?:[/?#]\S*)?$/i;
const same = (a, b) => a.kind === b.kind && (a.target && b.target ? a.target === b.target : a.name.toLowerCase() === b.name.toLowerCase());
const iconB = (name, label, press) => { const b = el('button', { type: 'button', 'aria-label': label, title: label }, icon(name)); b.onclick = press; return b; };

/* ---------- choosing ---------- */
async function choose(p, mine = () => true) {
  if (!p.body.childElementCount) up.wait(p, 'Looking at what is installed');
  const got = await ask('ready'); if (!mine()) return;
  if (!got.can) return void up.trouble(p, got.why, false);
  let items = got.items, saving = Promise.resolve(), kept = JSON.stringify(items);
  const list = el('ol', { class: 'nv-pick', 'aria-label': 'What opens, in order' }), hint = node('p', 'nv-pull-hint'), chips = node('div', 'nv-chips'), end = node('div', 'nv-ready-end');
  const find = el('input', { class: 'nv-ready-find', type: 'text', placeholder: 'Find an app or project, or paste a link', 'aria-label': 'Find an app or project, or paste a link', autocomplete: 'off', spellcheck: false });
  // Every change is kept at once. When it cannot be, the list goes back to what was kept, and says so.
  const keep = () => {
    draw(); const wanted = JSON.stringify(items);
    saving = saving.then(async () => {
      try { const now = await ask('ready-save', { items: JSON.parse(wanted) }); kept = JSON.stringify(now.items); if (JSON.stringify(items) === wanted) { items = now.items; draw(); } }
      catch (error) { items = JSON.parse(kept); draw(); notify(error.message); }
    });
    return saving;
  };
  const add = one => { const used = items.map(i => i.place); items = [...items, { place: ['left', 'right'].find(w => !used.includes(w)) || 'behind', screen: 0, ...one }]; find.value = ''; keep(); find.focus(); };
  function draw() {
    const held = list.contains(document.activeElement) ? [document.activeElement.dataset.row, document.activeElement.dataset.part] : null;
    list.replaceChildren(...items.map((item, i) => {
      const row = node('li'), name = node('b', '', item.name), where = node('span', 'where'), pick = el('select', { 'aria-label': 'Where ' + item.name + ' goes', data: { row: i, part: 'where' } });
      if (item.kind !== 'app') name.append(node('small', '', { site: 'Website', playlist: 'Spotify', project: 'Project folder' }[item.kind]));
      for (const [value, label] of PLACES) pick.append(el('option', { value, textContent: label, selected: item.place === value }));
      pick.onchange = () => { items[i] = { ...item, place: pick.value }; keep(); }; where.append(pick);
      if (got.screens.length > 1) {
        const on = el('select', { 'aria-label': 'Which screen ' + item.name + ' goes on', data: { row: i, part: 'screen' } });
        for (const s of got.screens) on.append(el('option', { value: s.number, textContent: s.label, selected: (item.screen || 1) === s.number }));
        on.onchange = () => { items[i] = { ...item, screen: Number(on.value) }; keep(); }; where.append(on);
      }
      const upB = iconB('up', 'Open ' + item.name + ' earlier', () => { [items[i - 1], items[i]] = [items[i], items[i - 1]]; keep(); list.querySelector('[data-row="' + (i - 1) + '"][data-part="up"]:not(:disabled)')?.focus(); }), offB = iconB('x', 'Take out ' + item.name, () => { items = items.filter((_, k) => k !== i); keep(); (list.querySelector('[data-row="' + Math.min(i, items.length - 1) + '"][data-part="off"]') || find).focus(); });
      Object.assign(upB.dataset, { row: i, part: 'up' }); Object.assign(offB.dataset, { row: i, part: 'off' }); upB.disabled = !i;
      row.append(name, where, upB, offB); return row;
    }));
    if (held) list.querySelector('[data-row="' + held[0] + '"][data-part="' + held[1] + '"]')?.focus();
    hint.textContent = items.length ? 'Opens in this order. Add more:' : 'Pick what you want open. I’ll remember it.';
    tryB.disabled = !items.length; offer();
  }
  // What can be added: what is open now to begin with, then whatever matches the words, or the link itself.
  function offer() {
    const said = find.value.trim(), low = said.toLowerCase(), rows = [];
    if (LINK.test(said)) { const list = /open\.spotify\.com\/(?:[\w-]+\/)?playlist\//i.test(said); rows.push([list ? 'Add this Spotify playlist' : 'Add ' + said.replace(/^https?:\/\/(www\.)?/i, '').slice(0, 40), { kind: list ? 'playlist' : 'site', name: said, target: said }]); }
    else {
      const apps = low ? got.apps.filter(a => a.toLowerCase().includes(low)).sort((a, b) => a.toLowerCase().indexOf(low) - b.toLowerCase().indexOf(low) || a.length - b.length) : got.open;
      for (const name of apps) rows.push([name, { kind: 'app', name }]);
      for (const project of got.projects.filter(x => low && x.name.toLowerCase().includes(low))) rows.push([project.name + ' (project)', { kind: 'project', name: project.name, target: project.key }]);
    }
    const left = rows.filter(([, one]) => !items.some(i => same(i, one))).slice(0, 12);
    chips.replaceChildren(...left.map(([label, one]) => button(label, () => add(one))));
    if (!left.length && low) chips.append(node('span', 'nv-pull-hint', items.some(i => i.name.toLowerCase().includes(low)) ? 'That is on your list already.' : 'Nothing installed is called that. A website works too: paste its address.'));
  }
  const tryB = button('Try it', async b => { b.disabled = true; await saving; try { await ask('ready-run'); p.shut?.(); show('run'); } catch (error) { b.disabled = false; notify(error.message); } }, 'nv-pull-main');
  find.oninput = offer; find.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); chips.querySelector('button')?.click(); } };
  end.append(tryB, button('Done', () => p.shut?.())); p.note.textContent = '';
  p.body.replaceChildren(list, hint, find, chips, end); draw();
}

/* ---------- running ---------- */
const STATES = { next: ['next', ''], opening: ['', 'Opening'], up: ['ok', 'Ready'], there: ['ok', 'Moved'], loose: ['ok', 'Open'], missing: ['no', 'Not found'], failed: ['no', 'Did not open'], stopped: ['no', 'Not opened'] };
let run = null;
async function follow(p, mine = () => true) {
  const log = node('ol', 'log'), end = node('div', 'nv-pull-foot'); p.body.replaceChildren(log, end);
  p.redraw = () => {
    if (!run) return;
    p.note.textContent = run.live ? 'Opening' : run.items.every(i => STATES[i.state][0] === 'ok') ? 'Ready' : 'Finished';
    run.items.forEach((item, i) => {
      let row = log.children[i]; if (!row) { row = node('li'); row.append(node('i'), node('span'), node('small')); log.append(row); }
      const [name, word] = STATES[item.state] || STATES.next, text = item.name + (item.where ? ', ' + item.where : ''); row.className = name;
      if (row.children[1].textContent !== text) row.children[1].textContent = text; row.children[2].textContent = word;
    });
    end.replaceChildren(...run.items.filter(i => i.note).map(i => node('p', 'nv-pull-hint', i.note)), run.live ? button('Stop', b => { b.disabled = true; ask('ready-stop').catch(error => notify(error.message)); }) : button('Change what opens', () => { p.shut?.(); show('set'); }));
  };
  if (!run) { const got = await ask('ready'); if (!mine()) return; run = got.run; if (!run) { p.shut?.(); return void show('set'); } }
  p.redraw();
}

/* ---------- where they are shown ---------- */
const drawn = new Set();
const kind = (title, words, fill) => ({ skin: 'paper', fits: true, title: () => title, words, fill(p, mine) { p.shut = () => up.close(p.kind); if (fill === follow) drawn.add(p); p.off = () => drawn.delete(p); return fill(p, mine); } });
up.kinds.readyset = kind('Your “ready” list', 'ready list apps change', choose);
up.kinds.ready = { ...kind('Getting you set up', 'ready apps opening', follow), skin: '', busy: () => !!run?.live };
let box = null;
function show(what) {
  if (up.talking()) { if (what === 'set' && !run?.live) up.close('ready'); return void up.open(what === 'set' ? 'readyset' : 'ready'); }   // (a finished run makes room for the list)
  box?.close();
  const d = box = N.dialog('<div class="nv-ready-top"><h2></h2><span class="nv-pull-note"></span></div><div></div>', 'nv-ready-dialog'), p = { body: d.lastChild, note: d.querySelector('.nv-pull-note'), shut: () => d.close() };
  p.body.classList.add('nv-ready-box'); d.querySelector('h2').textContent = what === 'set' ? 'What “Get everything ready” opens' : 'Getting you set up'; d.setAttribute('aria-label', d.querySelector('h2').textContent);
  d.firstChild.append(iconB('x', 'Close', () => d.close())); d.addEventListener('close', () => { drawn.delete(p); if (box === d) box = null; });
  if (what === 'set') choose(p).catch(error => up.trouble(p, error.message, false)); else { drawn.add(p); follow(p).catch(error => up.trouble(p, error.message, false)); }
}
N.readyShow = show; N.readyStop = () => { if (run?.live) ask('ready-stop').catch(() => {}); };
N.readyHear = event => {
  if (event.run) { run = event.run; if (event.begin) { up.close('readyset'); show('run'); } for (const p of drawn) p.redraw?.(); }
  if (event.choose) show('set');
  if (event.list) up.refresh('readyset');
  if (event.say && up.talking()) N.sayNext?.(event.say);
};
})();
