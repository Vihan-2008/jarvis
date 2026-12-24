import { useRouter } from 'expo-router';
import { useKeepAwake } from 'expo-keep-awake';
import { ExpoSpeechRecognitionModule as Ears, useSpeechRecognitionEvent } from 'expo-speech-recognition';
import { useEffect, useRef, useState } from 'react';
import { AppState, Platform, Pressable, ScrollView, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { writing } from '../src/brain.ts';
import { computer } from '../src/computer.ts';
import { chats, jobs, keys, messages } from '../src/data.ts';
import { useStore } from '../src/store.ts';
import { here, send, stop } from '../src/talk.ts';
import { Button, IconButton, Words } from '../src/ui/bits.tsx';
import { Orb } from '../src/ui/Orb.tsx';
import { useTheme } from '../src/ui/theme.ts';
import { language, Speaker } from '../src/voice.ts';
import { DEVICE } from '../src/device.ts';

type Now = 'listening' | 'thinking' | 'speaking' | 'muted' | 'waiting';
const SAYS: Record<Now, string> = { listening: 'Listening', thinking: 'Thinking', speaking: 'Tap to stop me', muted: 'Tap to talk', waiting: 'Waits for your computer' };

/** Talking: it listens, answers aloud while the answer is still being written, and listens again. */
export default function Voice() {
  useKeepAwake();
  const t = useTheme(), at = useSafeAreaInsets(), router = useRouter();
  const [now, setNow] = useState<Now>('muted'), [heard, setHeard] = useState(''), [level, setLevel] = useState(0), [problem, setProblem] = useState('');
  const state = useRef({ now: 'muted' as Now, heard: '', chat: '', after: -1, gone: false, silent: 0, speaker: null as Speaker | null, watch: [] as (() => void)[] }).current;
  const [answer, setAnswer] = useState(''), asks = useStore(computer, c => c.asks.length);
  const ready = useStore(keys, k => k.list.length > 0) || !!computer.now.paired;
  const go = (to: Now) => { state.now = to; if (!state.gone) setNow(to); };

  const listen = async () => {
    if (state.gone) return;
    quiet();
    if (!(await Ears.requestPermissionsAsync()).granted) { setProblem(`Turn on the microphone and speech recognition for JARVIS in your ${DEVICE}’s settings.`); return go('muted'); }
    if (state.gone) return;
    state.heard = ''; setHeard(''); setProblem(''); go('listening');
    Ears.start({ lang: language(), interimResults: true, addsPunctuation: true, continuous: false, volumeChangeEventOptions: { enabled: true, intervalMillis: 120 },
      ...(Platform.OS === 'ios' ? { iosCategory: { category: 'playAndRecord', categoryOptions: ['defaultToSpeaker', 'allowBluetooth'], mode: 'default' } } : {}) });
  };
  /** Stops speaking and following the answer; the answer itself is still written. */
  const quiet = () => { state.watch.forEach(off => off()); state.watch = []; state.speaker?.stop(); state.speaker = null; setLevel(0); };

  const follow = () => {
    const speaker = state.speaker = new Speaker(() => { if (state.speaker === speaker) listen(); });
    const look = () => {
      if (state.speaker !== speaker) return;
      const chat = chats.get(state.chat);
      if (!chat) return go('muted');
      const live = writing.now.live[chat.id] ?? computer.now.live[chat.remote];
      if (live) { if (live.text) { setAnswer(live.text); if (state.now !== 'speaking') go('speaking'); speaker.feed(live.text, false); } else if (state.now === 'waiting') go('thinking'); return; }
      const last = messages.list(chat.id).findLast(m => m.role === 'assistant' && m.n > state.after);
      const busy = chat.home === 'computer' && (computer.now.busy.includes(chat.remote) || jobs.of(chat.id).length > 0);
      if (last && !busy) { setAnswer(last.text); go('speaking'); speaker.feed(last.text, true); state.watch.forEach(off => off()); state.watch = []; }
      else if (chat.home === 'computer' && computer.now.status !== 'on') go('waiting');
    };
    state.watch = [writing.watch(look), computer.watch(look)];
    look();
  };
  const said = (text: string) => {
    if (here.now.chat) { const all = messages.list(here.now.chat); state.after = all[all.length - 1]?.n ?? -1; } else state.after = -1;
    setAnswer(''); go('thinking');
    state.chat = send(text);
    follow();
  };

  useSpeechRecognitionEvent('result', e => { if (state.now === 'listening') { state.heard = e.results[0]?.transcript ?? state.heard; setHeard(state.heard); } });
  useSpeechRecognitionEvent('volumechange', e => { if (state.now === 'listening') setLevel(Math.max(0, Math.min(1, (e.value + 2) / 12))); });
  useSpeechRecognitionEvent('end', () => {
    if (state.now !== 'listening') return;
    setLevel(0);
    if (state.heard.trim()) { state.silent = 0; said(state.heard.trim()); }
    else if (++state.silent < 3) listen(); else { state.silent = 0; go('muted'); }       // (nobody is there: it stops listening by itself)
  });
  useSpeechRecognitionEvent('error', e => {
    if (state.now !== 'listening' || e.error === 'no-speech' || e.error === 'aborted' || e.error === 'speech-timeout') return;
    setProblem(e.error === 'network' ? `Your ${DEVICE} needs the internet to understand speech.` : e.message || 'Speech recognition is not available right now.'); go('muted');
  });
  useEffect(() => {
    if (ready) listen();
    const app = AppState.addEventListener('change', s => { if (s === 'background') { go('muted'); Ears.abort(); quiet(); } });
    return () => { state.gone = true; app.remove(); Ears.abort(); quiet(); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const touch = () => {
    if (now === 'speaking') { stop(state.chat); listen(); }
    else if (now === 'thinking') { stop(state.chat); quiet(); go('muted'); }
    else if (now === 'listening') { if (state.heard.trim()) Ears.stop(); else { go('muted'); Ears.abort(); } }
    else listen();
  };
  const words = now === 'listening' || now === 'thinking' ? heard : answer;
  return (
    <View style={{ flex: 1, backgroundColor: t.space, paddingTop: at.top + 8, paddingBottom: at.bottom + 20, paddingHorizontal: 20 }}>
      <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', gap: 28 }}>
        <Pressable accessibilityRole="button" accessibilityLabel={now === 'listening' ? 'Done talking' : now === 'muted' || now === 'waiting' ? 'Talk' : 'Stop'} onPress={touch} disabled={!ready} hitSlop={20}><Orb size={220} level={now === 'speaking' ? 0.45 : level} busy={now === 'thinking'} /></Pressable>
        <Words kind="head" tone="soft" accessibilityLiveRegion="polite" style={{ alignSelf: 'stretch', textAlign: 'center' }}>{ready ? SAYS[now] : 'JARVIS needs an AI first'}</Words>
      </View>
      <ScrollView style={{ maxHeight: '34%' }} contentContainerStyle={{ paddingVertical: 12, width: '100%', maxWidth: 560, alignSelf: 'center', gap: 10 }}>
        <Words style={{ fontSize: 19, lineHeight: 28, textAlign: 'center' }}>{words}</Words>
        {problem ? <Words kind="small" tone="bad" style={{ textAlign: 'center' }}>{problem}</Words> : null}
        {ready ? null : <Words tone="soft" style={{ textAlign: 'center' }}>Connect your computer or add a free key, and then you can talk.</Words>}
      </ScrollView>
      {asks ? <Button kind="plain" icon="computer" title="Your computer asks for a yes" onPress={() => router.back()} style={{ marginBottom: 14 }} /> : null}
      <View style={{ flexDirection: 'row', justifyContent: 'center', gap: 44 }}>
        <IconButton name={now === 'muted' ? 'micOff' : 'mic'} label={now === 'muted' ? 'Turn the microphone on' : 'Mute'} fill={t.raised} color={now === 'muted' ? t.bad : t.ink} disabled={!ready} onPress={() => { if (now === 'muted') listen(); else { go('muted'); Ears.abort(); quiet(); } }} />
        <IconButton name="close" label="Finish talking" fill={t.raised} onPress={() => router.back()} />
      </View>
    </View>
  );
}
