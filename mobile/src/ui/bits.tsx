import * as Haptics from 'expo-haptics';
import { useRouter } from 'expo-router';
import { SymbolView, type SymbolViewProps } from 'expo-symbols';
import type { ReactNode } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Switch, Text, useWindowDimensions, View, type StyleProp, type TextProps, type ViewStyle } from 'react-native';
import { KeyboardAwareScrollView } from 'react-native-keyboard-controller';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { COLUMN, useTheme, type Theme } from './theme.ts';

const ICONS = {
  menu: { ios: 'line.3.horizontal', android: 'menu' }, compose: { ios: 'square.and.pencil', android: 'edit_square' }, add: { ios: 'plus', android: 'add' },
  mic: { ios: 'mic', android: 'mic' }, micOff: { ios: 'mic.slash.fill', android: 'mic_off' }, send: { ios: 'arrow.up', android: 'arrow_upward' }, stop: { ios: 'stop.fill', android: 'stop' },
  voice: { ios: 'waveform', android: 'graphic_eq' }, close: { ios: 'xmark', android: 'close' }, search: { ios: 'magnifyingglass', android: 'search' }, settings: { ios: 'gearshape', android: 'settings' },
  computer: { ios: 'laptopcomputer', android: 'computer' }, phone: { ios: 'iphone', android: 'smartphone' }, next: { ios: 'chevron.right', android: 'chevron_right' }, back: { ios: 'chevron.left', android: 'arrow_back' },
  check: { ios: 'checkmark', android: 'check' }, camera: { ios: 'camera', android: 'photo_camera' }, photo: { ios: 'photo', android: 'image' }, file: { ios: 'doc', android: 'description' },
  copy: { ios: 'doc.on.doc', android: 'content_copy' }, trash: { ios: 'trash', android: 'delete' }, key: { ios: 'key', android: 'key' }, lock: { ios: 'lock', android: 'lock' }, speaker: { ios: 'speaker.wave.2', android: 'volume_up' },
  scan: { ios: 'qrcode.viewfinder', android: 'qr_code_scanner' }, again: { ios: 'arrow.clockwise', android: 'refresh' }, look: { ios: 'circle.lefthalf.filled', android: 'palette' }, info: { ios: 'info.circle', android: 'info' },
  shield: { ios: 'checkmark.shield', android: 'shield' }, open: { ios: 'arrow.up.right', android: 'open_in_new' }, clock: { ios: 'clock', android: 'schedule' }, warn: { ios: 'exclamationmark.triangle', android: 'warning' }, more: { ios: 'ellipsis', android: 'more_vert' },
} as const satisfies Record<string, SymbolViewProps['name']>;
export type IconName = keyof typeof ICONS;

export function Icon({ name, size = 22, color }: { name: IconName; size?: number; color?: string }) {
  const t = useTheme(), { fontScale } = useWindowDimensions();
  // (Android draws icons as letters, which would grow with the phone's text size and be cut off by their own box)
  return <SymbolView name={ICONS[name]} size={Platform.OS === 'android' ? size / fontScale : size} tintColor={color ?? t.ink} style={{ width: size, height: size, alignItems: 'center', justifyContent: 'center' }} accessible={false} />;
}

type Kind = 'title' | 'head' | 'body' | 'label' | 'small';
const KINDS = { title: { fontSize: 28, lineHeight: 34, fontWeight: '700' }, head: { fontSize: 17, lineHeight: 23, fontWeight: '600' }, body: { fontSize: 16, lineHeight: 24 }, label: { fontSize: 16, lineHeight: 21 }, small: { fontSize: 14, lineHeight: 20 } } as const;
export function Words({ kind = 'body', tone = 'ink', style, ...rest }: TextProps & { kind?: Kind; tone?: 'ink' | 'soft' | 'faint' | 'accent' | 'bad' | 'ok' | 'warn' | 'onAccent' }) {
  const t = useTheme();
  return <Text {...rest} style={[KINDS[kind], { color: t[tone] }, style]} />;
}

const press = (t: Theme, base?: StyleProp<ViewStyle>) => ({ pressed }: { pressed: boolean }) => [base, pressed && { opacity: 0.6 }];

export function IconButton({ name, label, onPress, color, fill, size = 22, disabled }: { name: IconName; label: string; onPress: () => void; color?: string; fill?: string; size?: number; disabled?: boolean }) {
  const t = useTheme();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled: !!disabled }} disabled={disabled} onPress={onPress} hitSlop={4} android_ripple={{ color: t.line, borderless: true, radius: 24 }}
      style={press(t, { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', opacity: disabled ? 0.4 : 1 })}>
      <View style={fill ? { width: 36, height: 36, borderRadius: 18, backgroundColor: fill, alignItems: 'center', justifyContent: 'center' } : undefined}><Icon name={name} size={size} color={color} /></View>
    </Pressable>
  );
}

export function Button({ title, onPress, kind = 'main', icon, busy, disabled, style }: { title: string; onPress: () => void; kind?: 'main' | 'plain' | 'bad'; icon?: IconName; busy?: boolean; disabled?: boolean; style?: StyleProp<ViewStyle> }) {
  const t = useTheme();
  const ink = kind === 'main' ? t.bg : kind === 'bad' ? t.bad : t.ink;
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!(disabled || busy), busy: !!busy }} disabled={disabled || busy} onPress={onPress}
      style={press(t, [{ minHeight: 50, borderRadius: 14, paddingHorizontal: 18, paddingVertical: 12, flexDirection: 'row', gap: 8, alignItems: 'center', justifyContent: 'center', backgroundColor: kind === 'main' ? t.ink : t.raised, opacity: disabled ? 0.45 : 1 }, style])}>
      {busy ? <ActivityIndicator color={ink} /> : icon ? <Icon name={icon} size={20} color={ink} /> : null}
      <Text style={{ color: ink, fontSize: 16, lineHeight: 21, fontWeight: '600', flexShrink: 1, textAlign: 'center' }}>{title}</Text>
    </Pressable>
  );
}

/** A screen reached from another one: a bar with Back, then its content in one column. */
export function Page({ title, children, close, foot }: { title: string; children: ReactNode; close?: boolean; foot?: ReactNode }) {
  const t = useTheme(), at = useSafeAreaInsets(), router = useRouter();
  return (
    <View style={{ flex: 1, backgroundColor: t.bg, paddingTop: at.top, paddingLeft: at.left, paddingRight: at.right }}>
      <View style={{ minHeight: 52, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 6 }}>
        <IconButton name={close ? 'close' : 'back'} label={close ? 'Close' : 'Back'} onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} />
        <Text accessibilityRole="header" numberOfLines={1} style={[KINDS.head, { flex: 1, textAlign: 'center', color: t.ink, marginRight: 44 }]}>{title}</Text>
      </View>
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: 16, paddingBottom: at.bottom + 32, gap: 24, width: '100%', maxWidth: COLUMN, alignSelf: 'center' }}>{children}</KeyboardAwareScrollView>
      {foot ? <View style={{ padding: 16, paddingBottom: at.bottom + 12, gap: 10, width: '100%', maxWidth: COLUMN, alignSelf: 'center' }}>{foot}</View> : null}
    </View>
  );
}

export function Group({ title, note, children }: { title?: string; note?: string; children: ReactNode }) {
  const t = useTheme();
  return (
    <View style={{ gap: 8 }}>
      {title ? <Words kind="small" tone="soft" accessibilityRole="header" style={{ paddingHorizontal: 4, fontWeight: '600' }}>{title}</Words> : null}
      <View style={{ backgroundColor: t.surface, borderRadius: 16, overflow: 'hidden', borderWidth: StyleSheet.hairlineWidth, borderColor: t.line }}>{children}</View>
      {note ? <Words kind="small" tone="faint" style={{ paddingHorizontal: 4 }}>{note}</Words> : null}
    </View>
  );
}

export function Row({ icon, title, detail, value, onPress, on, onSwitch, chosen, bad, last }: { icon?: IconName; title: string; detail?: string; value?: string; onPress?: () => void; on?: boolean; onSwitch?: (on: boolean) => void; chosen?: boolean; bad?: boolean; last?: boolean }) {
  const t = useTheme();
  const inside = (
    <View style={{ minHeight: 52, flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 14, paddingVertical: 10 }}>
      {icon ? <Icon name={icon} color={bad ? t.bad : t.soft} /> : null}
      <View style={{ flex: 1, gap: 2 }}>
        <Words kind="label" tone={bad ? 'bad' : 'ink'}>{title}</Words>
        {detail ? <Words kind="small" tone="soft">{detail}</Words> : null}
      </View>
      {value ? <Words kind="small" tone="soft" numberOfLines={1} style={{ maxWidth: '45%' }}>{value}</Words> : null}
      {onSwitch ? <Switch accessibilityLabel={title} value={!!on} onValueChange={onSwitch} trackColor={{ true: t.accent, false: t.high }} thumbColor="#ffffff" /> : null}
      {chosen ? <Icon name="check" color={t.accent} size={20} /> : null}
      {onPress && chosen === undefined && !bad ? <Icon name="next" color={t.faint} size={16} /> : null}
    </View>
  );
  return (
    <>
      {onPress ? <Pressable accessibilityRole={chosen === undefined ? 'button' : 'radio'} accessibilityState={chosen === undefined ? undefined : { checked: chosen }} onPress={onPress} style={({ pressed }) => pressed && { backgroundColor: t.raised }}>{inside}</Pressable> : inside}
      {last ? null : <View style={{ height: StyleSheet.hairlineWidth, backgroundColor: t.line, marginLeft: icon ? 48 : 14 }} />}
    </>
  );
}

/** Something that needs saying where it happened: never colour alone. */
export function Notice({ tone = 'warn', children, action, onAction }: { tone?: 'warn' | 'bad' | 'ok'; children: string; action?: string; onAction?: () => void }) {
  const t = useTheme();
  return (
    <View accessibilityLiveRegion="polite" style={{ flexDirection: 'row', gap: 10, alignItems: 'flex-start', backgroundColor: t.raised, borderRadius: 14, padding: 12 }}>
      <Icon name={tone === 'ok' ? 'check' : 'warn'} size={20} color={t[tone]} />
      <View style={{ flex: 1, gap: 4 }}>
        <Words kind="small">{children}</Words>
        {action && onAction ? <Pressable accessibilityRole="button" onPress={onAction} hitSlop={12}><Words kind="small" tone="accent" style={{ fontWeight: '600' }}>{action}</Words></Pressable> : null}
      </View>
    </View>
  );
}

export const tap = () => { Haptics.selectionAsync().catch(() => {}); };
