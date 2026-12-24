/** The AI services the phone can ask by itself. They all speak the same chat format; the owner's own key goes straight
 *  from this phone to the service and nowhere else. */
export type Service = { id: string; name: string; base: string; get: string; prefer: RegExp[]; about: string; free?: boolean; sees?: boolean };

export const SERVICES: Service[] = [
  { id: 'gemini', name: 'Gemini', base: 'https://generativelanguage.googleapis.com/v1beta/openai', get: 'https://aistudio.google.com/apikey', about: 'Free key from Google. Reads pictures and searches the web.', free: true, sees: true,
    prefer: [/gemini-flash-latest$/, /gemini-[\d.]+-flash$/, /gemini-.*flash/, /gemini-.*pro/] },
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

/** The model to ask: the one chosen, while the service still has it; else the best known fit. */
export function pickModel(of: Service, offered: string[], chosen = ''): string {
  const names = offered.map(n => n.replace(/^models\//, '')).filter(n => !NOT_CHAT.test(n));
  if (chosen && (names.includes(chosen) || !names.length)) return chosen;
  for (const wanted of of.prefer) {
    const found = names.find(n => wanted.test(n));
    if (found) return found;
  }
  return names[0] ?? chosen;
}

export type Part = { type: 'text'; text: string } | { type: 'image_url'; image_url: { url: string } };
export type Call = { id: string; name: string; args: Record<string, unknown>; raw: string; extra?: unknown };
export type Said = { role: 'system' | 'user' | 'assistant' | 'tool'; content: string | Part[] | null; tool_calls?: unknown[]; tool_call_id?: string };
export type Tool = { type: 'function'; function: { name: string; description: string; parameters: object } };

/** limit: this service has had enough for now, or its key is not taken; another one may still answer. */
export class AiError extends Error {
  limit: boolean;
  constructor(text: string, limit = false) { super(text); this.limit = limit; }
}

export function explain(name: string, status: number, body: string): AiError {
  if (status === 401 || status === 403 || (status === 400 && /api.?key/i.test(body))) return new AiError(`${name} did not accept its key. Check it in Settings.`, true);
  if (status === 429 || status === 402) return new AiError(`${name} has reached its limit for now.`, true);
  if (status === 404) return new AiError(`${name} no longer has that model. Pick another in Settings.`, true);
  if (status >= 500) return new AiError(`${name} is having trouble right now.`, true);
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
