import { useEffect, useRef, type ReactNode } from 'react';
import { Modal, Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import { Gesture, GestureDetector, GestureHandlerRootView } from 'react-native-gesture-handler';
import { KeyboardAvoidingView } from 'react-native-keyboard-controller';
import Animated, { useAnimatedReaction, useAnimatedStyle, useSharedValue, withSpring } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { scheduleOnRN } from 'react-native-worklets';
import { Words } from './bits.tsx';
import { useFoot } from './foot.ts';
import { SPRING } from './motion.ts';
import { useTheme, useWide } from './theme.ts';

/** Slides the sheet away, then does what is left to do. */
export type Leave = (then?: () => void) => void;

/** A few choices about one thing: from the bottom on a phone, in the middle on a tablet. It follows the finger, and is thrown away downwards. */
export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: (leave: Leave) => ReactNode }) {
  const t = useTheme(), at = useSafeAreaInsets(), wide = useWide(), { height } = useWindowDimensions(), foot = useFoot(wide ? 16 : at.bottom + 16, 16);
  const y = useSharedValue(height), tall = useSharedValue(height), going = useSharedValue(false), left = useRef(false);
  const end = useRef<(() => void) | undefined>(undefined);
  const over = () => { if (!left.current) return; onClose(); end.current?.(); };
  const stay = () => { left.current = false; end.current = undefined; };
  /** At the speed of the finger that threw it. It is over once it is out of sight, while it still moves, so nobody waits for the end of a spring. */
  const away = (velocity: number) => { going.set(true); y.set(withSpring(tall.get() * 1.1, { ...SPRING.slide, velocity })); };
  const thrown = (velocity: number) => { if (left.current) return; left.current = true; end.current = undefined; away(velocity); };
  const leave: Leave = then => {
    if (left.current) return;
    left.current = true; end.current = then;
    away(0);
  };
  useEffect(() => { y.set(withSpring(0, SPRING.slide)); }, [y]);
  useAnimatedReaction(() => going.get() && y.get() >= tall.get(), (gone, before) => { if (gone && !before) scheduleOnRN(over); });
  const drag = Gesture.Pan().activeOffsetY([-12, 12]).failOffsetX([-24, 24])
    .onStart(() => { if (going.get()) { going.set(false); scheduleOnRN(stay); } })      // (caught on its way out: it stays)
    .onChange(e => { const to = y.get() + e.changeY; y.set(to < 0 ? y.get() + e.changeY * 0.15 : to); })
    .onEnd(e => { if (y.get() + e.velocityY * 0.12 > tall.get() * 0.4) scheduleOnRN(thrown, e.velocityY); else y.set(withSpring(0, { ...SPRING.slide, velocity: e.velocityY })); });
  const moves = useAnimatedStyle(() => ({ transform: [{ translateY: y.get() }] }));
  const shade = useAnimatedStyle(() => ({ opacity: Math.max(0, 1 - Math.max(0, y.get()) / Math.max(1, tall.get())) }));
  return (
    <Modal transparent visible animationType="none" onRequestClose={() => leave()} statusBarTranslucent navigationBarTranslucent supportedOrientations={['portrait', 'landscape', 'portrait-upside-down', 'landscape-left', 'landscape-right']}>
      <GestureHandlerRootView style={{ flex: 1 }}>
        <Animated.View style={[StyleSheet.absoluteFill, { backgroundColor: t.veil }, shade]}><Pressable accessibilityRole="button" accessibilityLabel="Close" onPress={() => leave()} style={{ flex: 1 }} /></Animated.View>
        <KeyboardAvoidingView behavior="padding" pointerEvents="box-none" style={{ flex: 1, justifyContent: wide ? 'center' : 'flex-end', alignItems: 'center' }}>
          <GestureDetector gesture={drag}>
            <Animated.View accessibilityViewIsModal onLayout={e => { const h = e.nativeEvent.layout.height; tall.set(wide ? (height + h) / 2 : h); }}
              style={[{ width: '100%', maxWidth: wide ? 420 : 560, backgroundColor: t.bg, borderTopLeftRadius: 16, borderTopRightRadius: 16, borderBottomLeftRadius: wide ? 16 : 0, borderBottomRightRadius: wide ? 16 : 0, padding: 16, paddingTop: 10, gap: 14 }, foot, moves]}>
              <View style={{ alignSelf: 'center', width: 36, height: 5, borderRadius: 3, backgroundColor: t.edge }} />
              <Words kind="head" accessibilityRole="header" numberOfLines={2} style={{ paddingHorizontal: 4 }}>{title}</Words>
              {children(leave)}
              {wide ? null : <View pointerEvents="none" style={{ position: 'absolute', left: 0, right: 0, bottom: -200, height: 201, backgroundColor: t.bg }} />}
            </Animated.View>
          </GestureDetector>
        </KeyboardAvoidingView>
      </GestureHandlerRootView>
    </Modal>
  );
}
