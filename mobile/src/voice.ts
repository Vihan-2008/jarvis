import { getLocales } from 'expo-localization';
import * as Speech from 'expo-speech';
import { sentences, spoken } from './core/blocks.ts';
import { settings } from './data.ts';

export const language = () => getLocales()[0]?.languageTag || 'en-US';

/** Says an answer while it is still being written, one sentence after another. */
export class Speaker {
  private taken = '';
  private rest = '';
  private queued = 0;
  private closed = false;
  private dead = false;
  constructor(private onQuiet: () => void) {}

  /** text: the whole answer so far. A finished answer that reads differently is not said twice. */
  feed(text: string, over: boolean) {
    if (this.dead || this.closed) return;
    if (text.startsWith(this.taken)) { this.rest += text.slice(this.taken.length); this.taken = text; }
    else if (!this.queued && over) { this.rest = text; this.taken = text; }
    const got = sentences(this.rest, over);
    this.rest = got.rest;
    got.ready.map(spoken).filter(Boolean).forEach(s => this.say(s));
    if (over) { this.closed = true; if (!this.queued) this.onQuiet(); }
  }
  private say(words: string) {
    this.queued++;
    const next = () => { this.queued--; if (this.closed && !this.queued && !this.dead) this.onQuiet(); };
    Speech.speak(words.slice(0, Speech.maxSpeechInputLength), { voice: settings.now.voice || undefined, rate: settings.now.rate, language: settings.now.voice ? undefined : language(), onDone: next, onError: next });
  }
  stop() { this.dead = true; Speech.stop().catch(() => {}); }
}
