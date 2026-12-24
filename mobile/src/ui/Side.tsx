import { useRouter } from 'expo-router';
import { useDrawerStatus } from 'expo-router/drawer';
import { useDeferredValue, useEffect, useMemo, useState } from 'react';
import { Alert, AppState, BackHandler, SectionList, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { stopPhone } from '../brain.ts';
import { change, connect, computer, freshen } from '../computer.ts';
import { byDay } from '../core/when.ts';
import { changes, chats, projects, type Chat } from '../data.ts';
import { useStore } from '../store.ts';
import { here, open } from '../talk.ts';
import { Button, Group, Icon, IconButton, Notice, Row, tap, Words, type IconName } from './bits.tsx';
import { Sheet, type Leave } from './Sheet.tsx';
import { marked, useTheme, useWide } from './theme.ts';
import { Touch, TouchRow } from './touch.tsx';
import { DEVICE } from '../device.ts';

const LINE = { minHeight: 46, marginHorizontal: 8, paddingHorizontal: 12, borderRadius: 12, flexDirection: 'row', alignItems: 'center', gap: 12 } as const;

export function useComputerLine() {
  return useStore(computer, c => !c.paired ? 'No computer connected' : c.status === 'on' ? `Connected to ${c.paired.name}` : c.status === 'connecting' ? `Looking for ${c.paired.name}` : `${c.paired.name} is off or away`);
}

/** What can be done with one chat. Its computer has to be on for a chat that is kept there. */
function About({ chat, onClose }: { chat: Chat; onClose: () => void }) {
  const t = useTheme(), [name, setName] = useState<string | null>(null), [problem, setProblem] = useState('');
  const far = chat.home === 'computer' && !!chat.remote, on = useStore(computer, c => c.status === 'on'), where = useStore(computer, c => c.paired?.name ?? 'your computer');
  const make = async (to: Parameters<typeof change>[1], leave: Leave) => { setProblem(''); try { await change(chat, to); leave(); } catch (e) { setProblem(e instanceof Error && e.message ? e.message : 'That did not work. Try again.'); } };
  const drop = (leave: Leave) => Alert.alert('Delete this chat?', chat.remote ? `“${chat.title}” goes from this ${DEVICE}. The copy on your computer stays.` : `“${chat.title}” cannot be brought back.`, [{ text: 'Cancel', style: 'cancel' }, { text: 'Delete', style: 'destructive', onPress: () => leave(() => { stopPhone(chat.id); if (here.now.chat === chat.id) open(null); chats.remove(chat.id); }) }]);
  return (
    <Sheet title={name !== null ? 'Rename chat' : chat.title} onClose={onClose}>{leave => name !== null ? (
      <>
        <TextInput {...marked(t)} autoFocus selectTextOnFocus value={name} onChangeText={setName} maxLength={120} accessibilityLabel="Name of the chat" returnKeyType="done" onSubmitEditing={() => { if (name.trim()) make({ title: name.trim() }, leave); }}
          style={{ minHeight: 50, borderRadius: 12, borderWidth: 1, borderColor: t.edge, backgroundColor: t.surface, color: t.ink, fontSize: 17, paddingHorizontal: 14 }} />
        {problem ? <Notice tone="bad">{problem}</Notice> : null}
        <View style={{ flexDirection: 'row', gap: 10 }}><Button kind="plain" title="Cancel" onPress={() => leave()} style={{ flex: 1 }} /><Button title="Save" disabled={!name.trim()} onPress={() => make({ title: name.trim() }, leave)} style={{ flex: 1 }} /></View>
      </>
    ) : (
      <>
        {far && !on ? <Words kind="small" tone="soft" style={{ paddingHorizontal: 4 }}>{`This chat is kept on ${where}. It can be renamed or archived once ${where} is on.`}</Words> : (
          <Group>
            <Row icon="edit" title="Rename" onPress={() => setName(chat.title)} />
            <Row icon={chat.older ? 'unarchive' : 'archive'} title={chat.older ? 'Move back to recent chats' : 'Archive'} onPress={() => make({ archived: !chat.older }, leave)} last={far} />
            {far ? null : <Row icon="trash" title="Delete" bad onPress={() => drop(leave)} last />}
          </Group>
        )}
        {far && on ? <Words kind="small" tone="faint" style={{ paddingHorizontal: 4 }}>{`To delete this chat, delete it on ${where}. It goes from here too.`}</Words> : null}
        {problem ? <Notice tone="bad">{problem}</Notice> : null}
        <Button kind="plain" title="Cancel" onPress={() => leave()} />
      </>
    )}</Sheet>
  );
}

type Place = { at: 'recent' | 'projects' | 'older' } | { at: 'project'; key: string };

/** Everything that has been said, on this phone and on the computer: recent chats, projects, and older ones. */
export function Side({ close }: { close: () => void }) {
  const seen = useDrawerStatus() === 'open';
  const t = useTheme(), safe = useSafeAreaInsets(), router = useRouter(), wide = useWide();
  const [find, setFind] = useState(''), late = useDeferredValue(find.trim()), [place, setPlace] = useState<Place>({ at: 'recent' }), [most, setMost] = useState(400), [about, setAbout] = useState<Chat | null>(null);
  const version = useStore(changes, c => c.chats), now = useStore(here, h => h.chat), busy = useStore(computer, c => c.busy);
  const status = useStore(computer, c => (c.paired ? c.status : 'none')), said = useComputerLine();
  useEffect(() => {                         // (chats made, renamed, deleted or made private on the computer meanwhile)
    if (!seen && !wide) return;
    const look = () => { if (AppState.currentState === 'active') freshen(); };
    look();
    const every = setInterval(look, 60_000), on = AppState.addEventListener('change', look);
    return () => { clearInterval(every); on.remove(); };
  }, [seen, wide]);
  const go = (to: () => void) => { close(); to(); };
  const enter = (to: Place) => { setPlace(to); setMost(400); setFind(''); };
  const key = place.at === 'project' ? place.key : '';
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const { groups, all, older, full } = useMemo(() => {
    const rows = late ? chats.list(late, most) : place.at === 'older' ? chats.older(most) : place.at === 'project' ? chats.inProject(key, most) : place.at === 'projects' ? [] : chats.list('', most);
    return { groups: byDay(rows).map(g => ({ title: g.title, data: g.rows })), all: projects.list(), older: chats.countOlder(), full: rows.length >= most };
  }, [late, version, place.at, key, most]);
  const back = () => enter(place.at === 'project' ? { at: 'projects' } : { at: 'recent' });
  useEffect(() => { if (key && !all.some(p => p.key === key)) setPlace({ at: 'recent' }); }, [key, all]);      // (the project is gone from the computer)
  useEffect(() => { if (place.at === 'recent' || !seen) return; const on = BackHandler.addEventListener('hardwareBackPress', () => { back(); return true; }); return () => on.remove(); });

  const line = (icon: IconName, title: string, count: number, to: Place) => (
    <TouchRow key={title} accessibilityRole="button" accessibilityLabel={`${title}, ${count}`} onPress={() => enter(to)} style={LINE}>
      <Icon name={icon} size={19} color={t.soft} /><Words kind="label" numberOfLines={1} style={{ flex: 1 }}>{title}</Words><Words kind="small" tone="faint">{count.toLocaleString()}</Words><Icon name="next" size={14} color={t.faint} />
    </TouchRow>
  );
  const far = (icon: IconName, title: string, to: string) => (
    <TouchRow key={title} accessibilityRole="button" onPress={() => go(() => router.push(to))} style={LINE}>
      <Icon name={icon} size={19} color={t.soft} /><Words kind="label" numberOfLines={1} style={{ flex: 1 }}>{title}</Words><Icon name="next" size={14} color={t.faint} />
    </TouchRow>
  );
  const top = late ? null : place.at === 'recent' ? <View>{all.length ? line('folder', 'Projects', all.length, { at: 'projects' }) : null}{older ? line('archive', 'Older chats', older, { at: 'older' }) : null}{status !== 'none' ? <>{far('note', 'Notes', '/far/notes')}{far('routine', 'Routines', '/far/routines')}{far('code', 'Code jobs', '/far/jobs')}</> : null}</View>
    : place.at === 'projects' ? <View>{all.map(p => (
      <TouchRow key={p.key} accessibilityRole="button" onPress={() => enter({ at: 'project', key: p.key })} style={LINE}>
        <Icon name="folder" size={19} color={t.soft} /><Words kind="label" numberOfLines={1} style={{ flex: 1 }}>{p.name}</Words><Icon name="next" size={14} color={t.faint} />
      </TouchRow>))}</View> : key ? far('file', 'Files', `/far/files?project=${encodeURIComponent(key)}`) : null;
  const empty = late ? `No chat has “${late}” in it.` : place.at === 'project' ? 'No chats in this project yet.' : place.at === 'older' ? 'Archived chats are listed here.' : place.at === 'recent' ? 'Your chats will be listed here.' : '';
  const title = place.at === 'project' ? all.find(p => p.key === key)?.name ?? '' : place.at === 'projects' ? 'Projects' : 'Older chats';
  return (
    <View style={{ flex: 1, backgroundColor: t.side, paddingTop: safe.top + 8, paddingLeft: safe.left }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', paddingLeft: 16, paddingRight: 6, gap: 4 }}>
        <View style={{ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: t.field, borderRadius: 12, paddingHorizontal: 12 }}>
          <Icon name="search" size={18} color={t.faint} />
          <TextInput {...marked(t)} value={find} onChangeText={x => { setFind(x); setMost(400); }} placeholder="Search all chats" placeholderTextColor={t.faint} accessibilityLabel="Search all chats" autoCorrect={false} clearButtonMode="while-editing" returnKeyType="search" style={{ flex: 1, minHeight: 44, fontSize: 16, color: t.ink, paddingVertical: 0 }} />
        </View>
        <IconButton name="compose" label="New chat" onPress={() => go(() => open(null))} />
      </View>
      {place.at !== 'recent' && !late ? (
        <View style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 6, paddingTop: 6 }}>
          <IconButton name="back" label="Back" size={20} onPress={back} />
          <Words kind="head" accessibilityRole="header" numberOfLines={1} style={{ flex: 1 }}>{title}</Words>
          {key ? <IconButton name="add" label={`New chat in ${title}`} onPress={() => go(() => open(null, key))} /> : null}
        </View>
      ) : null}
      <SectionList sections={groups} keyExtractor={c => c.id} keyboardShouldPersistTaps="handled" stickySectionHeadersEnabled={false} initialNumToRender={20} style={{ flex: 1 }} contentContainerStyle={{ paddingVertical: 8 }}
        onEndReached={() => { if (full) setMost(n => n + 400); }} onEndReachedThreshold={1} ListHeaderComponent={top}
        ListEmptyComponent={empty ? <Words tone="soft" kind="small" style={{ padding: 20 }}>{empty}</Words> : null}
        renderSectionHeader={({ section }) => <Words kind="small" tone="faint" accessibilityRole="header" style={{ paddingHorizontal: 20, paddingTop: 14, paddingBottom: 4, fontWeight: '600' }}>{section.title}</Words>}
        renderItem={({ item: c }) => {
          const from = !key && c.project ? all.find(p => p.key === c.project)?.name : place.at === 'older' ? c.source : '';
          return (
            <TouchRow accessibilityRole="button" accessibilityLabel={`${c.title}${from ? `, ${from}` : ''}${c.home === 'computer' ? ', on your computer' : ''}`} accessibilityHint="Hold to rename, archive or delete" accessibilityState={{ selected: c.id === now }} onPress={() => go(() => open(c.id))} onLongPress={() => { tap(); setAbout(c); }}
              lit={c.id === now} style={[LINE, { paddingVertical: 6, gap: 10 }]}>
              <View style={{ flex: 1 }}><Words kind="label" numberOfLines={1}>{c.title}</Words>{from ? <Words kind="small" tone="faint" numberOfLines={1} style={{ fontSize: 13, lineHeight: 17 }}>{from}</Words> : null}</View>
              {busy.includes(c.remote) ? <View accessibilityLabel="Working" style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: t.accent }} /> : null}
              {c.home === 'phone' && status !== 'none' ? <Icon name="phone" size={16} color={t.faint} /> : null}
            </TouchRow>
          );
        }} />
      <View style={{ flexDirection: 'row', alignItems: 'center', paddingLeft: 12, paddingRight: 6, paddingTop: 6, paddingBottom: safe.bottom + 8 }}>
        <Touch accessibilityRole="button" onPress={() => { if (status === 'off') connect(true); else go(() => router.push(status === 'none' ? '/pair' : '/settings/computer')); }} style={{ flex: 1, minHeight: 48, flexDirection: 'row', gap: 10, alignItems: 'center', paddingHorizontal: 8 }}>
          <View style={{ width: 9, height: 9, borderRadius: 5, backgroundColor: status === 'on' ? t.ok : status === 'connecting' ? t.warn : 'transparent', borderWidth: status === 'on' || status === 'connecting' ? 0 : 1.5, borderColor: t.faint }} />
          <View style={{ flex: 1 }}><Words kind="small" numberOfLines={1}>{said}</Words>{status === 'none' || status === 'off' ? <Words kind="small" tone="accent" style={{ fontWeight: '600' }}>{status === 'none' ? 'Connect one' : 'Try again'}</Words> : null}</View>
        </Touch>
        <IconButton name="settings" label="Settings" onPress={() => go(() => router.push('/settings'))} />
      </View>
      {about ? <About chat={about} onClose={() => setAbout(null)} /> : null}
    </View>
  );
}
