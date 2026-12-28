/* The small window that says JARVIS is being updated (a Mac; Windows has update_sign.ps1). Run by macOS's own osascript:
     osascript -l JavaScript update_sign.js <file> <updater's pid> <version> <light|dark|system> <picture>
   jcc/update_helper.py starts it from a copy outside JARVIS's folder. It closes by itself when its file is gone, or when
   the updater has ended. */
ObjC.import('Cocoa');
ObjC.import('signal');
function run([file, updater, version, light, picture]) {
  const app = $.NSApplication.sharedApplication, files = $.NSFileManager.defaultManager;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
  const wide = 420, high = 128;
  // titled + closable + the page reaches under the title bar: it looks like any window of the Mac, with its own close button.
  const window = $.NSPanel.alloc.initWithContentRectStyleMaskBackingDefer($.NSMakeRect(0, 0, wide, high), 1 | 2 | (1 << 15), $.NSBackingStoreBuffered, false);
  window.title = 'JARVIS'; window.titleVisibility = $.NSWindowTitleHidden; window.titlebarAppearsTransparent = true;
  window.movableByWindowBackground = true; window.releasedWhenClosed = false; window.hidesOnDeactivate = false; window.level = $.NSFloatingWindowLevel;
  if (light !== 'system') window.appearance = $.NSAppearance.appearanceNamed(light === 'light' ? 'NSAppearanceNameAqua' : 'NSAppearanceNameDarkAqua');
  for (const button of [1, 2]) window.standardWindowButton(button).hidden = true;         // (neither put away nor made larger: only closed)
  const page = window.contentView;
  let left = 24;
  const image = picture && $.NSImage.alloc.initWithContentsOfFile(picture);
  if (image && !image.isNil()) {
    const logo = $.NSImageView.alloc.initWithFrame($.NSMakeRect(24, 50, 44, 44));
    logo.image = image; logo.imageScaling = $.NSImageScaleProportionallyUpOrDown; page.addSubview(logo); left = 84;
  }
  const say = (text, y, tall, font, colour) => {
    const label = $.NSTextField.labelWithString(text);
    label.frame = $.NSMakeRect(left, y, wide - left - 20, tall); label.font = font; label.textColor = colour; page.addSubview(label);
  };
  say('Updating JARVIS to ' + version, 73, 21, $.NSFont.systemFontOfSizeWeight(15, 0.3), $.NSColor.labelColor);
  say('It opens by itself in about a minute.', 50, 18, $.NSFont.systemFontOfSize(12), $.NSColor.secondaryLabelColor);
  const bar = $.NSProgressIndicator.alloc.initWithFrame($.NSMakeRect(24, 20, wide - 48, 12));
  bar.style = $.NSProgressIndicatorStyleBar; bar.indeterminate = true; bar.startAnimation(null); page.addSubview(bar);
  window.center; window.makeKeyAndOrderFront(null); app.activateIgnoringOtherApps(true);
  if (files.fileExistsAtPath(file)) $('shown').writeToFileAtomicallyEncodingError(file, true, $.NSUTF8StringEncoding, null);
  const there = () => window.isVisible && files.fileExistsAtPath(file) && $.kill(Number(updater), 0) === 0;
  let looked = Date.now();
  for (;;) {
    const event = app.nextEventMatchingMaskUntilDateInModeDequeue($.NSUIntegerMax, $.NSDate.dateWithTimeIntervalSinceNow(0.2), $.NSDefaultRunLoopMode, true);
    if (event && !event.isNil()) app.sendEvent(event);
    if (Date.now() - looked > 200) { looked = Date.now(); if (!there()) break; }
  }
  window.orderOut(null);
}
