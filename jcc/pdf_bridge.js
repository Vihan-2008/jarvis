// JARVIS's PDF reader on a Mac (jcc/doc_inputs.py runs it with osascript -l JavaScript). It does what jcc/pdf_bridge.ps1 does on
// Windows: macOS itself draws each page of a PDF as a picture (PDFKit), so diagrams, charts, photos and scans all come
// through, and gives the words in it. A page that has no words of its own, a scan, is read off its picture (Vision).
// Nothing in the PDF is run: macOS only draws it.
// One request is the only argument; one answer goes out on standard output. Both are base64 of UTF-8 JSON. The request
// names a folder that JARVIS made; the PDF in it is always called source.pdf, and the pictures are written beside it as
// page-001.png and so on. No file name a person chose is ever on a command line.
ObjC.import('Foundation');
ObjC.import('AppKit');
ObjC.import('Quartz');
ObjC.import('Vision');

function run(argv) {
  const started = Date.now();
  const packed = value => ObjC.unwrap($(JSON.stringify(value)).dataUsingEncoding($.NSUTF8StringEncoding).base64EncodedStringWithOptions(0));
  const fail = problem => packed({ ok: false, problem });
  let ask;
  try {
    const raw = $.NSData.alloc.initWithBase64EncodedStringOptions($(argv[0]), 0);
    ask = JSON.parse(ObjC.unwrap($.NSString.alloc.initWithDataEncoding(raw, $.NSUTF8StringEncoding)));
  } catch (error) { return fail('unknown'); }
  const within = (value, low, high, usual) => (value >= low && value <= high ? Math.floor(value) : usual);
  const folder = String(ask.folder || ''), most = within(ask.pages, 1, 200, 40), edge = within(ask.edge, 200, 4000, 1568);
  const small = within(ask.small, 200, edge, Math.min(edge, 1100)), limit = ask.bytes >= 100000 ? ask.bytes : 4000000;
  const doc = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath($(folder + '/source.pdf')));
  if (doc.isNil()) return fail('damaged');
  if (doc.isLocked) return fail('locked');
  const count = Number(doc.pageCount);
  if (count < 1) return fail('empty');

  function draw(page, path, longest) {
    const box = page.boundsForBox($.kPDFDisplayBoxCropBox), turned = Math.abs(Number(page.rotation)) % 180 === 90;
    const across = turned ? box.size.height : box.size.width, down = turned ? box.size.width : box.size.height;
    if (!(across > 0 && down > 0)) return 0;
    const scale = longest / Math.max(across, down);
    const wide = Math.max(1, Math.round(across * scale)), high = Math.max(1, Math.round(down * scale));
    const picture = page.thumbnailOfSizeForBox($.NSMakeSize(wide, high), $.kPDFDisplayBoxCropBox);
    const sheet = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
      null, wide, high, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
    $.NSGraphicsContext.saveGraphicsState;
    $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(sheet));
    $.NSColor.whiteColor.setFill;                      // (a page with no background of its own is white paper, not see-through)
    $.NSRectFill($.NSMakeRect(0, 0, wide, high));
    picture.drawInRectFromRectOperationFraction($.NSMakeRect(0, 0, wide, high), $.NSZeroRect, $.NSCompositingOperationSourceOver, 1.0);
    $.NSGraphicsContext.restoreGraphicsState;
    const png = sheet.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $.NSDictionary.dictionary);
    return png.writeToFileAtomically($(path), true) ? Number(png.length) : 0;
  }

  function scanned(path) {
    const reader = $.VNRecognizeTextRequest.alloc.init;
    const picture = $.VNImageRequestHandler.alloc.initWithURLOptions($.NSURL.fileURLWithPath($(path)), $.NSDictionary.dictionary);
    if (!picture.performRequestsError($.NSArray.arrayWithObject(reader), null)) return '';
    const lines = [], found = reader.results;
    for (let i = 0; i < Number(found.count); i += 1) {
      const best = found.objectAtIndex(i).topCandidates(1);
      if (Number(best.count)) lines.push(ObjC.unwrap(best.objectAtIndex(0).string));
    }
    return lines.join('\n');
  }

  const pages = [];
  let read = false;
  for (let i = 0; i < Math.min(count, most); i += 1) {
    const page = doc.pageAtIndex(i), name = 'page-' + String(i + 1).padStart(3, '0') + '.png', path = folder + '/' + name;
    let size = 0, text = '';
    try {
      size = draw(page, path, edge);
      if (size > limit) size = draw(page, path, small);
    } catch (error) { size = 0; }
    if (!size) return fail('damaged');
    try { text = String(ObjC.unwrap(page.string) || ''); } catch (error) { text = ''; }
    if (!text.trim() && Date.now() - started < 35000) {      // (a long scan: the later pages are then pictures only)
      try { text = scanned(path); } catch (error) { text = ''; }
    }
    if (text.trim()) read = true;
    pages.push({ n: i + 1, file: name, text });
  }
  return packed({ ok: true, count, read, pages });
}
