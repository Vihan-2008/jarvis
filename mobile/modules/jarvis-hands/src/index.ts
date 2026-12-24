import { NativeModule, requireOptionalNativeModule } from 'expo';

declare class JarvisHands extends NativeModule {
  here(): Promise<boolean>;
  ask(step: string): Promise<string>;
  close(): Promise<void>;
  open(): Promise<boolean>;
}

export default requireOptionalNativeModule<JarvisHands>('JarvisHands');
