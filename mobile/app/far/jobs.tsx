import { useRouter } from 'expo-router';
import { projects } from '../../src/data.ts';
import { Group, Page, Row, Words } from '../../src/ui/bits.tsx';
import { Missing, useFar } from '../../src/ui/far.tsx';

export const SAYS: Record<string, string> = { queued: 'Waiting to start', running: 'Working', paused: 'Paused', needs_approval: 'Waits for you', done: 'Done', failed: 'Did not finish', cancelled: 'Stopped' };
type Job = { id: string; task: string; status: string; project: string; asks: boolean };

/** The coding work done on the computer, newest first; what is going on now stands on top. */
export default function Jobs() {
  const router = useRouter(), { data, problem, on } = useFar<{ jobs: Job[] }>('jobs', {}, 8000);
  const now = data?.jobs.filter(j => ['queued', 'running', 'paused', 'needs_approval'].includes(j.status)) ?? [], over = data?.jobs.filter(j => !now.includes(j)) ?? [];
  const list = (title: string, rows: Job[]) => rows.length ? (
    <Group title={title}>{rows.map((j, i) => <Row key={j.id} icon={j.status === 'done' ? 'check' : j.status === 'failed' || j.status === 'needs_approval' ? 'warn' : 'code'} title={j.task || 'A code job'} detail={[SAYS[j.status] ?? j.status, j.project ? projects.name(j.project) : ''].filter(Boolean).join(' · ')} onPress={() => router.push(`/far/job?id=${j.id}`)} last={i === rows.length - 1} />)}</Group>
  ) : null;
  return (
    <Page title="Code jobs">
      {!data ? <Missing on={on} problem={problem} /> : data.jobs.length ? <>{list('Now', now)}{list('Earlier', over)}</>
        : <Words tone="soft" style={{ textAlign: 'center' }}>No code jobs yet. Ask JARVIS to change something in a project, and the work is listed here.</Words>}
    </Page>
  );
}
