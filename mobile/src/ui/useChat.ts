import { changes, chats } from '../data.ts';
import { useStore } from '../store.ts';

/** The open chat as it is now. It is read inside the store: read beside it, the compiler would keep the chat as it was when it was opened,
 *  so a new chat would never learn that the computer has it (no Stop while the computer answers) or that its name changed. */
export function useChat(id: string | null) {
  return useStore(changes, () => (id ? chats.get(id) : null));
}
