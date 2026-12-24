import { CameraView, useCameraPermissions } from 'expo-camera';
import * as Clipboard from 'expo-clipboard';
import * as Linking from 'expo-linking';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { computer, pair, phoneName } from '../src/computer.ts';
import { readPairCode, type PairCode } from '../src/core/pair.ts';
import { setSetting, settings } from '../src/data.ts';
import { useStore } from '../src/store.ts';
import { Button, Icon, Notice, Page, tap, Words } from '../src/ui/bits.tsx';
import { useTheme } from '../src/ui/theme.ts';
import { DEVICE } from '../src/device.ts';

/** Joining this phone and a computer: scan, look at the same number on both, and say yes on the computer. */
export default function Pair() {
  const t = useTheme(), router = useRouter(), { c } = useLocalSearchParams<{ c?: string }>();
  const [access, ask] = useCameraPermissions();
  const [used] = useState(() => typeof c === 'string' && c === settings.now.link);      // (Android opens an app's last link again when it brings the app back)
  const [found, setFound] = useState<PairCode | null>(() => (typeof c === 'string' && !used ? readPairCode(c) : null));
  const [match, setMatch] = useState(''), [busy, setBusy] = useState(false), [done, setDone] = useState(false), [problem, setProblem] = useState('');
  const paired = useStore(computer, s => s.paired), going = useRef<ReturnType<typeof pair> | null>(null), seen = useRef('');
  const [link, setLink] = useState(c);
  if (c !== link) {                                         // (a link opened while this screen was already showing)
    setLink(c);
    const code = typeof c === 'string' ? readPairCode(c) : null;
    if (code && !busy) { setProblem(''); setDone(false); setFound(code); }
  }
  useEffect(() => { if (used) router.replace('/'); return () => { going.current?.cancel(); }; }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const start = async (code: PairCode) => {
    setProblem(''); setMatch(''); setBusy(true); setFound(code);
    const mine = going.current = pair(code, setMatch);
    try { await mine.done; if (typeof c === 'string') setSetting({ link: c }); if (going.current === mine) { tap(); setDone(true); } }
    catch (e) { if (going.current === mine) { setProblem(e instanceof Error ? e.message : 'Your computer did not answer.'); setFound(null); } }
    if (going.current === mine) { going.current = null; setBusy(false); }
  };
  const read = (text: string, typed = false) => {
    if (busy || done || (!typed && text === seen.current)) return;
    seen.current = text;
    const code = readPairCode(text);
    if (code) { tap(); start(code); } else setProblem(typed ? `There is no JARVIS code in what you copied. Press Copy link on your computer and send it to this ${DEVICE}.` : 'That is not a JARVIS code.');
  };

  if (used) return null;
  if (done) return (
    <Page title="Connected" close foot={<Button title="Start" onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} />}>
      <View style={{ alignItems: 'center', gap: 14, paddingTop: 48 }}>
        <Icon name="check" size={52} color={t.ok} />
        <Words kind="title" style={{ textAlign: 'center' }}>{`${phoneName()} and ${paired?.name ?? 'your computer'} are connected`}</Words>
        <Words tone="soft" style={{ textAlign: 'center' }}>{paired?.level === 'computer' ? 'You can chat, and approve what JARVIS asks to do there.' : 'You can chat with the JARVIS on your computer from here.'}</Words>
      </View>
    </Page>
  );
  if (busy) return (
    <Page title="Connect" close>
      <View style={{ alignItems: 'center', gap: 16, paddingTop: 48 }}>
        {match ? <>
          <Words tone="soft" style={{ textAlign: 'center' }}>Your computer shows a number. Say yes there only if it is this one:</Words>
          <Words accessibilityLabel={match.split('').join(' ')} style={{ fontSize: 56, lineHeight: 68, fontWeight: '700', letterSpacing: 8, fontVariant: ['tabular-nums'] }}>{match}</Words>
        </> : <><ActivityIndicator size="large" color={t.accent} /><Words tone="soft">Looking for your computer</Words></>}
      </View>
    </Page>
  );
  if (found) return (                                       // (opened by a link: nothing begins until its owner says so here)
    <Page title="Connect" close foot={<><Button title="Connect" onPress={() => start(found)} /><Button kind="plain" title="Not now" onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} /></>}>
      <Words kind="title">Connect to this computer?</Words>
      <Words tone="soft">Only go on if you opened this link from the JARVIS window on your own computer. Messages you send there are read and answered by that computer.</Words>
      {paired ? <Notice>{`This ${DEVICE} is connected to ${paired.name} now. Connecting another computer removes that one from this ${DEVICE}.`}</Notice> : null}
    </Page>
  );
  return (
    <Page title="Connect your computer" close>
      <View style={{ gap: 6 }}>
        <Words>On your computer, open JARVIS, type <Words style={{ fontWeight: '700' }}>/phone</Words> and choose Add a phone. Then point this {DEVICE} at the code.</Words>
        {paired ? <Words kind="small" tone="soft">{`Connecting another computer removes ${paired.name} from this ${DEVICE}.`}</Words> : null}
      </View>
      <View style={{ width: '100%', maxWidth: 380, alignSelf: 'center', aspectRatio: 1, borderRadius: 16, overflow: 'hidden', backgroundColor: t.surface, alignItems: 'center', justifyContent: 'center', padding: access?.granted ? 0 : 24, gap: 14 }}>
        {access?.granted ? <CameraView accessibilityLabel="Camera, looking for the code" style={{ width: '100%', height: '100%' }} facing="back" barcodeScannerSettings={{ barcodeTypes: ['qr'] }} onBarcodeScanned={e => read(e.data)} />
          : <><Icon name="scan" size={44} color={t.soft} /><Button title={access && !access.canAskAgain ? 'Open settings' : 'Turn on the camera'} onPress={() => { if (access && !access.canAskAgain) Linking.openSettings(); else ask(); }} /></>}
      </View>
      {problem ? <Notice tone="bad">{problem}</Notice> : null}
      <Button kind="plain" title="Paste a link instead" onPress={async () => read(await Clipboard.getStringAsync(), true)} />
    </Page>
  );
}
