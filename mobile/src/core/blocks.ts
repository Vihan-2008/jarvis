/** Answers are written in Markdown. This reads the part of it that answers use into blocks the app draws itself. */
export type Span = { text: string; bold?: boolean; italic?: boolean; code?: boolean; strike?: boolean; link?: string; note?: { name: string; label: string } };
export type Block =
  | { kind: 'text'; spans: Span[] }
  | { kind: 'head'; level: number; spans: Span[] }
  | { kind: 'item'; mark: string; depth: number; spans: Span[] }
  | { kind: 'quote'; spans: Span[] }
  | { kind: 'code'; lang: string; text: string }
  | { kind: 'table'; rows: Span[][][] }
  | { kind: 'rule' };

const INLINE = /`([^`\n]+)`|\[([^\]\n]+)\]\(([^\s()]+(?:\([^\s()]*\)[^\s()]*)*)\)|\*\*(?=\S)([^\n]+?)\*\*|__(?=\S)([^\n]+?)__|~~([^\n]+?)~~|(?<![\w*])\*(?=[^\s*])([^*\n]+?)\*(?!\w)|(?<!\w)_(?=[^\s_])([^_\n]+?)_(?!\w)|(https?:\/\/[^\s<>()]+[^\s<>().,;:!?'"])|\[\[([^\[\]\n]+)\]\]/;

/** Only web, mail and phone addresses may be opened from an answer. */
export const safeLink = (url: string) => (/^(https?:\/\/|mailto:|tel:)/i.test(url) ? url : '');

export function spans(text: string, style: Omit<Span, 'text'> = {}): Span[] {
  const out: Span[] = [];
  while (text) {
    const m = INLINE.exec(text);
    if (!m) { out.push({ text, ...style }); break; }
    if (m.index) out.push({ text: text.slice(0, m.index), ...style });
    if (m[1] !== undefined) out.push({ ...style, text: m[1], code: true });
    else if (m[2] !== undefined) out.push(...spans(m[2], safeLink(m[3]) ? { ...style, link: m[3] } : style));
    else if (m[4] !== undefined || m[5] !== undefined) out.push(...spans(m[4] ?? m[5], { ...style, bold: true }));
    else if (m[6] !== undefined) out.push(...spans(m[6], { ...style, strike: true }));
    else if (m[7] !== undefined || m[8] !== undefined) out.push(...spans(m[7] ?? m[8], { ...style, italic: true }));
    else if (m[9] !== undefined) out.push({ ...style, text: m[9], link: style.link ?? m[9] });
    else { const [name, label] = m[10].split('|'); out.push({ ...style, text: m[0], note: { name: name.split('#')[0].trim(), label: (label ?? name).trim() } }); }      // (only a note shows it as a link: elsewhere it is what was written)
    text = text.slice(m.index + m[0].length);
  }
  return out;
}

const cells = (line: string) => line.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => spans(c.trim().replace(/\\\|/g, '|')));

export function blocks(text: string): Block[] {
  const lines = text.replace(/\r\n?/g, '\n').split('\n');
  const out: Block[] = [];
  let words: string[] = [];
  const flush = () => { if (words.length) out.push({ kind: 'text', spans: spans(words.join('\n')) }); words = []; };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const fence = /^\s*(`{3,}|~{3,})\s*([\w+#.-]*)/.exec(line);
    if (fence) {
      flush();
      const body: string[] = [];
      while (++i < lines.length && !lines[i].trim().startsWith(fence[1])) body.push(lines[i]);
      out.push({ kind: 'code', lang: fence[2], text: body.join('\n') });
      continue;
    }
    if (!line.trim()) { flush(); continue; }
    const head = /^(#{1,6})\s+(.*?)\s*#*$/.exec(line);
    if (head) { flush(); out.push({ kind: 'head', level: head[1].length, spans: spans(head[2]) }); continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { flush(); out.push({ kind: 'rule' }); continue; }
    const item = /^(\s*)([-*+]|\d{1,4}[.)])\s+(.*)$/.exec(line);
    if (item) {
      flush();
      const box = /^\[([ xX])\]\s+(.*)$/.exec(item[3]);
      const mark = box ? (box[1] === ' ' ? '☐' : '☑') : /\d/.test(item[2]) ? item[2].replace(')', '.') : '•';
      out.push({ kind: 'item', mark, depth: Math.min(3, Math.floor(item[1].replace(/\t/g, '  ').length / 2)), spans: spans(box ? box[2] : item[3]) });
      continue;
    }
    const last = out[out.length - 1];
    if (/^\s{2,}\S/.test(line) && !words.length && last?.kind === 'item') { last.spans.push(...spans('\n' + line.trim())); continue; }
    if (/^\s*>/.test(line)) {
      flush();
      const body = [line.replace(/^\s*>\s?/, '')];
      while (i + 1 < lines.length && /^\s*>/.test(lines[i + 1])) body.push(lines[++i].replace(/^\s*>\s?/, ''));
      out.push({ kind: 'quote', spans: spans(body.join('\n')) });
      continue;
    }
    if (line.includes('|') && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1] ?? '')) {
      flush();
      const rows = [cells(line)];
      i++;
      while (i + 1 < lines.length && lines[i + 1].includes('|') && lines[i + 1].trim()) rows.push(cells(lines[++i]));
      out.push({ kind: 'table', rows });
      continue;
    }
    words.push(line);
  }
  flush();
  return out;
}

/** What is said aloud: no marks, no code, no addresses. */
export function spoken(text: string): string {
  return blocks(text).map(b => {
    if (b.kind === 'code') return 'The code is on the screen.';
    if (b.kind === 'rule') return '';
    if (b.kind === 'table') return 'There is a table on the screen.';
    return b.spans.map(s => (s.link && s.text === s.link ? 'the link on the screen' : s.text)).join('');
  }).filter(Boolean).join('\n');
}

/** Whole sentences ready to be said, and what is still being written. */
export function sentences(text: string, over: boolean): { ready: string[]; rest: string } {
  if ((text.match(/```/g)?.length ?? 0) % 2 && !over) {          // (in the middle of code: only what came before it)
    const at = text.lastIndexOf('```');
    const before = sentences(text.slice(0, at), false);
    return { ready: before.ready, rest: before.rest + text.slice(at) };
  }
  const ready: string[] = [];
  let rest = text;
  for (;;) {
    const m = /^[\s\S]*?(?:[.!?…。！？][)"'”’*_]*(?=\s)|\n)/.exec(rest);
    if (!m) break;
    if (m[0].includes('```')) {
      const end = rest.indexOf('```', rest.indexOf('```') + 3);
      if (end < 0) break;
      ready.push(rest.slice(0, end + 3)); rest = rest.slice(end + 3); continue;
    }
    ready.push(m[0]); rest = rest.slice(m[0].length);
  }
  if (over && rest.trim()) { ready.push(rest); rest = ''; }
  return { ready: ready.filter(r => /[\p{L}\p{N}]/u.test(r)), rest };
}

/** The words alone, on one line: how a message is shown where it is only mentioned. */
export const plainWords = (text: string) => blocks(text).map(b => (b.kind === 'code' ? b.text : b.kind === 'table' ? b.rows.flat(2).map(s => s.text).join(' ') : 'spans' in b ? b.spans.map(s => s.text).join('') : '')).join(' ').replace(/\s+/g, ' ').trim();
