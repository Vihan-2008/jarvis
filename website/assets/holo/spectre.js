/* Spectre: a faceless figure of particles. Its surface comes from JARVIS's own sculpted bust, with the face smoothed away. */
NovaCore.add({ id: 'spectre', turn: 0.75, nod: 0.28, glow: 0.24, zoom: 1.06,
  make(g) {
    const f = window.HoloBust, bin = atob(f.packed), by = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) by[i] = bin.charCodeAt(i);
    const c = f.corners, n = f.triangles, pos = new Int16Array(by.buffer, 0, c * 3), nrm = new Int8Array(by.buffer, c * 6, c * 3), tri = new Uint16Array(by.buffer, c * 9 + (c * 9) % 2, n * 3);
    let sd = 7; const R = () => (sd = (sd * 1664525 + 1013904223) >>> 0) / 4294967296, V = (i, a) => pos[i * 3 + a] / 16000, cum = new Float32Array(n); let sum = 0;
    for (let t = 0; t < n; t++) { const [i, j, k] = [tri[t * 3], tri[t * 3 + 1], tri[t * 3 + 2]], a = [0, 1, 2].map(x => V(j, x) - V(i, x)), b = [0, 1, 2].map(x => V(k, x) - V(i, x)); sum += Math.hypot(a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]) * (V(i, 1) > -0.45 ? 1.7 : 1); cum[t] = sum; }
    const N = 150000, P = new Float32Array(N * 3), M = new Float32Array(N * 3);
    for (let q = 0; q < N; q++) { const x = R() * sum; let lo = 0, hi = n - 1; while (lo < hi) { const m = (lo + hi) >> 1; cum[m] < x ? lo = m + 1 : hi = m; } let u = R(), v = R(); if (u + v > 1) { u = 1 - u; v = 1 - v; } const T = [tri[lo * 3], tri[lo * 3 + 1], tri[lo * 3 + 2]]; for (let a = 0; a < 3; a++) { P[q * 3 + a] = V(T[0], a) * (1 - u - v) + V(T[1], a) * u + V(T[2], a) * v; M[q * 3 + a] = nrm[T[0] * 3 + a] / 127; } }
    const body = g.vao([[P, 3], [M, 3]]);
    const figure = g.dots(`layout(location=0) in vec3 aP; layout(location=1) in vec3 aN;
      float tuck(){return clamp(2.17-uAim.x,0.0,0.62);} /* a narrow screen: the arm comes in, so it can still point across at the window */
      float maskZ(vec2 q){float a=pow(abs(q.x)/0.47,2.4),b=pow(abs(q.y-0.2)/0.76,2.6);return -0.16+0.585*sqrt(max(1.0-a-b,0.0004));}
      float hex(vec2 p){p=abs(p);return max(dot(p,vec2(0.5,0.8660254)),p.x);}
      void main(){ float i=float(gl_VertexID),h=h1(i),r=h1(i+3.0),s=h1(i+8.0); vec3 p=aP,n=normalize(aN);
        /* no face: everything between brow and chin sinks into one smooth curve, and the ears lie flat */
        float m=up(0.02,0.2,p.z)*up(-0.46,-0.3,p.y)*dn(0.5,0.7,p.y)*dn(0.3,0.41,abs(p.x)),e=0.02; vec3 g=normalize(vec3(maskZ(p.xy-vec2(e,0.0))-maskZ(p.xy+vec2(e,0.0)),maskZ(p.xy-vec2(0.0,e))-maskZ(p.xy+vec2(0.0,e)),2.0*e)); float even=mix(1.0,clamp(n.z/max(g.z,0.3),0.0,1.25),m); p.z=mix(p.z,maskZ(p.xy),m); n=normalize(mix(n,g,m));
        float ear=up(0.36,0.45,abs(p.x))*up(-0.12,0.02,p.y)*dn(0.42,0.56,p.y); p.x=mix(p.x,sign(p.x)*min(abs(p.x),0.415),ear); n=normalize(mix(n,normalize(vec3(p.x,0.0,p.z*0.7+0.05)),ear)); vec3 was=p;
        /* the pattern on the blank face while it speaks: hexagons that turn and open with the voice */
        vec2 fq=vec2(p.x,p.y-0.13)*vec2(1.0,0.82); float fr=length(fq),an=atan(fq.y,fq.x),face=m*dn(0.32,0.42,fr); vec2 t1=rot(uT*0.5)*fq,t2=rot(-uT*0.8+1.0)*fq; float sz=0.18+0.1*uVoice; 
        float pat=exp(-pow((hex(t1)-sz)/0.008,2.0))+exp(-pow((hex(t2)-sz*0.6)/0.008,2.0))+exp(-pow((fr-sz*1.42)/0.006,2.0))*0.8+0.8*exp(-pow((abs(sin(an*3.0+uT*0.5))*fr)/0.01,2.0))*step(sz*0.6,fr)*step(fr,sz*1.4)+exp(-pow((hex(t1*1.0)-sz*0.25)/0.009,2.0)); pat*=face*uSpeak*(0.5+0.8*uVoice);
        /* always coming apart: grains leave the back and the far shoulder, drift, and return as new ones */
        float low=dn(-1.15,-0.62,p.y),away=max(max(low,up(0.05,0.5,p.x*0.75-p.z*0.55)),0.25*step(0.9,s)),run=fract(uT*(0.05+0.07*r)+s*7.0),goes=step(0.6,h)*away; float patch_=up(0.5,0.68,n3(p*3.2+vec3(0.0,-uT*0.22,uT*0.1))); goes=max(goes,patch_*0.55*step(0.35,h));
        p+=goes*run*(n*0.16+flow(p*2.2+uT*0.2)*0.55+vec3(0.5+0.4*h,0.16+0.3*r,-0.2)*run*1.0);
        /* thinking: the crown opens and its light circles the head */
        float mind=uThink*up(0.3,0.75,was.y)*step(0.45,r); float oa=h*TAU+uPh*(0.5+0.6*s),tl=(floor(s*3.0)-1.0)*0.55; vec3 orb=vec3(cos(oa)*(0.68+0.16*s),0.0,sin(oa)*(0.68+0.16*s)); orb.yz*=rot(tl); orb.xy*=rot(tl*0.8); orb+=vec3(0.0,0.52,-0.05)+flow(vec3(i,uT,0.0)*0.7)*0.06; p=mix(p,orb,mind*mind*(3.0-2.0*mind));
        /* the pose: lean in to listen, turn to the window it means */
        float hw=up(-0.52,-0.2,was.y); vec3 nk=vec3(0.0,-0.45,-0.1); float ty=uDo*0.62+hw*(uLook.x*0.25+uDo*0.2)+sin(uT*0.31)*0.04,tp=hw*(uListen*0.12-uDo*0.06)+uListen*0.05; p-=nk; n.xz*=rot(ty); p.xz*=rot(ty); p.yz*=rot(tp); p.xy*=rot(hw*uListen*0.16); p+=nk; p.x-=uDo*(0.38-0.45*tuck()); p.y+=0.012*sin(uT*0.9)*(1.0-low);
        /* sleep: everything lets go at once, from the top down; birth is the same in reverse */
        float gone=clamp(max(uSleep,1.0-uBorn)*1.7-(0.7-0.35*(was.y+1.0))*0.7-0.2*h,0.0,1.0); p+=gone*(flow(p*1.6+vec3(0.0,uT*0.25,s))*2.6+ball(i)*0.35*r+vec3(0.35,0.35,0.0)*gone);
        vec4 c=proj(p*1.02+vec3(0.0,0.1,0.0)); gl_Position=c; vec3 N=uRot*n; float key=max(dot(N,normalize(vec3(-0.55,0.55,0.62))),0.0),rim=pow(1.0-clamp(N.z,0.0,1.0),2.0),back=step(-0.05,N.z);
        float band=exp(-pow((was.y+1.3-fract(uT*0.11)*2.9)/0.05,2.0)),hear=pow(0.5+0.5*sin(length(was-vec3(0.0,0.1,0.5))*13.0-uT*8.0),7.0)*uListen*(0.1+1.3*uVoice);
        float l=(0.05+0.62*key*key+0.34*rim)*mix(back,1.0,max(goes*run,mind))*(1.0-0.62*face*uSpeak)+band*0.35+hear*0.6+pat*3.4+mind*0.16; l*=even; l*=mix(1.0,sin(run*PI)*1.2,goes)*(1.0-low*0.7)*(0.45+1.1*s*s); l=mix(l,0.4*s,gone)*(1.0-gone*0.75*up(0.5,1.0,max(uSleep,1.0-uBorn)));
        vec3 col=mix(vec3(0.22,0.4,1.0),vec3(0.75,0.9,1.0),clamp(l*0.6,0.0,1.0)); col=mix(col,N.x>0.0?vec3(0.62,0.42,1.0):vec3(0.2,0.9,1.0),rim*0.45); col=mix(col,vec3(0.85,0.97,1.0),clamp(pat,0.0,1.0)); vC=vec4(col*l,0.0); gl_PointSize=max(1.3,pix(0.0085+0.011*s*s*s+0.004*pat,c.w));}`, 'figure');
    /* the arm that points: the same grains, along a shoulder, an elbow and a hand with one finger out */
    const arm = g.dots(`float tuck(){return clamp(2.17-uAim.x,0.0,0.62);} /* a narrow screen: the arm comes in, so it can still point across at the window */
      vec3 bone(vec3 a,vec3 b,float r0,float r1,float k,float an,out vec3 n){vec3 d=normalize(b-a),x=normalize(cross(d,vec3(0.0,0.0,1.0))),y=cross(d,x);n=x*cos(an)+y*sin(an);return mix(a,b,k)+n*mix(r0,r1,k);}
      void main(){float i=float(gl_VertexID),h=h1(i),r=h1(i+2.0),s=h1(i+5.0),an=h1(i+9.0)*TAU,k=h1(i+13.0); float tk=tuck(),sh=0.38-0.45*tk; vec3 A=vec3(0.62-0.1*tk,-0.8,0.1),B=vec3(1.02-0.55*tk,-0.66-0.1*tk,0.62),C=vec3(1.24-tk,-0.14-0.2*tk,0.74),dir=normalize(vec3(uAim.x-0.3+sh+0.7*tk,uAim.y-0.25*tk,0.3)-C),n,p; vec3 H=C+dir*0.13; vec3 side=normalize(cross(dir,vec3(0.0,0.0,1.0)));
        if(h<0.36) p=bone(A,B,0.16,0.108,k,an,n); else if(h<0.39) {n=ball(i+3.0);p=B+n*0.1;} else if(h<0.7) p=bone(B,C,0.108,0.062,k,an,n); else if(h<0.72) {n=ball(i+5.0);p=C+n*0.064;} else if(h<0.84) {p=bone(C,H,0.06,0.07,k,an,n);} else if(h<0.9) p=bone(H+side*0.035,H+side*0.03+dir*0.2,0.021,0.012,k,an,n); else {float f=floor((h-0.9)*40.0); vec3 b0=H+side*(0.012-0.03*f)+vec3(0.0,0.0,0.03); p=bone(b0,b0+dir*0.06+vec3(0.0,-0.045,0.02),0.02,0.017,k,an,n);}
        float come=up(0.35+0.35*k*step(0.4,h),1.0,uDo),run=fract(uT*0.2+s*5.0),loose=step(0.75,r); p+=loose*run*(n*0.05+vec3(-0.12,0.1,0.0)*run); p=mix(vec3(0.5,-0.9,0.1)+ball(i)*0.5,p,come); p.x-=uDo*sh; vec4 c=projR(p*1.02+vec3(0.0,0.1,0.0)); gl_Position=c; float rim=pow(1.0-abs(n.z),1.6),key=max(dot(n,normalize(vec3(-0.5,0.6,0.6))),0.0);
        float l=(0.05+0.5*key*key+0.36*rim)*step(-0.1,n.z)*(0.45+1.1*s*s)*0.5*(1.0-0.6*step(0.36,h)*step(h,0.39))*come*(1.0-loose*run)*up(0.0,0.12,k+step(0.36,h)); vC=vec4(mix(vec3(0.22,0.4,1.0),vec3(0.75,0.92,1.0),clamp(l*0.7,0.0,1.0))*l,0.0); gl_PointSize=max(1.3,pix(0.0085+0.01*s*s*s,c.w));}`, 'arm');
    return u => { figure(N, null, body); if (u.uDo > 0.02) arm(34000); };
  } });
