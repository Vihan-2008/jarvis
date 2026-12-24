/* A hologram its owner made (jcc/holomaker.py keeps them, nova-maker.js is where they are made). The drawing is always this
   one: what somebody chose only ever arrives here as numbers (uniforms), so a hologram from anywhere can never bring code.
   Every setting changes at once, without anything being compiled again. */
NovaCore.add({ id: 'own', turn: 0.5, nod: 0.3, glow: 0.10, halo: 0, scale: 0.92, zoom: 1.1,
  make(g) {
    const { gl } = g, M = HoloMatter(g);
    /* The shapes, worked out here once each and handed to the drawing as a table of points and directions. (In the shader they
       took the graphics driver seven seconds to get ready.) q: two numbers 0..1 that say where on the body. */
    const TAU = 2 * Math.PI, { sin, cos, pow, abs, sqrt, exp, max, min } = Math, W = 288, H = 96;
    const plus = (a, b, k = 1) => a.map((x, i) => x + b[i] * k), cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], unit = a => { const l = Math.hypot(...a) || 1; return a.map(x => x / l); };
    const tip = ([x, y, z], a) => [x, y * cos(a) - z * sin(a), y * sin(a) + z * cos(a)];
    const globe = r => (x, y) => { const a = x * TAU, b = y * Math.PI, n = [sin(b) * cos(a), cos(b), sin(b) * sin(a)]; return r(n, a, b); };
    const tube = (line, thick) => (x, y) => { const c = line(x), t = unit(plus(line(x + 1e-4), line(x - 1e-4), -1)), s = unit(cross(t, [0.13, 0.97, 0.21])), u = cross(s, t), a = y * TAU, r = thick(x); return c.map((v, i) => v + (cos(a) * s[i] + sin(a) * u[i]) * r); };
    const FACES = [[1, 1, 1], [-1, 1, 1], [1, -1, 1], [1, 1, -1], [0, 0.61803, 1.61803], [0, -0.61803, 1.61803], [0.61803, 1.61803, 0], [-0.61803, 1.61803, 0], [1.61803, 0, 0.61803], [1.61803, 0, -0.61803]].map(unit);
    const along = x => 0.02 + 0.98 * x, SHAPES = [
      globe(n => n.map(v => v * 0.92)),                                                                                        // orb
      globe(n => { const k = n.reduce((k, v) => k + pow(abs(v), 9), 0); return n.map(v => v * 0.76 / pow(k, 1 / 9)); }),         // cube
      globe(n => { const m = [n[0], n[1] * 0.86, n[2]], k = FACES.reduce((k, f) => k + pow(abs(dot(m, f)), 60), 0); return n.map(v => v * 0.76 / pow(k, 1 / 60)); }),   // crystal
      (x, y) => { const a = x * TAU, e = y * TAU, r = 0.74 + 0.25 * cos(e); return tip([cos(a) * r, 0.25 * sin(e), sin(a) * r], 1.15); },   // ring
      tube(x => { const a = x * TAU, r = 0.68 + 0.28 * cos(a * 3); return [cos(a * 2) * r, 0.4 * sin(a * 3), sin(a * 2) * r]; }, () => 0.165),   // knot
      globe((n, a, b) => { const w = sin(b) ** 2, r = 0.42 + 0.62 * pow(0.5 + 0.5 * cos(a * 6), 0.6) * w; return tip([n[0] * r, n[1] * 0.26 + 0.42 * w * (r - 0.45), n[2] * r], 0.95); }),   // flower
      tube(x => { const k = along(x), a = k * TAU * 2.4 - 0.5, r = 0.89 * exp(-1.75 * (1 - k)); return [cos(a) * r - 0.03, sin(a) * r + 0.07, 0.135 * (1 - k)]; },
        x => 0.354 * exp(-1.75 * (1 - along(x))) * sqrt(min(1, max(4e-4, (1 - x) * 11))) * (1 + 0.03 * sin(along(x) * TAU * 26))),   // shell
    ];
    const table = gl.createTexture(), filled = new Set(), tubes = shape => shape === 3 || shape === 4 || shape === 6;
    gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D_ARRAY, table); gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.RGBA32F, W + 1, H + 1, SHAPES.length * 2);
    for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, k, gl.NEAREST); gl.activeTexture(gl.TEXTURE0); g.made.push(() => gl.deleteTexture(table));
    function fill(shape) {
      if (filled.has(shape)) return; filled.add(shape);
      const at = SHAPES[shape], P = new Float32Array((W + 1) * (H + 1) * 4), N = new Float32Array(P.length), e = 1e-3, middle = tubes(shape) ? null : at(0, 0).map((v, i) => (v + at(0, 1)[i]) / 2);
      for (let j = 0, k = 0; j <= H; j++) for (let i = 0; i <= W; i++, k += 4) {
        const x = i / W, y = tubes(shape) ? j / H : min(0.998, max(0.002, j / H)), p = at(x, y), n = unit(cross(plus(at(x, y + e), at(x, y - e), -1), plus(at(x + e, y), at(x - e, y), -1)));
        P.set(tubes(shape) ? p : at(x, j / H), k); N.set(n, k);
      }
      /* (outwards, whichever way round the shape was described: the volume it encloses says which that is) */
      let volume = 0; for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const a = ((W + 1) * j + i) * 4, b = a + 4, c = a + (W + 1) * 4, A = P.subarray(a, a + 3), u = plus([...P.subarray(b, b + 3)], A, -1), v = plus([...P.subarray(c, c + 3)], A, -1); volume += dot(A, N.subarray(a, a + 3)) * Math.hypot(...cross(u, v)); }
      if (volume < 0) for (let k = 0; k < N.length; k++) N[k] = -N[k];
      gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D_ARRAY, table); gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, shape * 2, W + 1, H + 1, 1, gl.RGBA, gl.FLOAT, P); gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, shape * 2 + 1, W + 1, H + 1, 1, gl.RGBA, gl.FLOAT, N); gl.activeTexture(gl.TEXTURE0);
    }
    const BODY = `uniform highp sampler2DArray uForms; uniform float uShape,uWas,uTurnTo,uMove,uClock,uRipple,uTwist;
vec3 read(int layer,vec2 q){ vec2 x=clamp(q,0.0,1.0)*vec2(${W}.0,${H}.0),i=min(floor(x),vec2(${W - 1}.0,${H - 1}.0)),f=x-i; ivec2 a=ivec2(i); return mix(mix(texelFetch(uForms,ivec3(a,layer),0).xyz,texelFetch(uForms,ivec3(a+ivec2(1,0),layer),0).xyz,f.x),mix(texelFetch(uForms,ivec3(a+ivec2(0,1),layer),0).xyz,texelFetch(uForms,ivec3(a+ivec2(1,1),layer),0).xyz,f.x),f.y); }
void form(vec2 q,out vec3 p,out vec3 o){ int s=int(uShape)*2,w=int(uWas)*2; p=read(s,q); o=read(s+1,q); if(uTurnTo<1.0){ p=mix(read(w,q),p,uTurnTo); o=mix(read(w+1,q),o,uTurnTo); } o/=max(length(o),1e-5); }
/* what the settings, the voice and its own movement do to a point p of the body, whose way out is o */
vec3 bend(vec3 p,vec3 o){ float t=uClock,hear=uListen*(0.25+uVoice),say=uSpeak*uVoice; vec3 s=p*5.2;
  float w=uRipple*0.26*sin(s.x+t*1.1)*sin(s.y*1.1-t*0.9)*sin(s.z+t*0.7); w+=hear*0.055*sin(p.x*15.0)*sin(p.y*15.0+uT*3.0)*sin(p.z*15.0); w+=say*0.075*sin(length(p-vec3(0.0,0.0,1.2))*15.0-uT*12.0);
  if(uMove>2.5) w+=0.075*sin(p.y*3.4-t*1.7+p.x*1.8);                                            /* flow */
  p+=o*w; float grow=uMove>1.5&&uMove<2.5?0.055*sin(t*1.25):0.012*sin(t*0.8); p*=1.0+grow+0.05*say;
  p.xz*=rot(uTwist*1.9*p.y+uThink*1.1*p.y*sin(t*0.7)); bool open_=uShape>2.5&&uShape<3.5||uShape>4.5,spin=uMove>0.5&&uMove<1.5;   /* (a flat one sways: it is never left standing edge on) */
  p.xz*=rot(spin?t*0.75+0.4:open_?0.22+0.50*sin(t*0.3):t*0.16+0.4); p.xy*=rot(0.16+0.07*sin(t*0.37)); if(uMove<0.5) p.y+=0.055*sin(t*0.9);
  return p*mix(0.6,1.0,uBorn); }
vec3 body(vec2 q){ vec3 p,o; form(q,p,o); return bend(p,o); }
`, HUES = `uniform vec3 uOne,uTwo; uniform float uGlow,uPart; vec3 dye(vec3 p){ return mix(uOne,uTwo,up(-0.75,0.75,p.y*0.8+p.x*0.45+0.28*sin(p.z*3.0+uClock*0.35))); }
`;
    /* the body as a skin: metal, glass or pearl */
    const skin = M.solid(`uniform vec2 uGrid;` + BODY + `out vec3 vL; void main(){ int cell=gl_VertexID/6,k=gl_VertexID%6; vec2 c=vec2(cell%int(uGrid.x),cell/int(uGrid.x)),d=k==0?vec2(0.0):k==1||k==3?vec2(1.0,0.0):k==2||k==5?vec2(0.0,1.0):vec2(1.0); vec3 a,o; form((c+d)/uGrid,a,o); vec3 t1=normalize(cross(o,abs(o.y)<0.9?vec3(0.0,1.0,0.0):vec3(1.0,0.0,0.0))),t2=cross(o,t1),p=bend(a,o),n=cross(bend(a+t1*0.004,o)-p,bend(a+t2*0.004,o)-p); vL=p; n=uRot*n; put(uRot*p,n/max(length(n),1e-9)); }`,
      `uniform float uClock,uMade; in vec3 vL;` + HUES + `void main(){ vec3 n=normalize(vN),v=normalize(vec3(0.0,0.0,CAM)-vW); float out_=1.0; if(dot(n,v)<0.0){ n=-n; out_=0.0; } float nv=max(dot(n,v),0.0),lit=shade(vW,n),edge=pow(1.0-nv,3.0); vec3 base=dye(vL),c; float al=1.0,live=0.6+0.7*uVoice*(uSpeak+uListen)+0.35*uThink;
  /* one skin for all three (each would cost the driver seconds to get ready): what differs is colour, polish and how much shines through */
  float metal=dn(0.4,0.6,uMade),glass=up(0.4,0.6,uMade)*dn(1.4,1.6,uMade),pearl=up(1.4,1.6,uMade); vec3 film=0.5+0.5*cos(vec3(0.0,2.1,4.2)+(dot(n,v)*5.2+vL.y*1.6)*1.6);
  vec3 coat=mix(base,vec3(0.9),0.18)*metal+vec3(0.02)*glass+mix(base,vec3(0.90,0.88,0.86),0.30)*mix(vec3(1.0),film*1.5,0.25)*(uDay>0.5?0.9:0.42)*pearl;
  c=skin(n,v,coat,metal,0.17*metal+0.05*glass+0.24*pearl,1.0,lit); if(uDay>0.5) c*=1.0-0.14*glass;
  c+=glass*base*((uDay>0.5?0.45:0.24)*(0.7+0.5*refract(-v,n,0.72).y)+0.05+0.8*edge)+pearl*mix(base,film,0.5)*edge*0.22; if(glass>0.5) al=min(1.0,mix(0.30,0.92,edge)*mix(0.6,1.0,out_)+(uDay>0.5?0.12:0.0));
  c+=base*uGlow*live*(0.10+1.5*edge); c=finish(c); o=vec4(c*al,al)*up(0.0,0.5,uBorn); }`, 'own skin');
    /* the same body as threads, and as sparks */
    const LIT = `const vec3 L=vec3(-0.5016,0.6430,0.5788);`;
    const threads = g.ribbons(BODY + HUES + LIT + `uniform float uCount; vec2 at(float k,float i){ float f=(i+0.5)/uCount; if(uShape<2.5||(uShape>4.5&&uShape<5.5)) return vec2(fract(f+k*0.35),mix(0.006,0.994,k)); return vec2(k,fract(f+k*2.0)); }
vec3 gN; vec3 curve(float k,int id){ vec3 p=body(at(k,float(id))); gN=p; return p; }
void look(float k,int id,out vec4 c,out float px){ vec3 q=uRot*gP,t=normalize(uRot*(gN-gP)),H=normalize(L+vec3(0.0,0.0,1.0)); float h=dot(t,H),d=dot(t,L),deep=mix(0.30,1.0,up(-0.8,0.6,q.z)),run=pow(0.5+0.5*sin(k*TAU*2.0-uClock*1.6+float(id)*0.31),10.0); vec3 b=dye(gP);
  c=vec4((b*(0.20+0.85*sqrt(max(0.0,1.0-d*d)))+mix(b,vec3(1.0),0.7)*pow(max(0.0,1.0-h*h),60.0)*0.6)*deep+b*uGlow*(0.35+1.8*run*(0.5+uVoice+uThink))*deep,1.0)*up(0.0,0.5,uBorn); c.rgb=pow(c.rgb,vec3(0.72)); px=2.4; }`, 'own threads',
      `in vec4 vC; in float vS; out vec4 o; void main(){ float s=min(abs(vS),1.0); o=vec4(vC.rgb*(1.05-0.45*s*s),vC.a); }`);
    const sparks = g.dots(BODY + HUES + `void main(){ float i=float(gl_VertexID); vec2 q=vec2(h1(i+3.0),h1(i+91.0)); if(uShape<2.5||(uShape>4.5&&uShape<5.5)) q.y=acos(1.0-2.0*q.y)/PI; else if(uShape>5.5) q.x=sqrt(q.x);
  vec3 p=body(q); p+=ball(i)*(0.012+0.05*pow(h1(i+7.0),6.0)*(1.0+2.0*uVoice)); vec3 r=uRot*p; gl_Position=projR(r); float far=mix(0.22,1.0,up(-0.9,0.7,r.z)),tw=0.65+0.35*sin(uClock*(1.0+3.0*h1(i+5.0))+i),big=pow(h1(i+13.0),14.0); vec3 b=mix(dye(p),vec3(1.0),0.12+0.5*big);
  vC=vec4(b*far*tw*(0.55+1.5*uGlow+2.0*big)*up(0.0,0.6,uBorn),uDay>0.5?0.55*far:0.0); if(uDay>0.5) vC.rgb*=0.6; gl_PointSize=clamp(pix(0.017+0.030*big,gl_Position.w),1.4,24.0); }`, 'own sparks');
    /* what goes round it */
    const ROUND = `uniform float uClock; vec3 lap(float a,float r,float n){ vec3 p=vec3(cos(a)*r,0.0,sin(a)*r); p.yz*=rot(0.42+n*0.95); p.xy*=rot(0.3+n*1.7); return p*mix(0.6,1.0,uBorn); }
`;
    const rings = g.ribbons(ROUND + HUES + `vec3 curve(float k,int id){ float n=float(id); return lap(k*TAU,1.20+0.075*n,n); } void look(float k,int id,out vec4 c,out float px){ float n=float(id),z=(uRot*gP).z,r=fract(k*(n==1.0?-1.0:1.0)-uClock*(0.06+0.02*n)-uPh*0.05*uThink+n*0.37),run=pow(r,9.0); vec3 b=mix(n<1.5?uOne:uTwo,vec3(1.0),0.25); float al=mix(0.35,1.0,up(-1.0,0.9,z)); c=vec4(b*(0.30+2.4*run*(0.5+uGlow+uVoice))*al,(uDay>0.5?0.75:0.35)*al)*uBorn; px=3.4+2.6*run; }`, 'own rings');
    const [corner] = [M.parts()]; corner.ball(0, 0, 1, 28); const small = corner.done();
    const moons = M.solid(`layout(location=0) in vec3 aP; layout(location=1) in vec3 aN;` + ROUND + `out float vK; void main(){ float n=float(gl_InstanceID),r=0.115-0.026*n; vK=n; vec3 p=lap(uClock*(0.42-0.08*n)+uPh*0.5*uThink+n*2.2,1.20+0.07*n,n)+aP*r; put(uRot*p,uRot*aN); }`,
      `uniform float uClock; in float vK;` + HUES + `void main(){ vec3 n=normalize(vN),v=normalize(vec3(0.0,0.0,CAM)-vW),b=vK<0.5?uTwo:vK<1.5?uOne:mix(uOne,uTwo,0.5); vec3 c=skin(n,v,mix(b,vec3(0.8),0.25),0.6,0.3,1.0,shade(vW,n))+b*uGlow*(0.1+pow(1.0-max(dot(n,v),0.0),3.0)); o=vec4(finish(c),1.0)*up(0.0,0.5,uBorn); }`, 'own moons');
    const dust = g.dots(ROUND + HUES + `void main(){ float i=float(gl_VertexID),r=1.08+0.42*pow(h1(i),1.4),a=h1(i+9.0)*TAU+uClock*0.16/(r*r)+uPh*0.12*uThink; vec3 p=vec3(cos(a)*r,(h1(i+4.0)-0.5)*0.09,sin(a)*r); p.yz*=rot(0.42); p.xy*=rot(0.3); p=uRot*p*mix(0.6,1.0,uBorn); gl_Position=projR(p); float big=pow(h1(i+21.0),10.0),far=mix(0.35,1.0,up(-1.2,1.0,p.z)); vC=vec4(mix(mix(uOne,uTwo,h1(i+2.0)),vec3(1.0),0.3)*far*(0.35+0.8*uGlow+1.4*big+uVoice*0.6)*uBorn,uDay>0.5?0.6*far:0.0); if(uDay>0.5) vC.rgb*=0.6; gl_PointSize=clamp(pix(0.013+0.024*big,gl_Position.w),1.3,20.0); }`, 'own dust');

    /* a hue on an even wheel (OKLCH), as light */
    const light = (hue, L, C) => { const a = C * Math.cos(hue * Math.PI / 180), b = C * Math.sin(hue * Math.PI / 180), l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
      return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s].map(x => Math.max(0.004, x)); };
    const tone = (hue, vivid) => { const red = Math.exp(-(((hue - 27) / 26) ** 2)) * vivid / 100; return light(hue, 0.68 - 0.13 * red, (0.02 + vivid * 0.0019) * (1 + 0.25 * red)); };      // (a light red is pink: it has to be deeper than the others to be red)
    const near = (from, to, dt, rate) => from + (to - from) * (1 - Math.exp(-dt * rate));
    let clock = 4, then = null, now = null, was = 0, shape = null, turned = 1;
    return U => {
      const want = NovaCore.recipe, dt = then === null ? 0 : Math.max(0, Math.min(0.1, U.uT - then)); then = U.uT; clock += dt * (0.15 + want.speed / 50) * (1 + 0.9 * U.uThink);
      /* a change is eased into: numbers glide, a new shape grows out of the old one */
      const calm = dt === 0, aim = [...tone(want.hue, want.vivid), ...tone(want.hue2, want.vivid), want.glow / 100, want.ripple / 100, want.twist / 100];
      now = !now || calm ? aim : now.map((x, i) => near(x, aim[i], dt, 9));
      if (shape !== want.shape) { was = shape ?? want.shape; turned = shape === null || calm ? 1 : 0; shape = want.shape; } turned = calm ? 1 : Math.min(1, turned + dt * 1.9);
      const e = turned * turned * (3 - 2 * turned), v = { uShape: want.shape, uWas: was, uTurnTo: e, uMove: want.move, uClock: clock, uOne: now.slice(0, 3), uTwo: now.slice(3, 6), uGlow: now[6], uRipple: now[7], uTwist: now[8], uMade: want.made, uForms: 3 };
      fill(want.shape); gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D_ARRAY, table); gl.activeTexture(gl.TEXTURE0);
      const solid = want.made < 2.5, grid = tubes(want.shape) ? [288, 48] : [192, 96], count = grid[0] * grid[1] * 6, moon = want.around === 2;
      if (solid || moon) { M.dark(); if (solid && want.made !== 1) skin.cast(count, 1, { ...v, uGrid: grid }); if (moon) moons.cast(small.count, 3, v, small.vao); M.lit(); }
      g.solid(true);
      if (moon) moons.draw(small.count, 3, v, small.vao);
      if (want.made === 0 || want.made === 2) skin.draw(count, 1, { ...v, uGrid: grid });
      if (want.made === 3) threads(260, 130, { ...v, uCount: 260 });
      g.behind(true);
      if (want.around === 1) rings(3, 160, v); if (want.around === 3) dust(1100, v);
      if (want.made === 4) sparks(9000, v);
      if (want.made === 1) { gl.enable(gl.CULL_FACE); for (const side of [gl.FRONT, gl.BACK]) { gl.cullFace(side); skin.draw(count, 1, { ...v, uGrid: grid }); } gl.disable(gl.CULL_FACE); }
      g.solid(false);
    };
  } });
