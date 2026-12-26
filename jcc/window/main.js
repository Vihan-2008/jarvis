/* JARVIS as an app of its own, on Windows and on a Mac: the app window, the small listening window and the Chat bar.

   JARVIS itself is a service on this computer (jcc/gui.py). This program shows its page and does what the service asks
   of its windows (jcc/shell.py); it holds no chats, no keys and no settings. It is started by the JARVIS shortcut or
   JARVIS.app directly, or by jcc/desktop.py, and starts the service itself when that is not running. */
'use strict';
const { app, BrowserWindow, WebContentsView, Menu, Notification, dialog, ipcMain, nativeTheme, powerMonitor, screen, session, shell } = require('electron');
const fs = require('fs'), path = require('path'), { spawn, spawnSync } = require('child_process');
const place = require('./place'), where = require('./where'), { Service } = require('./service');

const ROOT = path.resolve(__dirname, '..', '..'), MAC = process.platform === 'darwin', WINDOWS = process.platform === 'win32';
const BAR = 52;                            // the page's own top bar (--top-h in nova.css), which the window's buttons lie over
const TITLE = 'JARVIS · Workspace', PAGES = { mini: '/?mini', bar: '/bar' };
const given = (argv, name) => (argv.find(a => a.startsWith('--jarvis-' + name + '=')) || '').split('=').slice(1).join('=');
const has = (argv, name) => argv.includes('--' + name);
const wait = ms => new Promise(done => setTimeout(done, ms));
const read = file => { try { return fs.readFileSync(file, 'utf8'); } catch { return ''; } };
const readJson = file => { try { return JSON.parse(read(file)) || {}; } catch { return {}; } };

/* ---- which JARVIS this is: its settings folder and its port ---- */
function python(args, more) {
  const program = read(path.join(ROOT, '.python')).split(/\r?\n/)[0].trim() || (WINDOWS ? 'pythonw' : 'python3');
  const env = { ...process.env, PYTHONPATH: ROOT };
  return more.wait ? spawnSync(program, args, { cwd: ROOT, env, encoding: 'utf8', timeout: 20000, windowsHide: true })
    : spawn(program, args, { cwd: ROOT, env, stdio: 'ignore', detached: !WINDOWS, windowsHide: true });
}
let state = given(process.argv, 'state'), port = Number(given(process.argv, 'port')) || 8765;
let refused = '';
const opened = !state;                    // opened by its owner (from its icon), not by jcc/desktop.py
if (opened) {
  const usual = where(ROOT);
  if (usual) ({ state, port } = usual);
  else try { ({ state = '', port = 0, refused = '' } = JSON.parse(String(python(['-m', 'jcc.desktop', '--where'], { wait: true }).stdout).trim())); } catch { state = ''; }
}
if (!state || !path.isAbsolute(state)) {
  dialog.showErrorBox('JARVIS could not start', refused || 'Its files were not found in ' + ROOT + '. Run the JARVIS installer again.');
  app.exit(1);
}
const service = new Service(state, port), home = service.url + '/';
const version = () => read(path.join(ROOT, 'VERSION')).trim(), mine = version();

app.setName('JARVIS');
const profile = path.join(state, 'desktop-profile');
/* The first time: what the window kept in the browser it used to open in (the open chat, a half-written message). */
try {
  const before = path.join(state, 'window-profile', 'Default', 'Local Storage', 'leveldb'), now = path.join(profile, 'Local Storage', 'leveldb');
  if (!fs.existsSync(now) && fs.existsSync(before)) fs.cpSync(before, now, { recursive: true, filter: from => path.basename(from) !== 'LOCK' });
} catch { try { fs.rmSync(path.join(profile, 'Local Storage'), { recursive: true, force: true }); } catch {} }
fs.mkdirSync(profile, { recursive: true });
app.setPath('userData', profile);
/* Speak and listen without a click first; draw a window that comes up without being activated; no browser errands. */
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');
app.commandLine.appendSwitch('disable-features', 'CalculateNativeWinOcclusion,Translate,MediaRouter,NetworkPrediction');
app.commandLine.appendSwitch('disable-background-networking');
/* Minimised, Windows would run this page after everything else, and on a busy computer the answer is then spoken seconds late. */
app.commandLine.appendSwitch('disable-renderer-backgrounding');
app.commandLine.appendSwitch('dns-prefetch-disable');

const windows = { main: null, mini: null, bar: null }, wanted = { mini: false, bar: false }, ready = { mini: false, bar: false };
const extras = new Set();                                               // a page opened on its own ("Open in a window")
let known = '', here = true, quitting = false, starting = 0, problem = '', gap = null, barHigh = place.BAR.line, panelHigh = place.PANEL.high, leaving = 0, work = '', moving = null, held = false, seen = 0;

if (!app.requestSingleInstanceLock()) app.exit(0);                       // the one that runs is told (second-instance)
else begin();

/* ---- the app window ---- */
const inUse = window => window.isFocused() && !window.isMinimized();     // (a window just minimised may still have the keyboard)
const alive = window => !!window && !window.isDestroyed();
const areas = () => { const first = screen.getPrimaryDisplay(); return [first, ...screen.getAllDisplays().filter(d => d.id !== first.id)].map(d => d.workArea); };
const prefs = () => readJson(path.join(state, 'window-prefs.json'));
const isLight = () => { const theme = prefs()['nv-theme'] || 'system'; return theme === 'light' || (theme === 'system' && !nativeTheme.shouldUseDarkColors); };
const ground = () => (isLight() ? '#f3f3f1' : '#060608');                  // --space in nova.css: nothing changes colour when the page comes
const icon = () => (WINDOWS && fs.existsSync(path.join(ROOT, 'jarvis.ico')) ? path.join(ROOT, 'jarvis.ico') : undefined);
const web = kind => ({ preload: path.join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true, nodeIntegration: false,
  webviewTag: false, spellcheck: MAC, additionalArguments: ['--jarvis-kind=' + kind] });

/* Always an ordinary window with its three buttons, where it was last; full screen is only ever asked for (F11, the menu, by
   voice), and is not kept for the next time. In it Windows shows no buttons, so the page draws the same three (nova.js). */
function showMain({ listen = false, quiet = false } = {}) {
  // Started in the background, a Mac keeps the whole program hidden: asked for its window, it comes out first.
  const behind = MAC && app.isHidden();
  if (behind) app.show();
  if (alive(windows.main)) {
    const window = windows.main;
    if (window.isMinimized()) window.restore();
    window.show(); window.focus();
    if (MAC) app.focus({ steal: true });
    return;
  }
  const spot = place.main(readJson(path.join(state, 'window.json')), areas());
  const window = windows.main = new BrowserWindow({ x: spot.x, y: spot.y, width: spot.width, height: spot.height, minWidth: 460, minHeight: 360, show: false,
    title: TITLE, icon: icon(), backgroundColor: ground(), autoHideMenuBar: false,
    titleBarStyle: 'hidden', titleBarOverlay: MAC ? { height: BAR } : { color: '#00000000', symbolColor: isLight() ? '#55556a' : '#a8a8b8', height: BAR },
    trafficLightPosition: { x: 18, y: 19 }, webPreferences: web('main') });
  if (MAC) { app.setActivationPolicy('regular'); app.dock?.show(); }
  if (WINDOWS) window.setMenuBarVisibility(false);
  if (spot.max) window.maximize();
  watch(window, 'main');
  const both = (...what) => { window.webContents.send(...what); window.cover?.webContents.send(...what); };
  const fullNow = on => { both('full', on); tellSoon(); };
  window.on('enter-full-screen', () => fullNow(true)); window.on('leave-full-screen', () => fullNow(false));
  for (const what of ['focus', 'blur']) window.on(what, () => { both('active', what === 'focus'); tellSoon(); button(); });
  for (const what of ['show', 'hide', 'minimize', 'restore', 'maximize', 'unmaximize', 'resize', 'move']) window.on(what, () => { tellSoon(); if (/mini|restore/.test(what)) button(); if (/hide|minimize/.test(what)) noCamera(); });
  window.on('closed', () => { windows.main = null; if (MAC && !quitting) { app.setActivationPolicy('accessory'); app.dock?.hide(); } tellSoon(); idle(); });
  cover(window, () => {
    if (MAC && !behind && app.isHidden()) { tucked = true; return; }     // (put away meanwhile with Cmd+H: it comes with the others)
    if (quiet) window.showInactive(); else { window.show(); window.focus(); window.cover?.webContents.focus(); if (MAC) app.focus({ steal: true }); }
  });
  // (A page that never says that it is ready is shown as it is.)
  window.webContents.on('did-finish-load', () => setTimeout(() => { if (alive(window)) lift(window); }, 5000));
  if (known) load(window, home + (listen ? '?listen' : '')); else { window.starting = true; window.later = listen ? '?listen' : ''; }
}
// Out of sight or locked, the camera goes off (nova-camera.js); it is put on again only when asked.
// (A function, not a const: begin() above names it before this line has run.)
function noCamera() { if (alive(windows.main)) windows.main.webContents.executeJavaScript('window.Nova&&Nova.camera&&Nova.camera.off()').catch(() => {}); }
function load(window, address) { window.webContents.loadURL(address).catch(() => {}); }      // (did-fail-load says what is done)
/* While JARVIS is starting, or when it is not running: a quiet page of this program's own. */
function waiting(window) {
  window.starting = true;
  if (window.cover) window.cover.webContents.executeJavaScript('cover.wrong(' + JSON.stringify(problem) + ')').catch(() => {}); else cover(window);
}
/* The cover: from its first moment the window shows the page as it was last seen, with a message box that works
   (starting.js), over the real page, which gets ready underneath. */
function cover(window, shown) {
  const view = window.cover = new WebContentsView({ webPreferences: web('cover') }), page = view.webContents;
  view.setBackgroundColor('#00000000');
  const fit = () => { if (alive(window)) { const { width, height } = window.getContentBounds(); view.setBounds({ x: 0, y: 0, width, height }); } };
  window.contentView.addChildView(view); fit();
  window.on('resize', fit); page.once('destroyed', () => { if (alive(window)) window.removeListener('resize', fit); });
  page.setWindowOpenHandler(() => ({ action: 'deny' }));
  page.on('will-navigate', event => event.preventDefault());
  page.on('render-process-gone', () => uncover(window, view));
  let told = false; const once = () => { if (told || !alive(window)) return; told = true; shown?.(); if (!shown && window.isFocused()) page.focus(); };
  page.once('did-finish-load', once); setTimeout(once, 1500);            // (whatever becomes of it, the window comes)
  window.setBackgroundColor(ground());
  page.loadFile(path.join(__dirname, 'starting.html')).catch(() => {});
}
function uncover(window, view) {
  if (!alive(window) || window.cover !== view) return;
  window.cover = null; window.contentView.removeChildView(view);
  try { view.webContents.close(); } catch {}
}
/* The page is ready. It gets what was typed, then the keyboard, then what was typed in between; then the cover goes. */
async function lift(window) {
  const view = window.cover;
  if (!view || view.lifting || window.starting) return;
  view.lifting = true;
  const page = window.webContents, ask = (from, what) => Promise.race([from.executeJavaScript(what).catch(() => null), wait(20000)]);
  const give = async last => { const typed = await ask(view.webContents, 'cover.take(' + last + ')'); return typed ? ask(page, 'window.jarvisTyped?.(' + JSON.stringify(typed) + ',' + last + ')') : null; };
  await give(false);
  if (!alive(window) || window.cover !== view) return;
  if (window.isFocused()) page.focus();
  // (Kept for the next start until the page says it has it.)
  const given = give(true).then(got => { if (got === true) wrote(''); return got; });
  await Promise.race([given, wait(1500)]);
  await wait(130);
  // A key that was on its way to the cover while the keyboard changed hands.
  const late = alive(window) && window.cover === view ? await Promise.race([ask(view.webContents, 'cover.late()'), wait(400)]) : '';
  if (late) await Promise.race([ask(page, 'window.jarvisTyped?.late(' + JSON.stringify(late) + ')').then(got => { if (got === true) wrote(''); }), wait(400)]);
  uncover(window, view);
}
const typedFile = () => path.join(profile, 'typed.txt'), lookFile = () => path.join(profile, 'cover.json');
let writing = 0;
function wrote(text) {                                                   // (kept, so that it is still there if JARVIS does not start)
  clearTimeout(writing);
  writing = setTimeout(() => { if (text) fs.writeFile(typedFile(), text, () => {}); else fs.rm(typedFile(), { force: true }, () => {}); }, text ? 150 : 0);
}

/* ---- the small windows ---- */
function ensure(kind) {
  if (alive(windows[kind])) return windows[kind];
  const mini = kind === 'mini', spot = mini ? place.panel(areas()[0], gap, panelHigh) : place.bar(areas()[0]);
  const window = windows[kind] = new BrowserWindow({ ...spot, show: false, frame: false, resizable: false, minimizable: false, maximizable: false, fullscreenable: false,
    skipTaskbar: true, alwaysOnTop: true, focusable: !mini, acceptFirstMouse: true, title: mini ? 'JARVIS · Listening' : 'JARVIS · Chat bar', icon: icon(),
    ...(mini ? { transparent: true, backgroundColor: '#00000000', hasShadow: false } : { backgroundColor: ground() }), ...(MAC ? { type: 'panel', hiddenInMissionControl: true } : {}), webPreferences: web(kind) });
  window.setAlwaysOnTop(true, 'screen-saver');
  if (mini) window.setContentProtection(true);                           // not in the pictures JARVIS takes of the screen
  if (MAC) window.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true, skipTransformProcessType: true });
  watch(window, kind);
  ready[kind] = false;
  window.webContents.on('did-finish-load', () => { ready[kind] = true; if (wanted[kind] && !window.isVisible()) put(kind); else if (mini && wanted.mini) window.webContents.send('capsule', true); tellSoon(); });
  for (const what of ['focus', 'blur', 'show', 'hide']) window.on(what, tellSoon);
  window.on('closed', () => { windows[kind] = null; ready[kind] = false; tellSoon(); });
  if (known) load(window, service.url + PAGES[kind]);
  return window;
}
/* The screen in use: the one with the program in front, when the service knows it, else the one with the pointer. */
function area(at) {
  let point = screen.getCursorScreenPoint();
  if (Array.isArray(at) && at.length === 2 && at.every(Number.isFinite)) point = WINDOWS ? screen.screenToDipPoint({ x: at[0], y: at[1] }) : { x: at[0], y: at[1] };
  return screen.getDisplayNearestPoint({ x: Math.round(point.x), y: Math.round(point.y) }).workArea;
}
/* The capsule never takes the keyboard from the program under it, except while its owner writes on the card in it. */
function typing(on) {
  const window = windows.mini;
  if (!alive(window) || !window.isVisible()) return;
  if (on) { window.setFocusable(true); if (!MAC) window.setSkipTaskbar(true); window.focus(); window.webContents.focus(); }
  else { window.blur(); window.setFocusable(false); }
}
let last = null;
function put(kind, at) {
  const window = ensure(kind), mini = kind === 'mini';
  if (!ready[kind]) { last = at; return; }                               // shown as soon as its page is there (did-finish-load)
  if (mini) {
    if (leaving) { clearTimeout(leaving); leaving = 0; window.webContents.send('capsule', true); }
    if (moving || window.isVisible()) return;
    // (Hidden with Cmd+H, a Mac brings back every window of an app with its first one: the app window stays away by itself then.)
    if (MAC && app.isHidden() && alive(windows.main) && !windows.main.isMinimized()) { windows.main.hide(); tucked = true; }      // (isVisible() is already false here)
    window.setBounds(place.panel(area(at || last), gap, panelHigh)); window.showInactive(); window.setAlwaysOnTop(true, 'screen-saver');
    window.webContents.send('capsule', true);
  } else {
    barHigh = place.BAR.line;
    window.setBounds(place.bar(area(at || last), barHigh)); window.show(); window.focus(); window.webContents.focus();
  }
  last = null;
}
function away(kind, now) {
  wanted[kind] = false;
  if (kind === 'mini') {
    if (moving && !now) return;                                          // (it goes when it is let go of)
    if (!alive(windows.mini) || !windows.mini.isVisible() || leaving && !now) return;
    windows.mini.webContents.send('capsule', false);
    clearTimeout(leaving);
    leaving = now ? 0 : setTimeout(() => { leaving = 0; if (!wanted.mini && alive(windows.mini)) windows.mini.hide(); }, 200);
    if (!now) return;
  }
  if (alive(windows[kind]) && windows[kind].isVisible()) windows[kind].hide();
}
/* Taken hold of: the listening window follows the pointer until the button is let go, and stays where it was put. */
function follow() {
  const window = windows.mini;
  if (moving || !held || !alive(window) || !window.isVisible()) return;     // (a quick flick is over before the order to follow it arrives)
  const grip = screen.getCursorScreenPoint(), from = window.getBounds(), began = Date.now();
  moving = setInterval(() => {
    if (!alive(window) || Date.now() - began > 120000) return letGo();
    const now = screen.getCursorScreenPoint();
    window.setBounds({ x: from.x + now.x - grip.x, y: from.y + now.y - grip.y, width: place.PANEL.wide, height: from.height });
  }, 12);
}
function letGo() {
  if (!moving) return;
  clearInterval(moving); moving = null;
  if (!alive(windows.mini)) return;
  const box = windows.mini.getBounds(), room = screen.getDisplayMatching(box).workArea;
  gap = place.gapOf(room, box);
  windows.mini.setBounds(place.panel(room, gap, panelHigh));
  tellSoon();
  if (!wanted.mini) away('mini');
}

/* As tall as what it says. Its foot stays where it is. */
function high(value) {
  if (!Number.isFinite(value)) return;
  panelHigh = value;
  const window = windows.mini;
  if (!alive(window) || moving) return;
  const box = window.getBounds(), room = screen.getDisplayMatching(box).workArea, next = place.panel(room, gap || place.gapOf(room, box), panelHigh);
  if (next.height !== box.height) window.setBounds(next);
}
/* The app window's button on the taskbar (its icon in the Dock) says that JARVIS is at work, or waits for an answer,
   while the window itself is not in use. */
let asked = false;
function button() {
  const window = windows.main;
  if (!alive(window)) { asked = false; return; }
  const now = inUse(window) ? '' : work;
  if (!now) window.setProgressBar(-1);
  else if (now === 'ask') window.setProgressBar(1, { mode: 'paused' });
  else window.setProgressBar(2, { mode: 'indeterminate' });
  if ((now === 'ask') !== asked) {
    asked = now === 'ask';
    if (MAC) { if (asked) app.dock?.bounce('informational'); } else window.flashFrame(asked);
  }
}

/* ---- what every window may and may not do ---- */
const ours = address => { try { return new URL(address).origin === service.url; } catch { return false; } };
const touched = new WeakMap();
function outside(address) { if (/^https?:\/\//i.test(address)) shell.openExternal(address); }
function watch(window, kind) {
  const page = window.webContents;
  page.setWebRTCIPHandlingPolicy('disable_non_proxied_udp');
  page.on('input-event', (_, event) => { if (/mouseDown|keyDown|rawKeyDown|gestureTap|touchStart/i.test(event.type)) touched.set(page, Date.now()); });
  const mayGo = address => (kind === 'page' ? ours(address) && new URL(address).pathname.startsWith('/preview/') : ours(address));
  for (const what of ['will-navigate', 'will-redirect']) page.on(what, event => {
    if (event.isMainFrame === false || mayGo(event.url) || event.url.startsWith('file:') && page.getURL().startsWith('file:')) return;
    event.preventDefault();
    if (Date.now() - (touched.get(page) || 0) < 5000) outside(event.url);
  });
  page.setWindowOpenHandler(({ url, features }) => {
    if (Date.now() - (touched.get(page) || 0) > 5000) return { action: 'deny' };          // nobody pressed anything
    if (!ours(url) || !new URL(url).pathname.startsWith('/preview/')) { if (!ours(url)) outside(url); return { action: 'deny' }; }
    const size = name => Number((features.match(new RegExp(name + '=(\\d{3,4})')) || [])[1]);
    return { action: 'allow', overrideBrowserWindowOptions: { width: size('width') || 1100, height: size('height') || 780, title: 'JARVIS', icon: icon(), autoHideMenuBar: true, backgroundColor: '#ffffff',
      webPreferences: { contextIsolation: true, sandbox: true, nodeIntegration: false, spellcheck: false, preload: undefined } } };
  });
  page.on('did-create-window', child => { extras.add(child); if (WINDOWS) child.setMenuBarVisibility(false); child.on('closed', () => { extras.delete(child); idle(); }); watch(child, 'page'); });
  page.on('will-prevent-unload', event => {
    const answer = dialog.showMessageBoxSync(window, { type: 'question', buttons: ['Stay', 'Leave without saving'], defaultId: 0, cancelId: 0, title: 'JARVIS',
      message: 'A file has changes that are not saved.', detail: 'If you leave now, those changes are lost.' });
    if (answer === 1) event.preventDefault();
  });
  page.on('context-menu', (_, at) => {
    if (kind === 'mini') return;
    const items = [];
    for (const word of at.dictionarySuggestions || []) items.push({ label: word, click: () => page.replaceMisspelling(word) });
    if (items.length) items.push({ type: 'separator' });
    if (at.isEditable) items.push({ role: 'cut', enabled: at.editFlags.canCut }, { role: 'copy', enabled: at.editFlags.canCopy }, { role: 'paste', enabled: at.editFlags.canPaste }, { type: 'separator' }, { role: 'selectAll' });
    else if (at.selectionText.trim()) items.push({ role: 'copy' });
    if (/^https?:/i.test(at.linkURL) && !ours(at.linkURL)) items.push({ label: 'Copy link', click: () => require('electron').clipboard.writeText(at.linkURL) });
    if (at.mediaType === 'image') items.push({ label: 'Copy image', click: () => page.copyImageAt(at.x, at.y) }, { label: 'Save image', click: () => page.downloadURL(at.srcURL) });
    if (items.length) Menu.buildFromTemplate(items).popup({ window });
  });
  page.on('render-process-gone', (_, what) => { if (!quitting && what.reason !== 'clean-exit' && alive(window)) setTimeout(() => { if (alive(window)) window.webContents.reload(); }, 800); });
  if (kind === 'main') page.on('did-navigate', (_, address, code) => { if (ours(address)) keptOut = code === 403; });
  if (kind !== 'page') page.on('did-fail-load', (_, code, why, address, mainFrame) => {
    if (!mainFrame || code === -3 || !ours(address)) return;             // (-3: another page was asked for meanwhile)
    known = '';
    if (kind === 'main') waiting(window);
  });
}
function rules() {
  // The camera is for JARVIS's own page in its main window (the camera panel in Talk): not for the capsule, a page opened
  // beside it, or anything shown inside a page.
  const camera = (page, address) => alive(windows.main) && page === windows.main.webContents && new URL(address).pathname === '/';
  const all = session.defaultSession, may = (what, address, details, page) =>
    ours(address) && details?.isMainFrame !== false && (what === 'media' ? !(details?.mediaTypes || [details?.mediaType]).includes('video') || camera(page, details?.requestingUrl || address) : ['clipboard-sanitized-write', 'clipboard-read', 'speaker-selection'].includes(what));
  /* The song visualiser (nova-music.js) hears what the speakers play. Only on Windows, only for JARVIS's own page in its
     main window, and never a picture of the screen: the picture that has to come with the sound is that page itself. */
  const listener = (page, address) => WINDOWS && ours(address) && alive(windows.main) && page === windows.main.webContents;
  all.setDisplayMediaRequestHandler((request, answer) => {
    const frame = request.frame, main = alive(windows.main) && windows.main.webContents;
    const own = main && frame && frame.frameTreeNodeId === main.mainFrame.frameTreeNodeId && listener(main, frame.url) && request.audioRequested;
    try { answer(own ? { video: frame, audio: 'loopback' } : null); } catch {}
  });
  all.setPermissionRequestHandler((page, what, answer, details) => answer(what === 'fullscreen' || (what === 'display-capture' && details.isMainFrame !== false && listener(page, details.requestingUrl || page.getURL())) || may(what, details.requestingUrl || page.getURL(), details, page)));
  all.setPermissionCheckHandler((page, what, origin, details) => what === 'fullscreen' || may(what, origin, details, page));
  all.on('will-download', (_, item, page) => {
    // Into Downloads, under a name of its own, as in a browser; the window says so when it is there.
    const { name, ext } = path.parse(item.getFilename() || 'file'), folder = app.getPath('downloads');
    let file = path.join(folder, name + ext);
    for (let n = 1; fs.existsSync(file) && n < 1000; n++) file = path.join(folder, `${name} (${n})${ext}`);
    item.setSavePath(file);
    item.once('done', (_, how) => {
      const target = alive(windows.main) ? windows.main.webContents : page, text = how === 'completed' ? 'Saved ' + path.basename(file) + ' in Downloads.' : 'That file could not be saved.';
      if (target && !target.isDestroyed()) target.executeJavaScript('window.Nova&&Nova.notify&&Nova.notify(' + JSON.stringify(text) + ')').catch(() => {});
    });
  });
}

/* ---- the service: started when it is not running, and what it asks for ---- */
/* An updater is at work (jcc/update_helper.py): JARVIS's files are being replaced, so nothing of it is started now. The
   updater says so on the screen and opens JARVIS when it is done. */
function updating() {
  const { pid, at } = readJson(path.join(state, 'update-running.json'));
  if (!Number.isInteger(pid) || pid < 1 || !(Date.now() / 1000 - at < 30 * 60)) return false;
  try { process.kill(pid, 0); } catch (error) { if (error.code !== 'EPERM') return false; }
  try { fs.writeFileSync(path.join(state, 'update-opened'), has(process.argv, 'listen') ? 'listen' : 'window'); } catch {}
  return true;
}
/* This very version was just installed because Install was pressed in JARVIS's window (nova-voice.js keeps when). The
   updaters up to 1.3.1 then start JARVIS without its window: it opens all the same. */
function pressed() {
  try { const { v, at } = JSON.parse(prefs()['nv-installing']); return v === mine && Date.now() - at < 10 * 60 * 1000; } catch { return false; }
}
/* An update begins: this window stays until the updater's own small one is there, so that something is always seen. */
async function handOver() {
  for (const began = Date.now(); Date.now() - began < 14000 && read(path.join(state, 'update-sign')) !== 'shown';) await wait(100);
  quit();
}
function start() {
  if (known || Date.now() - starting < 5000 || updating()) return;
  starting = Date.now(); problem = '';
  const child = python(['-m', 'jcc.desktop', '--service'], {});
  child.on('error', () => failed());
  child.on('exit', code => { if (code === 3) handOver(); else if (code) failed(); });    // 3: an update is being installed, and opens JARVIS again
  child.unref();
}
function failed() {
  if (known) return;
  problem = 'What went wrong is written in ' + path.join(state, 'service.log') + '.';
  if (alive(windows.main)) waiting(windows.main);
}
function arrived(run) {
  if (version() && version() !== mine) return again();
  const fresh = run !== here; known = run; problem = '';
  if (alive(windows.main) && windows.main.starting) { windows.main.starting = false; load(windows.main, home + (windows.main.later || '')); windows.main.later = ''; }
  // A page of the small windows belongs to the service it came from: a new one gives them a new page.
  if (fresh) for (const kind of ['mini', 'bar']) if (alive(windows[kind])) { ready[kind] = false; load(windows[kind], service.url + PAGES[kind]); }
  if (fresh) seen = 0;
  here = run;
}
/* JARVIS was updated while this program ran: it starts once more, with the new version's code, as it was. */
function again() {
  quitting = true;
  const kept = process.argv.slice(1).filter(a => !['--background', '--listen', '--service-starting'].includes(a));
  session.defaultSession.flushStorageData();
  app.relaunch({ args: alive(windows.main) ? kept : [...kept, '--background'] });
  setTimeout(() => app.exit(0), 300);                                     // (a half-written message is on the disk by then)
}
const report = () => ({
  main: alive(windows.main) ? { open: true, focused: inUse(windows.main), shown: windows.main.isVisible() && !windows.main.isMinimized(), full: windows.main.isFullScreen(), ...(WINDOWS && { window: windows.main.getNativeWindowHandle().readUInt32LE(0) }), ...geometry() } : { open: false },
  mini: small('mini'), bar: small('bar'), gap });
const small = kind => ({ alive: alive(windows[kind]) && ready[kind], shown: alive(windows[kind]) && windows[kind].isVisible(), focused: alive(windows[kind]) && windows[kind].isFocused() });
function geometry() {
  const window = windows.main;
  if (window.isFullScreen() || window.isMinimized() || !window.isVisible()) return {};
  const box = window.isMaximized() ? window.getBounds() : window.getNormalBounds();
  return { box: { x: box.x, y: box.y, width: box.width, height: box.height, max: window.isMaximized() } };
}
let telling = 0, tucked = false;
function tellSoon() { clearTimeout(telling); telling = setTimeout(() => { if (known) service.ask({ state: report() }).catch(() => {}); }, 40); }

function act(what) {
  const { do: name } = what;
  if (name === 'main') showMain(what);
  else if (name === 'full') { if (alive(windows.main)) windows.main.setFullScreen(what.on === true); }
  else if (name === 'ensure') { if (Array.isArray(what.gap)) gap = what.gap; ensure(what.kind === 'bar' ? 'bar' : 'mini'); }
  else if (name === 'show') { const kind = what.kind === 'bar' ? 'bar' : 'mini'; if (Array.isArray(what.gap) && !moving) gap = what.gap; wanted[kind] = true; put(kind, what.at); }
  else if (name === 'hide') away(what.kind === 'bar' ? 'bar' : 'mini', what.now === true);
  else if (name === 'through') { if (alive(windows.mini)) windows.mini.setIgnoreMouseEvents(what.on === true); }
  else if (name === 'work') { work = ['busy', 'ask'].includes(what.state) ? what.state : ''; button(); }
  else if (name === 'drag') follow();
  else if (name === 'size') { barHigh = what.high; if (alive(windows.bar)) { const box = windows.bar.getBounds(); windows.bar.setBounds({ ...box, height: place.bar(screen.getDisplayMatching(box).workArea, barHigh).height }); } }
  else if (name === 'notify') alert(what);
  else if (name === 'quit') quit();
}
const kept = new Set();                                                  // (a notification that is forgotten can no longer be clicked)
function alert({ title, body, chat, quiet }) {
  if (!Notification.isSupported()) return;
  const note = new Notification({ title: String(title || 'JARVIS').slice(0, 80), body: String(body || '').slice(0, 300), silent: quiet !== false });
  kept.add(note); setTimeout(() => kept.delete(note), 3600000).unref?.();
  note.on('click', () => { showMain(); if (chat) service.ask({ open: String(chat) }).catch(() => {}); });
  note.on('failed', (_, why) => service.ask({ unseen: { title: String(title || ''), body: String(body || '') }, why: String(why).slice(0, 200) }).catch(() => {}));
  note.show();
}

async function line() {
  let gone = Date.now();
  while (!quitting) {
    if (!known) {
      const run = await service.hello();
      if (run) arrived(run);
      else {
        if (!fs.existsSync(__filename)) return quit();                    // an update was taken back, to a JARVIS without this window
        if (starting && Date.now() - starting > 75000 && !problem) failed();
        if (Date.now() - gone > 60000 && !alive(windows.main)) return quit();      // JARVIS was ended: nothing of it stays behind
        await wait(starting && Date.now() - starting < 75000 ? 120 : 1000);
        continue;
      }
    }
    try {
      const news = await service.ask({ after: seen, wait: 20, state: report() }, 40);
      for (const what of news.commands || []) { seen = Math.max(seen, what.n); try { act(what); } catch (error) { console.error(error); } }
      gone = Date.now();
    } catch { known = ''; gone = Date.now(); await wait(150); }
  }
}
/* With no window open and none kept ready, there is nothing to stay for. */
// (Kept out: this program was started by an AI, so JARVIS shows it nothing (jcc/aimark.py). It ends with its window, and the next one opened from the icon is let in.)
let keptOut = false;
function idle() { if (!quitting && !alive(windows.main) && (keptOut || !extras.size && !alive(windows.mini) && !alive(windows.bar))) quit(); }
function quit() { quitting = true; app.quit(); setTimeout(() => app.exit(0), 3000).unref?.(); }

function menu() {
  const go = { label: 'Quit JARVIS', accelerator: 'Cmd+Q', click: () => { if (alive(windows.main)) windows.main.close(); } };
  const view = { label: 'View', submenu: [{ role: 'reload' }, { type: 'separator' }, { role: 'resetZoom' }, { role: 'zoomIn' }, { role: 'zoomIn', accelerator: 'CmdOrCtrl+=', visible: false, acceleratorWorksWhenHidden: true }, { role: 'zoomOut' }, { type: 'separator' }, { role: 'togglefullscreen' }] };
  const edit = { role: 'editMenu' }, file = { label: 'File', submenu: [{ label: 'Print', accelerator: 'CmdOrCtrl+P', click: () => BrowserWindow.getFocusedWindow()?.webContents.print() }, { role: 'close' }] };
  Menu.setApplicationMenu(Menu.buildFromTemplate(MAC ? [{ label: 'JARVIS', submenu: [{ role: 'about' }, { type: 'separator' }, { role: 'services' }, { type: 'separator' }, { role: 'hide' }, { role: 'hideOthers' }, { role: 'unhide' }, { type: 'separator' }, go] }, file, edit, view, { role: 'windowMenu' }] : [file, edit, view]));
}

function begin() {
  app.on('second-instance', (_, argv) => {
    if (!updating() && !known && !given(argv, 'state')) start();
    if (!has(argv, 'background')) showMain({ listen: has(argv, 'listen') });
  });
  app.on('activate', () => { if (!updating() && !known) start(); showMain(); });
  app.on('did-become-active', () => { if (tucked) { tucked = false; showMain(); } });      // (Cmd+Tab brings back a window put away in put())
  app.on('window-all-closed', () => idle());
  app.on('before-quit', () => { quitting = true; });
  const main = event => alive(windows.main) && event.sender === windows.main.webContents, covering = event => alive(windows.main) && event.sender === windows.main.cover?.webContents;
  ipcMain.on('cover', event => { event.returnValue = covering(event) ? { look: readJson(lookFile()), light: isLight(), typed: read(typedFile()), problem } : {}; });
  ipcMain.on('cover-typed', (event, text) => { if (covering(event)) wrote(String(text).slice(0, 200000)); });
  ipcMain.on('ready', event => { if (main(event)) lift(windows.main); });
  ipcMain.on('keep', (event, look) => { if (main(event) && look.length < 600000) fs.writeFile(lookFile(), look, () => {}); });
  ipcMain.on('retry', event => { if (covering(event)) { starting = 0; start(); waiting(windows.main); } });
  ipcMain.on('press', (event, what) => {
    const window = windows.main;
    if (!alive(window) || event.sender !== window.webContents) return;
    if (what === 'full' || what === 'window') window.setFullScreen(what === 'full');
    else if (what === 'minimize') window.minimize();
    else if (what === 'close') window.close();
  });
  ipcMain.on('let-go', event => { if (alive(windows.mini) && event.sender === windows.mini.webContents) { held = false; letGo(); } });
  ipcMain.on('held', event => { if (alive(windows.mini) && event.sender === windows.mini.webContents) held = true; });
  ipcMain.on('high', (event, value) => { if (alive(windows.mini) && event.sender === windows.mini.webContents) high(value); });
  for (const what of ['lock-screen', 'suspend']) powerMonitor.on(what, noCamera);
  ipcMain.on('typing', (event, on) => { if (alive(windows.mini) && event.sender === windows.mini.webContents) typing(on === true); });
  ipcMain.on('look', (event, background, ink) => {
    if (MAC || !alive(windows.main) || event.sender !== windows.main.webContents || !/^#[0-9a-f]{6,8}$/i.test(background + '') || !/^#[0-9a-f]{6}$/i.test(ink + '')) return;
    try { windows.main.setTitleBarOverlay({ color: background, symbolColor: ink, height: BAR }); } catch {}
  });
  app.whenReady().then(() => {
    if (opened && updating()) return quit();
    rules(); menu();
    app.setAboutPanelOptions({ applicationName: 'JARVIS', applicationVersion: mine, version: '', copyright: '' });
    const background = has(process.argv, 'background') && !pressed();
    if (MAC && background) { app.setActivationPolicy('accessory'); app.dock?.hide(); }
    if (opened) start(); else if (has(process.argv, 'service-starting')) starting = Date.now();
    if (!background) showMain({ listen: has(process.argv, 'listen') });
    line();
  });
}
