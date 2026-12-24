import { useFocusEffect, useIsFocused } from 'expo-router';
import { useCallback, useRef, useState } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { computer, look, Said } from '../computer.ts';
import { Store, useStore } from '../store.ts';
import { Notice, Words } from './bits.tsx';
import { useTheme } from './theme.ts';

/** What was read, for as long as the app is open and this phone may see it: shown at once when its screen is opened again, while it is
 * read anew. It is never written to the phone's storage. */
const seen = new Map<string, unknown>();
let whose = '', met = false;
/** Goes up each time the computer is met again: what was read before may have been made private there meanwhile. */
const meetings = new Store<{ n: number }>({ n: 0 });
computer.watch(() => {
  const { paired, status } = computer.now, now = paired ? `${paired.computer} ${paired.level}` : '', on = status === 'on';
  const again = now !== whose || on && !met;
  whose = now; met = on;
  if (again) { seen.clear(); meetings.set(m => ({ n: m.n + 1 })); }
});

/** Something read from the computer while its screen is open, and read again every few seconds when it can change by itself. */
export function useFar<T>(op: Parameters<typeof look>[0], body: object, every = 0) {
  const on = useStore(computer, c => c.status === 'on'), what = JSON.stringify(body);
  const id = op + what, [got, setGot] = useState<{ id: string; data: T | null }>(() => ({ id, data: (seen.get(id) as T) ?? null })), [problem, setProblem] = useState(''), latest = useRef(0);
  const meeting = useStore(meetings, m => m.n), front = useIsFocused(), [asOf, setAsOf] = useState(meeting);
  // The screen in front asks again at once, and lets go of what it shows if it is told no. One underneath lets go now.
  if (asOf !== meeting) { setAsOf(meeting); if (!front) setGot({ id, data: null }); }
  const read = useCallback(async (more: object = {}) => {
    const mine = ++latest.current;
    try {
      const data = await look<T>(op, { ...JSON.parse(what), ...more });
      if (seen.size > 80) seen.delete(seen.keys().next().value!);
      seen.set(id, data);
      if (mine === latest.current) { setGot({ id, data }); setProblem(''); }
      return true;
    } catch (e) {
      const no = e instanceof Said && !['offline', 'busy', 'changed'].includes(e.code) && !Object.keys(more).length;      // (it is gone, or not to be seen here any more)
      if (no) seen.delete(id);
      if (mine !== latest.current) return false;
      if (no) setGot({ id, data: null });
      setProblem(e instanceof Error && e.message ? e.message : 'That did not work. Try again.');
      return false;
    }
  }, [op, what, id]);
  useFocusEffect(useCallback(() => {
    if (!on) return;
    read();
    const timer = every ? setInterval(() => read(), every) : undefined;
    return () => { clearInterval(timer); latest.current++; };
  }, [on, read, every]));
  const data = got.id === id ? got.data : (seen.get(id) as T) ?? got.data;      // (another search: what is on screen stays until its answer is here)
  return { data, problem, on, read };
}

/** What stands in the place of something that is not here: the computer is off, it said no, or it is still being read. */
export function Missing({ on, problem }: { on: boolean; problem: string }) {
  const t = useTheme(), name = useStore(computer, c => c.paired?.name ?? '');
  return (
    <View style={{ padding: 24, alignItems: 'center', gap: 12 }}>
      {!name ? <Words tone="soft" style={{ textAlign: 'center' }}>Connect your computer to see this.</Words>
        : !on ? <Words tone="soft" style={{ textAlign: 'center' }}>{`${name} is off or away. This is kept there, so it can be seen once ${name} is on.`}</Words>
          : problem ? <Notice>{problem}</Notice> : <ActivityIndicator color={t.soft} />}
    </View>
  );
}
