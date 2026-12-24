/* The hologram: what JARVIS looks like (window.NovaCore). No libraries, nothing from the network.

   This file is the light engine and the one set of calls the rest of the app uses. What it draws is in jcc/static/holo/,
   one file for each hologram, and only the chosen one is loaded (the choice is kept as "nv-hologram"; LIST below).

     mount(canvas) -> bool    set({state, light, badge, docked, code, calm})    voice(level 0..1)    pulse()    reveal()
     music(read | null)   read(dt) -> {bars: 32 values 0..1, level, bass, mid, high}, or null while nothing plays
     still(bool)  light(bool: use less power)  freeze(t)  portrait(canvas)  choose(id)  id  LIST  software  ok

     state   'idle' | 'listening' | 'thinking' | 'speaking' | 'offline'   (nova.js coreMood is the one place that sets it)
     badge   true: it stands in a small round place (30 to 50px)
     calm    0..1: how much of its idle motion to drop

   A hologram draws into a floating-point picture with a see-through background; the engine adds the bloom and lays it
   over the page, on night or on day. It says `nohologram` on the canvas when this computer cannot draw it. */
window.NovaCore = (() => {
  const LIST = [
    ['singularity', 'Singularity', 'A living black hole'], ['mercury', 'Mercury', 'Liquid metal'], ['architect', 'The Architect', 'Glass blocks that build themselves'],
    ['neural-eclipse', 'Neural Eclipse', 'A sphere of firing neurons'], ['seraph', 'Seraph', 'Six wings of feathers and gold'], ['leviathan', 'The Leviathan', 'A dragon that guards its fire'],
    ['event-horizon', 'Event Horizon', 'Clockwork around a black hole'], ['chronos', 'Chronos', 'An astronomical clockwork'], ['spectre', 'Spectre', 'A faceless figure of dark glass'],
    ['symphony', 'Symphony', 'Silk threads that move with sound'], ['classic', 'Classic', 'The figure made of points'],
  ].map(([id, name, line]) => ({ id, name, line }));
  /* The ones its owner made (jcc/holomaker.py): [{id: 'own-…', name, stamp, settings}]. All of them are drawn by holo/own.js, from their settings. */
  let own = (typeof PREFS === 'object' && PREFS && Array.isArray(PREFS.made) && PREFS.made) || [], trying = null;
  const PLAIN = { shape: 0, made: 0, around: 0, move: 0, hue: 250, hue2: 300, vivid: 60, glow: 40, ripple: 0, twist: 0, speed: 40 };
  const isOwn = id => id.startsWith('own-');
  const known = id => LIST.some(one => one.id === id) || own.some(one => one.id === id), FIRST = 'singularity';
  const HOME = (document.currentScript?.src || '').replace(/[^/]*$/, '') + 'holo/';
  const NEEDS = { classic: ['classic-figure.js', 'classic.js'], spectre: ['matter.js', 'spectre-figure.js', 'spectre.js'],
    mercury: ['matter.js', 'mercury.js'], architect: ['matter.js', 'architect.js'], chronos: ['matter.js', 'chronos.js'],
    'neural-eclipse': ['matter.js', 'neural-eclipse.js'], seraph: ['matter.js', 'seraph.js'],
    leviathan: ['matter.js', 'leviathan.js'], 'event-horizon': ['matter.js', 'event-horizon.js'] };                       // (matter.js: the light and materials they share)

  /* ---------- what the drawings are written with ---------- */
  const CAM = 6, LENS = CAM / 1.55, ideas = new Map();
  const COMMON = `#version 300 es
precision highp float; precision highp int;
uniform float uT,uPh,uListen,uThink,uSpeak,uDo,uDo2,uSleep,uWake,uVoice,uBass,uMid,uHigh,uBorn,uDay;
uniform vec2 uRes,uLook,uFit,uAim; uniform mat3 uRot;
const float PI=3.14159265,TAU=6.2831853,CAM=${CAM}.0;
float h1(float n){uint x=floatBitsToUint(n+0.5)*747796405u+2891336453u;x=((x>>((x>>28u)+4u))^x)*277803737u;x=(x>>22u)^x;return float(x>>8u)/16777216.0;}
float h2(vec2 p){vec3 q=fract(vec3(p.xyx)*0.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
vec3 h3(float n){return vec3(h1(n),h1(n+17.13),h1(n+41.77));}
vec3 ball(float n){float z=h1(n)*2.0-1.0,a=h1(n+7.7)*TAU,r=sqrt(max(0.0,1.0-z*z));return vec3(r*cos(a),z,r*sin(a));}
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,s,-s,c);}
float n3(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.0-2.0*f);float n=dot(i,vec3(1.0,57.0,113.0));
  #define H(o) fract(sin(mod(n+o,6151.0)*1.2717)*43758.5453)
  return mix(mix(mix(H(0.0),H(1.0),f.x),mix(H(57.0),H(58.0),f.x),f.y),mix(mix(H(113.0),H(114.0),f.x),mix(H(170.0),H(171.0),f.x),f.y),f.z);}
vec3 flow(vec3 p){return vec3(n3(p),n3(p+vec3(31.7,9.2,4.4)),n3(p+vec3(7.3,51.1,23.9)))-0.5;}
float up(float a,float b,float x){return smoothstep(a,b,x);} float dn(float a,float b,float x){return 1.0-smoothstep(a,b,x);}
`;
  const PROJ = `
vec4 projR(vec3 p){float w=CAM-p.z;return vec4(p.xy*uFit,w*1.0408-0.8163,w);} /* near 0.4, far 20 */
vec4 proj(vec3 p){return projR(uRot*p);}
float pix(float size,float w){return size*uFit.y*uRes.y*0.5/w;}
`;
  const QUAD = COMMON + `out vec2 vP; void main(){vec2 p=vec2(gl_VertexID&1,gl_VertexID>>1)*4.0-1.0;vP=p;gl_Position=vec4(p,0.999,1.0);}`;
  /* a ribbon: the drawing writes `vec3 curve(float k,int id)` and `void look(float k,int id,out vec4 c,out float px)` */
  const ribbon = body => COMMON + PROJ + `uniform float uSeg; out vec4 vC; out float vS; vec3 gP;` + body + `
void main(){float k=float(gl_VertexID/2)/uSeg,s=float(gl_VertexID%2)*2.0-1.0,e=1.0/uSeg; int id=gl_InstanceID;
  vec3 a=curve(k,id),b=curve(k<1.0?k+e:k-e,id); gP=a; float px; look(k,id,vC,px); vec4 A=proj(a),B=proj(b);
  vec2 d=(B.xy/max(B.w,0.1)-A.xy/max(A.w,0.1))*uRes*(k<1.0?1.0:-1.0); float l=length(d); vec2 n=l>0.0001?vec2(-d.y,d.x)/l:vec2(0.0);
  px*=uRes.y/1000.0; float w=max(px,1.1); vC*=min(px/w,1.0); A.xy+=n*s*w/uRes*A.w; vS=s; gl_Position=A; if(A.w<0.4) gl_Position=vec4(2.0,2.0,2.0,1.0);}`;
  const RIBBON_F = COMMON + `in vec4 vC; in float vS; out vec4 o; void main(){float a=1.0-vS*vS; o=vec4(vC.rgb*a,vC.a*a);}`;
  const DOT_F = COMMON + `in vec4 vC; out vec4 o; void main(){vec2 q=gl_PointCoord*2.0-1.0; float d=dot(q,q); if(d>1.0) discard; float a=(1.0-d); a*=a; o=vec4(vC.rgb*a,vC.a*a);}`;

  let gl, canvas = null, float16 = false, beside = null, U = {}, post = null, box = {};
  /* A program is asked for here and looked at in settle(): the graphics driver works on it beside the page. Asking sooner
     whether it worked would hold the whole page up until the driver is done, over a second on the first opening. */
  function program(vs, fs, name) {
    const p = gl.createProgram();
    for (const [kind, source] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) { const s = gl.createShader(kind); gl.shaderSource(s, source); gl.compileShader(s); gl.attachShader(p, s); gl.deleteShader(s); }
    gl.linkProgram(p);
    return { p, u: null, name };
  }
  const ready = p => !beside || gl.getProgramParameter(p.p, beside.COMPLETION_STATUS_KHR);
  function settle(p) {
    if (!gl.getProgramParameter(p.p, gl.LINK_STATUS)) throw Error(p.name + ': ' + (gl.getProgramInfoLog(p.p) || 'did not compile'));
    p.u = {};
    for (let i = gl.getProgramParameter(p.p, gl.ACTIVE_UNIFORMS); i--;) { const a = gl.getActiveUniform(p.p, i); p.u[a.name.replace('[0]', '')] = [gl.getUniformLocation(p.p, a.name), a.type]; }
  }
  function give(p, values) {
    for (const k in values) {
      const u = p.u[k]; if (!u) continue;
      const v = values[k], [at, type] = u;
      if (type === gl.FLOAT) typeof v === 'number' ? gl.uniform1f(at, v) : gl.uniform1fv(at, v);
      else if (type === gl.FLOAT_VEC2) gl.uniform2fv(at, v); else if (type === gl.FLOAT_VEC3) gl.uniform3fv(at, v); else if (type === gl.FLOAT_VEC4) gl.uniform4fv(at, v);
      else if (type === gl.FLOAT_MAT3) gl.uniformMatrix3fv(at, false, v); else gl.uniform1i(at, v);
    }
  }
  function tools() {
    const made = [], programs = [];
    const ask = (vs, fs, name) => { const p = program(vs, fs, name); programs.push(p); made.push(() => gl.deleteProgram(p.p)); return p; };
    const use = (p, v) => { gl.useProgram(p.p); give(p, U); if (v) give(p, v); };
    const depth = on => on ? gl.enable(gl.DEPTH_TEST) : gl.disable(gl.DEPTH_TEST);
    return { gl, COMMON, PROJ, QUAD, made, programs, use,
      full: (fs, name) => { const p = ask(QUAD, COMMON + 'in vec2 vP; out vec4 o;' + fs, name); return v => { use(p, v); gl.bindVertexArray(null); gl.drawArrays(gl.TRIANGLES, 0, 3); }; },
      ribbons: (body, name, fs) => { const p = ask(ribbon(body), fs ? COMMON + fs : RIBBON_F, name); return (count, seg, v, vao) => { use(p, { uSeg: seg, ...v }); gl.bindVertexArray(vao || null); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, seg * 2 + 2, count); }; },
      dots: (vs, name) => { const p = ask(COMMON + PROJ + 'out vec4 vC;' + vs, DOT_F, name); return (count, v, vao) => { use(p, v); gl.bindVertexArray(vao || null); gl.drawArrays(gl.POINTS, 0, count); }; },
      mesh: (vs, fs, name) => { const p = ask(COMMON + PROJ + vs, COMMON + PROJ + fs, name); return (count, inst, v, vao, mode) => { use(p, v); gl.bindVertexArray(vao || null); gl.drawArraysInstanced(mode ?? gl.TRIANGLES, 0, count, inst); }; },
      /* attributes: [data, size, per instance?] in order of layout location */
      vao: list => {
        const a = gl.createVertexArray(); gl.bindVertexArray(a);
        const buffers = list.map(([data, size, inst], i) => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW); gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, size, gl.FLOAT, false, 0, 0); if (inst) gl.vertexAttribDivisor(i, 1); return b; });
        gl.bindVertexArray(null); made.push(() => { buffers.forEach(b => gl.deleteBuffer(b)); gl.deleteVertexArray(a); }); return a;
      },
      solid: on => { depth(on); gl.depthMask(!!on); }, behind: on => { depth(on); gl.depthMask(false); } };
  }

  /* ---------- the picture, its bloom, and the page ---------- */
  function picture(w, h, samples) {
    const t = { w, h, f: gl.createFramebuffer() }, kind = float16 ? gl.RGBA16F : gl.RGBA8;
    gl.bindFramebuffer(gl.FRAMEBUFFER, t.f);
    if (samples) for (const [key, format, at] of [['c', kind, gl.COLOR_ATTACHMENT0], ['d', gl.DEPTH_COMPONENT24, gl.DEPTH_ATTACHMENT]]) {
      t[key] = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, t[key]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, format, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, at, gl.RENDERBUFFER, t[key]);
    } else {
      t.t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t.t); gl.texStorage2D(gl.TEXTURE_2D, 1, kind, w, h);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t.t, 0);
    }
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw Error('no picture to draw into');
    return t;
  }
  const drop = t => { if (!t) return; gl.deleteFramebuffer(t.f); if (t.t) gl.deleteTexture(t.t); if (t.c) { gl.deleteRenderbuffer(t.c); gl.deleteRenderbuffer(t.d); } };
  const dropAll = () => { [box.ms, box.a, ...(box.b || []), ...(box.c || [])].forEach(drop); box = {}; };
  function pictures(w, h) {
    if (box.w === w && box.h === h) return;
    dropAll();
    box = { w, h, ms: picture(w, h, 4), a: picture(w, h), b: [], c: [] };
    for (let i = 0, x = w, y = h; i < 5; i++) { x = Math.max(2, x >> 1); y = Math.max(2, y >> 1); box.b.push(picture(x, y)); box.c.push(picture(x, y)); }
  }
  function pass(p, to, from, v) {
    gl.bindFramebuffer(gl.FRAMEBUFFER, to ? to.f : null); gl.viewport(0, 0, to ? to.w : canvas.width, to ? to.h : canvas.height); gl.useProgram(p.p);
    from.forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t.t); });
    give(p, v); gl.bindVertexArray(null); gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  const PV = `#version 300 es
out vec2 v; void main(){vec2 p=vec2(gl_VertexID&1,gl_VertexID>>1)*2.0;v=p;gl_Position=vec4(p*2.0-1.0,0.0,1.0);}`, PF = `#version 300 es
precision highp float; in vec2 v; out vec4 o; uniform sampler2D a,b; uniform vec2 px; uniform float k; `;
  const makePost = () => ({
    down: program(PV, PF + `void main(){vec4 s=texture(a,v)*4.0;for(int i=0;i<4;i++){vec2 d=vec2(i&1,i>>1)*2.0-1.0;s+=texture(a,v+d*px);} s/=8.0; s=min(s,vec4(12.0)); if(k>0.5){float m=max(s.r,max(s.g,s.b)); s.rgb*=smoothstep(0.12,0.9,m);} o=s;}`, 'down'),
    up: program(PV, PF + `void main(){vec3 s=vec3(0.0);for(int i=0;i<8;i++){float t=float(i)*0.7853982;s+=texture(a,v+vec2(cos(t),sin(t))*px*(i%2==0?2.0:1.2)).rgb*(i%2==0?1.0:2.0);} o=vec4(texture(b,v).rgb+s/12.0,1.0);}`, 'up'),
    /* Light covers a dark page as far as it is bright (the app's own window drops light without alpha) and is turned into ink on a light one. It is gone before the edge of
       the canvas, so its square never shows. dim: not connected. code: working on code. */
    show: program(PV, PF + `uniform float day,glow,dim,code,flash;
void main(){vec4 s=max(texture(a,v),0.0); vec3 b0=texture(b,v).rgb*glow; vec2 q=abs(v-0.5); float edge=(1.0-smoothstep(0.42,0.5,max(q.x,q.y)))*(1.0-smoothstep(0.46,0.62,length(q)));
 float al=clamp(s.a,0.0,1.0); vec3 c=s.rgb*(1.0+flash*0.5)+b0*(1.0+flash*1.5);
 if(day<0.5){c/=1.0+max(c.r,max(c.g,c.b))*0.32; float m=max(c.r,max(c.g,c.b)); c=mix(c,vec3(m),smoothstep(0.75,1.5,m)*0.55); o=vec4(c,max(al,min(1.0,max(c.r,max(c.g,c.b)))));}
 else {c=s.rgb+b0*0.55; float m=max(c.r,max(c.g,c.b)),t=1.0-exp(-m*1.7); vec3 hue=c/max(m,0.001),ink=pow(hue,vec3(1.8))*vec3(0.2,0.3,0.62)+vec3(0.02,0.04,0.12); float k=clamp(t*(1.0-al),0.0,0.96); vec3 solid=min(s.rgb/max(al,0.001),1.0); o=vec4(ink*k*(1.0-al)+solid*al,1.0-(1.0-k)*(1.0-al));}
 float l=dot(o.rgb,vec3(0.3,0.55,0.15)); o.rgb=mix(o.rgb,vec3(l)*vec3(0.9,1.0,1.15),dim*0.85); o.rgb=mix(o.rgb,l*(day<0.5?vec3(0.55,1.5,1.0):vec3(0.2,1.1,0.75)),code*0.45); o*=edge*(1.0-0.45*dim);
 }`, 'show') });

  /* ---------- music: a ring of light bars on the floor around it (jcc/static/nova-music.js) ----------
     Low notes stand in front and high ones behind, the same on both sides. The half behind is drawn before the hologram. */
  const RING = `uniform float uBar[32],uAmp,uFront,uHit; const float R=1.16; vec3 lie(vec3 p){p.yz*=rot(-0.2); return p+vec3(0.0,-0.94,0.0);}
`;
  const makeRing = () => ({
    bars: program(COMMON + PROJ + RING + `out vec3 vB; void main(){int n=gl_InstanceID,j=n<32?n:63-n; float a=(float(n)+0.5)/64.0*TAU,v=uBar[j]; vec2 q=vec2(gl_VertexID&1,gl_VertexID>>1);
 float h=0.015+0.98*v*(1.0-0.3*float(j)/32.0); vec4 c=projR(lie(vec3(sin(a)*R,q.y*h,cos(a)*R))); float w=max(0.027*uFit.x/c.w,1.6/uRes.x); c.x+=(q.x*2.0-1.0)*w*c.w; vB=vec3(q.x*2.0-1.0,q.y,v); gl_Position=(cos(a)>0.0)==(uFront>0.5)?c:vec4(2.0,2.0,2.0,1.0);}`,
      COMMON + `uniform float uAmp; in vec3 vB; out vec4 o; void main(){float e=1.0-vB.x*vB.x,tip=up(0.72,1.0,vB.y); vec3 c=mix(vec3(0.30,0.48,1.0),vec3(0.62,0.80,1.0),vB.y)*(0.45+0.8*vB.z)+vec3(0.75,0.85,1.0)*tip*vB.z; float a=e*uAmp; o=vec4(c*a,a*0.35);}`, 'bars'),
    floor: program(COMMON + PROJ + RING + `out vec2 vF; void main(){vec2 q=vec2(gl_VertexID&1,gl_VertexID>>1)*2.0-1.0; vF=q*1.75; gl_Position=projR(lie(vec3(vF.x,0.0,vF.y)));}`,
      COMMON + `uniform float uAmp,uHit; in vec2 vF; out vec4 o; void main(){float r=length(vF),w=fwidth(r)*1.2+0.004,l=exp(-pow((r-1.16)/w,2.0))*0.32+exp(-pow((r-1.16)/0.06,2.0))*(0.05+0.2*uBass); float s=1.16+0.5*(1.0-uHit); l+=exp(-pow((r-s)/(w*1.5),2.0))*uHit*0.8; o=vec4(vec3(0.42,0.60,1.0)*l*uAmp*(1.0-up(1.5,1.75,r)),0.0);}`, 'floor') });
  let ring = null, tune = null, song = null, amp = 0, hit = 0, was = 0, hitAt = -1e9;
  function listen(dt, now) {
    const heardNow = tune && state === 'idle' && !still ? tune(dt) : null;
    if (heardNow) song = heardNow;
    amp += ((heardNow ? 1 : 0) - amp) * (1 - Math.exp(-dt * (heardNow ? 5 : 2.5)));
    if (amp < 0.01 && !heardNow) { amp = 0; song = null; return; }
    if (song && song.bass > 0.5 && song.bass > was + 0.06 && now - hitAt > 260) hitAt = now;
    was += ((song?.bass || 0) - was) * (1 - Math.exp(-dt * 9)); hit = Math.max(0, 1 - (now - hitAt) / 620);
    if (!ring && song) ring = makeRing();
    if (ring && !ring.ok && ready(ring.bars) && ready(ring.floor)) { settle(ring.bars); settle(ring.floor); ring.ok = true; }
  }
  /* The figure made of points draws itself: it is told of the music as if it were a voice. */
  let tapping = 0, tapped = 0, played = false;
  function tap(now) {
    tapping = 0; if (!classic || (!tune && !played)) return;
    const s = tune && state === 'idle' && !frozen && !document.hidden ? tune(Math.min(0.05, (now - tapped) / 1000)) : null; tapped = now;
    if (!!s !== played) { played = !!s; classic.set({ state: played ? 'speaking' : state }); if (!played) classic.voice(heard); }
    if (s) classic.voice(s.bass * 0.8);
    if (tune) tapping = requestAnimationFrame(tap);
  }
  const follow = () => { if (classic && !tapping) { tapped = performance.now(); tapping = requestAnimationFrame(tap); } };
  function around(front) {
    if (!ring?.ok || !song || amp < 0.01 || fitted < 90) return;
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.disable(gl.DEPTH_TEST); gl.bindVertexArray(null);
    const asp = box.w / box.h, fit = Math.min(1, asp) * LENS * 0.9, v = { ...U, uFit: [fit / asp, fit], uBar: song.bars, uAmp: amp, uFront: front ? 1 : 0, uHit: hit };
    if (!front) { gl.useProgram(ring.floor.p); give(ring.floor, v); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }
    gl.useProgram(ring.bars.p); give(ring.bars, v); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, 64);
  }

  /* ---------- time, state and the frame ---------- */
  const zero = () => ({ listen: 0, think: 0, speak: 0, do: 0, do2: 0, sleep: 0, wake: 1 });
  const TO = { idle: {}, listening: { listen: 1 }, thinking: { think: 1 }, speaking: { speak: 1 }, offline: {} };
  const REST_GAP = 110, REST_AFTER = 60000, SHARP = [1, 0.8, 0.62, 0.48, 0.36];
  let state = 'idle', light = false, lite = false, frozen = false, fixed = null, docked = false, badge = false, still = false;
  let to = zero(), at = zero(), T = 0, Ph = 0, born = 1, revealAt = 0, voice = 0, heard = 0, extra = { dim: 0, code: 0, calm: 0 }, want = { dim: 0, code: 0, calm: 0 }, look = [0, 0], lookAt = [0, 0], pulseAt = -1e9;
  let live = null, classic = null, chosen = FIRST, raf = 0, last = 0, due = false, away = 0, slow = 0, sharp = 0, seen = 0, seenAt = 0, fitted = 0;
  const quiet = now => !amp && voice < 0.01 && heard === 0 && (state === 'idle' || state === 'offline') && now - pulseAt > 1400 && born >= 1;

  /* The picture is made for the size it has on screen (the stage is scaled and moved with CSS). While it is travelling the
     picture is left as it is; it is made again when the size has held for a moment, or has outgrown it. True: still waiting. */
  function resize(now) {
    const r = canvas.getBoundingClientRect(), w0 = r.width || canvas.clientWidth || 400, h0 = r.height || canvas.clientHeight || 400;
    if (Math.abs(w0 - seen) > 0.5) { seen = w0; seenAt = now; }
    if (fitted && now - seenAt < 140 && w0 < fitted * 1.3) return Math.abs(fitted - w0) > 0.5;
    const small = w0 < 90, dpr = Math.min(window.devicePixelRatio || 1, 2), ratio = lite ? 1 : small ? Math.max(2, dpr) : Math.min(dpr * 1.25, 2);
    const size = v => Math.min(1200, Math.max(48, Math.round(v * ratio))), w = size(w0), h = size(h0);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    fitted = w0;
    return false;
  }
  function draw(now) {
    const s = live.idea, W0 = canvas.width, H0 = canvas.height, small = fitted < 90, k = small ? 1 : (s.scale || 1) * SHARP[sharp] * (lite ? 0.7 : 1);
    pictures(Math.max(2, Math.round(W0 * k)), Math.max(2, Math.round(H0 * k)));
    const W = box.w, H = box.h, asp = W / H, fit = Math.min(1, asp * (s.wide || 1)) * LENS * (s.zoom || 1) * (1 + 0.035 * amp * was) * (badge || small ? s.near || 1.08 : s.room || 0.92);
    const yaw = look[0] * (s.turn ?? 0.35) + (s.spin || 0) * Ph, pit = (s.tilt || 0) + look[1] * (s.nod ?? 0.22), cy = Math.cos(yaw), sy = Math.sin(yaw), cx = Math.cos(pit), sx = Math.sin(pit);
    /* turn about y, then tip towards the viewer about x; columns first */
    const R = new Float32Array([cy, sx * sy, -cx * sy, 0, cx, sx, sy, -sx * cy, cx * cy]);
    U = { uT: T, uPh: Ph, uListen: at.listen, uThink: at.think, uSpeak: Math.max(at.speak, amp * 0.75), uDo: at.do, uDo2: at.do2, uSleep: at.sleep, uWake: at.wake, uVoice: amp ? Math.max(voice, amp * was * 0.9) : voice, uBass: amp ? song.bass : voice * (0.55 + 0.45 * Math.sin(T * 3.1)), uMid: amp ? song.mid : voice * (0.5 + 0.5 * Math.sin(T * 7.7 + 1)), uHigh: amp ? song.high : voice * (0.5 + 0.5 * Math.sin(T * 13.3 + 2)),
      uBorn: born, uDay: light ? 1 : 0, uRes: [W, H], uLook: look, uFit: [fit / asp, fit], uRot: R, uAim: [0.72 * CAM / (fit / asp), 0.42 * CAM / fit] };
    gl.bindFramebuffer(gl.FRAMEBUFFER, box.ms.f); gl.viewport(0, 0, W, H); gl.depthMask(true); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.disable(gl.DEPTH_TEST);
    around(false); live.draw(U, live.tools); around(true);
    gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, box.ms.f); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, box.a.f); gl.blitFramebuffer(0, 0, W, H, 0, 0, W, H, gl.COLOR_BUFFER_BIT, gl.NEAREST);
    let from = box.a;
    box.b.forEach((b, i) => { pass(post.down, b, [from], { a: 0, px: [1 / from.w, 1 / from.h], k: i ? 0 : 1 }); from = b; });
    for (let i = 3; i >= 0; i--) { pass(post.up, box.c[i], [from, box.b[i]], { a: 0, b: 1, px: [1 / from.w, 1 / from.h] }); from = box.c[i]; }
    const flash = still ? 0 : Math.max(0, 1 - (now - pulseAt) / 900);
    pass(post.show, null, [box.a, from], { a: 0, b: 1, day: light ? 1 : 0, glow: ((light ? s.halo : null) ?? s.glow ?? 0.3) * (small ? 0.7 : 1), dim: extra.dim, code: extra.code, flash: flash * flash });
  }
  function frame(now) {
    raf = 0;
    if (!gl || !live || document.hidden || gl.isContextLost()) return;
    const resting = away && quiet(now);
    if (resting && now - away > REST_AFTER && !due) { last = 0; return; }
    const gap = resting ? REST_GAP : lite || (away && amp) ? 32 : 0;
    if (gap && !due && last && now - last < gap - 2) { raf = requestAnimationFrame(frame); return; }
    due = false;
    const took = (now - (last || now)) / 1000, dt = Math.min(0.05, took); last = now;
    still = frozen || fixed !== null || software();
    const ease = (v, x, rate) => still ? x : v + (x - v) * (1 - Math.exp(-dt * rate));
    if (!still) {
      // A slow computer gets a softer picture, not a jerky one, and the slower it is the sooner.
      if (dt > (gap ? gap / 1000 + 0.014 : 0.024)) { if ((slow += Math.min(10, Math.ceil((took - gap / 1000) / 0.024))) > 30 && sharp < SHARP.length - 1) { sharp++; slow = 0; } } else if (slow > 0) slow--;
      T += dt * (1 - 0.5 * extra.calm);
    }
    for (const k in at) at[k] = ease(at[k], to[k], k === 'sleep' ? 2.1 : 2.8);
    for (const k in extra) extra[k] = ease(extra[k], want[k], 3);
    const flash = Math.max(0, 1 - (now - pulseAt) / 900);
    if (!still) Ph += dt * (1 + at.think * 1.6 + flash * 2.5) * (1 - 0.5 * extra.calm);
    // Speaking with no sound to follow (a muted voice), it still moves a little.
    voice = ease(voice, Math.max(heard, state === 'speaking' && !still ? 0.16 + 0.12 * Math.sin(T * 9.1) * Math.sin(T * 5.3) : 0), 18);
    listen(dt, now);
    for (const i of [0, 1]) look[i] = ease(look[i], lookAt[i] * (docked ? 0.5 : 1), 3.2);
    born = still ? 1 : Math.min(1, (now - revealAt) / 500);
    const held = fixed === null ? null : [T, Ph]; if (held) { T = fixed; Ph = fixed; }
    let waiting = false;
    try { waiting = resize(now); draw(now); } catch (error) { fail(error); return; }
    if (held) [T, Ph] = held;
    if (!still || waiting) raf = requestAnimationFrame(frame);
  }
  function wake() { if (!raf && gl && live && !document.hidden) { last = 0; raf = requestAnimationFrame(frame); } }
  let weak;
  function software() {
    if (weak !== undefined) return weak;
    if (gl === undefined) return false;                              // (not known before it is mounted)
    if (!gl) return true;
    try { const info = gl.getExtension('WEBGL_debug_renderer_info'), name = info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : ''; return weak = /swiftshader|llvmpipe|software|basic render/i.test(name); } catch { return weak = false; }
  }

  /* ---------- which one ---------- */
  let failed = false;
  function fail(error) { failed = true; console.warn('hologram', error); cancelAnimationFrame(raf); raf = 0; live = null; canvas?.dispatchEvent(new Event('nohologram')); }
  const loading = new Map();
  const load = file => loading.get(file) || loading.set(file, new Promise((yes, no) => {
    const s = document.createElement('script'); s.src = HOME + file; s.onload = yes; s.onerror = () => { loading.delete(file); s.remove(); no(Error(file + ' did not load')); }; document.head.append(s);
  })).get(file);
  let turn = 0, first = performance.now();
  /* Its file, then its programs (the driver works on those beside the page); the one on screen stays until it is ready. */
  async function start(id) {
    const mine = ++turn;
    try {
      for (const file of isOwn(id) ? ['matter.js', 'own.js'] : NEEDS[id] || [id + '.js']) await load(file);
      if (mine !== turn || !gl) return;
      if (isOwn(id) && live && isOwn(live.id)) { live.id = id; said(); wake(); return; }       // (the same drawing: only its settings differ)
      if (id !== 'classic' && software()) throw Error('this computer has no graphics driver for it');   // (its still picture stands there)
      if (id === 'classic') {
        leave(); classic = window.HoloClassic;
        classic.mount(canvas, gl, { state, light, badge, docked, code: !!want.code, calm: want.calm, lite, frozen });
        played = false; said(); if (tune) follow(); return;
      }
      const idea = ideas.get(isOwn(id) ? 'own' : id), t = tools(), next = { id, idea, tools: t, draw: idea.make(t) };
      post = post || makePost();
      const all = [...t.programs, ...Object.values(post)], began = performance.now();
      while (!all.every(ready) && performance.now() - began < 20000) { await new Promise(done => setTimeout(done, 16)); if (mine !== turn || gl.isContextLost()) { t.made.forEach(undo => undo()); return; } }
      for (const p of all) if (!p.u) settle(p);
      leave(); live = next; sharp = slow = 0; fitted = 0; due = true;
      revealAt = first ? -1e9 : performance.now();       // (the first one takes the place of its picture, and does not form again)
      first = 0;
      said(); wake();
    } catch (error) { if (mine === turn) fail(error); }
  }
  function said() { failed = false; canvas.dispatchEvent(new Event('hologram')); }
  function leave() {
    cancelAnimationFrame(raf); raf = 0;
    if (live) { live.tools.made.forEach(undo => undo()); live = null; }
    if (classic) { classic.leave(); classic = null; fitted = 0; }
  }
  const kept = () => { let id = ''; try { id = (typeof PREFS === 'object' && PREFS && PREFS['nv-hologram']) || localStorage.getItem('nv-hologram') || ''; } catch {} return known(id) ? id : FIRST; };
  const still_at = (id, day) => { const mine = own.find(one => one.id === id); return HOME + id + (day ? '-day' : '') + '.webp' + (mine ? '?' + mine.stamp : ''); };
  const pictureOf = new Map();
  const still_ = (id, day) => { const name = still_at(id, day); if (!pictureOf.has(name)) pictureOf.set(name, new Promise((yes, no) => { const i = new Image(); i.onload = () => yes(i); i.onerror = no; i.src = still_at(id, day); })); return pictureOf.get(name); };
  chosen = kept();

  return {
    LIST, add: idea => ideas.set(idea.id, idea), get id() { return chosen; }, picture: still_at,
    get all() { return [...LIST, ...own.map(one => ({ id: one.id, name: one.name, line: 'Made by you', own: true }))]; }, get own() { return own; },
    /* What holo/own.js draws now: the settings being tried out, or those of the chosen one. */
    get recipe() { return trying || own.find(one => one.id === chosen)?.settings || PLAIN; },
    /* Settings to look at while they are being chosen (nova-maker.js); null: back to the chosen hologram. Nothing is kept. */
    try(settings) {
      const before = !!trying; trying = settings ? { ...PLAIN, ...settings } : null; if (!gl) return;
      if (!!trying !== before) start(trying ? 'own-new' : chosen);
      due = true; wake();
    },
    /* The holograms its owner has now (after one was saved, renamed or deleted, in this window or another). */
    keep(list) {
      const was = own.find(one => one.id === chosen)?.stamp; own = Array.isArray(list) ? list : []; let now = ''; try { now = localStorage.getItem('nv-hologram') || ''; } catch {}
      if (known(now)) this.choose(now); else if (!known(chosen)) this.choose(FIRST);
      if (gl && !trying && was !== own.find(one => one.id === chosen)?.stamp) said();              // (the same one, changed: its still pictures are new)
      due = true; wake();
    },
    /* Its picture as it stands there now, by night and by day, for the places that show a still one. */
    photo(size = 360) {
      if (!live) return null; const kept = [T, state, born, light, at, voice, extra, pulseAt], out = {};
      at = zero(); born = 1; voice = 0; extra = { dim: 0, code: 0, calm: 0 }; pulseAt = -1e9;
      for (const day of [false, true]) { light = day; draw(performance.now()); const c = document.createElement('canvas'); c.width = c.height = size; const g = c.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(canvas, 0, 0, size, size); out[day ? 'day' : 'night'] = c.toDataURL('image/webp', 0.86); }
      [T, state, born, light, at, voice, extra, pulseAt] = kept; draw(performance.now()); return out;
    },
    /* The first use of the graphics driver can take a second, and holds up whoever asks. A worker asks first, so the page does not wait. */
    warm() {
      return new Promise(done => {
        let worker, address = ''; const over = () => { clearTimeout(late); worker?.terminate(); if (address) URL.revokeObjectURL(address); done(); }, late = setTimeout(over, 3000);
        try {
          address = URL.createObjectURL(new Blob(["let g=null;try{g=new OffscreenCanvas(8,8).getContext('webgl2',{powerPreference:'high-performance'});g&&g.getExtension('WEBGL_debug_renderer_info')}catch{}postMessage(!!g)"], { type: 'text/javascript' }));
          worker = new Worker(address); worker.onmessage = worker.onerror = over;
        } catch { over(); }
      });
    },
    mount(target) {
      canvas = target;
      gl = canvas.getContext('webgl2', { alpha: true, antialias: false, premultipliedAlpha: true, powerPreference: 'high-performance' });
      if (!gl) return false;
      const prepare = () => { float16 = !!(gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float')); gl.getExtension('OES_texture_float_linear'); beside = gl.getExtension('KHR_parallel_shader_compile'); };
      prepare();
      canvas.addEventListener('webglcontextlost', event => { event.preventDefault(); cancelAnimationFrame(raf); raf = 0; });
      canvas.addEventListener('webglcontextrestored', () => { prepare(); live = null; post = null; ring = null; box = {}; if (classic) { classic.leave(); classic = null; } start(chosen); });
      document.addEventListener('visibilitychange', wake);
      window.addEventListener('resize', () => { due = true; wake(); });
      window.addEventListener('pointermove', event => {
        lookAt = [event.clientX / innerWidth * 2 - 1, event.clientY / innerHeight * 2 - 1];
        if (away) away = performance.now();
        if (!frozen) wake();
      }, { passive: true });
      away = document.hasFocus() ? 0 : performance.now();
      window.addEventListener('blur', () => { away = performance.now(); });
      window.addEventListener('focus', () => { away = 0; wake(); });
      // Chosen in another of JARVIS's windows: the Chat bar and the capsule stay open, hidden, and follow at once.
      window.addEventListener('storage', event => { if (event.key === 'nv-hologram' && event.newValue) this.choose(event.newValue); });
      start(chosen);
      return true;
    },
    /* Another hologram, at once and in this window; the caller keeps the choice. */
    choose(id) { if (!known(id) || id === chosen) return; chosen = id; if (gl && !trying) start(id); },
    set(options) {
      if (options.state !== undefined) { state = TO[options.state] ? options.state : 'idle'; to = { ...zero(), ...TO[state] }; want.dim = state === 'offline' ? 1 : 0; }
      if (options.light !== undefined) light = !!options.light;
      if (options.docked !== undefined) docked = !!options.docked;
      if (options.badge !== undefined) badge = !!options.badge;
      if (options.code !== undefined) want.code = options.code ? 1 : 0;
      if (options.calm !== undefined) want.calm = Math.max(0, Math.min(1, +options.calm || 0));
      classic?.set(played && options.state === 'idle' ? { ...options, state: 'speaking' } : options); due = true; wake();
    },
    pulse() { pulseAt = performance.now(); classic?.pulse(); wake(); },
    reveal() { revealAt = performance.now(); classic?.reveal(); due = true; wake(); },
    freeze(t) { fixed = t === null || t === undefined ? null : +t; classic?.freeze(t); due = true; wake(); },
    light(value) { lite = !!value; fitted = 0; classic?.light(value); due = true; wake(); },
    music(read) { tune = read || null; follow(); wake(); },
    voice(value) { heard = Math.max(0, Math.min(1, value || 0)); classic?.voice(value); wake(); },
    still(value) { frozen = !!value; classic?.still(value); due = true; wake(); },
    get software() { return software(); },
    /* A still picture of it in a small canvas (by the name, the account, the overview of Projects). */
    async portrait(target) {
      const id = chosen, day = light;
      try {
        const i = await still_(id, day); if (id !== chosen || day !== light) return;
        const wide = target.getBoundingClientRect().width || target.width / 2, S = Math.round(wide * Math.max(1, Math.min(window.devicePixelRatio || 1, 2)));
        target.width = target.height = S; const g = target.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(i, 0, 0, S, S);
        target.style.filter = id === 'spectre' && !day ? 'brightness(2.4)' : '';       // (dark glass: as small as a coin it is lost on a dark page)
      } catch {}
    },
    /* How strongly it bends the light behind it: the radius of its Einstein ring, in halves of its picture (nova-space.js). */
    get pull() { return live?.idea.pull || 0; },
    get shown() { return classic ? 'classic' : live ? live.id : ''; },
    get state() { return state; }, get running() { return !!(live || classic); }, get ok() { return gl !== null && !failed; }, get sharpness() { return SHARP[sharp]; },
  };
})();
