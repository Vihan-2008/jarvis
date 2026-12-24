/* Chronos: an astronomical clockwork. Three rings hang in one another on pivots, as in an armillary sphere, and carry a
   train of gears whose teeth really mesh, round a small star inside a cube of four dimensions. It hangs loose at rest,
   turns on every axis while it thinks, and stands flat as a dial when it speaks. */
NovaCore.add({ id: 'chronos', tilt: 0.24, turn: 0.5, nod: 0.3, glow: 0.05, halo: 0, scale: 0.86, zoom: 1.04,
  make(g) {
    const M = HoloMatter(g), body = M.parts(), TAU = 2 * Math.PI, { sin, cos } = Math;
    const TITANIUM = 0, BRASS = 1, BLUED = 2, JEWEL = 3, STAR = 4, PEARL = 5, STEEL = 6;
    const RING = 0, GEAR = 3, SUN = 4, PLANET = 5, MANY = 7, BEAD = 12, CORE = 15, EDGE = 16, PARTS = 48;
    /* a flat band with a groove on both faces: from its outer edge to its inner one and back */
    const band = (r, w, t, kind, part) => { const c = 0.007, s = [[r, t - c], [r - c, t], [r - w * 0.18, t], [r - w * 0.2, t - 0.006], [r - w * 0.8, t - 0.006], [r - w * 0.82, t], [r - w + c, t], [r - w, t - c]], all = [...s, ...s.map(([a, z]) => [a, -z]).reverse()]; body.turned(part, kind, () => all, 120, true); };
    band(1.36, 0.115, 0.034, TITANIUM, 0); band(1.205, 0.10, 0.032, BRASS, 1); band(1.065, 0.09, 0.030, BLUED, 2);
    /* teeth: 0 in a gap, 1 on a tooth, with sloping sides; the tooth stands at angle 0 */
    const tooth = (a, Z) => { let x = Math.abs(((a * Z / TAU) % 1 + 1) % 1 - 0.5) * 2; return Math.min(1, Math.max(0, (x - 0.38) / 0.24)); };
    const Zr = 72, Zp = 16, Zs = 40, unit = 0.70 / Zr, high = unit * 2.0, Rp = unit * Zp, far = unit * (Zs + Zp);
    const wheel = (part, kind, Z, t, steps) => body.turned(part, kind, a => { const r = unit * Z - high * 0.55 + high * tooth(a, Z), s = [[r, t - 0.006], [r - 0.006, t], ...steps.map(([k, z]) => [unit * Z * k, t * z])]; return [...s, ...s.map(([q, z]) => [q, -z]).reverse()]; }, Z * 6);
    body.turned(GEAR, TITANIUM, a => { const r = 0.70 + high * 0.55 - high * tooth(a, Zr), t = 0.046, s = [[0.915, t - 0.008], [0.907, t], [0.80, t], [0.795, t * 0.6], [0.755, t * 0.6], [0.75, t], [r + 0.006, t], [r, t - 0.006]]; return [...s, ...s.map(([q, z]) => [q, -z]).reverse()]; }, Zr * 6);
    wheel(SUN, BRASS, Zs, 0.040, [[0.90, 1], [0.89, 0.55], [0.80, 0.55], [0.79, 1.15], [0.745, 1.15], [0.735, 0.9]]);
    for (let k = 0; k < MANY; k++) { wheel(PLANET + k, k % 2 ? STEEL : BRASS, Zp, 0.036, [[0.80, 1], [0.78, 0.4], [0.50, 0.4], [0.48, 1.35], [0.30, 1.35], [0.28, 1.1]]); body.ball(PLANET + k, JEWEL, 0.042, 16, ([x, y, z]) => [x, y, z + 0.022]); }
    /* pivots: each ring turns on pins in the one outside it */
    const pin = (part, r0, r1, along) => { for (const s of [-1, 1]) { const m = ([x, y, z]) => along ? [x * s, s * (z + (r0 + r1) / 2), y] : [s * (z + (r0 + r1) / 2), x * -s, y], h = (r1 - r0) / 2; body.turned(part, STEEL, () => [[0.0, h], [0.020, h], [0.026, h - 0.006], [0.026, 0.012], [0.040, 0.012], [0.040, -0.012], [0.026, -0.012], [0.026, -h + 0.006], [0.020, -h], [0.0, -h]], 20, true, m); } };
    pin(0, 1.195, 1.255, false); pin(1, 1.055, 1.115, true); pin(2, 0.905, 0.985, false);
    body.ball(BEAD, PEARL, 0.088, 40); body.ball(BEAD + 1, JEWEL, 0.070, 36); body.ball(BEAD + 2, BRASS, 0.062, 36);
    body.ball(CORE, STAR, 0.088, 36); for (let e = 0; e < 32; e++) body.bar(EDGE + e, e >= 24 ? BRASS : STEEL);
    const { count, vao } = body.done();
    const work = M.solid(`layout(location=0) in vec3 aP; layout(location=1) in vec3 aN; layout(location=2) in vec2 aK; uniform vec4 uAt[${PARTS * 3}]; out vec3 vL; flat out vec2 vK; flat out vec3 vC;
void main(){ int k=int(aK.x)*3; vec4 a=uAt[k],b=uAt[k+1],c=uAt[k+2],p=vec4(aP,1.0); vL=aP; vK=aK; vC=uRot*vec3(a.w,b.w,c.w); vec3 n=vec3(dot(a.xyz,aN),dot(b.xyz,aN),dot(c.xyz,aN)); if(aK.x>${EDGE}.0-0.5){ vec3 l=vec3(a.x*a.x+b.x*b.x+c.x*c.x,a.y*a.y+b.y*b.y+c.y*c.y,a.z*a.z+b.z*b.z+c.z*c.z),m=aN/l; n=vec3(dot(a.xyz,m),dot(b.xyz,m),dot(c.xyz,m)); } put(uRot*vec3(dot(a,p),dot(b,p),dot(c,p)),uRot*normalize(n)); }`,
      `in vec3 vL; flat in vec2 vK; flat in vec3 vC;
void main(){ vec3 n=normalize(vN),v=normalize(vec3(0.0,0.0,CAM)-vW); float part=vK.x,r=length(vL.xy),a=atan(vL.y,vL.x),lit=shade(vW,n),dist=length(vW),open=0.62+0.38*up(0.35,1.2,dist); vec3 base=vec3(0.60,0.585,0.57),c; float rough=0.30,metal=1.0,line=0.0,fan=0.75;
  if(vK.y==${BRASS}.0){base=vec3(0.98,0.70,0.36);rough=0.20;} else if(vK.y==${BLUED}.0){base=vec3(0.10,0.20,0.52);rough=0.22;} else if(vK.y==${PEARL}.0){base=uDay>0.5?vec3(0.88,0.87,0.84):vec3(0.46,0.45,0.43);rough=0.16;metal=0.0;} else if(vK.y==${STEEL}.0){base=vec3(0.74,0.75,0.78);rough=0.13;}
  if(vK.y==${STAR}.0){ float f=max(dot(n,v),0.0),q=fbm(vL*30.0+vec3(0.0,uT*0.7,0.0)); o=vec4(mix(vec3(1.0,0.42,0.10),vec3(1.0,0.86,0.58),pow(f,0.7)*(0.55+0.7*q))*(1.5+0.8*uVoice*uSpeak+0.4*uThink),1.0)*uBorn; return; }
  if(vK.y==${JEWEL}.0){ /* a polished sapphire: dark, with the light gathered on its far side */
    vec3 d=refract(-v,n,0.57),q=reflect(-v,n); float F=0.075+0.925*pow(1.0-max(dot(n,v),0.0),5.0); c=(sky(d,0.2)*vec3(0.10,0.30,1.0)*0.8+vec3(0.05,0.22,1.0)*pow(max(0.0,dot(-n,normalize(SUN-1.6*v))),2.0)*SUNLIGHT()*0.55*lit+vec3(0.004,0.012,0.05))+(sky(q,0.02)+SUNLIGHT()*sun(q,0.05)*lit)*F; o=vec4(finish(c),1.0)*uBorn; return; }
  vec3 polar=vec3(vL.xy/max(r,1e-4),0.0); bool flat_=abs(fwidth(vL.z))<fwidth(r)*0.6;
  if(part<11.5&&vK.y!=${STEEL}.0||part>4.5&&part<11.5){ /* turned on a lathe: fine rings in the metal */ float grain=n3(vec3(r*420.0,part*7.0,a*3.0))-0.5; vec3 e=normalize(cross(n,cross(vW,n)+vec3(1e-4))); n=normalize(n+e*grain*0.05); rough+=0.05*grain; vec3 t=normalize(cross(n,vW-vC)+1e-5); fan=exp(-pow(dot(normalize(SUN+v),t)/0.20,2.0))+0.45*exp(-pow(dot(normalize(vec3(0.75,-0.35,0.56)+v),t)/0.12,2.0)); }
  if(part<2.5){ /* what is engraved on the rings, filled with gold */
    float N=part<0.5?120.0:part<1.5?72.0:60.0,w=part<0.5?0.115:part<1.5?0.10:0.09,R=part<0.5?1.36:part<1.5?1.205:1.065,y=(R-r)/w,x=a/TAU*N,f=fwidth(x)+1e-4,big=step(abs(fract(x/10.0+0.05)-0.05),0.051),mid=step(abs(fract(x/5.0+0.1)-0.1),0.11); float d=abs(fract(x+0.5)-0.5),t=mix(mix(0.07,0.10,mid),0.17,big); line=dn(t-f,t+f,d)*step(0.24,y)*step(y,mix(mix(0.42,0.52,mid),0.74,big))*min(1.0,0.22/f)*step(abs(vL.z),0.04)*step(0.015,abs(vL.z)); }
  if(part==${GEAR}.0){ float x=a/TAU*36.0,f=fwidth(x)+1e-4,d=length(vec2((fract(x)-0.5)*TAU*r/36.0,r-0.853)); line=dn(0.011,0.014,d)*0.8; }
  base=mix(base,vec3(1.0,0.72,0.32),line*0.85); rough=mix(rough,0.35,line);
  c=skin(n,v,base,metal,rough,open,lit*(0.12+1.5*fan))*(0.42+0.75*fan);
  /* the star in the middle lights what stands round it */
  vec3 l=-vW/max(dist,1e-3),h=normalize(l+v); float near=0.050/(dist*dist+0.04),nl=max(dot(n,l),0.0); c+=vec3(1.0,0.60,0.26)*near*(nl*0.5+pow(max(dot(n,h),0.0),40.0)*2.0)*mix(vec3(1.0),base,metal)*(1.0+0.7*uThink+uSpeak*uVoice);
  float run=pow(0.5+0.5*cos(a-uPh*1.3-part*2.1),24.0); c+=vec3(1.0,0.60,0.22)*line*(0.05+run*(0.35+1.1*uThink)+uSpeak*uVoice*(0.4+0.8*step(0.5,fract(a/TAU*12.0-uT*0.9))));
  o=vec4(finish(c),1.0)*uBorn; }`, 'clockwork');
    /* ---- the machine ---- */
    const at = new Float32Array(PARTS * 12), I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0];
    const mul = (a, b) => { const o = []; for (let r = 0; r < 3; r++) for (let c = 0; c < 4; c++) o.push(a[r * 4] * b[c] + a[r * 4 + 1] * b[4 + c] + a[r * 4 + 2] * b[8 + c] + (c === 3 ? a[r * 4 + 3] : 0)); return o; };
    const X = a => [1, 0, 0, 0, 0, cos(a), -sin(a), 0, 0, sin(a), cos(a), 0], Y = a => [cos(a), 0, sin(a), 0, 0, 1, 0, 0, -sin(a), 0, cos(a), 0], Z = a => [cos(a), -sin(a), 0, 0, sin(a), cos(a), 0, 0, 0, 0, 1, 0], move = (x, y, z) => [1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z];
    const chain = (...m) => m.reduce(mul, I), put = (k, m) => at.set(m, k * 12), ease = x => x * x * (3 - 2 * x);
    /* the turning while it thinks is its own count; when it stops, each ring goes on to the nearest whole turn */
    let was = 0, before = 0; const run = [0, 0, 0], stop = [0, 0, 0], RATE = [1.15, -0.85, 1.45];
    const place = u => {
      const L = ease(u.uListen), T = ease(u.uThink), S = ease(u.uSpeak), t = u.uT, ph = u.uPh, v = u.uVoice, step = Math.min(0.2, Math.max(0, ph - before)); before = ph;
      const spin = run.map((_, i) => { if (u.uThink < 0.004) run[i] = stop[i] = 0; else { run[i] += step * RATE[i] * T; if (u.uThink >= was && u.uThink < 0.98) stop[i] = 0; else if (u.uThink < was) stop[i] ||= Math.round(run[i] / TAU) * TAU || 1e-9; } return u.uThink < was || stop[i] ? run[i] * T + stop[i] * (1 - T) : run[i] * T; }); was = u.uThink;
      const calm = (1 - S) * (1 - 0.72 * L), hear = L * v, k = 0.72 + 0.28 * u.uBorn, bob = i => S * v * 0.13 * sin(t * 8 - i * 1.3);
      const r0 = chain(X((-0.42 + 0.10 * sin(t * 0.31)) * calm + L * 0.12 * sin(t * 0.9)), Y((0.46 + 0.16 * sin(t * 0.23 + 1)) * calm + L * 0.12 * cos(t * 0.9)), [k, 0, 0, 0, 0, k, 0, 0, 0, 0, k, 0]);
      const r1 = chain(r0, move(0, 0, bob(1)), X((0.95 + 0.42 * sin(t * 0.27)) * calm + spin[0] + 0.28 * hear * sin(t * 7)));
      const r2 = chain(r1, move(0, 0, bob(2)), Y((0.85 + 0.40 * sin(t * 0.33 + 2)) * calm + spin[1] + 0.28 * hear * sin(t * 7 - 0.9)));
      const r3 = chain(r2, move(0, 0, bob(3)), X((-1.05 + 0.40 * sin(t * 0.29 + 4)) * calm + spin[2] + 0.28 * hear * sin(t * 7 - 1.8)));
      put(0, r0); put(1, r1); put(2, r2);
      /* the train: the outer wheel and the arms are driven, the rest follows from their teeth */
      const ring = -ph * 0.10, arm = ph * 0.16; let sun = 0; put(GEAR, mul(r3, Z(ring)));
      for (let i = 0; i < MANY; i++) { const f = arm + i * TAU / MANY, own = f - ((f - ring) * Zr + Math.PI) / Zp; if (!i) sun = f + ((f + Math.PI - own) * Zp - Math.PI) / Zs; put(PLANET + i, chain(r3, move(cos(f) * far, sin(f) * far, 0), Z(own))); }
      put(SUN, chain(r3, move(0, 0, bob(4)), Z(sun)));
      [[r0, 1.3025, 0.11, 0.6], [r1, 1.155, -0.17, 2.9], [r2, 1.02, 0.23, 4.6]].forEach(([m, r, w, a], i) => put(BEAD + i, chain(m, Z(a + ph * w), move(r, 0, 0))));
      put(CORE, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0].map(x => x * k * (1 + 0.16 * S * v)));
      const corner = m => { const q = [m & 1, m >> 1 & 1, m >> 2 & 1, m >> 3 & 1].map(x => x * 2 - 1), rot = (i, j, a) => { const x = q[i], y = q[j]; q[i] = x * cos(a) - y * sin(a); q[j] = x * sin(a) + y * cos(a); }; rot(0, 3, ph * 0.5); rot(1, 2, ph * 0.33); rot(2, 3, ph * 0.23 + 0.6); const w = 0.245 * k * (1 + 0.12 * v) / (2.5 - q[3]); return [q[0] * w, q[1] * w, q[2] * w]; }, C = [...Array(16)].map((_, m) => corner(m));
      for (let e = 0; e < 32; e++) { const ax = e >> 3, m = e & 7, lo = m & ((1 << ax) - 1) | m >> ax << ax + 1, A = C[lo], B = C[lo | 1 << ax], x = [0, 1, 2].map(i => (B[i] - A[i]) / 2), l = Math.hypot(...x) || 1e-6, d = x.map(q => q / l), h = Math.abs(d[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0], y = [d[1] * h[2] - d[2] * h[1], d[2] * h[0] - d[0] * h[2], d[0] * h[1] - d[1] * h[0]], n = Math.hypot(...y), f = 0.0062;
        const p = y.map(q => q / n), z = [d[1] * p[2] - d[2] * p[1], d[2] * p[0] - d[0] * p[2], d[0] * p[1] - d[1] * p[0]]; put(EDGE + e, [0, 1, 2].flatMap(i => [x[i] + d[i] * f, p[i] * f, z[i] * f, (A[i] + B[i]) / 2])); }
    };
    return u => { place(u); const v = { uAt: at }; M.dark(); work.cast(count, 1, v, vao); M.lit(); work.draw(count, 1, v, vao); g.solid(false); };
  } });
