/* The space around the hologram, on the home screen and in Talk (window.NovaSpace): a field of stars that drifts slowly,
   behind everything else.

   The stars have the spread of brightness and the colours of a real field, and stand at different depths. Light passing a
   hologram that has a pull (`pull` in jcc/static/holo/*.js: the radius of its Einstein ring, in halves of its picture)
   is bent as gravity bends it: each star is seen twice, moved outwards and drawn out into an arc round the hole. By day
   it is the same sky as an observatory keeps it on glass: dark stars on a light plate.

     NovaSpace.wave()   one ripple runs out from the hologram through the stars (a message was sent)

   One instanced drawing of a few thousand small stars; nothing is drawn while it cannot be seen. */
window.NovaSpace = (() => {
  'use strict';
  const body = document.body, root = document.documentElement, none = { wave() {}, set() {}, freeze() {} };
  if (body.classList.contains('nv-mini') || new URLSearchParams(location.search).has('mini')) return none;
  const canvas = document.createElement('canvas'); canvas.id = 'nv-space'; canvas.setAttribute('aria-hidden', 'true');
  body.prepend(canvas);
  const MOST = 11000, PARTS = 8, VERTS = PARTS * 2 + 2, WIDE = 1.16;
  let gl = null, stars = null, dust = null, U = {}, D = {}, raf = 0, last = 0, T = 0, waveAt = -1e9, pull = 0, look = [0, 0], aim = [0, 0], shown = false, fixed = null, quick = 0, away = 0;

  let seed = 20231; const rnd = () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  /* x, y: where (-1..1 over the longer side of the window), z: depth, f: brightness; then its colour */
  function field(N, glow) {
    const data = new Float32Array(MOST * 7);
    for (let i = 0; i < MOST; i++) {
      let x = rnd() * 2 - 1, y = rnd() * 2 - 1;
      const inside = rnd() < 0.62; for (let n = 0; inside && n < 24 && rnd() * 150 > glow[Math.floor((y + 1) / 2 * N) * N + Math.floor((x + 1) / 2 * N)]; n++) { x = rnd() * 2 - 1; y = rnd() * 2 - 1; }     // (most of them stand where the galaxy glows, and not behind its dust)
      const f = Math.min(1, (inside ? 0.036 : 0.05) * Math.pow(1 - rnd() * 0.9996, inside ? -0.5 : -0.62)), warm = rnd(), c = warm < 0.62 ? [0.93, 0.95, 1] : warm < 0.8 ? [0.76, 0.85, 1] : warm < 0.93 ? [1, 0.93, 0.83] : [1, 0.82, 0.66];
      data.set([x, y, 0.35 + 0.65 * Math.pow(f, 0.4) * (0.6 + 0.4 * rnd()), f, ...c], i * 7);
    }
    return data;
  }
  const STAR_V = `#version 300 es
precision highp float; layout(location=0) in vec4 aStar; layout(location=1) in vec3 aHue;
uniform vec2 uWin,uHole,uMove; uniform float uDot,uE,uFar,uWave,uWaveK,uSecond; out vec2 vQ; out vec4 vC; flat out float vCore;
void main(){float half_=max(uWin.x,uWin.y)*0.5*${WIDE}; vec2 p=aStar.xy*half_+uMove*aStar.z-uHole; float b=max(length(p),0.5); vec2 n=p/b;
  if(uWave>=0.0){float d=(b-uWave)/70.0; b+=(13.0*exp(-d*d))*uWaveK*aStar.z;}
  float f=aStar.w,s=sqrt(b*b+4.0*uE*uE),t=(uSecond>0.5?0.5*(b-s):0.5*(b+s)),far=abs(t);   /* the two pictures of it */
  float drawn=uE>0.0?min(far/b,26.0):1.0,bright=uE>0.0?min(1.0,0.35+0.65*abs(t*t/(b*s))):1.0; if(uSecond>0.5) bright*=0.75*smoothstep(0.0,0.6,far/max(uE,1.0));
  float core=max(0.5+0.75*pow(f,0.45),0.62*uDot),halo=f>0.4?3.6:0.0,wide=core*2.6+halo*2.4;
  float k=float(gl_VertexID/2)/${PARTS}.0*2.0-1.0,side=float(gl_VertexID%2)*2.0-1.0;
  float len=core*2.6*drawn+halo*2.4,turn=k*len/max(far,1.0),r=t+side*wide*sign(t); vec2 m=vec2(-n.y,n.x),at=drawn>1.02?(n*cos(turn)+m*sin(turn))*r:n*r+m*k*len;
  vQ=vec2(k*len/(core*drawn),side*wide/core); vCore=core; float fade=1.0/pow(drawn,0.35); vC=vec4(aHue,f*bright*fade);
  vec2 c=(uHole+at)/uWin*2.0; gl_Position=vec4(c.x,-c.y,0.0,1.0); if(uSecond>0.5&&(uE<=0.0||far<uE*0.35)) gl_Position=vec4(2.0,2.0,2.0,1.0);}`;
  const STAR_F = `#version 300 es
precision highp float; in vec2 vQ; in vec4 vC; flat in float vCore; uniform float uDay,uShow; out vec4 o;
void main(){float d=dot(vQ,vQ),l=exp(-d*0.95)*vC.a; if(vC.a>0.3) l+=vC.a*0.05*exp(-sqrt(d)*vCore*0.55); l*=uShow;
  o=uDay>0.5?vec4(vec3(0.05,0.055,0.075)*l*0.74,l*0.74):vec4(vC.rgb*l*1.25,0.0);}`;
  const DUST_V = `#version 300 es
out vec2 v; void main(){vec2 p=vec2(gl_VertexID&1,gl_VertexID>>1)*2.0; v=p; gl_Position=vec4(p*2.0-1.0,0.0,1.0);}`;
  const DUST_F = `#version 300 es
precision highp float; in vec2 v; uniform sampler2D uDust; uniform vec2 uWin,uMove,uHole; uniform float uE,uDay,uShow; out vec4 o;
float h(vec2 p){vec3 q=fract(vec3(p.xyx)*0.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
void main(){vec2 p=(vec2(v.x,1.0-v.y)-0.5)*uWin,d=p-uHole; float r=max(length(d),1.0); d*=max(0.0,1.0-uE*uE/(r*r)); vec2 q=(uHole+d-uMove*0.3)/(max(uWin.x,uWin.y)*${WIDE})+0.5;
  float l=texture(uDust,q).r*uShow; vec3 c=mix(vec3(0.66,0.78,1.0),vec3(1.0,0.95,0.89),smoothstep(0.1,0.8,l)); float g=(h(gl_FragCoord.xy)+h(gl_FragCoord.yx+31.0)-1.0)/255.0; l=l*l*0.55+l*0.45;
  o=uDay>0.5?vec4(vec3(0.24,0.25,0.29),1.0)*max(l*0.10+g,0.0):vec4(max(c*l*0.125+g,0.0),0.0);}`;
  /* The light of the stars too far away to see one by one: a band across the sky, cut by lanes of dust. Smooth noise, made
     once, a few rows at a time so that nothing waits for it. */
  async function cloud() {
    const N = 512, grid = new Float32Array(4096).map(rnd), at = (x, y) => grid[((y & 63) << 6) + (x & 63)], soft = t => t * t * (3 - 2 * t), out = new Uint8Array(N * N);
    const noise = (x, y) => { const i = Math.floor(x), j = Math.floor(y), u = soft(x - i), v = soft(y - j); return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v; };
    const many = (x, y, n) => { let sum = 0, a = 0.5; for (let i = 0; i < n; i++) { sum += a * noise(x, y); const t = x * 1.62 + y * 1.18; y = y * 1.62 - x * 1.18 + 7.3; x = t; a *= 0.55; } return sum; };
    for (let j = 0; j < N; j++) {
      for (let i = 0; i < N; i++) {
        const x = i / N * 2 - 1, y = j / N * 2 - 1, along = x * 0.89 + y * 0.46, wx = many(x * 2 + 9, y * 2, 3) - 0.45, wy = many(x * 2, y * 2 + 5, 3) - 0.45, off = x * 0.46 - y * 0.89 + wx * 0.2;
        const glow = Math.exp(-off * off * 11) * 0.62 + Math.exp(-off * off * 60) * 0.5, grain = many(x * 9 + wx * 3, y * 9 + wy * 3, 5);
        const lane = many(along * 3.2 + wx * 2.6 + 3, off * 8.5 + wy * 2.6 + 5, 6), dark = Math.exp(-off * off * 26) * soft(Math.max(0, Math.min(1, (lane - 0.44) * 5.5)));
        out[j * N + i] = Math.max(0, Math.min(255, 255 * glow * (0.35 + 0.9 * grain) * (1 - 0.86 * dark)));
      }
      if (j % 32 === 31) await new Promise(done => setTimeout(done));
    }
    return [N, N, out];
  }
  function build(vs, fs) {
    const p = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) { const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(p, s); }
    gl.linkProgram(p); return p;
  }
  const names = p => { const u = {}; for (let i = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i--;) { const a = gl.getActiveUniform(p, i); u[a.name] = gl.getUniformLocation(p, a.name); } return u; };
  async function prepare() {
    gl = canvas.getContext('webgl2', { alpha: false, antialias: false, depth: false, powerPreference: 'high-performance' });
    if (!gl) return false;
    const beside = gl.getExtension('KHR_parallel_shader_compile'), a = build(STAR_V, STAR_F), b = build(DUST_V, DUST_F);
    while (beside && ![a, b].every(p => gl.getProgramParameter(p, beside.COMPLETION_STATUS_KHR))) await new Promise(done => setTimeout(done, 16));
    for (const p of [a, b]) if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { console.warn('space', gl.getProgramInfoLog(p)); gl = null; return false; }
    seed = 20231; stars = a; dust = b; U = names(a); D = names(b);
    const [w, h, picture] = await cloud(); if (!gl || gl.isContextLost()) return false;
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, field(w, picture), gl.STATIC_DRAW);
    for (const [i, size, from] of [[0, 4, 0], [1, 3, 16]]) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, size, gl.FLOAT, false, 28, from); gl.vertexAttribDivisor(i, 1); }
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, w, h, 0, gl.RED, gl.UNSIGNED_BYTE, picture);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.MIRRORED_REPEAT], [gl.TEXTURE_WRAP_T, gl.MIRRORED_REPEAT]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    return true;
  }
  const still = () => fixed !== null || body.classList.contains('orb-still') || body.classList.contains('quiet') || !!window.NovaCore?.software || matchMedia('(prefers-reduced-motion: reduce)').matches;
  let wide = 0, high = 0, came = 0;
  function draw(now) {
    const dot = Math.min(window.devicePixelRatio || 1, 2), w = innerWidth, h = innerHeight, W = Math.round(w * dot), H = Math.round(h * dot);
    if (wide !== W || high !== H) { canvas.width = wide = W; canvas.height = high = H; }
    const place = document.querySelector('#nv-stage canvas')?.getBoundingClientRect(), size = place ? place.width / 2 : 0;
    const hole = place ? [place.left + size - w / 2, place.top + place.height / 2 - h / 2] : [0, 0], t = fixed ?? T, since = (now - waveAt) / 1000;
    const move = [46 * Math.sin(t * 0.021) - look[0] * 9, 30 * Math.sin(t * 0.0157 + 1) - look[1] * 7], day = root.dataset.theme === 'light' ? 1 : 0, show = still() ? 1 : Math.min(1, (now - came) / 900);
    gl.viewport(0, 0, W, H); gl.clearColor(...(day ? [243, 243, 241] : [6, 6, 8]).map(v => v / 255), 1);          // (--space in nova.css)
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(dust);
    gl.uniform2f(D.uWin, w, h); gl.uniform2fv(D.uMove, move); gl.uniform2fv(D.uHole, hole); gl.uniform1f(D.uE, pull * size); gl.uniform1f(D.uDay, day); gl.uniform1f(D.uShow, show); gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.useProgram(stars);
    gl.uniform2f(U.uWin, w, h); gl.uniform2fv(U.uHole, hole); gl.uniform2fv(U.uMove, move); gl.uniform1f(U.uDot, 1 / dot); gl.uniform1f(U.uE, pull * size); gl.uniform1f(U.uDay, day); gl.uniform1f(U.uShow, show);
    const running = since < 1.7 && !still(); gl.uniform1f(U.uWave, running ? size * 0.4 + since * 900 : -1); gl.uniform1f(U.uWaveK, running ? Math.max(0, 1 - since / 1.7) : 0);
    const count = Math.min(MOST, Math.round(Math.max(w, h) ** 2 / (body.classList.contains('nv-lite') ? 700 : 240)));
    gl.uniform1f(U.uSecond, 0); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, VERTS, count);
    if (pull) { gl.uniform1f(U.uSecond, 1); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, VERTS, count); }
    return running || show < 1;
  }
  function frame(now) {
    raf = 0;
    if (!gl || !shown || document.hidden || gl.isContextLost()) return;
    const rests = away && now - away > 60000;
    /* The drift is slower than a dot of the screen in a frame: half the frames show it as smoothly. */
    if (now < quick || now - last > 30 || !last) {
      const dt = last ? Math.min(0.06, (now - last) / 1000) : 0; last = now;
      if (!still()) { T += dt; for (const i of [0, 1]) look[i] += (aim[i] - look[i]) * (1 - Math.exp(-dt * 2.6)); }
      const wanted = window.NovaCore?.pull || 0; pull = still() ? wanted : pull + (wanted - pull) * (1 - Math.exp(-dt * 4));
      if (draw(now) || Math.abs(aim[0] - look[0]) + Math.abs(aim[1] - look[1]) > 0.02 || Math.abs(wanted - pull) > 0.01) quick = Math.max(quick, now + 60);
    }
    if (!(still() && now > quick) && !rests) raf = requestAnimationFrame(frame);
  }
  const wake = (soon = 0) => { quick = Math.max(quick, performance.now() + soon); if (!raf && gl && shown && !document.hidden) { last = 0; raf = requestAnimationFrame(frame); } };
  function seen() {
    const on = (body.classList.contains('nv-home') || body.classList.contains('nv-voice')) && !body.classList.contains('nv-projects') && !body.classList.contains('nv-gallery-on');
    if (on !== shown) { shown = on; if (on) { wake(1200); } }
    else if (on) wake(1000);                                              // (the hologram is on its way to another place: the bend goes with it)
  }
  canvas.addEventListener('webglcontextlost', event => { event.preventDefault(); gl = null; cancelAnimationFrame(raf); raf = 0; });
  canvas.addEventListener('webglcontextrestored', () => { void prepare().then(ok => ok && wake(500)); });
  new MutationObserver(seen).observe(body, { attributes: true, attributeFilter: ['class'] });
  new MutationObserver(() => wake(300)).observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  addEventListener('resize', () => wake(400)); document.addEventListener('visibilitychange', () => wake());
  addEventListener('pointermove', event => { aim = [event.clientX / innerWidth * 2 - 1, event.clientY / innerHeight * 2 - 1]; if (away) away = performance.now(); wake(); }, { passive: true });
  addEventListener('blur', () => { away = performance.now(); }); addEventListener('focus', () => { away = 0; wake(); });
  return {
    async start() { if (gl || !await prepare()) return; came = performance.now(); seen(); canvas.classList.add('on'); wake(1000); },
    wave() { waveAt = performance.now(); wake(1800); },
    freeze(t) { fixed = t === null || t === undefined ? null : +t; wake(200); },
    get stats() { return { shown, running: !!raf, pull, count: Math.min(MOST, Math.round(Math.max(innerWidth, innerHeight) ** 2 / 240)) }; },
  };
})();
