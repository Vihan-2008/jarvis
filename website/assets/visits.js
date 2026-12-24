/* Counts a visit to this page, and presses on a download button, with GoatCounter. No cookie and nothing kept in the
   browser: it sends the page's address on this site, its title, and the site that linked here (without the page or
   search words there). A browser that asks not to be tracked is not counted. Off until settings.json names a counter. */
(() => {
  'use strict';
  if (location.hostname !== 'vihan-2008.github.io' || navigator.webdriver || navigator.globalPrivacyControl || navigator.doNotTrack === '1') return;
  const here = document.currentScript.src, lost = document.querySelector('.lost');
  const page = lost ? '/404' : location.pathname.replace(/^\/jarvis/, '').replace(/index\.html$/, '') || '/';
  const from = () => { try { const u = new URL(document.referrer); return u.host === location.host ? '' : u.origin; } catch { return ''; } };
  // A link in a post can say where it was posted: ?ref=reddit
  const posted = (new URLSearchParams(location.search).get('ref') || '').replace(/[^\w.-]/g, '').slice(0, 40);
  fetch(new URL('../settings.json', here), { credentials: 'omit' }).then(r => r.json()).then(({ visits }) => {
    if (!/^[a-z0-9][a-z0-9-]{1,49}$/.test(visits || '')) return;
    const count = (path, title, event) => navigator.sendBeacon('https://' + visits + '.goatcounter.com/count?' + new URLSearchParams({
      p: path, t: title, ...(event ? { e: 'true' } : { r: posted || from() }), rnd: Math.random().toString(36).slice(2, 8) }));
    count(page, document.title);
    document.addEventListener('click', event => {
      const file = event.target.closest?.('a[href*="/releases/latest/download/"]')?.pathname.split('/').pop();
      if (file) count('download-' + file, 'Download ' + file, true);
    });
  }).catch(() => {});
})();
