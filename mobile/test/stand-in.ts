/** Lets the app's own code run in Node: a real database, and small stand-ins for the phone's parts. */
import { registerHooks } from 'node:module';

const parts: Record<string, string> = {
  'expo-crypto': `import { randomBytes, randomUUID } from 'node:crypto'; export { randomUUID }; export const getRandomBytes = n => new Uint8Array(randomBytes(n));`,
  'expo-file-system': `export class File { exists = false; delete() {} copy() {} } export class Directory { exists = true; create() {} } export const Paths = { document: '', cache: '' };`,
  'expo-secure-store': `const kept = new Map(); export const WHEN_UNLOCKED_THIS_DEVICE_ONLY = 1; export const getItem = k => kept.get(k) ?? null, setItem = (k, v) => { kept.set(k, v); }, deleteItemAsync = async k => { kept.delete(k); };`,
  'expo-constants': `export default { deviceName: 'Test phone' };`,
  'expo': `export class NativeModule {} export const requireOptionalNativeModule = () => globalThis.link;`,
  'react-native': `export const AppState = { currentState: 'active', addEventListener() {} }, Platform = { OS: 'ios' }, Dimensions = { get: () => ({ width: 400, height: 800 }) };`,
  'expo-sqlite': `
    import { DatabaseSync } from 'node:sqlite';
    export function openDatabaseSync() {
      const db = globalThis.db ??= new DatabaseSync(':memory:');
      return {
        execSync: sql => db.exec(sql), runSync: (sql, ...with_) => db.prepare(sql).run(...with_),
        getAllSync: (sql, ...with_) => db.prepare(sql).all(...with_), getFirstSync: (sql, ...with_) => db.prepare(sql).get(...with_) ?? null,
        withTransactionSync(run) { db.exec('BEGIN'); try { run(); db.exec('COMMIT'); } catch (e) { db.exec('ROLLBACK'); throw e; } },
      };
    }`,
};
registerHooks({
  resolve: (name, about, next) => (name in parts ? { url: `data:text/javascript,${encodeURIComponent(parts[name])}`, shortCircuit: true } : next(name, about)),
});
