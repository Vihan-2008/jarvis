import { useLocalSearchParams, useRouter } from 'expo-router';
import { useMemo } from 'react';
import { FlatList, ScrollView, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { projects } from '../../src/data.ts';
import { Answer } from '../../src/ui/Answer.tsx';
import { Group, Page, Row, Words } from '../../src/ui/bits.tsx';
import { Missing, useFar } from '../../src/ui/far.tsx';
import { COLUMN, mono, useTheme } from '../../src/ui/theme.ts';

type Got = { path: string; entries?: { name: string; path: string; directory: boolean }[]; text?: string; cut?: boolean };

/** A folder of a project on the computer, or one file of it, to read. */
export default function Files() {
  const { project = '', path = '' } = useLocalSearchParams<{ project: string; path: string }>(), router = useRouter(), t = useTheme(), at = useSafeAreaInsets();
  const { data, problem, on } = useFar<Got>('files', { project, path });
  const name = path ? path.split('/').pop()! : projects.name(project), words = /\.(md|markdown)$/i.test(path);
  const lines = useMemo(() => (data?.text !== undefined && !words ? data.text.split('\n') : []), [data, words]);
  const cut = data?.cut ? <Words kind="small" tone="soft" style={{ padding: 16 }}>Only the beginning is shown: the file is long.</Words> : null;
  if (!data) return <Page title={name}><Missing on={on} problem={problem} /></Page>;
  if (data.text !== undefined && !words) return (
    <Page title={name} plain>
      <ScrollView horizontal contentContainerStyle={{ minWidth: '100%' }}>
        <FlatList data={lines} keyExtractor={(_, i) => String(i)} initialNumToRender={60} windowSize={9} contentContainerStyle={{ paddingVertical: 8, paddingBottom: at.bottom + 24 }} ListFooterComponent={cut}
          renderItem={({ item, index }) => (
            <View style={{ flexDirection: 'row', paddingRight: 16 }}>
              <Text importantForAccessibility="no" style={{ width: 48, paddingRight: 10, textAlign: 'right', fontFamily: mono, fontSize: 12, lineHeight: 20, color: t.faint }}>{index + 1}</Text>
              <Text selectable style={{ fontFamily: mono, fontSize: 13.5, lineHeight: 20, color: t.ink }}>{item.slice(0, 2000) || ' '}</Text>
            </View>
          )} />
      </ScrollView>
    </Page>
  );
  return (
    <Page title={name}>
      {data.text !== undefined ? <View style={{ maxWidth: COLUMN }}><Answer text={data.text} />{cut}</View>
        : data.entries?.length ? <Group>{data.entries.map((e, i) => <Row key={e.path} icon={e.directory ? 'folder' : 'file'} title={e.name} onPress={() => router.push(`/far/files?project=${encodeURIComponent(project)}&path=${encodeURIComponent(e.path)}`)} last={i === data.entries!.length - 1} />)}</Group>
          : <Words tone="soft" style={{ textAlign: 'center' }}>This folder is empty.</Words>}
    </Page>
  );
}
