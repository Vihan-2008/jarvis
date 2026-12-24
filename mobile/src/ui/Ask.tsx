import * as Local from 'expo-local-authentication';
import { useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { answer, type Ask as Question } from '../computer.ts';
import { chats } from '../data.ts';
import { Button, Icon, Words } from './bits.tsx';
import { mono, useTheme } from './theme.ts';
import { DEVICE } from '../device.ts';

/** Checks that it is the owner holding the phone. */
export async function isOwner(why: string): Promise<string> {
  if ((await Local.getEnrolledLevelAsync()) === Local.SecurityLevel.NONE) return `Set a screen lock on this ${DEVICE} first. JARVIS uses it to check that it is you.`;
  const got = await Local.authenticateAsync({ promptMessage: why, cancelLabel: 'Cancel', disableDeviceFallback: false });
  return got.success ? '' : got.error === 'user_cancel' || got.error === 'system_cancel' || got.error === 'app_cancel' ? 'cancelled' : 'That did not work. Try again.';
}

/** JARVIS on the computer wants a yes. All of what it asks is shown, and a yes needs the owner's face, finger or code. */
export function Ask({ ask, more }: { ask: Question; more: number }) {
  const t = useTheme(), [busy, setBusy] = useState(''), [problem, setProblem] = useState('');
  const chat = chats.byRemote(ask.chat);
  const say = async (yes: boolean) => {
    if (busy) return;
    setProblem(''); setBusy(yes ? 'yes' : 'no');
    try {
      const no = yes ? await isOwner('Approve this on your computer') : '';
      if (no) { if (no !== 'cancelled') setProblem(no); } else await answer(ask, yes);
    } catch (e) { setProblem(e instanceof Error ? e.message : 'That did not reach your computer.'); }
    setBusy('');
  };
  return (
    <View accessibilityLiveRegion="assertive" style={{ backgroundColor: t.surface, borderRadius: 16, borderWidth: 1, borderColor: t.edge, padding: 16, gap: 10 }}>
      <View style={{ flexDirection: 'row', gap: 10 }}>
        <Icon name="computer" color={t.warn} />
        <View style={{ flex: 1, gap: 2 }}>
          <Words kind="head">{ask.question}</Words>
          <Words kind="small" tone="soft">{[chat && `In “${chat.title}”`, more ? `${more} more waiting` : ''].filter(Boolean).join(' · ') || 'On your computer'}</Words>
        </View>
      </View>
      {ask.detail ? <ScrollView nestedScrollEnabled style={{ maxHeight: 180, backgroundColor: t.bg, borderRadius: 8, borderWidth: StyleSheet.hairlineWidth, borderColor: t.line }} contentContainerStyle={{ padding: 10 }}><Words selectable kind="small" style={{ fontFamily: mono, fontSize: 13.5 }}>{ask.detail}</Words></ScrollView> : null}
      {ask.why ? <Words kind="small" tone="soft">{ask.why}</Words> : null}
      {ask.can ? null : <Words kind="small" tone="warn">Only your computer can say yes to this one.</Words>}
      {problem ? <Words kind="small" tone="bad">{problem}</Words> : null}
      <View style={{ flexDirection: 'row', gap: 10 }}>
        <Button kind="plain" title={ask.no || 'No'} busy={busy === 'no'} disabled={busy === 'yes'} onPress={() => say(false)} style={{ flex: 1 }} />
        {ask.can ? <Button title={ask.yes || 'Yes'} busy={busy === 'yes'} disabled={busy === 'no'} onPress={() => say(true)} style={{ flex: 1 }} /> : null}
      </View>
    </View>
  );
}
