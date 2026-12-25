/* The Architect: blocks of clear glass and brushed gold that keep building themselves into another structure. At rest a cube
   of four dimensions, turning; a shell that moves with your voice; a sponge of cubes whose layers turn while it thinks;
   a twisting tower that speaks. The glass bends the light that passes through each block. */
NovaCore.add({ id: 'architect', tilt: 0.34, spin: 0.16, turn: 0.5, glow: 0.07, halo: 0, scale: 0.9, zoom: 1.06,
  make(g) {
    const N = 480, M = HoloMatter(g), shell = [], sponge = [];
    /* the shell: rows of blocks round a ball, as many in each as fit */
    const rows = 16, girth = [...Array(rows)].map((_, i) => Math.sin((i + 0.5) / rows * Math.PI)), all = girth.reduce((a, b) => a + b), many = girth.map(s => Math.max(3, Math.round(s / all * N)));
    many[rows >> 1] += N - many.reduce((a, b) => a + b);
    many.forEach((n, i) => { for (let k = 0; k < n; k++) shell.push((i + 0.5) / rows * Math.PI, (k + (i % 2) * 0.5) / n * 2 * Math.PI, Math.PI * girth[i] / n * 0.93, 0); });
    const cells = (x, y, z, s, d) => { if (!d) return sponge.push(x, y, z, s * 0.468); for (let a = -1; a < 2; a++) for (let b = -1; b < 2; b++) for (let c = -1; c < 2; c++) if (!a + !b + !c < 2) cells(x + a * s / 3, y + b * s / 3, z + c * s / 3, s / 3, d - 1); };
    cells(0, 0, 0, 1.56, 2); while (sponge.length < N * 4) sponge.push(0, 0, 0, 0);
    const [corner, face] = M.block(), blocks = g.vao([[corner, 3], [face, 3], [new Float32Array(shell), 4, 1], [new Float32Array(sponge), 4, 1]]);
    const block = M.solid(`layout(location=0) in vec3 aS; layout(location=1) in vec3 aN; layout(location=2) in vec4 aShell; layout(location=3) in vec4 aCell;
out vec3 vL; flat out vec3 vX,vY,vH; flat out vec4 vI;
float snap(float x){x=clamp(x,0.0,1.0);return 1.0-pow(1.0-x,3.0)*cos(x*5.0);}
vec3 four(int m){vec4 q=vec4(float(m&1),float((m>>1)&1),float((m>>2)&1),float((m>>3)&1))*2.0-1.0; float a=uPh*0.36,b=uPh*0.24; q.xw*=rot(a); q.yz*=rot(b); q.zw*=rot(a*0.6+1.0); return q.xyz*1.06/(2.55-q.w);}
void turn(inout vec3 p,int k,float a){ if(k==0) p.yz*=rot(a); else if(k==1) p.zx*=rot(a); else p.xy*=rot(a); }
void main(){ int id=gl_InstanceID; float i=float(id),h=h1(i);
  float w1=snap(uListen*1.5-h*0.5),w2=snap(uThink*1.5-h*0.5),w3=snap(uSpeak*1.5-h*0.5),ws=max(1.0,w1+w2+w3),w0=max(0.0,1.0-w1-w2-w3); w0/=max(ws,1.0);w1/=ws;w2/=ws;w3/=ws;
  /* the cube of four dimensions: 32 edges of 15 blocks */
  int e=id%32,ax=e/8,m=e%8,lo=(m&((1<<ax)-1))|((m>>ax)<<(ax+1)),j=id/32; vec3 A=four(lo),B=four(lo|(1<<ax)); float k=(float(j)+0.5)/15.0,len=length(B-A),fat=0.021+0.017*length(mix(A,B,k));
  vec3 p=mix(A,B,k)*w0,x=(B-A)/len*w0,y=normalize(mix(A,B,k)+0.001)*w0,s=vec3(len/15.0*0.43,fat,fat)*w0;
  /* the shell */
  vec3 n=vec3(sin(aShell.x)*cos(aShell.y),cos(aShell.x),sin(aShell.x)*sin(aShell.y)); float wave=uVoice*(0.55*sin(n.y*6.0-uT*8.0)+0.45*sin(dot(n,vec3(0.6,0.3,0.74))*9.0+uT*6.0)),off=0.03*sin(uT*0.8+h*TAU)+0.17*wave;
  p+=n*(1.05+off)*w1; x+=vec3(-sin(aShell.y),0.0,cos(aShell.y))*w1; y+=n*w1; s+=vec3(aShell.z,0.05,PI/16.0*0.5*0.93)*w1;
  /* the sponge: one of its nine layers turns all the way round, then another */
  float beat=uT*0.42,b=floor(beat),f=fract(beat); f=f*f*f*(f*(f*6.0-15.0)+10.0); int k3=int(mod(b,3.0)),layer=int(floor(h1(b+3.0)*2.999))-1; vec3 c=aCell.xyz,cx=vec3(1.0,0.0,0.0),cy=vec3(0.0,1.0,0.0); if(int(floor(c[k3]/0.52+0.5))==layer){ turn(c,k3,f*TAU); turn(cx,k3,f*TAU); turn(cy,k3,f*TAU); }
  p+=c*w2; x+=cx*w2; y+=cy*w2; s+=vec3(aCell.w)*w2;
  /* the tower: 24 floors of 20 */
  float l=floor(i/20.0),u=l/23.0,a=(mod(i,20.0)+0.5*mod(l,2.0))/20.0*TAU+u*1.5+0.35*sin(uT*0.5+u*3.0),yy=u*2.0-1.0; float r=(0.25+0.40*pow(1.0-u,1.7)+0.035*sin(u*12.0))*(1.0+uVoice*0.42*sin(u*7.0-uT*9.0)); vec3 out_=vec3(cos(a),0.0,sin(a));
  p+=vec3(out_.x*r,yy*1.16,out_.z*r)*w3; x+=vec3(-out_.z,0.0,out_.x)*w3; y+=vec3(0.0,1.0,0.0)*w3; s+=vec3(PI*r/20.0*0.9,0.041,0.055+0.05*h)*w3;
  /* between two structures the blocks fly free, turning */
  float go=max(max(4.0*w1*(1.0-w1),4.0*w2*(1.0-w2)),max(4.0*w3*(1.0-w3),1.0-uBorn)); go=clamp(go,0.0,1.0); p+=ball(i)*go*(0.10+0.32*h);
  x=normalize(x+0.0001); x=normalize(x+cross(ball(i+9.0),x)*go*1.4); vec3 z=normalize(cross(x,y+vec3(0.0003,0.0007,0.0001))); y=cross(z,x); mat3 T=mat3(x,y,z); s*=uBorn;
  float bevel=min(0.0085,min(s.x,min(s.y,s.z))*0.3); vec3 q=aS*(s-bevel*(1.0-abs(aN))); vL=q; vH=s; vX=uRot*x; vY=uRot*y; vI=vec4(h,h1(i+77.0),length(p),w0);
  put(uRot*(T*q+p),uRot*(T*aN)); }`,
      `in vec3 vL; flat in vec3 vX,vY,vH; flat in vec4 vI;
void main(){ vec3 n=normalize(vN),v=normalize(vec3(0.0,0.0,CAM)-vW); float lit=shade(vW,n),gold=step(0.76,vI.x),open=mix(0.75,1.0,vI.w)*(0.55+0.45*up(0.2,1.1,length(vW))); vec3 c; mat3 T=mat3(vX,vY,cross(vX,vY));
  float pulse=pow(0.5+0.5*sin(vI.z*7.0-uT*2.6+vI.y),10.0);
  if(gold>0.5){ vec3 l=vL*vec3(1.0,140.0,140.0); float grain=n3(l*vec3(9.0,1.0,1.0)+vI.y*50.0)-0.5; c=skin(normalize(n+(T*vec3(0.0,0.6,0.8))*grain*0.07),v,vec3(1.0,0.70,0.36),1.0,0.27+0.12*grain,open,lit); }
  else { /* glass: into the block, off its far walls, and out again */
    float nv=max(dot(n,v),0.0),F=0.04+0.96*pow(1.0-nv,5.0); vec3 q=vL,d=refract(-v,n,0.67)*T,through=vec3(1.0),seen=vec3(0.0),tint=vec3(2.1,1.15,0.85); float far=0.0;
    for(int i=0;i<3;i++){ vec3 t=(sign(d)*vH-q)/(d+vec3(equal(d,vec3(0.0)))*1e-5); float s=min(t.x,min(t.y,t.z)); vec3 m=-sign(d)*vec3(equal(t,vec3(s))); q+=d*s; far+=s; vec3 w=refract(d,m,1.5); float f=dot(w,w)<0.01?1.0:0.04+0.96*pow(1.0-abs(dot(w,m)),5.0);
      if(f<0.999) seen+=through*(1.0-f)*(sky(T*w,i==0?0.06:0.36)+SUNLIGHT()*sun(T*w,0.10)*lit*0.6); through*=f; if(f<0.05) break; d=reflect(d,m); }
    seen+=through*sky(T*d,0.5)*0.6; if(uDay<0.5) seen*=0.07+0.72*dot(seen,vec3(0.3,0.5,0.2)); vec3 deep=exp(-far*tint*1.7); vec3 r=reflect(-v,n);
    c=seen*deep*(1.0-F)*mix(0.45,1.0,open)+(sky(r,0.03)*open+SUNLIGHT()*sun(r,0.07)*lit)*F*1.15+vec3(0.55,0.80,1.0)*deep*(pulse*0.09*(1.0-uDay)+uSpeak*uVoice*pulse*0.24); }
  o=vec4(finish(c),1.0)*up(0.0,0.3,uBorn); }`, 'blocks');
    return () => { M.dark(); block.cast(132, N, null, blocks); M.lit(); block.draw(132, N, null, blocks); g.solid(false); };
  } });
