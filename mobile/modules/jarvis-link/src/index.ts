import { NativeModule, requireOptionalNativeModule } from 'expo';

type Events = { onLine(event: { req: string; line: string }): void };

declare class JarvisLink extends NativeModule<Events> {
  open(key: Uint8Array): Promise<string>;
  ask(req: string, to: string, where: string, header: string, files: string[]): Promise<void>;
  cancel(req: string): Promise<void>;
  path(): Promise<'' | 'direct' | 'relay'>;
  close(): Promise<void>;
}

export default requireOptionalNativeModule<JarvisLink>('JarvisLink');
