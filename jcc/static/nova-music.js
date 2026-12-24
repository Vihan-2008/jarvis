/* The song visualiser (window.NovaMusic): the hologram moves with whatever this computer plays, and light bars stand around it.
   Off until it is switched on (/visualiser, or Settings > Make it yours; kept as "nv-visualiser").

   Where the sound comes from, best first:
     1. JARVIS's own window hears what the speakers play, not on a Mac (jcc/window/main.js rules), and splits it into 32 pitches.
        It is measured here, moment by moment, and never recorded, kept or sent.
     2. Anywhere else, only how loud the computer is (jcc/pcsound.py): the bars then show the last second and a half.
   It listens only while this window can be seen, and it stands still where the person asked for less motion. */
window.NovaMusic = (() => {
  const KEY = 'nv-visualiser', BARS = 32, SILENT = 0.004;
  const mean = (list, from, to) => { let sum = 0; for (let i = from; i < to; i++) sum += list[i]; return sum / Math.max(1, to - from); };

  /* Quiet music moves it as much as loud music: everything is measured against the loudest of the last few seconds. */
  function gain() {
    let top = 0;
    return (value, dt) => { top = Math.max(value, top * Math.exp(-dt / 6), 0.02); return Math.min(1, value / top); };
  }
  /* 32 bars from low to high, evenly spaced to the ear (40 Hz to 12 kHz), from an analyser's 0..255 readings. */
  function spectrum(bins, rate, out = new Float32Array(BARS)) {
    const each = rate / 2 / bins.length, edge = i => 40 * Math.pow(300, i / BARS) / each;
    for (let i = 0; i < BARS; i++) {
      const from = Math.min(bins.length - 1, Math.floor(edge(i))), to = Math.min(bins.length, Math.max(from + 1, Math.ceil(edge(i + 1))));
      let top = 0; for (let j = from; j < to; j++) top = Math.max(top, bins[j]);
      out[i] = Math.pow(top / 255, 2) * (0.75 + 0.6 * i / BARS);             // (high notes carry less, and are lifted a little)
    }
    return out;
  }
  /* From bars to what the hologram is told: they rise at once and sink slowly. */
  function mover() {
    const level = gain(), shown = new Float32Array(BARS);
    let heard = 0;
    return (raw, dt, loud = Math.max(...raw)) => {
      heard = loud > SILENT ? 0.6 : Math.max(0, heard - dt);
      if (!heard) { shown.fill(0); return null; }
      const top = Math.max(...raw), scale = top > 0 ? level(top, dt) / top : 0, sink = Math.exp(-dt * 7);
      for (let i = 0; i < BARS; i++) shown[i] = Math.max(Math.min(1, raw[i] * scale), shown[i] * sink);
      return { bars: shown, level: mean(shown, 0, BARS), bass: mean(shown, 0, 6), mid: mean(shown, 6, 20), high: mean(shown, 20, BARS) };
    };
  }
  /* With loudness only: the newest at the front, and older moments travelling back around the ring. */
  function trail(step = 0.047) {
    const line = new Float32Array(BARS); let wait = 0, slow = 0;
    return (value, dt) => {
      slow += (value - slow) * (1 - Math.exp(-dt * 1.5));
      const now = Math.max(0, value - slow * 0.55);                          // (what changes is seen, not how loud it is all along)
      for (wait += dt; wait >= step; wait -= step) { line.copyWithin(1, 0, BARS - 1); line[0] = 0; }
      line[0] = Math.max(now, line[0]);
      return line;
    };
  }

  const core = window.NovaCore, shell = window.jarvisShell, calm = window.matchMedia?.('(prefers-reduced-motion: reduce)');
  let source = null, opening = 0, retry = 0, wantsPress = false;
  const on = () => { try { return localStorage.getItem(KEY) === '1'; } catch { return false; } };
  const may = () => on() && !document.hidden && !calm?.matches && !document.body.classList.contains('quiet') && !document.body.classList.contains('orb-still');

  async function speakers() {
    if (shell?.system !== 'win32' || !navigator.mediaDevices?.getDisplayMedia) throw Error('not here');
    const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
    stream.getVideoTracks().forEach(track => { track.stop(); stream.removeTrack(track); });       // (it is only the sound that is wanted)
    const track = stream.getAudioTracks()[0]; if (!track || track.readyState !== 'live') throw Error('no sound');
    const context = new AudioContext(), ear = context.createAnalyser(), close = () => { track.stop(); context.close().catch(() => {}); };
    ear.fftSize = 2048; ear.smoothingTimeConstant = 0.55; ear.minDecibels = -78; ear.maxDecibels = -18;
    context.createMediaStreamSource(new MediaStream([track])).connect(ear);                          // (never to the speakers: it would be heard twice)
    const bins = new Uint8Array(ear.frequencyBinCount), raw = new Float32Array(BARS), move = mover();
    return { kind: 'sound', close, ended: tell => { track.onended = tell; }, read: dt => { ear.getByteFrequencyData(bins); return move(spectrum(bins, context.sampleRate, raw), dt); } };
  }
  async function loudness() {
    const stop = new AbortController(), response = await fetch('/api/sound/level', { signal: stop.signal, headers: { 'X-JCC-Token': TOKEN } });
    if (!response.ok) throw Error('no meter');
    const reader = response.body.getReader(), words = new TextDecoder(), move = mover(), back = trail();
    let value = 0, tail = '', gone = () => {};
    (async () => {
      try {
        for (;;) {
          const { done, value: piece } = await reader.read(); if (done) break;
          const lines = (tail + words.decode(piece, { stream: true })).split('\n'); tail = lines.pop();
          for (const line of lines) value = Math.max(value, Number(line) || 0);
        }
      } catch {}
      gone();
    })();
    let held = 0;
    return { kind: 'level', close: () => { gone = () => {}; stop.abort(); }, ended: tell => { gone = tell; }, read: dt => { held = value > 0 ? value : held * Math.exp(-dt * 12); value = 0; return move(back(held, dt), dt, held); } };
  }

  async function open(pressed) {
    const mine = ++opening; let next = null;
    try { next = await speakers(); } catch { wantsPress = !pressed && shell?.system === 'win32'; }       // (a window that just opened may only ask after a press)
    if (mine === opening && may() && !next && !source) try { next = await loudness(); } catch {}
    if (mine !== opening || !may()) { next?.close(); return; }
    if (!next) { if (!source) { clearTimeout(retry); retry = setTimeout(check, 60000); } return; }
    source?.close(); source = next;
    next.ended(() => { if (source === next) { next.close(); source = null; core?.music(null); clearTimeout(retry); retry = setTimeout(check, 1500); } });
    core?.music(dt => next.read(dt));
  }
  function check(pressed) {
    if (!core?.music) return;
    if (!may()) { opening++; clearTimeout(retry); wantsPress = false; if (source) { source.close(); source = null; } core.music(null); return; }
    if (!source || (pressed === true && wantsPress)) open(pressed === true);
  }
  function start() {
    document.addEventListener('visibilitychange', () => check());
    calm?.addEventListener?.('change', () => check());
    addEventListener('pointerup', () => { if (wantsPress) { wantsPress = false; check2(); } }, true);
    addEventListener('storage', event => { if (event.key === KEY) check(); });
    new MutationObserver(() => { if (on() && may() !== !!source) check(); }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
    if (on()) setTimeout(check, 1200);                                       // (after the window is there)
  }
  const check2 = () => { wantsPress = true; check(true); };
  return {
    BARS, spectrum, mover, trail, start, get on() { return on(); }, get source() { return source?.kind || ''; }, get still() { return !!calm?.matches; },
    set(value) { try { localStorage.setItem(KEY, value ? '1' : '0'); } catch {} if (value) check2(); else check(); },
  };
})();
if (typeof TOKEN === 'string' && !document.body.classList.contains('nv-mini')) window.NovaMusic.start();
