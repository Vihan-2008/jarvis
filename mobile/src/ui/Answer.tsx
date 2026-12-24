import * as Clipboard from 'expo-clipboard';
import * as Linking from 'expo-linking';
import { createContext, memo, useContext, useState } from 'react';
import { Alert, ScrollView, StyleSheet, Text, View } from 'react-native';
import { blocks, safeLink, type Block, type Span } from '../core/blocks.ts';
import { IconButton, tap, Words } from './bits.tsx';
import { mono, useTheme } from './theme.ts';

/** An address written by an AI is shown in full before it is opened. */
export function openLink(url: string) {
  if (!safeLink(url)) return;
  Alert.alert('Open this link?', url.length > 300 ? url.slice(0, 300) + '…' : url, [{ text: 'Cancel', style: 'cancel' }, { text: 'Open', onPress: () => { Linking.openURL(url).catch(() => Alert.alert('That link could not be opened.')); } }]);
}

/** Set around a note: opens the note a [[link]] in it means. */
export const Notes = createContext<((name: string) => void) | null>(null);

function Run({ spans }: { spans: Span[] }) {
  const t = useTheme(), toNote = useContext(Notes);
  return spans.map((s, i) => s.note?.name && toNote ? (
    <Text key={i} accessibilityRole="link" onPress={() => toNote(s.note!.name)} style={[s.bold && { fontWeight: '600' }, { color: t.accent }]}>{s.note.label}</Text>
  ) : (
    <Text key={i} accessibilityRole={s.link ? 'link' : undefined} onPress={s.link ? () => openLink(s.link!) : undefined}
      style={[s.bold && { fontWeight: '600' }, s.italic && { fontStyle: 'italic' }, s.strike && { textDecorationLine: 'line-through' }, s.link && { color: t.accent, textDecorationLine: 'underline' }, s.code && { fontFamily: mono, fontSize: 14.5, backgroundColor: t.raised }]}>{s.text}</Text>
  ));
}

function Code({ text, lang }: { text: string; lang: string }) {
  const t = useTheme(), [copied, setCopied] = useState(false);
  const copy = async () => { await Clipboard.setStringAsync(text); tap(); setCopied(true); setTimeout(() => setCopied(false), 1500); };
  return (
    <View style={{ backgroundColor: t.surface, borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: t.line, overflow: 'hidden' }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingLeft: 12 }}>
        <Words kind="small" tone="faint">{lang || 'Code'}</Words>
        <IconButton name={copied ? 'check' : 'copy'} label={copied ? 'Copied' : 'Copy code'} size={18} color={t.soft} onPress={copy} />
      </View>
      <ScrollView horizontal contentContainerStyle={{ paddingHorizontal: 12, paddingBottom: 12 }}><Text selectable style={{ fontFamily: mono, fontSize: 13.5, lineHeight: 20, color: t.ink }}>{text}</Text></ScrollView>
    </View>
  );
}

/** As wide as the message when its columns fit in there, and to be swiped sideways when they do not. */
function Table({ rows }: { rows: Extract<Block, { kind: 'table' }>['rows'] }) {
  const t = useTheme();
  const [room, setRoom] = useState(0);
  const many = rows[0]?.length || 1;
  const wide = room ? Math.max(room < many * 96 ? 120 : 96, (room - 2) / many) : 96;
  return (
    <ScrollView horizontal onLayout={(e) => setRoom(Math.floor(e.nativeEvent.layout.width))}><View style={{ borderWidth: StyleSheet.hairlineWidth, borderColor: t.line, borderRadius: 8, overflow: 'hidden' }}>
      {rows.map((row, r) => <View key={r} style={{ flexDirection: 'row', backgroundColor: r ? undefined : t.surface, borderTopWidth: r ? StyleSheet.hairlineWidth : 0, borderColor: t.line }}>
        {row.map((c, i) => <Words key={i} kind="small" style={{ width: wide, padding: 8, fontWeight: r ? '400' : '600' }}><Run spans={c} /></Words>)}
      </View>)}
    </View></ScrollView>
  );
}

function One({ b }: { b: Block }) {
  const t = useTheme();
  switch (b.kind) {
    case 'text': return <Words selectable><Run spans={b.spans} /></Words>;
    case 'head': return <Words selectable accessibilityRole="header" style={{ fontSize: b.level === 1 ? 21 : b.level === 2 ? 19 : 17, lineHeight: 27, fontWeight: '600', marginTop: 6 }}><Run spans={b.spans} /></Words>;
    case 'item': return <View style={{ flexDirection: 'row', gap: 8, paddingLeft: b.depth * 18 }}><Words tone="soft" style={{ minWidth: 16 }}>{b.mark}</Words><Words selectable style={{ flex: 1 }}><Run spans={b.spans} /></Words></View>;
    case 'quote': return <View style={{ backgroundColor: t.surface, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 }}><Words selectable tone="soft"><Run spans={b.spans} /></Words></View>;
    case 'code': return <Code text={b.text} lang={b.lang} />;
    case 'rule': return <View style={{ height: StyleSheet.hairlineWidth, backgroundColor: t.edge, marginVertical: 6 }} />;
    case 'table': return <Table rows={b.rows} />;
  }
}

export const Answer = memo(function Answer({ text }: { text: string }) {
  return <View style={{ gap: 10 }}>{blocks(text).map((b, i) => <One key={i} b={b} />)}</View>;
});
