import * as Speech from 'expo-speech';
import { useEffect, useState } from 'react';
import { setSetting, settings } from '../../src/data.ts';
import { useStore } from '../../src/store.ts';
import { Group, Page, Row } from '../../src/ui/bits.tsx';
import { language } from '../../src/voice.ts';
import { DEVICE } from '../../src/device.ts';

const SPEEDS = [[0.9, 'Slower'], [1, 'Normal'], [1.15, 'Faster']] as const;

export default function VoiceSettings() {
  const voice = useStore(settings, s => s.voice), rate = useStore(settings, s => s.rate), [list, setList] = useState<Speech.Voice[]>([]);
  useEffect(() => {
    const lang = language().slice(0, 2).toLowerCase();
    Speech.getAvailableVoicesAsync().then(all => setList(all.filter(v => v.language.toLowerCase().startsWith(lang)).sort((a, b) => Number(b.quality === 'Enhanced') - Number(a.quality === 'Enhanced') || a.name.localeCompare(b.name)).slice(0, 40)), () => {});
    return () => { Speech.stop().catch(() => {}); };
  }, []);
  const hear = (id: string, r: number) => { Speech.stop().catch(() => {}); Speech.speak('Hello, this is how I sound.', { voice: id || undefined, rate: r }); };
  return (
    <Page title="Voice">
      <Group title="Speed">{SPEEDS.map(([r, name], i) => <Row key={name} title={name} chosen={rate === r} onPress={() => { setSetting({ rate: r }); hear(voice, r); }} last={i === 2} />)}</Group>
      <Group title="Voice" note={`These are the voices on your ${DEVICE}. You can download better ones in its settings, under Accessibility.`}>
        <Row title={`The ${DEVICE}’s own choice`} chosen={!voice} onPress={() => { setSetting({ voice: '' }); hear('', rate); }} last={!list.length} />
        {list.map((v, i) => <Row key={v.identifier} title={v.name} detail={v.language} chosen={voice === v.identifier} onPress={() => { setSetting({ voice: v.identifier }); hear(v.identifier, rate); }} last={i === list.length - 1} />)}
      </Group>
    </Page>
  );
}
