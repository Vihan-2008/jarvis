import { Page, Words } from '../../src/ui/bits.tsx';
import { View } from 'react-native';

const PARTS = [
  ['Chats answered on this phone', 'Your message, the recent part of that chat and any files you add go to the AI service whose key you use, and nowhere else on the way. That service’s own rules apply to it.'],
  ['Chats on your computer', 'They go through an encrypted link between the two. When they cannot reach each other directly, the encrypted messages pass through a relay that cannot read them. Your computer then uses the AI you set up there.'],
  ['Talking', 'Your phone turns speech into words with Apple’s or Google’s own service, which may send the sound to them. Answers are read aloud by the phone itself.'],
  ['What stays here', 'Chats are saved in this app. Keys are in the phone’s secure storage. On an iPhone, the phone’s own backup includes the chats but not the keys; on Android it includes neither. There is no account, and nothing about how you use the app is collected.'],
];
export default function Privacy() {
  return <Page title="What goes where">{PARTS.map(([head, body]) => <View key={head} style={{ gap: 4 }}><Words kind="head" accessibilityRole="header">{head}</Words><Words tone="soft">{body}</Words></View>)}</Page>;
}
