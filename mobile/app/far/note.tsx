import { useLocalSearchParams, useNavigation, useRouter } from 'expo-router';
import { usePreventRemove } from 'expo-router/react-navigation';
import { useState } from 'react';
import { Alert, TextInput, View } from 'react-native';
import { KeyboardAvoidingView } from 'react-native-keyboard-controller';
import Animated from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { look, Said } from '../../src/computer.ts';
import { Answer, Notes } from '../../src/ui/Answer.tsx';
import { Button, IconButton, Notice, Page, tap, Words } from '../../src/ui/bits.tsx';
import { Missing, useFar } from '../../src/ui/far.tsx';
import { useFoot } from '../../src/ui/foot.ts';
import { marked, COLUMN, useTheme } from '../../src/ui/theme.ts';
import { noteAt } from './notes.tsx';

type Note = { path: string; title: string; folder: string; at: number; body: string; text: string; version: string; why: string; private?: boolean };

/** One note of the computer: read, and written in. It is saved there, and never over something written there meanwhile. */
export default function One() {
  const { path = '', edit } = useLocalSearchParams<{ path: string; edit?: string }>(), router = useRouter(), navigation = useNavigation(), t = useTheme(), foot = useFoot(useSafeAreaInsets().bottom + 12, 12);
  const { data: note, problem, on, read } = useFar<Note>('note', { path });
  const [started, setStarted] = useState(!edit), [draft, setDraft] = useState<{ text: string; version: string } | null>(null);
  const [busy, setBusy] = useState(false), [wrong, setWrong] = useState(''), [changed, setChanged] = useState(false);
  if (!started && note) { setStarted(true); if (!note.why) setDraft({ text: note.text, version: note.version }); }      // (a new note opens ready to be written)
  if (draft && !note && problem) { setDraft(null); setChanged(false); }      // (it was made private or deleted at the computer: none of it stays on this phone)
  const unsaved = !!draft && !!note && (changed || draft.text !== note.text);
  const leave = (go: () => void) => Alert.alert('Leave without saving?', 'What you wrote here is lost.', [{ text: 'Keep writing', style: 'cancel' }, { text: 'Leave', style: 'destructive', onPress: go }]);
  const stop = () => { setDraft(null); setWrong(''); setChanged(false); };
  usePreventRemove(unsaved, ({ data }) => leave(() => navigation.dispatch(data.action)));
  const save = async (over = false) => {
    if (!draft || busy) return;
    setBusy(true); setWrong('');
    try {
      const version = over ? (await look<Note>('note', { path })).version : draft.version;
      const got = await look<Note>('note', { path, text: draft.text, version });
      tap(); stop();
      if (got.private) Alert.alert('Saved', 'This note is private now, so it stays on your computer and is not shown here any more.', [{ text: 'OK', onPress: () => router.back() }]);
      else await read();
    } catch (e) {
      if (e instanceof Said && e.code === 'changed') setChanged(true);
      else setWrong((e instanceof Error && e.message ? e.message : 'It could not be saved.') + ' What you wrote is still here.');
    }
    setBusy(false);
  };
  if (!note) return <Page title="Note"><Missing on={on} problem={problem} /></Page>;
  if (draft) return (
    <Page title={note.title} plain action={<Button title="Save" busy={busy} disabled={!on || !unsaved} onPress={() => save()} style={{ minHeight: 38, paddingHorizontal: 14, paddingVertical: 8, borderRadius: 12, marginRight: 8 }} />}>
      <KeyboardAvoidingView behavior="padding" style={{ flex: 1 }}>
        <Animated.View style={[{ flex: 1, width: '100%', maxWidth: COLUMN, alignSelf: 'center', padding: 16, gap: 12 }, foot]}>
          {!on ? <Notice>Your computer is off or away. Keep this open, and save once it is on.</Notice> : null}
          {wrong ? <Notice tone="bad">{wrong}</Notice> : null}
          {changed ? (
            <View style={{ gap: 10 }}>
              <Notice>This note was changed on your computer while you were writing.</Notice>
              <View style={{ flexDirection: 'row', gap: 10 }}>
                <Button kind="plain" title="Use that one" disabled={!on || busy} onPress={() => leave(async () => { if (await read()) stop(); })} style={{ flex: 1 }} />
                <Button title="Keep mine" busy={busy} disabled={!on} onPress={() => Alert.alert('Replace it with yours?', 'What was written on the computer meanwhile is replaced.', [{ text: 'Cancel', style: 'cancel' }, { text: 'Replace', style: 'destructive', onPress: () => { setChanged(false); save(true); } }])} style={{ flex: 1 }} />
              </View>
            </View>
          ) : null}
          <TextInput {...marked(t)} multiline autoFocus value={draft.text} onChangeText={text => setDraft(d => d && { ...d, text })} textAlignVertical="top" accessibilityLabel={`Text of ${note.title}`} style={{ flex: 1, fontSize: 16.5, lineHeight: 25, color: t.ink, padding: 0 }} />
          {unsaved ? null : <Button kind="plain" title="Stop writing" onPress={stop} />}
        </Animated.View>
      </KeyboardAvoidingView>
    </Page>
  );
  return (
    <Page title={note.title} action={note.why ? undefined : <IconButton name="edit" label="Write in this note" disabled={!on} onPress={() => { setWrong(''); setDraft({ text: note.text, version: note.version }); }} />}>
      {!on ? <Notice>Your computer is off or away. This is how the note was.</Notice> : problem ? <Notice tone="bad">{problem}</Notice> : null}
      <Notes.Provider value={async name => {
        try { router.push(noteAt((await look<Note>('note', { name, near: path })).path)); }
        catch (e) { Alert.alert('That note cannot be opened', e instanceof Error ? e.message : ''); }
      }}>
        {note.body.trim() ? <Answer text={note.body} /> : <Words tone="soft" style={{ textAlign: 'center' }}>This note is empty.</Words>}
      </Notes.Provider>
      {note.why ? <Words kind="small" tone="faint">{note.why}</Words> : null}
    </Page>
  );
}
