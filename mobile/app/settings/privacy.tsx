import { Page, Words } from '../../src/ui/bits.tsx';
import { View } from 'react-native';
import { DEVICE } from '../../src/device.ts';

const PARTS = [
  [`Chats answered on this ${DEVICE}`, 'Your message, the recent part of that chat and any files you add go to the AI service whose key you use, and nowhere else on the way. That service’s own rules apply to it.'],
  ['A copy on your computer', `Once a computer is connected, chats answered on this ${DEVICE} are copied to it through the encrypted link, so they are in one place. Deleting a chat here leaves that copy there. You can switch this off in Settings, under Computer. What you write in one of the computer’s own chats always goes to it.`],
  ['Chats on your computer', 'They go through an encrypted link between the two. When they cannot reach each other directly, the encrypted messages pass through a relay that cannot read them. Your computer then uses the AI you set up there.'],
  ['Your other apps', `On Android, if you add JARVIS Hands and turn it on: the words on the screen of the apps you say yes to go to the AI that chooses each step, while it works on your task. That is the Claude or ChatGPT on your computer while it is connected, reached through the encrypted link, and otherwise the AI service whose key is on this ${DEVICE}. Your computer keeps none of it, and once JARVIS works your apps in a chat, nothing more of that chat is copied there. Screens that ask for a password, a code or a card are not passed on. A button that opens another app only fills in what you see on it.`],
  ['Talking', `Your ${DEVICE} turns speech into words with Apple’s or Google’s own service, which may send the sound to them. Answers are read aloud by the ${DEVICE} itself.`],
  ['What stays here', `Chats are saved in this app. Keys are in the ${DEVICE}’s secure storage. On an iPhone or iPad, its own backup includes the chats but not the keys; on Android it includes neither. There is no account, and nothing about how you use the app is collected.`],
];
export default function Privacy() {
  return <Page title="What goes where">{PARTS.map(([head, body]) => <View key={head} style={{ gap: 4 }}><Words kind="head" accessibilityRole="header">{head}</Words><Words tone="soft">{body}</Words></View>)}</Page>;
}
