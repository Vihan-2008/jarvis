import { answerHere, stopPhone, writing } from './brain.ts';
import { computer, sayToComputer, stopComputer } from './computer.ts';
import { titleFrom } from './core/ai.ts';
import { meantForApps } from './core/steps.ts';
import { APPS, AWAY, chats, dropFile, jobs, keepFile, keys, messages, settings, type About, type Attached, type Home, type Job } from './data.ts';
import { hands } from './hands.ts';
import { Store } from './store.ts';

/** The chat on the screen (none: a new one), and what the voice screen should talk in. */
export const here = new Store<{ chat: string | null; project: string }>({ chat: null, project: '' });
/** project: the one a new chat is started in. */
export const open = (chat: string | null, project = '') => here.set({ chat, project });

/** On a tablet: whether the list of chats stands beside the chat. */
export const beside = new Store<{ shown: boolean }>({ shown: true });

/** The message of each chat that the next one sent is a reply to. */
export const replies = new Store<{ of: Record<string, About | null> }>({ of: {} });
export const replyTo = (chat: string, about: About | null) => replies.set(r => ({ of: { ...r.of, [chat]: about } }));

/** Where a new chat goes: the computer when one is connected, unless its owner chose this phone. */
export const newHome = (): Home => (computer.now.paired && (settings.now.place === 'computer' || !keys.now.list.length) ? 'computer' : 'phone');

/** Whether the next message is a task for the owner's other apps. */
export const toApps = new Store({ on: false });

export function send(text: string, files: Attached[] = []): string {
  const words = text.trim() || (files.length ? 'Look at this.' : '');
  let chat = here.now.chat ? chats.get(here.now.chat) : null;
  if (hands.now.is === 'on' && !files.length && chat?.source !== APPS && (toApps.now.on || meantForApps(words))) {
    chat = chats.add('phone', titleFrom(words)); chats.change(chat.id, { source: APPS, kept: -1 }); chat.source = APPS;      // (a chat of its own, that stays here)
    toApps.set({ on: false }); open(chat.id);
  }
  if (!chat) { chat = chats.add(newHome(), titleFrom(text.trim() || files[0]?.name || 'New chat'), here.now.project); open(chat.id); }
  const about = replies.now.of[chat.id] ?? null;
  if (chat.home === 'computer' && !carriesOn(chat.id)) sayToComputer(chat, words, files, about);
  else { messages.add(chat.id, { role: 'user', text: words, files, about }); answerHere(chat.id); }
  if (about) replyTo(chat.id, null);
  return chat.id;
}

export function stop(id: string) {
  const chat = chats.get(id);
  if (chat?.home === 'phone' || writing.now.live[id]) stopPhone(id);
  else if (chat?.remote) stopComputer(chat.remote).catch(() => {});
}

/** The computer is off, and its owner chose this phone or it has begun answering in this chat: it goes on doing so until the computer is back. */
const carriesOn = (id: string) => computer.now.status !== 'on' && !!computer.now.problem && keys.now.list.length > 0 && (settings.now.place === 'phone' || messages.away(id).length > 0);

/** The computer is off: the same chat carries on here. What is said meanwhile is added to it there once the computer is back;
 *  a chat the computer has never had is this phone's own from now on. */
export function answerOnPhone(job: Job) {
  const chat = chats.get(job.chat);
  if (!chat || writing.now.live[chat.id]) return;
  if (!chat.remote) chats.change(chat.id, { home: 'phone' });
  messages.add(chat.id, { role: 'user', text: job.text, about: job.about, files: job.files.flatMap(f => { try { return [keepFile(f)]; } catch { return []; } }) });
  jobs.done(job);
  answerHere(chat.id);
}
/** Whether a message was said on this phone while the computer was off, and has not been added to its chat there yet. */
export const isAway = (n: number) => n >= AWAY;

/** Asks again for the last answer of a chat held here. */
export function answerAgain(id: string) {
  const all = messages.list(id), last = all[all.length - 1];
  if (writing.now.live[id] || !last) return;
  if (last.role === 'assistant') messages.dropFrom(id, last.n);
  answerHere(id);
}
export const letGo = (files: Attached[]) => files.forEach(dropFile);
