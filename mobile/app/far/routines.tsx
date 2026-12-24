import { useRouter } from 'expo-router';
import { useState } from 'react';
import { chats, projects } from '../../src/data.ts';
import { open } from '../../src/talk.ts';
import { Button, Group, Notice, Page, Row, Words } from '../../src/ui/bits.tsx';
import { Missing, useFar } from '../../src/ui/far.tsx';
import { Sheet, type Leave } from '../../src/ui/Sheet.tsx';

type Routine = { id: string; name: string; what: string; when: string; state: string; on: boolean; next: number | null; project: string; chat: string; last: { state: string; at: number } | null; can_cancel: boolean; can_retry: boolean };
const SAYS: Record<string, string> = { running: 'Running now', waiting: 'Waits for you', paused: 'Paused', failed: 'The last run failed' };
const time = (at: number) => new Date(at * 1000).toLocaleString(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' });

/** What the computer does again and again by itself. Set up there; started, paused and stopped from here too. */
export default function Routines() {
  const router = useRouter(), { data, problem, on, read } = useFar<{ routines: Routine[] }>('routines', {}, 10_000);
  const [id, setId] = useState(''), [busy, setBusy] = useState(false), one = data?.routines.find(r => r.id === id);
  const make = async (to: string, leave: Leave) => { setBusy(true); const done = await read({ id, do: to }); setBusy(false); if (done && to !== 'run' && to !== 'retry') leave(); };
  const chat = one?.chat ? chats.byRemote(one.chat) : null;
  return (
    <Page title="Routines">
      {!data ? <Missing on={on} problem={problem} /> : data.routines.length ? (
        <Group note="Routines are made and changed in JARVIS on your computer, and run there.">
          {data.routines.map((r, i) => <Row key={r.id} icon="routine" title={r.name} detail={[SAYS[r.state] ?? r.when, SAYS[r.state] ? r.when : r.next ? `Next: ${time(r.next)}` : ''].filter(Boolean).join('\n')} onPress={() => setId(r.id)} last={i === data.routines.length - 1} />)}
        </Group>
      ) : <Words tone="soft" style={{ textAlign: 'center' }}>No routines yet. Make one in JARVIS on your computer, and it is listed here.</Words>}
      {one ? (
        <Sheet title={one.name} onClose={() => setId('')}>{leave => <>
          <Words numberOfLines={8} style={{ paddingHorizontal: 4 }}>{one.what}</Words>
          <Words kind="small" tone="soft" style={{ paddingHorizontal: 4 }}>{[one.when, SAYS[one.state] ?? '', one.project ? projects.name(one.project) : '', one.last?.at ? `Last run: ${time(one.last.at)}` : ''].filter(Boolean).join(' · ')}</Words>
          {!on ? <Notice>Your computer is off or away.</Notice> : problem ? <Notice tone="bad">{problem}</Notice> : null}
          <Group>
            {chat ? <Row icon="chat" title="Open its chat" onPress={() => leave(() => { open(chat.id); router.dismissTo('/'); })} /> : null}
            {one.can_cancel ? <Row icon="stop" title="Stop this run" onPress={() => make('cancel', leave)} /> : <Row icon="play" title={one.can_retry ? 'Try the last run again' : 'Run now'} onPress={() => { if (!busy) make(one.can_retry ? 'retry' : 'run', leave); }} />}
            <Row icon={one.on ? 'pause' : 'again'} title={one.on ? 'Pause this routine' : 'Switch it on again'} onPress={() => { if (!busy) make(one.on ? 'pause' : 'resume', leave); }} last />
          </Group>
          <Button kind="plain" title="Close" onPress={() => leave()} />
        </>}</Sheet>
      ) : null}
    </Page>
  );
}
