/* Seraph: six wings of real feathers on arms of gold, round a small star. Every feather is a curved plate with a shaft and
   barbs; light falls on it, shines through it, and it throws its shadow on the next. While it thinks the feathers let go
   and turn as three wheels in one another, then find their places again. */
NovaCore.add({ id: 'seraph', turn: 0.5, nod: 0.25, glow: 0.10, halo: 0, zoom: 1.0, scale: 0.86,
  make(g) {
    const M = HoloMatter(g), LAY = [22, 24, 30, 34, 38], list = [];
    for (const pair of [0, 1, 2]) LAY.forEach((n, l) => { for (let i = 0; i < n; i++) for (const side of [-1, 1]) list.push(pair, side, l, (i + 0.5) / n); });
    const N = list.length / 4, wings = g.vao([[new Float32Array(list), 4, 1]]), FEATHER = 9 * 4 * 6, PLAIN = 5 * 2 * 6, TUBE = 88, ROUND = 10, FRAME = TUBE * ROUND * 6;
    const WING = `const float D=0.01745329; float open_(){return clamp(0.66+0.05*sin(uT*0.7)+max(max(uListen*0.24,uSpeak*0.31),uThink*0.2),0.0,1.0)*mix(0.15,1.0,uBorn);}
vec2 di(float a){return vec2(cos(a*D),sin(a*D));}
float pick(float pr,float a,float b,float c){return pr<0.5?a:pr<1.5?b:c;}
/* the arm of a wing: where it is at s, folded or open */
vec3 arm(float pr,float s,float op){ float A=pick(pr,64.0,12.0,-46.0),L=pick(pr,0.74,0.72,0.46),F=pick(pr,74.0,52.0,-58.0),Lf=pick(pr,0.5,0.36,0.24); float a0=mix(F,A,op),l=mix(Lf,L,op),bend=mix(-70.0,-34.0,op); vec2 p=vec2(0.105,pick(pr,0.075,0.0,-0.075));
  return vec3(p+di(a0+18.0*op)*l*min(s,0.5)+di(a0+bend*0.75+18.0*op)*l*max(0.0,s-0.5),pick(pr,-0.05,0.0,0.05)); }
/* each wing beats on its own hinge, further out later, and cups forward to listen */
float beat(float pr,float x){ return pick(pr,0.34,0.10,-0.16)-0.42*uListen*(1.0+0.35*uVoice)+(0.13+0.10*uSpeak*uVoice)*sin(uT*1.15-pr*0.7-x*1.6)*(1.0-uThink)+0.25*x*x*(1.0-uListen*1.6); }
vec3 swing(vec3 p,float pr,float a){ float x=p.x-0.10; return vec3(0.10+x*cos(a)+p.z*sin(a),p.y,p.z*cos(a)-x*sin(a)); }
`;
    const plume = M.solid(WING + `layout(location=0) in vec4 aI; uniform float uFine; out vec2 vQ; flat out vec4 vK; void main(){ int q=gl_VertexID/6,c=gl_VertexID%6; ivec2 e=c==0?ivec2(0,0):c==1||c==3?ivec2(1,0):c==2||c==5?ivec2(0,1):ivec2(1,1); if(c==3) e=ivec2(1,0); if(c==4) e=ivec2(1,1); if(c==5) e=ivec2(0,1);
  float x=(float(q%int(uFine*2.0+2.0))+float(e.x))/(uFine+1.0)-1.0,k=(float(q/int(uFine*2.0+2.0))+float(e.y))/(uFine*4.0+5.0),pr=aI.x,sd=aI.y,ly=aI.z,s=aI.w,id=float(gl_InstanceID),h=h1(id+0.5); float op=clamp(open_()+(h-0.5)*0.03,0.0,1.0);
  float A=pick(pr,64.0,12.0,-46.0),inner=A-pick(pr,78.0,62.0,34.0),outer=A+pick(pr,10.0,2.0,-14.0),ang=mix(mix(-99.0,-84.0,s)+pick(pr,0.0,4.0,10.0),mix(inner,outer,pow(s,0.85)),op)+(h-0.5)*2.5+uListen*uVoice*6.0*sin(id*2.7+uT*(5.0+4.0*h))+uSpeak*uVoice*4.0*sin(s*6.0-uT*7.0);
  float len=(ly<0.5?0.94:ly<1.5?0.70:ly<2.5?0.48:ly<3.5?0.30:0.17)*pick(pr,1.02,0.92,0.74)*(0.66+0.42*sin(s*2.5+0.35))*mix(0.84,1.0,op),wid=len*(ly<0.5?0.066:ly<1.5?0.092:0.135)+0.007;
  /* the feather's own frame: along it, across it, and off its face; it lies a little over the next one, like a shingle */
  vec3 d=vec3(di(ang),0.0),r=vec3(-d.y,d.x,0.0),f=vec3(0.0,0.0,1.0); float lap=0.30; vec3 r1=r*cos(lap)-f*sin(lap); f=cross(d,r1); if(f.z<0.0) f=-f; r=r1; vec3 root=arm(pr,s,op)+vec3(0.0,0.0,0.016*ly+0.012);
  /* thinking: a place on one of three wheels, set like the blades of a turbine */
  float go=up(h*0.4,0.6+h*0.4,uThink),w=floor(mod(id*0.5+0.25,3.0)),many=${N / 3}.0,at=(floor(id/3.0)+0.5)/many*TAU+uPh*(w<0.5?0.55:w<1.5?-0.42:0.33),R=w<0.5?0.44:w<1.5?0.72:1.0; vec3 e0=vec3(cos(at),sin(at),0.0),t0=vec3(-e0.y,e0.x,0.0),z0=vec3(0.0,0.0,1.0); mat3 T=mat3(1.0); T=w<0.5?mat3(rot3(1.25,0.3)):w<1.5?mat3(rot3(0.45,-0.85)):mat3(rot3(-0.75,0.55));
  float p1=0.42; vec3 wd=normalize(t0*0.62+e0*0.80),wr=normalize(t0*cos(p1)+z0*sin(p1)); wr=normalize(wr-wd*dot(wr,wd)); vec3 wf=cross(wd,wr),wroot=e0*R-wd*0.13; float wl=w<0.5?0.25:w<1.5?0.30:0.36,ww=wl*0.115;
  float a0=beat(pr,s); vec3 side=vec3(sd,1.0,1.0); vec3 o_=vec3(0.0); d=(swing(d+vec3(0.10,0.0,0.0),pr,a0)-vec3(0.10,0.0,0.0))*side; r=(swing(r+vec3(0.10,0.0,0.0),pr,a0)-vec3(0.10,0.0,0.0))*side; f=(swing(f+vec3(0.10,0.0,0.0),pr,a0)-vec3(0.10,0.0,0.0))*side; root=swing(root,pr,a0)*side;
  d=normalize(mix(d,T*wd,go)+1e-4); r=mix(r,T*wr,go); r=normalize(r-d*dot(r,d)+1e-5); f=cross(d,r); if(go<0.5&&f.z<0.0) f=-f; root=mix(root,T*wroot,go)*(1.0+0.35*sin(go*PI)); len=mix(len,wl,go); wid=mix(wid,ww,go);
  float prof=pow(max(sin(PI*clamp(k*0.93+0.045,0.0,1.0)),0.0),0.5)*mix(0.66,1.0,k)*(1.0-pow(k,14.0)*0.6),arc=mix(0.10,-0.05,go)*len; float X=x*wid*prof; vec3 p=root+d*len*k+r*X+f*(-arc*k*k-0.9*X*X/max(wid,1e-3)*0.5); vec3 n=normalize(f+d*2.0*arc*k/len+r*0.9*X/max(wid,1e-3));
  p*=mix(0.6,1.0,uBorn); vQ=vec2(x,k); vK=vec4(ly,h,go,wid*prof); put(uRot*p,uRot*n); }`.replace('mat3(rot3(1.25,0.3))', 'wheel(1.25,0.3)').replace('mat3(rot3(0.45,-0.85))', 'wheel(0.45,-0.85)').replace('mat3(rot3(-0.75,0.55))', 'wheel(-0.75,0.55)').replace('void main(){', 'mat3 wheel(float a,float b){return mat3(1.0,0.0,0.0,0.0,cos(a),sin(a),0.0,-sin(a),cos(a))*mat3(cos(b),0.0,-sin(b),0.0,1.0,0.0,sin(b),0.0,cos(b));} void main(){'),
      `in vec2 vQ; flat in vec4 vK; void main(){ vec3 v=normalize(vec3(0.0,0.0,CAM)-vW),n=normalize(vN); float face=dot(n,v)<0.0?-1.0:1.0; n*=face; float x=vQ.x,k=vQ.y,ax=abs(x),lay=vK.x; vec3 along=normalize(dFdx(vW)*dFdy(k)-dFdy(vW)*dFdx(k)+1e-6),across=normalize(cross(n,along));
  /* barbs run out from the shaft towards the tip; here and there they part */
  float b=k*62.0-ax*7.0,fb=fwidth(b),fine=1.0-up(0.35,1.1,fb),barb=sin(b*TAU)*fine,part=n3(vec3(b*0.21+vK.y*50.0,x>0.0?3.0:9.0,vK.y*20.0)),gap=up(0.70,0.80,part)*up(0.25,0.95,ax)*(1.0-up(0.4,1.4,fb*0.5));
  float w=fwidth(x)*1.2,shaft=dn(mix(0.13,0.035,k),mix(0.13,0.035,k)+w,ax)*dn(0.93,1.0,k); n=normalize(n+along*barb*0.16*(1.0-shaft)+across*x/mix(0.13,0.035,k)*0.8*shaft*sign(dot(across,dFdx(vW)*dFdx(x)+dFdy(vW)*dFdy(x))));
  float sunny=dot(n,SUN),lit=shade(vW,sunny>0.0?n:-n),open=mix(0.30,1.0,up(0.0,0.75,k))*mix(1.0,0.8,gap); open=mix(open,0.8,vK.z*0.7);
  vec3 white=uDay>0.5?vec3(0.80,0.79,0.77):vec3(0.165,0.165,0.170); white*=(0.90+0.16*vK.y)*(1.0+0.10*barb)*(1.0-0.45*gap)*mix(vec3(0.94,0.90,0.84),vec3(1.0),up(0.0,0.6,k)); vec3 gold=vec3(1.0,0.74,0.36);
  vec3 c=skin(n,v,mix(white,gold,shaft),shaft,mix(0.46,0.24,shaft),open,lit); c+=white*vec3(1.0,0.90,0.76)*max(0.0,-sunny)*lit*0.16*SUNLIGHT()*(1.0-shaft); c+=white*pow(1.0-max(dot(n,v),0.0),3.0)*sky(-v,1.0)*0.35*open;
  /* the star lights them from inside, and a voice runs outward as light */
  float far=length(vW); vec3 l=-vW/max(far,1e-3); float near=0.075/(far*far+0.05); c+=vec3(1.0,0.72,0.40)*near*(0.30+0.70*abs(dot(n,l)))*mix(white*(uDay>0.5?1.0:2.2),gold*1.2,shaft)*(1.0+0.6*uThink+1.2*uVoice*max(uSpeak,uListen));
  float run=pow(0.5+0.5*sin(far*7.0-uT*7.0),5.0)*uSpeak*(0.05+uVoice)+pow(0.5+0.5*sin(far*4.0-uT*1.3),12.0)*0.10; c+=vec3(1.0,0.80,0.50)*run*(0.10+0.55*shaft+0.22*k*k)*(uDay>0.5?0.4:0.42);
  o=vec4(finish(c),1.0)*uBorn; }`, 'feathers');
    /* the gold: six arms with joints, and three thin rings that turn round the star */
    const frame = M.solid(WING + `out float vS; flat out float vI; void main(){ int q=gl_VertexID/6,c=gl_VertexID%6; vec2 e=c==0?vec2(0.0):c==1||c==3?vec2(1.0,0.0):c==4?vec2(1.0):vec2(0.0,1.0); float s=(float(q/${ROUND})+e.y)/${TUBE}.0,a=(float(q%${ROUND})+e.x)/${ROUND}.0*TAU; int i=gl_InstanceID; vec3 p,n; vS=s; vI=float(i);
  if(i<6){ float pr=float(i/2),sd=float(i%2)*2.0-1.0,op=open_(); float in_=1.0-0.62*uThink; vec3 p0=arm(pr,s,op)*in_,t=normalize(arm(pr,min(s+0.02,1.0),op)-arm(pr,max(s-0.02,0.0),op)); vec3 u=vec3(-t.y,t.x,0.0),w=vec3(0.0,0.0,1.0); float J=min(min(abs(s-0.02),abs(s-0.5)),abs(s-0.965)),b=0.020*mix(1.0,0.42,s); float R=J<0.03?b*0.9+sqrt(max(0.0,0.0009-J*J))*0.62:b*(1.0-0.25*sin(fract(s*2.0)*PI)); if(s<=0.0||s>=1.0) R=0.0; n=u*cos(a)+w*sin(a); R*=mix(0.7,1.0,in_); p=p0+n*R+vec3(0.0,0.0,0.045); float h=beat(pr,s*0.6); p=swing(p,pr,h); n=swing(n+vec3(0.10,0.0,0.0),pr,h)-vec3(0.10,0.0,0.0); p.x*=sd; n.x*=sd; }
  else { float f=float(i-6),A=s*TAU,R=0.105+0.026*f; vec3 e0=vec3(cos(A),sin(A),0.0),z=vec3(0.0,0.0,1.0); n=e0*cos(a)+z*sin(a); p=e0*(R+0.0*f)+e0*cos(a)*0.0035+z*sin(a)*0.0085; float x=uPh*(0.7+0.25*f)+f*1.3,y=uPh*(0.5-0.2*f)+f; p.yz*=rot(x); n.yz*=rot(x); p.xz*=rot(y); n.xz*=rot(y); }
  p*=mix(0.6,1.0,uBorn); put(uRot*p,uRot*n); }`, `in float vS; flat in float vI; void main(){ vec3 v=normalize(vec3(0.0,0.0,CAM)-vW),n=normalize(vN); if(dot(n,v)<0.0) n=-n; float far=length(vW),lit=shade(vW,n); vec3 gold=vec3(1.0,0.72,0.34),l=-vW/max(far,1e-3); vec3 c=skin(n,v,gold,1.0,0.20,0.8,lit); c+=vec3(1.0,0.72,0.40)*gold*0.05/(far*far+0.03)*(0.3+pow(max(dot(n,normalize(l+v)),0.0),20.0)*2.0); o=vec4(finish(c),1.0)*uBorn; }`, 'gold');
    const star = M.solid(`out vec3 vL; void main(){ int q=gl_VertexID/6,c=gl_VertexID%6; vec2 e=c==0?vec2(0.0):c==1||c==3?vec2(1.0,0.0):c==4?vec2(1.0):vec2(0.0,1.0); float b=(float(q/24)+e.y)/12.0*PI,a=(float(q%24)+e.x)/24.0*TAU; vec3 p=vec3(sin(b)*cos(a),cos(b),sin(b)*sin(a)); vL=p; put(p*0.062*uBorn*(1.0+0.12*uVoice*max(uSpeak,uListen)),p); }`, `in vec3 vL; void main(){ vec3 v=normalize(vec3(0.0,0.0,CAM)-vW); float f=max(dot(normalize(vN),v),0.0),q=fbm(vL*3.0+vec3(0.0,uT*0.5,0.0)); vec3 c=mix(vec3(1.0,0.55,0.18),vec3(1.0,0.93,0.76),pow(f,0.6)*(0.6+0.7*q)); o=vec4(c*(uDay>0.5?1.0:1.7+0.8*uVoice*uSpeak+0.4*uThink),1.0)*uBorn; }`, 'star');
    const shine = g.full(`void main(){ vec2 q=vP/uFit*CAM; float r=length(q); o=vec4(vec3(1.0,0.76,0.44)*(exp(-r*9.0)*0.42+exp(-r*3.2)*0.05)*(1.0+0.7*uThink+0.9*uVoice*max(uSpeak,uListen))*uBorn*(1.0-uDay),0.0); }`, 'shine');
    return () => { M.dark(); plume.cast(PLAIN, N, { uFine: 0 }, wings); frame.cast(FRAME, 9); M.lit(); plume.draw(FEATHER, N, { uFine: 1 }, wings); frame.draw(FRAME, 9); star.draw(24 * 12 * 6, 1); g.solid(false); shine(); };
  } });
