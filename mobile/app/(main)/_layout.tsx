import { Drawer } from 'expo-router/drawer';
import { useWindowDimensions } from 'react-native';
import { Side } from '../../src/ui/Side.tsx';
import { useStore } from '../../src/store.ts';
import { beside } from '../../src/talk.ts';
import { useTheme, useWide } from '../../src/ui/theme.ts';

export default function Main() {
  const t = useTheme(), { width } = useWindowDimensions(), wide = useWide(), shown = useStore(beside, b => b.shown), fixed = wide && shown;
  return (
    <Drawer drawerContent={p => <Side close={() => { if (!fixed) p.navigation.closeDrawer(); }} />}
      screenOptions={{ headerShown: false, drawerType: fixed ? 'permanent' : 'slide', swipeEdgeWidth: 60, overlayColor: t.veil, drawerStyle: { width: Math.min(wide ? 320 : 340, width * 0.86), backgroundColor: t.side, borderRightWidth: 0 }, sceneStyle: { backgroundColor: t.bg } }}>
      <Drawer.Screen name="index" />
    </Drawer>
  );
}
