/* Spectre: a faceless figure of dark, polished glass with a cold light inside. It never quite holds together: its far side
   crumbles into dust that drifts away and is made again. Its surface comes from JARVIS's own sculpted bust, with the face
   smoothed away. While it thinks its crown opens; when it speaks, a figure of light turns behind the blank face. */
NovaCore.add({ id: 'spectre', turn: 0.75, nod: 0.28, glow: 0.10, halo: 0, zoom: 1.04,
  make(g) {
    const kit = HoloMatter(g), f = window.HoloBust, bin = atob(f.packed), by = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) by[i] = bin.charCodeAt(i);
    const c = f.corners, n = f.triangles, pos = new Int16Array(by.buffer, 0, c * 3), nrm = new Int8Array(by.buffer, c * 6, c * 3), tri = new Uint16Array(by.buffer, c * 9 + (c * 9) % 2, n * 3);
    const SP = new Float32Array(n * 9), SN = new Float32Array(n * 9); for (let i = 0; i < n * 3; i++) for (let a = 0; a < 3; a++) { SP[i * 3 + a] = pos[tri[i] * 3 + a] / 16000; SN[i * 3 + a] = nrm[tri[i] * 3 + a] / 127; }
    let sd = 7; const R = () => (sd = (sd * 1664525 + 1013904223) >>> 0) / 4294967296, cum = new Float32Array(n); let sum = 0;
    for (let t = 0; t < n; t++) { const p = SP.subarray(t * 9, t * 9 + 9), a = [0, 1, 2].map(x => p[3 + x] - p[x]), b = [0, 1, 2].map(x => p[6 + x] - p[x]); cum[t] = sum += Math.hypot(a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]); }
    const N = 30000, P = new Float32Array(N * 3), Q = new Float32Array(N * 3);
    for (let q = 0; q < N; q++) { const x = R() * sum; let lo = 0, hi = n - 1; while (lo < hi) { const m = (lo + hi) >> 1; cum[m] < x ? lo = m + 1 : hi = m; } let u = R(), v = R(); if (u + v > 1) { u = 1 - u; v = 1 - v; } for (let a = 0; a < 3; a++) { P[q * 3 + a] = SP[lo * 9 + a] * (1 - u - v) + SP[lo * 9 + 3 + a] * u + SP[lo * 9 + 6 + a] * v; Q[q * 3 + a] = SN[lo * 9 + a]; } }
    const skin = g.vao([[SP, 3], [SN, 3]]), grains = g.vao([[P, 3], [Q, 3]]);
    const BODY = `float maskZ(vec2 q){float a=pow(abs(q.x)/0.47,2.4),b=pow(abs(q.y-0.2)/0.76,2.6);return -0.16+0.585*sqrt(max(1.0-a-b,0.0004));}
/* no face: everything between brow and chin sinks into one smooth curve, and the ears lie flat */
void blank(inout vec3 p,inout vec3 n){ float m=up(0.02,0.2,p.z)*up(-0.46,-0.3,p.y)*dn(0.5,0.7,p.y)*dn(0.3,0.41,abs(p.x)),e=0.02; vec3 g=normalize(vec3(maskZ(p.xy-vec2(e,0.0))-maskZ(p.xy+vec2(e,0.0)),maskZ(p.xy-vec2(0.0,e))-maskZ(p.xy+vec2(0.0,e)),2.0*e)); p.z=mix(p.z,maskZ(p.xy),m); n=normalize(mix(n,g,m)); float ear=up(0.36,0.45,abs(p.x))*up(-0.12,0.02,p.y)*dn(0.42,0.56,p.y); p.x=mix(p.x,sign(p.x)*min(abs(p.x),0.415),ear); n=normalize(mix(n,normalize(vec3(p.x,0.0,p.z*0.7+0.05)),ear)); }
/* the pose: it leans in to listen, and its head follows you a little */
void pose(inout vec3 p,inout vec3 n,vec3 was){ float hw=up(-0.52,-0.2,was.y); vec3 nk=vec3(0.0,-0.45,-0.1); float ty=hw*uLook.x*0.25+sin(uT*0.31)*0.05,tp=hw*uListen*0.12+uListen*0.05+hw*0.02*sin(uT*0.8)+uSpeak*uVoice*hw*0.03,tz=hw*uListen*0.16; p-=nk; n.xz*=rot(ty); p.xz*=rot(ty); n.yz*=rot(tp); p.yz*=rot(tp); n.xy*=rot(tz); p.xy*=rot(tz); p+=nk; p.y+=0.012*sin(uT*0.9); }
/* how far a place has come apart: 0 whole, 1 gone. The far shoulder and the back crumble, the bust ends in dust, the crown opens */
float apart(vec3 p){ float grain=n3(p*9.0+3.0)*0.55+n3(p*23.0)*0.30+n3(p*57.0)*0.15,wave=n3(p*1.7+vec3(0.0,-uT*0.10,uT*0.06)); float side=up(0.16,0.95,p.x*0.85-p.z*0.65+0.30*(wave-0.5)),low=dn(-1.22,-0.86,p.y),crown=uThink*up(0.46,0.98,p.y+0.04*sin(uT*0.7)+0.22*(wave-0.5)-0.10*p.z),born=1.0-up(0.0,1.0,uBorn*1.5-0.3*(p.y+1.0)*0.5); return max(max(side*0.95,low*1.15),max(crown*1.3,born*1.3))-grain*0.72+0.10; }
`;
    const figure = kit.solid(BODY + `layout(location=0) in vec3 aP; layout(location=1) in vec3 aN; out vec3 vL; void main(){ vec3 p=aP,n=normalize(aN); blank(p,n); vL=p; vec3 was=p; pose(p,n,was); put(uRot*(p*1.02+vec3(0.0,0.1,0.0)),uRot*n); }`,
      BODY + `in vec3 vL; float hex(vec2 p){p=abs(p);return max(dot(p,vec2(0.5,0.8660254)),p.x);} float line(float d,float w){float f=fwidth(d);return dn(w,w+f*1.5,abs(d));}
void main(){ float gone=apart(vL); if(gone>0.5) discard; vec3 v=normalize(vec3(0.0,0.0,CAM)-vW),n=normalize(vN); bool inner=dot(n,v)<0.0; if(inner) n=-n; float nv=max(dot(n,v),0.0); vec3 ice=vec3(0.42,0.70,1.0),c; float tiny=dn(240.0,380.0,uRes.y);   /* beside a chat it is as small as a coin: more light, so it still reads */
  float rough=0.13+0.05*n3(vL*5.0); vec3 glass=uDay>0.5?vec3(0.040,0.048,0.070):vec3(0.012,0.016,0.028);
  if(inner){ /* the hollow inside, lit by what burns there */ c=mix(vec3(0.010,0.018,0.040),ice*vec3(0.30,0.42,0.75),pow(nv,1.5))*(0.35+0.9*uThink+0.6*uVoice*uSpeak); }
  else { float lit=shade(vW,n); c=skin(n,v,glass,0.0,rough,1.0,lit);
    /* thick glass: light that went in comes out bent at the edges, colder on one side and warmer on the other */
    float edge=pow(1.0-nv,3.0); vec3 film=0.5+0.5*cos(TAU*(vec3(0.0,0.33,0.62)+1.1*nv+0.25*n3(vL*2.0))); c+=mix(ice,film*vec3(0.8,0.7,1.1),0.45)*edge*(uDay>0.5?0.10:0.38)*(1.0+tiny*2.2); c+=vec3(0.06,0.13,0.34)*pow(nv,2.0)*(0.09+0.02*sin(uT*0.7)+0.05*uThink+0.42*tiny)*up(-0.9,0.3,vL.y)*(uDay>0.5?0.5:1.0); }
  /* the figure behind the face while it speaks, and rings of a voice while it listens; both lie a little under the surface */
  vec3 d=refract(-v,n,0.67)*transpose(mat3(1.0)); vec2 q=vL.xy-vec2(0.0,0.13)+(transpose(uRot)*d).xy*0.05; q.y*=0.82; float fr=length(q),face=up(0.05,0.25,vL.z)*dn(0.32,0.42,fr)*(inner?0.0:1.0),sz=0.18+0.10*uVoice; vec2 t1=rot(uT*0.5)*q,t2=rot(-uT*0.8+1.0)*q;
  float h1_=hex(t1),h2_=hex(t2),pat=line(h1_-sz,0.0035)+line(h2_-sz*0.62,0.0030)+line(fr-sz*1.42,0.0022)*0.7+line(h1_-sz*0.26,0.0035)+0.35*line(sin(atan(q.y,q.x)*3.0+uT*0.5)*fr,0.0016)*step(sz*0.62,fr)*step(fr,sz*1.4); float soft=exp(-abs(h1_-sz)*40.0)+exp(-abs(h2_-sz*0.62)*40.0)+exp(-abs(h1_-sz*0.26)*40.0); c+=ice*face*uSpeak*(0.35+0.9*uVoice)*(pat*1.5+soft*0.22);
  float far=length(vL-vec3(0.0,0.1,0.5)); c+=ice*pow(0.5+0.5*sin(far*15.0+uT*7.0),10.0)*uListen*(0.05+0.65*uVoice)*(inner?0.2:0.42)*up(0.10,0.34,fr)*dn(0.5,1.5,far)*up(-0.9,0.0,vL.y);
  /* where it breaks, the edge glows and cools */
  float rim=up(0.32,0.5,gone); c+=mix(ice*0.8,vec3(0.85,0.95,1.0),rim)*pow(rim,4.0)*(uDay>0.5?0.25:0.42); o=vec4(finish(c),1.0); }`, 'figure');
    /* the grains that left: they come off where the edge is, drift, and fade; while it thinks some circle the open crown */
    const dust = g.dots(BODY + `layout(location=0) in vec3 aP; layout(location=1) in vec3 aN; void main(){ float i=float(gl_VertexID),h=h1(i),r=h1(i+3.0),s=h1(i+8.0); vec3 p=aP,n=normalize(aN); blank(p,n); vec3 was=p; float run=fract(uT*(0.045+0.05*r)+s*7.0),off=up(0.18,0.55,apart(was)); pose(p,n,was); p+=run*(n*0.13+flow(p*2.0+uT*0.12)*0.42+vec3(0.46+0.30*h,0.12+0.28*r,-0.22)*run*0.9);
  float mind=uThink*up(0.42,0.80,was.y)*step(0.15,r); float oa=h*TAU+uPh*(0.45+0.35*floor(s*3.0)/2.0),tl=(floor(s*3.0)-1.0)*0.42; vec3 orb=vec3(cos(oa),0.0,sin(oa))*(0.60+0.10*floor(s*3.0)+0.035*(r-0.5)); orb.y+=0.03*(h1(i+20.0)-0.5); orb.yz*=rot(tl); orb.xy*=rot(tl*0.7); orb+=vec3(0.0,0.60,-0.08); mind=mind*mind*(3.0-2.0*mind); p=mix(p,orb,mind);
  vec4 q=proj(p*1.02+vec3(0.0,0.1,0.0)); gl_Position=q; vec3 N=normalize(ball(i+40.0)+vec3(0.0,0.0,0.4)); float glint=pow(max(0.0,sin(uT*(0.8+1.5*r)+i)),14.0),a=max(off*sin(run*PI)*(0.35+0.65*s),mind)*up(0.0,0.6,uBorn),l=0.28+0.5*max(dot(N,vec3(-0.50,0.64,0.58)),0.0)+1.1*glint+0.35*exp(-run*7.0); vec3 col=mix(vec3(0.34,0.50,0.88),vec3(0.86,0.94,1.0),clamp(l*0.8,0.0,1.0))*l; if(uDay>0.5) col=mix(vec3(0.10,0.13,0.22),vec3(0.55,0.68,0.95),clamp(l*0.7,0.0,1.0)); vC=vec4(col*a,a*(uDay>0.5?0.85:0.55)); gl_PointSize=clamp(pix(0.0060+0.0085*s*s*s,q.w),1.2,7.0); }`, 'dust');
    return () => { kit.dark(); figure.cast(n * 3, 1, null, skin); kit.lit(); figure.draw(n * 3, 1, null, skin); g.behind(true); dust(N, null, grains); g.behind(false); };
  } });
