import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';
import { chats, projects } from '../../src/data.ts';
import { open } from '../../src/talk.ts';
import { Answer } from '../../src/ui/Answer.tsx';
import { Button, Group, Notice, Page, Row, Words } from '../../src/ui/bits.tsx';
import { Missing, useFar } from '../../src/ui/far.tsx';
import { mono, useTheme } from '../../src/ui/theme.ts';
import { SAYS } from './jobs.tsx';

type Job = { id: string; task: string; status: string; files: string[]; diff: string; question: string; review: boolean; held?: boolean; chat: string; project: string };
const SHOWN = 600;

/** One code job: what was asked, what it changed, and what it waits for. */
export default function One() {
  const { id = '' } = useLocalSearchParams<{ id: string }>(), router = useRouter(), t = useTheme(), [busy, setBusy] = useState('');
  const { data: job, problem, on, read } = useFar<Job>('job', { id }, 8000);
  const make = async (to: string) => { setBusy(to); await read({ do: to }); setBusy(''); };
  const stop = () => Alert.alert('Stop this job?', 'What it made so far is kept on your computer.', [{ text: 'Go on', style: 'cancel' }, { text: 'Stop it', style: 'destructive', onPress: () => make('cancel') }]);
  if (!job) return <Page title="Code job"><Missing on={on} problem={problem} /></Page>;
  const chat = job.chat ? chats.byRemote(job.chat) : null, lines = job.diff.split('\n'), going = ['queued', 'running'].includes(job.status);
  return (
    <Page title="Code job">
      <View style={{ gap: 6 }}><Words>{job.task}</Words><Words kind="small" tone="soft">{[SAYS[job.status] ?? job.status, job.project ? projects.name(job.project) : ''].filter(Boolean).join(' · ')}</Words></View>
      {!on ? <Notice>Your computer is off or away. This is how it was.</Notice> : problem ? <Notice tone="bad">{problem}</Notice> : null}
      {job.question ? <View style={{ gap: 10, backgroundColor: t.surface, borderRadius: 16, padding: 14 }}><Answer text={job.question} /><Words kind="small" tone="soft">Answer this in JARVIS on your computer.</Words></View> : null}
      {job.review ? <Notice>This change waits for your review in JARVIS on your computer.</Notice> : null}
      {going || job.status === 'paused' || job.status === 'failed' || job.status === 'needs_approval' ? (
        <View style={{ flexDirection: 'row', gap: 10 }}>
          {going ? <Button kind="plain" title="Pause" busy={busy === 'pause'} disabled={!on} onPress={() => make('pause')} style={{ flex: 1 }} /> : job.status !== 'needs_approval' ? <Button title="Carry on" busy={busy === 'resume'} disabled={!on} onPress={() => make('resume')} style={{ flex: 1 }} /> : null}
          {job.status !== 'failed' ? <Button kind="bad" title="Stop" busy={busy === 'cancel'} disabled={!on} onPress={stop} style={{ flex: 1 }} /> : null}
        </View>
      ) : null}
      {chat ? <Group><Row icon="chat" title="Open its chat" onPress={() => { open(chat.id); router.dismissTo('/'); }} last /></Group> : null}
      {job.files.length ? <Group title={job.files.length === 1 ? '1 file changed' : `${job.files.length} files changed`}>{job.files.map((f, i) => <Row key={f} icon="file" title={f} last={i === job.files.length - 1} />)}</Group> : null}
      {job.held ? <Words kind="small" tone="soft" style={{ paddingHorizontal: 4 }}>What changed can only be seen on your computer, because this project has notes that stay there.</Words> : null}
      {job.diff.trim() ? (
        <View style={{ gap: 8 }}>
          <Words kind="small" tone="soft" accessibilityRole="header" style={{ paddingHorizontal: 4, fontWeight: '600' }}>What changed</Words>
          <ScrollView horizontal style={{ backgroundColor: t.surface, borderRadius: 16 }} contentContainerStyle={{ padding: 12 }}>
            <Text selectable style={{ fontFamily: mono, fontSize: 12.5, lineHeight: 18, color: t.soft }}>
              {lines.slice(0, SHOWN).map((l, i) => <Text key={i} style={/^\+(?!\+\+)/.test(l) ? { color: t.okInk } : /^-(?!--)/.test(l) ? { color: t.badInk } : undefined}>{l + '\n'}</Text>)}
            </Text>
          </ScrollView>
          {lines.length > SHOWN ? <Words kind="small" tone="soft" style={{ paddingHorizontal: 4 }}>The rest is in JARVIS on your computer.</Words> : null}
        </View>
      ) : null}
    </Page>
  );
}
