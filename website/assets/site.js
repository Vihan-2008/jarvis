/* The website's own script: which download fits this computer, the hologram's states, the "show me" window, and the filter
   on the features page. Everything can be read without it. */
(() => {
  'use strict';
  const root = document.documentElement, $ = (s, from = document) => from.querySelector(s), $$ = (s, from = document) => [...from.querySelectorAll(s)];
  root.classList.remove('no-js');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');

  /* ---------- the download for this computer ---------- */
  const ua = navigator.userAgent, phone = /iPhone|iPad|Android/i.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
  const os = phone ? '' : /Windows/i.test(ua) ? 'windows' : /Macintosh/i.test(ua) ? 'mac' : '';
  if (os) {
    for (const a of $$('[data-get]')) { a.href = a.dataset[os]; $('span', a).textContent = os === 'mac' ? 'Download for Mac' : 'Download for Windows'; }
  }
  const pick = $('.pick');
  if (pick) {                                          // the download page: one computer at a time, this one first
    const names = { windows: 'Windows', mac: 'Mac' };
    const choose = (which, known) => {
      for (const b of $$('button', pick)) b.setAttribute('aria-pressed', String(b.dataset.os === which));
      for (const name of Object.keys(names)) $('#' + name).hidden = name !== which;
      $('#get-title').textContent = known ? 'Get JARVIS for ' + names[which] : 'Get JARVIS';
    };
    pick.hidden = false; pick.closest('.getting').classList.add('picked');
    $('.elsewhere').hidden = !phone;
    pick.addEventListener('click', event => { const b = event.target.closest('button'); if (b) choose(b.dataset.os, true); });
    const asked = location.hash.slice(1);
    choose(names[asked] ? asked : os || 'windows', !!(names[asked] || os));
    addEventListener('hashchange', () => { const to = location.hash.slice(1); if (names[to]) choose(to, true); });
  }

  /* ---------- the hologram ---------- */
  const hero = $('.hero');
  if (hero) {
    const figure = $('.figure'), canvas = $('canvas', figure), core = window.NovaCore, began = !!core?.mount(canvas); let live = began;
    // Until the hologram is ready its still picture stands there, and it stays where this computer cannot draw it.
    canvas.addEventListener('hologram', () => { figure.classList.add('live'); $('img', figure).src = core.picture(core.id); });
    canvas.addEventListener('nohologram', () => { live = false; figure.classList.remove('live'); $('.states').hidden = $('.look').hidden = true; });
    $('.states').hidden = $('.look').hidden = !live;
    const look = $('.look select');
    if (live) { look.append(...core.LIST.map(one => new Option(one.name, one.id))); look.value = core.id; look.addEventListener('change', () => core.choose(look.value)); }
    const states = $('.states'), buttons = $$('button', states), who = $('.who'), words = $('.words');
    const SAID = { listening: ['Listening', '“Email Asha about the review on Thursday.”'], thinking: ['Thinking', 'Writing the email'], speaking: ['Speaking', '“It is written. Shall I send it?”'] };
    let talking = 0, tour = [];
    function show(name) {
      hero.dataset.holo = name; who.textContent = SAID[name][0]; words.textContent = SAID[name][1];
      buttons.forEach((b, i) => { const on = b.dataset.state === name; b.setAttribute('aria-pressed', String(on)); if (on) states.dataset.at = i; });
      clearInterval(talking);
      if (!live) return;
      core.set({ state: name }); core.voice(0);
      if (name === 'speaking' && !calm.matches) {          // the mouth moves for as long as the sentence would take
        const from = performance.now();
        talking = setInterval(() => { const t = (performance.now() - from) / 1000; if (t > 2.6) { clearInterval(talking); core.voice(0); } else core.voice(0.35 + 0.35 * Math.sin(t * 17) * Math.sin(t * 5.3)); }, 60);
      }
    }
    const endTour = () => { tour.forEach(clearTimeout); tour = []; };
    buttons.forEach(b => b.addEventListener('click', () => { endTour(); show(b.dataset.state); }));
    if (live) {
      if (matchMedia('(max-width: 900px)').matches || core.software) core.light(true);
      const settle = () => core.still(calm.matches || !seen);
      let seen = true;
      new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; settle(); }).observe(canvas);
      calm.addEventListener('change', settle); settle();
    }
    show('listening');
    // Once, on opening the page: one request from hearing it to answering it. Pressing a state ends this.
    if (live && !calm.matches) tour = [setTimeout(() => show('thinking'), 3200), setTimeout(() => show('speaking'), 5600)];
  }

  /* ---------- "show me" and "do it" ---------- */
  const desk = $('.desk');
  if (desk) {
    const sheet = $('.sheet', desk), sw = $('.sw.dark-switch', desk), step = $('.step', desk), hint = $('.hint', desk), asks = $$('.asks button');
    let timers = [], running = false, escaped = -Infinity;
    const finish = text => { running = false; step.textContent = text; hint.hidden = true; };
    const later = (ms, act) => timers.push(setTimeout(act, calm.matches ? 0 : ms));
    function run(name) {
      timers.forEach(clearTimeout); timers = [];
      desk.classList.remove('there', 'pressed'); sheet.classList.remove('dark'); sw.classList.remove('on');
      asks.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.ask === name)));
      desk.dataset.show = name; desk.setAttribute('aria-label', name === 'do' ? desk.dataset.do : desk.dataset.point);
      running = name === 'do'; hint.hidden = !running;
      if (!running) return;
      step.textContent = 'Looking for “Dark mode”';
      const pointer = $('.pointer', desk);
      later(900, () => {
        const a = sw.getBoundingClientRect(), b = desk.getBoundingClientRect();
        pointer.style.translate = (a.left - b.left + a.width / 2 - b.width / 2) + 'px ' + (a.top - b.top + a.height / 2 - b.height / 2) + 'px';
        step.textContent = 'Pressing “Dark mode”';
      });
      later(2600, () => { desk.classList.add('pressed'); sw.classList.add('on'); sheet.classList.add('dark'); });
      later(3200, () => finish('Dark mode is on'));
    }
    // The line says Esc twice stops it, so here it does too.
    document.addEventListener('keydown', event => {
      if (event.key !== 'Escape' || !running) return;
      if (event.timeStamp - escaped < 1000) {
        timers.forEach(clearTimeout); finish('Stopped');
        desk.setAttribute('aria-label', 'A made-up settings window. JARVIS was stopped.');
      }
      escaped = event.timeStamp;
    });
    asks.forEach(b => b.addEventListener('click', () => { $('.pointer', desk).style.translate = ''; run(b.dataset.ask); }));
  }

  /* ---------- features: the filter, and where you are in the list ---------- */
  const find = $('.find');
  if (find) {
    const groups = $$('.group'), nothing = $('.nothing'), links = new Map($$('.toc a').map(a => [a.hash.slice(1), a]));
    const unmark = () => links.forEach(a => a.removeAttribute('aria-current'));
    const watch = new IntersectionObserver(entries => {
      if (find.value.trim()) return;                                         // while searching, no group is "where you are"
      for (const entry of entries) if (entry.isIntersecting) { unmark(); links.get(entry.target.id)?.setAttribute('aria-current', 'true'); }
    }, { rootMargin: '-20% 0px -70% 0px' });
    const filter = () => {
      const wanted = find.value.toLowerCase().split(/\s+/).filter(Boolean); let any = false;
      for (const group of groups) {
        let here = false;
        const name = $('h2', group).textContent.toLowerCase();                 // a word may be the group's name: "memory" shows all of Memory
        for (const row of $$('.rows > div', group)) { const text = name + ' ' + row.textContent.toLowerCase(), on = wanted.every(w => text.includes(w)); row.hidden = !on; here = here || on; }
        group.hidden = !here; any = any || here;
      }
      nothing.textContent = any ? '' : 'No feature matches that. Try a shorter word.';
      unmark(); watch.disconnect(); groups.forEach(g => watch.observe(g));     // looks again at where the page is now
    };
    find.addEventListener('input', filter);
    // Choosing a group shows it, whatever was being looked for.
    $$('.toc a').forEach(a => a.addEventListener('click', () => { find.value = ''; filter(); }));
    groups.forEach(g => watch.observe(g));
  }
})();
