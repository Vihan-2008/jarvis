import { useRouter } from 'expo-router';
import { useDeferredValue, useMemo, useState } from 'react';
import { Alert, Pressable, SectionList, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { stopPhone } from '../brain.ts';
import { connect, computer } from '../computer.ts';
import { byDay } from '../core/when.ts';
import { changes, chats, type Chat } from '../data.ts';
import { useStore } from '../store.ts';
import { here, open } from '../talk.ts';
import { Icon, IconButton, tap, Words } from './bits.tsx';
import { useTheme } from './theme.ts';

export function useComputerLine() {
  return useStore(computer, c => !c.paired ? 'No computer connected' : c.status === 'on' ? `Connected to ${c.paired.name}` : c.status === 'connecting' ? `Looking for ${c.paired.name}` : `${c.paired.name} is off or away`);
}

/** Everything that has been said, on this phone and on the computer, in one list. */
export function Side({ close }: { close: () => void }) {
  const t = useTheme(), at = useSafeAreaInsets(), router = useRouter();
  const [find, setFind] = useState(''), late = useDeferredValue(find);
  const version = useStore(changes, c => c.chats), now = useStore(here, h => h.chat), busy = useStore(computer, c => c.busy);
  const status = useStore(computer, c => (c.paired ? c.status : 'none')), said = useComputerLine();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const groups = useMemo(() => byDay(chats.list(late)).map(g => ({ title: g.title, data: g.rows })), [late, version]);
  const go = (to: () => void) => { close(); to(); };
  const hold = (c: Chat) => {
    if (c.home === 'computer') return Alert.alert(c.title, 'This chat is kept on your computer. Delete it there, and it goes from here too.');
    Alert.alert('Delete this chat?', c.remote ? `“${c.title}” goes from this phone. The copy on your computer stays.` : `“${c.title}” cannot be brought back.`, [{ text: 'Cancel', style: 'cancel' }, { text: 'Delete', style: 'destructive', onPress: () => { stopPhone(c.id); if (now === c.id) open(null); chats.remove(c.id); } }]);
  };
  return (
    <View style={{ flex: 1, backgroundColor: t.side, paddingTop: at.top + 8, paddingLeft: at.left }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', paddingLeft: 16, paddingRight: 6, gap: 4 }}>
        <View style={{ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: t.raised, borderRadius: 12, paddingHorizontal: 12 }}>
          <Icon name="search" size={18} color={t.faint} />
          <TextInput value={find} onChangeText={setFind} placeholder="Search chats" placeholderTextColor={t.faint} accessibilityLabel="Search chats" autoCorrect={false} clearButtonMode="while-editing" returnKeyType="search" style={{ flex: 1, minHeight: 44, fontSize: 16, color: t.ink, paddingVertical: 0 }} />
        </View>
        <IconButton name="compose" label="New chat" onPress={() => go(() => open(null))} />
      </View>
      <SectionList sections={groups} keyExtractor={c => c.id} keyboardShouldPersistTaps="handled" stickySectionHeadersEnabled={false} initialNumToRender={20} style={{ flex: 1 }} contentContainerStyle={{ paddingVertical: 8 }}
        ListEmptyComponent={<Words tone="soft" kind="small" style={{ padding: 20 }}>{late ? `No chat has “${late}” in it.` : 'Your chats will be listed here.'}</Words>}
        renderSectionHeader={({ section }) => <Words kind="small" tone="faint" accessibilityRole="header" style={{ paddingHorizontal: 20, paddingTop: 14, paddingBottom: 4, fontWeight: '600' }}>{section.title}</Words>}
        renderItem={({ item: c }) => (
          <Pressable accessibilityRole="button" accessibilityLabel={`${c.title}${c.home === 'computer' ? ', on your computer' : ''}`} accessibilityHint="Hold for more" accessibilityState={{ selected: c.id === now }} onPress={() => go(() => open(c.id))} onLongPress={() => { tap(); hold(c); }}
            style={({ pressed }) => ({ minHeight: 46, marginHorizontal: 8, paddingHorizontal: 12, borderRadius: 12, flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: c.id === now || pressed ? t.raised : 'transparent' })}>
            <Words kind="label" numberOfLines={1} style={{ flex: 1 }}>{c.title}</Words>
            {busy.includes(c.remote) ? <View accessibilityLabel="Working" style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: t.accent }} /> : null}
            {c.home === 'computer' ? <Icon name="computer" size={16} color={t.faint} /> : null}
          </Pressable>
        )} />
      <View style={{ flexDirection: 'row', alignItems: 'center', paddingLeft: 12, paddingRight: 6, paddingTop: 6, paddingBottom: at.bottom + 8 }}>
        <Pressable accessibilityRole="button" onPress={() => { if (status === 'off') connect(true); else go(() => router.push(status === 'none' ? '/pair' : '/settings/computer')); }} style={({ pressed }) => ({ flex: 1, minHeight: 48, flexDirection: 'row', gap: 10, alignItems: 'center', paddingHorizontal: 8, opacity: pressed ? 0.6 : 1 })}>
          <View style={{ width: 9, height: 9, borderRadius: 5, backgroundColor: status === 'on' ? t.ok : status === 'connecting' ? t.warn : 'transparent', borderWidth: status === 'on' || status === 'connecting' ? 0 : 1.5, borderColor: t.faint }} />
          <View style={{ flex: 1 }}><Words kind="small" numberOfLines={1}>{said}</Words>{status === 'none' || status === 'off' ? <Words kind="small" tone="accent" style={{ fontWeight: '600' }}>{status === 'none' ? 'Connect one' : 'Try again'}</Words> : null}</View>
        </Pressable>
        <IconButton name="settings" label="Settings" onPress={() => go(() => router.push('/settings'))} />
      </View>
    </View>
  );
}
