/* "Send feedback" (/feedback, and the account menu): a box around the form of feedback.js, which runs in a sealed frame of
   its own. This page gives it nothing but the colours of the window, and hears only: how tall it is, that it was sent, or
   that it could not be (then the way to GitHub is offered here). What was typed stays when the box is closed. */
(() => {
'use strict';
const N = window.Nova; if (!N?.dialog) return;
const ISSUES = 'https://github.com/Vihan-2008/jarvis/issues/new?';
let box = null, frame = null;
const light = () => document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
const COLOURS = ['surface', 'surface-2', 'surface-3', 'line', 'line-2', 'ink', 'ink-2', 'accent', 'bad'];
const greet = () => {
  const now = getComputedStyle(box), colours = { bg: now.backgroundColor };
  for (const name of COLOURS) colours[name] = now.getPropertyValue('--' + name).trim();
  frame.contentWindow?.postMessage({ open: light(), colours }, '*');
};

function open() {
  if (!box) {
    box = N.el('dialog', { class: 'nv-feedback', 'aria-labelledby': 'nv-feedback-title' }, '<div class="tool-heading"><h2 id="nv-feedback-title">Send feedback</h2><button class="plain" type="button" data-shut>Close</button></div>' +
      '<iframe title="Feedback form" src="/feedback" sandbox="allow-scripts allow-forms" allow="focus-without-user-activation *" referrerpolicy="no-referrer"></iframe><p class="nv-feedback-more" hidden><a target="_blank" rel="noopener noreferrer">Post it on GitHub instead</a></p>');
    frame = box.querySelector('iframe'); box.querySelector('[data-shut]').onclick = () => box.close();
    // (The keyboard stays with a frame that is gone from sight, unless this page takes it back.)
    box.addEventListener('close', () => { const back = document.activeElement; frame.blur(); window.focus(); back?.blur?.(); back?.focus?.(); });
    document.body.append(box);
  }
  if (!box.open) box.showModal();
  frame.focus(); greet();
}
addEventListener('message', event => {
  const said = frame && event.source === frame.contentWindow && event.data?.feedback; if (!said) return;
  if (said.ready) { if (box.open) frame.focus(); greet(); }      // (the form can take the keyboard only from a frame that has it)
  if (Number.isFinite(said.height)) frame.style.height = Math.min(Math.max(said.height + 12, 120), 1400) + 'px';
  if (said.close) box.close();
  if (typeof said.failed === 'string') {
    const more = box.querySelector('.nv-feedback-more'), ok = said.failed.startsWith(ISSUES);
    more.hidden = !ok; if (ok) { more.querySelector('a').href = said.failed; setTimeout(() => { box.scrollTop = box.scrollHeight; }, 60); }      // (once the frame has grown)
  }
});
N.feedback = open;
})();
