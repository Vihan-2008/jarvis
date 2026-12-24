import { useEffect } from 'react';
import { Linking } from 'react-native';
import { canHaveHands, hands, handsOff, lookForHands, openHands } from '../../src/hands.ts';
import { computer } from '../../src/computer.ts';
import { keys } from '../../src/data.ts';
import { useStore } from '../../src/store.ts';
import { Button, Group, Notice, Page, Row, Words } from '../../src/ui/bits.tsx';
import { DEVICE } from '../../src/device.ts';

const FILE = 'https://github.com/Vihan-2008/jarvis/releases/latest/download/JARVIS-Hands.apk';

/** What JARVIS can do in the other apps: a button that opens one, and on Android the hands that tap and type. */
export default function Apps() {
  const is = useStore(hands, h => h.is), key = useStore(keys, k => k.list.length > 0), paired = useStore(computer, c => !!c.paired), on = useStore(computer, c => c.status === 'on' && c.caps.length > 0), can = useStore(computer, c => c.caps.includes('hands'));
  const old = on && !can;
  useEffect(() => { lookForHands(); }, []);
  return (
    <Page title={`Apps on this ${DEVICE}`}>
      <Group title="Opens an app for you" note={`In a chat answered on this ${DEVICE}. JARVIS fills things in, and you press send or call yourself.`}>
        <Row icon="open" title="Messages, WhatsApp, calls, email, maps, Uber, Spotify, YouTube, web search" detail="Try “Write to Mum on WhatsApp that I am ten minutes late”" last />
      </Group>
      {canHaveHands ? <>
        <Group title="Taps and types for you" note="JARVIS Hands is a small extra app. It is separate, so that this app never asks for that much.">
          <Row icon="apps" title="JARVIS Hands" detail={is === 'on' ? 'On. It asks before it uses an app, and before every tap that does more than move around' : is === 'off' ? 'Installed, and turned off' : `Not on this ${DEVICE}`} last />
        </Group>
        {is === 'on' && !key && (!paired || old) ? <Notice>{old ? 'The JARVIS on your computer is older than this app. Update it there, and JARVIS Hands can use the Claude or ChatGPT on it.' : 'It needs an AI. Connect your computer to use the Claude or ChatGPT there, or add a free key in Settings.'}</Notice> : null}
        {is === 'on' ? <Words tone="soft">{`To use it, press “My apps” under the message box and say what to do, or begin with “On my ${DEVICE}”. Such chats stay on this ${DEVICE}.`}</Words> : null}
        <Words tone="soft">It reads the screen of the apps you say yes to. While your computer is connected, those words go through it to the Claude or ChatGPT you use there, which gets nothing else and can do nothing but name the next step. While it is not, they go to the AI whose key is on this {DEVICE}. It says which one before it opens an app. If you have written an AGENTS.md for all your Codex projects, it uses Claude and not ChatGPT, because Codex would send that file along. It never pays, deletes, installs, signs in or fills in passwords, and it stays out of banking, payment and password apps. A Stop button is on the screen the whole time.</Words>
        {is === 'on' ? <>
          <Words tone="soft">If a payment app does not open while it is on, turn it off here, pay, and turn it on again later.</Words>
          <Button kind="bad" title="Turn it off now" onPress={handsOff} />
        </> : is === 'off' ? <Button title="Open JARVIS Hands to turn it on" onPress={openHands} /> : <>
          <Words tone="soft">Android guards this kind of app closely. It may ask you more than once, or not allow it at all. If it does not, leave it: everything else in JARVIS works without it.</Words>
          <Button title="Get JARVIS Hands" icon="open" onPress={() => Linking.openURL(FILE)} />
        </>}
      </> : <Words tone="soft">An iPhone or iPad does not let one app tap or type in another, so the last press is always yours.</Words>}
    </Page>
  );
}
