import { useEffect } from 'react';
import { View } from 'react-native';
import Animated, { cancelAnimation, Easing, useAnimatedStyle, useReducedMotion, useSharedValue, withRepeat, withSpring, withTiming } from 'react-native-reanimated';
import Svg, { Circle, Defs, Ellipse, LinearGradient, RadialGradient, Stop } from 'react-native-svg';
import { SPRING } from './motion.ts';
import { useTheme } from './theme.ts';

const DEEP = '#2a6bff';      // the deeper blue of the logo's light

/** JARVIS itself: the same black hole with its bright disc as on the computer. level (0 to 1) is how loud the talk is. */
export function Orb({ size, level = 0, busy = false }: { size: number; level?: number; busy?: boolean }) {
  const t = useTheme(), still = useReducedMotion();
  const turn = useSharedValue(0), grow = useSharedValue(1);
  useEffect(() => {
    if (still) return;
    turn.value = 0;
    turn.value = withRepeat(withTiming(360, { duration: busy ? 5000 : 24000, easing: Easing.linear }), -1);
    return () => cancelAnimation(turn);
  }, [busy, still, turn]);
  useEffect(() => { grow.value = still ? 1 : withSpring(1 + Math.min(1, level) * 0.16, SPRING.small); }, [level, still, grow]);
  const ring = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.value}deg` }] }));
  const whole = useAnimatedStyle(() => ({ transform: [{ scale: grow.value }] }));
  const over = { position: 'absolute', width: size, height: size } as const;
  const disc = (part: 'back' | 'front') => (
    <View style={{ position: 'absolute', left: 0, right: 0, height: size / 2, overflow: 'hidden', ...(part === 'back' ? { top: 0 } : { top: size / 2 }) }}>
      <Svg width={size} height={size} viewBox="0 0 200 200" style={{ marginTop: part === 'back' ? 0 : -size / 2 }}>
        <Defs><LinearGradient id="d" x1="0" y1="0" x2="1" y2="0"><Stop offset="0" stopColor={t.accent} stopOpacity="0" /><Stop offset="0.25" stopColor={t.accent} /><Stop offset="0.55" stopColor="#ffffff" /><Stop offset="0.8" stopColor={DEEP} /><Stop offset="1" stopColor={DEEP} stopOpacity="0" /></LinearGradient></Defs>
        <Ellipse cx="100" cy="100" rx="88" ry="17" fill="none" stroke="url(#d)" strokeWidth="7" opacity="0.9" />
        <Ellipse cx="100" cy="100" rx="72" ry="11" fill="none" stroke="url(#d)" strokeWidth="3" opacity="0.55" />
      </Svg>
    </View>
  );
  return (
    <Animated.View accessible={false} importantForAccessibility="no-hide-descendants" style={[{ width: size, height: size }, whole]}>
      <Svg width={size} height={size} viewBox="0 0 200 200" style={over}>
        <Defs><RadialGradient id="g" cx="50%" cy="50%" r="50%"><Stop offset="0.42" stopColor={DEEP} stopOpacity="0.55" /><Stop offset="0.7" stopColor={DEEP} stopOpacity="0.14" /><Stop offset="1" stopColor={DEEP} stopOpacity="0" /></RadialGradient></Defs>
        <Circle cx="100" cy="100" r="100" fill="url(#g)" />
      </Svg>
      <View style={[over, { transform: [{ rotate: '-14deg' }] }]}>{disc('back')}</View>
      <Animated.View style={[over, ring]}>
        <Svg width={size} height={size} viewBox="0 0 200 200">
          <Defs><LinearGradient id="r" x1="0" y1="0" x2="1" y2="1"><Stop offset="0" stopColor="#ffffff" /><Stop offset="0.4" stopColor={t.accent} /><Stop offset="1" stopColor={DEEP} stopOpacity="0.35" /></LinearGradient></Defs>
          <Circle cx="100" cy="100" r="47" fill="#050508" stroke="url(#r)" strokeWidth="3.5" />
        </Svg>
      </Animated.View>
      <View style={[over, { transform: [{ rotate: '-14deg' }] }]}>{disc('front')}</View>
    </Animated.View>
  );
}
