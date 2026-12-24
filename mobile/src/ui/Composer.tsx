import { getDocumentAsync } from 'expo-document-picker';
import * as Picker from 'expo-image-picker';
import { Image } from 'expo-image';
import { useRouter } from 'expo-router';
import { ExpoSpeechRecognitionModule as Ears, useSpeechRecognitionEvent } from 'expo-speech-recognition';
import { useEffect, useRef, useState } from 'react';
import { ActionSheetIOS, Alert, Platform, ScrollView, TextInput, View } from 'react-native';
import { plainWords } from '../core/blocks.ts';
import { dropFile, keepFile, type About, type Attached } from '../data.ts';
import { language } from '../voice.ts';
import { Icon, IconButton, tap, Words } from './bits.tsx';
import { Touch } from './touch.tsx';
import { whose } from './Chat.tsx';
import { marked, useTheme } from './theme.ts';
import { DEVICE } from '../device.ts';

const MOST = 25_000_000;

export function Composer({ onSend, onStop, running, hint, about, onDropReply, apps }: { apps?: { on: boolean; set?: (on: boolean) => void }; about: About | null; onDropReply: () => void; onSend: (text: string, files: Attached[]) => void; onStop: () => void; running: boolean; hint: string }) {
  const t = useTheme(), router = useRouter(), box = useRef<TextInput>(null);
  const [text, setText] = useState(''), [files, setFiles] = useState<Attached[]>([]), [ears, setEars] = useState(false);
  const before = useRef('');
  useEffect(() => { if (about) box.current?.focus(); }, [about]);
  useSpeechRecognitionEvent('result', e => { if (ears) setText([before.current, e.results[0]?.transcript ?? ''].filter(Boolean).join(' ')); });
  useSpeechRecognitionEvent('end', () => setEars(false));
  useSpeechRecognitionEvent('error', e => { if (ears && e.error !== 'aborted' && e.error !== 'no-speech') Alert.alert('Dictation stopped', e.message || 'Speech recognition is not available right now.'); setEars(false); });

  const add = (got: { uri: string; name: string; mime: string }[]) => {
    try {
      const kept = got.map(keepFile), all = [...files, ...kept];
      if (all.length > 10 || all.reduce((n, f) => n + f.size, 0) > MOST) { kept.forEach(dropFile); return Alert.alert('Too much at once', 'A message can carry up to 10 files, 25 MB together.'); }
      setFiles(all);
    } catch { Alert.alert('That file could not be added.'); }
  };
  const pictures = (got: Picker.ImagePickerResult) => { if (!got.canceled) add(got.assets.map((a, i) => ({ uri: a.uri, name: a.fileName || `Picture ${i + 1}.jpg`, mime: a.mimeType || 'image/jpeg' }))); };
  const from = {
    photos: async () => pictures(await Picker.launchImageLibraryAsync({ mediaTypes: ['images'], allowsMultipleSelection: true, selectionLimit: 10, quality: 0.8 })),
    camera: async () => {
      if (!(await Picker.requestCameraPermissionsAsync()).granted) return Alert.alert('The camera is off for JARVIS', `Turn it on in your ${DEVICE}’s settings to take a picture.`);
      pictures(await Picker.launchCameraAsync({ mediaTypes: ['images'], quality: 0.8 }));
    },
    files: async () => { const got = await getDocumentAsync({ multiple: true, copyToCacheDirectory: true }); if (!got.canceled) add(got.assets.map(a => ({ uri: a.uri, name: a.name, mime: a.mimeType || 'application/octet-stream' }))); },
  };
  const attach = () => {
    const go = (how: () => Promise<unknown>) => { how().catch(() => Alert.alert('That could not be opened.')); };
    if (Platform.OS === 'ios') ActionSheetIOS.showActionSheetWithOptions({ options: ['Cancel', 'Photos', 'Camera', 'Files'], cancelButtonIndex: 0 }, i => { const how = [null, from.photos, from.camera, from.files][i]; if (how) go(how); });
    else Alert.alert('Add to your message', undefined, [{ text: 'Files', onPress: () => go(from.files) }, { text: 'Camera', onPress: () => go(from.camera) }, { text: 'Photos', onPress: () => go(from.photos) }], { cancelable: true });
  };
  const dictate = async () => {
    if (ears) return Ears.stop();
    if (!(await Ears.requestPermissionsAsync()).granted) return Alert.alert('The microphone is off for JARVIS', `Turn on the microphone and speech recognition in your ${DEVICE}’s settings to dictate.`);
    before.current = text.trim(); tap(); setEars(true);
    Ears.start({ lang: language(), interimResults: true, addsPunctuation: true, continuous: Platform.OS === 'ios' });
  };
  const ready = !!text.trim() || files.length > 0;
  const go = () => { if (!ready) return; if (ears) { Ears.abort(); setEars(false); } tap(); onSend(text, files); setText(''); setFiles([]); };

  return (
    <View style={{ backgroundColor: t.surface, borderRadius: 16, borderWidth: 1, borderColor: ears ? t.accent : t.line, paddingTop: 6 }}>
      {about ? (
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, paddingLeft: 16, paddingRight: 2 }}>
          <Icon name="reply" size={18} color={t.soft} />
          <View style={{ flex: 1 }} accessible accessibilityLiveRegion="polite">
            <Words kind="small" numberOfLines={1} style={{ fontWeight: '600' }}>{`Replying to ${whose(about)}`}</Words>
            <Words kind="small" tone="soft" numberOfLines={1}>{plainWords(about.text.slice(0, 600))}</Words>
          </View>
          <IconButton name="close" size={16} label="Cancel the reply" color={t.soft} onPress={onDropReply} />
        </View>
      ) : null}
      {files.length ? (
        <ScrollView horizontal keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: 8, paddingHorizontal: 12, paddingVertical: 6 }}>
          {files.map(f => (
            <View key={f.uri} style={{ flexDirection: 'row', alignItems: 'center', gap: 8, backgroundColor: t.raised, borderRadius: 12, paddingLeft: 8, maxWidth: 220 }}>
              {f.mime.startsWith('image/') ? <Image source={f.uri} style={{ width: 32, height: 32, borderRadius: 6 }} contentFit="cover" /> : <Icon name="file" size={20} color={t.soft} />}
              <Words kind="small" numberOfLines={1} style={{ flexShrink: 1 }}>{f.name}</Words>
              <IconButton name="close" size={16} label={`Remove ${f.name}`} color={t.soft} onPress={() => { setFiles(files.filter(x => x !== f)); dropFile(f); }} />
            </View>
          ))}
        </ScrollView>
      ) : null}
      <TextInput {...marked(t)} ref={box} value={text} onChangeText={setText} multiline placeholder={ears ? 'Listening…' : hint} placeholderTextColor={t.faint} accessibilityLabel="Message"
        style={{ color: t.ink, fontSize: 17, lineHeight: 23, minHeight: 40, maxHeight: 160, paddingHorizontal: 16, paddingTop: 9, paddingBottom: 6, textAlignVertical: 'top' }} />
      <View style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 6, paddingBottom: 4 }}>
        {apps?.on ? null : <IconButton name="add" label="Add a picture or file" color={t.soft} onPress={attach} />}
        {apps && !files.length ? (
          <Touch accessibilityRole="switch" accessibilityLabel="Do it in my apps" accessibilityState={{ checked: apps.on, disabled: !apps.set }} disabled={!apps.set} onPress={() => { tap(); apps.set?.(!apps.on); }} hitSlop={4}
            style={{ height: 36, flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 12, borderRadius: 18, marginLeft: apps.on ? 6 : 0, backgroundColor: apps.on ? t.high : 'transparent' }}>
            <Icon name="apps" size={18} color={apps.on ? t.ink : t.soft} /><Words kind="small" tone={apps.on ? 'ink' : 'soft'} style={{ fontWeight: apps.on ? '600' : '400' }}>My apps</Words>
          </Touch>
        ) : null}
        <View style={{ flex: 1 }} />
        <IconButton name={ears ? 'stop' : 'mic'} label={ears ? 'Stop dictating' : 'Dictate'} color={ears ? t.accent : t.soft} onPress={dictate} />
        {ready ? <IconButton name="send" label="Send" size={20} fill={t.ink} color={t.bg} onPress={go} />
          : running ? <IconButton name="stop" label="Stop the answer" size={18} fill={t.ink} color={t.bg} onPress={onStop} />
            : <IconButton name="voice" label="Talk with JARVIS" size={20} fill={t.ink} color={t.bg} onPress={() => router.push('/voice')} />}
      </View>
    </View>
  );
}
