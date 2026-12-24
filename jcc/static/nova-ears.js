/* NOVA ears, the window's side: hands the microphone to the listening worker (nova-ears-worker.js) and offers the voice
   screen the same "detector" it has always used (nova-audio.js), so nothing above it changes.

   What is better about it: speech is told from noise by a model (Silero), not by loudness; the end of a turn is judged
   by what was said (Smart Turn: "set a timer for…" is not over, "set a timer for ten minutes." is); the name is heard on
   this PC ("Hey Jarvis", openWakeWord) and nothing is sent anywhere until it is; and for those with no transcription key,
   what was said is written down on this PC too (Moonshine).

   The models are fetched once, on first use, from where their makers publish them (jcc/voicemodels.py). Until they are
   here, or if this computer cannot run them, the voice screen keeps listening the way it did before. */
(() => {
'use strict';
const A = window.NovaAudio; if (!A) return;
let worker = null, scribe = null, state = 'off', status = {}, unhear = null, sent = 0, owner = null, wakeOn = false;
const mirror = new Int16Array(16000 * 12);                  // the same last seconds the worker keeps, on the same clock
const keep = piece => { for (let i = 0; i < piece.length; i++) mirror[(sent + i) % mirror.length] = piece[i]; sent += piece.length; };
const sliceOf = (from, to = sent) => {
  from = Math.max(from, sent - mirror.length, 0); to = Math.min(to, sent);
  const out = new Int16Array(Math.max(0, to - from));
  for (let i = 0; i < out.length; i++) out[i] = mirror[(from + i) % mirror.length];
  return out;
};

async function api(body) {
  const r = await fetch('/api/speech', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-JCC-Token': typeof TOKEN === 'string' ? TOKEN : '' }, body: JSON.stringify(body) });
  return r.json();
}
// What the service says is here. Fetching starts only when listening is actually wanted.
function know(ears) { if (ears) status = ears; }
const has = pack => !!status?.[pack]?.ready;
const fetching = () => Object.entries(status || {}).filter(([, s]) => s && s.fetching && !s.fetching.error).map(([pack, s]) => [pack, s.fetching]);
let asked = { wanted: false, wake: false, local: false }, polling = 0;
async function want(packs) {
  for (const pack of packs) if (status?.[pack] && !status[pack].ready && (!status[pack].fetching || status[pack].fetching.error)) know((await api({ action: 'models', pack }).catch(() => ({}))).ears);
  // While they are coming, ask now and then; once they are here, listening moves over to them.
  if (!polling && fetching().length) polling = setInterval(async () => {
    try {
      const r = await fetch('/api/speech', { headers: { 'X-JCC-Token': typeof TOKEN === 'string' ? TOKEN : '' } });
      know((await r.json()).ears);
    } catch {}
    if (!fetching().length) { clearInterval(polling); polling = 0; window.NovaEars.sync(status, asked); }
  }, 3000);
}

/* ---------- the listening worker ---------- */
function start() {
  if (worker || state === 'broken' || !has('hear') || typeof WebAssembly !== 'object') return;
  state = 'loading';
  try { worker = new Worker('/nova-ears-worker.js'); } catch { state = 'broken'; return; }
  worker.onmessage = e => message(e.data || {});
  worker.onerror = () => fail('The listening worker stopped.');
  worker.postMessage({ type: 'load', wake: wakeOn && wakeLocked && has('wake') });
}
function fail(text) {
  state = 'broken'; try { worker?.terminate(); } catch {} worker = null;
  if (unhear) { unhear(); unhear = null; }
  if (owner) { const o = owner; owner = null; o.lost(); }
  console.warn('NOVA ears:', text);
}
function message(m) {
  if (window.NOVA_EARS_LOG) window.NOVA_EARS_LOG.push([Math.round(performance.now()), m.type, m.p ?? m.reason ?? m.score ?? '', m.ms ? Math.round(m.ms) : '']);   // (for tests: what the worker said, and when)
  if (m.type === 'ready') {
    state = 'ready';
    if (!unhear) unhear = A.hear(frame => { if (worker) { keep(frame); worker.postMessage({ type: 'sound', piece: frame }); } });
    if (wakeOn && wakeLocked && m.wake === false && has('wake')) worker.postMessage({ type: 'wake', on: true });
    window.dispatchEvent(new CustomEvent('nova-ears-ready'));
    return;
  }
  if (m.type === 'error') { if (state === 'loading') fail(m.text); else console.warn('NOVA ears:', m.text); return; }
  if (m.type === 'log' || m.type === 'turnp' || m.type === 'silent' || m.type === 'clock') return;
  owner?.event(m);
}

/* ---------- a detector, as nova-audio.js makes them ---------- */
// kind: command / confirm / dictate / barge / wake / idle. Each kind is a way of listening the worker is switched to
// whenever this detector is the one being fed.
const SETTINGS = {
  command: {}, idle: {},
  confirm: { waitMs: 900 },
  dictate: { turnSure: 2, waitMs: 1600, capMs: 2400, maxMs: 60000 },   // dictation is never "finished" mid-thought: pauses end it
  barge: {}, wake: {},
};
const MODES = { command: 'turn', confirm: 'turn', dictate: 'turn', barge: 'barge', wake: 'wake', idle: 'idle' };
const at = n => Date.now() - (sent - n) / 16;                 // a sample on the clock, as a time
function detector(o = {}) {
  const kind = o.kind || 'command', mode = MODES[kind] || 'turn';
  let talking = false, began = 0, ended = null;           // ended: the turn just handed on, in case it was not over after all
  const me = {
    event(m) {
      if (m.type === 'start' || (m.type === 'soft' && mode === 'barge')) { if (!talking) { talking = true; began = m.at; o.onStart?.(); } }
      else if (m.type === 'wake') { o.onWake?.(m.score); }
      else if (m.type === 'end') {
        const was = talking; talking = false; ended = m.began;
        const sound = m.sound instanceof Int16Array ? m.sound : new Int16Array(m.sound || []);
        const when = { faint: false, noisy: false, forced: false, near: false, start: at(m.began), end: at(m.now), named: !!m.named, reason: m.reason };
        if (was || m.named) o.onEnd?.(sound, m.voicedMs || 0, when); else o.onDrop?.();
      }
      // The first quiet moment: what was said can be written down while it is still being judged whether that was all.
      else if (m.type === 'pause') { if (talking) o.onPause?.(() => m.sound, { noisy: false, start: at(m.began), end: at(m.now) }); }
      else if (m.type === 'resume') { if (talking) o.onResume?.(); }
      else if (m.type === 'drop') { if (talking) { talking = false; o.onDrop?.(); } }
    },
    lost() { if (talking) { talking = false; o.onDrop?.(); } },
  };
  const take = fresh => {
    if (owner === me && !fresh) return;
    if (owner && owner !== me) owner.lost();
    owner = me; talking = false;
    worker.postMessage({ type: 'mode', mode, opts: { ...SETTINGS[kind], ...(o.ears || {}) }, fresh: true });
  };
  const feed = () => { if (worker && state === 'ready') take(false); };
  feed.talking = () => owner === me && talking;
  feed.reset = () => { if (owner === me && worker) take(true); talking = false; };
  feed.finish = () => { if (owner === me && worker) worker.postMessage({ type: 'finish' }); };
  feed.prime = (sound) => {                     // what was being said when this listener took over
    if (!worker || state !== 'ready') return;
    take(true); talking = true; began = sent - sound.length;
    worker.postMessage({ type: 'prime', samples: sound.length });
  };
  // The turn just handed on stopped in the middle ("find the notes from yesterday,"): it is taken up again from its
  // first word, with a little longer for the rest to come. False when that is too long ago for its sound to be kept.
  feed.again = () => {
    if (!worker || state !== 'ready' || ended === null || sent - ended > mirror.length - 16000) return false;
    const samples = sent - ended; take(true); talking = true; began = ended; ended = null;
    worker.postMessage({ type: 'prime', samples, patient: true });
    return true;
  };
  feed.sofar = () => (talking ? sliceOf(began) : new Int16Array(0));
  feed.room = () => ({ busy: false, noisy: false, truly: false, n: 100 });
  feed.near = () => false;
  feed.ears = true;
  return feed;
}

/* ---------- writing down what was said, on this PC ---------- */
let writes = 0; const waiting = new Map();
function scribeStart() {
  if (scribe || !has('write') || !has('hear')) return;
  try { scribe = new Worker('/nova-ears-worker.js'); } catch { return; }
  scribe.onmessage = e => {
    const m = e.data || {};
    if (m.type === 'written' && waiting.has(m.id)) { const [ok, no] = waiting.get(m.id); waiting.delete(m.id); m.error ? no(new Error(m.error)) : ok(m.text || ''); }
    else if (m.type === 'error') { for (const [, [, no]] of waiting) no(new Error(m.text)); waiting.clear(); }
  };
  scribe.onerror = () => { for (const [, [, no]] of waiting) no(new Error('Writing down stopped.')); waiting.clear(); try { scribe.terminate(); } catch {} scribe = null; };
  scribe.postMessage({ type: 'write-load' });
}
function write(sound, early) {   // early: begun at a pause; left unfinished if newer words come first
  scribeStart();
  if (!scribe) return Promise.reject(new Error('Writing down on this PC is not ready yet.'));
  const id = ++writes, copy = sound.slice();
  return new Promise((ok, no) => { waiting.set(id, [ok, no]); scribe.postMessage({ type: 'write', id, sound: copy, early: !!early }, [copy.buffer]); });
}

// Only one JARVIS window listens for the name at a time (the app window and the small one may both be open): the first
// to want it holds this lock, and another takes over when that one closes or stops wanting it.
let wakeLocked = false, wakeRelease = null, wakeAsking = false;
function wakeLock(on) {
  if (!navigator.locks) { wakeLocked = on; return; }
  if (on && !wakeRelease && !wakeAsking) {
    wakeAsking = true;
    navigator.locks.request('jarvis-hey-jarvis', () => new Promise(release => {
      wakeAsking = false;
      if (!wakeOn) { release(); return; }                          // stopped wanting it while waiting
      wakeLocked = true; wakeRelease = release;
      if (worker && state === 'ready') worker.postMessage({ type: 'wake', on: has('wake') });
      window.dispatchEvent(new CustomEvent('nova-ears-ready'));
    })).catch(() => { wakeAsking = false; });
  } else if (!on && wakeRelease) {
    wakeLocked = false; const r = wakeRelease; wakeRelease = null; r();
  }
}

window.NovaEars = {
  // Called with what /api/speech says. wanted: voice is in use; wake: the name is listened for; local: no key to transcribe with.
  sync(ears, { wanted, wake, local }) {
    know(ears); asked = { wanted, wake, local };
    wakeOn = !!wake; wakeLock(wakeOn);
    if (wanted) want(['hear', ...(wake ? ['wake'] : []), ...(local ? ['write'] : [])]);
    if (wanted && has('hear')) start();
    if (worker && state === 'ready') worker.postMessage({ type: 'wake', on: wakeOn && wakeLocked && has('wake') });
    if (wanted && local && has('write')) scribeStart();
  },
  ready: () => state === 'ready',
  wakes: () => state === 'ready' && wakeOn && wakeLocked && has('wake'),
  writes: () => has('write') && has('hear') && state !== 'broken',
  elsewhere: () => state === 'ready' && wakeOn && wakeAsking && has('wake'),   // another window holds the name
  fetching, detector, write,
};
})();
