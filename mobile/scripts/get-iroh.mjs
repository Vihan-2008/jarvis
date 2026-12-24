// Fetches the iPhone half of iroh (the encrypted link's program) and checks it before it is used. The Android half comes
// from Maven through Gradle. Run before `pod install`.
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const to = join(dirname(fileURLToPath(import.meta.url)), '..', 'modules', 'jarvis-link', 'ios');
const want = [
  ['Iroh.zip', 'https://github.com/n0-computer/iroh-ffi/releases/download/v2.0.0/IrohLib.xcframework.zip', '7efda4522c6a8b527a3a9f98520b0dedadde132f601947aa9c7d2bf16acf17ad'],
  ['IrohLib.swift', 'https://raw.githubusercontent.com/n0-computer/iroh-ffi/v2.0.0/IrohLib/Sources/IrohLib/IrohLib.swift', '05af0d13067edd5cc12ccc6cc6c72d81720b841388e84a88402c544460cf90c3'],
];
mkdirSync(to, { recursive: true });
for (const [name, url, sum] of want) {
  const got = await fetch(url);
  if (!got.ok) throw new Error(`${url} answered ${got.status}`);
  const data = Buffer.from(await got.arrayBuffer());
  const is = createHash('sha256').update(data).digest('hex');
  if (is !== sum) throw new Error(`${name} is not the file it should be (${is})`);
  writeFileSync(join(to, name), data);
}
rmSync(join(to, 'Iroh.xcframework'), { recursive: true, force: true });
execFileSync('unzip', ['-q', '-o', join(to, 'Iroh.zip'), '-d', to]);
rmSync(join(to, 'Iroh.zip'));
if (!existsSync(join(to, 'Iroh.xcframework', 'Info.plist'))) throw new Error('Iroh.xcframework is not where it should be');
console.log('iroh is ready', readFileSync(join(to, 'IrohLib.swift')).length);
