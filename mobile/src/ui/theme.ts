import { Platform, useColorScheme } from 'react-native';
import { settings } from '../data.ts';
import { useStore } from '../store.ts';

/** JARVIS's own colours, the same as in its window on the computer. */
const dark = {
  dark: true, bg: '#0b0b0f', side: '#101016', surface: '#16161d', raised: '#1d1d27', high: '#262633', line: 'rgba(255,255,255,0.10)', edge: 'rgba(255,255,255,0.18)',
  ink: '#ededf2', soft: '#a8a8b8', faint: '#8a8a9e', accent: '#8f80ff', cyan: '#5ad1e6', onAccent: '#0b0b0f', wash: 'rgba(143,128,255,0.14)', ok: '#5ad6a4', warn: '#f1b765', bad: '#ff7d7d',
};
export type Theme = typeof dark;
const light: Theme = {
  dark: false, bg: '#f8f7f4', side: '#f0efea', surface: '#ffffff', raised: '#efeee8', high: '#e3e2da', line: 'rgba(20,20,40,0.11)', edge: 'rgba(20,20,40,0.22)',
  ink: '#1b1b22', soft: '#55556a', faint: '#6c6c7e', accent: '#5b4de0', cyan: '#0f95ad', onAccent: '#ffffff', wash: 'rgba(91,77,224,0.10)', ok: '#14774f', warn: '#8a5a10', bad: '#b93636',
};
export function useTheme(): Theme {
  const system = useColorScheme(), chosen = useStore(settings, s => s.theme);
  return (chosen === 'system' ? system !== 'light' : chosen === 'dark') ? dark : light;
}
export const mono = Platform.select({ ios: 'Menlo', default: 'monospace' });
/** The widest a column of words gets, on a tablet or a phone on its side. */
export const COLUMN = 720;
