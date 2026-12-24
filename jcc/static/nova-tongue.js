// The voice built into the window, where the window is JARVIS's own on Windows. A browser of Microsoft's has natural voices;
// this window has only Windows' older ones. So the same two names every page uses for speaking (speechSynthesis and
// SpeechSynthesisUtterance) are answered here by a hidden Edge that JARVIS runs (jcc/edgevoice.py), and by the window's own
// voice whenever that one cannot. Anywhere else this file does nothing.
(() => {
  const own = window.speechSynthesis, OwnLine = window.SpeechSynthesisUtterance;
  if (!window.jarvisShell || !own || !/Win/i.test(navigator.platform || '')) return;
  const KEPT = 'nv-edge-voices', headers = { 'Content-Type': 'application/json', 'X-JCC-Token': TOKEN };
  let voices = [], asked = null, line = [], now = null, held = false, count = 0, none = false, settled = Promise.resolve();
  try { voices = JSON.parse(localStorage.getItem(KEPT) || '[]'); } catch {}
  const post = body => fetch('/api/speech/window', { method: 'POST', headers, body: JSON.stringify(body) });
  const all = () => (voices.length && !none ? [...voices, ...own.getVoices()] : own.getVoices());
  /* The list is asked for when somebody looks at it, not at every start: asking starts the hidden Edge. */
  function look() {
    asked ||= post({ action: 'voices' }).then(r => r.json()).then(told => {
      none = !(told.voices || []).length;
      if (!none) { voices = told.voices; try { localStorage.setItem(KEPT, JSON.stringify(voices)); } catch {} }
      voice.onvoiceschanged?.();
    }).catch(() => {}).finally(() => { setTimeout(() => { asked = null; none = false; }, 60000); });
    return asked;
  }
  const tell = (u, what, more) => { try { u['on' + what]?.({ type: what, utterance: u, ...more }); } catch (error) { console.error(error); } };
  function plain(u) {            // the window's own voice: what Windows has
    const spoken = new OwnLine(u.text), base = String(u.lang || navigator.language || 'en').split('-')[0].toLowerCase(), list = own.getVoices();
    const chosen = list.find(v => v.name === u.voice?.name) || list.find(v => v.lang.toLowerCase() === String(u.lang).toLowerCase()) || list.find(v => v.lang.toLowerCase().startsWith(base));
    if (chosen) { spoken.voice = chosen; spoken.lang = chosen.lang; }
    spoken.rate = u.rate; spoken.volume = u.volume; spoken.pitch = u.pitch;
    return new Promise(done => {
      u.own = spoken;            // (held on to: one that nobody holds can end without a word about it)
      spoken.onstart = () => tell(u, 'start'); spoken.onboundary = () => tell(u, 'boundary');
      spoken.onend = () => done('end'); spoken.onerror = () => done('error');
      own.speak(spoken); if (held) own.pause();
    });
  }
  async function through(u) {    // Edge's: its words about it come one to a line
    let begun = false, last = '';
    try {
      await settled;             // (a cancel on its way must not reach a sentence asked for after it)
      if (u.gone) return 'end';
      const response = await post({ action: 'say', id: u.id, text: u.text, voice: u.voice?.name || '', lang: u.lang || navigator.language || 'en-US', rate: u.rate, volume: u.volume });
      if (!response.ok) return 'error';
      const reader = response.body.getReader(), text = new TextDecoder();
      for (let rest = ''; ;) {
        const { done, value } = await reader.read(); if (done) break;
        const rows = (rest + text.decode(value, { stream: true })).split('\n'); rest = rows.pop();
        for (const what of rows) {
          last = what; if (u.gone) continue;
          if (what === 'start') { begun = true; tell(u, 'start'); } else if (what === 'word') tell(u, 'boundary');
        }
      }
    } catch { last = 'error'; }
    return last === 'end' ? 'end' : begun ? 'broken' : 'error';
  }
  const local = u => u.voice && own.getVoices().some(v => v.name === u.voice.name) && !voices.some(v => v.name === u.voice.name);
  const fetchNext = u => { u.told ||= none || local(u) ? Promise.resolve('error') : through(u); return u.told; };
  async function next() {
    if (now || !line.length) return;
    const u = now = line.shift();
    const told = fetchNext(u);
    if (line[0]) fetchNext(line[0]);                     // (asked for already, so there is no gap between two sentences)
    let how = await told;
    if (how === 'error' && !u.gone) how = await plain(u);
    if (now === u) now = null;
    if (!u.gone) tell(u, how === 'end' ? 'end' : 'error', { error: how });
    next();
  }
  const voice = {
    onvoiceschanged: null,
    getVoices() { if (!voices.length && !none) look(); return all(); },
    look,
    /* The natural voices are not known yet (the first time only): a sentence is then sent without one, and gets the right one. */
    get unknown() { return !voices.length && !none; },
    get speaking() { return !!now; }, get pending() { return line.length > 0; }, get paused() { return held; },
    speak(u) { u.id = Date.now().toString(36) + '-' + (count += 1); line.push(u); if (now && line.length === 1) fetchNext(u); next(); },
    cancel() {
      const dropped = [now, ...line].filter(Boolean); line = []; now = null; held = false;
      dropped.forEach(u => { u.gone = true; });
      own.cancel(); own.resume();
      if (dropped.some(u => u.told)) settled = post({ action: 'cancel' }).catch(() => {});
      dropped.forEach(u => tell(u, 'error', { error: 'canceled' }));
    },
    pause() { if (!now) return; held = true; own.pause(); post({ action: 'pause' }).catch(() => {}); },
    resume() { if (!held) return; held = false; own.resume(); post({ action: 'resume' }).catch(() => {}); },
  };
  class Line { constructor(text = '') { Object.assign(this, { text: String(text), voice: null, lang: '', rate: 1, pitch: 1, volume: 1, onstart: null, onboundary: null, onend: null, onerror: null }); } }
  Object.defineProperty(window, 'speechSynthesis', { value: voice, configurable: true });
  Object.defineProperty(window, 'SpeechSynthesisUtterance', { value: Line, configurable: true, writable: true });
})();
