import { Drawer } from 'expo-router/drawer';
import { useWindowDimensions } from 'react-native';
import { Side } from '../../src/ui/Side.tsx';
import { useTheme } from '../../src/ui/theme.ts';

export default function Main() {
  const t = useTheme(), { width } = useWindowDimensions(), wide = width >= 900;
  return (
    <Drawer drawerContent={p => <Side close={() => { if (!wide) p.navigation.closeDrawer(); }} />}
      screenOptions={{ headerShown: false, drawerType: wide ? 'permanent' : 'slide', swipeEdgeWidth: 60, overlayColor: 'rgba(0,0,0,0.45)', drawerStyle: { width: Math.min(340, width * 0.86), backgroundColor: t.side, borderRightWidth: 0 }, sceneStyle: { backgroundColor: t.bg } }}>
      <Drawer.Screen name="index" />
    </Drawer>
  );
}
