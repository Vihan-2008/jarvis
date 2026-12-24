import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Alert } from 'react-native';
import { computer, connect, disconnect, keepAll } from '../../src/computer.ts';
import { keys, setSetting, settings } from '../../src/data.ts';
import { useStore } from '../../src/store.ts';
import { service } from '../../src/core/ai.ts';
import { Button, Group, Page, Row } from '../../src/ui/bits.tsx';
import { DEVICE } from '../../src/device.ts';

export default function Computer() {
  const router = useRouter(), c = useStore(computer, x => x), keep = useStore(settings, s => s.keep), handed = useStore(keys, k => k.list.filter(x => !x.own)), [busy, setBusy] = useState(false);
  const gone = !c.paired;
  useEffect(() => { if (gone) router.replace('/settings'); }, [gone, router]);
  if (!c.paired) return null;
  const remove = () => Alert.alert(`Disconnect from ${c.paired!.name}?`, `Its chats and the keys it gave this ${DEVICE} are removed from here. Nothing is deleted on the computer.`, [{ text: 'Cancel', style: 'cancel' }, { text: 'Disconnect', style: 'destructive', onPress: async () => { setBusy(true); await disconnect(); } }]);
  return (
    <Page title="Computer">
      <Group note={c.status === 'on' ? (c.path === 'relay' ? 'The two could not reach each other directly, so what they say passes through a relay. It is encrypted, and the relay cannot read it.' : undefined) : `${c.paired.name} has to be on, awake and online, with JARVIS open. Messages you send now wait on this ${DEVICE}.`}>
        <Row icon="computer" title={c.paired.name} detail={c.status === 'on' ? 'Connected' : c.status === 'connecting' ? 'Looking for it' : 'Off or away'} />
        <Row icon="shield" title={`What this ${DEVICE} may do`} detail={c.paired.level === 'computer' ? 'Chat, use the computer, and approve what JARVIS asks there' : 'Chat. Work on the computer has to be approved there'} last={c.status !== 'off'} />
        {c.status === 'off' ? <Row icon="again" title="Try again now" onPress={() => connect(true)} last /> : null}
      </Group>
      <Group note="You choose which keys it shares in JARVIS on the computer, under /phone.">
        <Row icon="key" title="Keys from this computer" detail={handed.length ? handed.map(k => service(k.id)?.name).join(', ') : 'None'} />
        <Row title={`Keep this ${DEVICE}’s chats there too`} detail="So they are in one place" on={keep} onSwitch={on => { setSetting({ keep: on }); if (on) keepAll().catch(() => {}); }} last />
      </Group>
      <Button kind="bad" title="Disconnect" busy={busy} onPress={remove} />
    </Page>
  );
}
