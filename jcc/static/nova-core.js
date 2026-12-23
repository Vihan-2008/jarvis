/* HOLO presence: a person made of light, drawn on the GPU as one cloud of points. No libraries, no network.
   Hologram 2300 presence for JARVIS (window.NovaCore). It keeps every call the earlier particle sphere had, and adds a few:

     mount(canvas) -> bool                       set({energy, light, docked, code})      (as NovaCore)
     pulse()   voice(level 0..1)   light(bool)   still(bool)   software   ok              (as NovaCore)
     set({state})   'idle' | 'listening' | 'thinking' | 'speaking' | 'offline'            (new; without it the state is guessed from
                    energy, which is only a fallback: in the app nova.js coreMood() must be the one place that sets state)
     set({badge})   true: frame the head only, for a 40px slot                            (new)
     set({calm})    0..1: how much ambient motion to drop (typing, "Calm" setting)        (new)
     reveal()       play the bottom-to-top projection once                                (new)
     freeze(t)      draw one fixed moment (screenshots, reduced motion)                   (new)

   The figure here is a stand-in built from a signed distance field. In the app it is replaced by a baked file of
   points taken from a generated 3D bust (same layout: position, normal, seed, kind), see the spec. */
window.NovaCore = window.HoloPresence = (() => {
  const VERT = `
precision highp float;
attribute vec3 aPos;
attribute vec3 aNrm;
attribute vec2 aMeta;
uniform mediump float uLight;
uniform float uGlow;
uniform float uTime,uVoice,uListen,uThink,uSpeak,uCode,uReveal,uSize,uPulse,uGlitch,uGlitchY,uZoom,uOff,uCalm,uFlick,uAspect;
uniform vec2 uTilt;
uniform float uFace;   /* how far the figure's face sits below the stand-in's (the baked bust has a larger head) */
uniform vec3 uColA,uColB,uFrA,uFrB;
varying vec3 vCol;
varying float vA;
varying float vG;
vec3 ry(vec3 v,float a){float c=cos(a),s=sin(a);return vec3(c*v.x+s*v.z,v.y,-s*v.x+c*v.z);}
vec3 rx(vec3 v,float a){float c=cos(a),s=sin(a);return vec3(v.x,c*v.y-s*v.z,s*v.y+c*v.z);}
vec3 rz(vec3 v,float a){float c=cos(a),s=sin(a);return vec3(c*v.x-s*v.y,s*v.x+c*v.y,v.z);}
float hash(float n){return fract(sin(n*91.345)*43758.5453);}
void main(){
  float seed=aMeta.x,kind=aMeta.y,t=uTime,live=1.0-uCalm*0.7;
  vec3 p=aPos,n=aNrm,col=uColA;
  float a=1.0,size=1.0,restY=aPos.y,h=hash(seed);
  if(kind<1.5){
    /* ---- the figure: 0 = surface fill, 1 = contour slices ---- */
    float chest=1.0-smoothstep(-0.75,-0.25,p.y);
    p.z+=chest*0.014*sin(t*1.2)*live; p.y+=chest*0.006*sin(t*1.2)*live;
    /* the jaw drops with the voice */
    float fy=p.y-uFace;
    float mouth=(1.0-smoothstep(0.09,0.2,abs(p.x)))*smoothstep(0.18,0.3,p.z)*(1.0-smoothstep(0.12,0.15,fy))*smoothstep(-0.15,-0.03,fy);
    p.y-=mouth*uVoice*0.05;
    /* the head turns on the neck: toward the pointer, up and aside when thinking, cocked when listening */
    float hw=smoothstep(-0.34,0.02,p.y-uFace);
    vec3 piv=vec3(0.0,-0.1+uFace,-0.08);
    float yaw=uTilt.x*0.5+0.11*sin(t*0.31)*live-uThink*0.1;
    float pitch=uTilt.y*0.28+0.035*sin(t*0.23+1.3)*live-uThink*0.06+uListen*0.07+uSpeak*0.03*sin(t*2.1);
    float roll=uListen*0.1+0.02*sin(t*0.19)*live;
    vec3 q=p-piv; q=rz(rx(ry(q,yaw*hw),pitch*hw),roll*hw); p=q+piv;
    n=rz(rx(ry(n,yaw*hw),pitch*hw),roll*hw);
    /* thinking: part of the surface lifts off and streams away */
    float lift=uThink*step(0.86,h)*(0.03+0.14*fract(t*0.4+h*7.0));
    p+=n*lift; a*=1.0-uThink*step(0.86,h)*fract(t*0.4+h*7.0)*0.8;
    p+=n*uVoice*0.012*sin(seed*311.0+t*17.0);
    /* a slice of the picture slips sideways for a moment */
    p.x+=uGlitch*0.07*(1.0-smoothstep(0.0,0.07,abs(restY-uGlitchY)));
    /* the body sways a little */
    float sway=0.16*sin(t*0.2)*live+uTilt.x*0.22;
    p=ry(p,sway); n=ry(n,sway);
    n=normalize(n);float ndv=min(abs(n.z),1.0),rim=pow(max(1.0-ndv,0.0),1.6);
    float facing=mix(0.3,1.0,smoothstep(-0.2,0.25,n.z));
    /* a soft key light from above and to the left, so the brow, nose, lips and jaw read on the face, not only the outline */
    // The head is lit from above so brows, eyes, nose and lips read; upright face slices (kind 1.25) are kept faint.
    float key=max(dot(n,normalize(vec3(-0.2,0.8,0.45))),0.0);float hd=smoothstep(-0.2,0.0,aPos.y-uFace);float shade=smoothstep(-0.45,0.55,n.y)*smoothstep(0.0,0.5,n.z);float up=step(1.1,kind);
    a*=(kind<0.5?mix(0.5,1.1,hd):mix(1.25,0.8,hd))*(mix(0.42,0.1,hd)+1.0*rim+mix(0.75*key*key,1.25*shade*shade,hd))*facing*(1.0+uSpeak*0.35+uVoice*0.5);a*=1.0-up*0.65;
    col=mix(uColA,uColB,rim*0.75);
    col=mix(col,n.x>0.0?uFrA:uFrB,rim*rim*0.55*smoothstep(0.15,0.6,abs(n.x)));
    /* coding: the slices are written as dashed lines of text */
    float ang=atan(aPos.x,aPos.z),slice=floor(aPos.y/0.03);
    float dash=step(0.36,fract(ang*2.3+slice*5.37+t*0.12));
    a*=kind<0.5?mix(1.0,0.35,uCode):mix(1.0,dash*1.25,uCode);
    /* scan bands travel up the figure; faster and more of them while thinking */
    float sy=-1.3+fract(t*0.13)*2.7,band=exp(-pow((restY-sy)/0.05,2.0));
    float ty=-1.3+fract(t*0.9+0.4)*2.7,band2=exp(-pow((restY-ty)/0.035,2.0))*uThink;
    a*=1.0+band*1.15*live+band2*1.2; size*=1.0+band*0.35+band2*0.6;
    /* the bottom dissolves into the beam */
    float fade=smoothstep(-1.2,-0.72,restY);
    a*=mix(0.12,1.0,fade); p.y-=(1.0-fade)*h*0.12*(0.5+0.5*sin(t*0.9+h*6.0));
    /* offline: grey, thin, half the points missing */
    a*=mix(1.35,1.1*step(0.2,h),uOff);
    size*=kind<0.5?0.8:1.0;
  } else if(kind<2.5){
    /* ---- the emitter: rings of points turning on the floor ---- */
    float r=length(aPos.xz),ang=atan(aPos.z,aPos.x)+t*(0.25+h*0.2)*(hash(r)>0.5?1.0:-1.0)*live;
    p=vec3(cos(ang)*r,-1.24,sin(ang)*r);
    float arc=step(0.3,fract(ang*1.2732+r*9.0));
    a=0.55*arc*(0.6+0.4*uPulse)*(1.0-uOff*0.6); col=mix(uColA,uColB,0.35); size=0.8;
  } else if(kind<3.5){
    /* ---- motes rising in the beam ---- */
    float f=fract(aPos.y+t*(0.04+h*0.06)*(1.0+uThink*2.5)*(0.4+0.6*live));
    float r=length(aPos.xz)*mix(1.0,0.55,f),ang=atan(aPos.z,aPos.x)+t*0.15;
    p=vec3(cos(ang)*r,-1.24+f*2.3,sin(ang)*r);
    a=0.5*sin(f*3.14159)*(1.0-uOff); col=uColB; size=0.6+h*0.6;
  } else {
    /* ---- state rings: closing in while listening, orbiting while thinking, spreading from the mouth while speaking ---- */
    float ang=aPos.x,idx=aPos.y,jit=aPos.z;
    float fl=fract(t*0.42+idx),rl=mix(1.2,0.5,fl);
    vec3 pl=vec3(cos(ang)*rl,0.33+uFace+jit*0.02,sin(ang)*rl);
    float al=uListen*sin(fl*3.14159)*(0.55+uVoice*1.4);
    float at2=ang*0.32+t*(1.6+idx*2.4),rt=0.75+idx*0.3;
    vec3 pt=rx(rz(vec3(cos(at2)*rt,jit*0.015,sin(at2)*rt),0.5+idx*2.2),0.35)+vec3(0.0,0.42+uFace,0.0);
    float att=uThink*(0.35+0.65*ang/6.2832);
    float fs=fract(t*0.75+idx),rs=0.1+fs*1.15;
    vec3 ps=vec3(cos(ang)*rs,0.1+uFace+sin(ang)*rs,0.42);
    float asp=uSpeak*(1.0-fs)*smoothstep(0.0,0.2,fs)*(0.12+uVoice*1.5);
    float w=al+att+asp+0.0001;
    p=(pl*al+pt*att+ps*asp)/w;
    a=max(al,max(att,asp))*0.85; col=mix(uColA,uColB,0.6); size=0.75;
    p=ry(p,uTilt.x*0.22);
  }
  /* the projection is printed from the floor up when it first appears */
  float ry0=-1.35+uReveal*2.5,edge=exp(-pow((restY-ry0)/0.04,2.0))*(1.0-step(0.999,uReveal));
  if(kind<1.5){a*=step(restY,ry0)+edge*3.0; size*=1.0+edge;}
  else a*=smoothstep(0.0,0.25,uReveal);
  a*=(1.0-uFlick*0.22)*(1.0+uPulse*0.5);
  /* frame: the whole bust, or (badge) the head alone */
  p.y+=0.14; p=(p-vec3(0.0,mix(0.0,0.5+uFace*0.6,uZoom),0.0))*mix(1.0,2.05+uFace*1.2,uZoom);
  float z=4.2-p.z;   /* the viewer stands on the +z side, where the face looks */
  gl_Position=vec4(p.x*3.25/z/uAspect,p.y*3.25/z,0.0,1.0);
  float depth=clamp((p.z+1.2)/2.4,0.0,1.0);
  float ps=uSize*size*(0.75+0.6*fract(seed*91.0)+uVoice*0.35)*(0.7+depth*0.5)*mix(1.0,2.6,uZoom);
  /* a point is never smaller than the grid can show: it is held at 1.5 pixels and dimmed by the area it gained */
  gl_PointSize=max(ps,1.5); a*=min(1.0,ps*ps/2.25);
  col=mix(col,vec3(dot(col,vec3(0.3,0.5,0.2)))*vec3(0.8,0.86,1.0),uOff*0.85);
  col=mix(col,col*vec3(0.2,0.24,0.5),uLight);
  vCol=col; vA=a*mix(0.6,1.9,uLight)*mix(1.0,4.0,uZoom); vG=uGlow;   /* the small head is drawn sharp now, so it is given back the light its blur had */
  /* the body of light: one figure point in five, drawn wide and faint under the rest, so the form reads as lit and not as loose dots */
  if(uGlow>0.5){ if(kind>1.5||h>0.2) gl_Position=vec4(2.0,2.0,2.0,1.0); gl_PointSize=min(max(ps,1.5)*5.0,64.0); vA*=0.12; }
}`;
  const FRAG = `
precision mediump float;
varying vec3 vCol;varying float vA;varying float vG;uniform mediump float uLight;uniform mediump float uScanT;uniform mediump float uPx;
void main(){
  float d=length(gl_PointCoord-0.5);
  float soft=1.0-smoothstep(0.0,0.5,d);
  float a=mix(1.0-smoothstep(0.08,0.5,d),soft*soft,vG)*vA;
  a*=mix(0.8+0.2*sin(gl_FragCoord.y*2.0944/uPx+uScanT),1.0,vG);   /* scan lines: three screen pixels apart, however finely it is drawn */
  a=min(a,1.0);
  gl_FragColor=mix(vec4(vCol*a,a),vec4(vCol,a),uLight);
}`;

  /* ---------- the stand-in figure: head, neck, shoulders and chest as a signed distance field ---------- */
  function E(x, y, z, cx, cy, cz, rx, ry, rz) {
    x -= cx; y -= cy; z -= cz;
    const a = x / rx, b = y / ry, c = z / rz, k0 = Math.sqrt(a * a + b * b + c * c);
    const a2 = a / rx, b2 = b / ry, c2 = c / rz, k1 = Math.sqrt(a2 * a2 + b2 * b2 + c2 * c2);
    return k1 < 1e-9 ? -Math.min(rx, ry, rz) : k0 * (k0 - 1) / k1;
  }
  function C(x, y, z, ax, ay, az, bx, by, bz, r) {
    const px = x - ax, py = y - ay, pz = z - az, ex = bx - ax, ey = by - ay, ez = bz - az;
    let h = (px * ex + py * ey + pz * ez) / (ex * ex + ey * ey + ez * ez); h = h < 0 ? 0 : h > 1 ? 1 : h;
    const dx = px - ex * h, dy = py - ey * h, dz = pz - ez * h;
    return Math.sqrt(dx * dx + dy * dy + dz * dz) - r;
  }
  const U = (a, b, k) => { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * 0.25; };
  function sdf(x, y, z) {
    const ax = Math.abs(x);
    let d = E(x, y, z, 0, 0.49, -0.04, 0.37, 0.41, 0.43);                    // cranium
    d = U(d, E(x, y, z, 0, 0.27, 0.06, 0.3, 0.37, 0.33), 0.12);           // face
    d = U(d, E(x, y, z, 0, 0.04, 0.14, 0.2, 0.15, 0.19), 0.12);            // chin
    d = U(d, E(ax, y, z, 0.17, 0.25, 0.23, 0.1, 0.09, 0.11), 0.08);         // cheekbones
    d = U(d, E(x, y, z, 0, 0.445, 0.33, 0.25, 0.045, 0.09), 0.06);          // brow
    d = U(d, E(x, y, z, 0, 0.31, 0.4, 0.04, 0.11, 0.07), 0.05);             // bridge of the nose
    d = U(d, E(x, y, z, 0, 0.225, 0.435, 0.052, 0.042, 0.06), 0.04);        // tip of the nose
    const socket = Math.sqrt((ax - 0.135) * (ax - 0.135) + (y - 0.36) * (y - 0.36) + (z - 0.415) * (z - 0.415)) - 0.07;
    d = -U(-d, socket, 0.05);                                               // eye sockets, cut in
    d = U(d, E(ax, y, z, 0.135, 0.355, 0.355, 0.058, 0.032, 0.045), 0.02);  // eyelids
    d = U(d, E(x, y, z, 0, 0.118, 0.375, 0.09, 0.03, 0.05), 0.03);          // lips
    d = U(d, E(ax, y, z, 0.372, 0.33, -0.03, 0.035, 0.1, 0.065), 0.03);     // ears
    d = U(d, C(x, y, z, 0, 0.06, -0.06, 0, -0.3, -0.1, 0.14), 0.08);        // neck
    d = U(d, E(x, y, z, 0, -0.36, -0.12, 0.4, 0.13, 0.2), 0.15);            // base of the neck
    d = U(d, C(ax, y, z, 0, -0.5, -0.1, 0.6, -0.5, -0.1, 0.165), 0.15);     // shoulders
    d = U(d, E(ax, y, z, 0.67, -0.57, -0.1, 0.185, 0.2, 0.2), 0.1);
    d = U(d, E(x, y, z, 0, -0.82, -0.04, 0.55, 0.44, 0.27), 0.18);          // chest
    d = U(d, C(ax, y, z, 0.72, -0.6, -0.1, 0.77, -1.3, -0.07, 0.125), 0.08); // upper arms
    return d;
  }
  /* Points on that surface. Half are scattered evenly ("fill"); half sit on level slices 0.03 apart ("contour"), which
     is what gives the figure its drawn, scanned look. Then the rings, the motes and the state rings. */
  /* The face baked from a generated 3D bust (nova-figure.js): int16 positions, int8 normals, byte kinds. */
  function readBaked(limit) {
    try {
      const f = window.NovaFigure; if (!f || !f.packed) return null;
      const bin = atob(f.packed), bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const total = f.count, n = Math.min(total, limit);
      if (bytes.length !== total * 10) return null;
      return { n, pos: new Int16Array(bytes.buffer, 0, total * 3), nrm: new Int8Array(bytes.buffer, total * 6, total * 3), kind: bytes.subarray(total * 9) };
    } catch { return null; }
  }
  function buildFigure(nFigure) {
    let s = 20231107; const rnd = () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
    const extras = 1400 + 1100 + 2400, data = new Float32Array((nFigure + extras) * 8); let o = 0;
    const put = (x, y, z, nx, ny, nz, kind) => { data[o++] = x; data[o++] = y; data[o++] = z; data[o++] = nx; data[o++] = ny; data[o++] = nz; data[o++] = rnd(); data[o++] = kind; };
    for (let i = 0; i < 1400; i++) { const r = [0.5, 0.62, 0.66, 0.86, 0.9][i % 5] + rnd() * 0.006, a = rnd() * 6.2832; put(Math.cos(a) * r, 0, Math.sin(a) * r, 0, 1, 0, 2); }
    for (let i = 0; i < 1100; i++) { const r = 0.15 + Math.sqrt(rnd()) * 0.75, a = rnd() * 6.2832; put(Math.cos(a) * r, rnd(), Math.sin(a) * r, 0, 1, 0, 3); }
    for (let i = 0; i < 2400; i++) put(rnd() * 6.2832, (i % 3) / 3, rnd() - 0.5, 0, 1, 0, 4);
    const baked = readBaked(nFigure);
    if (baked) {
      const { pos, nrm, kind, n } = baked;
      for (let i = 0; i < n; i++) put(pos[i * 3] / 16000, pos[i * 3 + 1] / 16000, pos[i * 3 + 2] / 16000, nrm[i * 3] / 127, nrm[i * 3 + 1] / 127, nrm[i * 3 + 2] / 127, kind[i] === 5 ? 1.25 : kind[i]);
      return { data: data.subarray(0, o), count: o / 8, fixed: extras, face: +window.NovaFigure.face || 0 };
    }
    const e = 0.002; let made = 0, tries = 0;
    while (made < nFigure && tries++ < nFigure * 60) {
      const contour = made % 2 === 1;
      let x = (rnd() * 2 - 1) * 0.95, y = -1.3 + rnd() * 2.25, z = (rnd() * 2 - 1) * 0.56;
      if (contour) y = Math.round(y / 0.03) * 0.03;
      let d = sdf(x, y, z); if (Math.abs(d) > 0.05) continue;
      let gx = 0, gy = 0, gz = 0;
      for (let k = 0; k < 5; k++) {
        gx = sdf(x + e, y, z) - d; gy = contour ? 0 : sdf(x, y + e, z) - d; gz = sdf(x, y, z + e) - d;
        const g2 = (gx * gx + gy * gy + gz * gz) / (e * e); if (g2 < 0.04) break;
        const step = d / g2 / e; x -= gx * step; y -= gy * step; z -= gz * step; d = sdf(x, y, z);
      }
      if (Math.abs(d) > 0.003) continue;
      gx = sdf(x + e, y, z) - d; gy = sdf(x, y + e, z) - d; gz = sdf(x, y, z + e) - d;
      const gl = Math.hypot(gx, gy, gz) || 1;
      put(x, y, z, gx / gl, gy / gl, gz / gl, contour ? 1 : 0); made++;
    }
    return { data: data.subarray(0, o), count: o / 8, fixed: extras };
  }

  /* ---------- what each state looks like ---------- */
  const hex = v => [(v >> 16 & 255) / 255, (v >> 8 & 255) / 255, (v & 255) / 255];
  const LOOK = {
    idle:      { a: hex(0x7fa6ff), b: hex(0xe6eeff), l: 0, t: 0, s: 0, off: 0 },
    listening: { a: hex(0x3fe0c0), b: hex(0xdcfff6), l: 1, t: 0, s: 0, off: 0 },
    thinking:  { a: hex(0xa184ff), b: hex(0xf1e9ff), l: 0, t: 1, s: 0, off: 0 },
    speaking:  { a: hex(0x86b4ff), b: hex(0xf4f8ff), l: 0, t: 0, s: 1, off: 0 },
    offline:   { a: hex(0x7d879c), b: hex(0xb9c0cf), l: 0, t: 0, s: 0, off: 1 },
  };
  const CODE = hex(0x5df0b0), FRA = hex(0xff8fa8), FRB = hex(0x58f0e8);

  const COUNT = 30000;
  let bust = null;   // the baked points, kept for portrait()
  let gl = null, canvas = null, prog = null, raf = 0, loc = {}, figure = null;
  let state = 'idle', explicit = false, energyTarget = 0.25, light = 0, lite = false, docked = false, frozen = false, fixed = null;
  let clock = 0, lastFrame = 0, drawCount = COUNT, slow = 0, away = 0, due = false;
  let fine = 1.5, glowing = true, seen = 0, seenAt = 0, fitted = 0, px = 1;   // how finely it is drawn; its size on screen, since when, and the size the picture was made for
  const v = { l: 0, t: 0, s: 0, off: 0, code: 0, zoom: 0, calm: 0, voice: 0, reveal: 1, a: LOOK.idle.a.slice(), b: LOOK.idle.b.slice(), tx: 0, ty: 0 };
  const to = { code: 0, zoom: 0, calm: 0, voice: 0, tx: 0, ty: 0 };
  let pulseAt = -1e9, revealAt = -1e9, glitchAt = 0, glitchNext = 6000, glitchY = 0, flick = 0, flickNext = 0;
  const REST_GAP = 110, REST_AFTER = 60000;
  const quiet = () => v.voice < 0.01 && to.voice === 0 && (state === 'idle' || state === 'offline') && performance.now() - pulseAt > 1400 && v.reveal >= 1;

  function compile(type, source) {
    const shader = gl.createShader(type); gl.shaderSource(shader, source); gl.compileShader(shader);
    return shader;
  }
  /* The program is asked for first and looked at once it is there: the graphics driver works on it beside the page. Asking
     sooner whether it worked would hold the whole page up until the driver is done, over a second on the first opening. */
  let built = false, building = 0;
  function build() {
    built = false; clearTimeout(building);
    const beside = gl.getExtension('KHR_parallel_shader_compile'), began = performance.now();
    prog = gl.createProgram();
    gl.attachShader(prog, compile(gl.VERTEX_SHADER, VERT)); gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    if (!beside) { finish(); return; }
    const look = () => {
      if (!gl || gl.isContextLost()) return;                    // (a context that comes back builds again)
      if (performance.now() - began < 20000 && !gl.getProgramParameter(prog, beside.COMPLETION_STATUS_KHR)) { building = setTimeout(look, 16); return; }
      try { finish(); } catch { gl = null; canvas.dispatchEvent(new Event('nohologram')); return; }
      if (performance.now() - revealAt < 21000) revealAt = performance.now();     // (it prints itself from the start, not from halfway)
      due = true; wake();
    };
    building = setTimeout(look, 0);
  }
  function finish() {
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(prog) || 'the hologram did not compile');
    gl.useProgram(prog);
    figure = figure || buildFigure(COUNT);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, figure.data, gl.STATIC_DRAW);
    const at = (name, size, offset) => { const i = gl.getAttribLocation(prog, name); gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, size, gl.FLOAT, false, 32, offset); };
    at('aPos', 3, 0); at('aNrm', 3, 12); at('aMeta', 2, 24);
    for (const name of ['uTime', 'uVoice', 'uListen', 'uThink', 'uSpeak', 'uCode', 'uReveal', 'uSize', 'uLight', 'uPulse', 'uGlitch', 'uGlitchY', 'uZoom', 'uOff', 'uCalm', 'uFlick', 'uAspect', 'uScanT', 'uPx', 'uGlow', 'uTilt', 'uFace', 'uColA', 'uColB', 'uFrA', 'uFrB'])
      loc[name] = gl.getUniformLocation(prog, name);
    gl.disable(gl.DEPTH_TEST); gl.enable(gl.BLEND);
    built = true;
  }
  /* The picture is made for the size the figure has on screen (the stage is scaled and moved with CSS), and drawn finer
     than the screen (twice at 100%, less as the display's own scaling rises), so every point is a soft disc, not a
     square of one or two pixels. While the figure is travelling the picture is left as it is; it is made again when the
     size has held for a moment, or sooner if it has grown past what the picture can cover. Returns true while waiting. */
  function resize(now) {
    const box = canvas.getBoundingClientRect(), w0 = box.width || canvas.clientWidth || 400, h0 = box.height || canvas.clientHeight || 400;
    if (Math.abs(w0 - seen) > 0.5) { seen = w0; seenAt = now; }
    if (fitted && now - seenAt < 140 && w0 < fitted * 1.3) return fitted !== w0;
    const dpr = Math.min(window.devicePixelRatio || 1, 2), ratio = lite ? 1 : Math.min(dpr * fine, 2);
    const size = v => Math.min(1520, Math.max(64, Math.round(Math.min(v, 760) * ratio)));
    const w = size(w0), h = size(h0);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; gl.viewport(0, 0, w, h); }
    fitted = w0; px = h / h0;
    return false;
  }
  function frame(now) {
    raf = 0;
    if (!gl || !built || document.hidden) return;
    const resting = away && quiet();
    if (resting && now - away > REST_AFTER && !due) { lastFrame = 0; return; }
    due = false;
    const gap = resting ? REST_GAP : lite ? 32 : 0;
    if (gap && lastFrame && now - lastFrame < gap) { raf = requestAnimationFrame(frame); return; }
    const dt = Math.min(0.05, (now - (lastFrame || now)) / 1000); lastFrame = now;
    const still = frozen || fixed !== null, ease = (rate) => still ? 1 : Math.min(1, dt * rate);
    if (!still) {
      clock += dt * (0.8 + v.t * 0.5);
      // A slow machine first gets the picture at the screen's own grain, then no soft body of light, then fewer points.
      if (dt > (gap ? gap / 1000 + 0.014 : 0.024)) { if (++slow > 30) { if (fine > 1) { fine = 1; fitted = 0; slow = 0; } else if (glowing) { glowing = false; slow = 0; } else if (drawCount > 6000) { drawCount = Math.round(drawCount * 0.7); slow = 0; } } } else if (slow > 0) slow--;
    }
    const look = LOOK[state] || LOOK.idle;
    for (const k of ['l', 't', 's', 'off']) v[k] += (look[k] - v[k]) * ease(3.2);
    for (let i = 0; i < 3; i++) { v.a[i] += (look.a[i] - v.a[i]) * ease(3); v.b[i] += (look.b[i] - v.b[i]) * ease(3); }
    v.code += (to.code - v.code) * ease(3.4); v.zoom += (to.zoom - v.zoom) * ease(4); v.calm += (to.calm - v.calm) * ease(3);
    v.voice += (to.voice - v.voice) * ease(22); v.tx += (to.tx - v.tx) * ease(3); v.ty += (to.ty - v.ty) * ease(3);
    v.reveal = still ? 1 : Math.min(1, (now - revealAt) / 1100); v.reveal = 1 - Math.pow(1 - v.reveal, 2.2);
    const pulse = still ? 0 : Math.max(0, 1 - (now - pulseAt) / 900);
    /* small, rare disturbances: a slice slips (every 7 to 14 s, 90 ms) and the light dips (at most twice a second) */
    let glitch = 0;
    if (!still && v.calm < 0.5) {
      if (now > glitchNext) { glitchAt = now; glitchY = -0.6 + Math.random() * 1.4; glitchNext = now + 7000 + Math.random() * 7000; }
      glitch = now - glitchAt < 90 ? 1 : 0;
      if (now > flickNext) { flick = Math.random() < 0.12 + v.off * 0.5 ? 1 : 0; flickNext = now + 400 + Math.random() * 500; }
    } else flick = 0;
    const fitting = resize(now);
    gl.blendFunc(light ? gl.SRC_ALPHA : gl.ONE, light ? gl.ONE_MINUS_SRC_ALPHA : gl.ONE);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    const cA = v.a.map((c, i) => c + (CODE[i] - c) * v.code);
    gl.uniform1f(loc.uTime, fixed !== null ? fixed : clock); gl.uniform1f(loc.uScanT, ((fixed !== null ? fixed : clock) * 2) % 6.2832); gl.uniform1f(loc.uPx, px); gl.uniform1f(loc.uVoice, v.voice);
    gl.uniform1f(loc.uListen, v.l); gl.uniform1f(loc.uThink, v.t); gl.uniform1f(loc.uSpeak, v.s); gl.uniform1f(loc.uOff, v.off);
    gl.uniform1f(loc.uCode, v.code); gl.uniform1f(loc.uReveal, v.reveal); gl.uniform1f(loc.uLight, light); gl.uniform1f(loc.uPulse, pulse);
    gl.uniform1f(loc.uGlitch, glitch); gl.uniform1f(loc.uGlitchY, glitchY); gl.uniform1f(loc.uZoom, v.zoom); gl.uniform1f(loc.uCalm, still ? 1 : v.calm);
    gl.uniform1f(loc.uFlick, flick); gl.uniform1f(loc.uAspect, canvas.width / canvas.height); gl.uniform2f(loc.uTilt, v.tx, v.ty); gl.uniform1f(loc.uFace, figure.face || 0);
    gl.uniform3fv(loc.uColA, cA); gl.uniform3fv(loc.uColB, v.b); gl.uniform3fv(loc.uFrA, FRA); gl.uniform3fv(loc.uFrB, FRB);
    gl.uniform1f(loc.uSize, canvas.height / (lite ? 130 : 158));
    const cap = v.zoom > 0.5 ? 6000 : docked ? 16000 : lite ? 12000 : drawCount;
    const drawn = Math.min(figure.count, figure.fixed + cap);
    if (glowing && !lite && !light && v.zoom < 0.5) { gl.uniform1f(loc.uGlow, 1); gl.drawArrays(gl.POINTS, figure.fixed, drawn - figure.fixed); }
    gl.uniform1f(loc.uGlow, 0); gl.drawArrays(gl.POINTS, 0, drawn);
    const look2 = LOOK[state] || LOOK.idle;
    const settled = Math.abs(look2.l - v.l) + Math.abs(look2.t - v.t) + Math.abs(look2.s - v.s) + Math.abs(look2.off - v.off) < 0.01 && Math.abs(to.zoom - v.zoom) < 0.005 && Math.abs(to.code - v.code) < 0.005;
    if (!still || !settled || fitting) raf = requestAnimationFrame(frame);
  }
  function wake() { if (!raf && gl && built && !document.hidden) { lastFrame = 0; raf = requestAnimationFrame(frame); } }
  /* Callers that only give an energy (today's NovaCore callers) still get the right state. */
  const fromEnergy = e => e >= 0.85 ? 'thinking' : e >= 0.65 ? 'speaking' : e >= 0.5 ? 'listening' : 'idle';

  return {
    mount(target) {
      canvas = target;
      try {
        gl = canvas.getContext('webgl', { alpha: true, antialias: false, premultipliedAlpha: true, powerPreference: 'high-performance' });
        if (!gl) throw Error('WebGL unavailable');
        build();
      } catch (error) { gl = null; return false; }
      canvas.addEventListener('webglcontextlost', event => { event.preventDefault(); cancelAnimationFrame(raf); raf = 0; });
      canvas.addEventListener('webglcontextrestored', () => { try { build(); wake(); } catch { gl = null; } });
      document.addEventListener('visibilitychange', wake);
      window.addEventListener('resize', () => { due = true; wake(); });
      window.addEventListener('pointermove', event => {
        to.tx = (event.clientX / innerWidth - 0.5) * (docked ? 0.5 : 1); to.ty = (event.clientY / innerHeight - 0.5) * (docked ? 0.5 : 1);
        if (away) away = performance.now();
        if (!frozen) wake();
      }, { passive: true });
      away = document.hasFocus() ? 0 : performance.now();
      window.addEventListener('blur', () => { away = performance.now(); });
      window.addEventListener('focus', () => { away = 0; wake(); });
      wake();
      return true;
    },
    set(options) {
      if (options.state !== undefined) { explicit = options.state !== null; if (explicit) state = LOOK[options.state] ? options.state : 'idle'; }
      if (options.energy !== undefined) { energyTarget = options.energy; if (!explicit) state = fromEnergy(energyTarget); }
      if (options.light !== undefined) light = options.light ? 1 : 0;
      if (options.docked !== undefined) docked = !!options.docked;
      if (options.badge !== undefined) to.zoom = options.badge ? 1 : 0;
      if (options.code !== undefined) to.code = options.code ? 1 : 0;
      if (options.calm !== undefined) to.calm = Math.max(0, Math.min(1, +options.calm || 0));
      due = true; wake();
    },
    pulse() { pulseAt = performance.now(); wake(); },
    reveal() { revealAt = performance.now(); due = true; wake(); },
    freeze(t) { fixed = t === null || t === undefined ? null : +t; due = true; wake(); },
    light(value) { lite = !!value; due = true; wake(); },
    voice(value) { to.voice = Math.max(0, Math.min(1, value || 0)); wake(); },
    still(value) { frozen = !!value; due = true; wake(); },
    get software() {
      if (!gl) return true;
      try { const info = gl.getExtension('WEBGL_debug_renderer_info'); const name = info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : ''; return /swiftshader|llvmpipe|software|basic render/i.test(name); } catch { return false; }
    },
    /* A still head and shoulders in a small canvas (the overview of Projects, the account), from the same points. */
    portrait(target, { color = '#8fb0ff', head = false } = {}) {
      bust = bust || readBaked(COUNT); const baked = bust, g = target.getContext('2d'), wide = target.getBoundingClientRect().width || target.width / 2; if (!baked || !g) return false;   // (not on screen yet: the size it was given)
      const dpr = Math.max(1, Math.min(window.devicePixelRatio || 1, 2)), S = target.width = target.height = Math.round(wide * dpr);
      const { pos, nrm, kind, n } = baked, turn = -0.42, c = Math.cos(turn), s = Math.sin(turn), face = +window.NovaFigure.face || 0;
      const zoom = S * (head ? 0.82 : 0.43), midY = head ? 0.42 + face * 0.6 : -0.12, dot = Math.max(0.6, S / (head ? 60 : 300));
      g.clearRect(0, 0, S, S); g.fillStyle = color; if (!light) g.globalCompositeOperation = 'lighter';
      for (let i = 0; i < n; i += head ? 7 : 1) {
        const x = pos[i * 3] / 16000, y = pos[i * 3 + 1] / 16000, z = pos[i * 3 + 2] / 16000, nx = nrm[i * 3] / 127, ny = nrm[i * 3 + 1] / 127, nz = nrm[i * 3 + 2] / 127;
        const front = -s * nx + c * nz; if (front < -0.1 || kind[i] === 5) continue;
        const rim = Math.pow(1 - Math.min(1, Math.abs(front)), 1.6), lit = Math.max(0, ny * 0.75 + front * 0.45), low = Math.max(0, Math.min(1, (y + 1.2) / 0.55));
        g.globalAlpha = Math.min(1, (0.14 + rim * 0.85 + lit * lit * 0.6) * low * (light ? (head ? 0.4 : 0.8) : 1));
        g.fillRect(S / 2 + (c * x + s * z) * zoom, S / 2 - (y - midY) * zoom, dot, dot);
      }
      return true;
    },
    get state() { return state; },
    get points() { return figure ? figure.count : 0; },
    get ok() { return !!gl; }
  };
})();
