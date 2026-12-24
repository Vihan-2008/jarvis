import * as Linking from 'expo-linking';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Alert, TextInput, View } from 'react-native';
import { checkKey, chooseModel, models } from '../../src/brain.ts';
import { chatModels, pickModel, service, SERVICES } from '../../src/core/ai.ts';
import { dropKey, keys, setKey, setSetting, settings } from '../../src/data.ts';
import { useStore } from '../../src/store.ts';
import { Button, Group, Notice, Page, Row, Words } from '../../src/ui/bits.tsx';
import { marked, mono, useTheme } from '../../src/ui/theme.ts';
import { DEVICE } from '../../src/device.ts';

export default function Ai() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  return id && service(id) ? <One key={id} id={id} /> : <All />;
}

function All() {
  const router = useRouter(), have = useStore(keys, k => k.list), chosen = useStore(settings, s => s.ai);
  const mine = have.map(k => service(k.id)!), rest = SERVICES.filter(s => !have.some(k => k.id === s.id));
  const first = have.some(k => k.id === chosen) ? chosen : have[0]?.id;
  const go = (id: string) => router.push(`/settings/ai?id=${id}`);
  return (
    <Page title={`AI on this ${DEVICE}`}>
      <Words tone="soft">With a key here, JARVIS answers on this {DEVICE} with your computer off. Your questions go straight from the {DEVICE} to the service you pick.</Words>
      {mine.length > 1 ? <Group title="Ask first" note="If it has reached its limit, the next one answers.">{mine.map((s, i) => <Row key={s.id} title={s.name} chosen={s.id === first} onPress={() => setSetting({ ai: s.id })} last={i === mine.length - 1} />)}</Group> : null}
      {mine.length ? <Group title="Ready">{mine.map((s, i) => <Row key={s.id} title={s.name} detail={have.find(k => k.id === s.id)?.own ? 'Your key' : 'Key from your computer'} onPress={() => go(s.id)} last={i === mine.length - 1} />)}</Group> : null}
      <Group title="Add" note="Claude and ChatGPT plans cannot be used by other apps on a phone. Chats on your computer still use them.">{rest.map((s, i) => <Row key={s.id} title={s.name} detail={s.about} onPress={() => go(s.id)} last={i === rest.length - 1} />)}</Group>
    </Page>
  );
}

function One({ id }: { id: string }) {
  const t = useTheme(), router = useRouter(), of = service(id)!;
  const has = useStore(keys, k => k.list.find(x => x.id === id)), chosen = useStore(settings, s => s.models[id]);
  const [key, setText] = useState(''), [busy, setBusy] = useState(false), [problem, setProblem] = useState(''), [list, setList] = useState<string[] | null>(null);
  useEffect(() => { if (has) models(id).then(l => setList(chatModels(l)), e => { setList([]); setProblem(e.message); }); }, [id, has]);
  const save = async () => {
    setBusy(true); setProblem('');
    try { await checkKey(id, key.trim()); setKey(id, key.trim(), true); if (keys.now.list.length === 1) setSetting({ ai: id }); router.canGoBack() ? router.back() : router.replace('/'); }
    catch (e) { setProblem(e instanceof Error ? e.message : 'That key could not be checked.'); }
    setBusy(false);
  };
  const remove = () => Alert.alert(`Remove the ${of.name} key?`, has?.own ? 'You will need the key again to add it back.' : 'Your computer gives it back the next time they connect, unless you turn it off there under /phone.', [{ text: 'Cancel', style: 'cancel' }, { text: 'Remove', style: 'destructive', onPress: async () => { await dropKey(id); router.back(); } }]);
  const using = list ? pickModel(of, list, chosen || has?.model) : '';
  if (has) return (
    <Page title={of.name}>
      {problem ? <Notice>{problem}</Notice> : null}
      <Group title="Model">
        {!list ? <View style={{ padding: 20 }}><ActivityIndicator color={t.soft} /></View> : null}
        {list ? <Row title="Best available" detail={chosen ? undefined : using} chosen={!chosen} onPress={() => chooseModel(id, '')} last={!list.length} /> : null}
        {(list ?? []).map((m, i) => <Row key={m} title={m} chosen={chosen === m} onPress={() => chooseModel(id, m)} last={i === list!.length - 1} />)}
      </Group>
      <Button kind="bad" title="Remove key" onPress={remove} />
    </Page>
  );
  return (
    <Page title={of.name} foot={<Button title="Save" busy={busy} disabled={!key.trim()} onPress={save} />}>
      <Words tone="soft">{of.about}</Words>
      <Button kind="plain" icon="open" title={`Get a key from ${of.name}`} onPress={() => { Linking.openURL(of.get).catch(() => {}); }} />
      <View style={{ gap: 8 }}>
        <Words kind="small" style={{ fontWeight: '600' }}>Paste the key</Words>
        <TextInput {...marked(t)} value={key} onChangeText={setText} secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete="off" spellCheck={false} accessibilityLabel={`${of.name} key`} returnKeyType="done" onSubmitEditing={() => { if (key.trim()) save(); }}
          style={{ minHeight: 52, borderRadius: 12, borderWidth: 1, borderColor: problem ? t.bad : t.edge, backgroundColor: t.surface, color: t.ink, paddingHorizontal: 14, fontSize: 16, fontFamily: mono }} />
        {problem ? <Words kind="small" tone="bad" accessibilityLiveRegion="polite">{problem}</Words> : <Words kind="small" tone="faint">It is kept in this {DEVICE}’s secure storage and sent only to {of.name}.</Words>}
      </View>
    </Page>
  );
}
