/* In a narrow window nothing that is pressed lies under something else. The layout itself was looked at in screenshots;
   this keeps the rules it rests on. */
const test = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path');
const css = name => fs.readFileSync(path.join(__dirname, '../jcc/static', name), 'utf8');

test('a question in Talk leaves the Mute, Stop, Type and End buttons free, and keeps its own answers in sight', () => {
  const at = css('nova.css').split('/* A question in Talk:')[1]; assert.ok(at);
  assert.match(at, /#nv-captions \{ flex: 1 0 auto;/);                 // (the words and the buttons do not give way: the card does)
  assert.match(at, /\.composer-wrap > \.nv-asks \{ flex: 0 1 auto; min-height: 0; \}/);
  assert.match(at, /:is\(\.nv-next-detail, \.nv-next-more\) \{ flex: 0 1 auto;[^}]*overflow-y: auto; \}/);
});

test('a question can be answered while the camera fills the window behind it', () => {
  assert.match(css('nova-camera.css'), /body\.nv-cam-up main\.center :is\([^)]*\.nv-asks[^)]*\)\{pointer-events:auto\}/);
});

test('a panel in a narrow window is never taller than the room it has, so Send on an email stays in reach', () => {
  assert.match(css('nova-cards.css'), /\.narrow \.nv-pull:is\(:not\(\.big\),:has\(\.nv-card-mail\)\)\{max-height:100%\}/);
});
