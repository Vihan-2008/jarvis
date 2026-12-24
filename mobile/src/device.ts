import { Dimensions, Platform } from 'react-native';

const { width, height } = Dimensions.get('screen');
/** What the words on the screen call what they are on: this phone, this tablet, this iPad. */
export const DEVICE = Platform.OS === 'ios' ? Platform.isPad ? 'iPad' : 'phone' : Math.min(width, height) >= 600 ? 'tablet' : 'phone';
