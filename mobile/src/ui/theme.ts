import { Platform, useColorScheme, useWindowDimensions } from 'react-native';
import { settings } from '../data.ts';
import { useStore } from '../store.ts';

/** JARVIS's own colours, the same as in its window on the computer. One blue, for links and what is chosen; the main button has the
 * colour of the words. row and field are a lit row and the search field, which must also
 * stand out on the side. okInk, warnInk and badInk are the same three for words, dark enough to read on a pale page. */
const dark = {
  dark: true, row: '#262628', field: '#262628', bg: '#101011', side: '#161617', surface: '#1b1b1d', raised: '#262628', high: '#343437', space: '#060608', line: 'rgba(255,255,255,0.08)', edge: 'rgba(255,255,255,0.16)', veil: 'rgba(0,0,0,0.45)',
  ink: '#f3f3f2', soft: '#b4b4b3', faint: '#8d8d8c', accent: '#7fb2ff', ok: '#5ad6a4', warn: '#f1b765', bad: '#ff7d7d', okInk: '#5ad6a4', warnInk: '#f1b765', badInk: '#ff7d7d',
};
export type Theme = typeof dark;
const light: Theme = {
  dark: false, row: '#dfdfdd', field: '#ffffff', bg: '#f6f6f5', side: '#efefee', surface: '#ffffff', raised: '#ededec', high: '#dfdfdd', space: '#f3f3f1', line: 'rgba(0,0,0,0.10)', edge: 'rgba(0,0,0,0.20)', veil: 'rgba(0,0,0,0.32)',
  ink: '#161617', soft: '#535354', faint: '#6b6b6c', accent: '#1f5fcf', ok: '#1f9d6b', warn: '#b5771a', bad: '#cf4444', okInk: '#14774f', warnInk: '#8a5a10', badInk: '#b93636',
};
export function useTheme(): Theme {
  const system = useColorScheme(), chosen = useStore(settings, s => s.theme);
  return (chosen === 'system' ? system !== 'light' : chosen === 'dark') ? dark : light;
}
export const mono = Platform.select({ ios: 'Menlo', default: 'monospace' });
/** The widest a column of words gets, on a tablet or a phone on its side. */
export const COLUMN = 720;
/** Room for the list of chats beside the chat: a tablet either way up, not a phone on its side and not a narrow split screen. */
export const useWide = () => { const { width, height } = useWindowDimensions(); return width >= 740 && height >= 480; };

/** What is marked in a text box: Android paints this over the words as it is, iPhone thins it out by itself and uses it for the cursor too. */
export const marked = (t: Theme) => Platform.OS === 'ios' ? { selectionColor: t.accent } : { selectionColor: `${t.accent}55`, cursorColor: t.accent };
