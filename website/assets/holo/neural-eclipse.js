/* Neural Eclipse: a ball of dark glass in front of a sun, with living neurons grown along the inside of it. They are lit as
   under a microscope: cell bodies with a nucleus, branches that thin out, and signals that run out along them. Round it
   stands the corona of a real eclipse. */
NovaCore.add({ id: 'neural-eclipse', tilt: 0.12, spin: 0.085, turn: 0.5, glow: 0.16, halo: 0, scale: 0.9,
  make(g) {
    const M = HoloMatter(g); let sd = 20261223; const R = () => (sd = (sd * 1664525 + 1013904223) >>> 0) / 4294967296, CELLS = 104;
    const A = [], B = [], C = [], D = [], cells = [], unit = v => { const l = Math.hypot(...v) || 1; return v.map(x => x / l); }, cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    const add = (a, b, k) => a.map((x, i) => x + b[i] * k), swing = (n, t, a) => { const s = cross(n, t); return t.map((x, i) => x * Math.cos(a) + s[i] * Math.sin(a)); };
    /* a branch grows along the wall, bends a little, and splits in two until it is too thin */
    const grow = (p, t, w, d, long, left, id) => {
      const n = unit(p), r = Math.hypot(...p), t1 = swing(n, t, (R() - 0.5) * 0.9), mid = add(p, t, long * 0.5), end = unit(add(mid, t1, long * 0.5)).map(x => x * Math.min(1.0, Math.max(0.86, r + (R() - 0.5) * 0.07))), thin = w * (0.52 + 0.16 * R());
      A.push(...p); B.push(...unit(mid).map(x => x * (r + 0.02 * R()))); C.push(...end); D.push(w, thin, d, id);
      if (left) for (const s of R() < 0.82 ? [-1, 1] : [0.2]) { const m = unit(end), u = unit(add(t1, m, -t1.reduce((a, x, i) => a + x * m[i], 0))); grow(end, swing(m, u, s * (0.28 + 0.55 * R())), thin, d + long, long * (0.62 + 0.36 * R()), left - 1, id); }
    };
    for (let i = 0; i < CELLS; i++) { const y = 1 - (i + 0.5) / CELLS * 2, a = i * 2.39996 + (R() - 0.5) * 0.5, q = Math.sqrt(1 - y * y), n = unit([q * Math.cos(a), y + (R() - 0.5) * 0.06, q * Math.sin(a)]), p = n.map(x => x * (0.93 + 0.04 * R())), big = 0.017 + 0.013 * R(), arms = 4 + (R() * 3 | 0), t0 = unit(cross(n, Math.abs(n[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0])), turn = R() * 6.28;
      cells.push(...p, big); for (let k = 0; k < arms; k++) { const t = swing(n, t0, turn + (k + (R() - 0.5) * 0.5) / arms * 6.28319); grow(add(p, t, big * 0.55), t, big * (k ? 0.26 : 0.36), 0, 0.13 + 0.09 * R(), 3, i); } }
    /* long fibres from one side to another, through the hollow middle */
    const near = D.length / 4; for (let i = 0; i < 46; i++) { const a = R() * CELLS | 0, b = R() * CELLS | 0, p = cells.slice(a * 4, a * 4 + 3), q = cells.slice(b * 4, b * 4 + 3), m = p.map((x, k) => (x + q[k]) * (0.12 + 0.3 * R()) + (R() - 0.5) * 0.5); A.push(...p); B.push(...m); C.push(...q); D.push(0.0034, 0.0026, 0, a); }
    const all = D.length / 4, web = g.vao([A, B, C].map(x => [new Float32Array(x), 3, 1]).concat([[new Float32Array(D), 4, 1]])), bodies = g.vao([[new Float32Array(cells), 4, 1]]);
    const TINT = `const float SIZE=1.115; float big(){return SIZE*(0.55+0.45*uBorn)*(1.0+0.022*uVoice*uSpeak);}
vec3 tint(vec3 q){return mix(mix(vec3(0.16,0.36,0.95),vec3(0.18,0.80,0.92),up(-0.5,0.7,q.x*0.6+q.y)),vec3(0.62,0.30,0.92),up(0.0,0.95,-q.x*0.7-q.y*0.55));}
/* how much a cell fires: now and then by itself, often while it thinks, and in waves with a voice */
float fires(float id,float d,vec3 q){ float h=h1(id+3.0),rate=mix(0.16,0.55,uThink)*(0.6+0.8*h),t=uPh*rate+h*9.0,run=fract(t),go=step(0.62-0.5*uThink,h1(id*3.0+floor(t)*7.0)); float s=(d-run*1.5+0.10)*(d>run*1.5-0.10?16.0:5.0);
  float w=pow(0.5+0.5*sin(length(q-vec3(0.0,-0.25,0.8))*8.0-uT*8.0),6.0)*uSpeak*(0.08+1.1*uVoice)+pow(0.5+0.5*sin(length(q-vec3(0.0,0.0,1.0))*8.0+uT*7.0),7.0)*uListen*(0.10+1.1*uVoice); return exp(-s*s)*go*(1.0-0.5*run)+w; }
/* seen through the glass: what is far is dim and blue */
vec3 through(vec3 c,vec3 q){ float f=up(-0.95,0.75,q.z); return c*mix(vec3(0.05,0.09,0.17),vec3(1.0),f*f); }`;
    const back = g.full(M.LIGHT + TINT + `void main(){ vec2 q=vP/uFit; float R=big(),far=CAM/R,k=sqrt(far*far-1.0),lim=1.0/k,r=length(q),px=2.0/(uFit.y*uRes.y),in_=dn(lim-px,lim+px,r),a=atan(q.y,q.x); vec3 c=vec3(0.0); float al=0.0;
  if(r<lim+px){ /* the ball: almost black inside, and what it mirrors on its skin */
    vec3 d=normalize(vec3(q*min(1.0,(lim-px*0.5)/max(r,1e-5)),-1.0)); vec3 e=vec3(0.0,0.0,CAM); float b=dot(e,d),s=sqrt(max(b*b-CAM*CAM+R*R,0.0)); vec3 n=(e+d*(-b-s))/R,m=reflect(d,n); float nv=max(-dot(n,d),0.0),F=0.04+0.96*pow(1.0-nv,5.0);
    vec3 deep=mix(vec3(0.004,0.007,0.018),vec3(0.020,0.036,0.085),pow(1.0-nv,2.5))*(1.0+uVoice*uSpeak); c=deep+(sky(m,0.05)*(uDay>0.5?0.85:0.42)+SUNLIGHT()*sun(m,0.05)*0.8)*F*(uDay>0.5?1.0:0.9); c=finish(c)*in_; al=in_; }
  if(uDay<0.5){ /* the corona: light scattered off thin gas, drawn out into streamers by the sun's field */
    float x=max(r/lim,1.0),l=log(x); vec2 u=vec2(cos(a),sin(a)); float slow=uT*0.012,strand=0.0; vec3 w=vec3(u*7.0,l*1.6-slow*3.0); strand=0.62*n3(w)+0.38*n3(vec3(u*19.0,l*2.2+slow*4.0)); float fine=n3(vec3(u*46.0,l*3.0));
    float reach=0.62+0.75*pow(n3(vec3(u*1.7+4.0,slow*2.0)),1.6)+0.35*uVoice*uSpeak+0.12*uThink; float K=pow(x,-15.0)*0.70+pow(x,-4.6/reach)*0.36*(0.20+1.35*strand*strand)*(0.80+0.4*fine)*reach; K*=1.0+0.45*uVoice*max(uSpeak,0.5*uListen);
    vec3 gas=mix(vec3(0.92,0.95,1.0),vec3(0.58,0.74,1.0),up(1.0,1.5,x)); c+=gas*K*(1.0-in_)*dn(1.35,2.05,x)*0.9;
    /* the thin red layer under it, with a few arches of glowing gas, and the last bead of the sun */
    float arch=pow(n3(vec3(u*6.0+9.0,slow*3.0)),5.0)*0.10; c+=vec3(1.0,0.20,0.30)*(exp(-(x-1.0)/0.0055)*0.75+dn(0.0,arch+1e-3,x-1.0)*up(0.012,0.03,arch)*0.55*n3(vec3(u*60.0,l*60.0)))*(1.0-in_);
    float bead=dot(u,normalize(vec2(-0.62,0.78))); float o_=length(q-lim*1.003*normalize(vec2(-0.62,0.78)))/lim; c+=vec3(1.0,0.96,0.90)*(exp(-o_*o_*1500.0)*3.0+exp(-o_*20.0)*0.42+exp(-abs(x-1.0)*160.0)*up(0.90,1.0,bead)*1.1*(1.0-in_))*(0.8+0.5*uVoice*uSpeak); }
  o=vec4(c,al)*up(0.0,0.5,uBorn); }`, 'eclipse');
    const branches = g.ribbons(TINT + `layout(location=0) in vec3 aA; layout(location=1) in vec3 aB; layout(location=2) in vec3 aC; layout(location=3) in vec4 aD;
vec3 curve(float k,int id){ vec3 p=mix(mix(aA,aB,k),mix(aB,aC,k),k); p+=(flow(p*2.6+uT*0.10))*0.026*min(1.0,(aD.z+k*0.15)*5.0); return p*big(); }
void look(float k,int id,out vec4 c,out float px){ vec3 q=uRot*gP/SIZE; float far=step(${near}.0-0.5,float(id)),len=distance(aA,aC),d=aD.z+k*len,f=far>0.5?exp(-pow((k-fract(uPh*(0.25+0.3*h1(float(id)))+h1(float(id)+5.0))*1.4+0.2)*7.0,2.0))*(0.15+0.85*uThink):fires(aD.w,d,q); float w=mix(aD.x,aD.y,k)*(1.0+0.35*min(f,1.0))*big();
  vec3 t=tint(q),l=t*(0.52+0.22*h1(aD.w))*mix(1.0,0.32,far)+mix(t,vec3(0.80,0.94,1.0),0.55)*min(f,1.5)*0.95; c=vec4(through(l,q)*uBorn,0.0); px=2.0*w*uFit.y*500.0/(CAM-q.z*SIZE); }`, 'branches',
      `in vec4 vC; in float vS; out vec4 o; void main(){ float s=min(abs(vS),1.0),wall=0.50+0.95*pow(s,3.0); o=vec4(vC.rgb*wall*(1.0-pow(s,10.0)),0.0); }`);
    const somas = g.mesh(TINT + `layout(location=0) in vec4 aS; out vec2 vQ; flat out vec4 vI; void main(){ vec2 u=vec2(gl_VertexID&1,gl_VertexID>>1)*2.0-1.0; float i=float(gl_InstanceID); vec3 q=uRot*(aS.xyz+flow(aS.xyz*2.6+uT*0.10)*0.004); float f=fires(i,0.0,q); vQ=u; vI=vec4(q,f); gl_Position=projR((q+vec3(u*aS.w*1.25*(1.0+0.12*min(f,1.0)),0.0))*big()); }`,
      TINT + `in vec2 vQ; flat in vec4 vI; out vec4 o; void main(){ float r=length(vQ)*1.25; r*=1.0+0.16*(n3(vec3(normalize(vQ+1e-4)*1.8,vI.x*30.0))-0.5)*2.0; float w=fwidth(r),in_=dn(1.0-w*1.5,1.0,r); if(in_<=0.0) discard; float z=sqrt(max(0.0,1.0-r*r)); vec3 n=vec3(vQ*1.25,z),t=tint(vI.xyz); float rim=pow(1.0-z,2.0),core=dn(0.26,0.42,length(vQ-vec2(0.08,-0.05))),grain=0.75+0.5*n3(n*7.0+vI.xyz*40.0);
  vec3 c=t*(0.20*grain+0.75*rim)+t*max(0.0,dot(n,vec3(-0.50,0.64,0.58)))*0.22+mix(t,vec3(0.75,0.92,1.0),0.5)*core*(0.42+0.2*grain)+mix(t,vec3(0.85,0.96,1.0),0.6)*min(vI.w,1.5)*(0.55+0.6*z); o=vec4(through(c,vI.xyz)*in_*uBorn,0.0); }`, 'cells');
    return () => { back(); branches(all, 7, null, web); somas(4, CELLS, null, bodies, g.gl.TRIANGLE_STRIP); };
  } });
