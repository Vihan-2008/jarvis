import { useRouter, useNavigation } from 'expo-router';
import { useEffect } from 'react';
import { BackHandler, Keyboard, Pressable, ScrollView, useWindowDimensions, View } from 'react-native';
import { KeyboardAvoidingView } from 'react-native-keyboard-controller';
import Animated from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { writing } from '../../src/brain.ts';
import { computer } from '../../src/computer.ts';
import { hands } from '../../src/hands.ts';
import { APPS, changes, chats, keys, projects, setSetting, settings, type Home as Place } from '../../src/data.ts';
import { useStore } from '../../src/store.ts';
import { beside, here, open, replies, replyTo, send, stop, toApps } from '../../src/talk.ts';
import { Ask } from '../../src/ui/Ask.tsx';
import { Button, Icon, IconButton, Notice, tap, Words } from '../../src/ui/bits.tsx';
import { Chat } from '../../src/ui/Chat.tsx';
import { Composer } from '../../src/ui/Composer.tsx';
import { useFoot } from '../../src/ui/foot.ts';
import { Orb } from '../../src/ui/Orb.tsx';
import { useComputerLine } from '../../src/ui/Side.tsx';
import { COLUMN, useTheme, useWide } from '../../src/ui/theme.ts';
import { DEVICE } from '../../src/device.ts';

/** Which of the two answers a new chat. */
function Where({ at }: { at: Place }) {
  const t = useTheme(), name = useStore(computer, c => c.paired?.name ?? '');
  return (
    <View accessibilityRole="radiogroup" style={{ flexDirection: 'row', alignSelf: 'center', backgroundColor: t.surface, borderRadius: 12, padding: 4, maxWidth: '100%' }}>
      {(['computer', 'phone'] as const).map(p => (
        <Pressable key={p} accessibilityRole="radio" accessibilityState={{ checked: at === p }} onPress={() => { tap(); setSetting({ place: p }); }} style={{ flexDirection: 'row', gap: 7, alignItems: 'center', minHeight: 40, paddingHorizontal: 14, borderRadius: 8, flexShrink: 1, backgroundColor: at === p ? t.high : 'transparent' }}>
          <Icon name={p} size={17} color={at === p ? t.ink : t.soft} /><Words kind="small" tone={at === p ? 'ink' : 'soft'} numberOfLines={1} style={{ flexShrink: 1, fontWeight: at === p ? '600' : '400' }}>{p === 'computer' ? name : `This ${DEVICE}`}</Words>
        </Pressable>
      ))}
    </View>
  );
}

function Empty() {
  const router = useRouter(), paired = useStore(computer, c => c.paired), removed = useStore(settings, s => s.removed);
  const hasKey = useStore(keys, k => k.list.length > 0), place = useStore(settings, s => s.place);
  const off = useStore(computer, c => c.status !== 'on' && !!c.problem);      // (it was tried, and did not answer)
  useEffect(() => () => { if (settings.now.removed) setSetting({ removed: '' }); }, []);      // (said until a chat is opened: then it has been read)
  const ready = !!paired || hasKey, low = useWindowDimensions().height < 520;      // (a phone held sideways: the words come before the picture)
  return (
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ flexGrow: 1, justifyContent: 'center', alignItems: 'center', padding: low ? 10 : 24, gap: low ? 10 : 22 }}>
      <Orb size={low ? 72 : ready ? 148 : 168} />
      {removed ? <Notice>{`${removed} removed this ${DEVICE}. Its chats and keys are gone from here. You can connect it again.`}</Notice> : null}
      {ready ? <><Words kind="title" accessibilityRole="header" style={{ textAlign: 'center', fontWeight: '600' }}>What can I do for you?</Words>{paired && hasKey ? <Where at={place} /> : null}{paired && off && (place === 'computer' || !hasKey) ? <Words kind="small" tone="soft" style={{ textAlign: 'center', maxWidth: 340 }}>{hasKey ? `${paired.name} is off or away. Messages for it wait here, or choose This ${DEVICE} for an answer now.` : `${paired.name} is off or away. Messages for it wait here until it is back.`}</Words> : null}</> : (
        <View style={{ gap: 14, width: '100%', maxWidth: 420 }}>
          <Words kind="title" accessibilityRole="header" style={{ textAlign: 'center' }}>Hello, I’m JARVIS</Words>
          <Words tone="soft" style={{ textAlign: 'center' }}>Connect your computer to use everything JARVIS can do there. Add a free key, and I also answer here with the computer off.</Words>
          <Button title="Connect my computer" icon="scan" onPress={() => router.push('/pair')} style={{ marginTop: 8 }} />
          <Button kind="plain" title="Use a free key" icon="key" onPress={() => router.push('/settings/ai?id=gemini')} />
        </View>
      )}
    </ScrollView>
  );
}

export default function Home() {
  const t = useTheme(), at = useSafeAreaInsets(), nav = useNavigation<any>(), router = useRouter(), foot = useFoot(Math.max(at.bottom, 10), 10);
  const id = useStore(here, h => h.chat), project = useStore(here, h => h.project), wide = useWide();
  useStore(changes, c => c.chats);
  const chat = id ? chats.get(id) : null, line = useComputerLine();
  const asks = useStore(computer, c => c.asks), paired = useStore(computer, c => !!c.paired), hasKey = useStore(keys, k => k.list.length > 0);
  const running = useStore(writing, w => !!id && !!w.live[id]), away = useStore(computer, c => !!chat?.remote && chat.home === 'computer' && c.busy.includes(chat.remote));
  const about = useStore(replies, r => (id ? r.of[id] ?? null : null));
  const canApps = useStore(hands, h => h.is === 'on'), next = useStore(toApps, a => a.on), inApps = chat?.source === APPS;
  const ask = asks.find(a => a.chat && a.chat === chat?.remote) ?? asks[0];
  useEffect(() => { if (id && !chat) open(null); }, [id, chat]);
  useEffect(() => {                                          // (Back on Android: from a chat to a new one, then out of the app)
    const back = BackHandler.addEventListener('hardwareBackPress', () => { if (!nav.isFocused() || !here.now.chat && !here.now.project) return false; open(null); return true; });
    return () => back.remove();
  }, [nav]);
  const say = (text: string, files: Parameters<typeof send>[1]) => { if (!paired && !hasKey) { router.push('/pair'); return; } send(text, files); };
  return (
    <KeyboardAvoidingView behavior="padding" style={{ flex: 1, backgroundColor: t.bg, paddingTop: at.top, paddingLeft: at.left, paddingRight: at.right }}>
      <View style={{ minHeight: 52, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 6 }}>
        <IconButton name={wide ? 'side' : 'menu'} label={wide ? 'Show or hide the list of chats' : 'Chats and settings'} onPress={() => { Keyboard.dismiss(); if (wide) beside.set(b => ({ shown: !b.shown })); else nav.openDrawer(); }} />
        <View style={{ flex: 1, alignItems: 'center' }}>
          <Words kind="head" numberOfLines={1} accessibilityRole="header">{chat?.title ?? (project ? projects.name(project) : 'JARVIS')}</Words>
          {!chat && project ? <Words kind="small" tone="soft" style={{ fontSize: 12.5, lineHeight: 16 }}>New chat in this project</Words> : null}
          {chat ? <Words kind="small" tone="soft" numberOfLines={1} style={{ fontSize: 12.5, lineHeight: 16 }}>{[chat.project ? projects.name(chat.project) : '', inApps ? `In your apps, kept on this ${DEVICE}` : chat.home === 'phone' ? `On this ${DEVICE}` : line].filter(Boolean).join(' · ')}</Words> : null}
        </View>
        <IconButton name="compose" label="New chat" disabled={!chat && !project} onPress={() => open(null)} />
      </View>
      <View style={{ flex: 1 }}>{chat ? <Chat key={chat.id} id={chat.id} /> : <Empty />}</View>
      <Animated.View style={[{ width: '100%', maxWidth: COLUMN, alignSelf: 'center', paddingHorizontal: 12, paddingTop: 6, gap: 10 }, foot]}>
        {ask ? <Ask key={ask.id} ask={ask} more={asks.length - 1} /> : null}
        <Composer about={about} onDropReply={() => { if (id) replyTo(id, null); }} running={running || away} onSend={say} onStop={() => { if (chat) stop(chat.id); }} apps={inApps ? { on: true } : canApps ? { on: next, set: on => toApps.set({ on }) } : undefined}
          hint={inApps || canApps && next ? 'What should I do in your apps?' : chat ? 'Reply to JARVIS' : 'Ask JARVIS'} />
      </Animated.View>
    </KeyboardAvoidingView>
  );
}
