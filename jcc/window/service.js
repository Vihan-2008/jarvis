/* The app window's line to JARVIS's service (jcc/shell.py) on this computer.

   Before anything is loaded or told, the service proves that it is JARVIS: it answers a fresh random word with a
   signature only a program that can read JARVIS's own settings folder can make (the tray key). A program of another
   account that got to the port first cannot, and is never shown or given anything. */
'use strict';
const http = require('http'), fs = require('fs'), path = require('path'), crypto = require('crypto');

class Service {
  constructor(state, port) { this.state = state; this.port = port; this.key = ''; }
  get url() { return 'http://127.0.0.1:' + this.port; }

  post(route, body, seconds, headers = {}) {
    return new Promise((resolve, reject) => {
      const data = Buffer.from(JSON.stringify(body));
      const request = http.request({ host: '127.0.0.1', port: this.port, path: route, method: 'POST', agent: false,
        headers: { 'Content-Type': 'application/json', 'Content-Length': data.length, ...headers } }, answer => {
        const parts = []; let size = 0;
        answer.on('data', part => { size += part.length; if (size > 2e6) request.destroy(Error('too much')); else parts.push(part); });
        answer.on('error', reject);
        answer.on('end', () => {
          if (answer.statusCode !== 200) return reject(Error('answered ' + answer.statusCode));
          try { resolve(JSON.parse(Buffer.concat(parts).toString('utf8'))); } catch (error) { reject(error); }
        });
      });
      request.setTimeout(seconds * 1000, () => request.destroy(Error('no answer')));
      request.on('error', reject);
      request.end(data);
    });
  }

  /* The service's own name for this run of it, once it has proved itself; '' when it is not there. */
  async hello() {
    try {
      const key = fs.readFileSync(path.join(this.state, 'tray-key'), 'utf8').trim(), word = crypto.randomBytes(24).toString('hex');
      if (!key) return '';
      const answer = await this.post('/api/shell/hello', { word }, 4);
      const want = crypto.createHmac('sha256', key).update('jarvis-shell:' + word).digest(), got = Buffer.from(String(answer.proof || ''), 'hex');
      if (got.length !== want.length || !crypto.timingSafeEqual(got, want)) return '';
      this.key = key;
      return crypto.createHash('sha256').update(key).digest('hex').slice(0, 12);
    } catch { return ''; }
  }

  ask(body, seconds = 6) { return this.post('/api/shell', body, seconds, { 'X-JCC-Tray': this.key }); }
}
module.exports = { Service };
