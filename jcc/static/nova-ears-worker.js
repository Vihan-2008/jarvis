/* NOVA ears: everything that hears, on this PC, off the window's main thread.

   Three small models run here with ONNX Runtime Web, loaded from this computer's own service (jcc/voicemodels.py):
   - Silero VAD: is someone speaking, every 32 ms.
   - openWakeWord "hey jarvis": was the name said (only while the wake word is switched on).
   - Smart Turn: once the person pauses, have they finished, or only paused mid-thought.
   Nothing here touches the network except to load those files from this computer. Sound is kept in memory only, for the
   last few seconds, so that what was said just before a turn began (or the name itself) is not lost.

   The window sends 20 ms pieces of 16 kHz 16-bit sound, and says what to listen for:
     idle    nothing but the room (so a turn can begin with what was just said)
     wake    the name, and nothing is kept or sent anywhere unless it is heard
     turn    someone is expected to speak: the whole turn is returned when they have finished
     barge   JARVIS is speaking: only a person talking over it, for long enough, counts
     dictate like turn, with longer pauses allowed
   and gets back: ready, error, wake, start, end (with the sound of the turn), soft (someone began over JARVIS), drop, and
   within a turn pause (the first moment of quiet, with the sound so far) and resume (they went on speaking).

   A second copy of this worker writes down what was said, for those with no transcription key: Moonshine (MIT), told
   'write-load' and then 'write' with a turn's sound; it answers 'written' with the text. (A copy of its own, so that
   listening for the name and for talking over JARVIS goes on while a turn is written down.)

   A third copy says whose voice it was, for those who switched that on (jcc/voiceprint.py): told 'whose-load' and then
   'whose' with a turn's sound, it answers 'voice' with 512 numbers that describe the voice, and how much speech there was. */
'use strict';
const RATE = 16000, VAD_N = 512, VAD_CTX = 64, STEP = 1280;
const RING_S = 12;                                  // seconds of sound kept in memory (a turn that is being spoken keeps its own, however long)
let rt = null, vad = null, turnModel = null, wakeMel = null, wakeEmbed = null, wakeModel = null, wakeInput = '';
let mode = 'idle', opts = {}, wakeOn = false, loading = null;

// ---------------------------------------------------------------- the last seconds of sound
const ring = new Int16Array(RATE * RING_S);
let total = 0;                                      // samples that have arrived since this worker began (the ring's clock)
let clock = 0;                                      // how far the models have listened, on the same clock (turns are judged by this)
function put(piece) { for (let i = 0; i < piece.length; i++) ring[(total + i) % ring.length] = piece[i]; total += piece.length; }
function slice(from, to) {                          // samples [from, to) by the clock above; what is no longer kept is silence
  from = Math.max(from, total - ring.length, 0); to = Math.min(to, total);
  const out = new Int16Array(Math.max(0, to - from));
  for (let i = 0; i < out.length; i++) out[i] = ring[(from + i) % ring.length];
  return out;
}

// ---------------------------------------------------------------- loading
function runtime() {                                // ONNX Runtime Web, single-threaded (the window is not cross-origin isolated)
  if (rt) return;
  importScripts('/voice-models/ort.wasm.min.js');
  rt = self.ort;
  rt.env.wasm.wasmPaths = '/voice-models/';
  rt.env.wasm.numThreads = 1;
  rt.env.logLevel = 'error';
}
const make = name => rt.InferenceSession.create('/voice-models/' + name, { executionProviders: ['wasm'], graphOptimizationLevel: 'all' });
async function load(want) {
  runtime();
  if (!vad) { vad = await make('silero_vad.onnx'); vadReset(); }
  if (!turnModel) turnModel = await make('smart-turn-v3.2-cpu.onnx');
  if (want.wake && !wakeModel) {
    [wakeMel, wakeEmbed, wakeModel] = await Promise.all([make('melspectrogram.onnx'), make('embedding_model.onnx'), make('hey_jarvis_v0.1.onnx')]);
    wakeInput = wakeModel.inputNames[0];
    await wakeReset();
  }
}

// ---------------------------------------------------------------- Silero VAD
let vadState = null, vadContext = new Float32Array(VAD_CTX), vadPending = new Float32Array(0), vadBusy = false;
const vadRate = new BigInt64Array([16000n]);
let prob = 0, probAt = 0;                           // the newest speech probability, and the sample it was measured at
const probs = [];                                   // [sample, probability] for the last few seconds
function vadReset() { vadState = new Float32Array(2 * 128); vadContext = new Float32Array(VAD_CTX); }
async function vadRun(chunk) {
  const input = new Float32Array(VAD_CTX + VAD_N);
  input.set(vadContext, 0); input.set(chunk, VAD_CTX);
  const out = await vad.run({ input: new rt.Tensor('float32', input, [1, input.length]), state: new rt.Tensor('float32', vadState, [2, 1, 128]),
    sr: new rt.Tensor('int64', vadRate, []) });
  vadState = out.stateN.data.slice(0); vadContext = input.slice(input.length - VAD_CTX);
  return out.output.data[0];
}

// ---------------------------------------------------------------- openWakeWord "hey jarvis"
let wakeRaw = new Float32Array(0), wakeLeft = new Int16Array(0), spectrum = [], features = [], wakeHits = 0, wakeQuietUntil = 0;
async function melOf(samples) {
  const out = await wakeMel.run({ [wakeMel.inputNames[0]]: new rt.Tensor('float32', samples, [1, samples.length]) });
  const t = out[wakeMel.outputNames[0]], rows = t.data.length / 32, frames = [];
  for (let r = 0; r < rows; r++) { const f = new Float32Array(32); for (let c = 0; c < 32; c++) f[c] = t.data[r * 32 + c] / 10 + 2; frames.push(f); }
  return frames;
}
async function embedOf(window76) {
  const flat = new Float32Array(76 * 32);
  window76.forEach((f, i) => flat.set(f, i * 32));
  const out = await wakeEmbed.run({ input_1: new rt.Tensor('float32', flat, [1, 76, 32, 1]) });
  return Float32Array.from(out[wakeEmbed.outputNames[0]].data);
}
async function wakeReset() {
  // The model wants a second and a half of history. It starts from the features of soft noise, as openWakeWord does.
  let seed = 7; const rnd = () => { seed = (seed * 1103515245 + 12345) >>> 0; return seed / 4294967296; };
  const noise = new Float32Array(RATE * 4); for (let i = 0; i < noise.length; i++) noise[i] = Math.floor(rnd() * 2000) - 1000;
  const spec = await melOf(noise);
  features = [];
  for (let at = 0; at + 76 <= spec.length; at += 8) features.push(await embedOf(spec.slice(at, at + 76)));
  spectrum = Array.from({ length: 76 }, () => new Float32Array(32).fill(1));
  wakeRaw = new Float32Array(0); wakeLeft = new Int16Array(0); wakeHits = 0;
}
async function wakeFeed(piece) {
  const data = new Int16Array(wakeLeft.length + piece.length); data.set(wakeLeft, 0); data.set(piece, wakeLeft.length);
  const whole = Math.floor(data.length / STEP) * STEP; wakeLeft = data.slice(whole);
  let best = 0;
  for (let at = 0; at < whole; at += STEP) {
    const step = data.subarray(at, at + STEP), raw = new Float32Array(Math.min(wakeRaw.length + STEP, RATE * 3));
    const keep = raw.length - STEP; raw.set(wakeRaw.subarray(wakeRaw.length - keep), 0); for (let i = 0; i < STEP; i++) raw[keep + i] = step[i];
    wakeRaw = raw;
    const newest = await melOf(wakeRaw.slice(Math.max(0, wakeRaw.length - STEP - 480)));
    spectrum.push(...newest); if (spectrum.length > 970) spectrum.splice(0, spectrum.length - 970);
    features.push(await embedOf(spectrum.slice(-76))); if (features.length > 120) features.splice(0, features.length - 120);
    const last = features.slice(-16), flat = new Float32Array(16 * 96); last.forEach((f, i) => flat.set(f, i * 96));
    const out = await wakeModel.run({ [wakeInput]: new rt.Tensor('float32', flat, [1, 16, 96]) });
    best = Math.max(best, out[wakeModel.outputNames[0]].data[0]);
  }
  return best;
}

// ---------------------------------------------------------------- Smart Turn (Whisper features of the last 8 s)
const N_FFT = 400, HOP = 160, BINS = 201, MELS = 80, FRAMES = 800, SPAN = RATE * 8;
const hann = Float32Array.from({ length: N_FFT }, (_, n) => 0.5 - 0.5 * Math.cos(2 * Math.PI * n / N_FFT));   // periodic, as Whisper's
// A fast Fourier transform for 400 points (4 x 4 x 5 x 5). Worked out the plain way, the 800 frames took a third of a second,
// and that was a third of a second more after the last word before JARVIS did anything.
const FACTORS = [4, 4, 5, 5], TW = 2 * Math.PI / N_FFT;
const cosT = Float64Array.from({ length: N_FFT }, (_, i) => Math.cos(TW * i)), sinT = Float64Array.from({ length: N_FFT }, (_, i) => -Math.sin(TW * i));
let fftRe = new Float64Array(N_FFT), fftIm = new Float64Array(N_FFT), nextRe = new Float64Array(N_FFT), nextIm = new Float64Array(N_FFT);
function fft() {                                    // in fftRe/fftIm, answered in the same two (Stockham: no reordering at the end)
  let done = 1;
  for (const r of FACTORS) {
    const m = N_FFT / (done * r);
    for (let k = 0; k < done; k++) for (let j = 0; j < m; j++) for (let q = 0; q < r; q++) {
      let re = 0, im = 0;
      for (let p = 0; p < r; p++) {
        const from = (k * r + p) * m + j;           // (sub-transform k, its p-th part, position j)
        const t = (p * (k + q * done) * m) % N_FFT, c = cosT[t], d = sinT[t];
        re += fftRe[from] * c - fftIm[from] * d; im += fftRe[from] * d + fftIm[from] * c;
      }
      nextRe[(k + q * done) * m + j] = re; nextIm[(k + q * done) * m + j] = im;
    }
    [fftRe, nextRe] = [nextRe, fftRe]; [fftIm, nextIm] = [nextIm, fftIm]; done *= r;
  }
}
const melBank = (() => {           // Slaney-style, as Whisper's feature extractor
  const fft = Float64Array.from({ length: BINS }, (_, i) => i * RATE / N_FFT);
  const maxMel = 45.245640471924965, fsp = 200 / 3, minLogHz = 1000, minLogMel = minLogHz / fsp, step = Math.log(6.4) / 27;
  const freqs = Float64Array.from({ length: MELS + 2 }, (_, i) => { const m = maxMel * i / (MELS + 1); return m >= minLogMel ? minLogHz * Math.exp(step * (m - minLogMel)) : fsp * m; });
  const bank = new Float32Array(MELS * BINS);
  for (let m = 0; m < MELS; m++) {
    const enorm = 2 / (freqs[m + 2] - freqs[m]);
    for (let b = 0; b < BINS; b++) {
      const lower = -(freqs[m] - fft[b]) / (freqs[m + 1] - freqs[m]), upper = (freqs[m + 2] - fft[b]) / (freqs[m + 2] - freqs[m + 1]);
      bank[m * BINS + b] = Math.max(0, Math.min(lower, upper)) * enorm;
    }
  }
  return bank;
})();
// Each mel band only looks at a few of the bins: from where to where.
const melSpan = Array.from({ length: MELS }, (_, m) => {
  let from = 0, to = BINS; const at = b => melBank[m * BINS + b];
  while (from < BINS && !at(from)) from++; while (to > from && !at(to - 1)) to--;
  return [from, to];
});
function melPair(a, b, scale) {                     // two frames of N_FFT samples at once (sound has no imaginary part, so the second goes there)
  for (let n = 0; n < N_FFT; n++) { const w = hann[n] * scale; fftRe[n] = a[n] * w; fftIm[n] = b[n] * w; }
  fft();
  const powerA = new Float64Array(BINS), powerB = new Float64Array(BINS);
  for (let k = 0; k < BINS; k++) {
    const o = (N_FFT - k) % N_FFT, ar = (fftRe[k] + fftRe[o]) / 2, ai = (fftIm[k] - fftIm[o]) / 2, br = (fftIm[k] + fftIm[o]) / 2, bi = (fftRe[o] - fftRe[k]) / 2;
    powerA[k] = ar * ar + ai * ai; powerB[k] = br * br + bi * bi;
  }
  return [powerA, powerB].map(power => {
    const mel = new Float32Array(MELS);
    for (let m = 0; m < MELS; m++) { let s = 0; const base = m * BINS, [from, to] = melSpan[m]; for (let i = from; i < to; i++) s += melBank[base + i] * power[i]; mel[m] = s; }
    return mel;
  });
}
// The features Smart Turn was trained on: the last 8 s, zeros in front, normalised to zero mean and unit variance, then
// Whisper's log-mel (n_fft 400, hop 160, centred with reflection, the last frame dropped). Frames that are only padding
// are all the same, so they are worked out once.
function whisperFeatures(audio) {                   // audio: Float32Array (samples / 32768), any length
  const x = new Float32Array(SPAN);
  const take = audio.subarray(Math.max(0, audio.length - SPAN)); x.set(take, SPAN - take.length);
  let mean = 0; for (let i = 0; i < SPAN; i++) mean += x[i]; mean /= SPAN;
  let v = 0; for (let i = 0; i < SPAN; i++) { const d = x[i] - mean; v += d * d; } v /= SPAN;
  const scale = 1 / Math.sqrt(v + 1e-7);
  for (let i = 0; i < SPAN; i++) x[i] -= mean;
  const half = N_FFT / 2, at = i => (i < 0 ? x[-i] : i >= SPAN ? x[2 * SPAN - 2 - i] : x[i]);   // reflection at both ends
  const firstReal = SPAN - take.length, out = new Float32Array(MELS * FRAMES), logs = new Float32Array(MELS * FRAMES);
  const bufs = [new Float32Array(N_FFT), new Float32Array(N_FFT)];
  let padMel = null, maxLog = -Infinity, held = -1;
  const write = (f, mel) => { for (let m = 0; m < MELS; m++) { const l = Math.log10(Math.max(mel[m], 1e-10)); logs[m * FRAMES + f] = l; if (l > maxLog) maxLog = l; } };
  for (let f = 0; f < FRAMES; f++) {
    const start = f * HOP - half;
    if (start + N_FFT <= firstReal && -start <= firstReal) {     // only padding (reflected padding is padding too)
      if (!padMel) { bufs[0].fill(-mean); padMel = melPair(bufs[0], bufs[0], scale)[0]; }
      write(f, padMel); continue;
    }
    const buf = bufs[held < 0 ? 0 : 1]; for (let n = 0; n < N_FFT; n++) buf[n] = at(start + n);
    if (held < 0 && f < FRAMES - 1) { held = f; continue; }
    const [one, two] = melPair(bufs[0], held < 0 ? bufs[0] : bufs[1], scale);
    if (held < 0) write(f, one); else { write(held, one); write(f, two); held = -1; }
  }
  for (let i = 0; i < logs.length; i++) out[i] = (Math.max(logs[i], maxLog - 8) + 4) / 4;
  return out;
}
async function finished(audio) {                    // the probability that the turn is over
  const feats = whisperFeatures(audio);
  const out = await turnModel.run({ input_features: new rt.Tensor('float32', feats, [1, MELS, FRAMES]) });
  return out[turnModel.outputNames[0]].data[0];
}

// ---------------------------------------------------------------- turns
// A turn: speech begins (enough of it in a row), pauses, and ends when Smart Turn says it is finished, or when the pause
// has gone on too long. Settings (all overridable by the window): see DEF.
const DEF = { startMs: 96, threshold: 0.5, endThreshold: 0.35, askMs: 100, pauseMs: 200, patientMs: 900, waitMs: 1500, capMs: 3000, minMs: 250, maxMs: 30000,
  preMs: 300, patienceMs: 8000, softMs: 150, bargeMs: 400, bargeThreshold: 0.7, turnSure: 0.5 };
let turn = null;                                    // { begun, voiced, lastVoice, checked, checking, started }
// ms of quiet at which Smart Turn is asked whether the turn is over. (It takes a quarter of a second to answer on a busy PC,
// and is as sure after a tenth of a second of quiet as after a fifth, so it is asked early; the turn still never ends
// before pauseMs of quiet.)
const CHECKS = [100, 300, 600, 900];
let run = 0, listenFrom = 0;
function cfg(name) { return opts[name] ?? DEF[name]; }
function ms(samples) { return samples * 1000 / RATE; }
function samplesOf(msValue) { return Math.round(msValue * RATE / 1000); }
function startTurn(at, named) {
  turn = { begun: Math.max(0, at - samplesOf(cfg('preMs'))), voiced: 0, lastVoice: clock, checked: 0, checking: false, soft: false, started: clock,
    named: named ? clock : 0, sure: 0, told: false, patient: false, parts: null };
  turn.parts = [slice(turn.begun, total)]; turn.begun = total - turn.parts[0].length;
  if (named) turn.voiced = probs.filter(([s, p]) => s >= at && p >= cfg('threshold')).length * VAD_N;
  if (mode !== 'barge') post({ type: 'start', at: turn.begun });
}
function soundOf(t) {                                // the whole turn so far, from its first moment
  const out = new Int16Array(Math.max(0, clock - t.begun)); let at = 0;
  for (const part of t.parts) { if (at >= out.length) break; out.set(part.length > out.length - at ? part.subarray(0, out.length - at) : part, at); at += part.length; }
  return out;
}
function endTurn(reason, p) {
  const t = turn; turn = null; run = 0;
  const sound = soundOf(t);
  post({ type: 'end', reason, turn: p, sound, began: t.begun, now: clock, voicedMs: ms(t.voiced), named: !!t.named }, [sound.buffer]);
}
function drop(reason) { turn = null; run = 0; post({ type: 'drop', reason }); }
async function onVad(p, at) {
  prob = p; probAt = at; probs.push([at, p]); while (probs.length && probs[0][0] < at - RATE * 3) probs.shift();
  if (mode === 'idle' || mode === 'wake') { turn = null; return; }
  const speech = p >= cfg(mode === 'barge' ? 'bargeThreshold' : 'threshold') || (turn && p >= cfg('endThreshold'));
  if (!turn) {
    run = speech ? run + VAD_N : 0;
    if (run >= samplesOf(mode === 'barge' ? cfg('softMs') : cfg('startMs'))) {
      startTurn(at - run);
      if (mode === 'barge') { turn.soft = true; post({ type: 'soft', at }); }
    } else if (mode !== 'barge' && clock - listenFrom > samplesOf(cfg('patienceMs'))) { listenFrom = clock; post({ type: 'silent' }); }
    return;
  }
  if (speech) {
    turn.voiced += VAD_N; turn.lastVoice = at + VAD_N; turn.patient = false;
    if (turn.told) { turn.told = false; post({ type: 'resume' }); }
  }
  const length = ms(clock - turn.begun), quiet = ms(clock - turn.lastVoice);
  if (mode === 'barge') {
    if (turn.voiced >= samplesOf(cfg('bargeMs'))) { mode = 'turn'; post({ type: 'barge', at: turn.begun }); return; }
    if (quiet >= 300) { drop('short'); return; }       // a cough or a word of the TV: JARVIS carries on
    return;
  }
  if (length >= cfg('maxMs')) return endTurn('long', null);
  if (!speech && quiet >= cfg('askMs')) {
    if (ms(turn.voiced) < cfg('minMs')) { if (quiet >= 600) drop('short'); return; }
    if (quiet >= cfg('waitMs') + cfg('pauseMs') || quiet >= cfg('capMs')) return endTurn('pause', null);
    // Only the name so far ("Hey Jarvis..."): what they want is still to come, so the turn is not over at this pause.
    if (turn.named && turn.lastVoice <= turn.named + samplesOf(300)) return;
    // What was written down stopped at a comma, so the window took the turn up again: the rest is given a moment to come.
    if (turn.patient) { if (quiet >= cfg('patientMs')) endTurn('pause', null); return; }
    if (!turn.told) { turn.told = true; const sound = soundOf(turn); post({ type: 'pause', sound, began: turn.begun, now: clock }, [sound.buffer]); }
    if (cfg('turnSure') > 1) return;                   // (dictation: only the length of the pause ends it)
    // Asked again after longer quiet: the same words can sound unfinished a moment after they stop and plainly finished
    // a little later (measured: 0.05, then 0.6, then 0.9).
    if (turn.checked !== turn.lastVoice) { turn.asked = []; turn.sure = 0; }
    const due = CHECKS.findIndex(at => quiet >= at && !turn.asked.includes(at));
    if (!turn.checking && due >= 0 && turn.sure < cfg('turnSure')) {
      turn.checking = true; turn.checked = turn.lastVoice; turn.asked.push(CHECKS[due]);
      // A turn begun by the name is judged on what came after it: the name and the pause after it read as a sentence
      // that has ended.
      const mine = turn, audio = slice(turn.named || turn.begun, clock), f = new Float32Array(audio.length);
      for (let i = 0; i < audio.length; i++) f[i] = audio[i] / 32768;
      let p2 = 0; const t0 = performance.now();
      try { p2 = await finished(f); } catch (error) { post({ type: 'log', text: 'turn: ' + error.message }); p2 = 0; }
      post({ type: 'turnp', p: p2, ms: performance.now() - t0 });
      if (turn !== mine) return;
      mine.checking = false; mine.sure = p2;
    }
    // Over, once it has been quiet for long enough and what arrived while the model was thinking has been listened to
    // as well: someone who went straight on is not cut off. (A PC that cannot keep up does not wait for ever.)
    if (turn.sure >= cfg('turnSure') && turn.lastVoice === turn.checked && quiet >= cfg('pauseMs') && (queue.length <= 1 || quiet >= cfg('pauseMs') + 500)) return endTurn('finished', turn.sure);
  }
}

// ---------------------------------------------------------------- the sound as it arrives
let queue = [], working = false;
async function pump() {
  if (working) return; working = true;
  try {
    while (queue.length) {
      const [piece, before] = queue.shift();
      // Silero takes 512-sample chunks.
      const f = new Float32Array(vadPending.length + piece.length); f.set(vadPending, 0);
      for (let i = 0; i < piece.length; i++) f[vadPending.length + i] = piece[i] / 32768;
      let at = 0;
      for (; at + VAD_N <= f.length; at += VAD_N) {
        const p = await vadRun(f.subarray(at, at + VAD_N));
        clock = before - vadPending.length + at + VAD_N;
        await onVad(p, before - vadPending.length + at);
      }
      vadPending = f.slice(at);
      if (wakeOn && wakeModel && mode === 'wake' && Date.now() >= wakeQuietUntil) {
        const score = await wakeFeed(piece);
        const recentSpeech = probs.some(([s, p]) => s > clock - RATE && p >= 0.5);
        wakeHits = score >= (opts.wakeThreshold ?? 0.5) ? wakeHits + 1 : 0;
        if ((wakeHits >= 2 || score >= (opts.wakeSure ?? 0.8)) && recentSpeech) {
          wakeHits = 0; wakeQuietUntil = Date.now() + 2000;
          // What is said next is a turn, and it began with the name: the last second and a half is part of it.
          mode = 'turn'; listenFrom = clock;
          turn = null; run = 0; startTurn(clock - samplesOf(1500) + samplesOf(cfg('preMs')), true);
          post({ type: 'wake', score, at: clock });
        }
      } else if (wakeModel && mode !== 'wake') { wakeHits = 0; }
      if (queue.length > 50) { queue.splice(0, queue.length - 50); vadPending = new Float32Array(0); }   // never fall behind by more than a second
    }
  } catch (error) { post({ type: 'error', text: String(error && error.message || error) }); }
  working = false;
}

// ---------------------------------------------------------------- Moonshine: writing down what was said
// An encoder reads the whole turn once; a decoder then writes it a word-piece at a time (greedy, with its cache).
let moonEnc = null, moonDec = null, moonVocab = null, writing = Promise.resolve(), newestWrite = 0;
const MOON_LAYERS = 8, MOON_HEADS = 8, MOON_DIM = 52, MOON_EOS = 2, MOON_START = 1;
async function writeLoad() {
  runtime();
  if (!moonEnc) [moonEnc, moonDec] = await Promise.all([make('moonshine-encoder.onnx'), make('moonshine-decoder.onnx')]);
  if (!moonVocab) {
    const tok = await (await fetch('/voice-models/moonshine-tokenizer.json')).json();
    moonVocab = [];
    for (const [piece, id] of Object.entries(tok.model.vocab)) moonVocab[id] = piece;
    for (const added of tok.added_tokens || []) moonVocab[added.id] = added.special ? '' : added.content;
  }
}
function moonText(ids) {                            // SentencePiece pieces back to text: "\u2581" is a space, <0x..> a byte
  const bytes = [], enc = new TextEncoder();
  for (const id of ids) {
    const piece = moonVocab[id] || '';
    const b = /^<0x([0-9A-Fa-f]{2})>$/.exec(piece);
    if (b) bytes.push(parseInt(b[1], 16)); else bytes.push(...enc.encode(piece.replace(/\u2581/g, ' ')));
  }
  return new TextDecoder().decode(new Uint8Array(bytes)).trim();
}
// Moonshine was taught on speech, not on the quiet around it: a second of nothing in the middle ("Hey Jarvis ... what time
// is it") makes it stop writing there. So the quiet before, between and after the words is cut down to a moment.
function tighten(audio) {
  const F = 320, n = Math.floor(audio.length / F), level = new Float32Array(n);
  let peak = 0;
  for (let f = 0; f < n; f++) { let s = 0; for (let i = f * F; i < (f + 1) * F; i++) s += audio[i] * audio[i]; level[f] = Math.sqrt(s / F); if (level[f] > peak) peak = level[f]; }
  if (!peak) return audio;
  const floor = Math.max(0.004, peak * 0.06), voiced = Array.from(level, v => v > floor);
  const near = f => { for (let d = -8; d <= 8; d++) if (voiced[f + d]) return true; return false; };   // within 160 ms of a word
  const out = []; let quiet = 0, started = false;
  for (let f = 0; f < n; f++) {
    if (near(f)) { started = true; quiet = 0; out.push(audio.subarray(f * F, (f + 1) * F)); }
    else if (started && ++quiet <= 10) out.push(audio.subarray(f * F, (f + 1) * F));            // a pause between words stays 200 ms at most
  }
  const joined = new Float32Array(out.length * F + F * 10);                                         // and a moment of quiet at the end
  out.forEach((piece, i) => joined.set(piece, i * F));
  return joined;
}
const breath = () => new Promise(done => { const line = new MessageChannel(); line.port1.onmessage = () => { line.port1.close(); done(); }; line.port2.postMessage(0); });      // (what was asked meanwhile is seen)
async function write(sound, left) {                 // sound: Int16Array at 16 kHz. Returns the text. left(): nobody waits for it any more.
  const given = async () => { if (left) { await breath(); if (left()) throw new Error('Left for newer words.'); } };
  await given();
  const audio = tighten(Float32Array.from(sound, s => s / 32768));
  if (audio.length < RATE * 0.3) return '';
  const enc = await moonEnc.run({ input_values: new rt.Tensor('float32', audio, [1, audio.length]) });
  const hidden = enc[moonEnc.outputNames[0]];
  const past = {}, empty = new Float32Array(0);
  for (const name of moonDec.inputNames) if (name.startsWith('past_key_values')) past[name] = new rt.Tensor('float32', empty, [1, MOON_HEADS, 0, MOON_DIM]);
  const ids = [MOON_START], limit = Math.ceil(audio.length / RATE * 6.5) + 10;
  for (let step = 0; step < limit; step++) {
    await given();
    const out = await moonDec.run({ input_ids: new rt.Tensor('int64', new BigInt64Array([BigInt(ids[ids.length - 1])]), [1, 1]),
      encoder_hidden_states: hidden, use_cache_branch: new rt.Tensor('bool', new Uint8Array([step > 0 ? 1 : 0]), [1]), ...past });
    const logits = out.logits.data, size = logits.length;
    let best = 0, bestV = -Infinity;
    for (let i = 0; i < size; i++) if (logits[i] > bestV) { bestV = logits[i]; best = i; }
    for (const name of moonDec.outputNames) {
      if (!name.startsWith('present')) continue;
      if (step === 0 || name.includes('.decoder.')) past[name.replace('present', 'past_key_values')] = out[name];   // (the encoder's part is made once)
    }
    if (best === MOON_EOS) break;
    ids.push(best);
    // A model that loops on itself ("the the the ...") is stopped: eight of the same piece in a row is never speech.
    if (ids.length > 9 && ids.slice(-8).every(x => x === best)) break;
  }
  return moonText(ids.slice(1));
}

// ---------------------------------------------------------------- CAM++: whose voice it was
// The same steps as in jcc/voiceprint.py: only the parts with speech in them, 80 bands as Kaldi makes them, their average taken off.
let whoseModel = null, whoseBands = null, whoseQueue = Promise.resolve();
const WHOSE_MOST = 4, WHOSE_WIN = Float64Array.from({ length: 400 }, (_, i) => 0.54 - 0.46 * Math.cos(2 * Math.PI * i / 399));
async function whoseLoad() {
  runtime();
  if (!vad) { vad = await make('silero_vad.onnx'); vadReset(); }
  if (!whoseModel) whoseModel = await make('campplus.onnx');
}
function whoseMel() {
  const mel = f => 1127 * Math.log(1 + f / 700), low = mel(20), step = (mel(8000) - low) / 81;
  return Array.from({ length: 80 }, (_, i) => {
    const a = low + i * step, b = a + step, c = b + step, w = []; let from = -1;
    for (let k = 0; k < 256; k++) { const at = mel(k * RATE / 512), v = Math.min((at - a) / (b - a), (c - at) / (c - b)); if (v > 0) { if (from < 0) from = k; w.push(v); } }
    return [Math.max(0, from), Float64Array.from(w)];
  });
}
const re512 = new Float64Array(512), im512 = new Float64Array(512);
const COS512 = Float64Array.from({ length: 256 }, (_, i) => Math.cos(2 * Math.PI * i / 512)), SIN512 = Float64Array.from({ length: 256 }, (_, i) => Math.sin(2 * Math.PI * i / 512));
function fft512() {                                 // in place
  for (let i = 1, j = 0; i < 512; i++) { let bit = 256; for (; j & bit; bit >>= 1) j ^= bit; j ^= bit; if (i < j) { let t = re512[i]; re512[i] = re512[j]; re512[j] = t; t = im512[i]; im512[i] = im512[j]; im512[j] = t; } }
  for (let size = 2; size <= 512; size <<= 1) for (let at = 0, half = size >> 1, step = 512 / size; at < 512; at += size) for (let k = 0; k < half; k++) {
    const c = COS512[k * step], s = SIN512[k * step], a = at + k, b = a + half, r = re512[b] * c + im512[b] * s, i = im512[b] * c - re512[b] * s;
    re512[b] = re512[a] - r; im512[b] = im512[a] - i; re512[a] += r; im512[a] += i;
  }
}
function whoseFeatures(sound) {                     // sound: samples as 16-bit numbers. Returns [frames, frames * 80 numbers]
  whoseBands = whoseBands || whoseMel();
  const frames = 1 + Math.floor((sound.length - 400) / 160), out = new Float32Array(frames * 80), sum = new Float64Array(80);
  for (let f = 0; f < frames; f++) {
    const at = f * 160; let mean = 0; for (let i = 0; i < 400; i++) mean += sound[at + i]; mean /= 400;
    re512.fill(0); im512.fill(0);
    for (let i = 0; i < 400; i++) { const x = sound[at + i] - mean; re512[i] = (i ? x - 0.97 * (sound[at + i - 1] - mean) : x * 0.03) * WHOSE_WIN[i]; }
    fft512();
    for (let b = 0; b < 80; b++) { const [from, w] = whoseBands[b]; let e = 0; for (let k = 0; k < w.length; k++) e += w[k] * (re512[from + k] ** 2 + im512[from + k] ** 2); e = Math.log(Math.max(e, 1.1920929e-07)); out[f * 80 + b] = e; sum[b] += e; }
  }
  for (let f = 0; f < frames; f++) for (let b = 0; b < 80; b++) out[f * 80 + b] -= sum[b] / frames;
  return [frames, out];
}
async function whose(sound) {                       // {voice, seconds}: voice is null where too little was said to tell
  vadReset();
  const kept = [], chunk = new Float32Array(VAD_N);
  for (let at = 0; at + VAD_N <= sound.length && kept.length * VAD_N < WHOSE_MOST * RATE; at += VAD_N) {
    for (let i = 0; i < VAD_N; i++) chunk[i] = sound[at + i] / 32768;
    if (await vadRun(chunk) >= 0.5) kept.push(sound.subarray(at, at + VAD_N));
  }
  const words = new Int16Array(kept.length * VAD_N), seconds = words.length / RATE; kept.forEach((p, i) => words.set(p, i * VAD_N));
  if (seconds < 0.4) return { voice: null, seconds };
  const [frames, bands] = whoseFeatures(words);
  const out = (await whoseModel.run({ [whoseModel.inputNames[0]]: new rt.Tensor('float32', bands, [1, frames, 80]) }))[whoseModel.outputNames[0]].data;
  let length = 0; for (const v of out) length += v * v; length = Math.sqrt(length) || 1;
  return { voice: Float32Array.from(out, v => v / length), seconds };
}

function post(message, transfer) { self.postMessage(message, transfer || []); }
self.onmessage = async e => {
  const m = e.data || {};
  if (m.type === 'sound') { const before = total; put(m.piece); turn?.parts.push(m.piece); if (vad) { queue.push([m.piece, before]); pump(); } return; }
  if (m.type === 'mode') {
    const was = mode; mode = m.mode; opts = m.opts || {};
    if (mode !== was || m.fresh) { turn = null; run = 0; listenFrom = clock; }
    if (m.from === 'now') { /* nothing said before now counts */ }
    else if (typeof m.from === 'number' && mode === 'turn') {   // a turn that may already have begun (the button pressed mid-word)
      const voiced = probs.filter(([s, p]) => s >= m.from && p >= cfg('threshold'));
      if (voiced.length >= 3) { startTurn(voiced[0][0]); turn.voiced = voiced.length * VAD_N; turn.lastVoice = voiced[voiced.length - 1][0] + VAD_N; }
    }
    return;
  }
  if (m.type === 'prime') {           // a turn that began before this listener took over: the last `samples` of sound
    if (mode === 'idle' || mode === 'wake') mode = 'turn';
    turn = null; run = 0; startTurn(Math.max(0, total - m.samples) + samplesOf(cfg('preMs')), !!m.named);
    if (!m.named) turn.voiced = Math.max(turn.voiced, samplesOf(cfg('minMs')));
    turn.patient = !!m.patient;
    return;
  }
  if (m.type === 'finish') { if (turn && mode !== 'barge') endTurn('told', null); return; }
  if (m.type === 'wake') { wakeOn = !!m.on; if (wakeOn && !wakeModel && !loading) loading = load({ wake: true }).then(() => post({ type: 'ready', wake: !!wakeModel })).catch(error => post({ type: 'error', text: error.message })).finally(() => { loading = null; }); return; }
  if (m.type === 'load') {
    wakeOn = !!m.wake;
    try { loading = load({ wake: wakeOn }); await loading; post({ type: 'ready', wake: !!wakeModel }); }
    catch (error) { post({ type: 'error', text: String(error && error.message || error) }); }
    finally { loading = null; }
    return;
  }
  if (m.type === 'write-load') {
    try { await writeLoad(); post({ type: 'write-ready' }); } catch (error) { post({ type: 'error', text: String(error && error.message || error) }); }
    return;
  }
  if (m.type === 'write') {
    // One at a time, in order. What was begun early (at a pause) is left where it is when you have said more since.
    const t0 = performance.now(); newestWrite = m.id;
    writing = writing.then(async () => {
      try { await writeLoad(); post({ type: 'written', id: m.id, text: await write(m.sound, m.early ? () => newestWrite !== m.id : null), ms: performance.now() - t0 }); }
      catch (error) { post({ type: 'written', id: m.id, error: String(error && error.message || error) }); }
    });
    return;
  }
  if (m.type === 'whose-load') {
    try { await whoseLoad(); post({ type: 'whose-ready' }); } catch (error) { post({ type: 'error', text: String(error && error.message || error) }); }
    return;
  }
  if (m.type === 'whose') {
    const t0 = performance.now();
    whoseQueue = whoseQueue.then(async () => {
      try { await whoseLoad(); post({ type: 'voice', id: m.id, ...await whose(m.sound), ms: performance.now() - t0 }); }
      catch (error) { post({ type: 'voice', id: m.id, voice: null, seconds: 0, error: String(error && error.message || error) }); }
    });
    return;
  }
  if (m.type === 'clock') { post({ type: 'clock', total, prob, id: m.id }); return; }
  if (m.type === 'cut') { const sound = slice(m.from, m.to ?? total); post({ type: 'cut', id: m.id, sound }, [sound.buffer]); return; }
  if (m.type === 'test-turn') {      // (tests) the turn probability for a given sound
    try { const f = Float32Array.from(m.sound, s => s / 32768); post({ type: 'test-turn', p: await finished(f), id: m.id }); }
    catch (error) { post({ type: 'error', text: error.message }); }
  }
};
