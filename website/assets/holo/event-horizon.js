/* Event Horizon: a round opening with machinery behind it. A machined rim, then a shaft that really goes back: rings of
   gears one behind another, small wheels that mesh with them, lamps in their edges, and at the far end a black hole with
   its disc of hot gas. It is a true space, so it shifts as you look round, and the sun falls in as far as it can reach. */
NovaCore.add({ id: 'event-horizon', turn: 0.2, nod: 0.16, glow: 0.12, halo: 0, scale: 0.88, zoom: 1.04,
  make(g) {
    const M = HoloMatter(g), body = M.parts(), TAU = 2 * Math.PI, { sin, cos } = Math;
    const GUN = 0, STEEL = 1, BRASS = 2, LAMP = 3, RIM = 0, WALL = 1, RING = 2, WHEEL = 8, PARTS = 17;
    const Z = [-0.55, -1.25, -2.05, -3.0, -4.1, -5.3], IN = [0.80, 0.745, 0.69, 0.635, 0.58, 0.525], Zp = 14, TEETH = [84, 78, 72, 66, 60, 54];
    const both = s => [...s, ...s.map(([a, z]) => [a, -z]).reverse()], tooth = (a, n) => { const x = Math.abs(((a * n / TAU) % 1 + 1) % 1 - 0.5) * 2; return Math.min(1, Math.max(0, (x - 0.38) / 0.24)); };
    /* the rim: a heavy turned ring with a step, a groove for the light, and bolts */
    body.turned(RIM, STEEL, () => [[1.300, -0.14], [1.300, 0.035], [1.280, 0.060], [1.215, 0.060], [1.205, 0.050], [1.200, 0.050], [1.190, 0.075], [1.080, 0.095], [1.062, 0.095], [1.055, 0.080], [1.040, 0.080], [1.033, 0.095], [1.005, 0.095], [0.985, 0.075], [0.985, -0.14]], 180, true);
    body.turned(RIM, LAMP, () => [[1.056, 0.084], [1.039, 0.084], [1.039, 0.078], [1.056, 0.078]], 180, true);
    for (let i = 0; i < 24; i++) { const a = (i + 0.5) / 24 * TAU, m = ([x, y, z]) => [x + 1.248 * cos(a), y + 1.248 * sin(a), z + 0.060]; body.turned(RIM, i % 6 ? GUN : BRASS, () => [[0.0, 0.006], [0.011, 0.006], [0.013, 0.014], [0.020, 0.014], [0.024, 0.010], [0.024, 0.0], [0.0, -0.002]], 12, false, m); }
    body.turned(WALL, GUN, () => [[0.985, -0.10], [0.985, -6.6], [1.0, -6.6], [1.0, -0.10]], 72, true);
    Z.forEach((_, k) => { const n = TEETH[k], r = IN[k], h = 0.042, t = 0.075 + 0.012 * (k % 2);
      body.turned(RING + k, k % 3 === 1 ? BRASS : k % 3 ? STEEL : GUN, a => { const q = r + h * 0.5 - h * tooth(a, n); return both([[0.985, t * 0.6], [0.955, t * 0.6], [0.945, t], [r + 0.125, t], [r + 0.118, t * 0.72], [r + 0.075, t * 0.72], [r + 0.068, t], [q + 0.006, t], [q, t - 0.006]]); }, n * 6);
      body.turned(RING + k, LAMP, () => [[r + 0.112, t * 0.80], [r + 0.082, t * 0.80], [r + 0.082, t * 0.70], [r + 0.112, t * 0.70]], 96, true); });
    /* three small wheels on every second ring, in front of it, on a bridge from the wall */
    const wheels = []; [0, 2, 4].forEach((k, j) => { for (let i = 0; i < 3; i++) { const u = IN[k] / TEETH[k], h = 0.042, p = WHEEL + j * 3 + i, R = u * (TEETH[k] - Zp), t = 0.052; wheels.push({ p, k, R, at: i / 3 * TAU + 0.5 + j * 0.7 });
      body.turned(p, i ? BRASS : STEEL, a => { const q = u * Zp - h * 0.55 + h * tooth(a, Zp), s = u * Zp; return both([[q, t - 0.006], [q - 0.006, t], [s * 0.72, t], [s * 0.70, t * 0.45], [s * 0.42, t * 0.45], [s * 0.40, t * 1.5], [s * 0.18, t * 1.5], [s * 0.14, t * 1.2], [0.0, t * 1.2]]); }, Zp * 6); } });
    const { count, vao } = body.done();
    const LAMPS = `const float RI[6]=float[6](${IN.map(z => z.toFixed(3)).join(',')}); const float LZ[6]=float[6](${Z.map(z => z.toFixed(2)).join(',')}); vec3 lamp(float k){return mod(k,2.0)<0.5?vec3(1.0,0.56,0.22):vec3(0.42,0.72,1.0);}
/* how bright each lamp is: calm, running inward while it thinks, outward from the depth with a voice */
float lamps(float k){return 0.55+0.10*sin(uT*0.9+k)+uThink*(0.25+0.9*pow(0.5+0.5*sin(uPh*2.6+k*1.05),4.0))+uSpeak*uVoice*(0.4+1.5*pow(0.5+0.5*sin(k*1.1+uT*8.0),3.0))+uListen*uVoice*(0.3+1.2*pow(0.5+0.5*sin(k*1.1-uT*7.0),3.0));}`;
    const work = M.solid(`layout(location=0) in vec3 aP; layout(location=1) in vec3 aN; layout(location=2) in vec2 aK; uniform vec4 uAt[${PARTS}]; out vec3 vL,vO; flat out vec2 vK; flat out vec3 vC;
void main(){ vec4 a=uAt[int(aK.x)]; float c=cos(a.w),s=sin(a.w); mat2 R=mat2(c,s,-s,c); vec3 p=vec3(R*aP.xy+a.xy,aP.z+a.z),n=vec3(R*aN.xy,aN.z); vL=aP; vK=aK; vO=p; vC=uRot*vec3(a.xy,p.z); put(uRot*p*mix(0.5,1.0,uBorn),uRot*n); }`,
      LAMPS + `in vec3 vL,vO; flat in vec2 vK; flat in vec3 vC; void main(){ vec3 n=normalize(vN),v=normalize(vec3(0.0,0.0,CAM)-vW); if(dot(n,v)<0.0) n=-n; float part=vK.x,kind=vK.y,r=length(vL.xy),a=atan(vL.y,vL.x),deep=max(-vO.z,0.0); mat3 I=transpose(uRot);
  float ring=part-${RING}.0; if(kind==${LAMP}.0){ float on=part<0.5?0.75+uVoice*(uSpeak+uListen)*0.9+0.5*uThink*pow(0.5+0.5*cos(a-uPh*2.0),6.0):lamps(ring)*(0.35+0.65*step(0.22,abs(fract(a/TAU*24.0)-0.5)*2.0)); vec3 l=part<0.5?vec3(0.62,0.82,1.0):lamp(ring); o=vec4(mix(l,vec3(1.0),0.35)*on*(uDay>0.5?0.95:1.05)*exp(-deep*0.10),1.0)*uBorn; return; }
  vec3 base=kind==${BRASS}.0?vec3(0.92,0.64,0.32):kind==${STEEL}.0?vec3(0.58,0.59,0.62):vec3(0.24,0.25,0.28); float rough=kind==${BRASS}.0?0.24:0.30,fan=0.7,open=exp(-deep*0.50)*0.60;
  if(part>0.5&&part<1.5){ /* the wall: plates with seams, screws and long slots */ vec2 q=vec2(a/TAU*18.0,vL.z*2.6); q.x+=0.5*mod(floor(q.y),2.0); vec2 f=abs(fract(q)-0.5),w=fwidth(q)+1e-4; float seam=max(up(0.475-w.x,0.475+w.x,f.x),up(0.46-w.y,0.46+w.y,f.y)); float slot=dn(0.0,0.02,max(f.x-0.22,f.y-0.10)); base*=0.75+0.4*h2(floor(q)); base*=1.0-0.8*seam-0.65*slot*(1.0-seam); rough=0.42; base=mix(base,base*0.5,n3(vec3(q*3.0,1.0))*0.5); }
  else if(abs(dot(I*n,vec3(0.0,0.0,1.0)))>0.7){ /* turned faces */ float grain=n3(vec3(r*380.0,part*7.0,a*3.0))-0.5; vec3 t=normalize(cross(n,vW-vC)+1e-5); rough+=0.05*grain; fan=exp(-pow(dot(normalize(SUN+v),t)/0.22,2.0))+0.45*exp(-pow(dot(normalize(vec3(0.75,-0.35,0.56)+v),t)/0.14,2.0)); base*=0.94+0.12*grain; }
  if(part<0.5&&kind==${STEEL}.0){ float x=a/TAU*180.0,f=fwidth(x)+1e-4,big=step(abs(fract(x/15.0+0.034)-0.034),0.035); float m=dn(0.07-f,0.07+f,abs(fract(x+0.5)-0.5))*step(1.150-0.030*big,r)*step(r,1.180)*step(0.0,vL.z); base*=1.0-0.75*m*min(1.0,0.2/f); }
  /* the sun reaches in only through the opening */
  vec3 S=I*SUN; float up_=max(-vO.z+0.09,0.0)/max(S.z,0.05); float lit=vO.z>0.02?1.0:dn(0.955,0.985,length(vO.xy+S.xy*up_));
  float gap=1.0; if(part>1.5){ float R=length(vO.xy),was=ring<0.5||part>7.5?0.985:RI[int(ring)-1]; gap=part>7.5?1.0:0.10+0.90*up(0.0,0.13,was-R)*dn(-0.01,0.05,was-R-0.40); if(dot(I*n,vec3(0.0,0.0,1.0))<0.5) gap*=0.45; } if(part>0.5&&part<1.5) for(int k=0;k<6;k++) gap*=1.0-0.75*dn(0.06,0.22,abs(vO.z-LZ[k]));
  vec3 c=skin(n,v,base,1.0,rough,open*gap,lit*(0.12+1.4*fan))*(0.42+0.75*fan);
  /* the lamps, and the hot gas at the end */
  vec3 no=I*n; for(int k=0;k<6;k++){ float dz=LZ[k]+0.09-vO.z,near=1.0/(0.05+dz*dz*5.0),face=clamp(0.35+0.65*no.z*sign(dz)+0.25*abs(dot(no.xy,normalize(vO.xy+1e-4))),0.0,1.0); c+=base*lamp(float(k))*lamps(float(k))*near*face*gap*0.0125; }
  float back=6.6-deep; c+=base*vec3(1.0,0.66,0.36)*(0.5+0.4*uThink+0.9*uSpeak*uVoice)*(clamp(-no.z*0.8+0.4,0.0,1.0)*0.38/(0.35+back*back*0.45)); c+=vec3(1.0,0.66,0.36)*pow(1.0-max(dot(n,v),0.0),4.0)*0.16/(0.6+back*back*0.35);
  /* a little haze, so that far is far */
  float haze=1.0-exp(-deep*0.10); c=mix(c,mix(vec3(0.010,0.014,0.026),vec3(0.055,0.030,0.016),up(2.0,6.5,deep))*(1.0+uSpeak*uVoice),haze); o=vec4(finish(c),1.0)*uBorn; }`, 'shaft');
    const end = g.mesh(`out vec2 vQ; void main(){ vec2 q=vec2(gl_VertexID&1,gl_VertexID>>1)*2.0-1.0; vQ=q; gl_Position=projR(uRot*vec3(q,-6.55)*mix(0.5,1.0,uBorn)); }`, M.LIGHT + `in vec2 vQ; out vec4 o; void main(){ vec2 q=(vQ+vec2(uLook.x,-uLook.y)*0.10)*rot(0.32); float r=length(q),a=atan(q.y,q.x); const float H=0.20; if(length(vQ)>1.0) discard;
  /* what stands behind is bent round the hole */
  vec2 b=q*(1.0-H*H*2.2/max(r*r,H*H)); float cloud=fbm(vec3(b*2.2+3.0,1.0)); vec3 c=mix(vec3(0.030,0.040,0.085),vec3(0.42,0.24,0.20),cloud*cloud*1.6)*0.38; vec2 st=b*26.0,id=floor(st); float h=h2(id); c+=step(0.90,h)*exp(-dot(fract(st)-0.5,fract(st)-0.5)*70.0)*vec3(1.0,0.95,0.9)*2.0;
  float hot=0.8+0.3*uThink+0.5*uSpeak*uVoice,spin=uPh*1.1; vec3 gas=vec3(0.0);
  { float x=(r-H*1.12)/(H*1.1),str=fbm(vec3(cos(a-spin*0.7)*2.0,sin(a-spin*0.7)*2.0,r*22.0)); gas+=mix(vec3(1.0,0.86,0.66),vec3(1.0,0.42,0.12),clamp(x,0.0,1.0))*up(0.0,0.10,x)*exp(-max(x,0.0)*3.2)*(0.35+1.3*str)*(0.75+0.55*sin(a))*1.3; }
  c*=up(H*0.98,H*1.05,r); c+=gas*hot; c+=vec3(1.0,0.90,0.76)*exp(-abs(r-H*1.045)*150.0)*1.4*hot;
  { vec2 e=vec2(q.x,q.y/0.15); float R=length(e),x=(R-H*1.45)/(H*2.9),A=atan(e.y,e.x),str=fbm(vec3(cos(A-spin/(0.6+x))*1.6,sin(A-spin/(0.6+x))*1.6,R*15.0)); float on=up(0.0,0.06,x)*dn(0.55,1.0,x)*(e.y<0.0?1.0:up(H*0.98,H*1.06,r)); vec3 d=mix(vec3(1.0,0.90,0.74),vec3(1.0,0.36,0.08),pow(clamp(x,0.0,1.0),0.6))*(0.18+1.6*str*str)*(1.0-0.45*q.x/(H*2.0))*(1.25-0.7*x)*1.5*hot; c=mix(c,d,on*(0.55+0.4*str)); }
  c+=vec3(1.0,0.60,0.30)*exp(-r*3.4)*0.07*hot*up(H*0.98,H*1.05,r); o=vec4(finish(c),1.0)*uBorn; }`, 'hole');
    /* the light that comes out: soft, only by night */
    const shine = g.full(`void main(){ vec2 q=vP/uFit*CAM; float r=length(q),e=r-1.05; vec3 c=vec3(0.45,0.68,1.0)*(exp(-abs(e)*22.0)*0.10+exp(-max(e,0.0)*5.5)*up(-0.1,0.0,e)*0.05)*(1.0+1.6*uVoice*max(uSpeak,uListen)+0.5*uThink); c+=vec3(1.0,0.66,0.36)*exp(-r*r*5.0)*up(0.16,0.4,r)*(0.02+0.07*uSpeak*uVoice+0.03*uThink); o=vec4(c*uBorn*(1.0-uDay),0.0); }`, 'shine');
    const at = new Float32Array(PARTS * 4), RATE = [0.10, -0.14, 0.12, -0.17, 0.15, -0.20]; at.set([0, 0, 0, 0, 0, 0, 0, 0]);
    return u => { const spin = RATE.map((r, k) => u.uPh * r * 2.2 + k), hush = u.uListen * u.uVoice;
      spin.forEach((s, k) => at.set([0, 0, Z[k] + 0.05 * hush * sin(u.uT * 7 - k), s], (RING + k) * 4));
      for (const { p, k, R, at: a } of wheels) at.set([R * cos(a), R * sin(a), at[(RING + k) * 4 + 2], a - (TEETH[k] * (a - spin[k]) + Math.PI) / Zp], p * 4);
      g.solid(true); work.draw(count, 1, { uAt: at }, vao); end(4, 1, null, null, g.gl.TRIANGLE_STRIP); g.solid(false); shine(); };
  } });
