import * as Clipboard from 'expo-clipboard';
import { Image } from 'expo-image';
import { memo, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, FlatList, Linking, Pressable, View } from 'react-native';
import { writing, dropOffer, dropWay, offers, ways } from '../brain.ts';
import { computer, load, tryAgain } from '../computer.ts';
import { plainWords } from '../core/blocks.ts';
import type { Way } from '../core/links.ts';
import { changes, chats, jobs, keys, messages, type About, type Attached, type Job, type Message } from '../data.ts';
import { useStore } from '../store.ts';
import { answerAgain, answerOnPhone, isAway, open, replyTo, send } from '../talk.ts';
import { Answer } from './Answer.tsx';
import { Arrive } from './touch.tsx';
import { Button, Icon, IconButton, Notice, tap, Words } from './bits.tsx';
import { COLUMN, useTheme } from './theme.ts';
import { DEVICE } from '../device.ts';

function Files({ files }: { files: Attached[] }) {
  const t = useTheme();
  if (!files.length) return null;
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, justifyContent: 'flex-end' }}>
      {files.map(f => f.mime.startsWith('image/')
        ? <Image key={f.uri} source={f.uri} accessibilityLabel={f.name} recyclingKey={f.uri} style={{ width: 140, height: 140, borderRadius: 12, backgroundColor: t.raised }} contentFit="cover" />
        : <View key={f.uri} style={{ flexDirection: 'row', gap: 6, alignItems: 'center', backgroundColor: t.raised, borderRadius: 12, padding: 10, maxWidth: 240 }}><Icon name="file" size={18} color={t.soft} /><Words kind="small" numberOfLines={1} style={{ flexShrink: 1 }}>{f.name}</Words></View>)}
    </View>
  );
}

export const whose = (about: About) => (about.role === 'user' ? 'your message' : 'JARVIS');

function Mine({ text, files, about, onReply, children }: { text: string; files: Attached[]; about: About | null; onReply?: () => void; children?: React.ReactNode }) {
  const t = useTheme(), quoted = about ? plainWords(about.text.slice(0, 600)) : '';
  return (
    <View style={{ alignItems: 'flex-end', gap: 6, paddingLeft: onReply ? 0 : 48 }}>
      {about ? (
        <View accessible accessibilityLabel={`In reply to ${whose(about)}: ${quoted.slice(0, 160)}`} style={{ flexDirection: 'row', gap: 6, paddingLeft: 48, paddingRight: 4 }}>
          <View style={{ marginTop: 3 }}><Icon name="reply" size={14} color={t.faint} /></View><Words kind="small" tone="soft" numberOfLines={2} style={{ flexShrink: 1 }}>{quoted}</Words>
        </View>
      ) : null}
      <Files files={files} />
      {text ? (
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4, maxWidth: '100%' }}>
          {onReply ? <IconButton name="reply" label="Reply to your message" size={17} color={t.faint} onPress={onReply} /> : null}
          <View style={{ backgroundColor: t.raised, borderRadius: 16, paddingHorizontal: 16, paddingVertical: 10, flexShrink: 1 }}><Words selectable>{text}</Words></View>
        </View>
      ) : null}
      {children}
    </View>
  );
}

const One = memo(function One({ m, last }: { m: Message; last: boolean }) {
  const t = useTheme(), [copied, setCopied] = useState(false);
  const reply = () => { tap(); replyTo(m.chat, { role: m.role, text: m.text.slice(0, 2000), n: m.n, job: m.job }); };
  if (m.role === 'user') return <Mine text={m.text} files={m.files} about={m.about} onReply={reply} />;
  const phone = chats.get(m.chat)?.home === 'phone' || isAway(m.n);
  return (
    <View style={{ gap: 4 }}>
      {m.text ? <Answer text={m.text} /> : null}
      {m.status === 'stopped' ? <Words kind="small" tone="faint">Stopped.</Words> : null}
      {m.status === 'failed' ? <Words kind="small" tone="bad">This answer did not finish.</Words> : null}
      {m.text ? (
        <View style={{ flexDirection: 'row', alignItems: 'center', marginLeft: -12 }}>
          <IconButton name={copied ? 'check' : 'copy'} label={copied ? 'Copied' : 'Copy answer'} size={18} color={t.soft} onPress={async () => { await Clipboard.setStringAsync(m.text); tap(); setCopied(true); setTimeout(() => setCopied(false), 1500); }} />
          <IconButton name="reply" label="Reply to this answer" size={18} color={t.soft} onPress={reply} />
          {phone && last ? <IconButton name="again" label="Answer again" size={18} color={t.soft} onPress={() => answerAgain(m.chat)} /> : null}
          {last && m.by ? <Words kind="small" tone="faint" numberOfLines={1} style={{ flexShrink: 1 }}>{m.by}</Words> : null}
        </View>
      ) : null}
    </View>
  );
});

function Waiting({ job, name, off }: { job: Job; name: string; off: boolean }) {
  const t = useTheme(), hasKey = useStore(keys, k => k.list.length > 0);
  return (
    <Mine text={job.text} files={job.files} about={job.about}>
      <View style={{ flexDirection: 'row', gap: 6, alignItems: 'center' }}>
        <Icon name={job.problem ? 'warn' : 'clock'} size={15} color={job.problem ? t.bad : t.faint} />
        <Words kind="small" tone={job.problem ? 'bad' : 'soft'} style={{ flexShrink: 1 }}>{job.problem || (off ? `Waits until ${name} is on` : 'Sending')}</Words>
      </View>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 18, justifyContent: 'flex-end' }}>
        {job.problem ? <Link title="Try again" onPress={() => tryAgain(job)} /> : null}
        {(off || job.problem) && hasKey ? <Link title={`Answer on this ${DEVICE} instead`} onPress={() => answerOnPhone(job)} /> : null}
        {off || job.problem ? <Link title="Remove" onPress={() => jobs.done(job)} /> : null}
      </View>
    </Mine>
  );
}
const Link = ({ title, onPress }: { title: string; onPress: () => void }) => <Pressable accessibilityRole="button" onPress={onPress} hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }} style={{ minHeight: 32, justifyContent: 'center' }}><Words kind="small" tone="accent" style={{ fontWeight: '600' }}>{title}</Words></Pressable>;

type Item = { key: string; m?: Message; job?: Job; live?: { text: string; step: string }; offer?: string; way?: Way; away?: boolean };

/** One chat, newest at the bottom: what was said, the answer being written, and what still waits for the computer. */
export function Chat({ id }: { id: string }) {
  const t = useTheme();
  const version = useStore(changes, c => c.messages[id] ?? 0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const { all, waits, chat } = useMemo(() => ({ all: messages.list(id), waits: jobs.of(id), chat: chats.get(id) }), [id, version]);
  const remote = chat?.home === 'computer' ? chat.remote : '';
  const status = useStore(computer, c => c.status), name = useStore(computer, c => c.paired?.name ?? 'your computer');
  const far = useStore(computer, c => (remote ? c.live[remote] : undefined)), busy = useStore(computer, c => !!remote && c.busy.includes(remote));
  const near = useStore(writing, w => w.live[id]), offer = useStore(offers, o => o.of[id]), to = useStore(ways, o => o.of[id]);
  const [older, setOlder] = useState(false), [problem, setProblem] = useState('');
  useEffect(() => { setProblem(''); if (remote && status === 'on') load(id).catch(e => setProblem(e instanceof Error ? e.message : '')); }, [id, remote, status]);

  const live = near ?? far ?? (busy ? { text: '', step: '' } : undefined);
  const items: Item[] = [
    ...all.flatMap((m, i) => [...(isAway(m.n) && !isAway(all[i - 1]?.n ?? 0) ? [{ key: 'away', away: true }] : []), { key: `m${m.n}`, m }]), ...(live ? [{ key: 'live', live }] : []), ...(offer && !live ? [{ key: 'offer', offer }] : []), ...(to && !live ? [{ key: 'way', way: to }] : []), ...waits.map(job => ({ key: job.id, job })),
  ].reverse();
  const lastN = all[all.length - 1]?.n;
  // What was there when the chat was opened does not move, nor does an answer that was already being read while it was written.
  const there = useMemo(() => ({ id, n: lastN ?? 0, at: Date.now() }), [id]); // eslint-disable-line react-hooks/exhaustive-deps
  const still = (i: Item) => (i.m ? i.m.role !== 'user' || i.m.n <= there.n || !!remote : Date.now() - there.at < 600);
  const more = async () => { if (older || !remote || status !== 'on' || !all[0]?.n) return; setOlder(true); await load(id, true).catch(() => {}); setOlder(false); };
  const column = { width: '100%', maxWidth: COLUMN, alignSelf: 'center', paddingHorizontal: 16, paddingVertical: 10 } as const;
  if (!items.length) return (
    <View style={{ flex: 1, justifyContent: 'center', padding: 24, gap: 12, alignItems: 'center' }}>
      {remote && status === 'on' && !problem ? <ActivityIndicator color={t.soft} /> : <Words tone="soft" style={{ textAlign: 'center' }}>{problem || (remote ? `This chat is on ${name}. It opens here once ${name} is on.` : 'Nothing here yet.')}</Words>}
    </View>
  );
  return (
    <FlatList inverted data={items} keyExtractor={i => i.key} keyboardDismissMode="interactive" keyboardShouldPersistTaps="handled" onEndReached={more} onEndReachedThreshold={0.4} initialNumToRender={12}
      maintainVisibleContentPosition={{ minIndexForVisible: 0, autoscrollToTopThreshold: 80 }} contentContainerStyle={{ paddingVertical: 8 }}
      ListFooterComponent={older ? <ActivityIndicator color={t.soft} style={{ padding: 16 }} /> : null}
      renderItem={({ item }) => (
        <View style={column}><Arrive still={still(item)}>
          {item.m ? <One m={item.m} last={item.m.n === lastN && !live} />
            : item.away ? <Words kind="small" tone="faint" style={{ textAlign: 'center' }}>{status === 'on' ? `Adding this to the chat on ${name}` : `Answered on this ${DEVICE}. Added to the chat on ${name} once it is on.`}</Words>
            : item.job ? <Waiting job={item.job} name={name} off={status !== 'on'} />
              : item.way ? <View style={{ gap: 10, backgroundColor: t.surface, borderRadius: 16, padding: 14 }}>
                <View style={{ gap: 4 }}><Words kind="head">{item.way.title}</Words>{item.way.lines.map((l, i) => <Words key={i}>{l}</Words>)}</View>
                <View style={{ flexDirection: 'row', gap: 10 }}><Button kind="plain" title="Not now" onPress={() => dropWay(id)} style={{ flex: 1 }} /><Button title={item.way.button} icon="open" onPress={() => { const { url } = item.way!; Linking.openURL(url).then(() => dropWay(id), () => setProblem(`There is no app on this ${DEVICE} that opens this.`)); }} style={{ flex: 1.4 }} /></View>
              </View>
              : item.offer ? <View style={{ gap: 10, backgroundColor: t.surface, borderRadius: 16, padding: 14 }}>
                <Words kind="small" tone="soft">{`JARVIS on ${name} can do this${status === 'on' ? '' : ' once it is on'}:`}</Words><Words>{item.offer}</Words>
                <View style={{ flexDirection: 'row', gap: 10 }}><Button kind="plain" title="Not now" onPress={() => dropOffer(id)} style={{ flex: 1 }} /><Button title="Hand it over" onPress={() => { dropOffer(id); hand(item.offer!); }} style={{ flex: 1 }} /></View>
              </View>
                : <View accessibilityLiveRegion="polite" style={{ gap: 8 }}>
                  {item.live!.text ? <Answer text={item.live!.text} /> : null}
                  {item.live!.step || !item.live!.text ? <View style={{ flexDirection: 'row', gap: 10, alignItems: 'center' }}><ActivityIndicator size="small" color={t.accent} /><Words kind="small" tone="soft" numberOfLines={2} style={{ flex: 1 }}>{item.live!.step || 'Thinking'}</Words></View> : null}
                </View>}
        </Arrive></View>
      )}
      ListHeaderComponent={problem ? <View style={column}><Notice>{problem}</Notice></View> : null} />
  );
}

function hand(task: string) {
  const chat = chats.add('computer', task.slice(0, 48));
  open(chat.id);
  send(task);
}
