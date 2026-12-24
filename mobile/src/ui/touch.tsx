import { useEffect, useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, View, type PressableProps, type StyleProp, type ViewStyle } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withSpring, withTiming } from 'react-native-reanimated';
import { given, SPRING, TIMED } from './motion.ts';
import { useTheme } from './theme.ts';

type Props = Omit<PressableProps, 'style' | 'children'> & { children?: ReactNode; style?: StyleProp<ViewStyle> };

/** A button: it gives way the moment it is touched and springs back, without waiting for what it does. */
export function Touch({ children, style, onPressIn, onPressOut, ...rest }: Props) {
  const down = useSharedValue(0), longer = useSharedValue(100);
  const moves = useAnimatedStyle(() => ({ opacity: 1 - down.get() * 0.15, transform: [{ scale: 1 - down.get() * (1 - given(longer.get())) }] }));
  return (
    <Pressable {...rest} onPressIn={e => { down.set(withTiming(1, TIMED.down)); onPressIn?.(e); }} onPressOut={e => { down.set(withSpring(0, SPRING.press)); onPressOut?.(e); }} style={StyleSheet.flatten(style)?.flex ? { flex: StyleSheet.flatten(style)!.flex } : undefined}>
      <Animated.View onLayout={e => { longer.set(Math.max(e.nativeEvent.layout.width, e.nativeEvent.layout.height)); }} style={[style, moves]}>{children}</Animated.View>
    </Pressable>
  );
}

/** Something that just came: it rises softly into its place. With still, it is simply there, as everything is that was there before. */
export function Arrive({ still, children }: { still: boolean; children: ReactNode }) {
  const [moves] = useState(!still), at = useSharedValue(moves ? 0 : 1);
  useEffect(() => { if (moves) at.set(withSpring(1, SPRING.arrive)); }, [moves, at]);
  const up = useAnimatedStyle(() => ({ opacity: Math.min(1, at.get() * 1.4), transform: [{ translateY: (1 - at.get()) * 14 }] }));
  return <Animated.View style={up}>{children}</Animated.View>;
}

/** A row of a list: it lights up the moment it is touched, and the light goes out softly. */
export function TouchRow({ children, style, lit, onPressIn, onPressOut, ...rest }: Props & { lit?: boolean }) {
  const t = useTheme(), down = useSharedValue(0), glow = useAnimatedStyle(() => ({ opacity: down.get() }));
  return (
    <Pressable {...rest} onPressIn={e => { down.set(withTiming(1, TIMED.down)); onPressIn?.(e); }} onPressOut={e => { down.set(withTiming(0, TIMED.fade)); onPressOut?.(e); }}>
      <View style={[{ overflow: 'hidden' }, style, lit && { backgroundColor: t.row }]}>
        <Animated.View pointerEvents="none" style={[StyleSheet.absoluteFill, { backgroundColor: t.row }, glow]} />
        {children}
      </View>
    </Pressable>
  );
}
