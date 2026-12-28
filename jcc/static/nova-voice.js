/* NOVA voice: talk to JARVIS and hear it answer. The same fast assistant also answers typed messages.
   Listening uses Whisper, ElevenLabs live transcription or the browser, whichever is available;
   speaking uses ElevenLabs or the browser's voices. The 3D core moves with the real sound. */
(() => {
'use strict';
const N = window.Nova, A = window.NovaAudio; if (!N || !A) return;
const E = window.NovaEars;     // the on-device ears (nova-ears.js): used wherever they are ready
const { icon, el, notify, dialog, store } = N, body = document.body;
// (JARVIS's own app window has the browser's recogniser by name only: no service stands behind it there.)
const Recognition = window.jarvisShell ? undefined : window.SpeechRecognition || window.webkitSpeechRecognition;
const DIRECT = document.querySelector('meta[name="jcc-direct"]')?.content !== '0';   // opened by you, not by a link on some website
// The small "listening" window: shown in a corner while another program is in use (jcc/mini.py). Same page, small layout.
const MINI = DIRECT && new URLSearchParams(location.search).has('mini'), KIND = MINI ? 'mini' : 'main';
// (A second JARVIS on this PC, on another port, names its small window after the port: see jcc/mini.py.)
if (MINI) { document.title = 'JARVIS \u00b7 Listening' + (location.port && location.port !== '8765' ? ' \u00b7 ' + location.port : ''); body.classList.add('nv-mini'); }
// One JARVIS window. Opening JARVIS again brings the open window to the front (jcc/desktop.py); should a second one open
// all the same, the newer one stays (it is the one in front) and the older one closes itself.
if (DIRECT && !MINI && 'BroadcastChannel' in window) {
  try {
    const one = new BroadcastChannel('jarvis-one-window'), me = Date.now() + Math.random();
    one.onmessage = e => { if (typeof e.data?.opened === 'number' && e.data.opened > me) { one.close(); window.close(); } };
    one.postMessage({ opened: me });
  } catch {}
}
const LEFT_OVER = DIRECT && !MINI && !window.jarvisShell && !!window.matchMedia?.('(display-mode: standalone)').matches;
const SHIELD = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l8 3v6c0 4.6-3.2 8-8 9-4.8-1-8-4.4-8-9V6z"/><path d="M9 12l2.2 2.2L15 10"/></svg>';
let options = { model: 'haiku', speak: true, hands_free: true, ask: 'sending', pc_control: true, marks: true, pace: 'balanced', persona: '', light: 'auto', assistant: { id: 'jarvis', name: 'JARVIS', voice_id: '' } };
let speech = { listen: Recognition ? 'browser' : '', speak: 'browser', configured: false, whisper: '', keys: {}, pcm_rate: 24000, socket: '', languages: {}, models: {},
  settings: { wake: false, barge_in: true, sounds: true, language: 'en', listen: 'auto', speak: 'auto', words: '', speed: 1, voice_id: '', tts_model: '', stt_model: '' } };
let since = -1, voiceMode = false, phase = 'idle', muted = false, expecting = false, confirmOpen = null, wantListen = false, dictating = false;
let capture = null, engineDown = {}, restTimer = 0, restBy = 0, level = 0, kick = 0, raf = 0, wasSpeaking = false, lastSpoken = '';
const turns = new Map(); let focus = null;   // focus: the turn whose reply is captioned and spoken

const chime = name => { if (speech.settings.sounds) try { A.chime(name); } catch {} };
const words = text => (text.toLowerCase().match(/[a-z0-9']+/g) || []);
async function post(path, bytes) {
  const response = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream', 'X-JCC-Token': TOKEN }, body: bytes });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) { const problem = new Error(data.error || 'That did not work. Try again.'); problem.busy = !!data.busy; throw problem; }
  return data;
}
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
// Windows has the microphone muted: said once a minute at most, with what to do about it.
let mutedSaidAt = 0;
window.addEventListener('nova-mic-muted', e => {
  speech.mic_muted = !!e.detail;
  if (e.detail && Date.now() - mutedSaidAt > 60000) {
    mutedSaidAt = Date.now();
    notify('Windows has the microphone muted, so JARVIS hears nothing. Unmute it with your microphone key, or press Unmute in Settings, Voice.');
  }
});
// What JARVIS may do, and the rest of its settings, are known once its service has answered for the first time. Until
// then a section that shows them says so: it never shows a guess as if it were the owner's choice.
let optionsKnown = false, knowOptions = null;
const optionsRead = new Promise(resolve => { knowOptions = () => { optionsKnown = true; resolve(); }; });
const NEEDS_OPTIONS = new Set(['assistant', 'models', 'voice', 'email', 'people']);
let speechRead = null;     // the first reading, at the start
let speechSaves = 0;      // counts what is saved by hand: an answer asked for before a save does not undo it on screen
async function loadSpeech() {
  const at = speechSaves;
  try { const got = await api('/api/speech'); speech = { ...speech, ...got, ...(at !== speechSaves ? { settings: speech.settings } : {}) }; } catch {}
  earsSync(); ownSync(); voiceReady(30000);
  await A.use(speech.settings.mic || '', speech.settings.speaker || '').catch(() => {});   // the microphone and speakers chosen in the settings
  return speech;
}
// Writing down on this PC (Moonshine, nova-ears.js) is Whisper's way of listening for those with no key: the same turns,
// the same screen. Chosen over the browser's own recognition unless the owner picked that in the settings.
const localWrites = () => !!E?.writes();
function engine() {   // how JARVIS listens right now, after stepping down from anything that failed
  let listen = speech.listen || 'browser';
  if (listen === 'browser' && localWrites() && (speech.settings.listen || 'auto') === 'auto') listen = 'whisper';
  const order = { whisper: ['whisper', 'browser'], eleven: ['eleven', 'whisper', 'browser'], browser: ['browser'] }[listen] || ['browser'];
  return order.find(name => !(engineDown[name] > Date.now()) && (name === 'browser' ? !!Recognition : name === 'whisper' ? !!speech.whisper || localWrites() : speech.configured)) || '';
}

/* ---------- the voice screen ---------- */
const captions = el('div', { id: 'nv-captions', 'aria-live': 'polite' },
  '<p class="state"><i></i><i class="nv-orbs" aria-hidden="true"><i></i><i></i><i></i></i><span></span></p><p class="you"></p><p class="me"></p><p class="nv-hint"></p><div class="nv-voice-keys"></div>');
document.querySelector('.composer-wrap').before(captions);
const capState = captions.querySelector('.state span'), capYou = captions.querySelector('.you'), capMe = captions.querySelector('.me'), capHint = captions.querySelector('.nv-hint');
const keys = captions.querySelector('.nv-voice-keys');
const key = (name, label, tip, shortcut) => el('button', { class: 'plain', type: 'button', data: shortcut ? { tip, key: shortcut } : { tip } }, icon(name) + '<span>' + label + '</span>');
const talkB = key('mic', 'Talk', 'Start speaking to JARVIS', 'Space'), muteB = key('mic', 'Mute', 'Stop JARVIS hearing you for a moment'), holdB = key('stop', 'Stop', 'Stop JARVIS talking or working', 'Esc');
const typeB = key('keys', 'Type', 'Type a message instead of speaking'), leaveB = key('x', 'End', 'Leave voice chat and go back to typing');
keys.append(talkB, muteB, holdB, typeB, leaveB);
// The button always says what a press does now, wherever the microphone was muted or unmuted from.
function setMuted(on) {
  muted = on; muteB.classList.toggle('on', on); muteB.querySelector('span').textContent = on ? 'Unmute' : 'Mute';
  muteB.dataset.tip = on ? 'Let JARVIS hear you again' : 'Stop JARVIS hearing you for a moment';
}
/* What JARVIS says out loud is not shown before it is heard: until its first sound the words wait and the window still says
   "Thinking…". If the voice cannot come soon, the words are shown without it. */
let waits = 0, waitsOver = 0, heardAt = 0;      // heardAt: this answer has begun to be heard
function wordsWait() {
  if (heardAt || waits || !voiceMode || !options.speak) return;
  waits = Date.now(); waitsOver = setTimeout(() => wordsShow(true), 3500); captions.classList.add('waits');
}
function wordsShow(settled) {
  if (settled) heardAt ||= Date.now();
  if (!waits) return;
  waits = 0; clearTimeout(waitsOver); captions.classList.remove('waits');
  if (phase === 'speaking') setPhase('speaking');
}
// The connection to ElevenLabs is made ready as JARVIS opens, looked after while Talk is in use (some home networks let it die
// without a word), and tried again as you begin to speak. Nothing you say or hear is sent for that.
let readyAt = 0, usedAt = 0;
function voiceReady(every = 0) {
  if (speech.speak !== 'eleven' || Date.now() - readyAt < every) return;
  readyAt = Date.now(); api('/api/speech', { action: 'warm' }).catch(() => {});
}
setInterval(() => { if (voiceMode && Math.max(usedAt, lastTurnAt) > Date.now() - 5 * 60000) voiceReady(10000); }, 5000);
const hint = text => { capHint.textContent = text || ''; };
const TRY = ['Try: “Open Notepad”', 'Try: “Set a timer for ten minutes”', 'Try: “What is on my screen?”', 'Try: “Search YouTube for lo-fi music”', 'Try: “Remind me to stretch in an hour”', 'Try: “Make a website for my bakery”'];
function setPhase(next, label) {
  phase = next;
  if (next === 'speaking' && waits) next = 'thinking'; else if (next !== 'speaking' && next !== 'thinking') wordsShow();
  body.classList.toggle('nv-listening', next === 'listening'); body.classList.toggle('nv-thinking', next === 'thinking'); body.classList.remove('nv-nomic');
  captions.dataset.phase = next;
  // (A question somewhere is what it is waiting for: "Thinking…" would have you wait for something that waits for you.)
  const turn = focus && turns.get(focus), asks = next === 'thinking' && !MINI && !label && confirmOpen?.chat && (!turn || turn.chat === confirmOpen.chat) ? 'Waiting for your answer' + (confirmOpen.chat === current ? '' : ' in another chat') : '';
  capState.textContent = label || asks || { idle: muted ? 'Microphone muted' : MINI ? 'Ready' : 'Tap the microphone, or press Space, and speak', listening: 'Listening…', thinking: 'Thinking…', speaking: 'Speaking…' }[next];
  // The hologram reads its state from the window's marks (nova.js coreMood), so nothing is set on it here.
  tellPresence();
  animate(); wordsFade();
}
// What JARVIS said last stays long enough to read once it has stopped speaking, and then fades. A question stays: it waits for you.
let fading = 0, fadingFor = '';
function wordsFade() {
  const said = capMe.textContent, over = said && !focus && !/\?\s*$/.test(said) && ['listening', 'idle'].includes(phase);
  if (over && said === fadingFor) return;                    // (listening starts afresh every few seconds: that is no reason to wait longer)
  clearTimeout(fading); fadingFor = over ? said : ''; captions.classList.remove('said'); if (!over) return;
  fading = setTimeout(() => {
    captions.classList.add('said');
    fading = setTimeout(() => { if (capMe.textContent === said) capMe.textContent = ''; captions.classList.remove('said'); fadingFor = ''; }, 700);
  }, Math.min(20000, Math.max(8000, said.split(/\s+/).length * 400)));
}

// The microphone is not allowed, not there, or in use. You stay in Talk, where it says what to do; Space tries again.
const MIC_TROUBLE = /microphone/i;
function micRefused(why = 'permission') {
  setPhase('idle', (/permission|not allowed/i.test(why) ? 'JARVIS cannot use the microphone. Allow it in ' + (/Mac/.test(navigator.platform) ? 'System Settings' : 'Windows')
    : /No microphone/i.test(why) ? 'No microphone was found. Plug one in' : 'The microphone did not open. Close any app that is using it') + ', then press Space. You can still type.');
  hint(''); body.classList.add('nv-nomic');
}

/* The service is told whether a spoken conversation is going on, so the wake word never cuts into one or answers JARVIS's own voice. */
let toldPhase = '', toldAt = 0;
const WINDOW = Math.random().toString(36).slice(2, 12);   // this window's name for the app, so it knows at once when the window has gone
function tellPresence() {
  // (session: this window is in a spoken conversation, whatever it is doing: idle or asleep, it is still this window's)
  const now = voiceMode ? phase : 'idle', told = now + (voiceMode ? '+' : '');
  if (told === toldPhase && Date.now() - toldAt < 2500) return;
  toldPhase = told; toldAt = Date.now(); api('/api/voice', { action: 'presence', phase: now, w: WINDOW, kind: KIND, session: voiceMode }).catch(() => {});
}
addEventListener('pagehide', () => {   // closing: say so, or "Hey JARVIS" would be taken for part of a conversation that is over
  try { fetch('/api/voice', { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json', 'X-JCC-Token': TOKEN }, body: JSON.stringify({ action: 'presence', phase: 'idle', w: WINDOW, kind: KIND, gone: true }) }); } catch {}
});
setInterval(() => { if (voiceMode) tellPresence(); }, 3000);
// Waiting to hear its name in this window (when the background helper is not running). The app is told, so it keeps track
// of what the PC itself is playing: a film that says "JARVIS" is then not taken for you.
function tellWaiting() {
  if (!voiceMode && wakeWanted() && engine() === 'whisper' && A.micOn) api('/api/voice', { action: 'presence', phase: 'idle', w: WINDOW, kind: KIND, wake: true }).catch(() => {});
}
setInterval(tellWaiting, 20000);
// Listening for its name itself (nova-ears.js), with the microphone: the background helper, which listens with Windows'
// recogniser until then, is told so and stands down. A window that cannot have the microphone never says it.
function tellEars() { if (E?.wakes() && A.micOn) api('/api/voice', { action: 'ears' }).catch(() => {}); }
setInterval(tellEars, 15000);
addEventListener('nova-ears-ready', () => setTimeout(tellEars, 1500));

/* ---------- speaking ---------- */
// Code is not read out. Something whole comes up as a panel in Talk (nova-pullup.js), where it needs no announcing.
const putThere = (_, lang, code) => N.pullup?.talking() && window.NovaRich.whole(lang.toLowerCase(), code.replace(/\n$/, '')) ? ' ' : ' I have put the code in the chat. ';
function speakable(text) {
  // (A list of sources under an answer is for reading, not for saying. Nor is the name written above something it made.)
  return text.replace(/^[ \t]*(?:\*\*)?File(?:\*\*)?:[^\n]*$/gim, '').replace(/\n\s*(?:\*\*|#{1,4}\s*)?Sources:?(?:\*\*)?\s*\n[\s\S]*$/i, '').replace(/```([^\s`]*)[^\n]*\n?([\s\S]*?)(```|$)/g, putThere).replace(/!\[[^\]]*\]\([^)]*\)/g, ' ').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/\[\[([^\]|]+)(\|([^\]]+))?\]\]/g, (_, a, b, c) => c || a).replace(/https?:\/\/\S+/g, ' a link ').replace(/[*_#>`|]+/g, ' ').replace(/\s+/g, ' ').trim();
}
function pickVoice() {
  const voices = speechSynthesis.getVoices(), wanted = store.get('nv-voice-name', '');
  if (speechSynthesis.unknown) return wanted ? { name: wanted, lang: navigator.language || 'en-US' } : null;      // (nova-tongue.js)
  const lang = (navigator.language || 'en-US').toLowerCase(), base = lang.split('-')[0];
  return voices.find(v => v.name === wanted) || voices.find(v => /natural/i.test(v.name) && v.lang.toLowerCase() === lang) ||
    voices.find(v => /natural/i.test(v.name) && v.lang.toLowerCase().startsWith(base)) || voices.find(v => v.lang.toLowerCase() === lang) ||
    voices.find(v => v.lang.toLowerCase().startsWith(base)) || voices[0] || null;
}
/* JARVIS's own voice, made on this computer (jcc/ownvoice.py): what a new user hears. It speaks English, so it is the usual
   voice only for those who use JARVIS in English, and never in place of one that somebody picked themselves. */
// (Chosen before Settings had the list of voices. Since then, Automatic is a choice of its own: 'nv-voice-auto'.)
const pickedVoice = () => !store.get('nv-voice-auto', '') && !!(store.get('nv-voice-name', '') || store.get('nv-voice-rate', ''));
const ownWanted = () => speech.settings.speak === 'jarvis' || ((speech.settings.speak || 'auto') === 'auto' && speech.settings.language === 'en' && /^en\b/i.test(navigator.language || 'en') && !pickedVoice());
const ownReady = () => !!speech.own?.ready && ownWanted();
const LATIN = /^(?:[^\p{L}]|[\p{Script=Latin}\p{Script=Greek}])*$/u;      // (Greek letters turn up in sums)
// Fetched once, in the background: after the first minutes with JARVIS are over, and only when it would be used. If that
// fails (no internet), it is tried again later without a word; Settings, Voice says how it stands.
let ownTimer = 0, ownTriedAt = 0, ownComing = false;
function ownSync() {
  clearTimeout(ownTimer); ownTimer = 0;
  const own = speech.own;
  if (own?.ready && ownComing) { ownComing = false; api('/api/speech', { action: 'warm', own: true }).catch(() => {}); }   // (its very first start is the slow one: done before anybody waits for it)
  if (MINI || !own?.available || own.ready || !ownWanted() || (speech.speak === 'eleven')) return;
  const look = seconds => { ownTimer = setTimeout(async () => { try { speech.own = (await api('/api/speech')).own; } catch {} ownSync(); window.dispatchEvent(new Event('nova-own-voice')); }, seconds * 1000); };
  if (own.fetching && !own.fetching.error) { ownComing = true; return look(5); }
  const settling = store.get('nv-start-open', '') || (!store.get('nv-started', '') && !store.get('nv-welcomed', ''));
  if (settling && speech.settings.speak !== 'jarvis') return look(60);
  if (ownTriedAt && Date.now() - ownTriedAt < 30 * 60000) return look(60);
  ownTimer = setTimeout(() => ownFetch(), ownTriedAt || speech.settings.speak === 'jarvis' ? 0 : 20000);
}
// It is closed after a few minutes without a word, and takes a few seconds to start again on a busy computer: so it is
// started as you open Talk and as you begin to speak, not when the answer is already waiting to be said.
const ownWarm = () => { if (ownReady()) api('/api/speech', { action: 'warm', own: true }).catch(() => {}); };
async function ownFetch() {
  ownTriedAt = Date.now();
  try { speech.own = (await api('/api/speech', { action: 'models', pack: 'speak' })).own; } catch {}
  ownSync();
}
const speaker = (() => {
  let jobs = [], browserCount = 0, previous = '', warned = false, localDown = false, ownDownUntil = 0;
  function browserSay(text) {
    if (!window.speechSynthesis) return;
    const utterance = new SpeechSynthesisUtterance(text), voice = pickVoice();
    if (voice) { utterance.voice = voice; utterance.lang = voice.lang; }
    utterance.rate = Number(store.get('nv-voice-rate', '1.05')) || 1.05;
    // If Windows never reports that it finished (no voice installed, sound device gone), carry on anyway after a sensible wait.
    let over = false;
    const done = () => { if (over) return; over = true; clearTimeout(guard); browserCount = Math.max(0, browserCount - 1); play(); setTimeout(settle, 0); };
    const guard = setTimeout(done, Math.max(5000, text.length * 110 + 4000));
    utterance.onstart = () => { kick = 1; wordsShow(true); animate(); }; utterance.onboundary = () => { kick = 1; };
    utterance.onend = utterance.onerror = done;
    browserCount++; speechSynthesis.speak(utterance);
  }
  async function fetchSound(job) {
    try {
      const response = await fetch('/api/speech/tts', { method: 'POST', signal: job.cancel.signal, headers: { 'Content-Type': 'application/json', 'X-JCC-Token': TOKEN },
        body: JSON.stringify(job.own ? { text: job.text, own: true } : job.local ? { text: job.text, local: true } : { text: job.text, previous: job.previous, voice: options.assistant?.voice_id || '' }) });
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || 'The voice service did not answer.');
      job.kind = (response.headers.get('Content-Type') || '').includes('mpeg') ? 'mp3' : 'pcm';
      const reader = response.body.getReader();
      for (;;) { const { done, value } = await reader.read(); if (done) break; job.pieces.push(value); play(); }
    } catch (error) { if (error.name !== 'AbortError') job.failed = error.message || 'failed'; }
    job.done = true; play(); startMore();
  }
  let last = 0;
  function begins(job) {   // its first sound: the words may show, and how long it took is written down (never the words)
    if (job.begun) return; job.begun = job.heard = true;
    const got = Date.now(), first = got - last > 60000; last = got;
    A.whenHeard(() => {
      wordsShow(true);
      if (job.alone) api('/api/speech', { action: 'heard', voice: job.own ? 'own' : job.local ? 'local' : 'eleven', first, got: (got - job.at) / 1000, sound: (Date.now() - job.at) / 1000 }).catch(() => {});
    });
  }
  function startMore() { for (const job of jobs) { if (jobs.filter(j => j.started && !j.done).length >= 2) break; if (!job.started) { job.started = true; fetchSound(job); } } }
  function play() {   // strictly in sentence order, even though two sentences are fetched at once
    while (jobs.length) {
      const job = jobs[0];
      if (browserCount) return;                                      // (the window's voice is still saying the one before)
      if ((job.window || job.failed) && !job.heard) {
        if (A.speaking()) return;                                    // (so is JARVIS's own: this one waits for it to finish)
        jobs.shift();
        if (job.window) { browserSay(job.text); continue; }
        if (job.own) ownDownUntil = Date.now() + 60000;              // (the voice used before takes over, without a word about it)
        else if (job.local) { if (!localDown) { localDown = true; notify('The built-in voice could not be sent to the chosen speakers. It is playing on the Windows default for now.'); } }
        else if (!warned) { warned = true; notify(job.failed + ' Using the built-in voice for now.'); }
        // Chosen speakers stay chosen: the built-in voice is then made on this PC and played there too.
        if (!job.local && A.speakerChosen && !localDown) { jobs.unshift({ text: job.text, local: true, pieces: [], cancel: new AbortController() }); startMore(); continue; }
        browserSay(job.text); continue;
      }
      if (job.kind === 'pcm') while (job.pieces.length) { A.pcm(job.pieces.shift(), speech.pcm_rate); begins(job); }
      else if (job.kind === 'mp3' && job.done && !job.decoding) {
        const size = job.pieces.reduce((n, p) => n + p.length, 0), all = new Uint8Array(size); let at = 0;
        for (const piece of job.pieces) { all.set(piece, at); at += piece.length; }
        job.pieces = []; job.heard = true; job.decoding = A.encoded(all).then(() => begins(job), () => {}).then(() => { job.decoded = true; play(); });
      }
      if (!job.done || (job.decoding && !job.decoded)) return;
      jobs.shift();
    }
  }
  return {
    say(text) {
      const clean = speakable(text); if (!clean) return;
      lastSpoken = (lastSpoken + ' ' + clean).slice(-600); wasSpeaking = true;
      if (speech.speak === 'eleven' && !warned) { jobs.push({ text: clean, at: Date.now(), alone: !speaker.active(), previous, pieces: [], cancel: new AbortController() }); previous = clean; startMore(); }
      else if (ownReady() && Date.now() > ownDownUntil) {
        // (what it cannot read, such as Hindi, is said by the window's voice, in its place between the other sentences)
        if (LATIN.test(clean)) { jobs.push({ text: clean, at: Date.now(), alone: !speaker.active(), own: true, pieces: [], cancel: new AbortController() }); startMore(); }
        else if (A.speakerChosen && !localDown) { jobs.push({ text: clean, local: true, pieces: [], cancel: new AbortController() }); startMore(); }
        else { jobs.push({ text: clean, window: true, started: true, done: true, pieces: [], cancel: new AbortController() }); play(); }
      }
      // The voice built into the window can only play on the Windows default. For chosen speakers the sentence is made on this PC instead.
      else if (A.speakerChosen && !localDown) { jobs.push({ text: clean, local: true, pieces: [], cancel: new AbortController() }); startMore(); }
      else browserSay(clean);
      if (phase !== 'speaking' && voiceMode) setPhase('speaking');
      animate();
    },
    hush() { jobs.forEach(job => job.cancel.abort()); jobs = []; previous = ''; browserCount = 0; A.hush(); try { speechSynthesis.cancel(); } catch {} },
    // Silent at once, mid-word, keeping the place; or carrying on from there (a cough is not an interruption).
    hold(on) { A.hold(on); if (browserCount) { try { if (on) speechSynthesis.pause(); else speechSynthesis.resume(); } catch {} } },
    active: () => jobs.length > 0 || A.speaking() || browserCount > 0,
    natural: () => A.speaking() || jobs.length > 0,
    retry() { warned = false; localDown = false; ownDownUntil = 0; },
    next: play,
  };
})();
// (The small window may be showing a conversation that the app window is holding: then that window speaks, not this one.)
const shouldSpeak = turn => options.speak && (voiceMode || turn?.spoken) && !(MINI && !voiceMode);
// JARVIS says a few words the moment it starts on something ("Opening Gmail."). What the AI says afterwards is spoken only
// when it adds to that: not "Opened Gmail." again, and not a bare "Done."
const BARE = /^(?:done|okay|ok|all set|all done|there you go|here you go|got it|sure|on it|it'?s (?:playing|open|opened|done|up|on|running)(?: now)?|(?:now )?playing(?: now)?|opened|open now)[.!]?$/i;
function addsNothing(turn, sentence) {
  if (!turn.lead) return false;
  const said = words(sentence); if (!said.length || BARE.test(sentence.trim())) return true;
  const lead = new Set(words(turn.lead));
  return said.filter(word => lead.has(word)).length / said.length >= 0.5;
}
function speakProgress(turn, final) {   // final: nothing more follows what is written so far
  if (!shouldSpeak(turn)) return;
  if (judging && turn.id === focus && turn.text.slice(turn.said).trim()) { endJudging(false); speaker.hush(); hint(''); }
  const rest = turn.text.slice(turn.said);
  if (final) { if (rest.trim() && !addsNothing(turn, rest)) speaker.say(rest); turn.said = turn.text.length; return; }
  if ((rest.match(/```/g) || []).length % 2) return;
  // Speak whole sentences as soon as they are complete, so the voice starts before the reply ends.
  const match = rest.match(/^[\s\S]*?[.!?…](?=\s)|^[\s\S]*\n/) || (rest.length > 140 ? rest.match(/^[\s\S]{60,}?[,;:](?=\s)/) : null);
  if (match && match[0].trim().length > 2) { if (!addsNothing(turn, match[0])) speaker.say(match[0]); turn.said += match[0].length; }
}
function settle() { if (wasSpeaking && !speaker.active()) { wasSpeaking = false; afterSpeech(); } }
A.onQuiet(() => { speaker.next(); settle(); setTimeout(settle, 80); });
let quietSince = 0;
function afterSpeech() {
  quietSince = Date.now();
  if (interrupting) return;
  if (capture?.mode === 'barge') { speaker.hold(false); return; }   // you are mid-sentence: let it finish and be handled
  if (leaving) return void leave();
  // Something was said while it talked that did not plainly stop it (see heard): now that it has finished, that is
  // weighed with the conversation in mind, as if it had been said just now.
  if (heldOver.length && voiceMode && !confirmOpen && !(focus && turns.has(focus))) {
    const held = heldOver; dropHeld();
    // An answer to its question only if it was said as the question ended; earlier, it was said before the question was.
    const last = held[held.length - 1], answer = askedSomething && quietSince - last.at <= 3000;
    const said = held.filter(h => !h.filler || answer);
    hint(''); capYou.textContent = '';
    if (said.length && Date.now() - said[0].at < 60000) { setPhase('thinking'); return void heard(said.map(h => h.text).join('\n'), 'command', last.noisy, last.near, last.faint, answer ? 'answer' : 'over'); }
  }
  if (!voiceMode || confirmOpen && !wantListen) { if (!turns.size && phase === 'speaking') setPhase('idle'); return; }
  if (confirmOpen) { wantListen = false; listen('confirm'); return; }   // the task is waiting for this answer, so this comes before "still working"
  if (focus && turns.has(focus)) { setPhase('thinking'); return; }
  if (options.hands_free || wantListen) { wantListen = false; listen('command'); } else setPhase('idle');
}

/* ---------- the core moves with the real sound ---------- */
function animate() {
  if (raf) return;
  const step = now => {
    raf = 0;
    const talking = speaker.active() && !waits;
    let target = 0;
    if (talking) {
      if (speaker.natural()) target = Math.min(1, 0.16 + A.loudness() * 3.4);
      else { kick *= 0.9; target = 0.3 + 0.32 * Math.abs(Math.sin(now / 83)) * (0.6 + 0.4 * Math.sin(now / 37)) + kick * 0.4; }
    } else if (phase === 'listening' || dictating) target = Math.min(1, A.micLevel * 8) * 0.8;
    level += (target - level) * (target > level ? 0.5 : 0.16);
    window.NovaCore?.voice?.(level);
    body.classList.toggle('nv-speaking', talking);
    settle();
    if (talking || phase === 'listening' || dictating || level > 0.01) raf = requestAnimationFrame(step); else window.NovaCore?.voice?.(0);
  };
  raf = requestAnimationFrame(step);
}

/* ---------- listening ---------- */
const YES = /\b(yes|yeah|yep|yup|ya|sure|ok|okay|alright|all right|fine|do it|go ahead|go on|go for it|please do|proceed|continue|carry on|approve|approved|allow|allowed|send it|confirm|confirmed|affirmative|correct|absolutely|definitely|of course|haan|han|ji|theek hai|kar do)\b/i;
const NO = /\b(no|nope|nah|not|stop|cancel|wait|never mind|deny|denied|reject|refuse|negative|nahi|nahin|mat)\b|n'?t\b/i;   // any doubt counts as no
const wakeWord = () => new RegExp('^\\W*(?:(?:hey|hi|ok|okay|hello|yo)[\\s,]+)?(?:jarvis|jarvice|jervis|javis|jarvas|' +
  String(options.assistant?.name || 'jarvis').toLowerCase().replace(/[^a-z0-9 ]/g, '') + ')\\b[\\s,.!?]*(.*)$', 'i');
function echoOfMe(text) {   // did the microphone just pick up JARVIS's own voice?
  const said = words(text), mine = new Set(words(lastSpoken));
  return said.length >= 3 && said.filter(word => mine.has(word)).length / said.length > 0.72;
}
const heardName = () => { const name = options.assistant?.name || ''; return /^jarvis$/i.test(name) ? '' : name; };
// The names JARVIS itself just said ("Rohan Mitter", "Quarterly Plan"): what you say next is most likely about them, so the
// speech service is told to expect them (untold, it mangles a name said back to it). Kept for the last few replies only.
let recentNames = [];
const COMMON = new Set(('I A An The This That These Those It Its He She They We You Your My Our Their There Here What When Where Which Who Why How ' +
  'Yes No Not Ok Okay Sure Sorry Done Do Does Did Is Are Was Were Be Been Can Could Would Should Will Shall May Might Must Want Let Please Thanks ' +
  'Hello Hi Hey And But Or So If Then Also Now Just Still All Any Some Each Every One Two Three First Next Last From To Subject Re Fwd Fw Sent ' +
  'Today Tomorrow Yesterday Monday Tuesday Wednesday Thursday Friday Saturday Sunday Inbox Outlook Email Mail Message JARVIS Jarvis').split(' '));
function noteNames(text) {
  const found = [];
  for (const m of String(text || '').matchAll(/\b[A-Z][\p{L}'\-]{1,}(?:\s+[A-Z][\p{L}'\-]{1,}){0,2}\b/gu)) {
    const name = m[0].split(/\s+/).filter(w => !COMMON.has(w)).join(' ');
    if (name.length >= 3 && name.length <= 40 && !found.includes(name)) found.push(name);
  }
  recentNames = [...found.reverse(), ...recentNames.filter(n => !found.includes(n))].slice(0, 12);
}
const sayHint = () => [heardName(), ...recentNames].filter(Boolean).join(', ').slice(0, 190);
// Its name alone is not a request (it is also what Whisper tends to write for a noise in the room). In "Hey JARVIS, what
// time is it?" only the question matters; "Jarvis is a film character, right?" is left as it is.
function withoutName(text) {
  let rest = text, called, stripped = false;
  for (let i = 0; i < 3 && (called = rest.match(wakeWord())); i++) {
    const prefix = rest.slice(0, rest.length - called[1].length), after = called[1].trim();
    if (after.length < 2) return '';
    if (!/^\W*(?:hey|hi|ok|okay|hello|yo)\b/i.test(prefix) && !/[,.!?]\s*$/.test(prefix) && !wakeWord().test(after)) break;
    rest = after; stripped = true;
  }
  return stripped ? rest : text;
}
// Dictation, and waiting to hear its name: your words only, no name suggested. (A name Whisper has been told is also
// what it writes down for a noise, and a noise must never wake JARVIS or end up in what you dictate.)
// Nor for what is said over other sound: asked to expect "JARVIS", Whisper wrote it in front of a film's line (measured),
// and what begins with its name counts as said to JARVIS.
const sttPath = (mode, noisy) => '/api/speech/stt?' + (mode === 'dictate' || mode === 'wake' || noisy ? 'plain=1' : 'hint=' + encodeURIComponent(sayHint()));
async function hear(sound, mode, noisy) {   // one retry if the speech service asks us to slow down
  if (!speech.whisper && localWrites()) return E.write(sound);          // no key: written down on this PC
  for (let attempt = 0; ; attempt++) {
    try { return (await post(sttPath(mode, noisy), sound.buffer)).text || ''; }
    catch (error) {
      if (localWrites() && (!error.busy || attempt)) return E.write(sound);   // the service is down or busy: this PC writes it down instead
      if (!error.busy || attempt) throw error; await pause(1500);
    }
  }
}
/* Was that the PC's own sound? A video, a film or music playing on this PC reaches the microphone like a voice does.
   The app knows how loud the PC's own sound was at each moment and compares (jcc/pcsound.py). The answer:
   pc: it was the PC, ignore it.  playing + heard: something is playing and the microphone can hear it, so only what is
   said to JARVIS by name counts until it stops. */
let ownVoiceAt = 0, toldPlaying = 0;
async function judge(mode, when) {
  if (!when || (mode === 'barge' && !overWork)) return null;      // (said over JARVIS's own voice: that is told apart by its words)
  const before = when.start - 3200 < ownVoiceAt ? [] : A.levels(when.start - 3000, when.start - 20);   // not while JARVIS's own (cancelled-out) voice was playing
  try { return await api('/api/voice', { action: 'echo', start: when.start, levels: A.levels(when.start, when.end), before }); }
  catch { return null; }
}
// While something is playing on the PC's speakers, only what is said to JARVIS by name counts.
function addressed(text, mode, room) {
  const said = (text || '').trim(), called = said.match(wakeWord());
  if (called) return mode === 'confirm' ? called[1].trim() : said;
  if ((said || room) && Date.now() - toldPlaying > 20000) {
    toldPlaying = Date.now();
    hint((room ? 'There is other sound in the room. ' : 'Something is playing on this PC. ') + 'Start with “' + (options.assistant?.name || 'JARVIS') + '” so I know you mean me.');
  }
  return '';
}
// The helper that listens for JARVIS's name all the time (it hears it over a film and across a room) is running. Then
// the window need not send the room's sound anywhere to find out whether its name was in it.
const helperHears = () => !!(speech.shortcuts && speech.shortcuts.wake && speech.shortcuts.wake_engine === 'neural');
// Other people are talking (JARVIS was not meant, twice within two minutes): for a while only what is said to it by name
// counts, so their conversation is neither sent anywhere nor answered.
let passedOver = [], nameOnlyUntil = 0;
function notForMe() {
  A.overheard();   // (and that is what the room sounds like: the next thing has to stand out from it)
  const now = Date.now(); passedOver = [...passedOver.filter(t => now - t < 120000), now];
  if (passedOver.length >= 2) { passedOver = []; nameOnlyUntil = now + 60000; }
}
// The ears: on this PC (nova-ears.js) once its models are here and running, otherwise the loudness detector (nova-audio.js).
// Each listener below is made once, so it picks whichever is ready each time it is fed.
function dual(o) {
  const old = A.detector(o); let ears = null;
  const pick = () => (E && E.ready() ? (ears || (ears = E.detector(o))) : old);
  const feed = (frame, loud, real) => pick()(frame, loud, real);
  for (const name of ['talking', 'reset', 'finish', 'prime', 'sofar', 'room', 'near']) feed[name] = (...args) => pick()[name](...args);
  feed.ears = () => !!pick().ears; feed.again = () => !!pick().again?.();
  return feed;
}
function earsSync() {
  E?.sync(speech.ears, { wanted: voiceMode || dictating || !!teaching || !!speech.settings.wake, wake: !!speech.settings.wake && DIRECT, local: !speech.whisper,
    whose: !!speech.settings.my_voice && !!speech.me?.learned });
}
window.addEventListener('nova-ears-ready', () => { micSync(); });
// Written down before it is known that you have finished: a few times a minute at most, to stay inside the service's limits.
let earlyTimes = [];
function mayStartEarly() { const now = Date.now(); earlyTimes = earlyTimes.filter(t => now - t < 60000); if (earlyTimes.length >= 8) return false; earlyTimes.push(now); return true; }
// Written down before it is certain that you have finished: null where that did not work (then it is written down at the end).
const sooner = (sound, mode, noisy) => (!speech.whisper && localWrites() ? E.write(sound, true) : post(sttPath(mode, noisy), sound.buffer).then(d => d.text || '')).catch(() => null);
// Written down, it stops at a comma or at "and": the rest is still to come.
const UNFINISHED = /(?:[,;:\u2013\u2014-]|\b(?:and|or|but)[.\u2026]*)["')\]]?$/i;
/* "Answer only my voice" (jcc/voiceprint.py). Whose voice it was is looked at beside the writing down, from the first
   pause on, and nothing waits for it: no answer in time, or no certain one, and what was said counts as its owner's.
   It only ever takes away. Stopping JARVIS and saying no work for everybody, and a yes is never made easier by it. */
let pressed = false, leftAt = 0;      // Talk was pressed just after someone was left alone: it was its owner after all, and the next thing said is taken
const pressAgain = () => { const again = Date.now() - leftAt < 30000; if (again) { pressed = true; leftAt = 0; } return again; };
const asksWhose = mode => mode !== 'dictate' && !!E?.whose?.on() && !(mode === 'command' && pressed) && !inSetup();
const notOwner = (who, text, mode) => !!who?.else && !!(text || '').trim() && !STOP_NOW.test(text) && !CONTROL_NOW.test(text) && !((mode === 'confirm' || mode === 'forme') && NO.test(text));
let toldApart = 0;
function notYours(text, mode, named) {   // plainly someone else: as if nothing had been said, and its owner is told how to be heard
  const called = named || wakeWord().test(text || '');
  const started = startedByYou; leftAt = Date.now();
  heard('', mode);
  startedByYou = started;       // (you had opened the conversation: the first thing you say yourself is still said to JARVIS)
  if (mode === 'wake' && voiceMode && !capture && !turns.size) setPhase('idle');
  if (called || mode === 'confirm' || Date.now() - toldApart > 60000) sayApart(mode);
}
function sayApart(mode) {
  toldApart = leftAt = Date.now();
  const text = mode === 'confirm' ? 'That didn’t sound like you. Say it again, or press Yes.' : 'That didn’t sound like you, so I left it. If it was you, ' + (voiceMode ? 'press Space' : 'press Talk') + ' and say it again.';
  if (voiceMode) hint(text); else notify(text);
}
function localCapture(mode, settings = {}) {   // Whisper: record what is said here, then have it transcribed
  let early = null, stamp = 0, tried = false, more = false, who = null;
  // The room itself (a film on another device, people talking) and no end found to it, or other people talking and
  // nobody has said JARVIS's name: not a sound of it is sent anywhere. Its name, said over it, is heard by the helper
  // that listens for the name, and what follows is taken from there (nameHeard below).
  const roomOnly = when => mode === 'command' && helperHears() && !startedByYou && (when.forced || (Date.now() < nameOnlyUntil && !(askedSomething && Date.now() - quietSince < 30000)));
  // (In setup the name is known the moment it is said, on this computer: what was said is not written down, or sent anywhere.)
  const onlyTrying = () => mode === 'wake' && inSetup() && feed.ears();
  const transcribe = (sound, noisy) => sooner(sound, mode, noisy);
  // A finished sentence ends the turn after about half a second of quiet; an unfinished one ("set a timer for…") is given longer.
  const feed = dual({ kind: mode,
    endMs: mode === 'dictate' ? 1100 : mode === 'confirm' ? 500 : 840, pauseMs: 240, maxMs: mode === 'dictate' ? 60000 : 30000, longMs: mode === 'dictate' ? 60000 : 12000,
    // Over other sound, without the untouched listener (see nova-audio.js): you are expected to speak (you pressed the
    // button, or JARVIS asked), or nothing else is listening for its name. Otherwise its name begins what you say.
    guess: () => mode === 'dictate' || mode === 'confirm' || startedByYou || !helperHears(), faintBelow: mode === 'command' ? 4 : 0, ...settings,
    onStart: () => { clearTimeout(restTimer); settings.onStart?.(); if (mode === 'command') { brainAsked = { at: Date.now(), read: refreshBrain() }; ownWarm(); usedAt = Date.now(); voiceReady(4000); } if (mode !== 'wake') { capYou.textContent = '…'; if (mode !== 'forme') hint(''); } },
    // Start transcribing during the first pause, so the answer is ready sooner. Once per sentence, to stay well inside the service's limits.
    onPause: (sofar, when) => {
      if (feed.ears() && asksWhose(mode)) who = E.whose.begin(sofar());
      if (tried || roomOnly(when) || onlyTrying()) return;
      if (feed.ears() && !mayStartEarly()) return;
      tried = true;
      const mine = ++stamp, sound = sofar();
      // First ask whether this is the PC's own sound; only a person's words are sent to be transcribed.
      const text = judge(mode, when).then(verdict => {
        if (!verdict || !verdict.pc) return transcribe(sound, when.noisy);
        if (stamp === mine && capture?.feed === feed) { feed.reset(); early = null; tried = false; capYou.textContent = ''; }
        return null;
      });
      early = { mine, text };
      if (mode === 'barge') text.then(said => {   // "stop", said over JARVIS: acted on now
        if (stamp !== mine || capture?.feed !== feed || !said || !STOP_NOW.test(said.trim())) return;
        feed.reset(); early = null; tried = false; capture = null; capYou.textContent = said.trim(); doUi('rest', '', true);
      });
      // (Not after its name alone: "Hey JARVIS…" is the start of a sentence, so wait for the rest.)
      // (The listening on this PC judges by itself whether you have finished: "set a timer for..." ends in a full stop too.)
      if (mode !== 'dictate' && !feed.ears()) text.then(said => { if (stamp === mine && early?.mine === mine && said && /[.!?…]["')\]]?$/.test(said.trim()) && (mode !== 'command' || withoutName(said.trim()))) feed.finish(); });
    },
    onResume: () => { stamp++; early = null; who = null; if (feed.ears()) tried = false; },   // (what you go on to say is written down at your next pause)
    onDrop: () => {
      tried = false; early = null; more = false; who = null;
      // (A noise, not words. Its voice may have finished meanwhile, while this was listening: then nothing else moves
      // on, so listening starts again here. Left out, a cough over JARVIS's last sentence left the session deaf.)
      if (mode === 'barge') { capture = null; noteFalseStart(); speaker.hold(false); if (overWork) { overWork = false; carryOn(true); } else if (!speaker.active()) { wasSpeaking = false; afterSpeech(); } }
      else if (mode !== 'wake' && capture) capYou.textContent = '';
    },
    onEnd: async (sound, said, when) => {
      const ready = early && early.mine === stamp ? early.text : null, carried = more, whose = who || (feed.ears() && asksWhose(mode) ? E.whose.begin(sound) : null); early = null; tried = false; more = false; who = null;
      if (onlyTrying()) return;
      if (roomOnly(when)) {
        if (capture?.feed === feed) { capYou.textContent = ''; addressed('', mode, true); }
        return;
      }
      const verdict = await judge(mode, when);
      if (verdict && verdict.pc) {   // the PC's own sound: not a word of it is used, and listening (or the work) simply carries on
        if (capture?.feed === feed) capYou.textContent = '';
        if (mode === 'barge' && overWork) { capture = null; overWork = false; carryOn(true); }
        return;
      }
      if (mode === 'barge') capture = null;
      else if (mode !== 'wake') { capture = null; if (mode !== 'dictate' && mode !== 'forme') setPhase('thinking'); }
      try {
        let text = ready ? await ready : null; if (text === null) text = await hear(sound, mode, when.noisy);
        if (notOwner(whose, text, mode)) return notYours(text, mode, when.named);
        // "Find the notes from yesterday," and a breath: the rest is waited for, so that a request with several steps
        // is taken whole and not begun after its first one.
        if (mode === 'command' && !carried && !capture && voiceMode && UNFINISHED.test((text || '').trim()) && feed.again()) {
          more = true; capture = { mode, feed }; setPhase('listening'); capYou.textContent = text.trim() + ' …'; return;
        }
        if (mode === 'command') pressed = false;
        if (when.named && mode === 'wake' && !wakeWord().test(text || '')) text = (options.assistant?.name || 'JARVIS') + ', ' + (text || '');
        // While something plays on the PC and the microphone can hear it, only what is said to JARVIS by name counts. Where the
        // browser takes the PC's sound out of the microphone, "cannot tell" means it is not heard there.
        if (verdict && verdict.playing && (verdict.heard === true || (verdict.heard !== false && !A.echoAll)) && (mode === 'command' || mode === 'confirm')) text = addressed(text, mode);
        // Other sound in the room and no end was found to what was "said": only what is said to JARVIS by name counts.
        else if (when.forced && (mode === 'command' || mode === 'confirm')) text = addressed(text, mode, true);
        // The "got it" sound is for real words only: a cough or a door must not make JARVIS chime.
        heard(text, mode, !!when.noisy || !!when.faint, !!when.near, !!when.faint);
      }
      catch (error) {
        if (mode === 'wake') { engineDown.whisper = Date.now() + 30000; return; }
        if (mode === 'barge') { speaker.hold(false); if (overWork) { overWork = false; carryOn(true); } else if (!speaker.active() && voiceMode && options.hands_free) listen('command'); return; }
        if (mode === 'forme') return answerForMe(weighing, '');   // (could not be written down: as if nothing was said)
        engineDown.whisper = Date.now() + (error.busy ? 60000 : 600000);   // step aside for a while, then try Whisper again
        notify(error.message + (engine() ? ' Using the built-in listening for a moment. Please say that again.' : ''));
        if (engine()) listen(mode); else if (mode === 'dictate') endDictation(); else setPhase('idle');
      }
    },
  });
  return feed;
}
let socket = null;
async function liveCapture(mode) {   // ElevenLabs: the words appear while you are still speaking
  const { token } = await api('/api/speech', { action: 'token', kind: 'realtime_scribe' });
  const query = new URLSearchParams({ model_id: speech.settings.stt_model || 'scribe_v3_live', audio_format: 'pcm_16000', commit_strategy: 'vad',
    vad_silence_threshold_secs: mode === 'dictate' ? '1.1' : '0.6', token });
  const link = new WebSocket(speech.socket + '/v1/speech-to-text/realtime?' + query); socket = link;
  let held = [], opened = false;
  const fail = () => { if (socket === link) { socket = null; engineDown.eleven = Date.now() + 600000; if (capture?.mode === mode) { capture = null; listen(mode); } } };
  link.onopen = () => { opened = true; };
  link.onerror = fail; link.onclose = () => { if (socket === link && capture?.mode === mode) fail(); };
  link.onmessage = e => {
    let m; try { m = JSON.parse(e.data); } catch { return; }
    if (m.message_type === 'partial_transcript') { clearTimeout(restTimer); capYou.textContent = m.text || '…'; }
    else if (/^committed_transcript/.test(m.message_type || '')) { if ((m.text || '').trim()) { capture = null; stopLive(); if (mode !== 'dictate') setPhase('thinking'); heard(m.text, mode); } }
    else if (/error|exceeded|limited|unaccepted/.test(m.message_type || '')) fail();
  };
  return (frame) => {
    held.push(frame);
    if (held.length < 5 || !opened || link.readyState !== 1) { if (held.length > 150) held.shift(); return; }
    const bytes = new Uint8Array(A.join(held).buffer); held = [];
    let binary = ''; for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    link.send(JSON.stringify({ message_type: 'input_audio_chunk', audio_base_64: btoa(binary), commit: false, sample_rate: 16000 }));
  };
}
function stopLive() { const link = socket; socket = null; try { link?.close(); } catch {} }
let recognizer = null;
function browserCapture(mode) {
  recognizer = new Recognition(); recognizer.lang = speech.settings.language && speech.settings.language !== 'auto' ? speech.settings.language : (navigator.language || 'en-US');
  recognizer.interimResults = true; recognizer.continuous = false; recognizer.maxAlternatives = 1;
  let finalText = ''; const mine = recognizer;
  recognizer.onresult = e => { let interim = ''; finalText = ''; for (const result of e.results) { if (result.isFinal) finalText += result[0].transcript; else interim += result[0].transcript; } clearTimeout(restTimer); capYou.textContent = (finalText + ' ' + interim).trim(); };
  recognizer.onerror = e => {
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { if (mode === 'dictate') notify('JARVIS needs permission to use the microphone. Allow it when the window asks, then try again.'); else { capture = null; micRefused(); } }
    else if (e.error === 'network') notify('The built-in listening needs an internet connection.');
  };
  recognizer.onend = () => { if (recognizer === mine) recognizer = null; if (capture?.mode !== mode || capture.recognizer !== mine) return; capture = null; if (mode !== 'dictate' && finalText.trim()) setPhase('thinking'); heard(finalText, mode); };
  try { recognizer.start(); } catch {}
  return mine;
}
async function listen(mode = 'command', again = false) {   // again: carrying on after a noise, quietly and without extra time
  if (muted && mode !== 'dictate') { stopCapture(); if (voiceMode) setPhase(working() ? 'thinking' : 'idle'); return; }   // muted: nothing is heard, so it does not say it is listening
  if (capture && capture.mode === mode) { if (phase === 'speaking' && !speaker.active()) setPhase('listening', mode === 'confirm' ? 'Say yes or no' : ''); return; }   // (it listened all along, to a request that was typed)
  stopCapture();
  const how = engine();
  if (!how) { if (voiceMode && mode !== 'dictate') setPhase(working() ? 'thinking' : 'idle'); notify('Listening is not available in this window. Type instead, or press Win+H to dictate.'); if (mode === 'dictate') dictating = false; return; }
  if (mode !== 'dictate') { speaker.hush(); setPhase('listening', mode === 'confirm' ? 'Say yes or no' : ''); capYou.textContent = ''; }
  capture = { mode, feed: null };
  const mine = capture;
  try {
    if (how === 'browser') { A.micStart().then(() => micSync()).catch(() => {}); mine.recognizer = browserCapture(mode); }
    else {
      await A.micStart(); micSync(); if (capture !== mine) return;
      mine.feed = how === 'whisper' ? localCapture(mode) : await liveCapture(mode); if (capture !== mine) return stopLive();
      if (how === 'whisper' && wake.talking()) { mine.feed.prime(wake.sofar()); wake.reset(); capYou.textContent = '…'; }   // keep what you had already begun to say
    }
  } catch (error) {
    if (capture === mine) capture = null;
    if (how !== 'browser' && !/permission|microphone/i.test(error.message)) { engineDown[how] = Date.now() + 600000; if (mode !== 'dictate' && answering()) return void setPhase(speaker.active() ? 'speaking' : 'thinking'); if (engine()) return listen(mode); }
    if (mode !== 'dictate' && voiceMode && MIC_TROUBLE.test(error.message)) return micRefused(error.message);
    notify(error.message); if (mode === 'dictate') endDictation(); else setVoice(false); return;
  }
  if (mode !== 'dictate' && !again) chime('listen');
  clearTimeout(restTimer);
  if (mode === 'command') {
    if (!again) restBy = Date.now() + awakeMs();
    restTimer = setTimeout(() => { if (capture === mine && !(mine.feed?.talking?.())) { stopCapture(); setPhase('idle'); hint(speech.settings.wake ? 'Asleep. Say “Hey ' + (options.assistant?.name || 'JARVIS') + '” when you need me.' : 'Asleep. Press Space or tap Talk when you need me.'); } }, Math.max(500, restBy - Date.now()));
  }
  animate();
}
// An idle session (no task running, nothing new asked) stays awake this long, then sleeps until it hears its name.
// (0 minutes: awake until it is told "go to sleep". A whole day stands in for "never", so the timer below stays simple.)
const awakeMs = () => !options.hands_free ? 14000 : Number(options.sleep_minutes) === 0 ? 86400000 : Math.max(1, Number(options.sleep_minutes) || 15) * 60000;
// Learning its owner's voice (settings, "Your voice"): takes the microphone's sound while it goes on. Sentences like the ones people say to JARVIS.
let teaching = null;
const SAY = ['Could you open my calendar and tell me what’s on tomorrow?', 'Please play something quiet while I finish this work.', 'Remind me to call home at half past six this evening.',
  'What’s the weather going to be like over the weekend?', 'Write a short message to say I’m running ten minutes late.'];
let startedByYou = false, askedSomething = false;   // you pressed Talk or said its name; JARVIS's last reply ended in a question
function stopCapture() {
  clearTimeout(restTimer);
  const old = capture; capture = null; stopLive();
  if (old?.recognizer) { try { old.recognizer.abort(); } catch {} }
}
// noisy: said over other sound in the room; near: by someone plainly nearer than it; faint: it hardly stood out from
// what surrounded it, so it is most likely that other sound itself (a line of a film)
function heard(text, mode, noisy, near, faint, over = '') {   // over: said while JARVIS was still talking ('answer': as its question ended)
  text = (text || '').trim();
  if (mode === 'wake') return wakeHeard(text);
  if (mode === 'forme') return answerForMe(weighing, text);
  if (mode === 'barge') {
    const wasWorking = overWork; overWork = false;
    // Was that you, or JARVIS's own voice coming back through the microphone? Only real words from you stop it.
    if (!text || echoOfMe(text)) { noteFalseStart(); speaker.hold(false); carryOn(wasWorking); return; }
    const named = wakeWord().test(text), running = !!(focus && turns.has(focus));
    // Only its name ("JARVIS."): you want its attention, not to cancel anything. Work in progress carries on, and its voice
    // pauses where it is, until it hears what you want. (A noise can be written down as its name too: then, with nothing
    // said after it, it simply carries on from the same word.)
    if (named && !withoutName(text)) {
      const at = calledAt = Date.now(); dropHeld();
      hint('Listening…');
      if (wasWorking) { carryOn(true); hint('Listening…'); setTimeout(() => { if (calledAt === at) hint(''); }, 10000); return; }
      speaker.hold(true);
      setTimeout(() => { if (calledAt === at && capture?.mode !== 'barge' && !interrupting) { speaker.hold(false); hint(''); } }, 5000);
      return;
    }
    // Meant for JARVIS for certain: its name with words, "stop", or what is said just after you called it by name. Then what it
    // is doing stops and this is taken instead. So is a correction ("no, I meant...") while it is still working on a reply.
    // So are the session's own words ("go to sleep", "end session") and a plain correction ("no, I meant...").
    if (named || STOP_NOW.test(text) || CONTROL_NOW.test(text) || FIXES.test(text) || Date.now() - calledAt < 10000 || (running && CORRECTS.test(text))) { dropHeld(); return void interrupt(text, noisy); }
    // Anything else may be you talking to someone else in the room, or a sound of agreement ("mm-hmm"). Voice assistants
    // that feel natural (OpenAI's, LiveKit's) do not stop for that. A sound of agreement is not even weighed.
    if (FILLER.test(text)) return void legacyOver(text, { noisy, near, faint, working: wasWorking });   // (kept: as its question ends, it is a yes)
    if (Date.now() < nameOnlyUntil) { if (wasWorking) carryOn(true); else { speaker.hold(false); if (!speaker.active()) { wasSpeaking = false; afterSpeech(); } } return; }   // other people are talking
    // Still speaking or working: it stays paused (the work carries on) while it is weighed whether that was meant for
    // JARVIS. Its voice had finished meanwhile: that is looked at as what was said as it ended (afterSpeech).
    if (wasWorking || speaker.active()) return void weighOver(text, { noisy, near, faint, working: wasWorking });
    return void legacyOver(text, { noisy, near, faint, working: false });
  }
  if (mode === 'dictate') { if (text) N.setDraft(($('message').value ? $('message').value.replace(/\s*$/, ' ') : '') + text); endDictation(); return; }
  return commandHeard(text, mode, noisy, near, faint, over);
}
// What was said over JARVIS, as it was handled before anything was weighed first (the decision is switched Off, or its
// voice ended while it was being said): left alone while it works; while it talks, weighed after a few seconds or once
// it has finished, with the conversation in mind.
function legacyOver(text, { noisy, near, faint, working }) {
  if (working) { carryOn(true); return; }
  {
    // Said while it talks: it keeps talking, for a few seconds at most. Then (or at once, for what sounds like a correction:
    // "no", "wait", "actually") it pauses where it is while what was said is weighed with the conversation in mind: acted
    // on if it was meant for JARVIS, and otherwise it carries on from the same word.
    if (Date.now() < nameOnlyUntil) { speaker.hold(false); if (!speaker.active()) { wasSpeaking = false; afterSpeech(); } return; }   // other people are talking
    const filler = FILLER.test(text);
    heldOver = [...heldOver, { text, filler, noisy, near, faint, at: Date.now() }].slice(-3);
    if (!filler) { capYou.textContent = text; hint('Heard that. Say “' + (options.assistant?.name || 'JARVIS') + '” to cut in now.'); }
    if (!filler && CORRECTS.test(text) && speaker.active()) return void judgeHeld();
    speaker.hold(false);
    if (!filler && !holdTimer) holdTimer = setTimeout(judgeHeld, 6000);
    if (!speaker.active()) { wasSpeaking = false; afterSpeech(); }      // it had finished meanwhile: nothing else will move on
  }
}
function commandHeard(text, mode, noisy, near, faint, over) {
  capYou.textContent = text;
  if (mode === 'confirm') {
    if (!confirmOpen) return afterSpeech();
    // A yes lets something happen, so it has to be its owner's. With other sound in the room (a film, a call, another
    // device) and a voice that is not plainly the one near the microphone, a bare "yes" could be anybody's: it counts
    // only with JARVIS's name in front, or pressed in the window. A "no" is safe whoever said it.
    if (YES.test(text) && !NO.test(text)) {
      if (noisy && !near && !wakeWord().test(text)) {
        const name = options.assistant?.name || 'JARVIS';
        hint('There is other sound in the room. Say “' + name + ' yes”, or press Yes, so I know it is you.');
        return voiceMode ? listen('confirm') : undefined;
      }
      return answerConfirm(true);
    }
    if (NO.test(text)) return answerConfirm(false);
    return voiceMode ? listen('confirm') : undefined;
  }
  const named = wakeWord().test(text), bare = withoutName(text);
  // Said to JARVIS for certain: by name, in answer to its own question, or straight after you started the listening yourself.
  // Anything else was picked up by the open microphone and may be you talking to someone else; JARVIS judges that itself.
  // (Anything else goes as [heard]: a separate decision (jcc/decide.py) says how sure it is that this was said to JARVIS, and
  // JARVIS answers only when it is fairly sure. Otherwise nothing is said, and at most a silent hint is shown.)
  const direct = named || (over ? over === 'answer' && !faint
    : !voiceMode || !options.hands_free || (!faint && (startedByYou || (askedSomething && Date.now() - quietSince < 30000))));
  startedByYou = false;
  text = bare; capYou.textContent = text;
  if (!text) {   // a noise, or only its name: keep listening for as long as it would have anyway, without a sound
    if (answering()) return void setPhase(speaker.active() ? 'speaking' : 'thinking');   // (to a request that was typed: its answer is not thrown away)
    if (voiceMode && options.hands_free && Date.now() < restBy - 500) listen('command', true);
    else { setPhase('idle'); if (voiceMode) hint(speech.settings.wake ? 'Say “Hey ' + (options.assistant?.name || 'JARVIS') + '” when you need me.' : ''); }
    return;
  }
  // Other people are talking: what is not said to JARVIS by name is left alone for a while (see notForMe above).
  if (!direct && Date.now() < nameOnlyUntil) { capYou.textContent = ''; addressed('', mode, true); if (voiceMode && options.hands_free && Date.now() < restBy - 500) listen('command', true); else setPhase('idle'); return; }
  hint(''); send(text, true, { ...(direct ? {} : { heard: true }), ...(noisy ? { noisy: true } : {}), ...(near ? { near: true } : {}) }).catch(() => { if (voiceMode) setPhase('idle'); });
}

/* ---------- interrupting by talking, and the wake word ---------- */
let wakeTimes = [], wakeLoop = null, interrupting = false;
// The moment you start talking over JARVIS its voice drops; it stops only once real words from you have been heard.
// It falls silent the moment you start. But if the microphone keeps picking up its own voice (two false starts within a few
// seconds), pausing each time would make it stutter: then it only turns itself down, for the next half minute.
let falseStarts = [], gentleUntil = 0;
const noteFalseStart = () => { const now = Date.now(); falseStarts = [...falseStarts.filter(t => now - t < 8000), now]; if (falseStarts.length >= 2) { gentleUntil = now + 30000; falseStarts = []; } };
const barge = localCapture('barge', { start: 5, minMs: 160, endMs: 600, floor: 0.035, factor: 4.5,
  onStart: () => { if (Date.now() < gentleUntil) A.duck(0.2); else speaker.hold(true); capture = { mode: 'barge', feed: barge }; } });
// Said over JARVIS, these end what it is saying and doing at the first short pause, without waiting for the sentence to end.
const STOP_NOW = /^\W*(?:(?:hey|ok|okay|alright|please)\W+)*(?:jarvis\W+)?(?:please\W+)?(?:stop|stop it|stop that|stop now|stop talking|wait|hold on|cancel|cancel that|quiet|be quiet|enough|that's enough|never ?mind|shut up|pause)(?:\W+(?:please|now|jarvis))*\W*$/i;
// The session's own words, said over JARVIS: they work at once, whoever they seem to be for.
const CONTROL_NOW = /^\W*(?:(?:hey|ok|okay|please)\W+)*(?:jarvis\W+)?(?:please\W+)?(?:go to sleep|go back to sleep|stop listening|end (?:the |this )?session|end (?:the )?voice chat|leave voice chat|exit voice chat)(?:\W+(?:please|now|jarvis))*\W*$/i;
// A correction that can only be meant for JARVIS ("no, I meant the other one", "that's not what I asked").
const FIXES = /^\W*(?:no\W+)?(?:i meant|i mean\b|i said\b|that'?s not what i|that is not what i|not that one\b|wrong one\b)/i;
async function interrupt(text, noisy, decided) {
  interrupting = true; dropHeld(); speaker.hush(); capYou.textContent = text; hint(''); setPhase('thinking');
  try {
    const running = focus && turns.get(focus);
    // What it had already done stays done: the AI is told, so it neither repeats it nor claims to have undone it.
    const done = running ? running.steps.slice(-8) : null;
    if (running) { await api('/api/voice', { action: 'stop', chat: running.chat }).catch(() => {}); for (let i = 0; i < 60 && turns.has(running.id); i++) await pause(50); }
    await send(text, true, { ...(done ? { interrupts: done } : {}), ...(noisy ? { noisy: true } : {}), ...(decided ? { decided } : {}) });
  } catch { if (voiceMode) setPhase('idle'); }
  finally { interrupting = false; }
}
/* Said over JARVIS while it speaks or works, and not plainly meant for it: weighed first (jcc/assistant.py weigh). Its
   voice stays paused where it is (the work carries on) for the moment that takes. For JARVIS: taken, as if said by name.
   Not for it: it carries on from the same word. Not sure: it asks "Was that for me?" out loud and listens for a few
   seconds; yes takes it, and no or silence carries on. */
const WEIGH_MS = 5000, FORME_MS = 6000;
let weighing = null;
function outcome(mine, what) { if (mine?.id) api('/api/voice', { action: 'weighed', id: mine.id, outcome: what }).catch(() => {}); }
async function weighOver(text, o) {
  const mine = weighing = { text, o, id: '', timer: 0 };
  if (o.working) holdWork(false); else speaker.hold(true);
  capYou.textContent = text;
  const turn = focus && turns.get(focus);
  let verdict = null;
  try {
    verdict = await Promise.race([api('/api/voice', { action: 'weigh', text, chat: turn?.chat || current || null, doing: o.working ? 'working' : 'speaking',
      ...(o.noisy ? { noisy: true } : {}), ...(o.near ? { near: true } : {}) }), pause(WEIGH_MS).then(() => null)]);
  } catch { verdict = null; }
  // (Something newer was said meanwhile, and that is weighed instead. With the decision switched off, each is kept, as before.)
  if (weighing !== mine) { if (weighing && verdict?.verdict === 'off') legacyOver(text, o); return; }
  mine.id = verdict?.id || '';
  if (verdict?.verdict === 'off') { weighing = null; return void legacyOver(text, o); }
  if (verdict?.verdict === 'stop') { weighing = null; return void doUi('rest', '', true); }   // "stop", as it was heard over JARVIS's own voice
  if (verdict?.verdict === 'yes') { weighing = null; outcome(mine, 'taken'); return void interrupt(text, o.noisy, mine.id); }
  if (verdict?.verdict === 'unsure') return void askForMe(mine);
  weighing = null; outcome(mine, 'resumed'); resumeOver(o);   // not for JARVIS, or no answer in time (the strict rule)
}
function resumeOver(o) {
  capYou.textContent = '';
  if (o.working) { carryOn(true); return; }
  speaker.hold(false);
  if (!speaker.active()) { wasSpeaking = false; afterSpeech(); } else if (voiceMode) setPhase('speaking');
}
// A few words said aside, while its own voice is paused (that pause holds all of the window's sound, so these go out
// through the voice built into the window). Without one, a soft sound and the words on screen.
function sayAside(text, then) {
  let done = false; const finish = () => { if (!done) { done = true; then(); } };
  try {
    if (!window.speechSynthesis || !window.SpeechSynthesisUtterance || (!speaker.natural() && speaker.active()) || !options.speak) throw 0;
    const line = new SpeechSynthesisUtterance(text); const voice = pickVoice(); if (voice) line.voice = voice;
    line.onend = line.onerror = () => setTimeout(finish, 150);
    speechSynthesis.speak(line); setTimeout(finish, 3500);
  } catch { chime('notice'); setTimeout(finish, 400); }
}
function askForMe(mine) {
  const name = options.assistant?.name || 'JARVIS';
  sayAside('Was that for me?', () => {
    if (weighing !== mine) return;
    hint('Say “yes” if that was for ' + name + ', “no” if not');
    stopCapture(); capture = { mode: 'forme', feed: forMe }; forMe.reset?.();
    const wait = () => { mine.timer = setTimeout(() => { if (weighing !== mine) return; if (forMe.talking?.()) return wait(); answerForMe(mine, ''); }, FORME_MS); };
    wait();
  });
}
function answerForMe(mine, text) {
  if (!mine || weighing !== mine) return;
  const said = (text || '').trim();
  if (said && (/\bwas that for me\b/i.test(said) || echoOfMe(said))) { capture = { mode: 'forme', feed: forMe }; return; }   // its own question, heard back
  clearTimeout(mine.timer); weighing = null;
  if (capture?.mode === 'forme') capture = null;
  const o = mine.o;
  // The session's own words first ("no" is also in "stop"), then yes and no. A bare "yes" over other sound in the room,
  // from a voice not plainly the nearest, could be anybody's: then it carries on, as after silence.
  if (said && (STOP_NOW.test(said) || CONTROL_NOW.test(said))) { outcome(mine, 'other'); hint(''); return void interrupt(said, o.noisy); }
  const yes = said && YES.test(said) && !NO.test(said) && !(o.noisy && !o.near && !wakeWord().test(said));
  if (yes) { outcome(mine, 'yes'); hint(''); return void interrupt(mine.text, o.noisy, mine.id); }
  if (said && wakeWord().test(said) && withoutName(said) && !NO.test(said)) { outcome(mine, 'other'); hint(''); return void interrupt(withoutName(said), o.noisy); }
  outcome(mine, said && NO.test(said) ? 'no' : said ? 'other' : 'silence');
  const told = said && YES.test(said) && !NO.test(said) ? 'Carrying on. Say “' + (options.assistant?.name || 'JARVIS') + '” first if that was for it.' : 'Carrying on.';
  hint(told); setTimeout(() => { if (capHint.textContent === told) hint(''); }, told === 'Carrying on.' ? 2000 : 4000);
  resumeOver(o);
}
// While JARVIS is working on something (not speaking), it still listens. The moment you start to speak, nothing new is
// begun (what is being done at that instant is finished); once it is known what you said, the work is stopped and the
// new request taken, or, if that was not meant for JARVIS, the work carries on.
const CORRECTS = /^\W*(?:no\b|nope\b|wait\b|stop\b|cancel\b|actually\b|not that\b|not this\b|not the\b|i said\b|i meant\b|i mean\b|instead\b|never ?mind\b|hold on\b|wrong\b|that'?s wrong\b|that is wrong\b|go back\b|undo\b|don'?t\b|do not\b)/i;
let overWork = false, calledAt = 0, heldOver = [], holdTimer = 0, judging = null;
function dropHeld() { heldOver = []; clearTimeout(holdTimer); holdTimer = 0; if (judging) clearTimeout(judging.timer); judging = null; if (weighing) { clearTimeout(weighing.timer); weighing = null; if (capture?.mode === 'forme') capture = null; } }
// What was said over JARVIS is weighed now: its voice pauses where it is, and the AI decides with the conversation in mind
// ([heard]). Meant for JARVIS: the answer is spoken instead of the rest. Not meant for it: it carries on from the same word.
// No verdict within 4 seconds: it carries on meanwhile, and the verdict is applied when it comes.
function judgeHeld() {
  clearTimeout(holdTimer); holdTimer = 0;
  const said = heldOver.filter(h => !h.filler);
  if (!said.length || !voiceMode || confirmOpen) { dropHeld(); return; }
  if (focus && turns.has(focus)) return;          // a reply is still coming: what was said is weighed once it has been said
  if (!speaker.active()) return;                  // it has finished: afterSpeech takes it
  heldOver = [];
  const last = said[said.length - 1];
  speaker.hold(true); hint('One moment…');
  judging = { timer: setTimeout(() => { if (judging) { speaker.hold(false); hint(''); } }, 4000) };
  send(said.map(h => h.text).join('\n'), true, { heard: true, ...(last.noisy ? { noisy: true } : {}), ...(last.near ? { near: true } : {}) })
    .catch(() => endJudging(true));
}
function endJudging(resume) {
  if (!judging) return;
  clearTimeout(judging.timer); judging = null;
  if (resume) { speaker.hold(false); hint(''); capYou.textContent = ''; }
}
const FILLER = /^\W*(?:u+m+|u+h+|h+m+|m+-?h*m+|a+h+|o+h+|aha|uh-?huh|mm-?hmm|hm+)\W*$/i;
// An answer is being spoken, or is still on its way: listening starts by itself once it was said, and must not silence it.
const answering = () => !confirmOpen && (speaker.active() || !!(voiceMode && focus && turns.get(focus)?.spoken));
const working = () => { const turn = focus && turns.get(focus); return voiceMode && phase === 'thinking' && turn && turn.spoken ? turn : null; };
function holdWork(on) { const turn = focus && turns.get(focus); if (turn) api('/api/voice', { action: 'hold', chat: turn.chat, on: !!on }).catch(() => {}); }
function carryOn(wasWorking) {
  if (wasWorking) { holdWork(false); capYou.textContent = ''; if (voiceMode && focus && turns.has(focus)) setPhase('thinking'); else if (voiceMode) afterSpeech(); return; }
  if (!speaker.active() && voiceMode) { if (options.hands_free) listen('command'); else setPhase('idle'); }
}
const during = localCapture('barge', { start: 5, minMs: 200, endMs: 700,
  onStart: () => { overWork = true; holdWork(true); capture = { mode: 'barge', feed: during }; capYou.textContent = '…'; hint('Listening…'); } });
// Listening for the answer to "Was that for me?" (see askForMe): its voice stays paused meanwhile.
const forMe = localCapture('forme', { endMs: 600 });
// JARVIS's name was heard by the helper that listens for it, while this window holds a spoken conversation. What is
// being said is taken from the name on (the last seconds of the microphone are kept for this), whatever else is
// sounding in the room, and it counts as said to JARVIS. Said while JARVIS speaks or works, it interrupts.
const ring = [];
function nameHeard(at) {
  if (!voiceMode || muted || dictating || engine() !== 'whisper' || !A.micOn || confirmOpen) return;
  if (capture && capture.named && Date.now() - capture.named < 4000) return;      // the same "Hey JARVIS", heard twice
  const from = at * 1000 - 1500, kept = ring.filter(([when]) => when >= from), sound = A.join(kept.map(([, frame]) => frame));
  if (sound.length < 3200) return;
  const over = speaker.active() || !!working(), mode = over ? 'barge' : 'command';
  if (speaker.active()) speaker.hold(true);
  overWork = !!working(); if (overWork) holdWork(true);
  stopCapture(); startedByYou = true;
  const feed = localCapture(mode, { busyMaxMs: 7000 });
  const mine = capture = { mode, feed, named: Date.now() };
  feed.prime(sound, kept.map(([, , real]) => real === undefined ? -1 : real)); capYou.textContent = '…'; hint('');
  if (!over) setPhase('listening');
  // In a room with other sound an end may never be found by listening. So what has been said since the name is written
  // down after a couple of seconds, and again a little later: a first sentence that is whole and has stayed the same is
  // the request, and is acted on without waiting for more.
  let settled = '';
  const peek = async () => {
    if (capture !== mine || !feed.talking()) return;
    const sofar = feed.sofar(), who = feed.ears() && asksWhose(mode) ? E.whose.begin(sofar) : null, text = await sooner(sofar, mode, feed.room().busy);
    if (capture !== mine || !feed.talking()) return;
    const whole = ((withoutName((text || '').trim()) || '').match(/^\s*(.{3,200}?[.!?])(?:\s|$)/) || [])[1] || '';
    if (whole && whole === settled && !/\b(?:for|to|and|or|the|a|an|of|in|on|at|with|by|from|about|that|my|is|are|then|but|if|as|into)[.!?…]*$/i.test(whole)) {
      const over = feed.room().noisy, near = feed.near();
      capture = null; feed.reset();
      if (notOwner(who, whole, mode)) return notYours(whole, mode, true);
      return heard((options.assistant?.name || 'JARVIS') + ', ' + whole, mode, over, near);
    }
    settled = whole; setTimeout(peek, 1700);
  };
  const room = feed.room();
  if (room.busy || room.n < 50) setTimeout(peek, 2300);   // (n < 50: the room is not known yet; it may well be full of sound)
}
const wake = localCapture('wake', { maxMs: 9000, onWake: () => { if (inSetup()) return heardInSetup(); chime('listen'); capYou.textContent = '…'; if (voiceMode) setPhase('listening'); } });
// Whenever none of the listeners above is listening (JARVIS is thinking, or asleep), this one follows what the room
// sounds like, so that the next one knows it from its first moment. Nothing it hears is kept or sent anywhere.
const ambient = A.detector({});
// The tray helper normally listens for the wake word while a JARVIS window is open (wake_waits: it is about to, because one
// has just opened). The window only does it itself when that helper is not running or cannot listen.
const helperWake = () => !!(speech.shortcuts && (speech.shortcuts.wake || speech.shortcuts.wake_waits));
const wakeWanted = () => speech.settings.wake && DIRECT && !muted && !dictating && (!!E?.wakes() || !helperWake());
// Listening for the name in the window: only on this PC (openWakeWord). The room's sound is never sent to be written down
// just to find out whether the name was in it.
const wakeHere = () => !!E?.wakes();
// While setup is open (nova-start.js) its name is only being tried out: setup says that it was heard, and nothing starts.
const inSetup = () => document.body.classList.contains('nv-setup');
const heardInSetup = () => { window.dispatchEvent(new CustomEvent('nova-named')); };
function wakeHeard(text) {
  const match = text.match(wakeWord()); if (!match) return;
  if (inSetup()) return heardInSetup();
  const rest = match[1].trim();
  if (!voiceMode) setVoice(true, true);
  if (rest.length > 2) { capYou.textContent = rest; setPhase('thinking'); send(rest, true).catch(() => setPhase('idle')); } else listen('command');
}
let beat = 0;
let toldRoom = 0;
function route(frame, loud, real) {   // real: how loud that moment really was (the untouched microphone), where known
  if (++beat % 10 === 0) settle();   // the microphone's steady pulse keeps things moving when the window is hidden
  // Other sound in the room, and no way to tell you from it by how near you are: say once in a while how to be heard.
  if (beat % 100 === 0 && capture?.mode === 'command' && !startedByYou && helperHears() && Date.now() - toldRoom > 300000) {
    const room = capture.feed?.room?.();
    if (room && room.busy && !room.truly && !capture.feed.talking()) { toldRoom = Date.now(); addressed('', 'command', true); }
  }
  if (voiceMode) { ring.push([Date.now(), frame, real]); if (ring.length > 220) ring.shift(); } else if (ring.length) ring.length = 0;
  if (teaching) { teaching(frame, loud, real); return; }      // (settings: JARVIS is learning its owner's voice, and does nothing of what is said)
  if (muted) return;
  if (A.speaking()) ownVoiceAt = Date.now();
  if (capture) { capture.feed?.(frame, loud, real); return; }
  // (Its own voice is not in what the microphone hears: the window takes its own sound out, and where the browser can, all the PC's sound.)
  if (speaker.active()) { if (voiceMode && speech.settings.barge_in && (speaker.natural() || A.echoAll) && engine() === 'whisper') barge(frame, loud, real); else if (speaker.natural() || A.echoAll) ambient(frame, loud, real); return; }
  if (working() && speech.settings.barge_in && engine() === 'whisper') { during(frame, loud, real); return; }
  if (wakeWanted() && wakeHere() && phase !== 'thinking') {
    const now = Date.now(); wakeTimes = wakeTimes.filter(t => now - t < 60000);
    if (wakeTimes.length < 10) { const was = wake.talking(); wake(frame, loud, real); if (was && !wake.talking()) wakeTimes.push(now); return; }
  }
  ambient(frame, loud, real);
}
function browserWake() {   // without Whisper, the browser listens for the wake word
  if (wakeLoop || !Recognition || engine() !== 'browser' || !wakeWanted() || voiceMode) return;
  const r = new Recognition(); wakeLoop = r; r.continuous = true; r.interimResults = false; r.lang = navigator.language || 'en-US';
  r.onresult = e => { const said = e.results[e.results.length - 1][0].transcript; if (wakeWord().test(said)) { try { r.abort(); } catch {} wakeHeard(said); } };
  r.onend = () => { wakeLoop = null; setTimeout(browserWake, 600); }; r.onerror = () => {};
  try { r.start(); } catch { wakeLoop = null; }
}
let routed = null, meterTimer = 0;
async function micSync() {
  const need = voiceMode || dictating || meterTimer || teaching || document.body.classList.contains('nv-setup-hears') || (wakeWanted() && wakeHere());   // (meterTimer: the microphone test in the settings; nv-setup-hears: setup is listening)
  if (need && engine() !== 'browser') { try { await A.micStart(); if (!routed) routed = A.hear(route); } catch (error) { if (voiceMode && MIC_TROUBLE.test(error.message)) micRefused(error.message); else if (voiceMode || dictating) notify(error.message); } }
  else if (need && A.micOn && !routed) routed = A.hear(route);
  else if (!need && A.micOn) { routed = null; A.micStop(); }
  if (wakeWanted() && !voiceMode) browserWake(); else if (wakeLoop && voiceMode) { try { wakeLoop.abort(); } catch {} }
  tellWaiting();
}
document.addEventListener('visibilitychange', () => micSync());

/* ---------- voice chat on and off ---------- */
async function setVoice(on, quiet) {
  if (on === voiceMode) return;
  N.leaveNotice?.(); voiceMode = on; body.classList.toggle('nv-voice', on); N.refreshMode?.(); N.modelLabel?.(); N.permissionsChanged?.(); dropHeld(); tellPresence();
  voiceB.classList.toggle('on', on); voiceB.dataset.tip = on ? 'Leave voice chat' : 'Talk with JARVIS out loud';
  if (on) {
    A.unlock(); setMuted(false); capYou.textContent = capMe.textContent = '';
    if (!quiet) { startedByYou = true; pressAgain(); }   // you opened the voice chat: the first thing said is said to JARVIS
    if (!MINI) hint(TRY[Math.floor(Math.random() * TRY.length)]);
    usedAt = readyAt = Date.now(); api('/api/speech', { action: 'warm' }).catch(() => {});
    ownWarm();
    await loadSpeech(); speaker.retry(); engineDown = {};
    if (!engine()) { setPhase('idle', 'Listening is not available here. Type below; JARVIS will still speak.'); return; }
    await micSync();
    if (!voiceMode) return;
    if (quiet) return;
    if (turns.size) { wantListen = true; setPhase('thinking'); } else listen('command');
  } else {
    stopCapture(); speaker.hush(); setPhase('idle'); hint(''); await micSync();
    if (current) openChat(current).catch(() => {});
  }
}
function toggleTalk() {
  startedByYou = true;
  if (pressAgain() && capture?.mode === 'command') { hint('Go ahead, I’m listening.'); return; }   // (it took you for someone else, and it is listening already)
  if (!voiceMode) return setVoice(true); if (speaker.active()) { speaker.hush(); listen('command'); } else if (capture) { stopCapture(); setPhase('idle'); } else listen('command');
}
async function startDictation() {
  if (dictating) return endDictation();
  if (voiceMode) return toggleTalk();
  await loadSpeech(); setMuted(false); dictating = true; dictateB.classList.add('on'); dictateB.dataset.tip = 'Listening. Click again to finish.'; A.unlock(); chime('listen');
  await listen('dictate'); animate();
}
function endDictation() { dictating = false; dictateB.classList.remove('on'); dictateB.dataset.tip = 'Speak your message instead of typing it'; stopCapture(); micSync(); }

/* ---------- sending a message to the fast assistant ---------- */
function doUi(what, say, spoken) {
  const [kind, value] = what.split(':');
  if (kind === 'pull') { N.pullup?.tell(what.slice(5)); return talkOn(say, spoken); }      // a panel in Talk: bigger, away, back (nova-pullup.js)
  if (kind === 'apart') {   // the helper heard "Hey JARVIS", and then plainly someone else's voice
    clearTimeout(attendTimer); leftAt = Date.now(); if (!voiceMode) return;
    if (!capture && !turns.size) setPhase('idle');
    return sayApart('command');
  }
  if (MINI && !['rest', 'sleep', 'end'].includes(kind)) return;   // panels, themes and the like belong to the app window
  if (kind === 'pane') { if (!N.pullup?.pane(value)) { if (voiceMode) setVoice(false); N.openPane(value); } }      // (in Talk it is pulled up, and the conversation goes on)
  else if (kind === 'new-chat') N.newChat?.();
  else if (kind === 'theme') N.setTheme?.(value);
  else if (kind === 'fullscreen') N.setFull?.(true);
  else if (kind === 'close-panel') N.closePanel();
  else if (kind === 'rest') {   // "stop": drop what it was doing and saying. The session stays awake for the next thing.
    stopNow(); if (voiceMode && options.hands_free && !muted) listen('command'); else rest(); return;
  }
  else if (kind === 'sleep') { stopNow(); rest(); return; }   // "go to sleep": wait to be called by name
  else if (kind === 'end') { endSession(spoken); return; }    // "end session": leave voice chat
  talkOn(say, spoken);
}
function talkOn(say, spoken) { if (say && spoken && options.speak) speaker.say(say); else if (voiceMode && options.hands_free) listen('command'); else if (voiceMode) setPhase('idle'); }
function stopNow() { N.assistantStop?.().catch(() => {}); N.readyStop?.(); dropHeld(); speaker.hush(); stopCapture(); wasSpeaking = false; if (confirmOpen) answerConfirm(false); }
// Leaving voice chat. A window that "Hey JARVIS" opened by itself, and that nobody has touched, closes again; saying
// "Hey JARVIS" brings it straight back.
let leaving = false, leaveTimer = 0, touched = false;
const OPENED_BY_VOICE = DIRECT && new URLSearchParams(location.search).has('listen');
addEventListener('pointerdown', () => { touched = true; }, true); addEventListener('keydown', e => { if (e.isTrusted) touched = true; }, true);
function leave() {
  leaving = false; clearTimeout(leaveTimer);
  setVoice(false);
  if (OPENED_BY_VOICE && !touched) setTimeout(() => { try { window.close(); } catch {} }, 250);
}
function endSession(spoken) {
  stopNow();
  if (!voiceMode) return leave();
  if (spoken && options.speak) { leaving = true; setPhase('speaking'); speaker.say('Goodbye.'); leaveTimer = setTimeout(leave, 5000); }
  else leave();
}
async function takeSpoken(text) {   // a request that was already heard and transcribed outside this window
  // Answer first; the voice chat (and the one-time microphone permission) is set up alongside, never in the way.
  if (!voiceMode) setVoice(true, true);
  stopCapture(); speaker.hush(); capYou.textContent = text; hint(''); setPhase('thinking');
  send(text, true).catch(() => { if (voiceMode) setPhase('idle'); });
}
function rest() {   // "stop", "never mind", the Stop button: be quiet and wait to be asked again
  speaker.hush(); stopCapture(); wasSpeaking = false;
  if (voiceMode) { setPhase('idle'); hint(speech.settings.wake ? 'Say “Hey ' + (options.assistant?.name || 'JARVIS') + '” or press Space to talk again.' : 'Press Space or tap Talk when you need me.'); }
}
async function send(text, spoken, extra = {}) {
  // (Spoken: asked as you began to speak, so there is nothing left to wait for.)
  const asked = spoken && brainAsked && Date.now() - brainAsked.at < 30000 ? brainAsked.read : refreshBrain(); brainAsked = null;
  await Promise.race([asked, new Promise(resolve => setTimeout(resolve, 400))]).catch(() => {});
  const model = brainPick === 'auto' ? undefined : brainPick;      // the model bar's pick, typed and spoken alike (Automatic: the default decides)
  const about = spoken && !extra.reply_to ? N.replying?.() : null;      // (a message picked with Reply before speaking)
  expecting = true;
  try {
    const started = await api('/api/voice', { action: 'say', text, reply_to: about?.sent, chat: current || null, panels: N.pullup?.said() || undefined, spoken: !!spoken, model, project: current ? undefined : (selectedProject || undefined), ...extra });
    if (started.ignored) { leftAlone(started.hint); return started; }   // overheard and judged not for JARVIS: nothing said, nothing kept
    if (started.ui) { doUi(started.ui, started.say, spoken); return started; }
    if (about && !started.instant) about.done();
    if (started.chat !== current) { current = started.chat; localStorage.setItem('jcc-chat', current); }
    lastMessages = ''; const fresh = await api('/api/chat?id=' + encodeURIComponent(started.chat)); if (fresh.id === current) renderChat(fresh);
    refresh().catch(() => {});
    return started;
  } catch (error) { toast(error.message); if (voiceMode) { hint(error.message); if (options.speak) speaker.say(error.message); } throw error; }
  finally { expecting = false; }
}
N.chatNow = () => current;
N.assistantSend = (text, extra) => send(text, false, extra);
// (In Talk what is typed goes where what is said goes, to the AI chosen there, also when Talk was opened from Code.)
N.assistantUsable = attachments => (voiceMode || $('mode').value !== 'code') && !(attachments.uploads || []).some(u => u.image_id || u.doc_id);   // (pictures and documents are looked at in a job)
N.assistantLive = rid => turns.has(rid);
N.assistantStop = async () => {
  speaker.hush();
  const mine = [...turns.values()].find(t => t.chat === current); if (!mine) return false;
  await api('/api/voice', { action: 'stop', chat: mine.chat }); return true;
};

/* ---------- "shall I?" ---------- */
// What is shown once a question is answered: for one with two answers of its own (switch or wait), the answer chosen.
const answered = (open, approve) => open?.own ? (approve ? open.own.yes : open.own.no) + '…' : approve ? 'Doing it…' : 'Okay, I will not.';
function answerConfirm(approve) {
  const open = confirmOpen; if (!open) return; confirmOpen = null; stopCapture();
  api('/api/voice', { action: 'confirm', id: open.dataset.id, approve }).then(() => N.permissionsChanged?.()).catch(error => {
    if (MINI && open.event && !confirmOpen && error instanceof TypeError) { askConfirm(open.event); N.capsule?.trouble('That did not get through. Try again.'); }   // (never sent: the question is still open)
  });
  open.close(); hint(answered(open, approve)); if (voiceMode) setPhase('thinking');
}
// Answered on its card in the chat (nova-permissions.js): the spoken question is over too.
N.confirmAnswered = (id, approve) => {
  if (confirmOpen?.dataset.id !== id) return;
  const open = confirmOpen; confirmOpen = null; stopCapture(); open.close();
  hint(answered(open, approve)); if (voiceMode) setPhase('thinking');
};
// (Its chat is opened, from the notice or from the list: the question is there to read, so the notice goes.)
const chatOpener = window.openChat;
if (typeof chatOpener === 'function') window.openChat = (...args) => { if (confirmOpen?.chat === args[0]) confirmOpen.seen?.(); const opened = chatOpener(...args); Promise.resolve(opened).then(() => { if (phase === 'thinking' && confirmOpen) setPhase('thinking'); }, () => {}); return opened; };
function askConfirm(event) {
  if (confirmOpen?.dataset.id === event.id) return;
  if (confirmOpen) confirmOpen.close();
  // A question with two answers of its own ("Switch to …" or "Wait until …"; yes is the first): what is said out loud,
  // and what its buttons say. Any other is a "shall I?", answered yes or no.
  const own = event.yes && event.no ? event : null, spoken = (own && own.say) || event.question;
  if (!MINI) {
    // The question is a card at the end of its chat, with its answers on it. Nothing else stops, and the
    // reply carries on as soon as it is answered (by the card, or out loud). The small window has a card of its own.
    let told;
    confirmOpen = { dataset: { id: event.id }, own, chat: event.chat, seen: () => told?.(), close() { told?.(); } };          // (answered, here or in the capsule: no longer announced)
    N.permissionsChanged?.(); if (phase === 'thinking') setPhase('thinking');
    // (It stays until it is answered, opened or dismissed. During the first setup it waits until that is done.)
    const asks = confirmOpen, tell = () => {
      if (confirmOpen !== asks || !event.chat || event.chat === current) return;
      if (body.classList.contains('nv-setup')) return void setTimeout(tell, 1500);
      told = notify('JARVIS asks you something in another chat: ' + event.question, 'Open', () => openChat(event.chat).catch(error => toast(error.message)), { stay: true });
    };
    tell();
    chime('notice');
    const turn = [...turns.values()].find(t => t.chat === event.chat);
    if (shouldSpeak(turn)) {
      stopCapture(); speaker.hush(); wantListen = true;
      const asked = confirmOpen;
      (speaker.active() || Date.now() - quietSince < 2000 ? Promise.resolve({}) : api('/api/voice', { action: 'playing' }).catch(() => ({}))).then(now => { if (confirmOpen === asked) speaker.say(spoken + (now.playing ? ' Say ' + (options.assistant?.name || 'JARVIS') + ' yes, or ' + (options.assistant?.name || 'JARVIS') + ' no.' : ' Say yes or no.')); });
    } else if (voiceMode) listen('confirm');
    return;
  }
  if (N.capsule) confirmOpen = { dataset: { id: event.id }, own, event, close: () => N.capsule.unask(event.id) };
  else {
  const why = event.kind === 'careful' ? '<p class="nv-careful-note">' + SHIELD + '<span>JARVIS is being extra careful: this chat has read a web page, a file or your screen, which can contain text written to trick an AI.</span></p>' : '';
  confirmOpen = dialog('<h2>' + esc(event.question) + '</h2>' + (event.detail ? '<pre class="easy-technical">' + esc(event.detail) + '</pre>' : '') + why +
    (own ? (own.why ? '<p>' + esc(own.why) + '</p>' : '') + '<div class="actions"><button class="plain" data-no>' + esc(own.no) + '</button><button class="primary" data-yes>' + esc(own.yes) + '</button></div>'
      : '<p>JARVIS will only do this if you say yes.</p><div class="actions"><button class="plain" data-no>No</button><button class="primary" data-yes>Yes, do it</button></div>'), 'nv-ask');
  confirmOpen.dataset.id = event.id; confirmOpen.own = own;
  confirmOpen.querySelector('[data-yes]').onclick = () => answerConfirm(true);
  confirmOpen.querySelector('[data-no]').onclick = () => answerConfirm(false);
  confirmOpen.addEventListener('cancel', () => answerConfirm(false));
  }
  const open = confirmOpen;
  N.capsule?.ask(event, own, answerConfirm);
  chime('notice');
  const turn = [...turns.values()].find(t => t.chat === event.chat);
  if (shouldSpeak(turn)) {
    stopCapture(); speaker.hush(); wantListen = true;
    // While something is playing on the PC, a "yes" only counts with its name in front, so a film cannot say yes for you.
    // (Not asked while JARVIS itself is talking or has only just stopped: that is the PC's sound too.)
    (speaker.active() || Date.now() - quietSince < 2000 ? Promise.resolve({}) : api('/api/voice', { action: 'playing' }).catch(() => ({}))).then(now => { if (confirmOpen === open) speaker.say(spoken + (now.playing ? ' Say ' + (options.assistant?.name || 'JARVIS') + ' yes, or ' + (options.assistant?.name || 'JARVIS') + ' no.' : ' Say yes or no.')); });
  }
  else if (voiceMode) listen('confirm');
}

/* ---------- careful mode ---------- */
const carefulChip = el('button', { class: 'nv-careful hidden', type: 'button', data: { tip: 'JARVIS asks before a few more things in this chat. Click to learn why.' } }, SHIELD + '<span>Careful mode</span>');
document.querySelector('.topbar')?.append(carefulChip);
carefulChip.onclick = () => {
  const d = dialog('<h2>Careful mode is on for this chat</h2><p>This chat has read something from outside: a web page, a file, your screen or the clipboard. Such content can hide instructions written to trick an AI into doing harm.</p><p>So for the rest of this chat JARVIS asks you before a few more things, such as starting a program file or script. With Bypass permissions it asks nothing. Looking and answering stay instant.</p><p>A new chat starts normally again.</p><div class="actions"><button class="plain" data-new>Start a new chat</button><button class="primary">Got it</button></div>');
  d.querySelector('.primary').onclick = () => d.close(); d.querySelector('[data-new]').onclick = () => { d.close(); N.newChat?.(); };
};
const carefulChats = new Set();
// The Phone chat is shared with the owner's phone (jcc/phone.py): said at the top, with what is left out of it.
const phoneChip = el('button', { class: 'nv-careful hidden', type: 'button', data: { tip: 'Shared with your phone. Private notes are left out of this chat.' } }, icon('phone') + '<span>Shared with your phone</span>');
document.querySelector('.topbar')?.append(phoneChip);
phoneChip.onclick = () => { const d = dialog('<h2>Shared with your phone</h2><p>This chat is the one your phone app shows. Private notes are left out of it. Paying, deleting, installing and system commands can only be approved on this computer. JARVIS asks before changing anything in this chat.</p><div class="actions"><button class="plain" data-manage>Manage phones</button><button class="primary">OK</button></div>'); d.querySelector('.primary').onclick = () => d.close(); d.querySelector('[data-manage]').onclick = () => { d.close(); N.phoneCommand?.(); }; };
// "Continue on phone": hands the open chat to the phone app, which then shows and continues it (jcc/phone.py continue_on_phone).
const handChip = el('button', { class: 'nv-careful hidden', type: 'button', data: { tip: 'Carry on with this chat from your phone.' } }, icon('phone') + '<span>Continue on phone</span>');
phoneChip.after(handChip);
handChip.onclick = () => {
  const handing = current, d = dialog('<h2>Continue this chat on your phone?</h2><p>Your phone will show this chat instead of the one it shows now. That chat stays here on your computer.</p>' +
    '<p>The last few messages are sent to your phone. Private notes are left out. Paying, deleting, installing and system commands can only be approved on this computer.</p>' +
    '<p>From then on JARVIS also asks before changing anything in this chat here.</p><div class="actions"><button class="plain" data-cancel>Cancel</button><button class="primary">Continue on phone</button></div>');
  const go = d.querySelector('.primary'), cancel = d.querySelector('[data-cancel]');
  let sending = false;
  d.addEventListener('cancel', event => { if (sending) event.preventDefault(); });
  cancel.onclick = () => d.close();
  go.onclick = async () => {
    sending = true; go.disabled = cancel.disabled = true; go.textContent = 'Sending\u2026'; d.querySelector('[data-error]')?.remove();
    try {
      await api('/api/phone', { action: 'continue', chat: handing });
      sending = false; d.close();
      if (chat?.id === handing) chat.phone = true;
      handChip.classList.add('hidden'); phoneChip.classList.remove('hidden'); phoneChip.focus();
      toast('This chat is on your phone now.');
    } catch (error) {
      sending = false; go.disabled = cancel.disabled = false; go.textContent = 'Continue on phone';
      const said = el('p', { role: 'alert', data: { error: '' } }); said.textContent = 'This chat could not be sent to your phone. ' + error.message;
      d.querySelector('.actions').before(said);
    }
  };
};
setInterval(() => {
  const open = !!(current && chat?.id === current);
  phoneChip.classList.toggle('hidden', !(open && chat.phone === true));
  handChip.classList.toggle('hidden', !(open && chat.phone !== true && chat.phone_ready === true && (chat.messages || []).length > 0));
}, 600);
setInterval(() => { carefulChip.classList.toggle('hidden', !(current && (chat?.id === current && chat?.careful === true || carefulChats.has(current)))); }, 600);

/* ---------- which AI is answering ----------
   While Claude's allowance is used up a stand-in answers, and a request that nothing can answer waits. A small chip says so. */
const clockTime = when => new Date(when * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
const brainChip = el('button', { class: 'nv-careful nv-brain hidden', type: 'button' }, icon('spark') + '<span></span>');
document.querySelector('.topbar')?.append(brainChip);
let brain = null, waitingWas = '';
// One waiting request as it stands now, for its card in the chat: null when it does not wait (any more).
// (ahead: how many requests of the same chat are answered before it)
const aheadOf = w => { const rows = (brain?.waiting || []).filter(x => x.chat === w.chat); return Math.max(0, rows.findIndex(x => x.id === w.id)); };
N.waitingOf = rid => { if (!brain) return undefined; const w = (brain.waiting || []).find(x => x.id === rid); return w ? { until: w.until, sure: w.sure !== false, behind: !!w.behind, ahead: aheadOf(w), auto: brain.auto !== false, who: w.who || '', tried: triedOther[w.chat]?.until > Date.now() ? triedOther[w.chat].name : '' } : null; };
N.waitingIn = chatId => (brain?.waiting || []).filter(w => w.chat === chatId).length;
const triedOther = {};         // chat -> the AI its owner picked that could not answer either: { name, until }
N.behindLine = n => n > 1 ? 'Waits behind ' + n + ' earlier requests in its chat' : 'Next, after the earlier request in its chat';
const waitLine = w => w.behind ? N.behindLine(aheadOf(w)) : brain.auto === false ? 'Paused until you continue it' + (w.sure === false ? '' : ' (its limit resets at ' + N.whenText(w.until) + ')') : (w.sure === false ? 'Tries again at about ' : 'Carries on at ') + N.whenText(w.until);
let waitingBox = null;         // the open list of waiting requests: kept true to what waits while it is open
function showBrain(now) {
  brain = now || {};
  const waiting = (brain.waiting || []).length, was = waitingWas;
  waitingWas = JSON.stringify([brain.waiting || [], brain.auto]);
  if (was && was !== waitingWas) N.redrawChat?.();
  if (was !== waitingWas && waitingBox?.isConnected && waitingBox.open) { if (waiting) drawWaiting(waitingBox); else waitingBox.close(); }
  brainChip.classList.toggle('hidden', !waiting);
  if (!waiting) return;
  brainChip.querySelector('span').textContent = waiting + (waiting === 1 ? ' request waiting' : ' requests waiting');
  brainChip.dataset.count = waiting;
  brainChip.dataset.tip = 'Waiting for a usage limit to reset. Click for details.';
}
async function tryNow(chatId) {
  const got = await api('/api/voice', { action: 'resume', chat: chatId || '' });
  notify(got.taken ? 'Carrying on now.' : 'Its limit has not reset yet.' + (brain?.auto === false ? '' : ' JARVIS carries on as soon as it has.'));
}
brainChip.onclick = () => { waitingBox = dialog('<div data-waiting></div>'); drawWaiting(waitingBox); waitingBox.querySelector('[data-ok]')?.focus(); };
// What waits, as it stands this moment. Drawn again whenever that changes, so the list never shows a request that has been
// answered or cancelled meanwhile. (The keyboard starts on Done, not on a Cancel.)
function drawWaiting(d) {
  const waiting = brain?.waiting || [], inside = d.contains(document.activeElement), on = document.activeElement?.dataset || {};
  const set = html => { d.querySelector('[data-waiting]').innerHTML = html; return d; };
  set('<h2>' + (waiting.length === 1 ? 'One request is waiting' : waiting.length + ' requests are waiting') + '</h2><p>' + (brain.auto === false
    ? 'Carrying on by itself is switched off in Settings, so these wait for you.' : 'JARVIS carries on with these by itself, in the order you sent them, also after a restart.') + '</p><ul class="nv-waiting">' +
    waiting.map(w => '<li><span>' + esc(w.text) + '<small>' + esc((w.who ? w.who + ' reached its limit. ' : '') + waitLine(w)) + '</small></span><button class="plain" data-unwait="' + esc(w.id) + '" aria-label="' + esc('Cancel: ' + w.text) + '">Cancel</button></li>').join('') +
    '</ul><div class="actions"><button class="plain" data-models>AI settings</button><button class="plain" data-now>' + (brain.auto === false ? 'Continue' : 'Try now') + '</button><button class="primary" data-ok>Done</button></div>');
  if (inside) (d.querySelector(on.unwait ? '[data-unwait="' + CSS.escape(on.unwait) + '"]' : on.now !== undefined ? '[data-now]' : on.models !== undefined ? '[data-models]' : '[data-ok]') || d.querySelector('[data-ok]')).focus();
  d.querySelector('[data-ok]').onclick = () => d.close();
  d.querySelector('[data-models]').onclick = () => { d.close(); openSettings('models'); };
  d.querySelector('[data-now]').onclick = async () => { try { await tryNow(); } catch (error) { toast(error.message); } d.close(); };
  d.querySelectorAll('[data-unwait]').forEach(b => b.onclick = async () => {
    b.disabled = true;
    try {
      const row = b.closest('li'), near = (row.nextElementSibling || row.previousElementSibling)?.querySelector('button')?.dataset.unwait;
      await api('/api/voice', { action: 'unwait', id: b.dataset.unwait });
      // (the list is drawn again when the service says what waits now; the keyboard goes to the row beside it)
      setTimeout(() => { if (d.open) (near && d.querySelector('[data-unwait="' + CSS.escape(near) + '"]') || d.querySelector('[data-ok]'))?.focus(); }, 400);
      if (current) openChat(current).catch(() => {});
    } catch (error) { b.disabled = false; toast(error.message); }
  });
}
/* Another AI takes over what waits in this chat, now. Only other AIs are offered: never a second account of the one that is
   at its limit (jcc/profiles.py says why). */
async function anotherAI(chatId) {
  const count = (brain?.waiting || []).filter(w => w.chat === chatId).length || 1;
  const d = dialog('<h2>Use another AI now</h2><div data-list aria-live="polite"><p class="small nv-set-wait"><i class="nv-spin"></i>Looking for one that can answer…</p></div><div class="actions"><button class="plain" data-models>AI settings</button><button class="primary" data-ok>Keep waiting</button></div>');
  d.querySelector('[data-ok]').onclick = () => d.close();
  d.querySelector('[data-models]').onclick = () => { d.close(); openSettings('models', 'takeover'); };
  const list = d.querySelector('[data-list]'); let items = [];
  try { items = (await api('/api/voice', { action: 'waiting_ais', chat: chatId })).items || []; }
  catch (error) { list.innerHTML = '<p role="alert">' + esc(error.message) + '</p>'; return; }
  if (!d.isConnected) return;
  if (!items.length) { list.innerHTML = '<p>No other AI you have connected can answer right now. Connect one in AI settings, or keep waiting.</p>'; return; }
  list.innerHTML = '<p>It answers ' + (count === 1 ? 'the waiting request' : 'the ' + count + ' waiting requests, in order,') + ' and is sent what was said in this chat.</p><div class="nv-picks">' +
    items.map(x => '<button class="plain" type="button" data-choice="' + esc(x.choice) + '"><b>' + esc(x.name) + '</b>' + (x.weaker ? '<small>Less capable, so the result may not be as good</small>' : '') + '</button>').join('') + '</div>';
  list.querySelector('button').focus();
  list.querySelectorAll('[data-choice]').forEach(b => b.onclick = async () => {
    list.querySelectorAll('button').forEach(x => { x.disabled = true; });
    try { const got = await api('/api/voice', { action: 'switch_waiting', chat: chatId, choice: b.dataset.choice }); d.close(); notify(got.name + ' is carrying on.'); if (current) openChat(current).catch(() => {});
      // (it may not be able to after all: then the request waits as before, and that is said, not left to be noticed)
      setTimeout(() => {
        if (!N.waitingIn(chatId)) return;
        notify(got.name + ' could not answer it just now, so it is still waiting.');
        triedOther[chatId] = { name: got.name, until: Date.now() + 10 * 60 * 1000 }; N.redrawChat?.();      // (the card says so too, for a while)
        if (current === chatId && (!document.activeElement || document.activeElement === document.body)) setTimeout(() => document.querySelector('.nv-waits [data-nv-wait="other"]')?.focus(), 150);
      }, 6000); }
    catch (error) { list.querySelectorAll('button').forEach(x => { x.disabled = false; }); toast(error.message); }
  });
}
N.waitingAction = async (action, id) => {      // the buttons on a reply that is waiting
  const chatId = (brain?.waiting || []).find(w => w.id === id)?.chat || current;
  try {
    if (action === 'now') await tryNow(chatId);
    else if (action === 'other') await anotherAI(chatId);
    else { await api('/api/voice', { action: 'unwait', id }); if (current) openChat(current).catch(() => {}); }
  } catch (error) { toast(error.message); }
};
N.compactChat = async () => {
  if (!current) return toast('Open a conversation first.');
  try { await api('/api/voice', { action: 'compact', chat: current }); notify('Compacting this conversation…'); }
  catch (error) { toast(error.message); }
};
/* The other AI services the owner has connected, for the model pickers. */
let services = [];
/* Research: who does it. Left to JARVIS, it is the service made for research when one is connected, otherwise Claude with
   its web search. Perplexity's choices are depths of research (its "effort levels"). */
const DEPTHS = [['fast', 'Quick', 'One fact or a short summary, in seconds'], ['low', 'Standard', 'Everyday questions that need current information'],
  ['medium', 'Thorough', 'Many sources, over several rounds of searching'], ['high', 'Deep', 'Expert-level and as complete as it can be. Takes minutes.'],
  ['xhigh', 'Agentic', 'Open-ended work that also runs code. Takes long.'], ['ultra', 'Exhaustive', 'The widest search there is. Takes longest and costs most.']];
N.loadServices = () => loadServices();
N.researchChoices = () => {
  const perplexity = services.some(s => s.id === 'perplexity' && s.connected);
  const list = [{ value: 'auto', label: 'Automatic', note: perplexity ? 'Perplexity, thorough. If it cannot, Claude with its web search.' : 'Claude Sonnet, with its web search' }];
  if (perplexity) for (const [id, name, note] of DEPTHS) list.push({ value: 'perplexity:' + id, label: name, note, group: 'Perplexity (charged to your Perplexity account)' });
  for (const [id, name, note] of [['sonnet', 'Claude Sonnet', 'Balanced'], ['opus', 'Claude Opus', 'Stronger reasoning'], ['fable', 'Claude Fable', 'The strongest, and the slowest']])
    list.push({ value: 'claude:' + id, label: name, note, group: 'Claude, with its web search (your Claude plan)' });
  const chosen = options.research && list.some(c => c.value === options.research) ? options.research : 'auto';
  return { chosen, list, perplexity };
};
N.setResearch = async value => { options = { ...options, ...(await api('/api/voice', { action: 'settings', settings: { research: value } })) }; };
let servicesProblem = '', signedBrains = [], claudeOff = false;   // claudeOff: Claude is known to be signed out; signedBrains: AIs that answer through an account signed in to (ChatGPT, through Codex), not a key
async function loadServices(look) {
  try { const got = await api('/api/providers', { action: 'list', look: !!look }); services = got.items; N.ownAI = got.own; if (N.ownAI?.fetching) void N.watchOwnAI?.(); signedBrains = got.accounts || []; claudeOff = got.claude_off === true; servicesProblem = ''; } catch (error) { servicesProblem = error.message || 'The list could not be read.'; }
  fillPicker(); return services;
}
function fillPicker() {
  // The coding jobs' list (#model) holds only what a coding job can use: who answers a message is the model bar's pick.
  const select = $('model'); if (!select) return;
  select.querySelectorAll('optgroup[data-account],optgroup[data-ai]').forEach(group => group.remove());
  N.modelLabel?.();
}
const earlierPicker = window.updateModelPicker; window.updateModelPicker = d => { earlierPicker?.(d); if (Array.isArray(d?.models)) modelNotes = d.models; fillPicker(); };
N.aiChanged = () => loadServices(false);

/* ---------- the model bar: which AI answers in this window, typed and spoken alike ----------
   The button next to the message box (outside Code). A pick is this window's own and is kept on this PC; it never changes
   the default, which is set in Settings, AI models & accounts. Automatic sends no model: the default decides. */
const CLAUDE_PICKS = ['haiku', 'sonnet', 'opus', 'fable'];
const PICK_SHAPE = /^[\w.\/:@\- ]{1,140}$/;
let brainPick = (() => { const kept = String(store.get('jcc-brain', 'auto') || 'auto'); return PICK_SHAPE.test(kept) ? kept : 'auto'; })();
let gptModels = null, gptLoading = null, gptAll = false, resting = {}, brainRead = 0, brainSaving = null;
const serviceModels = {}, serviceOpen = {};      // serviceModels[id]: 'loading', {error}, or the names
const titled = s => s ? s[0].toUpperCase() + s.slice(1) : '';
function brainName(value) {
  if (!value || value === 'auto') return 'Automatic';
  if (CLAUDE_PICKS.includes(value)) return titled(value);
  const at = value.indexOf(':'), service = value.slice(0, at), model = value.slice(at + 1);
  if (service === 'chatgpt') return model === 'default' ? 'ChatGPT' : ((gptModels || []).find(m => m.id === model) || {}).name || modelTitle(model).replace(/^Gpt\b/, 'GPT');
  return modelTitle(model) || service;
}
// A service's model id as a name: "gemini-2.5-flash-lite" is "Gemini 2.5 Flash Lite".
function modelTitle(id) { return String(id || '').split('/').pop().replace(/[-_]+/g, ' ').replace(/\b[a-z]/g, c => c.toUpperCase()); }
const usualBrain = () => String(options.assistant?.model || options.model || 'auto');
N.brainLabel = () => {
  const value = brainPick !== 'auto' ? brainPick : usualBrain(), account = N.accountTag?.(value === 'auto' || CLAUDE_PICKS.includes(value) ? 'claude' : value.split(':')[0]) || '';
  const label = (brainPick !== 'auto' ? brainName(brainPick) : usualBrain() !== 'auto' ? 'Auto · ' + brainName(usualBrain()) : 'Auto') + (account ? ' · ' + account : '');
  // ("Auto model": the mode chip beside it also says "Auto". Read out, it stays "Model: Auto".)
  return { label: label === 'Auto' ? 'Auto model' : label, aria: 'Model: ' + label + '. Change model', picked: brainPick !== 'auto' };
};
function restingUntil(value) {
  const at = value.indexOf(':'), keys = CLAUDE_PICKS.includes(value) ? ['claude', 'claude:' + value] : ['api:' + value.slice(0, at), 'api:' + value];
  const until = Math.max(0, ...keys.map(k => Number(resting[k]) || 0));
  return until * 1000 > Date.now() ? until : 0;
}
function loadGptModels() {
  if (gptModels !== null) return Promise.resolve();
  return gptLoading ||= api('/api/providers', { action: 'account_models', id: 'chatgpt' }).then(got => { gptModels = got.models || []; }, () => { gptModels = []; }).then(() => { N.modelLabel?.(); });
}
function brainLabelModels() {
  if (brainPick.startsWith('chatgpt:') && brainPick !== 'chatgpt:default') loadGptModels();
}
function keepBrain(value) {
  value = String(value || 'auto'); brainPick = PICK_SHAPE.test(value) ? value : 'auto';
  store.keep('jcc-brain', brainPick); N.modelLabel?.(); N.drawStatus?.(); brainLabelModels();
}
let brainAsked = null;
async function refreshBrain() {
  const read = ++brainRead;
  // (A pick just made here is saved first: read before it lands, the old pick would come back and undo it.)
  try { await brainSaving; const got = await api('/api/window', { prefs: true }); if (read === brainRead) keepBrain(got.prefs?.['jcc-brain']); } catch {}
}
// The listening window has its own browser profile, so it must read the saved pick.
window.addEventListener('focus', refreshBrain);
document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshBrain(); });
window.addEventListener('storage', event => { if (event.key === 'jcc-brain') { ++brainRead; keepBrain(event.newValue); } });
brainLabelModels();
function setBrain(value) {
  ++brainRead; brainPick = PICK_SHAPE.test(value) ? value : 'auto'; brainSaving = store.set('jcc-brain', brainPick); N.modelLabel?.(); N.drawStatus?.(); brainLabelModels();
  // What comes next is the message, so the keyboard goes to its box: left on the button, the first words typed opened the
  // menu again and picked another AI. (In Talk it goes to Type: Space talks, as the screen says, and Enter opens the box.)
  (voiceMode ? typeB : document.getElementById('message'))?.focus();
}
// The models of a service shown by name: its usual one first, then the others worth knowing, each with a few words on it.
const namedModels = s => {
  const picks = s.picks || [], usual = picks.find(p => p.model === s.model);
  return [{ model: s.model, note: usual ? usual.note : 'Its usual model.' }, ...picks.filter(p => p.model !== s.model)];
};
// "/model" opens the menu; "/model opus", "/model chatgpt", "/model gemini", "/model helium" or "/model auto" picks.
N.pickBrain = words => {
  const want = String(words || '').trim().toLowerCase(); if (!want) return '';
  let value = '';
  if (['auto', 'automatic'].includes(want)) value = 'auto';
  else if (CLAUDE_PICKS.includes(want.replace(/^claude\s+/, ''))) value = want.replace(/^claude\s+/, '');
  else if (/^(chatgpt|gpt|codex)$/.test(want) && signedBrains.some(b => b.id === 'chatgpt')) value = 'chatgpt:default';
  else if ((gptModels || []).some(m => m.id === want || m.name.toLowerCase() === want)) value = 'chatgpt:' + gptModels.find(m => m.id === want || m.name.toLowerCase() === want).id;
  else { const s = services.find(x => x.connected && x.model && x.tools !== false && (x.id === want || x.name.toLowerCase().startsWith(want))); if (s) value = s.id + ':' + s.model; }
  if (!value && want.length > 3) {
    // One of a service's models by its name, or part of it: "helium", "flash lite".
    const plain = words => words.toLowerCase().replace(/[-_\s]+/g, ' ');
    for (const s of services.filter(x => x.connected && x.tools !== false)) {
      const hit = (s.picks || []).find(p => plain(p.model).includes(plain(want))); if (hit) { value = s.id + ':' + hit.model; break; }
    }
  }
  if (!value) throw new Error('There is no model called “' + words.trim() + '” to pick. Type /model to see them.');
  setBrain(value); return brainName(value);
};
const MENU_NOTES = { haiku: 'Fastest. Quick questions and small tasks.', sonnet: 'Balanced. Most everyday work.', opus: 'Stronger. Complex work, slower.',
  fable: 'Most capable. Hardest problems, slowest.' };
N.brainMenu = p => {
  p.classList.add('nv-brains');
  const chatgpt = signedBrains.some(b => b.id === 'chatgpt');
  // Each time it opens, the long lists are folded again, unless the model in use is in one.
  gptAll = false;
  for (const id of Object.keys(serviceOpen)) delete serviceOpen[id];
  const pickedIn = services.find(s => s.id !== 'chatgpt' && brainPick.startsWith(s.id + ':'));
  if (pickedIn && !namedModels(pickedIn).some(m => brainPick === pickedIn.id + ':' + m.model)) serviceOpen[pickedIn.id] = true;
  const filters = {};
  let focusAfter = '';      // a list just unfolded: once it is there, the keyboard goes to its filter, or its first model
  if (chatgpt && gptModels === null) loadGptModels().then(() => { if (p.isConnected) draw(); });
  N.accountRows?.(p, services, draw);
  api('/api/providers', { action: 'resting', chat: current || '' }).then(got => { resting = got.resting || {}; if (p.isConnected) draw(); }, () => {});
  function draw() {
    const was = document.activeElement?.dataset?.brain;
    let moved = false;
    p.replaceChildren();
    const group = (label, id) => { const g = el('div', { role: 'group', 'aria-labelledby': 'nv-brains-' + id }); g.append(el('h5', { id: 'nv-brains-' + id }, esc(label))); p.append(g); return g; };
    const row = (parent, value, label, note = '') => {
      const until = restingUntil(value), on = brainPick === value;
      const b = N.item(parent, label, value === 'auto' ? 'spark' : '', () => setBrain(value), { tick: on, note: until ? 'Resting until ' + clockTime(until) : note });
      b.setAttribute('role', 'menuitemradio'); b.setAttribute('aria-checked', String(on)); b.dataset.brain = value;
      if (until) b.classList.add('nv-resting');
      return b;
    };
    const link = (parent, label, iconName, action, keep = false) => { const b = N.item(parent, label, iconName, action, { keep }); b.dataset.brain = 'link:' + label; return b; };
    const fold = (parent, label, action) => { const b = link(parent, label, 'chev', action, true); b.setAttribute('aria-expanded', 'false'); return b; };
    const waiting = parent => { parent.setAttribute('aria-busy', 'true'); link(parent, 'Loading models\u2026', '', () => {}, true).disabled = true; };
    const usual = usualBrain();
    row(group('Automatic', 'auto'), 'auto', 'Automatic', 'Uses your default: ' + brainName(usual) + '.' + (usual === 'auto' ? ' JARVIS picks a model for each request.' : ''));
    N.accountGroups?.(group, services);          // (only for someone with several accounts of one AI)
    // What can answer comes first: Claude signed out is one line, after the others.
    const noClaude = claudeOff && !CLAUDE_PICKS.includes(brainPick);
    if (!noClaude) { const claude = group('Claude', 'claude'); for (const id of CLAUDE_PICKS) row(claude, id, titled(id), MENU_NOTES[id]); }
    const gpt = group('ChatGPT \u00b7 your plan', 'chatgpt');
    if (!chatgpt) link(gpt, 'Sign in to ChatGPT\u2026', 'keys', () => openSettings('models'));
    else {
      row(gpt, 'chatgpt:default', 'ChatGPT default', 'The model your ChatGPT plan gives.');
      if (gptModels === null) waiting(gpt);
      else {
        const shown = gptAll || gptModels.slice(4).some(m => brainPick === 'chatgpt:' + m.id) ? gptModels : gptModels.slice(0, 4);
        for (const m of shown) row(gpt, 'chatgpt:' + m.id, m.name);
        if (shown.length < gptModels.length) fold(gpt, (gptModels.length - shown.length) + ' more ChatGPT models', () => {
          gptAll = true; draw(); [...p.querySelectorAll('button')].find(b => b.dataset.brain === 'chatgpt:' + gptModels[4].id)?.focus();
        });
      }
    }
    // The services connected with a key, Gemini first. Without a Gemini key, only the way to add one.
    const on = services.filter(s => s.connected && s.model && s.tools !== false).sort((a, b) => (b.id === 'gemini') - (a.id === 'gemini'));
    if (!on.some(s => s.id === 'gemini') && services.some(s => s.id === 'gemini')) link(group('Gemini', 'gemini'), 'Add a Gemini key (free)\u2026', 'keys', () => openSettings('models'));
    for (const s of on) {
      const name = s.name.split(' (')[0], g = group(name, s.id), named = namedModels(s);
      for (const m of named) row(g, s.id + ':' + m.model, modelTitle(m.model), m.note);
      if (!serviceOpen[s.id]) {
        fold(g, 'All ' + name + ' models\u2026', () => { serviceOpen[s.id] = true; focusAfter = s.id; loadModels(s.id); draw(); });
        continue;
      }
      const listed = serviceModels[s.id];
      if (listed === undefined) loadModels(s.id);
      if (listed === undefined || listed === 'loading') {
        waiting(g);
        if (focusAfter === s.id && !moved) { g.querySelector('button')?.focus(); moved = true; }      // (meanwhile on its usual model)
        continue;
      }
      if (listed.error) { link(g, 'The models could not be listed. Try again.', 'retry', () => { loadModels(s.id); draw(); g.isConnected || p.querySelector('[aria-labelledby="nv-brains-' + s.id + '"] button')?.focus(); }, true); continue; }
      const others = listed.filter(m => !named.some(n => n.model === m));
      const filter = others.length > 12 ? el('input', { type: 'search', class: 'nv-brain-filter', placeholder: 'Filter models', 'aria-label': 'Filter ' + name + ' models' }) : null;
      if (filter) g.append(filter);
      const rows = others.map(m => row(g, s.id + ':' + m, modelTitle(m)));
      if (filter) {
        const none = link(g, 'No models match.', '', () => {}, true); none.disabled = true; none.hidden = true;
        const apply = () => {
          const q = filter.value.trim().toLowerCase(); let shown = 0;
          for (const b of rows) { const hit = !q || (b.dataset.brain + ' ' + b.textContent).toLowerCase().includes(q); b.hidden = !hit; shown += hit; }
          none.hidden = shown > 0; filters[s.id] = filter.value;
        };
        filter.value = filters[s.id] || ''; filter.oninput = apply; if (filter.value) apply();
      }
      if (focusAfter === s.id) { focusAfter = ''; (filter || rows[0])?.focus(); moved = true; }
    }
    if (noClaude) link(group('Claude', 'claude'), 'Sign in to Claude (paid plan)\u2026', 'keys', () => openSettings('models'));
    p.append(el('hr'));
    link(p, 'Set the default\u2026', 'gear', () => openSettings('models'));
    link(p, 'Add another AI\u2026', 'plus', () => openSettings('models'));
    // Drawn again (models or limits came in): the keyboard stays on the line it was on, and a menu that opened upwards
    // still ends just above the button.
    if (was && !moved) ([...p.querySelectorAll('button')].find(b => b.dataset.brain === was) || p.querySelector('[aria-checked="true"]'))?.focus({ preventScroll: true });
    const anchor = document.getElementById('nv-model-name')?.closest('button'), r = anchor?.getBoundingClientRect();
    if (r && p.isConnected && p.getBoundingClientRect().top < r.top) p.style.top = Math.max(8, r.top - p.offsetHeight - 8) + 'px';
  }
  function loadModels(id) {
    if (serviceModels[id] === 'loading' || Array.isArray(serviceModels[id])) return;
    serviceModels[id] = 'loading';
    api('/api/providers', { action: 'models', id }).then(got => { serviceModels[id] = Array.isArray(got.models) ? got.models : []; },
      error => { serviceModels[id] = { error: error.message || 'They could not be listed.' }; }).then(() => { if (p.isConnected) draw(); });
  }
  draw();
};

/* ---------- events from the assistant ---------- */
function handle(event) {
  const k = event.k, turn = turns.get(event.id);
  N.capsule?.hear(event);                     // (the small window's own view of what JARVIS is doing: nova-capsule.js)
  if (k === 'card') { N.cards?.hear(event); return; }      // (an answer or an email draft, on its card: nova-cards.js)
  if (k === 'camera') { N.camera?.hear(event); return; }
  if (k === 'app') { N.apps?.hear(event); return; }        // (another app of this PC in a panel: nova-apps.js)
  N.pullup?.hear(event);                      // (the panels it pulls up in Talk: nova-pullup.js)
  // Another window is holding a spoken conversation and this one began a second: it steps back, saying nothing.
  if (k === 'yield') { if (event.w === WINDOW && voiceMode) { dropHeld(); speaker.hush(); stopCapture(); wasSpeaking = false; leave(); } return; }
  if (k === 'phase') { if (MINI && !voiceMode && event.w !== WINDOW && event.kind !== 'mini') mirror(event.phase); return; }
  if (k === 'start') {
    const made = { id: event.id, chat: event.chat, spoken: event.spoken, text: '', said: 0, steps: [] }; turns.set(event.id, made);
    const shown = MINI && !voiceMode && event.spoken;   // a conversation held by the app window, shown here while it is in the background
    if (shown && event.say) capYou.textContent = event.say;
    if (expecting || event.chat === current || shown) { focus = event.id; wordsShow(); heardAt = 0; capMe.textContent = ''; hint(''); body.classList.add('nv-working'); if (voiceMode) setPhase('thinking'); }
  } else if (k === 'saying') {   // a quick action that takes seconds has begun ("Putting on Yesterday."): said by the window whose request it is
    if (expecting && voiceMode && (!event.chat || event.chat === current)) { wordsWait(); capMe.textContent = event.t; if (options.speak) speaker.say(event.t); }
  } else if (k === 'text' && turn) {
    turn.text += event.t; N.liveUpdate?.(turn.id, turn.text);
    if (focus === turn.id) { if (shouldSpeak(turn)) wordsWait(); capMe.textContent = speakable(turn.text).slice(-260); speakProgress(turn, false); }
  } else if (k === 'said' && turn) {   // these words are complete (a reply of one sentence is spoken now, not when the turn has been filed away)
    if (focus === turn.id) speakProgress(turn, true);
  } else if (k === 'lead' && turn) {
    // First a word that the request was heard ("On it."), the moment the AI is taking more than a second. What it then
    // starts on ("Opening Netflix.") is shown, and said only when that word was not said just before it: one thing at a
    // time in the ear. (Only a first step that was really said counts as said: what the AI reports afterwards is then
    // not held back as a repeat of it.)
    const justSaid = !event.ack && turn.ackAt && Date.now() - turn.ackAt < 4000;
    if (event.ack) turn.ackAt = Date.now(); else if (!justSaid) turn.lead = event.t;
    if (focus === turn.id) { if (shouldSpeak(turn) && !justSaid) wordsWait(); capMe.textContent = event.t; if (shouldSpeak(turn) && !justSaid) speaker.say(event.t); }
  } else if (k === 'step' && turn) {
    turn.steps.push(event.t); N.liveUpdate?.(turn.id, undefined, turn.steps);
    if (focus === turn.id) hint(event.t + '…');
  } else if (k === 'confirm') askConfirm(event);
  else if (k === 'asking') { if (MINI && !confirmOpen) askConfirm(event); }           // (the next one, for the card that shows one at a time)
  else if (k === 'confirmed' && confirmOpen?.dataset.id === event.id) { confirmOpen.close(); confirmOpen = null; }
  else if (k === 'careful') carefulChats.add(event.chat);
  else if (k === 'site' && !MINI) N.siteCard?.(event.change);
  else if (k === 'phone_app_pair' && !MINI) N.phoneAppPair?.(event);      // a phone with the JARVIS app showed the code (nova-phone-app.js)
  else if (k === 'phone_app_pair_over' && !MINI) N.phoneAppPairOver?.(event);
  else if (k === 'phone_pair' && !MINI) N.phonePair?.(event);      // a phone typed the right code: the owner says yes here (nova-phone.js)   // a website change: its preview, with Publish and Discard (nova-sites.js)
  else if (k === 'wake') A.unlock();   // "Hey JARVIS" or the Talk shortcut, somewhere on the PC: pickUp() below goes and takes it
  else if (k === 'name') nameHeard(Number(event.at) || Date.now() / 1000);   // its name, heard during this conversation
  // "JARVIS, stop", "go to sleep" or "end session", heard by the helper that listens for the name (it hears them even while
  // JARVIS itself is talking), or the small window's End button. Every window is told; the one holding the conversation acts.
  else if (k === 'ui' && event.all) { if (voiceMode || speaker.active() || leaving) doUi(event.do, '', !!event.spoken); }
  else if (k === 'notice') {
    if (MINI && document.hidden) { if (options.speak && event.say !== false && event.ask) speaker.say(event.text); return; }   // out of sight: said, and Windows shows it
    if (event.ask) api('/api/voice', { action: 'took', id: event.ask }).catch(() => {});   // tell the app it was shown here, so Windows need not show it too
    const due = event.kind === 'reminder' || event.kind === 'timer';
    const seen = event.kind === 'waiting' && event.chat && event.chat === current && !document.hidden && !document.body.classList.contains('nv-voice');      // (the open chat says the same words itself: a second copy would cover them)
    chime('notice'); if (due && N.dueToast) N.dueToast(event.text); else if (!seen) notify(event.text);      // (each timer and reminder stays until it is dismissed: its owner may be looking elsewhere)
    if (due) N.hook?.('reminder');
    if (options.speak && (event.say === undefined ? (voiceMode || speech.settings.wake) : (event.say && voiceMode))) speaker.say(event.text);
    if (event.kind === 'switch' || event.kind === 'waiting' || event.kind === 'resumed') N.aiChanged?.();
  }
  else if (k === 'done' && event.status === 'ignored') {
    // That was not meant for JARVIS (you were talking to someone else): nothing is said, shown or kept, and listening carries on.
    turns.delete(event.id);
    if (focus === event.id) { focus = null; capMe.textContent = ''; body.classList.remove('nv-working'); leftAlone(''); }
    if (event.gone && event.chat === current) { current = ''; localStorage.removeItem('jcc-chat'); lastMessages = ''; renderChat(null); }
    else if (event.chat === current) api('/api/chat?id=' + encodeURIComponent(current)).then(c => { if (c.id === current) { lastMessages = ''; renderChat(c); } }).catch(() => {});
    refresh().catch(() => {});
  }
  else if (k === 'update') upLoad();   // the app found news about an update (jcc/updates.py)
  else if (k === 'vault') N.vaultChanged?.();                       // the notes were brought over, or are kept somewhere else
  else if (k === 'holograms') window.NovaMaker?.heard(event);
  else if (k === 'customise') { options.assistant = { ...options.assistant, name: event.values.name }; window.NovaCustom?.heard(event); }   // how JARVIS looks and talks was changed
  else if (k === 'open_chat') { if (!MINI && event.chat) openChat(event.chat).catch(() => {}); }   // a click on JARVIS's Windows notification
  else if (k === 'done') {
    const mine = focus === event.id;
    // The finished sound, and a toast for another chat (a failure you are listening to has its own sound, below).
    if (!MINI) N.finished?.({ id: event.id, chat: event.chat, status: event.status, seconds: event.seconds, spoken: !!turn?.spoken || (mine && event.status === 'failed') });
    if (turn) { if (!turn.text) turn.text = event.status === 'done' ? event.text : ''; if (mine && event.status !== 'cancelled') speakProgress(turn, true); turns.delete(event.id); }
    if (mine) {
      endJudging(true);                       // (a weighed reply that said nothing: what it was saying carries on)
      lastTurnAt = Date.now();
      if (event.status === 'done') N.hook?.('answer');
      // (what took a while ends with a small sign of life: the hologram flares and the stars ripple)
      if (event.status === 'done' && event.seconds >= 5) { window.NovaCore?.pulse(); window.NovaSpace?.wave(); }
      askedSomething = /\?\s*$/.test((event.text || '').trim());
      if (event.status === 'done') noteNames(speakable(event.text || ''));
      if (!speaker.active() || event.status !== 'done') wordsShow();
      focus = null; capMe.textContent = speakable(event.text).slice(-320); hint(''); body.classList.remove('nv-working');
      if (event.status === 'failed') { hint(event.text); chime('error'); if (shouldSpeak(turn)) speaker.say('Sorry, that did not work.'); }
      if (event.status === 'paused') hint(event.text);   // waiting for an AI to be available again: it was said when it happened
      if (event.status === 'cancelled') { wasSpeaking = false; if (voiceMode && !interrupting && !capture) setPhase('idle'); }   // you pressed Stop: wait to be asked again
      else if (!speaker.active()) { wasSpeaking = false; afterSpeech(); } else setTimeout(settle, 400);
    }
    if (event.chat === current) api('/api/chat?id=' + encodeURIComponent(current)).then(c => { if (c.id === current) { lastMessages = ''; renderChat(c); } }).catch(() => {});
    refresh().catch(() => {});
  }
}
// What was overheard was not for JARVIS: nothing is said or kept, and what it was doing carries on (its voice, if it was
// paused to weigh what was said over it; otherwise listening). `quietHint`: when it was not sure, a silent line on screen
// saying how to ask it, which goes away by itself.
let hintClear = 0;
function leftAlone(quietHint) {
  const weighed = !!judging; endJudging(true);
  capYou.textContent = '';
  notForMe();
  if (quietHint) { clearTimeout(hintClear); hint(quietHint); hintClear = setTimeout(() => { if (capHint.textContent === quietHint) hint(''); }, 6000); }
  if (weighed && speaker.active()) setPhase('speaking');
  else if (voiceMode && options.hands_free && !muted && Date.now() < restBy - 500) listen('command', true); else if (voiceMode) setPhase('idle');
}
// Something was said after "Hey JARVIS", or the Talk shortcut was pressed. The app keeps it until a window comes and takes it,
// so it reaches exactly one window and is never lost to a window that has just been closed.
let pickedUp = false, picking = Promise.resolve(), attendTimer = 0, lastTurnAt = 0;
/* The small window showing a conversation that the app window is holding in the background: its state and its words, no sound. */
function mirror(next) {
  if (!['idle', 'listening', 'thinking', 'speaking'].includes(next)) return;
  body.classList.toggle('nv-listening', next === 'listening'); body.classList.toggle('nv-thinking', next === 'thinking'); body.classList.toggle('nv-speaking', next === 'speaking');
  captions.dataset.phase = next; capState.textContent = { idle: '', listening: 'Listening…', thinking: 'Thinking…', speaking: 'Speaking…' }[next];
  // The hologram reads its state from the window's marks (nova.js coreMood), so nothing is set on it here.
  if (next === 'idle') { capYou.textContent = ''; capMe.textContent = ''; }
}
if (MINI) {
  // Two small buttons: open the app itself, and end the conversation (the window then goes away by itself).
  const bar = el('div', { class: 'nv-mini-bar' });
  const openB = el('button', { class: 'nv-icon', type: 'button', 'aria-label': 'Open JARVIS', data: { tip: 'Open JARVIS' } }, icon('full'));
  const endB = el('button', { class: 'nv-icon', type: 'button', 'aria-label': 'End', data: { tip: 'End this conversation' } }, icon('x'));
  openB.onclick = () => N.capsule?.open();
  // (A conversation shown here may be held by the app window: then that window is told to end it.)
  endB.onclick = () => { if (voiceMode) endSession(false); else api('/api/voice', { action: 'control', what: 'end' }).catch(() => {}); };
  bar.append(openB, endB); body.append(bar);
  const heldHere = () => voiceMode || ['listening', 'thinking', 'speaking'].includes(captions.dataset.phase);
  N.miniParts = { bar, openB, endB, captions, api, icon, el, body, heldHere };
  // It can be put anywhere: taken hold of (not by a button) and moved a little, it follows the pointer until it is let go.
  // The app moves the window itself (see jcc/mini.py), so nothing has to be sent while it moves.
  let grip = null;
  addEventListener('pointerdown', e => { grip = e.button === 0 && !e.target.closest('button,.nv-cap-ask .words') ? [e.clientX, e.clientY] : null; });
  addEventListener('pointermove', e => { if (grip && Math.hypot(e.clientX - grip[0], e.clientY - grip[1]) > 4) { grip = null; api('/api/window', { mini: 'drag' }).catch(() => {}); } });
  addEventListener('pointerup', () => { grip = null; });
}
function pickUp(listenAnyway) {
  picking = picking.then(async () => {
    if (MINI && current && Date.now() - lastTurnAt > 20 * 60000) current = '';   // a new conversation, not yesterday's
    const waiting = await api('/api/voice', { action: 'pending', kind: KIND }).catch(() => ({}));
    if (inSetup()) return heardInSetup();
    if (waiting.text) { pickedUp = true; clearTimeout(attendTimer); A.unlock(); takeSpoken(waiting.text); }
    else if (waiting.attend) {
      // Its name was said and nothing else yet. The tray helper is already recording what comes next (so no word is lost
      // while this window gets ready) and will pass it on; if that never comes, this window listens itself.
      pickedUp = true; A.unlock(); if (!voiceMode) await setVoice(true, true);
      stopCapture(); speaker.hush(); capYou.textContent = ''; hint(''); setPhase('listening');
      clearTimeout(attendTimer); attendTimer = setTimeout(() => { if (voiceMode && !capture && !turns.size && phase === 'listening') { startedByYou = true; listen('command'); } }, 11000);
    }
    else if (waiting.listen || (listenAnyway && !pickedUp)) {
      clearTimeout(attendTimer); startedByYou = true; A.unlock();
      // Its name was said and then nothing: only then does JARVIS speak first. It listens as soon as it has asked.
      if (waiting.nudge && options.speak && !muted) { if (!voiceMode) await setVoice(true, true); stopCapture(); capYou.textContent = ''; hint(''); wantListen = true; speaker.say('Yes?'); }
      else if (!voiceMode) setVoice(true); else if (!capture) listen('command');
    }
  });
  return picking;
}
async function pump() {
  for (;;) {
    try {
      const data = await api('/api/voice/events?since=' + Math.max(0, since) + '&wait=' + (since < 0 ? 0 : 20) + '&w=' + WINDOW + '&kind=' + (window.jarvisShell && !MINI ? 'own' : KIND));
      // After an update from 1.0 the window of then, shown by Chrome or Edge, is still there behind JARVIS's own. (A tab you opened yourself stays.)
      if (data.own_window && LEFT_OVER && !$('message').value.trim()) window.close();
      options = data.settings; knowOptions(); showBrain(data.brain); N.modelLabel?.();
      if (N.lightHint !== options.light_now) { N.lightHint = options.light_now; N.applyLight?.(options.light_now); }
      if (since < 0) { since = data.next; N.capsule?.begin(data.running); if (data.busy) body.classList.add('nv-working'); if (data.confirm) askConfirm(data.confirm); if (data.waiting) pickUp(false); continue; }
      since = data.next; data.events.forEach(handle); if (data.waiting) pickUp(false);
    } catch { await new Promise(resolve => setTimeout(resolve, 2500)); }
  }
}

/* ---------- controls ---------- */
const dictateB = el('button', { class: 'nv-icon', id: 'nv-dictate', type: 'button', 'aria-label': 'Dictate your message', data: { tip: 'Speak your message instead of typing it' } }, icon('mic'));
const voiceB = el('button', { class: 'nv-icon', id: 'nv-voice-toggle', type: 'button', 'aria-label': 'Voice chat with JARVIS', data: { tip: 'Talk with JARVIS out loud', key: 'Ctrl+Space' } }, icon('pulse'));
N.micButton?.replaceWith(dictateB); dictateB.after(voiceB);
dictateB.onclick = () => startDictation().catch(error => { endDictation(); notify(error.message); });
// (Stop was here a moment ago, and a second click was still meant for it.)
let stopWent = 0; new MutationObserver(() => { const on = body.classList.contains('nv-working'); if (!on && stopWent < 0) stopWent = Date.now(); else if (on) stopWent = -1; }).observe(body, { attributes: true, attributeFilter: ['class'] });
voiceB.onclick = e => { if (e.isTrusted && e.detail && Date.now() - stopWent < 600) return; setVoice(!voiceMode); };
talkB.onclick = () => { if (muted) muteB.click(); else toggleTalk(); };
muteB.onclick = () => { setMuted(!muted); if (muted) { stopCapture(); setPhase('idle'); } else listen('command'); };
holdB.onclick = () => { N.assistantStop().catch(() => {}); rest(); };
typeB.onclick = () => { rest(); hint(''); $('message').focus(); };
leaveB.onclick = () => setVoice(false);
document.addEventListener('keydown', e => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || '') || document.activeElement?.isContentEditable;
  if ((e.ctrlKey || e.metaKey) && e.code === 'Space') { e.preventDefault(); setVoice(!voiceMode); }
  // (A menu that is open, such as the one that chooses the AI, has the keys to itself.)
  else if (voiceMode && document.querySelector('.nv-pop:not(.out)')) return;
  else if (e.code === 'Space' && voiceMode && !typing && document.activeElement?.id !== 'nv-model' && !document.querySelector('dialog[open]') && !N.pullup?.owns(document.activeElement)) { e.preventDefault(); toggleTalk(); }
  else if (e.key === 'Escape' && voiceMode && !document.querySelector('dialog[open]') && !N.pullup?.escape(speaker.active() || !!turns.size)) { if (speaker.active() || turns.size || capture) holdB.click(); else setVoice(false); }
}, true);

/* ---------- settings ---------- */
// The brains the owner may pick for the assistant: left to JARVIS, one of Claude's models, or a connected AI service.
// Each with what it is good for (jcc/model_notes.py, by way of the model list; these words until that list is read).
let modelNotes = [];
const BRAIN_NOTES = { haiku: 'Claude\u2019s fastest and lightest: quick questions and controlling the PC; the cheapest, weaker on hard problems.',
  sonnet: 'Claude\u2019s balanced all-rounder: most questions and writing; quick, at a moderate cost.',
  opus: 'Very capable Claude: harder questions and careful answers; slower and pricier than Sonnet.',
  fable: 'Claude\u2019s most capable model: the hardest questions and deepest thinking; the slowest and costliest to use.' };
const brainNote = id => (modelNotes.find(m => m.provider === 'claude' && m.model === id) || {}).about || BRAIN_NOTES[id] || '';
const brainChoices = () => [['auto', 'Automatic: the right model for each request (recommended)'],
  ...['haiku', 'sonnet', 'opus', 'fable'].map(id => [id, 'Claude ' + id[0].toUpperCase() + id.slice(1) + ' \u2014 ' + brainNote(id)]),
  ...signedBrains.map(b => [b.id + ':' + b.model, b.name + ' \u2014 your ChatGPT plan, through Codex; no API key']),
  ...services.filter(s => s.connected && s.model && s.tools !== false).flatMap(s => namedModels(s).map((m, i) => {
    const about = i ? m.note : s.model_about; const name = s.name.split(' (')[0], title = modelTitle(m.model);
    return [s.id + ':' + m.model, (title.startsWith(name) ? title : name + ': ' + title) + (about ? ' \u2014 ' + about : '')]; }))];
const row = (label, control, note) => '<label class="nv-field"><span>' + label + (note ? '<small>' + note + '</small>' : '') + '</span>' + control + '</label>';
const check = (id, label, note) => '<label class="assistant-check"><input type="checkbox" id="' + id + '"> <span>' + label + (note ? '<small>' + note + '</small>' : '') + '</span></label>';
const pick = (id, entries) => '<select id="' + id + '">' + entries.map(([value, text]) => '<option value="' + esc(value) + '">' + esc(text) + '</option>').join('') + '</select>';
// The sections of Settings, in groups, and the words each can be found by.
const SECTIONS = [[['connect', 'Connections', 'keys'], ['models', 'AI models & accounts', 'spark'], ['usage', 'Usage', 'clock']],
  [['appearance', 'Make it yours', 'palette'], ['assistant', 'Assistant', 'shield'], ['voice', 'Voice', 'mic'], ['email', 'Email', 'note'], ['people', 'Assistants', 'layers']],
  [['skills', 'Skills', 'box'], ['mods', 'Commands and alerts', 'sliders'], ['updates', 'Updates', 'retry']],
  [['everyday', 'Everyday use', 'gear'], ['memory', 'Chats & memory', 'note'], ['learned', 'Learning', 'thumb'], ['advanced', 'Advanced', 'code']]];
const FINDS = { learned: 'learn learned learning corrections corrected mistakes habits shortcuts improve better smarter remember forget privacy private', everyday: 'startup sign in windows project preferences workspace desktop app', memory: 'notes vault folder obsidian chats import export backup restore memory browser connection history',
  advanced: 'uninstall remove delete getting started setup set up first expert terminal diagnostics developer tools controls', appearance: 'appearance customise customize personalise text font size bigger spacing density compact movement motion animation name rename call greeting manner tone playful formal brief buttons order hide shortcuts keys keyboard sounds chime loudness reset standard default hologram look figure orb theme dark light colour color accent chat view transcript verbose steps detail', connect: 'keys api claude codex groq gemini openai elevenlabs perplexity connect sign in microphone muted helpers', models: 'model ai gpt claude chatgpt codex account sign in log in subscription api key research who answers fast usage limit runs out when an ai runs out order takes over stand in switch ai weaker carry on',
  usage: 'allowance tokens cost spend limits left', assistant: 'get everything ready open apps mode permissions ask auto manual plan bypass pc control computer persona name light theme sleep standin resume live mode screen watching reading window speed pace marks steps show esc',
  voice: 'microphone speakers listening speaking answer only my your voice teach recognise recognize other people tv wake word hey jarvis language whisper dictation sound who talking to overheard haiku decides decisions learn learned corrections reset automatic tuned', email: 'mail gmail outlook send', people: 'assistants personas helpers',
  skills: 'skills packs scan install', mods: 'customize done sound notifications finished commands hooks panels status line slash mods', updates: 'version update install restart signed' };
/* What the sections of Settings show, kept from the last time each was read. A section opened again is on screen at once
   with that, and is read again behind it; it is drawn anew only if something changed and nobody has begun to use it.
   After something was pressed in it (coming is false) only a fresh answer will do. */
function sectionReads(gets) {
  const last = new Map(), order = new Map(), asked = new Map();
  const get = name => {
    const turn = (order.get(name) || 0) + 1; order.set(name, turn);
    const asking = Promise.resolve().then(gets[name]).then(data => {
      if (order.get(name) !== turn) return { late: true };           // (asked again since: the newer answer counts)
      last.set(name, data); return { data };
    }).finally(() => { if (asked.get(name) === asking) asked.delete(name); });
    asked.set(name, asking); return asking;
  };
  return {
    last,
    async read(name, { coming, here, used, draw, fail }) {
      const known = coming && last.has(name), old = last.get(name), was = known ? JSON.stringify(old) : '';
      if (known) draw(old);
      let got; try { got = await (coming && asked.get(name) || get(name)); } catch (error) { if (!known && here()) fail(error); return; }
      if (got.late || !here() || (known && (used() || JSON.stringify(got.data) === was))) return;
      draw(got.data);
    },
    // The sections most likely to be opened next, one after another, so that they need no wait either.
    async warm(names) { for (const name of names) if (!last.has(name) && !asked.has(name)) await get(name).catch(() => {}); },
  };
}
const READS = sectionReads({
  people: () => api('/api/assistants'), mods: () => api('/api/mods', { action: 'list' }), updates: () => api('/api/updates'), connect: () => api('/api/connections'),
  usage: () => api('/api/usage', { days: 7 }), skills: () => api('/api/skills', { action: 'list' }), email: () => api('/api/mail').catch(() => speech.mail || {}),
});
const LIKELY = ['connect', 'usage', 'updates', 'people', 'mods'];
let voiceList = [], voicesAt = 0;      // the voices of the ElevenLabs account: fetched over the internet, so never waited for with a page
async function loadVoices() {
  if (speech.configured && Date.now() - voicesAt > 60000) { voiceList = (await api('/api/speech/voices')).voices; voicesAt = Date.now(); }
  return speech.configured ? voiceList : [];
}
async function openSettings(tab = 'assistant', within = '') {
  // The sections in a list on the left (with a search), the one chosen on the right.
  const nav = SECTIONS.map(group => group.map(([id, label, glyph]) => '<button type="button" data-tab="' + id + '">' + icon(glyph) + '<span>' + label + '</span></button>').join('')).join('<hr>');
  const d = dialog('<div class="nv-set-head"><h2>Settings</h2><button class="nv-icon" data-close aria-label="Close">' + icon('x') + '</button></div>' +
    '<div class="nv-set-main"><aside class="nv-set-side"><label class="nv-set-search">' + icon('search') + '<input type="search" placeholder="Search" aria-label="Search settings"></label>' +
    '<nav class="nv-set-tabs">' + nav + '</nav><p class="small nv-set-none" role="status" hidden>No setting matches that. Try another word.</p><button type="button" class="nv-set-foot" data-keys>API keys' + icon('arrow') + '</button></aside><section class="nv-set-right"><h3 class="nv-set-title"></h3><div class="nv-set-body"></div></section></div>', 'nv-settings', true);
  const pane = d.querySelector('.nv-set-body'), saved = () => notify('Saved.');
  let coming = '', used = false;      // the tab being opened just now; and whether anything on it has been touched since
  for (const kind of ['pointerdown', 'focusin', 'input']) pane.addEventListener(kind, () => { used = true; });
  const read = (name, draw) => {
    const first = coming === name; coming = '';
    return READS.read(name, { coming: first, here: () => showing === name && pane.isConnected, used: () => used, draw, fail: error => { pane.textContent = error.message; } });
  };
  let showing = '';   // the tab on screen. A tab that was waiting for an answer checks this before it draws, so it never writes over another tab.
  d.querySelector('[data-close]').onclick = () => d.close();
  const plugged = () => { if (pane.isConnected && pane.querySelector('#vs-mic')) voiceTab(); };   // something was plugged in or pulled out: show the new list
  window.addEventListener('nova-devices', plugged); d.addEventListener('close', () => window.removeEventListener('nova-devices', plugged));
  const setSpeech = async values => {
    speechSaves++;
    try { speech = { ...speech, ...(await api('/api/speech', { action: 'settings', settings: values })) }; await A.use(speech.settings.mic || '', speech.settings.speaker || '').catch(() => {}); saved(); micSync(); }
    catch (error) { toast(error.message); }
  };
  const setAssistant = async values => { try { options = { ...options, ...(await api('/api/voice', { action: 'settings', settings: values })) }; saved(); N.modelLabel?.(); } catch (error) { toast(error.message); } };
  const bind = (id, read, write, apply) => { const node = pane.querySelector('#' + id); if (!node) return; if (node.type === 'checkbox') node.checked = !!read; else node.value = read ?? ''; node.onchange = () => apply({ [write]: node.type === 'checkbox' ? node.checked : node.value }); };
  /* Settings, AI models & accounts: the order in which the other AIs take over when one reaches its limit, as its owner
     wants it, and whether a weaker one may carry on without a question. Never another account of the same AI. */
  async function drawTakeover(spot, focus) {
    if (!spot) return;
    let got; try { got = await api('/api/voice', { action: 'takeover' }); } catch { return; }
    if (!spot.isConnected) return;
    const items = got.items || [], save = async (change, focus) => { await setAssistant(change); await drawTakeover(spot, focus); };
    const ABLE = { top: 'Among the most capable', mid: 'An everyday model', fast: 'A quick, lighter model', unknown: 'Strength not known: JARVIS always asks before using it' };
    const row = (a, i) => '<li><span>' + (i + 1) + '. ' + esc(a.name) + '<small>' + [a.here ? 'Runs on this computer' : '', ABLE[a.strength] || ''].filter(Boolean).join(' · ') + '</small></span>' +
      '<button class="plain" type="button" data-up="' + i + '" aria-label="' + esc('Move ' + a.name + ' up') + '"' + (i ? '' : ' disabled') + '>Up</button>' +
      '<button class="plain" type="button" data-down="' + i + '" aria-label="' + esc('Move ' + a.name + ' down') + '"' + (i < items.length - 1 ? '' : ' disabled') + '>Down</button></li>';
    spot.innerHTML = '<h3>When an AI runs out</h3>' +
      (items.length > 1 ? '<p class="small">Who takes over, in this order. This does not change who answers you normally: the AI a request starts with is always tried first, and this list only decides who is next when it has run out. ' +
      'A chat that used a note you keep only on this computer moves only to an AI that runs on this computer.</p>' +
      (got.standin === false ? '<p class="small"><b>The switch above is off</b>, so AIs connected with a key are not used as stand-ins. The order still counts between your Claude and ChatGPT sign-ins.</p>' : '') +
      '<ul class="nv-waiting nv-takeover">' + items.map(row).join('') + '</ul>' +
        (got.own_order ? '<div class="actions"><button class="plain" type="button" data-usual>Use JARVIS’s own order</button></div>' : '')
        : '<p class="small">Connect a second AI below to choose who takes over. With only one, JARVIS waits for its reset and carries on then.</p>') +
      check('mo-weaker', 'Let a weaker AI carry on without asking first', 'Off: when the only AI available is less capable than the one that ran out (a lighter model after a more capable one, as the list above says of each), JARVIS asks whether to switch or wait. On: it switches and says so in the chat. The result may not be as good.');
    const move = (from, to) => { const ids = items.map(a => a.id); ids.splice(to, 0, ids.splice(from, 1)[0]); save({ takeover: ids }, ids[to]); };
    spot.querySelectorAll('[data-up]').forEach(b => b.onclick = () => move(+b.dataset.up, +b.dataset.up - 1));
    spot.querySelectorAll('[data-down]').forEach(b => b.onclick = () => move(+b.dataset.down, +b.dataset.down + 1));
    const usual = spot.querySelector('[data-usual]'); if (usual) usual.onclick = () => save({ takeover: [] }, '*');
  if (focus === '*') spot.querySelector('li button:not([disabled])')?.focus();
    if (within === 'takeover' && !spot.dataset.shown) { spot.dataset.shown = '1'; spot.scrollIntoView({ block: 'start' }); spot.querySelector('h3')?.classList.add('nv-found'); }
    const weaker = spot.querySelector('#mo-weaker'); if (weaker) { weaker.checked = !!got.weaker; weaker.onchange = () => setAssistant({ weaker: weaker.checked }); }
    if (focus) { const at = items.findIndex(a => a.id === focus), b = at >= 0 && spot.querySelectorAll('li')[at]?.querySelector('button:not([disabled])'); if (b) b.focus(); }
  }
  // How JARVIS decides whether something it overheard was said to it (jcc/decide.py): read, then saved as each is changed.
  async function decisionRows(where, focusAfter) {
    const $$ = sel => where.querySelector(sel);
    const status = $$('#vs-dec-status'), note = $$('#vs-dec-note'), reset = $$('[data-dec-reset]');
    if (!status) return;
    const ids = ['vs-decider', 'vs-declog', 'vs-dec-tuning', 'vs-dec-answer', 'vs-dec-hint', 'vs-dec-quick'];
    const controls = () => [...ids.map(id => $$('#' + id)), reset].filter(Boolean);
    const card = (deciding, learned) => { const [a, b] = status.querySelectorAll('span'); a.textContent = deciding; b.textContent = learned; };
    controls().forEach(n => { n.disabled = true; });
    card('Checking…', '…'); note.textContent = '';
    let now;
    try { now = await api('/api/voice', { action: 'decider' }); }
    catch {
      if (!where.isConnected) return;
      card('Couldn’t check', '—');
      note.innerHTML = 'JARVIS couldn’t read these settings. <button class="plain" type="button" data-dec-retry>Try again</button>';
      note.querySelector('[data-dec-retry]').onclick = () => decisionRows(where, true);
      return;
    }
    if (!where.isConnected) return;
    const pct = v => Math.round(Number(v) * 100);
    const levelRows = [['vs-dec-answer', 'answer', [['0.6', '60% sure'], ['0.7', '70% sure (usual)'], ['0.8', '80% sure'], ['0.9', '90% sure']]],
      ['vs-dec-hint', 'hint', [['0.3', '30% sure'], ['0.4', '40% sure (usual)'], ['0.5', '50% sure']]],
      ['vs-dec-quick', 'quick', [['0.6', '60% sure'], ['0.7', '70% sure (usual)'], ['0.85', '85% sure']]]];
    const draw = () => {
      // Who decides: Automatic, each connected AI, Off; a saved pick that is no longer connected stays, marked as such.
      const decider = $$('#vs-decider'), options = now.options || [];
      const entries = [['auto', 'Automatic (recommended)'], ...options.map(o => [o.id, o.label]), ['off', 'Off: JARVIS judges for itself']];
      const known = { claude: 'Claude Haiku', chatgpt: 'ChatGPT' }, named = id => known[id] || String(id).replace(/^api:/, '').replace(/^./, c => c.toUpperCase());
      if (!entries.some(([id]) => id === now.backend)) entries.splice(entries.length - 1, 0, [now.backend, named(now.backend) + ' (not connected)']);
      decider.innerHTML = entries.map(([value, text]) => '<option value="' + esc(value) + '">' + esc(text) + '</option>').join('');
      decider.value = now.backend;
      $$('#vs-declog').checked = !!now.log;
      $$('#vs-dec-tuning').value = now.tuning === 'hand' ? 'hand' : 'auto';
      // The levels as they really are: a tuned 0.74 shows as "74% sure (tuned to you)", never as the usual level.
      const tuned = now.tuning !== 'hand' && now.tuned;
      for (const [id, key, usual] of levelRows) {
        const node = $$('#' + id), value = Number(now[key]);
        const list = usual.map(([v, text]) => [v, text]);
        let at = list.findIndex(([v]) => Math.abs(Number(v) - value) < 0.001);
        if (at < 0) { list.push([String(value), pct(value) + '% sure']); list.sort((a, b) => Number(a[0]) - Number(b[0])); at = list.findIndex(([v]) => Number(v) === value); }
        if (tuned && key !== 'quick') list[at] = [list[at][0], pct(value) + '% sure (tuned to you)'];
        node.innerHTML = list.map(([v, text]) => '<option value="' + esc(v) + '">' + esc(text) + '</option>').join('');
        node.value = list[at][0];
      }
      // The card and the one live line under it.
      const n = Number(now.corrections) || 0, picked = entries.find(([id]) => id === now.backend)?.[1] || now.backend;
      const learned = n === 0 ? 'Nothing yet' : 'From ' + n + (n === 1 ? ' correction' : ' corrections') + (now.tuning === 'hand' ? ' · levels set by hand' : now.tuned ? ' · tuned to you' : '');
      let deciding, line;
      if (now.backend === 'off') { deciding = 'JARVIS itself, without an AI'; line = 'JARVIS judges by its own rules on this PC and sends nothing to an AI for this.'; }
      else if (now.none || !now.active) {
        deciding = 'JARVIS itself: only its name';
        line = 'No AI is connected, so JARVIS answers only when you say its name. Connect one under Connections and it will also answer when it’s fairly sure you meant it.' + (n > 0 ? ' Your corrections are kept for then.' : '');
      } else {
        deciding = now.backend !== 'auto' && now.active.id !== now.backend ? now.active.label + ' (' + picked.replace(/ \(not connected\)$/, '') + ' isn’t available)' : now.active.label;
        line = !now.log ? (n === 0 ? 'The record below is off, so JARVIS isn’t learning from corrections. Turn it on and it learns each time you correct it.'
            : 'The record below is off, so JARVIS isn’t learning from new corrections. It still shows the AI your similar past ones.')
          : n === 0 ? 'When JARVIS gets one wrong, say “that wasn’t for you” or “I was talking to you”, press Not for you on the reply, or answer when it asks “Was that for me?”. It learns from each correction.'
          : now.tuning === 'hand' ? 'JARVIS shows the AI your similar past corrections. ' + (document.body.classList.contains('everyday') ? 'The levels are set by hand' : 'The levels under Advanced are set by hand') + ', so it isn’t tuning them.'
          : now.tuned ? 'JARVIS shows the AI your similar past corrections, and has tuned how sure it must be to you. It never answers below 60% sure.'
          : n < 100 ? 'JARVIS shows the AI a few of your past corrections that resemble what it just heard. From 100, it also tunes how sure it must be to you.'
          : 'JARVIS shows the AI your similar past corrections. It changes how sure it must be only when that proves at least as good on your own corrections; so far the usual levels do best.';
      }
      card(deciding, learned); note.textContent = line;
      controls().forEach(node => { node.disabled = false; });
      reset.textContent = 'Reset what it learned'; reset.disabled = !(n > 0 || now.tuned);
    };
    const save = async (values, done = 'Saved.') => {
      try { now = await api('/api/voice', { action: 'decider', settings: values }); if (!where.isConnected) return; draw(); notify(done); } catch (error) { toast(error.message); }
    };
    $$('#vs-decider').onchange = e => save({ backend: e.target.value });
    $$('#vs-declog').onchange = e => save({ log: e.target.checked });
    $$('#vs-dec-tuning').onchange = e => save({ tuning: e.target.value });
    for (const [id, key] of levelRows) {
      // A level changed by hand: all three are kept exactly as shown, and set by hand from now on.
      $$('#' + id).onchange = () => {
        const values = { tuning: 'hand' }; for (const [other, k] of levelRows) values[k] = Number($$('#' + other).value);
        save(values, 'Saved. JARVIS keeps these levels as you set them.');
      };
    }
    reset.onclick = async () => {
      const n = Number(now.corrections) || 0;
      const ok = await N.confirmBox({ title: 'Reset what JARVIS learned?', text: 'It forgets ' + (n === 0 ? 'the levels it tuned to you' : (n === 1 ? 'your 1 correction' : 'your ' + n + ' corrections') + ' and the levels it tuned to you') +
        ', and starts learning afresh. The 30-day record of its decisions is not touched. This cannot be undone.', ok: 'Reset', danger: true });
      if (!ok) return;
      reset.disabled = true; reset.textContent = 'Resetting…';
      try { now = await api('/api/voice', { action: 'decider', reset: true }); }
      catch (error) { toast(error.message); reset.disabled = false; reset.textContent = 'Reset what it learned'; reset.focus(); return; }
      if (!where.isConnected) return;
      draw(); notify('Forgotten. JARVIS starts learning afresh.'); note.focus();
    };
    draw();
    if (focusAfter) $$('#vs-decider')?.focus();
  }

  /* "Your voice": the switch, what has been learned, and teaching it. (jcc/voiceprint.py) */
  function mineRows(pane, setSpeech, wrong = '') {      // (wrong: why teaching could not go on)
    const box = pane.querySelector('#vs-me'), on = pane.querySelector('#vs-mine'), me = speech.me || {}, fits = engine() === 'whisper' && !!E;
    const day = /^\d{4}-\d\d-\d\d$/.test(me.learned || '') ? new Date(me.learned + 'T12:00').toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' }) : '';
    const redraw = (focus, why) => { mineRows(pane, setSpeech, why); (pane.querySelector(focus) || pane.querySelector('#vs-mine:not(:disabled)') || pane.querySelector('#vs-listen'))?.focus(); };
    on.checked = !!speech.settings.my_voice && !!me.learned; on.disabled = !fits && !me.learned;
    const learned = 'JARVIS learned your voice' + (day ? ' on ' + esc(day) : '') + '. What it learned is kept only on this computer', now = { eleven: 'ElevenLabs live', browser: 'the listening built into this window' }[engine()];
    box.innerHTML = '<div class="nv-own small"><span>' + (!fits ? '<b>' + (on.checked ? 'Not working at the moment: JARVIS answers everyone.' : 'Can’t be used at the moment.') + '</b> ' + (now ? 'JARVIS is hearing you through ' + now + ', which can’t tell voices apart. ' : '') +
        ((speech.settings.listen || 'auto') === 'auto' ? 'This works once JARVIS’s own listening is ready on this computer, or with a free Groq key.' : 'Choose “Automatic” under “How JARVIS hears you”.') + (me.learned ? ' ' + learned + '.' : '')
      : me.learned ? learned + ', and the sentences you said were not kept. If you change your microphone, let it learn again.'
      : 'JARVIS hasn’t learned your voice yet. You say ' + SAY.length + ' short sentences, which takes about half a minute. What it learns stays on this computer, and the sentences aren’t kept.') + '</span>' +
      '<span class="nv-me-do">' + (fits ? '<button class="plain" type="button" data-teach>' + (me.learned ? 'Learn again' : 'Learn my voice') + '</button>' : '') + (me.learned ? '<button class="plain" type="button" data-unlearn>Delete</button>' : '') + '</span></div>' + (wrong ? '<p class="small nv-me-wrong" role="alert">' + esc(wrong) + '</p>' : '');
    on.onchange = async () => {
      if (on.checked && !speech.me?.learned) { on.checked = false; return teach(true); }
      await setSpeech({ my_voice: on.checked }); await loadSpeech(); if (box.isConnected) redraw('#vs-mine');
    };
    const go = box.querySelector('[data-teach]'); if (go) go.onclick = () => teach(!speech.me?.learned || !!speech.settings.my_voice);
    const drop = box.querySelector('[data-unlearn]');
    if (drop) drop.onclick = async () => {
      if (!await N.confirmBox({ title: 'Delete what JARVIS learned about your voice?', text: 'JARVIS answers everyone again. You can teach it your voice again at any time.', ok: 'Delete', danger: true })) return drop.focus();
      try { speech = { ...speech, ...(await api('/api/speech', { action: 'voice-forget' })) }; E.whose.fresh(); await loadSpeech(); notify('Deleted. JARVIS answers everyone again.'); } catch (error) { toast(error.message); }
      if (box.isConnected) redraw('[data-teach]');
    };
    function teach(thenOn) {      // thenOn: the switch is on once it knows the voice
      if (teaching) return;
      let at = 0, sum = null, odd = 0, feed = null, busy = false, over = false, timer = 0;
      box.innerHTML = '<div class="nv-teach" role="group" aria-label="Teaching JARVIS your voice"><p class="small" data-count></p><p class="nv-teach-say" tabindex="-1" data-say></p>' +
        '<div class="nv-meter" aria-hidden="true"><i></i></div><div class="nv-teach-foot"><p class="small" role="status" data-now></p><button class="plain" type="button" data-stop>Cancel</button></div></div>';
      const $t = name => box.querySelector('[data-' + name + ']'), now = text => { const p = $t('now'); if (p && p.textContent !== text) p.textContent = text; }, bar = box.querySelector('.nv-meter i');
      const show = () => { $t('count').textContent = 'Say this the way you usually talk. Sentence ' + (at + 1) + ' of ' + SAY.length; $t('say').textContent = '“' + SAY[at] + '”'; };
      const stop = (focus, why) => {
        if (over) return; over = true; clearInterval(timer); teaching = null; E.whose.learn(false); micSync(); earsSync();
        if (box.isConnected && $t('stop')) redraw(focus || '[data-teach]', why);
      };
      let heardAt = 0; const listening = () => { heardAt = Date.now(); if (!over && !busy) now('Listening…'); };
      const noMic = why => stop('', why || 'The microphone stopped. Check that it is plugged in, then try again.');
      $t('stop').onclick = () => stop();
      const said = async sound => {
        if (over || busy) return; busy = true; now('Checking…');
        const { voice, seconds, error } = await E.whose.voiceIn(sound); busy = false;
        if (over) return;
        if (error) { return stop('', 'This computer could not tell voices apart just now. Please try again.'); }
        if (!voice || seconds < 1.2) return now('That was too short or too quiet. Please say the whole sentence again.');
        const length = sum && Math.sqrt(E.whose.alike(sum, sum));
        if (sum && E.whose.alike(sum, voice) / length < 0.25) {      // (the same person fell below this once in 200 times, someone else nine times in ten)
          if (++odd < 3) return now('That sounded different from before, or there was other sound. Please say it once more.');
          at = odd = 0; sum = null; show(); return now('Those didn’t sound alike, so let’s start again. A quieter place helps.');
        }
        odd = 0; sum = sum ? sum.map((x, i) => x + voice[i]) : voice;
        if (++at < SAY.length) { show(); $t('say').focus(); return now('Got it. Now the next one.'); }
        busy = true; now('Saving…');
        try {
          speech.me = (await api('/api/speech', { action: 'voice-learned', print: Array.from(sum) })).me; E.whose.fresh();
          if (thenOn) speech = { ...speech, ...(await api('/api/speech', { action: 'settings', settings: { my_voice: true } })) };
          await loadSpeech(); notify(thenOn ? 'JARVIS knows your voice, and now answers only you.' : 'JARVIS learned your voice again.'); stop('#vs-mine');
        } catch (error) { toast(error.message); stop(); }
      };
      speaker.hush(); A.unlock(); stopCapture(); if (voiceMode) setPhase('idle');
      teaching = (frame, loud, real) => { if (!box.isConnected || !$t('stop')) return stop(); feed?.(frame, loud, real); };
      $t('count').textContent = 'JARVIS is about to learn your voice.'; $t('say').textContent = 'Just a moment…'; $t('say').focus(); now('Getting ready…');
      E.whose.learn(true); earsSync(); let opened = false;
      A.micStart().then(() => { opened = true; micSync(); }, error => { if (!over) noMic(error.message); });
      timer = setInterval(() => {
        if (!box.isConnected || !$t('stop')) return stop();
        if (!feed) {
          const parts = ['hear', 'whose'].map(p => E.status()?.[p]).filter(Boolean), wrong = parts.find(p => p.fetching?.error), coming = parts.filter(p => p.fetching && !p.fetching.error);
          if (E.whose.can() && opened && A.micOn) { heardAt = Date.now(); feed = E.detector({ kind: 'dictate', ears: { waitMs: 700, capMs: 1100, minMs: 400 }, onStart: listening, onEnd: said, onDrop: listening }); show(); $t('say').focus(); return now('Listening…'); }
          if (wrong) { return stop('', 'What JARVIS needs for this could not be downloaded. Check the internet connection, then try again.'); }
          if (coming.length) now('Downloading what this needs, once: ' + Math.floor(100 * coming.reduce((n, p) => n + p.fetching.done, 0) / Math.max(1, coming.reduce((n, p) => n + p.fetching.total, 0))) + '% done…');
          return;
        }
        if (!A.micOn) return noMic('');
        if (!busy && Date.now() - heardAt > 12000) now('I can’t hear anything. Say it a little louder, or choose another one under “Microphone and speakers”.');
        if (bar.isConnected) bar.style.width = Math.min(100, Math.round(Math.sqrt(A.micLevel) * 260)) + '%';
      }, 80);
    }
  }

  // How JARVIS's own voice stands on this computer: here, on its way, or not reachable.
  function ownRow() {
    const own = speech.own, now = own.fetching;
    return '<div class="small nv-own" id="vs-own" role="status">' + (own.ready ? '<span>Ready.' + (speech.settings.speak === 'jarvis' ? '' : ' Automatic uses JARVIS’s own voice for English, and a voice from this computer for other languages.') + '</span>'
      : now?.error ? '<span>It could not be downloaded. JARVIS uses another voice and tries again later.</span><button class="plain" type="button" data-own-again>Try again</button>'
      : now ? '<span>Downloading, ' + Math.floor(100 * now.done / Math.max(1, now.total)) + '% done. JARVIS uses another voice until then.</span>'
      : '<span>A one-time download of about ' + Math.round(own.size / 1e6) + ' MB. JARVIS uses another voice until then.</span><button class="plain" type="button" data-own-again>Download now</button>') + '</div>';
  }
  window.addEventListener('nova-own-voice', function told() {      // (only this line is redrawn, so nothing being chosen is lost)
    if (!pane.isConnected) return window.removeEventListener('nova-own-voice', told);
    const line = showing === 'voice' && pane.querySelector('#vs-own'); if (!line) return;
    if (speech.own.ready && !/^Ready/.test(line.textContent)) return void voiceTab();
    line.outerHTML = ownRow();
    const again = pane.querySelector('[data-own-again]'); if (again) again.onclick = async () => { again.disabled = true; await ownFetch(); voiceTab(); };
  });
  async function voiceTab() {
    await speechRead;                  // (only in the first moments after JARVIS opened)
    const s = speech.settings, listenNames = { whisper: speech.whisper_label || 'Whisper', eleven: 'ElevenLabs live transcription', browser: 'the listening built into this window' };
    // Which voice speaks: ElevenLabs, JARVIS's own, or one of the window's.
    const using = speech.speak === 'eleven' ? 'eleven' : ownWanted() && speech.own?.available ? 'own' : 'window';
    if (using === 'window') await window.speechSynthesis?.look?.();
    const browserVoices = (window.speechSynthesis ? speechSynthesis.getVoices() : []).filter(v => v.lang.toLowerCase().startsWith((navigator.language || 'en').split('-')[0].toLowerCase()));
    let voices = speech.configured ? voiceList : [];      // (fetched over the internet: put into the list below when they come)
    const usage = speech.usage ? (speech.usage.plan ? speech.usage.plan[0].toUpperCase() + speech.usage.plan.slice(1) + ' plan · ' : '') + speech.usage.percent + '% of this month’s allowance used' : 'Connected';
    // Microphones and speakers, by the names Windows gives them. The Windows default comes first and is the default.
    const sound = await A.devices().catch(() => ({ mics: [], speakers: [], named: false }));
    if (showing !== 'voice') return;
    const choices = (list, chosen, usual) => [['', 'Windows default' + (usual ? ' — ' + usual : '')], ...list.map(d => [d.name, d.name]),
      ...(chosen && !list.some(d => d.name === chosen) ? [[chosen, chosen + ' (not connected: using the Windows default)']] : [])];
    const soundRows = '<h3>Microphone and speakers</h3>' +
      row('Microphone', pick('vs-mic', choices(sound.mics, s.mic, sound.defaultMic)), 'Used for voice chat, dictation and “Hey JARVIS”') +
      (speech.mic_muted ? '<p class="small nv-muted-mic"><b>Windows has this microphone muted</b>, so JARVIS hears nothing. ' +
        '<button class="plain" type="button" data-unmute>' + icon('mic') + 'Unmute</button></p>' : '') +
      row('Speakers', pick('vs-speaker', choices(sound.speakers, s.speaker, sound.defaultSpeaker)), 'Where JARVIS speaks and plays its sounds') +
      '<div class="nv-sound"><button class="plain" type="button" data-mic-test>' + icon('mic') + 'Test the microphone</button><div class="nv-meter hidden" aria-hidden="true"><i></i></div>' +
      '<button class="plain" type="button" data-speaker-test>' + icon('speak') + 'Test the speakers</button></div>' +
      (sound.named ? '' : '<p class="small">Device names appear once JARVIS has been allowed to use the microphone. Press “Test the microphone” to allow it.</p>') +
      // (Telling you from a film in the room needs the untouched listener, which the browser gives for the Windows default microphone only.)
      ((A.micOn && !A.truly) || (s.mic && sound.defaultMic && s.mic !== sound.defaultMic) ? '<p class="small">With a film or music playing in the room, JARVIS tells your voice from it by how near you are. That works with the microphone Windows uses by default. With this one, start with “' +
        esc(options.assistant?.name || 'JARVIS') + '” while something is playing.</p>' : '');
    const SPEED = row('Speed', pick('vs-speed', [['0.85', 'Slower'], ['1', 'Normal'], ['1.1', 'A little faster'], ['1.2', 'Fastest']]));
    pane.innerHTML = '<div class="nv-status"><div><b>Listening</b><span data-listening>' + esc(listenNames[engine()] || 'not available') + '</span></div><div><b>Speaking</b><span>' +
      (speech.speak === 'eleven' ? 'ElevenLabs' + (s.voice_name ? ' · ' + esc(s.voice_name) : '') : ownReady() ? 'JARVIS’s own voice, made on this computer' : A.speakerChosen ? 'Windows’ own voice, on your chosen speakers' : 'the voice built into this window') + '</span></div><button class="plain" data-test>' + icon('speak') + 'Test both</button></div><div class="nv-test hidden"></div>' +
      soundRows + '<h3>Listening</h3>' +
      row('How JARVIS hears you', pick('vs-listen', [['auto', 'Automatic (best available)'], ['whisper', 'Whisper' + (speech.whisper ? '' : ' (needs a free Groq key)')], ['eleven', 'ElevenLabs live' + (speech.configured ? '' : ' (needs your key)')], ['browser', 'Built in (no key needed)']])) +
      row('The language you speak', pick('vs-language', Object.entries(speech.languages || { en: 'English' }))) +
      row('Names and unusual words', '<input id="vs-words" maxlength="300" placeholder="For example: Asha, Jaipur, Zerodha">', 'Helps JARVIS spell them correctly') +
      '<h3>Your voice</h3>' + check('vs-mine', 'Answer only my voice', 'JARVIS learns how you sound, and then leaves alone most of what other people, a TV or a video say. It’s a filter, not a lock: a voice like yours or a very short sentence can still get through, and anyone can say “stop”. If it ever misses you, press Space in Talk and say it again.') +
      '<div class="nv-me" id="vs-me"></div>' +
      '<h3>Speaking</h3>' + check('vs-speak', 'Speak replies out loud in voice chat') +
      check('vs-duck', 'Lower other sounds while you talk to JARVIS', 'After “Hey JARVIS” and while JARVIS listens, a film or music playing on this PC gets quieter, and goes back to normal as soon as JARVIS thinks, works or speaks. Its own voice is never lowered.') +
      row('Voice', pick('vs-engine', [['auto', 'Automatic (recommended)'], ...(speech.own?.available ? [['jarvis', 'JARVIS’s own voice']] : []),
        ...(speech.configured ? [['eleven', 'ElevenLabs']] : []), ['browser', /Mac/.test(navigator.platform) ? 'A Mac voice' : /Win/i.test(navigator.platform) ? 'A Windows or Edge voice' : 'A browser voice']]),
        speech.own?.available ? 'JARVIS’s own voice is made on this computer: it is free, works without internet, and speaks English.' : '') +
      (using === 'own' ? ownRow() + SPEED : using === 'eleven'
        ? row('ElevenLabs voice', pick('vs-voice', [...(s.voice_id && !voices.some(v => v.id === s.voice_id) ? [[s.voice_id, s.voice_name || 'Your chosen voice']] : []), ...voices.map(v => [v.id, v.name + (v.about ? ' — ' + v.about : '')])])) +
          row('Or paste a voice ID', '<input id="vs-voiceid" maxlength="40" spellcheck="false" placeholder="From a voice’s page in ElevenLabs">', 'For a voice that is not in the list') + row('Style', pick('vs-model', Object.entries(speech.models || {}))) +
          SPEED
        : A.speakerChosen
        ? '<p class="small">On chosen speakers JARVIS speaks with Windows’ own voice. The more natural voices built into this window can only play on the Windows default; an ElevenLabs voice plays on any speakers.</p>' +
          SPEED
        : row('Which one', pick('vs-bvoice', browserVoices.map(v => [v.name, v.name.replace(/Microsoft | Online \(Natural\)/g, '') + (/natural/i.test(v.name) ? ' · natural' : '')]))) +
          row('Speed', pick('vs-brate', [['0.9', 'Slower'], ['1.05', 'Normal'], ['1.2', 'Faster'], ['1.4', 'Fastest']]))) +
      '<h3>Conversation</h3>' + check('vs-hands', 'Keep listening after each reply', 'A natural back-and-forth. Switch off to tap the microphone each time.') +
      row('Go to sleep after', pick('vs-sleep', [['1', '1 minute'], ['5', '5 minutes'], ['15', '15 minutes'], ['30', '30 minutes'], ['60', '1 hour'], ['0', 'Never: only when I say “go to sleep”']]),
        'With nothing being done and nothing new asked. “Hey JARVIS” wakes it again.') +
      '<p class="small">Say <b>stop</b> to end what JARVIS is doing or saying, <b>go to sleep</b> to make it wait for its name, and <b>end session</b> to leave voice chat. ' +
      'While a video, a film or music is playing on this PC, JARVIS ignores that sound and only takes what you say to it by name.</p>' +
      check('vs-barge', 'Let me interrupt by talking', 'JARVIS falls silent the moment you start, and “stop” ends what it is saying. While it speaks or works, saying its name or a correction (“no, I meant…”) takes the new request at once. If it isn’t sure you meant it, it pauses, asks “Was that for me?” and listens for a few seconds: say yes and it does what you said; say no, or nothing, and it carries on where it paused. Use headphones if it cuts itself off.') +
      check('vs-wake', 'Wake word: say “Hey JARVIS” while JARVIS is open', (speech.shortcuts && speech.shortcuts.wake_problem ? esc(speech.shortcuts.wake_problem) + ' ' : speech.shortcuts && speech.shortcuts.wake ? 'Listening now' + (speech.shortcuts.wake_mic ? ' on ' + esc(speech.shortcuts.wake_mic) : '') + '. ' :
        E?.wakes() ? 'Listening now. ' : E?.elsewhere() ? 'Another JARVIS window is listening. ' :
        E?.fetching().length ? 'Getting ready to listen (a one-time download of about 30 MB)… ' : '') +
        'While a JARVIS window is open, even minimised, JARVIS listens for its name on this PC, and nothing you say is sent anywhere until it hears it. Close JARVIS and the microphone is off; the Talk and Dictate shortcuts still work and use it only while you use them. Without a Groq or OpenAI key, what you say is also turned into text on this PC (a one-time download of about 70 MB). Windows shows the microphone as in use while JARVIS listens.') +
      check('vs-sounds', 'Soft sounds when listening starts and stops') +
      '<h3>Who JARVIS is talking to</h3>' +
      row('Who decides', pick('vs-decider', [['auto', 'Automatic (recommended)']]),
        'When you speak without saying its name, JARVIS answers only if it’s fairly sure you were talking to it. To judge that, it sends what it heard, with a few similar lines from the record below, to the AI chosen here. Automatic picks the fastest AI you have connected.') +
      '<div class="nv-status" id="vs-dec-status"><div><b>Deciding now</b><span>Checking…</span></div><div><b>Learned</b><span>…</span></div><button class="plain" type="button" data-dec-reset disabled>Reset what it learned</button></div>' +
      '<p class="small" id="vs-dec-note" role="status" tabindex="-1"></p>' +
      check('vs-declog', 'Keep a record of these decisions on this PC', 'Your corrections are kept on this PC until you press “Reset what it learned”. Everything else it heard is deleted after 30 days. The record itself is never uploaded, but JARVIS learns from it: a few similar past lines go with each question to the AI that decides. With this off, JARVIS stops keeping new lines and corrections.') +
      '<details class="nv-adv"><summary>Advanced</summary>' +
      row('These levels', pick('vs-dec-tuning', [['auto', 'Automatic (recommended)'], ['hand', 'Set by hand']]), 'Automatic uses the usual levels until JARVIS has 100 of your corrections, then tunes them to you. It never answers below 60% sure.') +
      row('Answer when it’s at least', pick('vs-dec-answer', [['0.7', '70% sure (usual)']])) +
      row('Show a silent hint when it’s at least', pick('vs-dec-hint', [['0.4', '40% sure (usual)']]), 'Below this, JARVIS does nothing. From here up to the answer level, it shows a line on screen saying how to ask.') +
      row('Do a quick command when it’s at least', pick('vs-dec-quick', [['0.7', '70% sure (usual)']]), 'Only asked when a short command came with other words or other sound. Clear commands are done at once.') +
      '</details>' +
      '<h3>From anywhere in Windows</h3><div class="nv-keys">' + [['Talk to JARVIS', 'Ctrl+Alt+Space', 'talk'], ['Open the Chat bar', 'Ctrl+Alt+C', 'chat'], ['Dictate into the app you are using', 'Ctrl+Alt+D', 'dictate'], ['Open JARVIS', 'Ctrl+Alt+J', 'open'], ['Stop everything', 'Ctrl+Alt+Backspace', 'stop']]
        .map(([what, usual, name]) => { const now = (speech.shortcuts || {}).keys, off = window.NovaCustom?.values.anywhere[name] === '', missing = now && !now[name] && !off; return '<span>' + what + (off ? '<small> — switched off in Make it yours</small>' : missing ? '<small> — not available: other apps use these shortcuts</small>' : '') + '</span><kbd>' + esc(((now && now[name]) || usual).replace(/\+/g, ' + ')) + '</kbd>'; }).join('') + '</div>' +
      '<h3>ElevenLabs natural voice</h3>' + (speech.configured
        ? '<p class="nv-ok">' + icon('check') + esc(usage) + '</p><div class="actions"><button class="plain" data-forget>Remove key</button></div>'
        : '<p>A paid ElevenLabs plan gives JARVIS a far more natural voice. Create a key at elevenlabs.io (Developers, then API Keys) and paste it here. It is kept in Windows Credential Manager, never in a file or a chat.</p>' +
          '<div class="nv-keyrow"><input id="vs-key" type="password" autocomplete="off" spellcheck="false" placeholder="Paste your ElevenLabs key"><button class="primary" data-key>Connect</button></div>');
    bind('vs-listen', s.listen, 'listen', async values => {      // (what the page says about listening follows the choice at once)
      await setSpeech(values); await loadSpeech(); if (!pane.isConnected || !pane.querySelector('#vs-me')) return;
      pane.querySelector('[data-listening]').textContent = listenNames[engine()] || 'not available'; mineRows(pane, setSpeech);
    }); bind('vs-language', s.language, 'language', async values => { await setSpeech(values); ownSync(); await voiceTab(); pane.querySelector('#vs-language')?.focus(); });      // (JARVIS's own voice speaks English only)
    bind('vs-words', s.words, 'words', setSpeech);
    const setSound = async values => { await setSpeech(values); if (pane.isConnected && pane.querySelector('#vs-mic')) voiceTab(); };   // redraw: the voice rows depend on the speakers
    mineRows(pane, setSpeech);
    bind('vs-mic', s.mic, 'mic', setSound); bind('vs-speaker', s.speaker, 'speaker', setSound);
    const unmute = pane.querySelector('[data-unmute]');
    if (unmute) unmute.onclick = async () => {   // its owner pressed Unmute: Windows unmutes the microphone JARVIS uses
      unmute.disabled = true;
      try {
        const done = await api('/api/speech', { action: 'unmute' });
        speech.mic_muted = !!done.mic_muted;
        notify(done.ok ? 'The microphone is unmuted.' : 'Windows did not unmute the microphone. Unmute it in Windows: Settings, System, Sound, Input.');
      } catch (error) { toast(error.message); }
      voiceTab();
    };
    const meter = pane.querySelector('.nv-meter'), micTest = pane.querySelector('[data-mic-test]');
    micTest.onclick = async () => {   // ten seconds of a moving bar, so you can see that the chosen microphone hears you
      if (meterTimer) return;
      try { await A.micStart(); } catch (error) { return toast(error.message); }
      if (!sound.named) { micSync(); voiceTab(); return; }         // the names are known now: show them
      const borrowed = !routed, stop = borrowed ? A.hear(() => {}) : null, until = Date.now() + 10000;
      meter.classList.remove('hidden'); micTest.lastChild.textContent = 'Speak now…';
      meterTimer = setInterval(() => {
        const bar = meter.firstElementChild; if (bar) bar.style.width = Math.min(100, Math.round(Math.sqrt(A.micLevel) * 260)) + '%';
        if (Date.now() > until || !meter.isConnected) { clearInterval(meterTimer); meterTimer = 0; if (stop) stop(); meter.classList.add('hidden'); if (micTest.isConnected) micTest.lastChild.textContent = 'Test the microphone'; micSync(); }
      }, 60);
    };
    pane.querySelector('[data-speaker-test]').onclick = () => { A.unlock(); speaker.hush(); speaker.retry(); chime('notice'); setTimeout(() => speaker.say('This is how I sound on these speakers.'), 700); };
    bind('vs-speak', options.speak, 'speak', setAssistant); bind('vs-hands', options.hands_free, 'hands_free', setAssistant);
    const sleep = pane.querySelector('#vs-sleep'); if (sleep) { sleep.value = String(options.sleep_minutes ?? 15); sleep.onchange = () => setAssistant({ sleep_minutes: Number(sleep.value) }); }
    bind('vs-barge', s.barge_in, 'barge_in', setSpeech); bind('vs-wake', s.wake, 'wake', setSpeech); bind('vs-sounds', s.sounds, 'sounds', setSpeech);
    decisionRows(pane);
    bind('vs-duck', options.duck !== false && s.duck !== false, 'duck', async values => { await setAssistant(values); await setSpeech(values); });      // (one switch: during a talk, and just after its name)
    bind('vs-model', s.tts_model, 'tts_model', setSpeech);
    const kind = pane.querySelector('#vs-engine');
    // (a voice picked before this list existed is a voice from this computer)
    kind.value = (s.speak || 'auto') === 'auto' && speech.speak !== 'eleven' && speech.own?.available && pickedVoice() ? 'browser' : s.speak || 'auto';
    if (kind.selectedIndex < 0) kind.value = 'auto';
    kind.onchange = async () => {
      if (kind.value === 'auto') store.set('nv-voice-auto', '1');
      speaker.hush(); await setSpeech({ speak: kind.value }); speaker.retry(); ownTriedAt = 0; ownSync(); await voiceTab(); pane.querySelector('#vs-engine')?.focus();
    };
    const again = pane.querySelector('[data-own-again]'); if (again) again.onclick = async () => { again.disabled = true; await ownFetch(); voiceTab(); };
    const speed = pane.querySelector('#vs-speed'); if (speed) { speed.value = String(s.speed); speed.onchange = () => setSpeech({ speed: Number(speed.value) }); }
    const voice = pane.querySelector('#vs-voice'); if (voice) { voice.value = s.voice_id || voices[0]?.id || ''; voice.onchange = () => setSpeech({ voice_id: voice.value, voice_name: voice.selectedOptions[0].textContent.split(' — ')[0] }); }
    if (voice) loadVoices().then(list => {
      if (!voice.isConnected || JSON.stringify(list) === JSON.stringify(voices)) return;
      const chosen = voice.value; voices = list;
      voice.replaceChildren(...[...(s.voice_id && !list.some(v => v.id === s.voice_id) ? [[s.voice_id, s.voice_name || 'Your chosen voice']] : []), ...list.map(v => [v.id, v.name + (v.about ? ' — ' + v.about : '')])].map(([id, label]) => new Option(label, id)));
      voice.value = chosen || s.voice_id || list[0]?.id || '';
    }).catch(error => { if (voice.isConnected) toast(error.message); });
    const pasted = pane.querySelector('#vs-voiceid');
    if (pasted) pasted.onchange = async () => {
      const id = pasted.value.trim(); if (!id) return;
      if (!/^[A-Za-z0-9]{8,40}$/.test(id)) return toast('A voice ID is about twenty letters and numbers, copied from the voice’s page in ElevenLabs.');
      await setSpeech({ voice_id: id, voice_name: voices.find(v => v.id === id)?.name || 'Your chosen voice' }); voiceTab();
    };
    const stays = () => { if (kind.value === 'auto') store.set('nv-voice-auto', '1'); };      // (a voice or speed set while on Automatic does not end it)
    const local = pane.querySelector('#vs-bvoice'); if (local) { local.value = pickVoice()?.name || ''; local.onchange = () => { stays(); store.set('nv-voice-name', local.value); saved(); }; }
    const rate = pane.querySelector('#vs-brate'); if (rate) { rate.value = store.get('nv-voice-rate', '') || '1.05'; rate.onchange = () => { stays(); store.set('nv-voice-rate', rate.value); saved(); }; }
    const connect = pane.querySelector('[data-key]');
    if (connect) connect.onclick = async () => {
      const input = pane.querySelector('#vs-key'); connect.disabled = true; connect.textContent = 'Checking…';
      try { speech = { ...speech, ...(await api('/api/speech', { action: 'key', which: 'elevenlabs', value: input.value })) }; input.value = ''; voicesAt = 0; speaker.retry(); await loadSpeech(); notify('ElevenLabs is connected.'); voiceTab(); }
      catch (error) { toast(error.message); connect.disabled = false; connect.textContent = 'Connect'; }
    };
    const forget = pane.querySelector('[data-forget]');
    if (forget) forget.onclick = async () => { if (!(await N.confirmBox({ title: 'Remove the ElevenLabs key?', text: 'JARVIS will go back to a free voice. You can add the key again at any time.', ok: 'Remove', danger: true }))) return; try { await api('/api/speech', { action: 'forget', which: 'elevenlabs' }); await loadSpeech(); voiceTab(); } catch (error) { toast(error.message); } };
    pane.querySelector('[data-test]').onclick = async e => {
      const button = e.currentTarget, focused = document.activeElement === button;   // (kept: once the event is over the browser no longer says which button it was)
      const out = pane.querySelector('.nv-test'); button.disabled = true; out.classList.remove('hidden'); out.textContent = 'Checking… this takes a few seconds.';
      A.unlock(); speaker.hush(); speaker.retry(); speaker.say('Hello. This is how I sound.');
      const plain = speech.speak !== 'eleven' && !ownReady();   // (a voice from this computer: only the listener can say whether it was heard)
      const usual = 'You should have just heard “Hello. This is how I sound.” in ' + (A.speakerChosen ? 'Windows’ own voice' : pickVoice()?.name || 'the usual voice of this computer') + '.' +
        (speech.own?.fetching && !speech.own.fetching.error && ownWanted() ? ' JARVIS’s own voice is still downloading.' : ''), lines = [];
      try {
        const report = plain && !speech.whisper ? {} : await api('/api/speech', { action: 'test', own: ownReady() });
        if (report.listening) lines.push(report.listening.ok ? 'Listening works: a test sentence was understood in ' + report.listening.seconds + ' seconds.' : 'Listening problem: ' + (report.listening.problem || 'the test sentence was heard as “' + report.listening.heard + '”.'));
        if (report.speaking) lines.push(report.speaking.ok ? (ownReady() ? 'JARVIS’s own voice' : 'The ElevenLabs voice') + ' works: sound started after ' + report.speaking.first_audio_seconds + ' seconds.' : 'Voice problem: ' + report.speaking.problem);
        if (plain) lines.push(usual);
        if (!report.listening && engine()) lines.push('To check listening, press the microphone and say something.');
        out.innerHTML = lines.map(line => '<p>' + esc(line) + '</p>').join('');
      } catch (error) { out.textContent = error.message; }
      button.disabled = false; if (focused) button.focus();
    };
  }
  function assistantTab() {
    pane.innerHTML = '<h3>What JARVIS may do</h3>' + check('as-pc', 'Let JARVIS control this computer', 'Open apps, press buttons, type, run commands and manage files') +
      check('as-marks', 'Show what JARVIS is doing in other apps', 'A line at the bottom of the screen names each step, and a ring marks each click. Pressing Esc twice stops JARVIS whether this is on or off') +
      check('as-live', 'Live mode', 'JARVIS keeps reading the names of the buttons and boxes in the window in front. When you ask for something in that window, they go to the AI you use along with your request, so it can act straight away. Never read: banking, payment, password and sign-in windows, notes you marked private, and password boxes. A “JARVIS Live” sign at the top of the screen shows while it is on') +
      row('Speed in other apps', pick('as-pace', [['follow', 'Easy to follow'], ['balanced', 'Balanced'], ['fast', 'Fastest']]),
        'How quickly JARVIS moves the pointer and types. While you are using the mouse, JARVIS waits and never takes the pointer from you') +
      row('Mode', pick('as-ask', [['sending', 'Auto (recommended)'], ['all', 'Manual'], ['edits', 'Accept edits'], ['plan', 'Plan'], ['bypass', 'Bypass permissions'],
        ...(options.ask === 'risky' ? [['risky', 'Ask before risky things (older setting)']] : [])]),
        'How much JARVIS asks before it acts. Also the chip in the message bar, and Shift+Tab there. You can answer out loud: “yes” or “no”') +
      '<p class="small nv-never">' + SHIELD + '<span>Never done, whatever you choose: typing passwords or card numbers, reading saved passwords, and acting on banking, payment or password-manager windows. In every mode but Bypass permissions, JARVIS asks before paying, sending a message or email, deleting, and commands that install or download something. With Bypass permissions it asks nothing.</span></p>' +
      '<p class="small">Private notes: JARVIS’s own file tools never open them for an AI, and JARVIS refuses a command that names one. Any other command, and the coding agents, run as you and can see what you can see. Keep what no AI may ever reach off this computer.</p>' +
      '<h3>About you</h3><label>Anything JARVIS should always keep in mind<textarea id="as-persona" rows="3" maxlength="1200" placeholder="For example: Call me Sam. Keep answers short. I am learning Python."></textarea></label>' +
      '<p class="small">JARVIS also remembers things you tell it (“remember that…”). They are in the note <b>System / JARVIS Memory</b> (type /notes), where you can read and edit them.</p>' +
      '<h3>This computer</h3>' + row('Get everything ready', '<button class="plain" data-ready>Choose what opens</button>', 'Say “get everything ready” and JARVIS opens the apps you picked, one by one, each in its place') + row('Use less memory', pick('as-light', [['auto', 'Automatic (on for PCs with 8 GB or less)'], ['on', 'On'], ['off', 'Off']]), 'Fewer effects and only one AI kept ready');
    bind('as-pc', options.pc_control, 'pc_control', setAssistant); bind('as-marks', options.marks, 'marks', setAssistant); bind('as-live', options.live, 'live', setAssistant); bind('as-pace', options.pace, 'pace', setAssistant); bind('as-ask', options.ask, 'ask', values => setAssistant(values).then(() => N.permissionsChanged?.()));
    pane.querySelector('[data-ready]').onclick = () => { d.close(); N.readyShow?.('set'); };
    bind('as-persona', options.persona, 'persona', setAssistant); bind('as-light', options.light, 'light', setAssistant);
  }
  const peopleTab = () => read('people', drawPeople);
  function drawPeople(data) {
    pane.innerHTML = '<p>Give JARVIS different roles, each with its own name, instructions and voice. The one in use answers every new message and its name is the wake word.</p><div class="nv-people">' +
      data.items.map(a => '<div class="nv-person' + (a.id === data.active ? ' on' : '') + '"><div><b>' + esc(a.name) + '</b><small>' + esc(a.instructions ? a.instructions.slice(0, 90) : a.id === 'jarvis' ? 'Your everyday assistant' : 'No special instructions') + '</small></div>' +
        (a.id === data.active ? '<span class="nv-tag">In use</span>' : '<button class="plain" data-use="' + esc(a.id) + '">Use</button>') + '<button class="nv-icon" data-edit="' + esc(a.id) + '" aria-label="Edit">' + icon('edit') + '</button></div>').join('') +
      '</div><div class="actions"><button class="primary" data-add>' + icon('plus') + 'New assistant</button></div>';
    pane.querySelectorAll('[data-use]').forEach(b => b.onclick = async () => { try { await api('/api/assistants', { action: 'use', id: b.dataset.use }); saved(); peopleTab(); } catch (error) { toast(error.message); } });
    const edit = async (item) => {
      let voices = voiceList; if (speech.configured && !voicesAt) { pane.innerHTML = WAIT; try { voices = await loadVoices(); } catch {} }
      if (showing !== 'people') return;
      pane.innerHTML = '<h3>' + (item.id ? 'Edit ' + esc(item.name) : 'New assistant') + '</h3>' + row('Name', '<input id="pe-name" maxlength="40" placeholder="For example: Coach">') +
        '<label>What should this assistant be like?<textarea id="pe-text" rows="5" maxlength="2000" placeholder="For example: You are my strict study coach. Keep me on my plan, quiz me, and never let me skip maths."></textarea></label>' +
        row('AI model', pick('pe-model', [['', 'Same as usual'], ...brainChoices().slice(1)])) +
        (voices.length ? row('Voice', pick('pe-voice', [['', 'Same as usual'], ...voices.map(v => [v.id, v.name])])) : '') +
        '<div class="actions">' + (item.id && item.id !== 'jarvis' ? '<button class="plain" data-remove>Remove</button>' : '') + '<button class="plain" data-back>Cancel</button><button class="primary" data-save>Save</button></div>';
      pane.querySelector('#pe-name').value = item.name || ''; pane.querySelector('#pe-text').value = item.instructions || ''; pane.querySelector('#pe-model').value = item.model || '';
      const voice = pane.querySelector('#pe-voice'); if (voice) voice.value = item.voice_id || '';
      pane.querySelector('[data-back]').onclick = () => peopleTab();
      pane.querySelector('[data-save]').onclick = async () => {
        try { await api('/api/assistants', { action: 'save', assistant: { id: item.id || undefined, name: pane.querySelector('#pe-name').value, instructions: pane.querySelector('#pe-text').value, model: pane.querySelector('#pe-model').value,
          voice_id: voice?.value || '', voice_name: voice?.value ? voice.selectedOptions[0].textContent : '', use: !item.id } }); saved(); peopleTab(); } catch (error) { toast(error.message); }
      };
      const remove = pane.querySelector('[data-remove]');
      if (remove) remove.onclick = async () => { if (!(await N.confirmBox({ title: 'Remove ' + item.name + '?', text: 'Its instructions will be deleted. Your chats stay.', ok: 'Remove', danger: true }))) return; try { await api('/api/assistants', { action: 'remove', id: item.id }); peopleTab(); } catch (error) { toast(error.message); } };
    };
    pane.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => edit(data.items.find(a => a.id === b.dataset.edit)));
    pane.querySelector('[data-add]').onclick = () => edit({});
  }
  const emailTab = (note = '', focus = '') => {
    if (!READS.last.has('email') && speech.mail) READS.last.set('email', speech.mail);
    return read('email', mail => drawEmail(mail, note, focus));
  };
  function drawEmail(mail, note, focus) {
    const ol = mail.outlook || null, olOn = !!(ol && ol.on), bypass = options.ask === 'bypass';    // (Bypass: sends are not asked about)
    pane.innerHTML = (mail.connected
      ? '<p class="nv-ok">' + icon('check') + 'Connected as ' + esc(mail.address) + '</p><p>' + (bypass ? 'When you ask JARVIS to send an email, it sends it from this address. Permissions are set to Bypass, so it does not ask you first.' : 'When you ask JARVIS to send an email, it shows you the exact message, waits for your yes, and then sends it from this address.') + '</p><div class="actions"><button class="plain" data-off>Disconnect</button></div>'
      : '<p>Without a connected account, JARVIS writes the message where you write your mail, shows it to you as a draft, and sends it once you say yes.</p>' +
        row('Write my emails in', pick('em-through', [['auto', 'Automatic: Gmail if I use it, otherwise my mail app'], ['gmail', 'Gmail, in my browser'], ['app', 'The mail app on this PC (Outlook, Mail)']]),
          'You can also just say “in Gmail” or “in my mail app”' + (olOn ? '. Outlook is switched on below, so email from your Outlook accounts is sent by Outlook itself' + (bypass ? '.' : ', after your yes.') : '')) +
        '<h3>Or connect an account</h3><p>Then JARVIS sends directly, without opening anything.' + (bypass ? '' : ' It still shows you the exact message and waits for your yes.') + '</p>' +
        row('Your email address', '<input id="em-address" type="email" autocomplete="off" placeholder="you@gmail.com">') + row('Your name', '<input id="em-name" maxlength="60" placeholder="Shown as the sender">') +
        row('App password', '<input id="em-pass" type="password" autocomplete="off" spellcheck="false">', 'Not your normal password') +
        '<details class="nv-how"><summary>How to get an app password</summary><p><b>Gmail:</b> turn on 2-Step Verification in your Google Account, then open myaccount.google.com/apppasswords, create one called JARVIS, and paste the 16 letters here.</p><p><b>Yahoo, iCloud, Zoho:</b> look for “app password” in the account’s security settings.</p><p><b>Outlook, Hotmail and work or school accounts</b> do not take app passwords.' + (ol ? ' Use “Outlook on this PC” below: it needs no password.' : ' JARVIS uses your mail app for those.') + '</p><p>The password is kept in Windows Credential Manager, never in a file or a chat.</p></details>' +
        '<div class="actions"><button class="primary" data-on>Connect</button></div>') + (ol ? outlookSection(ol, bypass) : '');
    const off = pane.querySelector('[data-off]'), on = pane.querySelector('[data-on]');
    if (ol) bindOutlook(note, focus);
    bind('em-through', options.mail || 'auto', 'mail', setAssistant);
    if (off) off.onclick = async () => { try { await api('/api/mail', { action: 'disconnect' }); emailTab(); } catch (error) { toast(error.message); } };
    if (on) on.onclick = async () => {
      on.disabled = true; on.textContent = 'Checking…';
      try { await api('/api/mail', { action: 'connect', address: pane.querySelector('#em-address').value, password: pane.querySelector('#em-pass').value, name: pane.querySelector('#em-name').value }); notify('Email is connected.'); emailTab(); }
      catch (error) { toast(error.message); on.disabled = false; on.textContent = 'Connect'; }
    };
  }
  /* Outlook on this PC (jcc/outlook.py): work and school accounts, through the Outlook app with the account already signed in.
     Only this page switches it on and ticks its accounts; the assistant cannot. */
  const OL_UNAVAILABLE = ['Outlook is not installed on this PC', 'Only the new Outlook is on this PC'];
  function outlookSection(ol, bypass) {
    const card = ol.card || {}, blocked = OL_UNAVAILABLE.includes(card.status), on = !!ol.on, found = ol.found || [], ticked = new Set(ol.accounts || []);
    const head = '<h3>Outlook on this PC</h3><p>For work and school accounts. JARVIS uses classic Outlook on this PC, with the account already signed in there. No password and no admin approval are needed.</p>';
    // (Outlook cannot be used on this PC: what to do instead, and no switch that cannot be switched on)
    if (blocked) return head + '<p class="nv-careful-note">' + SHIELD + '<span><b>' + esc(card.status) + '.</b> ' + esc(card.how_here || card.how || '') + '</span></p>';
    return head +
      '<label class="assistant-check"><input type="checkbox" role="switch" id="em-outlook"' + (on ? ' checked' : '') + '> <span>Let JARVIS use Outlook<small>' +
        (on ? 'JARVIS works through classic Outlook in the background, so you can keep using the new Outlook.' : 'JARVIS does not touch Outlook until you switch it on.') +
        '</small></span></label>' +
      (on && found.length ? '<p>JARVIS may read and send from:</p><div role="group" aria-label="Accounts JARVIS may read and send from">' +
        found.map(a => '<label class="assistant-check"><input type="checkbox" role="switch" data-ol-account="' + esc(a.address) + '"' +
          (ticked.has(a.address) ? ' checked' : '') + '> <span>' + esc(a.address) + (a.name && a.name.toLowerCase() !== a.address ? '<small>' + esc(a.name) + '</small>' : '') + '</span></label>').join('') +
        '</div><p class="small">' + (bypass ? 'Permissions are set to Bypass, so JARVIS sends without asking you first.' : 'JARVIS asks you before every send.') +
        ' It never deletes or moves mail.</p>' : '') +
      (on ? '<div id="em-ol-problem">' + olProblem(card) + '</div>' : '') +
      '<p class="small" id="em-ol-live" role="status" aria-live="polite"></p>' +
      (on ? '<div class="actions"><button class="plain" data-ol-check>Check</button></div>' : '');
  }
  function olProblem(card) {             // (kept current after each change on this page, so it never shows a problem already fixed)
    return card && card.state === 'problem' ? '<p class="nv-careful-note">' + SHIELD + '<span>' + esc(card.status + '. ' + (card.how_here || card.how || '')) + '</span></p>' : '';
  }
  function bindOutlook(note = '', focus = '') {
    const sw = pane.querySelector('#em-outlook'), live = pane.querySelector('#em-ol-live'), say = text => { if (live) live.textContent = text; };
    // After the page is drawn again: keyboard focus back where it was, and the outcome said in the live line (so it is announced).
    if (focus) pane.querySelector(focus)?.focus({ preventScroll: true });
    if (note) setTimeout(() => say(note), 60);
    if (sw) sw.onchange = async () => {
      const want = sw.checked; sw.disabled = true; say(want ? 'Looking in Outlook…' : '');
      try {
        const got = await api('/api/connections', { action: 'outlook', on: want });
        if (got.problem) { sw.checked = false; sw.disabled = false; say(got.problem); return; }
        await emailTab(want ? 'Switched on.' : (got.message || 'Switched off. JARVIS no longer touches Outlook.'), '#em-outlook');
      } catch (error) { sw.checked = !want; sw.disabled = false; say(error.message); }
    };
    for (const box of pane.querySelectorAll('[data-ol-account]')) box.onchange = async () => {
      const accounts = [...pane.querySelectorAll('[data-ol-account]')].filter(b => b.checked).map(b => b.dataset.olAccount);
      try {
        const got = await api('/api/connections', { action: 'outlook', accounts }), problem = pane.querySelector('#em-ol-problem');
        if (problem && got.card) problem.innerHTML = olProblem(got.card);
        say(got.problem || 'Saved.');
      }
      catch (error) { box.checked = !box.checked; say(error.message); }
    };
    const check = pane.querySelector('[data-ol-check]');
    if (check) check.onclick = async () => {
      check.disabled = true; say('Looking in Outlook…');
      try { const got = await api('/api/connections', { action: 'check', id: 'outlook' }); await emailTab(got.status, '[data-ol-check]'); }
      catch (error) { check.disabled = false; say(error.message); }
    };
  }
  /* The skills library: packs of playbooks for the coding agents. Every pack is scanned before it is kept; its owner decides what is switched on. */
  const VERDICT = { SAFE: ['ok', 'Scanned: nothing found'], CAUTION: ['needed', 'Scanned: caution'], DO_NOT_INSTALL: ['problem', 'Scanned: do not install as a whole'] };
  const skillsTab = (open = '') => read('skills', data => drawSkills(data, open));
  function drawSkills(data, open) {
    const adding = data.adding || {}, busy = adding.status === 'working';
    const one = p => {
      const [state, words] = VERDICT[p.verdict.recommendation] || [p.verdict.safe ? 'ok' : 'needed', 'Scanned'];
      const counts = Object.entries(p.counts).filter(([, n]) => n).map(([kind, n]) => n + ' ' + kind + (n === 1 ? '' : 's')).join(', ');
      return '<div class="nv-link nv-pack" data-id="' + esc(p.id) + '" data-state="' + state + '"><span class="nv-dot"></span><div class="nv-link-text"><b>' + esc(p.name) + '</b>' +
        '<small>' + esc(counts) + ' · from ' + esc(p.source) + '</small><span class="nv-link-status">' + esc(words) + ' (risk ' + p.verdict.score + ' of 100, ' + (p.verdict.mode === 'full' ? 'deep scan' : 'quick scan') + ')</span>' +
        '<small>' + p.clean + ' with nothing found, ' + p.flagged + ' flagged' + (p.unscanned ? ', ' + p.unscanned + ' not scanned (kept off)' : '') + '. <b>' + p.on + ' switched on.</b></small>' +
        (p.verdict.complete === false || p.unscanned ? '<small>The scan of this pack did not finish' + (p.unscanned ? ' for ' + p.unscanned + ' of its items' : '') + '. “Scan again” goes through it a part at a time.</small>' : '') + '</div>' +
        '<div class="nv-link-do"><button class="primary" data-clean' + (p.clean ? '' : ' disabled') + '>Switch on the clean ones</button><button class="plain" data-details>Choose</button>' +
        (p.on ? '<button class="plain" data-off>All off</button>' : '') + '<button class="plain" data-rescan' + (busy || !data.scanner ? ' disabled' : '') + '>Scan again</button><button class="plain" data-remove>Remove</button></div></div>';
    };
    pane.innerHTML = '<p>JARVIS comes with skills of its own (writing, essays, web pages, charts, games, security and more). They are used by themselves when a request calls for one, so there is nothing to add or switch on. ' +
      'To keep one of yours, say “make a skill from this” in a chat. Yours are kept under Customize.</p><p>You need nothing more. If you build software, you can also add packs: collections of advice for coding that other people share. A coding job then gets the few that fit. ' +
      'Even a large pack costs next to nothing, as only what fits is read.</p>' +
      (data.scanner ? '' : '<p class="nv-careful-note">' + SHIELD + '<span>SkillSpector is not installed, so nothing can be added: JARVIS never keeps a pack that has not been scanned.</span></p>') +
      '<h3>Add a pack</h3><div class="nv-keyrow"><input id="sk-source" spellcheck="false" placeholder="https://github.com/… or a folder or .zip on this PC"' + (busy ? ' disabled' : '') + '><button class="primary" data-add' + (busy || !data.scanner ? ' disabled' : '') + '>' + (busy ? 'Scanning…' : 'Scan and add') + '</button></div>' +
      '<p class="small">The pack is fetched once and scanned with SkillSpector. It is added switched off; you choose what to use. Nothing in a pack is ever run: hooks and scripts are left out.</p>' +
      (busy ? '<p class="small" role="status"><i class="nv-spin"></i> ' + esc(adding.step || 'Fetching and scanning ' + (adding.source || 'the pack') + '…') +
        ' A large pack is scanned a part at a time and can take up to an hour; you can keep using JARVIS meanwhile.</p>' : '') +
      (adding.status === 'failed' ? '<p class="nv-careful-note">' + SHIELD + '<span>' + esc(adding.error) + '</span></p>' : '') +
      '<h3>Your packs</h3>' + (data.packs.length ? data.packs.map(one).join('') : '<p class="small">None yet.</p>') + '<div class="nv-pack-items"></div>';
    if (busy) setTimeout(() => { if (showing === 'skills' && pane.isConnected) skillsTab(open); }, 2500);
    const add = pane.querySelector('[data-add]'), source = pane.querySelector('#sk-source');
    add.onclick = async () => { if (!source.value.trim()) return source.focus(); try { await api('/api/skills', { action: 'add', source: source.value.trim() }); skillsTab(); } catch (error) { toast(error.message); } };
    source.onkeydown = event => { if (event.key === 'Enter') { event.preventDefault(); add.click(); } };
    const act = async (payload, done) => { try { const got = await api('/api/skills', payload); if (done) notify(done(got)); skillsTab(payload.action === 'remove' ? '' : payload.id); } catch (error) { toast(error.message); } };
    for (const line of pane.querySelectorAll('.nv-pack')) {
      const id = line.dataset.id, pack = data.packs.find(p => p.id === id);
      line.querySelector('[data-clean]').onclick = async () => {
        if (pack.needs_owner && !(await N.confirmBox({ title: 'Use the clean items of ' + pack.name + '?', ok: 'Switch them on',
          text: 'SkillSpector’s verdict on this pack as a whole is “' + pack.verdict.recommendation.replace(/_/g, ' ').toLowerCase() + '” (risk ' + pack.verdict.score + ' of 100), because of the ' + pack.flagged +
            ' flagged items. The ' + pack.clean + ' items in which nothing was found would be switched on; the flagged ones stay off.' }))) return;
        act({ action: 'switch', id, on: true }, got => got.changed + ' switched on.');
      };
      const off = line.querySelector('[data-off]'); if (off) off.onclick = () => act({ action: 'switch', id, on: false }, () => 'All switched off.');
      line.querySelector('[data-rescan]').onclick = async () => {
        if (!(await N.confirmBox({ title: 'Scan ' + pack.name + ' again?', ok: 'Scan again',
          text: 'Every item is scanned afresh with SkillSpector, a part at a time. With hundreds of items that takes up to an hour. What is switched on stays on only if it is still found clean.' }))) return;
        try { await api('/api/skills', { action: 'rescan', id }); skillsTab(); } catch (error) { toast(error.message); }
      };
      line.querySelector('[data-remove]').onclick = async () => { if (await N.confirmBox({ title: 'Remove ' + pack.name + '?', text: 'Its files are removed from JARVIS. You can add it again later.', ok: 'Remove', danger: true })) act({ action: 'remove', id }); };
      line.querySelector('[data-details]').onclick = () => details(id);
    }
    async function details(id) {
      const box = pane.querySelector('.nv-pack-items'); box.innerHTML = '<p class="small nv-set-wait" role="status"><i class="nv-spin"></i>Reading what is in it…</p>';
      let pack; try { pack = await api('/api/skills', { action: 'pack', id }); } catch (error) { box.textContent = error.message; return; }
      const draw = filter => {
        const words = filter.toLowerCase().split(/\s+/).filter(Boolean);
        const rows = pack.items.filter(i => words.every(w => (i.name + ' ' + i.description + ' ' + i.kind).toLowerCase().includes(w))).slice(0, 120);
        box.querySelector('.nv-pack-list').innerHTML = rows.map(i => '<label class="nv-skill" data-risk="' + i.risk + '"><input type="checkbox" data-name="' + esc(i.name) + '" data-kind="' + i.kind + '"' + (i.on ? ' checked' : '') + (i.risk === 'unscanned' ? ' disabled title="Not scanned yet, so it cannot be used. Scan the pack again."' : '') + '>' +
          '<span><b>' + esc(i.name) + '</b> <em>' + i.kind + '</em>' + (i.risk === 'clean' ? '' : i.risk === 'unscanned' ? '<i class="nv-flag">not scanned</i>' : '<i class="nv-flag">' + i.found + ' flagged</i>') + '<small>' + esc(i.description || 'No description') + '</small>' +
          (i.findings?.length ? '<small class="nv-found">' + i.findings.slice(0, 3).map(f => esc(f.severity + ': ' + f.kind + ' (' + f.what + ')')).join(' · ') + '</small>' : '') + '</span></label>').join('') ||
          '<p class="small">Nothing matches.</p>';
        box.querySelectorAll('.nv-skill input').forEach(input => input.onchange = async () => {
          const item = pack.items.find(i => i.name === input.dataset.name && i.kind === input.dataset.kind), flagged = item.risk !== 'clean';
          if (input.checked && flagged && !(await N.confirmBox({ title: 'Use ' + item.name + ' although it was flagged?', ok: 'Use it anyway', danger: true,
            text: 'SkillSpector found: ' + item.findings.map(f => f.severity + ' ' + f.kind + ' (' + f.what + ')').join('; ') + '. Only switch it on if you have read it and trust it.' }))) { input.checked = false; return; }
          try { await api('/api/skills', { action: 'switch', id, names: [item.name], kind: item.kind, on: input.checked, flagged }); item.on = input.checked; saved(); }
          catch (error) { input.checked = !input.checked; toast(error.message); }
        });
      };
      box.innerHTML = '<h3>' + esc(pack.name) + '</h3><input class="nv-pack-find" placeholder="Search these ' + pack.items.length + ' items" aria-label="Search">' + '<div class="nv-pack-list"></div>';
      box.querySelector('.nv-pack-find').oninput = event => draw(event.target.value);
      draw(''); box.scrollIntoView({ block: 'nearest' });
    }
    if (open && data.packs.some(p => p.id === open)) details(open);
  }
  // The free AI that runs on this computer: what it cannot do first, then a row for each model this computer can run, with
  // its size before anything comes, how far its download is, and which one is used.
  function drawOwn(spot, own) {
    if (!spot?.isConnected || !own) return;
    const using = !!services.find(s => s.id === 'own')?.connected, held = document.activeElement, at = spot.contains(held) ? held.dataset.do + '|' + held.dataset.model : held === document.body ? spot.dataset.at || '' : '';
    delete spot.dataset.at;
    const line = m => {
      const part = Math.min(1, m.done / m.size), left = m.done && !m.fetching && !m.ready;
      const state = m.ready ? (using ? 'In use' : 'Downloaded, not used') : m.fetching ? (part === 1 ? 'Checking it…' : N.ownFar(m)) : left ? N.ownFar(m) + ' is here' : m.size_said + ' to download';
      const button = (what, word, main) => '<button class="' + (main ? 'primary' : 'plain') + '" data-do="' + what + '" data-model="' + esc(m.id) + '" aria-label="' + esc(word + ': ' + m.title) + '">' + word + '</button>';
      return '<div class="nv-link nv-ai" data-state="' + (m.ready && using ? 'ok' : 'off') + '"><span class="nv-dot"></span><div class="nv-link-text"><div class="nv-ai-name"><b>' + esc(m.title) + '</b>' + (m.best && own.models.length > 1 ? '<span class="nv-tag">Suits this computer</span>' : '') + '</div>' +
        '<small>' + esc(m.about + (m.maker ? ' Made by ' + m.maker + '.' : '')) + '</small>' + (m.fetching ? '<div class="nv-setup-far nv-own-far" role="progressbar" aria-label="Download" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + Math.round(part * 100) + '"><i style="transform:scaleX(' + part + ')"></i></div>' : '') +
        '<span class="nv-link-status">' + esc(state) + '</span></div><div class="nv-link-do">' +
        (m.fetching ? button('pause', 'Stop') : m.ready ? (using ? '' : button('use', 'Use it', true)) : button('fetch', left ? 'Continue' : 'Download', m.best && !own.ready && !own.fetching)) + (m.ready || left ? button('remove', 'Remove') : '') + '</div></div>';
    };
    spot.innerHTML = '<p class="small">' + esc(own.can ? 'Free, and no account needed. What you ask it stays here. ' + own.cannot : own.why_not) + '</p>' + (own.error ? '<p class="nv-ct-warn" role="alert">' + esc(own.error) + '</p>' : '') + (own.models || []).map(line).join('') +
      (own.ready && own.models.length > 1 ? '<p class="small">' + (own.fetching ? 'The one you have answers until the new one is ready. Then it is removed.' : 'If you download another, the one you have answers until it is ready. Then it is removed.') + '</p>' : '');
    const change = now => { N.ownAI = now; if (showing === 'models') drawOwn(spot, now); };
    spot.querySelectorAll('[data-do]').forEach(button => button.onclick = async () => {
      const what = button.dataset.do, m = own.models.find(x => x.id === button.dataset.model);
      if (what === 'remove' && !(await N.confirmBox({ title: m.ready ? 'Remove the AI from this computer?' : 'Remove what has come of it?', text: 'It frees ' + (m.ready ? m.size_said : N.ownFar(m).split(' of ')[0] + ' GB') + '. You can download it again at any time.', ok: 'Remove', danger: true }))) return;
      spot.dataset.at = what + '|' + m.id;                  // (a button that is switched off lets go of the keyboard: it is given back once this is drawn again)
      button.disabled = true; if (what === 'remove') button.textContent = 'Removing…';
      try {
        if (what === 'use') { await api('/api/providers', { action: 'connect', id: 'own', key: '', address: '', name: '' }); return void refreshModels(); }
        change(await api('/api/providers', { action: 'own', do: what, model: m.id })); if (what === 'remove') return void refreshModels();
      } catch (error) { button.disabled = false; if (what === 'remove') button.textContent = 'Remove'; return toast(error.message); }
      if (what === 'fetch') void N.watchOwnAI(watch);
    });
    if (at) { const [what, id] = at.split('|'), row = [...spot.querySelectorAll('[data-do]')].filter(b => b.dataset.model === id); (row.find(b => b.dataset.do === what) || row[0] || spot.querySelector('[data-do]'))?.focus(); }
    const watch = now => { if (!spot.isConnected) return; change(now); if (now.came) void refreshModels(); };
    if (own.fetching && !spot.dataset.watched) { spot.dataset.watched = '1'; void N.watchOwnAI(watch); }
  }
  /* Which AI answers, and the other AI services that can stand in for it. */
  async function modelsTab(opened = '') {
    // Drawn at once from what is already known. Then the list is read again, with a look for model servers running on
    // this PC (a few seconds when there is none), and drawn again, unless a key is being typed in at that moment.
    const known = services.length > 0;
    if (known) drawModels(opened, true);
    await loadServices(true);
    if (showing !== 'models' || !pane.isConnected) return;
    const typing = [...pane.querySelectorAll('.nv-keyrow:not(.hidden) input')].some(input => input.value || input === document.activeElement);
    if (known && typing) return void pane.querySelector('.nv-set-wait')?.remove();
    if (!services.length) {
      pane.innerHTML = '<p class="nv-ct-warn">The list of AI services could not be read' + (servicesProblem ? ': ' + esc(servicesProblem.replace(/\.+$/, '')) : '') + '.' + '</p><div class="settings-buttons"><button class="plain" data-again>Try again</button></div>';
      pane.querySelector('[data-again]').onclick = () => show('models');
      return;
    }
    drawModels(opened, false);
  }
  // After connecting or disconnecting one: the list as it is now, without looking round the PC again.
  const refreshModels = async () => { await loadServices(false); if (showing === 'models' && pane.isConnected) drawModels('', false); };
  // Accounts (jcc/accounts.py): each one says whether it is signed in; Sign in starts its own sign-in page.
  async function drawAccounts(spot, fresh) {
    if (!spot) return;
    let rows = [];
    try { rows = (await api('/api/accounts', { action: 'status', fresh: !!fresh })).accounts; } catch (error) { spot.innerHTML = '<p class="small">' + esc(error.message) + '</p>'; return; }
    if (!spot.isConnected) return;
    spot.innerHTML = rows.map(a => '<div class="nv-field nv-account" data-account="' + esc(a.id) + '"><span>' + esc(a.name + (a.account_name ? ' · ' + a.account_name : '')) + '<small>' + esc(a.about) + '</small>' +
      '<small class="nv-account-state ' + (a.signed_in && !a.note ? 'ok' : '') + '">' + (a.signed_in ? 'Signed in' + (a.how ? ' ' + esc(a.how) : '') + (a.plan ? ' · ' + esc(a.plan[0].toUpperCase() + a.plan.slice(1)) + ' plan, as of your last sign-in' : '') : a.installed ? 'Not signed in' : a.can_install ? 'Not installed yet' : esc(a.install)) + '</small>' +
      (a.note ? '<small class="nv-account-note">' + esc(a.note) + '</small>' : '') +
      (a.plan && !a.note ? '<small>Changed your plan since? Sign out and sign in again so ' + (a.id === 'claude' ? 'Claude Code' : 'Codex') + ' picks it up.</small>' : '') + '</span>' +
      '<div class="nv-account-do">' + (!a.installed ? (a.can_install ? '<button class="primary" type="button" data-install>Install and sign in</button>' : '') : a.signed_in ? '<button class="plain" type="button" data-sign-out>Sign out</button>' : '<button class="primary" type="button" data-sign-in>Sign in</button>') +
      (a.installed ? '<button class="plain" type="button" data-recheck>Check</button>' : '') + '</div></div>').join('');
    for (const line of spot.querySelectorAll('[data-account]')) {
      const id = line.dataset.account, found = rows.find(a => a.id === id), name = (found?.name || id) + (found?.account_name ? ' “' + found.account_name + '”' : ''), account = found?.account || '';
      const inB = line.querySelector('[data-sign-in]'), outB = line.querySelector('[data-sign-out]'), again = line.querySelector('[data-recheck]'), getB = line.querySelector('[data-install]');
      // Shown here once the sign-in has ended, however long it took (N.watchSignIn, nova-start.js).
      const arrived = async button => {
        const end = await N.watchSignIn?.(id, () => spot.isConnected && button.isConnected, null, account); if (!end) return;
        if (end.state === 'done') { drawAccounts(spot, false); loadServices(false); return; }
        if (end.why) toast(end.why);
        button.textContent = 'Try again';
      };
      if (getB) getB.onclick = async () => {
        getB.disabled = true;
        try {
          await api('/api/accounts', { action: 'install', id, account });
          notify('Installing ' + (id === 'claude' ? 'Claude Code' : 'Codex') + ' from its maker’s own site. Then sign in to ' + name + ' on the page that opens in your browser.');
          arrived(getB); getB.disabled = false; getB.textContent = 'Start again';
        } catch (error) { toast(error.message); getB.disabled = false; }
      };
      if (inB) inB.onclick = async () => {
        inB.disabled = true;
        try {
          await api('/api/accounts', { action: 'sign_in', id, account });
          notify('Sign in to ' + name + ' on the page that opens in your browser. This shows it once it is done.');
          arrived(inB); inB.disabled = false; inB.textContent = 'Start again';
        } catch (error) { toast(error.message); inB.disabled = false; }
      };
      if (outB) outB.onclick = async () => {
        if (!(await N.confirmBox({ title: 'Sign out of ' + name + '?', text: 'JARVIS (and the ' + (id === 'claude' ? 'Claude Code' : 'Codex') + ' app itself) can no longer use your ' + name + ' subscription until you sign in again.', ok: 'Sign out', danger: true }))) return;
        outB.disabled = true;
        try { await api('/api/accounts', { action: 'sign_out', id, account }); notify('Signed out of ' + name + '.'); } catch (error) { toast(error.message); }
        drawAccounts(spot, true);
      };
      if (again) again.onclick = () => { again.disabled = true; drawAccounts(spot, true); };
    }
  }
  function drawModels(opened, looking) {
    const one = s => '<div class="nv-link nv-ai" data-id="' + esc(s.id) + '" data-state="' + (s.connected ? 'ok' : 'off') + '"><span class="nv-dot"></span>' +
      '<div class="nv-link-text"><div class="nv-ai-name"><b>' + esc(s.name) + '</b>' + (s.free ? '<span class="nv-tag">Free key</span>' : '') + (s.on_pc ? '<span class="nv-tag">On this PC</span>' : '') +
      '</div><small>' + esc(s.about) + '</small><span class="nv-link-status">' + (s.connected ? 'Connected' : s.local ? (s.on_pc ? 'Installed, not running' : 'Not installed on this PC') : 'Not connected') + '</span>' +
      (s.connected ? '<label class="nv-ai-model">Model <select data-model></select></label><small class="nv-model-about" data-model-about>' + esc(s.model_about || '') + '</small>' : '') +
      '<div class="nv-keyrow ' + (opened === s.id ? '' : 'hidden') + '">' + (s.id === 'custom' ? '<input data-name maxlength="40" placeholder="A name for it"><input data-address spellcheck="false" placeholder="Its address, https://…/v1">' : '') +
      (s.local ? '' : '<input data-key type="password" autocomplete="off" spellcheck="false" placeholder="Paste the key here" aria-label="Key for ' + esc(s.name) + '">') + '<button class="primary" data-save>' + (s.local ? 'Look for it' : 'Save') + '</button></div></div>' +
      '<div class="nv-link-do">' + (s.connected ? '<button class="plain" data-off>Disconnect</button>' : '<button class="primary" data-connect>' + (s.local ? 'Check' : 'Connect') + '</button>') +
      (s.get && !s.connected ? '<a class="plain" href="' + esc(s.get) + '" target="_blank" rel="noopener">' + (s.local ? 'Get it' : 'Get a key') + '</a>' : '') + '</div></div>';
    const keyed = services.filter(s => s.id !== 'own'), on = keyed.filter(s => s.connected), rest = keyed.filter(s => !s.connected);
    pane.innerHTML = '<h3>Accounts</h3><p class="small">Sign in with your own subscription: no key needed. Each one signs in on its own page, in your browser.</p><div class="nv-accounts" data-accounts><p class="small nv-set-wait"><i class="nv-spin"></i>Asking each one whether it is signed in…</p></div>' +
      '<h3>Several accounts of one AI</h3><div data-several></div><h3>On this computer</h3><div data-own></div>' +
      '<h3>Who answers</h3>' + row('JARVIS’s brain', pick('mo-model', brainChoices()), 'For talking, quick questions and controlling the PC. Building software has its own choice, next to the message box.') +
      check('mo-standin', 'When that AI reaches its usage limit, carry on with another one', 'The same request simply continues with another AI you have connected, in the order below. It switches back by itself when the limit is over. Off: only your Claude and ChatGPT sign-ins stand in for each other.') +
      '<div data-takeover></div>' +
      '<h3>Model for each kind of task</h3><div class="nv-task-models-here" data-task-models></div>' +
      check('mo-resume', 'Carry on by itself after a usage limit', 'A request that has to wait, and anything you send in that chat meanwhile, is answered in order once the limit resets, also after a restart. Sending, deleting or paying is asked about again.') +
      '<h3>API keys: connected</h3>' + (on.length ? on.map(one).join('') : '<p class="small">None yet. Connect at least one so that JARVIS can keep going when Claude’s allowance runs out. Groq and Gemini have free keys.</p>') +
      '<h3>API keys: more AI services</h3>' + (looking ? '<p class="small nv-set-wait"><i class="nv-spin"></i>Looking for models running on this PC…</p>' : '') + rest.map(one).join('') +
      '<p class="small">A key is kept in Windows Credential Manager on this PC and sent only to the service it belongs to. JARVIS never buys anything: paid services charge your own account with them.</p>';
    drawTakeover(pane.querySelector('[data-takeover]'));
    bind('mo-model', options.model, 'model', setAssistant); bind('mo-standin', options.standin !== false, 'standin', async change => { await setAssistant(change); drawTakeover(pane.querySelector('[data-takeover]')); }); bind('mo-resume', options.resume !== false, 'resume', setAssistant);
    drawAccounts(pane.querySelector('[data-accounts]')); N.severalAccounts?.(pane.querySelector('[data-several]'), services, () => drawAccounts(pane.querySelector('[data-accounts]'))); drawOwn(pane.querySelector('[data-own]'), N.ownAI);
    const taskSpot = pane.querySelector('[data-task-models]'); if (taskSpot && N.taskModelsInto) N.taskModelsInto(taskSpot);
    // (The AI on this computer has a row of its own, with its own buttons: drawOwn. Only those with an id are services.)
    for (const line of pane.querySelectorAll('.nv-ai[data-id]')) {
      const id = line.dataset.id, service = services.find(s => s.id === id), box = line.querySelector('.nv-keyrow'), save = line.querySelector('[data-save]');
      const connect = line.querySelector('[data-connect]'), off = line.querySelector('[data-off]'), model = line.querySelector('[data-model]');
      if (connect) connect.onclick = () => { if (service.local) return save.click(); box.classList.remove('hidden'); connect.remove(); box.querySelector('input').focus(); };
      save.onclick = async () => {
        const key = box.querySelector('[data-key]'); if (key && !key.value.trim()) return key.focus();
        save.disabled = true; save.textContent = 'Checking…';
        try {
          await api('/api/providers', { action: 'connect', id, key: key?.value || '', address: box.querySelector('[data-address]')?.value || '', name: box.querySelector('[data-name]')?.value || '' });
          notify(service.name + ' is connected.'); refreshModels();
        } catch (error) { toast(error.message); save.disabled = false; save.textContent = service.local ? 'Look for it' : 'Save'; }
      };
      box.querySelectorAll('input').forEach(input => input.onkeydown = event => { if (event.key === 'Enter') { event.preventDefault(); save.click(); } });
      if (off) off.onclick = async () => {
        if (!(await N.confirmBox({ title: 'Disconnect ' + service.name + '?', text: 'JARVIS stops using it. You can connect it again at any time.', ok: 'Disconnect', danger: true }))) return;
        try { await api('/api/providers', { action: 'disconnect', id }); refreshModels(); } catch (error) { toast(error.message); }
      };
      if (model) {
        model.innerHTML = '<option value="' + esc(service.model) + '">' + esc(service.model || 'Reading its models…') + '</option>'; model.value = service.model;
        // Each model with what it is good for: in the list, and under it for the one chosen.
        const told = line.querySelector('[data-model-about]'), tell = () => { if (told) told.textContent = model.selectedOptions[0]?.dataset.about || ''; };
        api('/api/providers', { action: 'models', id }).then(got => {
          if (!model.isConnected) return;
          model.replaceChildren(...got.models.map(name => { const o = document.createElement('option'); o.value = name; o.dataset.about = (got.about || {})[name] || '';
            o.textContent = name + (o.dataset.about ? ' \u2014 ' + o.dataset.about : ''); return o; }));
          model.value = service.model || got.models[0] || ''; tell();
        }).catch(error => { if (model.isConnected && !service.model) model.innerHTML = '<option value="">' + esc(error.message) + '</option>'; });
        model.onchange = async () => { tell(); try { await api('/api/providers', { action: 'model', id, model: model.value }); saved(); loadServices(); } catch (error) { toast(error.message); } };
      }
    }
  }
  /* Mods: the owner's own commands, what happens when, panels beside the chat, and the status line (jcc/mods.py). */
  const modsTab = () => state ? read('mods', drawMods) : untilState();
  function drawMods(data) {
    const act = async (payload, done) => { try { await api('/api/mods', payload); await N.loadMods?.(); if (done) notify(done); if (showing === 'mods') modsTab(); } catch (error) { notify(error.message); } };
    const choices = (map, chosen) => Object.entries(map).map(([value, label]) => '<option value="' + value + '"' + (value === chosen ? ' selected' : '') + '>' + esc(label[0].toUpperCase() + label.slice(1)) + '</option>').join('');
    const command = c => '<div class="nv-link nv-mod" data-command="' + esc(c.name) + '" data-state="ok"><span class="nv-dot"></span><div class="nv-link-text"><b>/' + esc(c.name) + '</b><small>' + esc(c.about || c.text.slice(0, 110)) +
      '</small></div><div class="nv-link-do"><button class="plain" data-edit>Change</button><button class="plain" data-remove>Remove</button></div></div>';
    const hook = h => '<div class="nv-link nv-mod" data-hook="' + h.id + '" data-state="' + (h.on ? 'ok' : 'off') + '"><span class="nv-dot"></span><div class="nv-link-text"><b>When ' + esc(data.when[h.when]) + ': ' + esc(data.do[h.do]) +
      '</b><small>' + esc(h.text) + '</small></div><div class="nv-link-do"><button class="plain" data-switch>' + (h.on ? 'Switch off' : 'Switch on') + '</button><button class="plain" data-remove>Remove</button></div></div>';
    const panel = p => '<div class="nv-link nv-mod" data-panel="' + p.id + '" data-state="ok"><span class="nv-dot"></span><div class="nv-link-text"><b>' + esc(p.name) + '</b><small>Beside the chat, among the panels</small></div>' +
      '<div class="nv-link-do"><button class="plain" data-open>Open</button><button class="plain" data-remove>Remove</button></div></div>';
    const prefs = state?.learning?.settings || {};
    pane.innerHTML = '<h3>When JARVIS finishes</h3>' + check('md-done-sound', 'Play a sound when a task finishes', 'A short two-note chime. Quick answers stay silent.') +
      check('md-done-alert', 'Show a Windows notification when JARVIS is not in front', 'Says that a task finished, not what it was.') +
      check('md-done-name', 'Name the chat in the notification', 'Shows the chat’s first words. Anyone who can see your screen can read them.') +
      '<h3 id="md-own">Your skills and commands</h3><p class="small">Type / in the message box and pick one. Each stands for a longer request. Say “make a skill from this” in a chat to have JARVIS write one, or write it here. Put $ARGUMENTS where what you type after its name should go.</p>' +
      (data.commands.map(command).join('') || '<p class="small">None of your own yet.</p>') +
      '<div class="nv-mod-form"><div class="nv-mod-row"><input id="md-name" maxlength="31" placeholder="name (one word)" spellcheck="false" aria-label="The command\'s name"><input id="md-about" maxlength="160" placeholder="What it does (shown in the list)" aria-label="What it does"></div>' +
      '<textarea id="md-text" rows="3" maxlength="6000" aria-label="What JARVIS should do" placeholder="What JARVIS should do. For example: Summarise what I did today from my notes, in three short points. $ARGUMENTS"></textarea><button class="primary" id="md-save">Save</button></div>' +
      (data.packs.length ? '<p class="small">' + data.packs.length + ' more from your switched-on skill packs: ' + data.packs.slice(0, 12).map(c => '/' + esc(c.name)).join(', ') + (data.packs.length > 12 ? '…' : '') + '</p>' : '') +
      '<h3>When something happens</h3>' + (data.hooks.map(hook).join('') || '<p class="small">Nothing set up yet. For example: when a coding job is finished, say “Your build is ready.”</p>') +
      '<div class="nv-mod-form"><div class="nv-mod-row"><select id="md-when" aria-label="When">' + choices(data.when) + '</select><select id="md-do" aria-label="What happens">' + choices(data.do) + '</select></div>' +
      '<div class="nv-mod-row"><input id="md-hook" maxlength="300" placeholder="What to show or say, or the command to run (/name …)" aria-label="What to show, say or run"><button class="primary" id="md-hook-save">Add</button></div></div>' +
      '<h3>Panels</h3>' + (data.panels.map(panel).join('') || '<p class="small">None yet. Open something JARVIS made (a page, an app, a diagram) in the Artifacts panel and press Pin: it stays beside the chat as a panel of your own.</p>') +
      '<h3>Status line</h3>' + check('md-status', 'Show a line under the message box', 'What you want in view at a glance') +
      '<div class="nv-mod-items">' + Object.entries(data.status_items).map(([id, label]) => '<label><input type="checkbox" data-item="' + id + '"' + (data.status.items.includes(id) ? ' checked' : '') + '> ' + esc(label) + '</label>').join('') + '</div>' +
      '<p class="small">Mods are kept on this PC. A hook can show a note, say something or run one of your commands. It cannot run programs.</p>';
    const field = id => pane.querySelector('#' + id);
    field('md-save').onclick = () => { if (!field('md-name').value.trim()) return field('md-name').focus(); if (!field('md-text').value.trim()) return field('md-text').focus();
      keepCommand(field('md-name').value.trim().replace(/^\//, '').toLowerCase()); };
    if (N.showOwn) { N.showOwn = false; field('md-own').scrollIntoView({ block: 'start' }); }
    let changing = '';      // the one whose Change was pressed: under a new name it moves, and is not kept twice
    const keepCommand = async name => {
      const there = name !== changing && data.commands.find(c => c.name === name);
      if (there && !(await N.confirmBox({ title: 'Replace /' + name + '?', text: 'You already have a skill or command with this name. The new text takes its place.', ok: 'Replace' }))) return;
      act({ action: 'command', name, about: field('md-about').value, text: field('md-text').value, was: changing }, 'Saved. Type /' + name + ' to use it.');
    };
    for (const line of pane.querySelectorAll('[data-command]')) {
      const found = data.commands.find(c => c.name === line.dataset.command);
      line.querySelector('[data-edit]').onclick = () => { changing = found.name; field('md-name').value = found.name; field('md-about').value = found.about; field('md-text').value = found.text; field('md-text').focus(); };
      line.querySelector('[data-remove]').onclick = async () => { if (await N.confirmBox({ title: 'Remove /' + found.name + '?', text: 'You can add it again at any time.', ok: 'Remove', danger: true })) act({ action: 'uncommand', name: found.name }); };
    }
    field('md-hook-save').onclick = () => { if (!field('md-hook').value.trim()) return field('md-hook').focus(); act({ action: 'hook', when: field('md-when').value, do: field('md-do').value, text: field('md-hook').value }); };
    field('md-hook').onkeydown = event => { if (event.key === 'Enter') { event.preventDefault(); field('md-hook-save').click(); } };
    for (const line of pane.querySelectorAll('[data-hook]')) {
      const found = data.hooks.find(h => h.id === line.dataset.hook);
      line.querySelector('[data-switch]').onclick = () => act({ action: 'hook_switch', id: found.id, on: !found.on });
      line.querySelector('[data-remove]').onclick = () => act({ action: 'unhook', id: found.id });
    }
    for (const line of pane.querySelectorAll('[data-panel]')) {
      const found = data.panels.find(p => p.id === line.dataset.panel);
      line.querySelector('[data-open]').onclick = () => { d.close(); N.openPane('mod-' + found.id); };
      line.querySelector('[data-remove]').onclick = async () => { if (await N.confirmBox({ title: 'Remove the panel “' + found.name + '”?', text: 'It is taken away from beside the chat.', ok: 'Remove', danger: true })) act({ action: 'unpanel', id: found.id }); };
    }
    const status = () => act({ action: 'status', on: field('md-status').checked, items: [...pane.querySelectorAll('[data-item]:checked')].map(box => box.dataset.item) });
    field('md-status').checked = data.status.on; field('md-status').onchange = status;
    const pref = (id, key, asked = false) => { const box = field(id); box.checked = asked ? prefs[key] === true : prefs[key] !== false;
      box.onchange = async () => { try { const saved = (await api('/api/assistant/settings', { settings: { [key]: box.checked } })).settings; if (state?.learning) state.learning.settings = saved; notify('Saved.'); }
        catch (error) { box.checked = !box.checked; toast(error.message); } }; };
    pref('md-done-sound', 'done_sound'); pref('md-done-alert', 'desktop_alerts'); pref('md-done-name', 'notice_titles', true);
    const naming = () => { field('md-done-name').disabled = !field('md-done-alert').checked; };   // (a name only goes with the notification)
    naming(); field('md-done-alert').addEventListener('change', naming);
    pane.querySelectorAll('[data-item]').forEach(box => box.onchange = status);
  }
  /* What has been used: each account's allowance, the voice, the other AI services, and JARVIS's own answers. */
  // Updates (jcc/updates.py): which version this is, whether a newer one is out, how updates happen, and installing now.
  const updatesTab = () => read('updates', drawUpdates);
  function drawUpdates(u) {
    const when = at => at ? new Date(at * 1000).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : '';
    const result = u.result || {};
    let said;
    if (u.managed) said = 'This copy of JARVIS is ' + esc(u.managed) + '.';
    else if (u.installing) said = 'Installing JARVIS ' + esc(u.installing.version) + '… JARVIS restarts by itself in a minute or two.';
    else if (u.available && u.ready) said = '<b>JARVIS ' + esc(u.latest) + ' is ready.</b> ' + (u.mode === 'auto' ? 'It is installed the next time JARVIS starts, or now:' : 'Install it when it suits you:');
    else if (u.available && u.signed) said = '<b>JARVIS ' + esc(u.latest) + ' is out.</b> ' + (u.downloading ? 'It is being fetched…' : 'It is fetched when you install it.');
    else if (u.available) said = '<b>JARVIS ' + esc(u.latest) + ' is out.</b> ' + esc(u.problem);
    else if (u.problem) said = esc(u.problem);
    else if (u.checked_at) said = 'This is the newest version.';
    else said = 'JARVIS has not looked for updates yet.';
    const outcome = result.version ? (result.ok ? 'Updated ' + (result.from ? 'from ' + esc(result.from) + ' ' : '') + 'to ' + esc(result.version) + (result.at ? ' on ' + esc(when(result.at)) : '') + '.'
      : 'The update to ' + esc(result.version) + ' did not work' + (result.rolled_back ? ', so JARVIS went back to ' + esc(result.from || 'the version before') : '') + '. ' + esc(result.problem)) : '';
    pane.innerHTML = '<h3>This version</h3><p>This is <b>JARVIS ' + esc(u.current) + '</b>.</p><p class="nv-update-said">' + said + '</p>' +
      (outcome ? '<p class="small">' + outcome + '</p>' : '') +
      (u.managed ? '' : '<div class="nv-sound"><button class="plain" type="button" data-update-check' + (u.installing ? ' disabled' : '') + '>' + icon('retry') + 'Check now</button>' +
        (u.available && u.signed && !u.installing ? '<button type="button" data-update-install>' + icon('down') + 'Install and restart</button>' : '') + '</div>') +
      (u.checked_at ? '<p class="small">Last looked: ' + esc(when(u.checked_at)) + (u.page ? ' · <a href="' + esc(u.page) + '" target="_blank" rel="noopener noreferrer">the release page</a>' : '') + '</p>' : '') +
      (u.available && u.notes ? '<details class="nv-update-notes"><summary>What’s new in ' + esc(u.latest) + '</summary><div class="nv-update-notes-list">' + upNotes(u.notes) + '</div></details>' : '') +
      (u.managed ? '' : row('How updates happen', pick('up-mode', [['auto', 'Automatically'], ['ask', 'Ask me first'], ['off', 'Off']])) + '<p class="small" id="up-mode-note"></p>') +
      '<p class="small">JARVIS looks on GitHub, where its releases are published, for a new version every ten minutes, and the Update button appears in the top bar when there is one. Nothing about you is sent. An update is installed only when ' +
      'its signature from JARVIS’s maker checks out, and if the new version does not start, JARVIS goes back to the one you had.</p>';
    const mode = pane.querySelector('#up-mode');
    const MODE_SAID = { auto: 'A new version is downloaded by itself and installed the next time JARVIS starts.', ask: 'The Update button appears in the top bar when there is a new version. Nothing is installed until you choose.', off: 'JARVIS does not look for new versions.' };
    const modeSaid = () => { const note = pane.querySelector('#up-mode-note'); if (note && mode) note.textContent = MODE_SAID[mode.value] || ''; };
    if (mode) { mode.value = u.mode; modeSaid(); mode.onchange = async () => { modeSaid(); try { await api('/api/updates', { action: 'mode', mode: mode.value }); notify('Saved.'); upLoad(); } catch (error) { toast(error.message); } }; }
    const again = pane.querySelector('[data-update-check]');
    if (again) again.onclick = async () => {
      again.disabled = true; again.lastChild.textContent = 'Looking…';
      try { await api('/api/updates', { action: 'check' }); } catch (error) { toast(error.message); }
      if (showing === 'updates') updatesTab();
    };
    const install = pane.querySelector('[data-update-install]');
    if (install) install.onclick = async () => {
      if (!(await N.confirmBox({ title: 'Install JARVIS ' + u.latest + ' now?', text: 'JARVIS closes, installs the new version and starts again. Your chats, notes, settings and keys are kept. This window reconnects by itself.', ok: 'Install and restart' }))) return;
      install.disabled = true; install.lastChild.textContent = 'Fetching and installing…';
      try { await api('/api/updates', { action: 'install' }); notify('Installing JARVIS ' + u.latest + '. It restarts by itself in a minute or two.'); }
      catch (error) { toast(error.message); install.disabled = false; install.lastChild.textContent = 'Install and restart'; }
      if (showing === 'updates') updatesTab();
    };
  }
  const usageTab = async again => {
    if (again === true) { try { await api('/api/usage', { days: 7, refresh: true }); } catch (error) { return void toast(error.message); } }      // (the accounts are read behind it)
    return read('usage', drawUsage);
  };
  function drawUsage(data) {
    const number = n => Number(n || 0).toLocaleString(), when = at => at ? new Date(at * 1000).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' }) : '';
    const day = at => at ? new Date(at * 1000).toLocaleDateString([], { day: 'numeric', month: 'short' }) : '';
    const bar = (label, used, note) => { const part = Math.max(0, Math.min(100, Number(used) || 0)); return '<div class="nv-use"><div class="nv-use-top"><b>' + esc(label) + '</b><span>' + esc(note) + '</span></div>' +
      '<div class="nv-use-bar" role="progressbar" aria-label="' + esc(label) + '" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + Math.round(part) + '"><i data-level="' + (part >= 90 ? 'high' : part >= 70 ? 'mid' : 'low') + '" style="width:' + part + '%"></i></div></div>'; };
    const windowName = w => w.minutes === 300 || /five hour/i.test(w.name) ? 'Five-hour window' : w.minutes === 10080 || /^seven day$|secondary/i.test(w.name) ? 'Weekly' :
      /seven day (\w+)/i.test(w.name) ? 'Weekly, ' + w.name.match(/seven day (\w+)/i)[1] : w.name[0].toUpperCase() + w.name.slice(1);
    const account = (title, got) => {
      const rows = (got?.windows || []).map(w => bar(windowName(w), w.used_percent, Math.round(w.used_percent) + '% used' + (w.reset_at ? ' · new allowance ' + when(w.reset_at) : ''))).join('');
      return '<div class="nv-use-group"><h4>' + esc(title) + '</h4>' + (rows || '<p class="small">' + esc(got?.error || 'Not read yet.') + '</p>') +
        (rows && got?.error ? '<p class="small">Could not be read again just now: ' + esc(got.error) + '</p>' : '') + '</div>';
    };
    const read = Math.max(data.accounts?.claude?.at || 0, data.accounts?.codex?.at || 0);
    // JARVIS's own answers, added up by AI. (A service that says what each answer cost is shown with the money too.)
    const by = new Map();
    for (const row of data.turns || []) {
      const key = row.engine + ' · ' + row.model, sum = by.get(key) || { engine: row.engine, model: row.model, requests: 0, input: 0, cached: 0, written: 0, output: 0, cost: 0, first: 0 };
      sum.requests += row.requests; sum.input += row.input; sum.cached += row.cached; sum.written += row.written; sum.output += row.output; sum.cost += row.cost || 0;
      sum.first += (row.first || 0) * row.requests; by.set(key, sum);
    }
    const names = { claude: 'Claude', groq: 'Groq', gemini: 'Gemini', openai: 'OpenAI', xai: 'Grok', perplexity: 'Perplexity', deepseek: 'DeepSeek', mistral: 'Mistral', openrouter: 'OpenRouter' };
    const lines = [...by.values()].sort((a, b) => b.requests - a.requests);
    const table = lines.length ? '<table class="nv-use-table"><thead><tr><th>AI</th><th>Answers</th><th>New input</th><th>From cache</th><th>Output</th><th>First words</th><th>Charged</th></tr></thead><tbody>' +
      lines.map(s => '<tr><td>' + esc((names[s.engine] || s.engine) + ' · ' + String(s.model).split('/').pop()) + '</td><td>' + number(s.requests) + '</td><td>' + number(s.input + s.written) + '</td><td>' + number(s.cached) +
        '</td><td>' + number(s.output) + '</td><td>' + (s.first ? (s.first / s.requests).toFixed(1) + ' s' : '—') + '</td><td>' + (s.engine === 'claude' ? 'Your plan' : s.cost ? '$' + s.cost.toFixed(s.cost < 1 ? 3 : 2) : '—') + '</td></tr>').join('') +
      '</tbody></table><p class="small">Tokens are the pieces of text an AI reads and writes. “From cache” is text it had already read in the same conversation, which costs about a tenth. Claude’s answers come out of your Claude plan’s allowance, shown above; nothing is charged for each one.</p>'
      : '<p class="small">Nothing yet. Every answer JARVIS gives from now on is counted here.</p>';
    const free = data.free || {}, freeNames = { groq: 'Groq', gemini_lite: 'Gemini Flash-Lite', gemini_flash: 'Gemini Flash' };
    const freeRows = Object.entries(free).filter(([, f]) => f && f.requests_cap).map(([id, f]) => bar(freeNames[id] || id, 100 * f.requests / f.requests_cap, number(f.requests) + ' of ' + number(f.requests_cap) + ' requests today')).join('');
    const perplexity = lines.filter(s => s.engine === 'perplexity'), spent = perplexity.reduce((sum, s) => sum + s.cost, 0), asked = perplexity.reduce((sum, s) => sum + s.requests, 0);
    const linked = services.some(s => s.id === 'perplexity' && s.connected);
    const voice = data.voice;
    pane.innerHTML = '<div class="nv-status nv-link-head"><div><b>Usage</b><span>' + (data.reading ? 'Reading your accounts…' : read ? 'Accounts read ' + esc(when(read)) + '.' : 'Your accounts have not been read yet.') + '</span></div>' +
      '<button class="plain" data-again' + (data.reading ? ' disabled' : '') + '>' + icon('retry') + (data.reading ? 'Reading…' : 'Read again') + '</button></div>' +
      '<h3>Your accounts</h3>' + account('Claude', data.accounts?.claude) + account('Codex (ChatGPT)', data.accounts?.codex) +
      '<h3>Voice</h3>' + (voice ? bar('ElevenLabs' + (voice.plan ? ' · ' + voice.plan[0].toUpperCase() + voice.plan.slice(1) + ' plan' : ''), voice.percent,
        number(voice.used) + ' of ' + number(voice.limit) + ' characters this month' + (voice.renews ? ' · new allowance ' + day(voice.renews) : '')) : '<p class="small">' + (data.voice_reading ? 'Reading ElevenLabs…' : 'ElevenLabs is not connected, or its key may not read the allowance.') + '</p>') +
      '<h3>Research with Perplexity</h3>' + (linked || asked ? '<p class="nv-use-line"><b>' + number(asked) + (asked === 1 ? ' report' : ' reports') + '</b> in the last ' + data.days + ' days' +
        (spent ? ', <b>$' + spent.toFixed(spent < 1 ? 3 : 2) + '</b> as Perplexity reported for each one' : '') + '.</p><p class="small">Perplexity charges your own account with it for each answer. It does not tell an app like JARVIS what is left on that account: ' +
        '<a href="https://www.perplexity.ai/account/api" target="_blank" rel="noopener">see it on Perplexity’s own page</a>.</p>'
        : '<p class="small">Not connected. Research is done by Claude with its web search. <button class="link" data-open-models>Connect Perplexity</button> for wider searches with sources.</p>') +
      (freeRows ? '<h3>Free allowances JARVIS keeps to</h3>' + freeRows + '<p class="small">Used for small jobs behind the scenes (sorting requests, listening). JARVIS stops at these numbers so that a free key is never overrun.</p>' : '') +
      '<h3>JARVIS’s own answers, last ' + data.days + ' days</h3>' + table;
    pane.querySelector('[data-again]').onclick = e => { const b = e.currentTarget; b.disabled = true; b.lastChild.textContent = 'Reading…'; usageTab(true); setTimeout(() => { if (showing === 'usage' && pane.isConnected) usageTab(); }, 6000); };
    const models = pane.querySelector('[data-open-models]'); if (models) models.onclick = () => show('models');
    if (data.reading || data.voice_reading) setTimeout(() => { if (showing === 'usage' && pane.isConnected) usageTab(); }, 3000);
  }
  /* What JARVIS has learned from its owner (jcc/improve.py): to see, change, switch off and erase. */
  async function learnedTab(given, focus) {
    let data = given;
    if (!data) {
      try { data = await api('/api/learned', { action: 'show' }); }
      catch (error) {
        if (showing !== 'learned') return;
        pane.innerHTML = '<p class="small">JARVIS couldn’t read what it has learned. <button class="plain" type="button" data-retry>Try again</button></p>';
        pane.querySelector('[data-retry]').onclick = () => learnedTab();
        return;
      }
    }
    if (showing !== 'learned') return;
    const act = async (payload, done, focusAfter) => { try { const now = await api('/api/learned', payload); if (done) notify(done); if (showing === 'learned') learnedTab(now, focusAfter); return true; } catch (error) { toast(error.message); return false; } };
    const count = (n, one, many) => Number(n).toLocaleString() + ' ' + (n === 1 ? one : many);
    const span = s => s.answers ? count(s.answers, 'answer', 'answers') + ', ' + (s.wrong ? count(s.wrong, 'needed correcting', 'needed correcting') : 'none needed correcting') : 'No answers yet';
    const speed = s => s.first ? '<small>First words after ' + esc(String(s.first)) + '\u00a0seconds</small>' : '';
    const used = n => n ? ' · used ' + (n === 1 ? 'once' : n + ' times') : '';
    const lesson = r => '<div class="nv-link" data-lesson="' + r.id + '"><div class="nv-link-text"><b>' + esc(r.asked) + '</b><small>' + (r.edited ? '' : 'You said: ') + esc(r.said) +
      '</small><small>' + esc(new Date(r.at * 1000).toLocaleDateString([], { day: 'numeric', month: 'short' }) + used(r.used)) + '</small></div>' +
      '<div class="nv-link-do"><button class="plain" type="button" data-change aria-label="Change what JARVIS does for “' + esc(r.asked) + '”">Change</button><button class="plain" type="button" data-drop aria-label="Forget “' + esc(r.asked) + '”">Forget</button></div></div>';
    const shortcut = (r, i) => '<div class="nv-link" data-shortcut="' + i + '"><div class="nv-link-text"><b>“' + esc(r.phrase) + '”</b><small>' + esc(r.does + used(r.used)) + '</small></div>' +
      '<div class="nv-link-do"><button class="plain" type="button" data-drop aria-label="Forget the shortcut “' + esc(r.phrase) + '”">Forget</button></div></div>';
    const some = data.lessons.length || data.shortcuts.length || data.recent.answers || data.before.answers;
    pane.innerHTML = check('ln-on', 'Learn from how I use JARVIS', 'JARVIS remembers what you correct, and what you ask for again and again.' + (data.on ? '' : ' While this is off, it learns nothing new and uses nothing below.')) +
      '<div class="nv-status nv-learned"><div><b>Last 30 days</b><span>' + esc(span(data.recent)) + '</span>' + speed(data.recent) + '</div><div><b>The 30 days before</b><span>' + esc(span(data.before)) + '</span>' + speed(data.before) + '</div></div>' +
      '<h3>From your corrections</h3>' + (data.lessons.map(lesson).join('') || '<p class="small">Nothing yet. When JARVIS gets something wrong, say what you meant, such as “no, in the Spotify app”. Next time it will know.</p>') +
      '<h3>Shortcuts</h3>' + (data.shortcuts.map(shortcut).join('') || '<p class="small">Nothing yet. Ask three times in the same words to open or play the same thing, and JARVIS then does it at once, without asking an AI.</p>') +
      (data.models.length ? '<h3>Given to a stronger model</h3>' + data.models.map(m => '<p class="small">Requests about ' + esc(m.kind) + ' go to Claude Sonnet: the quick model needed correcting ' + (m.wrong === 1 ? 'once' : m.wrong + ' times') + ' in ' + count(m.n, 'answer', 'answers') +
        '.</p>').join('') + '<p class="small">Sonnet uses more of your plan. JARVIS tries the quick model again after a month. This applies only while the model is set to Automatic.</p>' : '') +
      '<h3>Privacy</h3><p class="small">All of this is kept only on this computer. It isn’t sent to the makers of JARVIS, to cloud memory or to your phone. When what you ask looks like something you corrected, that correction goes with your message to the AI that answers it. Deleting a chat also deletes what was learned in it.</p>' +
      '<div class="nv-set-row"><span><b>Forget everything</b><small>Erases your corrections, the shortcuts and the numbers above.</small></span><button class="plain nv-danger" type="button" data-forget' + (some ? '' : ' disabled') + '>Forget everything…</button></div>';
    const box = pane.querySelector('#ln-on'); box.checked = data.on;
    box.onchange = async () => { const on = box.checked; if (!await act({ action: on ? 'on' : 'off' }, on ? 'Learning is on.' : 'Learning is off.', '#ln-on')) box.checked = !on; };
    for (const line of pane.querySelectorAll('[data-lesson]')) {
      const found = data.lessons.find(r => String(r.id) === line.dataset.lesson);
      line.querySelector('[data-drop]').onclick = () => act({ action: 'drop', id: found.id }, 'Forgotten.', 'h3');
      line.querySelector('[data-change]').onclick = () => {
        const text = line.querySelector('.nv-link-text'), tools = line.querySelector('.nv-link-do');
        text.innerHTML = '<b>' + esc(found.asked) + '</b><div class="nv-keyrow"><input maxlength="240" aria-label="What JARVIS should do"><button class="primary" type="button">Save</button><button class="plain" type="button">Cancel</button></div>';
        tools.hidden = true;
        const input = text.querySelector('input'), [save, cancel] = text.querySelectorAll('button'), back = '[data-lesson="' + found.id + '"] [data-change]';
        input.value = found.said; input.focus(); input.select();
        save.onclick = async () => { if (!input.value.trim()) return input.focus(); save.disabled = true; if (!await act({ action: 'change', id: found.id, said: input.value }, 'Saved.', back)) save.disabled = false; };
        cancel.onclick = () => learnedTab(data, back);
        input.onkeydown = event => { if (event.key === 'Enter') { event.preventDefault(); save.click(); } else if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); cancel.click(); } };
      };
    }
    for (const line of pane.querySelectorAll('[data-shortcut]')) line.querySelector('[data-drop]').onclick = () => act({ action: 'drop_shortcut', phrase: data.shortcuts[line.dataset.shortcut].phrase }, 'Forgotten.', 'h3');
    pane.querySelector('[data-forget]').onclick = async () => { if (await N.confirmBox({ title: 'Forget everything JARVIS has learned?', text: 'Your corrections, the shortcuts and the numbers are erased from this computer. This can’t be undone. Your chats and notes stay.', ok: 'Forget everything', danger: true })) act({ action: 'forget_all' }, 'Everything it learned is erased.', '#ln-on'); };
    if (focus) { const node = pane.querySelector(focus); if (node) { if (node.tagName === 'H3') node.tabIndex = -1; node.focus({ preventScroll: focus === 'h3' }); } }     // (the keyboard stays where it was)
  }
  /* Everything JARVIS can be connected to, in one place: what is working, what is not, and how to connect the rest. */
  const connectTab = (checked = {}, busy = new Set()) => {
    if (busy.size && READS.last.has('connect') && showing === 'connect') drawConnect(READS.last.get('connect'), checked, busy);      // ("Checking…" the moment it is pressed)
    return read('connect', data => drawConnect(data, checked, busy));
  };
  function drawConnect(data, checked, busy) {
    const total = data.summary, words = { ok: 'Connected', off: 'Not connected', needed: 'Needed', problem: 'Needs attention' };
    const head = total.problems.length ? total.problems.join(', ') + (total.problems.length > 1 ? ' need' : ' needs') + ' attention.'
      : total.needed.length ? 'Still to connect: ' + total.needed.join(', ') + '.' : 'Everything JARVIS needs is connected.';
    const one = item => {
      const result = checked[item.id], state = result ? (result.ok ? 'ok' : 'problem') : item.state;
      return '<div class="nv-link" data-id="' + esc(item.id) + '" data-state="' + state + '"><span class="nv-dot" title="' + words[state] + '"></span>' +
        '<div class="nv-link-text"><b>' + esc(item.name) + '</b><small>' + esc(item.about) + '</small>' +
        '<span class="nv-link-status">' + esc(busy.has(item.id) ? 'Checking…' : result ? result.status : item.status) + '</span>' + (item.detail && !result && !busy.has(item.id) ? '<small>' + esc(item.detail) + '</small>' : '') +
        (item.how && state !== 'ok' ? '<small class="nv-link-how">' + esc(item.how) + '</small>' : '') +
        (item.key ? '<div class="nv-keyrow hidden"><input type="password" autocomplete="off" spellcheck="false" placeholder="Paste the key here" aria-label="Key for ' + esc(item.name) + '"><button class="primary" data-save>Save</button></div>' : '') + '</div>' +
        '<div class="nv-link-do">' + (item.key && state !== 'ok' ? '<button class="primary" data-connect>Connect</button>' : '') +
        (item.check ? '<button class="plain" data-check' + (busy.has(item.id) ? ' disabled' : '') + '>Check</button>' : '') + (item.open ? '<button class="plain" data-open="' + esc(item.open) + '">' + (state === 'ok' ? 'Change' : 'Set up') + '</button>' : '') +
        (item.user ? '<button class="plain" data-user>Whose accounts</button>' : '') +
        (item.settings ? '<button class="plain" data-settings>Open settings</button>' : '') + (item.remove ? '<button class="plain" data-remove>Remove</button>' : '') + '</div></div>';
    };
    pane.innerHTML = '<div class="nv-status nv-link-head"><div><b>' + total.connected + ' of ' + total.of + ' connected</b><span>' + esc(head) + '</span></div>' +
      '<button class="plain" data-check-all>' + icon('check') + 'Check everything</button></div>' +
      data.groups.map(([id, title]) => { const mine = data.items.filter(item => item.group === id); return mine.length ? '<h3>' + esc(title) + '</h3>' + mine.map(one).join('') : ''; }).join('') +
      '<p class="small">Keys and passwords are kept in Windows Credential Manager on this PC. They are never written to a file, a note or a chat.</p>';
    const redraw = () => { if (pane.isConnected && pane.querySelector('.nv-link')) connectTab(checked, busy); };
    const run = async id => {   // each answer is shown as soon as it arrives
      busy.add(id); delete checked[id]; redraw();
      try { checked[id] = await api('/api/connections', { action: 'check', id }); } catch (error) { checked[id] = { ok: false, status: error.message }; }
      busy.delete(id); redraw();
    };
    for (const line of pane.querySelectorAll('.nv-link')) {
      const id = line.dataset.id, item = data.items.find(found => found.id === id), box = line.querySelector('.nv-keyrow');
      const connect = line.querySelector('[data-connect]'), save = line.querySelector('[data-save]'), check = line.querySelector('[data-check]');
      if (connect) connect.onclick = () => { box.classList.remove('hidden'); connect.remove(); box.querySelector('input').focus(); };
      if (save) save.onclick = async () => {
        const input = box.querySelector('input'); if (!input.value.trim()) return input.focus();
        save.disabled = true; save.textContent = 'Checking…';
        try { speech = { ...speech, ...(await api('/api/speech', { action: 'key', which: item.key, value: input.value })) }; input.value = ''; voicesAt = 0; speaker.retry(); engineDown = {}; await loadSpeech(); notify(item.name + ' is connected.'); delete checked[id]; connectTab(checked, busy); }
        catch (error) { toast(error.message); save.disabled = false; save.textContent = 'Save'; }
      };
      if (box) box.querySelector('input').onkeydown = event => { if (event.key === 'Enter') { event.preventDefault(); save.click(); } };
      if (check) check.onclick = () => run(id);
      const remove = line.querySelector('[data-remove]');
      if (remove) remove.onclick = async () => {
        if (!(await N.confirmBox({ title: 'Remove the key for ' + item.name + '?', text: 'You can add it again at any time.', ok: 'Remove', danger: true }))) return;
        try { await api('/api/speech', { action: 'forget', which: item.key }); await loadSpeech(); delete checked[id]; connectTab(checked, busy); } catch (error) { toast(error.message); }
      };
      const whose = line.querySelector('[data-user]');
      if (whose) whose.onclick = async () => {   // at Composio, accounts are connected under a name ("user id"): usually "default"
        const user = await N.ask({ title: 'Whose accounts', label: 'The name your accounts are connected under at Composio (usually “default”)', value: item.user, ok: 'Save' });
        if (!user || user === item.user) return;
        try { await api('/api/connections', { action: 'accounts_user', user }); notify('Saved.'); connectTab(checked, busy); } catch (error) { toast(error.message); }
      };
      const open = line.querySelector('[data-open]'); if (open) open.onclick = () => show(open.dataset.open);
      const settings = line.querySelector('[data-settings]'); if (settings) settings.onclick = () => { d.close(); $('info')?.click(); };
    }
    const all = pane.querySelector('[data-check-all]');
    if (busy.size) { all.disabled = true; all.lastChild.textContent = 'Checking…'; }
    all.onclick = () => { for (const item of data.items) if (item.check && !busy.has(item.id)) run(item.id); };
  }
  // The holograms to choose from, each with its still picture. The one on screen stays until the new one is ready.
  function holograms(grid) {
    const core = window.NovaCore, face = document.querySelector('#nv-stage canvas'), light = () => document.documentElement.dataset.theme === 'light';
    if (!core) return;
    grid.innerHTML = core.all.map(one => '<button type="button" role="radio" data-holo-id="' + one.id + '"><img src="' + esc(core.picture(one.id, light())) + '" width="112" height="112" loading="lazy" alt=""><span>' + esc(one.name) + '</span><small></small></button>').join('');
    const buttons = [...grid.children], theme = new MutationObserver(() => { for (const b of buttons) b.querySelector('img').src = core.picture(b.dataset.holoId, light()); });
    const over = () => { theme.disconnect(); face?.removeEventListener('hologram', draw); face?.removeEventListener('nohologram', draw); removeEventListener('nv-holograms', anew); };
    const anew = () => { over(); if (grid.isConnected) holograms(grid); };      // (one its owner made was saved or deleted)
    const draw = () => {
      if (!grid.isConnected) return over();
      for (const b of buttons) {
        const on = b.dataset.holoId === core.id, waits = on && core.ok && core.shown !== core.id;
        b.setAttribute('aria-checked', String(on)); b.tabIndex = on ? 0 : -1; b.classList.toggle('waits', waits);
        b.querySelector('small').textContent = waits ? 'Getting it ready…' : on && !core.ok ? 'Shown as a picture on this computer' : core.all.find(one => one.id === b.dataset.holoId)?.line || '';
      }
      grid.dispatchEvent(new Event('drawn'));
    };
    const pick = b => { if (b.dataset.holoId !== core.id) { N.store.set('nv-hologram', b.dataset.holoId); core.choose(b.dataset.holoId); saved(); } draw(); };
    buttons.forEach((b, i) => {
      b.onclick = () => pick(b);
      b.onkeydown = event => {
        const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key], to = by ? buttons[(i + by + buttons.length) % buttons.length] : event.key === 'Home' ? buttons[0] : event.key === 'End' ? buttons.at(-1) : null;
        if (to) { event.preventDefault(); to.focus(); pick(to); }
      };
    });
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    face?.addEventListener('hologram', draw); face?.addEventListener('nohologram', draw); addEventListener('nv-holograms', anew); draw();
  }
  // Make it yours: how JARVIS looks, talks and is laid out (nova-custom.js).
  const appearanceTab = () => window.NovaCustom.open(pane, { holograms, go: show, dialog: d, part: within });
  // The older settings, shown in place: their own part of the page is lent to this section while it is on screen.
  const lent = { node: null, home: null, next: null };
  const giveBack = () => { if (!lent.node) return; lent.home?.insertBefore(lent.node, lent.next && lent.next.parentNode === lent.home ? lent.next : null); lent.node = null; };
  d.addEventListener('close', giveBack);
  // A section that needs to know how things are, before JARVIS has said it: shown as soon as it has. (It is on its way
  // already, so it is not asked for again.)
  const untilState = () => {
    pane.innerHTML = STARTING; const mine = showing;
    const look = () => { if (showing !== mine || !pane.isConnected) return; if (state) show(mine); else setTimeout(look, 200); };
    setTimeout(look, 200);
  };
  const olderTab = (section, before) => () => {
    giveBack();
    if (!state) return untilState();
    const node = document.getElementById('settings-body'), dlg = document.getElementById('settings-dialog');
    if (!node || !dlg || typeof window.openSettings !== 'function') { pane.innerHTML = '<p class="small">These settings could not be shown. Close Settings and open it again.</p>'; return; }
    lent.node = node; lent.home = node.parentNode; lent.next = node.nextSibling;
    window.openSettings(section);
    if (dlg.open) dlg.close();
    pane.replaceChildren(...(before ? [before()] : []), node);
  };
  // Advanced: the switch for the advanced tools in the window, and the expert controls themselves, here.
  const advancedTab = olderTab('usage', () => {
    const wrap = el('div', { class: 'nv-advanced' });
    const row = el('label', { class: 'assistant-check' }, '<input type="checkbox" data-advanced> <span>Show advanced tools in the window<small>The terminal, detailed diagnostics and every expert control, beside the chat.</small></span>');
    const box = row.querySelector('input'); box.checked = !document.body.classList.contains('everyday');
    box.onchange = () => { const toggle = document.getElementById('easy-experience'); if (toggle && box.checked === document.body.classList.contains('everyday')) toggle.click(); saved(); };
    const start = el('div', { class: 'nv-set-row' }, '<span><b>Getting started</b><small>Connect an AI, try a first request and test your microphone. Typing /setup opens it too.</small></span><button class="plain" type="button">Show</button>');
    start.querySelector('button').onclick = () => { d.close(); N.gettingStarted?.(); };
    const remove = el('div', { class: 'nv-set-row' }, '<span><b>Uninstall JARVIS</b><small>Removes the app and its shortcuts. Your notes, settings and chats are kept unless you choose otherwise.</small></span><button class="plain nv-danger" type="button">Uninstall…</button>');
    remove.querySelector('button').onclick = () => uninstall();
    wrap.append(row, start, remove);
    return wrap;
  });
  async function uninstall() {
    let plan; try { plan = await api('/api/uninstall', { action: 'plan' }); } catch (error) { return toast(error.message); }
    if (!plan.can) return toast(plan.why);
    const ask = dialog('<h2>Uninstall JARVIS?</h2><p>The app and its shortcuts are removed, and JARVIS closes.</p>' +
      '<label class="assistant-check"><input type="checkbox" data-del-data> <span>Also delete my settings and chats<small>' + esc(plan.data) + ' goes to the ' + esc(plan.bin) + '.</small></span></label>' +
      (plan.vault ? '<label class="assistant-check"><input type="checkbox" data-del-notes> <span>Also delete my notes<small>' + esc(plan.vault) + ' goes to the ' + esc(plan.bin) + '.</small></span></label>' : '') +
      '<p class="small">Keys you saved stay in ' + (plan.bin === 'Trash' ? 'the Keychain' : 'Windows Credential Manager') + '. To use JARVIS again, download and install it again.</p>' +
      '<div class="actions"><button class="plain" data-no>Cancel</button><button class="primary nv-danger" data-yes>Uninstall</button></div>');
    ask.querySelector('[data-no]').onclick = () => ask.close();
    ask.querySelector('[data-yes]').onclick = async () => {
      const yes = ask.querySelector('[data-yes]'); yes.disabled = true; yes.textContent = 'Uninstalling…';
      try {
        const r = await fetch('/api/uninstall', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-JCC-Token': TOKEN, 'X-JCC-Sure': 'uninstall' },
          body: JSON.stringify({ action: 'start', delete_data: !!ask.querySelector('[data-del-data]')?.checked, delete_notes: !!ask.querySelector('[data-del-notes]')?.checked }) });
        const answer = await r.json(); if (!r.ok) throw Error(answer.error || 'JARVIS could not be uninstalled.');
        ask.querySelector('.actions').innerHTML = '<p>JARVIS is being removed and will close in a moment. Thank you for trying it.</p>';
      } catch (error) { yes.disabled = false; yes.textContent = 'Uninstall'; toast(error.message); }
    };
  }
  const WAIT = '<p class="small nv-set-wait"><i class="nv-spin"></i>One moment…</p>', STARTING = '<p class="small nv-set-wait" role="status"><i class="nv-spin"></i>JARVIS is still starting. This fills in by itself.</p>';
  const tabs = { everyday: olderTab('app'), memory: olderTab('memory'), advanced: advancedTab, connect: connectTab, voice: voiceTab, models: modelsTab, skills: skillsTab, mods: modsTab, usage: usageTab, learned: learnedTab, assistant: assistantTab, people: peopleTab, email: emailTab,
    updates: updatesTab, appearance: appearanceTab };
  // A tab that has to ask for something says so while it waits: no tab is ever simply empty.
  const show = name => {
    giveBack();                // (a section that borrows the older settings page borrows it again)
    showing = name; d.querySelectorAll('.nv-set-tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === name)); pane.replaceChildren(); pane.scrollTop = 0; used = false; coming = name;
    d.querySelector('.nv-set-tabs .on')?.scrollIntoView({ block: 'nearest', inline: 'center' });
    if (d.open) { pane.classList.remove('nv-swap'); void pane.offsetWidth; pane.classList.add('nv-swap'); }     // (opening, the whole window comes in)
    d.querySelector('.nv-set-title').textContent = (SECTIONS.flat().find(([id]) => id === name) || [, ''])[1];
    if (!optionsKnown && NEEDS_OPTIONS.has(name)) {
      pane.innerHTML = STARTING; optionsRead.then(() => { if (showing === name && pane.isConnected && pane.querySelector('.nv-set-wait')) show(name); }); return;
    }
    tabs[name](); coming = '';
    setTimeout(() => { if (showing === name && pane.isConnected && !pane.firstChild) pane.innerHTML = WAIT; }, 120);
  };
  d.querySelectorAll('.nv-set-tabs button').forEach(b => b.onclick = () => show(b.dataset.tab));
  d.querySelector('[data-keys]').onclick = () => show('models');         // (keys are added there, under the accounts)
  // Search: the sections whose name or settings match what is typed; Enter opens the first of them.
  const search = d.querySelector('.nv-set-search input');
  let found = 0;
  search.oninput = () => {
    const q = search.value.trim().toLowerCase();
    d.querySelectorAll('.nv-set-tabs button').forEach(b => { const [id, label] = SECTIONS.flat().find(([x]) => x === b.dataset.tab); b.classList.toggle('hidden', !!q && !q.split(/\s+/).every(word => (label + ' ' + (FINDS[id] || '')).toLowerCase().includes(word))); });      // (every word, in any order)
    d.querySelectorAll('.nv-set-tabs hr').forEach(hr => hr.classList.toggle('hidden', !!q));
    const first = d.querySelector('.nv-set-tabs button:not(.hidden)'); d.querySelector('.nv-set-none').hidden = !!first;
    // (what was found is on screen as soon as typing rests)
    clearTimeout(found); if (q && first && !first.classList.contains('on')) found = setTimeout(() => { if (d.open && search.value.trim().toLowerCase() === q) { show(first.dataset.tab); seek(q); } }, 180);
    else if (q && first) seek(q);
  };
  // What was searched for is brought into view on its page and marked for a moment: the heading or the setting whose own
  // words hold every word typed. (A page is drawn a moment after it is shown, so it is looked for a few times.)
  let seeking = 0;
  const seek = q => {
    const words = q.split(/\s+/).filter(Boolean), mine = ++seeking; let tries = 0;
    const look = () => {
      if (mine !== seeking || !d.open || search.value.trim().toLowerCase() !== q) return;
      const hit = [...pane.querySelectorAll('h3, .assistant-check > span, label > b, .nv-row b')].find(node => { const text = node.textContent.toLowerCase(); return words.every(word => text.includes(word)); });
      if (hit) { pane.querySelectorAll('.nv-found').forEach(node => node.classList.remove('nv-found')); hit.classList.add('nv-found'); hit.scrollIntoView({ block: 'center' }); }
      else if (++tries < 12) setTimeout(look, 300);
    };
    setTimeout(look, 250);
  };
  search.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); d.querySelector('.nv-set-tabs button:not(.hidden)')?.click(); } };
  show(tabs[tab] ? tab : tab === 'usage' ? 'usage' : 'assistant');
  const here = d.querySelector('.nv-set-tabs .on'); if (here) here.autofocus = true;
  d.showModal(); here?.scrollIntoView({ block: 'nearest', inline: 'center' }); if (document.activeElement !== here) here?.focus({ preventScroll: true });   // (the keyboard starts at the section on screen, not at Close)
  // On screen already, from what was known. What may have changed since is read now, and the likeliest sections with it.
  const before = JSON.stringify(speech);
  loadSpeech().then(() => { if (d.open && optionsKnown && showing === 'voice' && !used && JSON.stringify(speech) !== before) voiceTab(); });
  READS.warm(LIKELY);
}
N.micSync = () => micSync();
N.hearName = async () => { speech = { ...speech, ...(await api('/api/speech', { action: 'settings', settings: { wake: true } })) }; await micSync(); };      // (setup: listen for "Hey JARVIS")
N.voiceSettings = openSettings; N.setVoice = setVoice;
N.voiceState = () => ({ phase, voiceMode, engine: engine(), listening: capture?.mode || '', turns: turns.size, focus: !!focus, speaking: speaker.active(), natural: speaker.natural(), muted, dictating, asking: !!confirmOpen }); N.speakText = text => { A.unlock(); speaker.hush(); speaker.say(text); };
N.sayNext = text => { if (voiceMode && !turns.size) capMe.textContent = text; if (options.speak && !muted) speaker.say(text); };      // (after what is being said, not instead of it)
N.hydratePictures = root => hydrate(root);

/* ---------- recordings attached to a chat are written out as text ---------- */
N.transcribe = async file => {
  if (file.size > 25_000_000) throw new Error('That recording is larger than 25 MB. Shorten it or use a smaller format such as MP3.');
  return (await post('/api/speech/transcribe?name=' + encodeURIComponent(file.name), await file.arrayBuffer())).text;
};

/* ---------- pictures made by the assistant ---------- */
const pictures = new Map();
async function hydrate(root) {
  for (const img of root.querySelectorAll('img[data-jarvis-image]:not([src])')) {
    const id = img.dataset.jarvisImage;
    try { if (!pictures.has(id)) { const d = await api('/api/voice/image?id=' + encodeURIComponent(id)); pictures.set(id, 'data:' + d.mime + ';base64,' + d.data); } img.src = pictures.get(id); } catch { img.alt = 'Picture unavailable'; }
  }
}
new MutationObserver(() => hydrate($('messages'))).observe($('messages'), { childList: true, subtree: true });

if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => {};
setPhase('idle'); pump();
// The helper starts listening a few seconds after a window opens. Asked again then: if it could not (no recogniser on
// this PC), the window listens for its name itself.
// Once JARVIS has been open a little while, so that the first press on Usage or Connections has something to show.
if (!body.classList.contains('nv-mini')) setTimeout(() => (window.requestIdleCallback || setTimeout)(() => READS.warm(LIKELY)), 8000);
speechRead = loadSpeech(); speechRead.then(() => { micSync(); if (speech.shortcuts?.wake_waits) setTimeout(() => loadSpeech().then(() => micSync()), 9000); });

/* ---------- the Update button (jcc/updates.py finds and checks updates; this shows them) ---------- */
// A small button in the top bar while there is something to do about an update, with a card under it. The app itself
// looks for new versions every ten minutes and tells open windows at once (the "update" event). The window only reads
// what the app already knows: a few seconds after opening, every half hour, when it comes back to the front after ten
// minutes, and when told. "Later" hides the button for a day, for that version.
const UP = { data: null, at: 0, shown: '' }, FROM_OFFLINE = document.getElementById('offline')?.textContent || '';
function upLater(version) { try { const later = JSON.parse(store.get('nv-update-later', '{}')); return later.v === version && later.until > Date.now(); } catch { return false; } }
function upState(u) {
  if (!u || u.managed || u.mode === 'off') return '';
  const result = u.result || {};
  if (u.installing) return 'installing';
  if (result.version && result.ok === false && store.get('nv-update-dismissed', '') !== result.version + ':' + result.at) return 'failed';
  if (u.downloading) return 'fetching';
  if (u.available && u.signed) return u.ready ? 'ready' : 'out';   // (a release not yet signed, or not signable, is told in Settings, Updates)
  return '';
}
// Release notes as they are written on GitHub: lines that start with "- " make a list, the others are paragraphs.
function upNotes(text) {
  let html = '', list = [];
  const flush = () => { if (list.length) html += '<ul>' + list.map(line => '<li>' + esc(line) + '</li>').join('') + '</ul>'; list = []; };
  for (const raw of String(text || '').split(/\r?\n/)) {
    const line = raw.trim(), point = line.match(/^[-*•]\s+(.*)$/);
    if (point) list.push(point[1]);
    else { flush(); if (line) html += '<p>' + esc(line.replace(/^#+\s*/, '')) + '</p>'; }
  }
  flush(); return html;
}
function upCard(pop, u = UP.data) {
  const st = upState(u), result = u.result || {}, v = esc(u.latest || '');
  const card = el('div', { class: 'nv-update-card' });
  const notes = u.notes && (st === 'ready' || st === 'out') ? '<details><summary>What’s new in ' + v + '</summary><div class="nv-update-notes-list">' + upNotes(u.notes) + '</div></details>' : '';
  if (st === 'failed') card.innerHTML = '<h4>The update to ' + esc(result.version) + ' did not work</h4><p>' +
    (result.rolled_back ? 'JARVIS went back to ' + esc(result.from || 'the version you had') + '. Nothing was lost.' : 'Nothing was lost.') + '</p>' +
    (result.problem ? '<p class="small">' + esc(result.problem) + '</p>' : '') +
    '<div class="nv-update-do"><button class="plain" type="button" data-up="dismiss">Dismiss</button><button class="primary" type="button" data-up="settings">See details</button></div>';
  else if (st === 'ready' || st === 'out') card.innerHTML = '<h4>JARVIS ' + v + ' is ' + (st === 'ready' ? 'ready' : 'out') + '</h4><p>' +
    (st === 'ready' ? (u.mode === 'auto' ? 'Installs the next time JARVIS starts. Or install it now.' : 'Install it when it suits you.') : 'Install and restart downloads it, then installs it.') + '</p>' + notes +
    '<div class="nv-update-do"><button class="plain" type="button" data-up="later">Later</button><button class="primary" type="button" data-up="install">Install and restart</button></div>';
  else card.innerHTML = '<h4>' + (st === 'installing' ? 'Installing JARVIS ' + esc(u.installing?.version || u.latest) : 'Downloading JARVIS ' + v) + '…</h4><p>' +
    (st === 'installing' ? 'This window reconnects by itself in a minute or two.' : 'This takes a moment.') + '</p>';
  card.querySelectorAll('[data-up]').forEach(b => b.onclick = () => upDo(b.dataset.up, u));
  pop.append(card);
}
const upChip = () => N.updateSlot?.querySelector('.nv-update-chip');
async function upDo(what, u) {
  N.closePop();
  if (what === 'later') store.set('nv-update-later', JSON.stringify({ v: u.latest, until: Date.now() + 24 * 3600 * 1000 }));
  else if (what === 'dismiss') store.set('nv-update-dismissed', (u.result?.version || '') + ':' + (u.result?.at || ''));
  else if (what === 'settings') { N.voiceSettings?.('updates'); return; }
  else if (what === 'install') {
    if (!(await N.confirmBox({ title: 'Install JARVIS ' + u.latest + ' now?', text: 'JARVIS closes, installs the new version and starts again. Your chats, notes, settings and keys are kept. This window reconnects by itself.', ok: 'Install and restart' }))) { upChip()?.focus(); return; }
    UP.data = { ...u, downloading: !u.ready }; upDraw();
    try { const now = await api('/api/updates', { action: 'install' }); store.set('nv-installing', JSON.stringify({ v: u.latest, at: Date.now() })); UP.data = now; }
    catch (error) { toast(error.message); UP.data = u; }
  }
  upDraw();
  if (what === 'install') upChip()?.focus();
}
function upDraw() {
  const slot = N.updateSlot, u = UP.data, st = upState(u); if (!slot) return;
  let installing = null; try { installing = JSON.parse(store.get('nv-installing', 'null')); } catch {}
  const off = document.getElementById('offline');
  if (off) off.textContent = installing && Date.now() - installing.at < 10 * 60 * 1000 ? 'Installing JARVIS ' + installing.v + '. This window reconnects by itself in a minute or two.' : FROM_OFFLINE || off.textContent;
  let b = upChip();
  if (!st || ((st === 'ready' || st === 'out') && upLater(u.latest))) { if (b?.getAttribute('aria-expanded') === 'true') N.closePop(); slot.replaceChildren(); UP.shown = ''; return; }
  const v = u.latest || '', label = { ready: 'Update', out: 'Update', fetching: 'Downloading…', installing: 'Installing…', failed: 'Update problem' }[st];
  const name = { ready: 'Update: JARVIS ' + v + ' is ready to install', out: 'Update: JARVIS ' + v + ' is out', fetching: 'Downloading JARVIS ' + v + '…',
    installing: 'Installing JARVIS ' + (u.installing?.version || v) + '…', failed: 'Update problem: the update to ' + (u.result?.version || '') + ' did not work' }[st];
  if (!b) {
    b = el('button', { class: 'nv-update-chip', type: 'button', 'aria-haspopup': 'dialog', 'aria-expanded': 'false' }); slot.replaceChildren(b);
    b.onclick = () => N.openPop(b, pop => upCard(pop), { right: true, card: true, label: 'Update' });
  }
  b.classList.toggle('warn', st === 'failed');
  b.setAttribute('aria-label', name);
  b.dataset.tip = st === 'ready' || st === 'out' ? 'JARVIS ' + v + ': what’s new, and install' : st === 'failed' ? 'See what happened' : name;
  if (b.dataset.look !== st + '|' + label) { b.dataset.look = st + '|' + label; b.innerHTML = icon(st === 'failed' ? 'warn' : 'down') + '<span>' + label + '</span>'; }
  // An open card follows the news: it is drawn again for what is true now.
  const now = st + '|' + v + '|' + (u.result?.at || '');
  if (UP.shown && UP.shown !== now && b.getAttribute('aria-expanded') === 'true') { N.closePop(); b.click(); }
  UP.shown = now;
}
async function upLoad() {
  if (MINI) return;
  let u; try { u = await api('/api/updates'); } catch { return; }
  UP.data = u; UP.at = Date.now();
  // A version that has just been installed: said once, with what is new in it.
  const result = u.result || {}, told = store.get('nv-update-told', '');
  if (result.version && result.ok && told !== 'done:' + result.version + ':' + result.at) {
    store.set('nv-update-told', 'done:' + result.version + ':' + result.at); store.set('nv-installing', 'null');
    const words = u.latest === result.version && u.notes ? u.notes : '';
    notify('Updated to JARVIS ' + result.version + '.', words ? 'What’s new' : '', () => {
      const d = dialog('<h2>What’s new in JARVIS ' + esc(result.version) + '</h2><div class="nv-update-notes-full">' + upNotes(words) + '</div><div class="actions"><button class="primary" type="button">Close</button></div>');
      d.querySelector('button').onclick = () => d.close();
    });
  } else if (result.version && result.ok === false) store.set('nv-installing', 'null');
  upDraw();
}
// "/update": look now, then show what there is.
N.updateNow = async () => {
  let u; try { u = await api('/api/updates', { action: 'check' }); } catch (error) { toast(error.message); return; }
  UP.data = u; UP.at = Date.now(); store.set('nv-update-later', '{}'); upDraw();
  const chip = upChip();
  if (chip) { if (chip.getAttribute('aria-expanded') !== 'true') chip.click(); }
  else if (u.managed) notify('This copy of JARVIS is ' + u.managed + ', so it is updated the way it was made.');
  else if (u.mode === 'off') notify('Updates are switched off. Settings, Updates turns them on.', 'Open', () => N.voiceSettings?.('updates'));
  else if (u.problem) notify(u.problem, 'Open Updates', () => N.voiceSettings?.('updates'));
  else notify('This is the newest version: JARVIS ' + u.current + '.');
};
setTimeout(upLoad, 8000);
setInterval(upLoad, 30 * 60 * 1000);
addEventListener('focus', () => { if (Date.now() - UP.at > 10 * 60 * 1000) upLoad(); });
loadServices(false);
// Opened by "Hey JARVIS" or the Talk shortcut. If something was already said, answer it; otherwise listen.
if (DIRECT && new URLSearchParams(location.search).has('listen')) setTimeout(() => pickUp(true), 600);
})();
