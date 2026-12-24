/** The AI services the phone can ask by itself. They all speak the same chat format; the owner's own key goes straight
 *  from this phone to the service and nowhere else. */
export type Service = { id: string; name: string; base: string; get: string; prefer: RegExp[]; about: string; free?: boolean; sees?: boolean };

export const SERVICES: Service[] = [
  { id: 'gemini', name: 'Gemini', base: 'https://generativelanguage.googleapis.com/v1beta/openai', get: 'https://aistudio.google.com/apikey', about: 'Free key from Google. Reads pictures and searches the web.', free: true, sees: true,
    prefer: [/gemini-flash-latest$/, /gemini-flash-lite-latest$/, /gemini-[\d.]+-flash$/, /gemini-.*flash/, /gemini-.*pro/] },
  { id: 'groq', name: 'Groq', base: 'https://api.groq.com/openai/v1', get: 'https://console.groq.com/keys', about: 'Free key. Very fast answers.', free: true,
    prefer: [/gpt-oss-120b$/, /llama-[\d.]+-70b/, /kimi/, /gpt-oss-20b$/] },
  { id: 'openai', name: 'OpenAI', base: 'https://api.openai.com/v1', get: 'https://platform.openai.com/api-keys', about: 'Paid for by use, separate from a ChatGPT plan.', sees: true,
    prefer: [/^gpt-[\d.]+-mini$/, /^gpt-[\d.]+$/, /^gpt-/] },
  { id: 'xai', name: 'Grok', base: 'https://api.x.ai/v1', get: 'https://console.x.ai', about: 'Paid for by use.', sees: true, prefer: [/grok-[\d.]+-fast/, /grok-[\d.]+$/, /^grok-/] },
  { id: 'openrouter', name: 'OpenRouter', base: 'https://openrouter.ai/api/v1', get: 'https://openrouter.ai/keys', about: 'One key for models from many makers.', prefer: [/^openrouter\/auto$/] },
  { id: 'mistral', name: 'Mistral', base: 'https://api.mistral.ai/v1', get: 'https://console.mistral.ai/api-keys', about: 'Mistral’s models.', prefer: [/^mistral-medium-latest$/, /^mistral-large-latest$/, /^mistral-small-latest$/] },
  { id: 'deepseek', name: 'DeepSeek', base: 'https://api.deepseek.com/v1', get: 'https://platform.deepseek.com/api_keys', about: 'Paid for by use.', prefer: [/^deepseek-chat$/, /^deepseek-/] },
  { id: 'cerebras', name: 'Cerebras', base: 'https://api.cerebras.ai/v1', get: 'https://cloud.cerebras.ai', about: 'Open models, answered very fast.', prefer: [/gpt-oss-120b/, /llama.*70b/, /llama/] },
];
export const service = (id: string) => SERVICES.find(s => s.id === id);

const NOT_CHAT = /embed|whisper|tts|speech|audio|image|imagen|veo|lyria|dall|sora|guard|moderat|rerank|transcri|realtime|-live|robotics|\baqa\b|orpheus|computer-use|banana|search-preview|deep-research|antigravity|clip|omni-flash|translate/i;

export const chatModels = (offered: string[]) => offered.map(n => n.replace(/^models\//, '')).filter(n => !NOT_CHAT.test(n));

/** The models to ask, best first: the one chosen, while the service still has it, then the best known fits. */
export function pickModels(of: Service, offered: string[], chosen = '', most = 3): string[] {
  const names = chatModels(offered);
  if (!names.length) return chosen ? [chosen] : [];
  const fits = of.prefer.map(wanted => names.find(n => wanted.test(n)));
  const out = [...new Set([names.includes(chosen) ? chosen : undefined, ...fits].filter(n => n !== undefined))];
  return out.length ? out.slice(0, most) : names.slice(0, 1);
}
export const pickModel = (of: Service, offered: string[], chosen = ''): string => pickModels(of, offered, chosen)[0] ?? chosen;

export type Part = { type: 'text'; text: string } | { type: 'image_url'; image_url: { url: string } };
export type Call = { id: string; name: string; args: Record<string, unknown>; raw: string; extra?: unknown };
export type Said = { role: 'system' | 'user' | 'assistant' | 'tool'; content: string | Part[] | null; tool_calls?: unknown[]; tool_call_id?: string };
export type Tool = { type: 'function'; function: { name: string; description: string; parameters: object } };

/** limit: this service has had enough for now, or its key is not taken; another one may still answer. */
export class AiError extends Error {
  limit: boolean;
  /** Only this model is in trouble: another one of the same service may answer. */
  model: boolean;
  constructor(text: string, limit = false, model = false) { super(text); this.limit = limit; this.model = model; }
}

/** How long a model may say nothing: before its first words while another one could take over, and otherwise. */
export const QUIET_FIRST = 20_000, QUIET = 60_000;

/** Calls back after a while; what it gives calls that off. This app's own clocks stand still while it is behind another app, so while
 *  JARVIS works there itself, JARVIS Hands lends it one that does not (hands.ts). */
export const clock = { after(ms: number, then: () => void): () => void { const t = setTimeout(then, ms); return () => clearTimeout(t); } };

/** Does the work, and ends it once nothing has come for so long. Every word that comes begins the wait again. */
export async function heard<T>(signal: AbortSignal, quiet: number, silence: () => Error, work: (signal: AbortSignal, came: () => void) => Promise<T>): Promise<T> {
  const end = new AbortController(), stop = () => end.abort();
  if (signal.aborted) stop(); else signal.addEventListener('abort', stop);
  let silent = false, until = Date.now() + quiet, off = () => {};
  const look = () => { const left = until - Date.now(); if (left > 0) off = clock.after(left, look); else { silent = true; end.abort(); } };
  const ended = new Promise<never>((_, no) => { const over = () => no(silent ? silence() : new Error('stopped')); if (end.signal.aborted) over(); else end.signal.addEventListener('abort', over); });
  look();
  try { return await Promise.race([work(end.signal, () => { until = Date.now() + QUIET; }), ended]); }
  finally { off(); signal.removeEventListener('abort', stop); }
}

const REST = 10 * 60_000, resting = new Map<string, number>();
/** Asks one model after the other until one answers. One that failed is asked last for a while, so that nobody waits for it twice. */
export async function oneAnswers<T>(service: string, models: string[], ask: (model: string, last: boolean) => Promise<T>, now = Date.now): Promise<T> {
  const rests = (m: string) => (resting.get(`${service}/${m}`) ?? 0) > now();
  const line = [...models.filter(m => !rests(m)), ...models.filter(rests)];
  for (let i = 0; ; i++) {
    try { const got = await ask(line[i] ?? '', i >= line.length - 1); resting.delete(`${service}/${line[i]}`); return got; }
    catch (problem) {
      if (!(problem instanceof AiError && problem.model)) throw problem;
      resting.set(`${service}/${line[i]}`, now() + REST);
      if (i >= line.length - 1) throw problem;
    }
  }
}

export function explain(name: string, status: number, body: string): AiError {
  if (status === 401 || status === 403 || (status === 400 && /api.?key/i.test(body))) return new AiError(`${name} did not accept its key. Check it in Settings.`, true);
  if (status === 429 || status === 402) return new AiError(`${name} has reached its limit for now.`, true, status === 429);
  if (status === 404) return new AiError(`${name} no longer has that model. Pick another in Settings.`, true, true);
  if (status >= 500) return new AiError(`${name} is having trouble right now.`, true, true);
  if (status === 413) return new AiError(`That is more than ${name} can read at once.`, true);
  return new AiError(`${name} could not answer that (${status}).`);
}

/** Puts a streamed answer together from pieces cut anywhere, even in the middle of a line. */
export class Answer {
  text = '';
  why = '';
  trouble = '';
  private rest = '';
  private slots: { id: string; name: string; raw: string; extra?: unknown }[] = [];

  /** Returns the words that are new. */
  take(piece: string): string {
    this.rest += piece;
    const lines = this.rest.split(/\r?\n/);
    this.rest = lines.pop() ?? '';
    let fresh = '';
    for (const line of lines) fresh += this.line(line);
    return fresh;
  }

  end(): string { const last = this.rest; this.rest = ''; return this.line(last); }

  private line(line: string): string {
    if (!line.startsWith('data:')) return '';
    const body = line.slice(5).trim();
    if (!body || body === '[DONE]') return '';
    let data: any;
    try { data = JSON.parse(body); } catch { return ''; }
    if (data.error) { this.trouble = typeof data.error === 'string' ? data.error : String(data.error.message ?? 'error'); return ''; }
    let fresh = '';
    for (const choice of data.choices ?? []) {
      const delta = choice.delta ?? {};
      if (typeof delta.content === 'string') fresh += delta.content;
      (delta.tool_calls ?? []).forEach((call: any, i: number) => {
        const slot = (this.slots[call.index ?? i] ??= { id: '', name: '', raw: '' });
        slot.id = call.id || slot.id;
        slot.name += call.function?.name ?? '';
        slot.raw += call.function?.arguments ?? '';
        if (call.extra_content) slot.extra = call.extra_content;       // (Gemini wants its own mark back with the result)
      });
      if (choice.finish_reason) this.why = String(choice.finish_reason);
    }
    this.text += fresh;
    return fresh;
  }

  calls(): Call[] {
    return this.slots.filter(Boolean).map((slot, i) => {
      let args: Record<string, unknown> = {};
      try { const got = JSON.parse(slot.raw || '{}'); if (got && typeof got === 'object' && !Array.isArray(got)) args = got; } catch { /* asked for badly: used without */ }
      return { id: slot.id || `call_${i}`, name: slot.name, args, raw: slot.raw || '{}', extra: slot.extra };
    });
  }
}

export const asked = (text: string, calls: Call[]): Said => ({
  role: 'assistant', content: text || null,
  tool_calls: calls.map(c => ({ id: c.id, type: 'function', function: { name: c.name, arguments: c.raw }, ...(c.extra ? { extra_content: c.extra } : {}) })),
});

/** The newest part of a chat that fits. The latest message always goes. */
export function recent<T extends { text: string }>(messages: T[], most = 60_000): T[] {
  const out: T[] = [];
  let size = 0;
  for (let i = messages.length - 1; i >= 0; i--) {
    size += messages[i].text.length;
    if (out.length && size > most) break;
    out.unshift(messages[i]);
  }
  return out;
}

/** What the AI is told when a message is a reply to an earlier one: the same words as JARVIS on the computer uses. */
export function replying(about: { role: string; text: string } | null): string {
  return about ? `\n\n(This is a reply to ${about.role === 'user' ? 'a message of the user’s own' : 'a message of yours'} from earlier in this chat. Words like “this”, “it” and “that one” mean it:\n<quoted>\n${about.text.slice(0, 2000)}\n</quoted>)` : '';
}

export function titleFrom(text: string): string {
  const line = text.trim().split('\n')[0].replace(/\s+/g, ' ');
  if (line.length <= 48) return line || 'New chat';
  const cut = line.slice(0, 48);
  return (cut.lastIndexOf(' ') > 24 ? cut.slice(0, cut.lastIndexOf(' ')) : cut) + '…';
}
