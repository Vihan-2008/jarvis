/* Where this JARVIS keeps its data and which port it answers on, as jcc/config.py has it, without starting Python for it
   (that would hold up the window by half a second to two). null: something here says otherwise, so Python is asked. */
'use strict';
const fs = require('fs'), path = require('path'), os = require('os');
module.exports = (root, env = process.env, system = process.platform, home = os.homedir()) => {
  const data = system === 'win32' ? env.LOCALAPPDATA || path.join(home, 'AppData', 'Local') : system === 'darwin' ? path.join(home, 'Library', 'Application Support') : '';
  if (!data) return null;
  const usual = path.join(data, 'JarvisCommand'), port = /^\d+$/.test(env.JCC_PORT || '') ? Number(env.JCC_PORT) : 8765, own = env.JCC_STATE_DIR || '';
  const same = (a, b) => path.resolve(a).toLowerCase() === path.resolve(b).toLowerCase();
  // (A copy of the source code never opens the installed JARVIS's data: only Python knows whether one is installed.)
  const source = fs.existsSync(path.join(root, '.git'));
  if (own) return path.isAbsolute(own) && !/[~%$]/.test(own) && !(source && same(own, usual)) ? { state: path.normalize(own), port } : null;
  if (source) return null;
  try {
    if (!/^state_dir = '%LOCALAPPDATA%\/JarvisCommand'\s*$/m.test(fs.readFileSync(path.join(root, 'config', 'default.toml'), 'utf8'))) return null;
    const local = path.join(root, 'config', 'local.toml');
    if (fs.existsSync(local) && /state_dir|\bpaths\s*=|["']paths["']/.test(fs.readFileSync(local, 'utf8'))) return null;
  } catch { return null; }
  return { state: usual, port };
};
