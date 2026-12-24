/* Mercury: a body of liquid metal adrift in space. The surface is found by marching a ray through merging drops; what it shows
   is what stands around it: the sun, the planet below, the galaxy, and its own other drops. */
NovaCore.add({ id: 'mercury', turn: 0.5, nod: 0.3, glow: 0.16, halo: 0, scale: 0.8, zoom: 1.22,
  make(g) {
    const metal = g.full(HoloMatter(g).LIGHT + `
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.0)/k;return min(a,b)-h*h*k*0.25;}
vec4 D[7]; mat3 inv; float ring_,chop;
void place(){ float sp=uThink*uThink*(3.0-2.0*uThink),out_=uSpeak*uVoice;
  for(int i=0;i<7;i++){ float f=float(i),q=uT*0.42+f*1.9,a=f*2.399+uPh*(0.34+0.05*f);
    vec3 near=vec3(sin(q*1.1+f),cos(q*0.9+f*2.0),sin(q*0.7+f*3.0))*0.23*(1.0+out_*0.5*h1(f+30.0)); vec3 far=vec3(cos(a),sin(f*1.7+uPh*0.3)*0.5,sin(a))*(0.66+0.27*h1(f+50.0));
    D[i]=vec4(mix(near,far,sp),mix(0.42+0.06*sin(q),0.12+0.15*h1(f+2.0),sp)); }
  D[0]=vec4(mix(D[0].xyz,vec3(0.0),sp),mix(D[0].w,0.36,sp)); }
/* waves on the metal: standing ones while it hears you (as on a loudspeaker), travelling ones from the front while it speaks */
float waves(vec3 p){ vec3 n=normalize(p); float w=0.0;
  if(chop>0.001){ float k=17.0,s=0.0; s+=cos(dot(n,vec3(0.0,0.526,0.851))*k); s+=cos(dot(n,vec3(0.0,-0.526,0.851))*k); s+=cos(dot(n,vec3(0.526,0.851,0.0))*k); s+=cos(dot(n,vec3(-0.526,0.851,0.0))*k); s+=cos(dot(n,vec3(0.851,0.0,0.526))*k); s+=cos(dot(n,vec3(0.851,0.0,-0.526))*k);
    float a=0.5+s/12.0; w+=chop*(a*a*1.7-0.45)*(0.75+0.25*sin(uT*5.0+n.x*2.0)); }
  if(ring_>0.001){ float d=length(p-inv*vec3(0.0,-0.05,0.95)); w+=ring_*sin(d*19.0-uT*13.0)*exp(-d*0.55); }
  return w; }
float map(vec3 p){ float d=9.0,k=mix(0.44,0.17,uThink); for(int i=0;i<7;i++) d=smin(d,length(p-D[i].xyz)-D[i].w,k);
  if(d<0.3){ d-=0.022*sin(p.x*2.6+uT*0.8)*sin(p.y*3.0-uT*0.7)*sin(p.z*2.8+uT*0.5); d-=waves(p); } return d; }
/* by night the space it mirrors is dark, so a wide soft light above it makes it read as metal, and the planet's blue is kept low */
vec3 silver(vec3 w){ vec3 c=sky(w,0.0); if(uDay>0.5) return c; c=mix(vec3(dot(c,vec3(0.3,0.5,0.2))),c,0.40)*0.72; float a=dot(w,vec3(-0.42,0.78,0.46)); return c+vec3(0.74,0.77,0.82)*(up(-0.05,0.9,a)*0.10+up(0.55,0.80,a)*0.20); }
void main(){ inv=transpose(uRot); place(); ring_=uSpeak*(0.004+0.034*uVoice); chop=uListen*(0.018+0.10*uVoice);
  vec2 q=vP/uFit; float big=0.55+0.45*uBorn,px=2.0*CAM/(uFit.y*uRes.y*big),slow=mix(0.86,0.62,min(1.0,(chop+ring_)*14.0));
  vec3 p=inv*vec3(0.0,0.0,CAM)/big,d=normalize(inv*vec3(q,-1.0)),through=vec3(1.0),c=vec3(0.0); float b=dot(p,d),R=1.42,s=b*b-dot(p,p)+R*R,cover=1.0; if(s<0.0){o=vec4(0.0);return;} s=sqrt(s);
  /* the eye's ray, then what it mirrors: twice, so that drops show in one another */
  for(int m=ZERO;m<3;m++){ float t=m==0?-b-s:0.03,end=m==0?-b+s:1.9,near=9.0,at=t; bool hit=false; int most=m==0?84:m==1?30:16;
    for(int i=ZERO;i<most;i++){ float h=map(p+d*t); if(h<near){near=h;at=t;} if(h<px*0.25){hit=true;break;} t+=max(h*slow,m==0?0.0:0.012); if(t>end) break; }
    if(!hit&&m==0){ if(near>px){o=vec4(0.0);return;} cover=1.0-near/px; t=at; hit=true; }
    if(!hit){ vec3 w=uRot*d; c+=through*(silver(w)+SUNLIGHT()*sun(w,0.012+px*float(m)*3.0)); through=vec3(0.0); break; }
    p+=d*t; vec3 n=vec3(0.0); float e=max(0.0018,px*0.8); for(int i=ZERO;i<4;i++){ vec3 u=0.5773*(2.0*vec3((((i+3)>>1)&1),((i>>1)&1),(i&1))-1.0); n+=u*map(p+u*e); } n=normalize(n); if(dot(n,d)>0.0) n=normalize(n-d*dot(n,d)*1.02);
    float f=pow(1.0-max(0.0,-dot(n,d)),5.0); through*=mix(vec3(0.80,0.81,0.835),vec3(1.0),f); d=reflect(d,n); p+=n*px; }
  c+=through*sky(uRot*d,0.6)*0.5; o=vec4(finish(c),1.0)*cover*uBorn; }`, 'metal');
    return () => metal();
  } });
