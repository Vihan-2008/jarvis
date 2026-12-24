// Android's own question boxes ("Delete this chat?") in JARVIS's colours: round corners, and buttons that are not in capitals.
// The colours are the ones of src/ui/theme.ts; a dark phone takes them from values-night.
const fs = require('fs'), path = require('path');
const { withAndroidStyles, withDangerousMod, AndroidConfig } = require('expo/config-plugins');

const colours = c => `<?xml version="1.0" encoding="utf-8"?>\n<resources>\n${Object.entries(c).map(([k, v]) => `  <color name="jarvis_dialog_${k}">${v}</color>`).join('\n')}\n</resources>\n`;
const files = {
  'values/jarvis_dialog.xml': colours({ back: '#ffffff', ink: '#161617', accent: '#1f5fcf' }),
  'values-night/jarvis_dialog.xml': colours({ back: '#262628', ink: '#f3f3f2', accent: '#7fb2ff' }),
  'drawable/jarvis_dialog.xml': `<?xml version="1.0" encoding="utf-8"?>
<inset xmlns:android="http://schemas.android.com/apk/res/android" android:insetLeft="24dp" android:insetRight="24dp" android:insetTop="16dp" android:insetBottom="16dp">
  <shape><solid android:color="@color/jarvis_dialog_back" /><corners android:radius="16dp" /></shape>
</inset>\n`,
};
const button = 'JarvisDialogButton';
const styles = {
  JarvisDialog: ['ThemeOverlay.AppCompat.Dialog.Alert', {
    'android:windowBackground': '@drawable/jarvis_dialog', 'colorAccent': '@color/jarvis_dialog_accent', 'android:textColorPrimary': '@color/jarvis_dialog_ink',
    'android:textColorAlertDialogListItem': '@color/jarvis_dialog_ink',
    'buttonBarPositiveButtonStyle': `@style/${button}`, 'buttonBarNegativeButtonStyle': `@style/${button}`, 'buttonBarNeutralButtonStyle': `@style/${button}`,
  }],
  [button]: ['Widget.AppCompat.Button.ButtonBar.AlertDialog', {
    'android:textAllCaps': 'false', 'textAllCaps': 'false', 'android:letterSpacing': '0', 'android:textSize': '16sp', 'android:textColor': '@color/jarvis_dialog_accent',
  }],
};

module.exports = config => withDangerousMod(withAndroidStyles(config, c => {
  const all = c.modResults.resources.style ??= [];
  for (const [name, [parent, items]] of Object.entries(styles)) {
    const old = all.findIndex(s => s.$.name === name);
    if (old >= 0) all.splice(old, 1);
    all.push({ $: { name, parent }, item: Object.entries(items).map(([k, v]) => ({ $: { name: k }, _: v })) });
  }
  c.modResults = AndroidConfig.Styles.assignStylesValue(c.modResults, { add: true, parent: AndroidConfig.Styles.getAppThemeGroup(), name: 'alertDialogTheme', value: '@style/JarvisDialog' });
  return c;
}), ['android', c => {
  for (const [name, text] of Object.entries(files)) {
    const at = path.join(c.modRequest.platformProjectRoot, 'app/src/main/res', name);
    fs.mkdirSync(path.dirname(at), { recursive: true });
    fs.writeFileSync(at, text);
  }
  return c;
}]);
