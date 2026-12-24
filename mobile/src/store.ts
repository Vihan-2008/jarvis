import { useRef, useSyncExternalStore } from 'react';

/** One small shared state. Screens pick what they show and are drawn again only when that part changed. */
export class Store<T extends object> {
  private listeners = new Set<() => void>();
  constructor(public now: T) {}
  set(change: Partial<T> | ((now: T) => Partial<T>)) {
    this.now = { ...this.now, ...(typeof change === 'function' ? change(this.now) : change) };
    this.listeners.forEach(l => l());
  }
  watch = (l: () => void) => { this.listeners.add(l); return () => { this.listeners.delete(l); }; };
}

export function useStore<T extends object, P>(store: Store<T>, pick: (now: T) => P): P {
  const last = useRef<{ now: T; pick: (now: T) => P; got: P } | null>(null);
  return useSyncExternalStore(store.watch, () => {
    if (!last.current || last.current.now !== store.now || last.current.pick !== pick) last.current = { now: store.now, pick, got: pick(store.now) };
    return last.current.got;
  });
}
