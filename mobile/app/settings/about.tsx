import * as Linking from 'expo-linking';
import { Group, Page, Row } from '../../src/ui/bits.tsx';

const go = (url: string) => () => { Linking.openURL(url).catch(() => {}); };
export default function About() {
  return (
    <Page title="Help and licences">
      <Group><Row title="Guide" detail="How to connect, and what JARVIS can do" onPress={go('https://vihan-2008.github.io/jarvis/')} /><Row title="Send feedback" detail="A problem or an idea, without an account" onPress={go('https://vihan-2008.github.io/jarvis/feedback.html')} /><Row title="Source code and licences" onPress={go('https://github.com/Vihan-2008/jarvis')} last /></Group>
      <Group title="Made with"><Row title="Expo and React Native" detail="MIT licence" /><Row title="iroh" detail="MIT or Apache 2.0 licence" last /></Group>
    </Page>
  );
}
