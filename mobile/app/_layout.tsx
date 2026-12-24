import { Stack } from 'expo-router';
import * as Notifications from 'expo-notifications';
import * as SystemUI from 'expo-system-ui';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useRef, useState } from 'react';
import { Appearance, AppState, Platform, View } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { KeyboardProvider } from 'react-native-keyboard-controller';
import { connect } from '../src/computer.ts';
import { settings } from '../src/data.ts';
import { useStore } from '../src/store.ts';
import { isOwner } from '../src/ui/Ask.tsx';
import { Button, Words } from '../src/ui/bits.tsx';
import { Orb } from '../src/ui/Orb.tsx';
import { useTheme } from '../src/ui/theme.ts';

Notifications.setNotificationHandler({ handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false }) });

/** Over everything while the app is locked, and in the phone's list of open apps. */
function Locked({ onOpen }: { onOpen: () => void }) {
  const t = useTheme(), [problem, setProblem] = useState(''), asking = useRef(false);
  const ask = async () => {
    if (asking.current) return;
    asking.current = true;
    const no = await isOwner('Open JARVIS').catch(() => 'That did not work. Try again.');
    asking.current = false;
    if (!no) onOpen(); else setProblem(no === 'cancelled' ? '' : no);
  };
  useEffect(() => { ask(); /* once, when it appears */ }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <View accessibilityViewIsModal style={{ position: 'absolute', inset: 0, backgroundColor: t.bg, alignItems: 'center', justifyContent: 'center', gap: 28, padding: 32 }}>
      <Orb size={140} /><Words kind="head">JARVIS is locked</Words>
      {problem ? <Words kind="small" tone="bad" style={{ textAlign: 'center' }}>{problem}</Words> : null}
      <Button title="Unlock" icon="lock" onPress={ask} style={{ minWidth: 180 }} />
    </View>
  );
}

export default function Layout() {
  const t = useTheme(), lock = useStore(settings, s => s.lock), chosen = useStore(settings, s => s.theme);
  const [open, setOpen] = useState(!settings.now.lock), left = useRef(0);
  useEffect(() => { connect(); }, []);
  useEffect(() => { Appearance.setColorScheme(chosen === 'system' ? 'unspecified' : chosen); }, [chosen]);      // (the phone's own question boxes and keyboard, too)
  useEffect(() => { SystemUI.setBackgroundColorAsync(t.bg).catch(() => {}); }, [t.bg]);
  useEffect(() => {
    const on = AppState.addEventListener('change', s => {
      if (s === 'background') left.current = Date.now();
      if (s === 'active' && left.current && Date.now() - left.current > 30_000 && settings.now.lock) setOpen(false);
      if (s === 'active') left.current = 0;
    });
    return () => on.remove();
  }, []);
  const shut = lock && !open;
  return (
    <GestureHandlerRootView style={{ flex: 1, backgroundColor: t.bg }}>
      <KeyboardProvider>
        <StatusBar style={t.dark ? 'light' : 'dark'} />
        <View style={{ flex: 1 }} importantForAccessibility={shut ? 'no-hide-descendants' : 'auto'} accessibilityElementsHidden={shut}>
          <Stack screenOptions={{ headerShown: false, animation: Platform.OS === 'android' ? 'ios_from_right' : 'default', fullScreenGestureEnabled: true, contentStyle: { backgroundColor: t.bg } }}>
            <Stack.Screen name="(main)" />
            <Stack.Screen name="voice" options={{ presentation: 'fullScreenModal', animation: 'fade' }} />
            <Stack.Screen name="pair" options={{ presentation: 'modal', animation: 'slide_from_bottom' }} />
          </Stack>
        </View>
        {shut ? <Locked onOpen={() => setOpen(true)} /> : null}
      </KeyboardProvider>
    </GestureHandlerRootView>
  );
}
