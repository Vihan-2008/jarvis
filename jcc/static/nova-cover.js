/* The start of JARVIS's own app window. While JARVIS is starting, a cover stands over this page (jcc/window/starting.js).
   This page gives the window two things for it: how it looks, for the next start, and the message box, for what was typed
   on the cover. How it looks holds nothing of anybody's: no chats, projects, names, titles or words typed. */
(() => {
  'use strict';
  const shell = window.jarvisShell, body = document.body, root = document.documentElement, $ = id => document.getElementById(id);
  if (!shell?.keep || shell.kind !== 'main') return;

  /* ---- what was typed on the cover ---- */
  let from = -1, to = -1, end = 0;
  window.jarvisTyped = async ({ text, at, send, pressed }, last) => {
    const box = $('message'); if (!box) return false;
    if (from < 0) {
      if (!text && !last) { box.focus(); from = to = box.value.length; return true; }
      if (box.value && text) box.value += '\n';                          // (a message half written before stands there already)
      from = to = box.value.length;
    }
    const drafted = from > 0;
    if (box.value.slice(from, to) !== text) {
      const caret = box.selectionStart, after = box.value.length - caret;
      box.value = box.value.slice(0, from) + text + box.value.slice(to); to = from + text.length;
      const next = last ? box.value.length - after : from + at; box.setSelectionRange(next, next);
      box.dispatchEvent(new Event('input', { bubbles: true }));
    }
    if (!last) { box.focus(); return true; }
    end = to; from = to = -1;
    if (send && text.trim()) {
      if (drafted) window.Nova?.notify?.('Something you had not sent yet was still in the box. Look it over, then press Enter.');
      else void (async () => { for (let i = 0; i < 200 && !state; i++) await new Promise(go => setTimeout(go, 50)); $('composer').requestSubmit(); })();
    } else if (pressed) [...document.querySelectorAll('.topbar button, .composer-wrap button, .sidebar button')].find(b => b.matches(pressed) && !b.disabled)?.click();
    return true;
  };
  /* What reached the cover after that belongs behind it, before anything typed here since. */
  window.jarvisTyped.late = text => {
    const box = $('message'); if (!box) return false;
    const at = Math.min(end, box.value.length), caret = box.selectionStart; box.value = box.value.slice(0, at) + text + box.value.slice(at); end = at + text.length;
    const next = caret >= at ? caret + text.length : caret; box.setSelectionRange(next, next); box.dispatchEvent(new Event('input', { bubbles: true })); return true;
  };

  /* ---- how it looks ---- */
  const busy = ['nv-voice', 'nv-setup', 'nv-make', 'nv-mini', 'nv-pulled', 'nv-panel', 'nv-projects', 'nv-gallery-on', 'nv-drop', 'nv-dragging', 'nv-grouped'];
  const passing = /^(nv-booting|nv-settling|nv-away|nv-full|nv-working|nv-thinking|nv-pondering|nv-speaking|nv-listening)$/;
  const classes = node => [...node.classList].filter(name => !passing.test(name)).join(' ');
  function picture() {
    const copy = document.createElement('body');
    for (const node of [$('nv-stage'), document.querySelector('.layout'), $('nv-side-toggle')]) if (node) copy.append(node.cloneNode(true));
    copy.querySelectorAll('canvas, script, iframe, video, audio, dialog, .nav-list > *, #messages > *, #details, .offline, [popover]').forEach(node => node.remove());
    for (const id of ['chat-title', 'chat-caption', 'project-pill', 'chat-turn-state', 'nv-account-state', 'history-count', 'service-status']) { const node = copy.querySelector('#' + id); if (node) node.textContent = ''; }
    copy.querySelectorAll('select, .nv-asks, .nv-thread, .nv-attached').forEach(node => node.replaceChildren());
    for (const node of copy.querySelectorAll('*')) {
      for (const { name } of [...node.attributes]) if (/^on|^(nonce|title|value|srcset|href|data-tip|contenteditable)$/.test(name)) node.removeAttribute(name);
      if (node.localName === 'img' && !/^(\/logo\.png|\/holo\/)/.test(node.getAttribute('src') || '')) node.removeAttribute('src');
    }
    copy.querySelector('#nv-stage')?.classList.add('nv-getting');
    const box = copy.querySelector('#message'); if (box) { box.textContent = ''; box.style.height = ''; }
    return { root: classes(root), style: root.getAttribute('style') || '', body: classes(body), sheets: [...document.querySelectorAll('link[rel=stylesheet]:not([disabled])')].filter(link => !link.disabled).map(link => link.getAttribute('href')), html: copy.innerHTML };
  }
  let waiting = 0, before = '';
  function soon() {
    clearTimeout(waiting);
    waiting = setTimeout(() => (window.requestIdleCallback || setTimeout)(() => {
      if (document.hidden || root.classList.contains('nv-booting') || busy.some(name => body.classList.contains(name)) || document.querySelector('dialog[open]')) return;
      const look = JSON.stringify(picture()); if (look !== before) shell.keep(before = look);
    }), 1200);
  }
  new MutationObserver(soon).observe(body, { attributes: true, attributeFilter: ['class'] });
  new MutationObserver(soon).observe(root, { attributes: true, attributeFilter: ['class', 'data-theme'] });
  addEventListener('resize', soon); soon();
})();
