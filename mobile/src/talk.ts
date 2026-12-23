import { answerHere, stopPhone, writing } from './brain.ts';
import { computer, sayToComputer, stopComputer } from './computer.ts';
import { titleFrom } from './core/ai.ts';
import { chats, dropFile, jobs, keepFile, keys, messages, settings, type About, type Attached, type Home, type Job } from './data.ts';
import { Store } from './store.ts';

/** The chat on the screen (none: a new one), and what the voice screen should talk in. */
export const here = new Store<{ chat: string | null }>({ chat: null });
export const open = (chat: string | null) => here.set({ chat });

/** The message of each chat that the next one sent is a reply to. */
export const replies = new Store<{ of: Record<string, About | null> }>({ of: {} });
export const replyTo = (chat: string, about: About | null) => replies.set(r => ({ of: { ...r.of, [chat]: about } }));

/** Where a new chat goes: the computer when one is connected, unless its owner chose this phone. */
export const newHome = (): Home => (computer.now.paired && (settings.now.place === 'computer' || !keys.now.list.length) ? 'computer' : 'phone');

export function send(text: string, files: Attached[] = []): string {
  const words = text.trim() || (files.length ? 'Look at this.' : '');
  let chat = here.now.chat ? chats.get(here.now.chat) : null;
  if (!chat) { chat = chats.add(newHome(), titleFrom(text.trim() || files[0]?.name || 'New chat')); open(chat.id); }
  const about = replies.now.of[chat.id] ?? null;
  if (chat.home === 'computer') sayToComputer(chat, words, files, about);
  else { messages.add(chat.id, { role: 'user', text: words, files, about }); answerHere(chat.id); }
  if (about) replyTo(chat.id, null);
  return chat.id;
}

export function stop(id: string) {
  const chat = chats.get(id);
  if (chat?.home === 'phone') stopPhone(id);
  else if (chat?.remote) stopComputer(chat.remote).catch(() => {});
}

/** The computer is off: the same chat carries on here, as a chat of this phone. */
export function answerOnPhone(job: Job): string {
  const from = chats.get(job.chat);
  const to = chats.add('phone', from?.title ?? titleFrom(job.text));
  if (from) for (const m of messages.list(from.id)) if (m.text && m.status === 'done') messages.add(to.id, { role: m.role, text: m.text, by: m.by, about: m.about });
  messages.add(to.id, { role: 'user', text: job.text, about: job.about, files: job.files.flatMap(f => { try { return [keepFile(f)]; } catch { return []; } }) });
  jobs.done(job);
  if (from && !from.remote && !messages.list(from.id).length && !jobs.of(from.id).length) chats.remove(from.id);
  open(to.id);
  answerHere(to.id);
  return to.id;
}

/** Asks again for the last answer of a chat held here. */
export function answerAgain(id: string) {
  const all = messages.list(id), last = all[all.length - 1];
  if (writing.now.live[id] || !last) return;
  if (last.role === 'assistant') messages.dropFrom(id, last.n);
  answerHere(id);
}
export const letGo = (files: Attached[]) => files.forEach(dropFile);
