import Constants from 'expo-constants';
import { useRouter } from 'expo-router';
import { Alert } from 'react-native';
import { writing, stopPhone } from '../../src/brain.ts';
import { service } from '../../src/core/ai.ts';
import { computer } from '../../src/computer.ts';
import { eraseChats, keys, setSetting, settings } from '../../src/data.ts';
import { canHaveHands, hands } from '../../src/hands.ts';
import { useStore } from '../../src/store.ts';
import { open } from '../../src/talk.ts';
import { isOwner } from '../../src/ui/Ask.tsx';
import { Group, Page, Row } from '../../src/ui/bits.tsx';
import { DEVICE } from '../../src/device.ts';

const THEMES = [['system', `Same as the ${DEVICE}`], ['dark', 'Night'], ['light', 'Day']] as const;

export default function Settings() {
  const router = useRouter(), s = useStore(settings, x => x), paired = useStore(computer, c => c.paired), have = useStore(keys, k => k.list), held = useStore(hands, h => h.is);
  const first = have.find(k => k.id === s.ai) ?? have[0];
  const lock = async (on: boolean) => { const no = await isOwner(on ? 'Lock JARVIS' : 'Stop locking JARVIS'); if (!no) setSetting({ lock: on }); else if (no !== 'cancelled') Alert.alert('Not changed', no); };
  const erase = () => Alert.alert(`Delete all chats on this ${DEVICE}?`, 'They cannot be brought back. Chats kept on your computer stay there.', [{ text: 'Cancel', style: 'cancel' }, { text: 'Delete all', style: 'destructive', onPress: () => { Object.keys(writing.now.live).forEach(stopPhone); open(null); eraseChats(); } }]);
  return (
    <Page title="Settings">
      <Group>
        <Row icon="computer" title="Computer" value={paired?.name ?? 'Not connected'} onPress={() => router.push(paired ? '/settings/computer' : '/pair')} />
        <Row icon="key" title={`AI on this ${DEVICE}`} value={first ? service(first.id)?.name : 'None yet'} onPress={() => router.push('/settings/ai')} />
        <Row icon="apps" title={`Apps on this ${DEVICE}`} value={canHaveHands ? (held === 'on' ? 'On' : 'Off') : undefined} onPress={() => router.push('/settings/apps')} />
        <Row icon="speaker" title="Voice" onPress={() => router.push('/settings/voice')} last />
      </Group>
      <Group title="Appearance">{THEMES.map(([id, name], i) => <Row key={id} title={name} chosen={s.theme === id} onPress={() => setSetting({ theme: id })} last={i === 2} />)}</Group>
      <Group title="Privacy" note="Approving something on your computer always checks that it is you, whether this is on or off.">
        <Row icon="lock" title="Lock JARVIS" detail="Asks for your face, finger or code after 30 seconds away" on={s.lock} onSwitch={lock} />
        <Row icon="shield" title="What goes where" onPress={() => router.push('/settings/privacy')} />
        <Row icon="trash" title={`Delete all chats on this ${DEVICE}`} bad onPress={erase} last />
      </Group>
      <Group note={`JARVIS for phones ${Constants.expoConfig?.version ?? ''}`}><Row icon="info" title="Help and licences" onPress={() => router.push('/settings/about')} last /></Group>
    </Page>
  );
}
