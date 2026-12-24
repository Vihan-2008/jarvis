// The small program inside JARVIS.exe and JARVIS.app that finds JARVIS's window code (installer/desktop_runtime.py, STUB).
'use strict';
const test = require('node:test'), assert = require('node:assert');
const fs = require('fs'), os = require('os'), path = require('path');
const { execFileSync } = require('child_process');
const { EventEmitter } = require('events');

const python = process.platform === 'win32' ? 'python' : 'python3';
const STUB = execFileSync(python, ['-c', 'import runpy, sys; sys.stdout.reconfigure(encoding="utf-8"); print(runpy.run_path(sys.argv[1])["STUB"])',
  path.join(__dirname, '..', 'installer', 'desktop_runtime.py')], { encoding: 'utf8' });

function open(files, argv = [], breaks = false) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'jarvis-stub-'));
  const resources = path.join(root, 'runtime', 'desktop', 'resources');
  fs.mkdirSync(resources, { recursive: true });
  for (const [name, text] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(root, name)), { recursive: true });
    fs.writeFileSync(path.join(root, name), text);
  }
  const did = { started: [], errors: [], exits: [], loaded: '' };
  const child = new EventEmitter();
  child.unref = () => {};
  const fakes = {
    electron: { app: { exit: code => did.exits.push(code) }, dialog: { showErrorBox: (_, text) => did.errors.push(text) } },
    child_process: { spawn: (program, args, more) => { did.started.push([program, args, more]); return child; } },
  };
  const load = name => fakes[name] || (path.isAbsolute(name) ? (did.loaded = name) : require(name));
  new Function('require', 'process', STUB)(load, { resourcesPath: resources, argv: ['JARVIS', ...argv], env: { A: '1' } });
  if (did.started.length) child.emit(breaks ? 'error' : 'spawn', new Error('no'));
  fs.rmSync(root, { recursive: true, force: true });
  return { ...did, root };
}

test('the installed window code is what runs', () => {
  const did = open({ 'jcc/window/main.js': '' });
  assert.strictEqual(did.loaded, path.join(did.root, 'jcc', 'window', 'main.js'));
  assert.deepStrictEqual([did.started, did.errors], [[], []]);
});

test('a JARVIS put back to a version without a window of its own still opens', () => {
  const did = open({ 'jcc/desktop.py': 'main("--background" in sys.argv)', '.python': 'C:\\py\\pythonw.exe\r\n' }, ['--background', '--remote-debugging-port=1']);
  const [[program, args, more]] = did.started;
  assert.strictEqual(program, 'C:\\py\\pythonw.exe');
  assert.deepStrictEqual(args, ['-m', 'jcc.desktop', '--background'], 'only the two words it knows are passed on');
  assert.deepStrictEqual([more.cwd, more.env.PYTHONPATH, more.detached], [did.root, did.root, true]);
  assert.deepStrictEqual([did.errors, did.exits], [[], [0]]);
});

test('a damaged JARVIS says so, and never starts itself over and over', () => {
  for (const files of [{}, { 'jcc/desktop.py': '"--service" in sys.argv', '.python': 'python' }, { 'jcc/desktop.py': 'x' }]) {
    const did = open(files);
    assert.deepStrictEqual([did.started.length, did.errors.length, did.exits], [0, 1, [1]]);
  }
  const did = open({ 'jcc/desktop.py': 'x', '.python': 'gone' }, [], true);
  assert.deepStrictEqual([did.errors.length, did.exits], [1, [1]]);
});
