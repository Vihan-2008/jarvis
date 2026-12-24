/* What JARVIS's own page may ask of the window it is in. Nothing else of this program can be reached from a page. */
'use strict';
const { contextBridge, ipcRenderer } = require('electron');
const kind = (process.argv.find(a => a.startsWith('--jarvis-kind=')) || '').slice(14) || 'main';
const listeners = [];
let full = false;
ipcRenderer.on('full', (_, on) => { full = !!on; mark(); listeners.forEach(tell => { try { tell(full); } catch {} }); });
ipcRenderer.on('active', (_, on) => document.documentElement?.classList.toggle('nv-away', !on));
function mark() {
  const root = document.documentElement; if (!root) return;
  root.dataset.shell = process.platform === 'darwin' ? 'mac' : process.platform === 'win32' ? 'windows' : 'linux';
  root.classList.toggle('nv-full', full);
}
if (kind === 'cover') contextBridge.exposeInMainWorld('jarvisCover', {      // what stands over the page until it is ready (starting.js)
  start: () => ipcRenderer.sendSync('cover'),
  typed: text => ipcRenderer.send('cover-typed', String(text)),
  retry: () => ipcRenderer.send('retry'),
});
else contextBridge.exposeInMainWorld('jarvisShell', {
  system: process.platform, kind,
  full: () => full,
  onFull: tell => { if (typeof tell === 'function') listeners.push(tell); },
  look: (background, ink) => ipcRenderer.send('look', String(background), String(ink)),   // the window's own buttons take the page's colours
  press: what => ipcRenderer.send('press', String(what)),       // full, window, minimize, close
  high: value => ipcRenderer.send('high', Number(value)),       // the capsule: as tall as what it says
  typing: on => ipcRenderer.send('typing', !!on),               // the capsule: its owner writes on the card in it, or has finished
  ready: () => ipcRenderer.send('ready'),                       // the page stands complete: the cover over it can go
  keep: look => ipcRenderer.send('keep', String(look)),         // how it looks, for the cover of the next start (nova-cover.js)
});
// (The page's first style must already know which kind of window it is in, or it would jump once.)
if (document.documentElement) mark();
else new MutationObserver((_, watch) => { if (document.documentElement) { watch.disconnect(); mark(); } }).observe(document, { childList: true });
if (kind === 'mini') {        // it is being moved (see main.js follow): the button was let go, wherever the pointer is
  ipcRenderer.on('capsule', (_, on) => { document.documentElement?.classList.toggle('nv-cap-in', !!on); dispatchEvent(new Event(on ? 'nv-cap-in' : 'nv-cap-out')); });
  addEventListener('pointerdown', () => ipcRenderer.send('held'), true);
  for (const what of ['pointerup', 'pointercancel', 'mouseup']) addEventListener(what, () => ipcRenderer.send('let-go'), true);
}
