/* The code of a pairing link stands after the #, which a browser never sends anywhere. Here it only becomes the link that opens the app. */
const code = /^#([0-9a-f]{64}\.[0-9a-f]{32})$/i.exec(location.hash)?.[1];
if (code) {
  document.getElementById('open').href = 'jarvis://pair?c=' + code;
  document.getElementById('join').hidden = document.getElementById('join-note').hidden = false;
}
