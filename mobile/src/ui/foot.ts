import { useReanimatedKeyboardAnimation } from 'react-native-keyboard-controller';
import { useAnimatedStyle } from 'react-native-reanimated';

/** The room under the lowest thing on a page: rest while the keyboard is away, where the phone's own buttons or line lie, and up above the
 * keyboard, which covers them. It moves together with the keyboard, for use inside a KeyboardAvoidingView. */
export function useFoot(rest: number, up: number) {
  const { height } = useReanimatedKeyboardAnimation();
  return useAnimatedStyle(() => ({ paddingBottom: Math.max(up, rest - Math.abs(height.get())) }));
}
