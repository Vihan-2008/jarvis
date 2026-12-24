import type { WithSpringConfig, WithTimingConfig } from 'react-native-reanimated';
import { Easing } from 'react-native-reanimated';

/** Every movement of the app takes its spring from here, and nowhere else: the same two as in JARVIS's window on the computer, with the
 * time in milliseconds until it has settled. Springs, so that a movement caught halfway goes on from where it is, at the speed it has.
 * A phone set to less motion gets none of them (Reanimated sees to it). */
const spring = (frequency: number, ratio: number): WithSpringConfig => ({ mass: 1, stiffness: frequency * frequency, damping: 2 * ratio * frequency });
/** For whatever slides, opens, closes or can be turned round. */
const ease = (ms: number) => spring(9230 / ms, 1);
/** Only for what happens once: something sent, a button let go. */
const pop = (ms: number) => spring(8880 / ms, 0.7);

export const SPRING = {
  /** A button let go. */
  press: pop(200),
  /** Something small that follows: the hologram and the loudness of the talk. */
  small: ease(200),
  /** A sheet coming, going or thrown back. */
  slide: ease(420),
  /** A message that just came. */
  arrive: pop(520),
};
export const TIMED = {
  /** The answer to a finger going down: at once. */
  down: { duration: 90, easing: Easing.out(Easing.quad) },
  /** Light going out again. */
  fade: { duration: 200, easing: Easing.out(Easing.quad) },
} satisfies Record<string, WithTimingConfig>;

/** How far a pressed button of this size gives way: about 5 points across its longer side, whatever its size. */
export const given = (longer: number) => { 'worklet'; return Math.max(0.9, 1 - 5 / Math.max(1, longer)); };
