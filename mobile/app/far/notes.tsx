import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, TextInput, View } from 'react-native';
import { look } from '../../src/computer.ts';
import { Button, Group, Icon, IconButton, Notice, Page, Row, Words } from '../../src/ui/bits.tsx';
import { Missing, useFar } from '../../src/ui/far.tsx';
import { Sheet, type Leave } from '../../src/ui/Sheet.tsx';
import { marked, useTheme } from '../../src/ui/theme.ts';

type Note = { path: string; title: string; folder: string; at: number; found: string };
const day = (at: number) => new Date(at * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
export const noteAt = (path: string, edit = false) => `/far/note?path=${encodeURIComponent(path)}${edit ? '&edit=1' : ''}`;

/** The notes kept on the computer, the ones changed last first, or what a search finds in them. */
export default function Notes() {
  const t = useTheme(), router = useRouter(), [text, setText] = useState(''), [query, setQuery] = useState('');
  const [name, setName] = useState<string | null>(null), [busy, setBusy] = useState(false), [wrong, setWrong] = useState('');
  useEffect(() => { const soon = setTimeout(() => setQuery(text.trim()), text.trim() ? 300 : 0); return () => clearTimeout(soon); }, [text]);
  const { data, problem, on } = useFar<{ notes: Note[] }>('notes', { query });
  const make = async (leave: Leave) => {
    if (!name?.trim() || busy) return;
    setBusy(true); setWrong('');
    try { const made = await look<{ path: string }>('note', { title: name.trim() }); leave(() => router.push(noteAt(made.path, true))); }
    catch (e) { setWrong(e instanceof Error && e.message ? e.message : 'That did not work. Try again.'); }
    setBusy(false);
  };
  return (
    <Page title="Notes" action={<IconButton name="edit" label="New note" disabled={!on || !data} onPress={() => { setWrong(''); setName(''); }} />}>
      {!data ? <Missing on={on} problem={problem} /> : (
        <>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: t.surface, borderRadius: 12, paddingHorizontal: 14 }}>
            <Icon name="search" size={18} color={t.soft} />
            <TextInput {...marked(t)} value={text} onChangeText={setText} editable={on} placeholder="Search your notes" placeholderTextColor={t.soft} accessibilityLabel="Search your notes" autoCapitalize="none" autoCorrect={false} returnKeyType="search" style={{ flex: 1, minHeight: 46, fontSize: 16, color: t.ink }} />
            {text ? <IconButton name="close" label="Clear the search" size={16} onPress={() => setText('')} /> : text.trim() !== query ? <ActivityIndicator color={t.soft} /> : null}
          </View>
          {!on ? <Notice>Your computer is off or away. Notes can be opened once it is on.</Notice> : problem ? <Notice tone="bad">{problem}</Notice> : null}
          {data.notes.length ? (
            <Group note="Private notes are not shown here. They stay on your computer.">
              {data.notes.map((n, i) => <Row key={n.path} icon="note" title={n.title} detail={n.found || [n.folder, day(n.at)].filter(Boolean).join(' · ')} onPress={() => router.push(noteAt(n.path))} last={i === data.notes.length - 1} />)}
            </Group>
          ) : <Words tone="soft" style={{ textAlign: 'center' }}>{query ? 'No note has these words.' : 'No notes yet. Make one with the pencil at the top.'}</Words>}
        </>
      )}
      {name !== null ? (
        <Sheet title="New note" onClose={() => setName(null)}>{leave => <>
          <TextInput {...marked(t)} autoFocus value={name} onChangeText={setName} maxLength={120} placeholder="Its name" placeholderTextColor={t.soft} accessibilityLabel="Name of the note" returnKeyType="done" onSubmitEditing={() => make(leave)} style={{ minHeight: 50, borderRadius: 12, paddingHorizontal: 14, fontSize: 17, color: t.ink, backgroundColor: t.surface }} />
          {wrong ? <Notice tone="bad">{wrong}</Notice> : null}
          <Button title="Make it" busy={busy} disabled={!name.trim()} onPress={() => make(leave)} />
        </>}</Sheet>
      ) : null}
    </Page>
  );
}
