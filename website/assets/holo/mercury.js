/* Mercury: a mass of liquid metal. The surface is found by marching a ray through merging drops, then lit by a studio of soft lamps. */
NovaCore.add({ id: 'mercury', turn: 0.5, nod: 0.3, glow: 0.2, scale: 0.72, zoom: 1.22,
  make(g) {
    const metal = g.full(`
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.0)/k;return min(a,b)-h*h*k*0.25;}
vec3 C[7]; float Rr[7]; mat3 inv;
void place(){ float sp=uThink*uThink*(3.0-2.0*uThink); for(int i=0;i<7;i++){float f=float(i),a=f*2.399+uPh*0.55,q=uT*0.5+f*1.9; vec3 near=vec3(sin(q*1.1+f),cos(q*0.9+f*2.0),sin(q*0.7+f*3.0))*0.24; vec3 far=vec3(cos(a),sin(f*1.7+uPh*0.4)*0.62,sin(a))*(0.74+0.18*sin(f*2.0)); C[i]=mix(near,far,sp); Rr[i]=mix(0.42+0.07*sin(q),0.19+0.1*h1(f+2.0),sp);} C[0]=mix(C[0],vec3(0.0),sp); Rr[0]=mix(Rr[0],0.34,sp); }
/* a cloud, sculpted from the same metal */
float cloud(vec3 p){p-=vec3(0.0,0.36,0.0); float w=0.02*sin(uT*0.9); float d=length(p-vec3(-0.48,-0.04,0.0))-0.27; d=smin(d,length(p-vec3(-0.16,0.17+w,0.02))-0.36,0.12); d=smin(d,length(p-vec3(0.26,0.09-w,0.04))-0.31,0.12); d=smin(d,length(p-vec3(0.55,-0.06,0.0))-0.23,0.12); d=smin(d,length(p-vec3(0.05,-0.04,0.18))-0.28,0.14); float floor_=-(p.y+0.2); return -smin(-d,-floor_,0.09);}
float needles(vec3 n){ vec3 q=n*17.0; float a=sin(q.x)*sin(q.y)*sin(q.z)+0.5*sin(q.x*1.7+1.0)*sin(q.y*1.7)*sin(q.z*1.7+2.0); return pow(max(0.0,a),3.0);}
float map(vec3 p){ float d=9.0,k=mix(0.42,0.2,uThink); if(uDo<0.98){for(int i=0;i<7;i++) d=smin(d,length(p-C[i])-Rr[i],k); 
   float ring=uSpeak*uVoice*0.05*sin(length(p-vec3(0.0,-0.1,0.6))*17.0-uT*15.0); d-=0.03*sin(p.x*3.0+uT*1.1)*sin(p.y*3.4-uT*0.9)*sin(p.z*3.1+uT*0.7)+ring;
   if(uListen>0.02&&d<0.35){vec3 n=normalize(p); float face=up(-0.2,0.9,dot(n,normalize(inv*vec3(uLook.x*0.5,-uLook.y*0.4,1.0)))); d-=up(0.08,0.4,uListen)*uListen*needles(n)*(0.08+0.4*uVoice)*(0.25+0.75*face);}}
  if(uDo>0.02) d=mix(d,cloud(p),up(0.0,1.0,uDo)); return d;}
float lamp(vec3 r,vec3 d,float w,float h){vec3 x=normalize(cross(vec3(0.0,1.0,0.0),d)),y=cross(d,x); float f=dot(r,d); if(f<0.02) return 0.0; vec2 q=abs(vec2(dot(r,x),dot(r,y))/f); return dn(w,w+0.12,q.x)*dn(h,h+0.12,q.y);}
vec3 studio(vec3 r){ vec3 c=mix(vec3(0.02,0.025,0.04),vec3(0.42,0.46,0.53),up(-0.35,1.0,r.y)); c+=vec3(0.3,0.33,0.39)*up(-0.2,0.05,r.y)*dn(0.05,0.5,r.y)*(0.6+0.4*sin(atan(r.x,r.z)*3.0+0.6)); c+=vec3(0.05,0.07,0.13)*dn(-1.0,-0.1,r.y); c+=vec3(1.0,1.02,1.06)*lamp(r,normalize(vec3(-0.35,0.95,0.45)),0.75,0.42)*1.9; c+=vec3(0.24,0.42,1.0)*lamp(r,normalize(vec3(1.0,0.1,-0.12)),0.22,1.4)*1.5; c+=vec3(0.8,0.86,0.95)*lamp(r,normalize(vec3(-1.0,0.12,0.1)),0.1,1.5)*1.15; c+=vec3(0.5,0.56,0.66)*lamp(r,normalize(vec3(0.35,0.25,1.0)),0.09,0.9)*0.5; c+=vec3(0.08,0.14,0.32)*pow(max(0.0,1.0-abs(r.y+0.12)*4.0),2.0);
  c+=vec3(0.75,0.85,1.0)*uDo*pow(max(0.0,-r.y),2.0)*step(0.9,h1(floor(uT*9.0)))*step(0.45,sin(uT*1.3))*2.0; return c;}
void main(){ inv=transpose(uRot); place(); vec2 q=vP/uFit; float big=0.55+0.45*uBorn; vec3 ro=inv*vec3(0.0,0.0,CAM)/big,rd=normalize(inv*vec3(q,-1.0)); float b=dot(ro,rd),R=1.42,s=b*b-dot(ro,ro)+R*R; if(s<0.0){o=vec4(0.0);return;} s=sqrt(s); float t=-b-s,end=-b+s,d=1.0,near=9.0; bool hit=false;
  for(int i=0;i<64;i++){ d=map(ro+rd*t); near=min(near,d); if(d<0.0016){hit=true;break;} t+=d*(uListen>0.02?0.55:0.78); if(t>end) break; }
  if(!hit){ float a=dn(0.0,0.012,near); o=vec4(vec3(0.3,0.36,0.46)*a*0.35,a*0.35)*uBorn; return; }
  vec3 p=ro+rd*t; vec2 e=vec2(0.003,-0.003); vec3 n=normalize(e.xyy*map(p+e.xyy)+e.yyx*map(p+e.yyx)+e.yxy*map(p+e.yxy)+e.xxx*map(p+e.xxx));
  float ao=0.0; for(int i=1;i<4;i++){float h=float(i)*0.09; ao+=(h-map(p+n*h))/exp2(float(i));} ao=clamp(1.0-ao*2.6,0.0,1.0);
  vec3 r=reflect(rd,n),w=uRot*r; vec3 c=studio(w); /* one more bounce, so drops mirror each other */ float t2=0.05; bool h2_=false; for(int i=0;i<14;i++){float m=map(p+r*t2); if(m<0.01){h2_=true;break;} t2+=max(m,0.03); if(t2>1.6) break;} if(h2_){vec3 p2=p+r*t2; vec3 n2=normalize(e.xyy*map(p2+e.xyy)+e.yyx*map(p2+e.yyx)+e.yxy*map(p2+e.yxy)+e.xxx*map(p2+e.xxx)); c=studio(uRot*reflect(r,n2))*vec3(0.7,0.74,0.8);}
  float fr=pow(1.0-max(0.0,dot(n,-rd)),5.0); c=c*mix(vec3(0.84,0.86,0.9),vec3(1.0),fr)*mix(0.35,1.0,ao); c+=vec3(0.02,0.03,0.05); c+=uSpeak*uVoice*vec3(0.1,0.16,0.34)*(0.3+fr); o=vec4(c*uBorn,uBorn);}`, 'metal');
    const rain = g.ribbons(`vec3 curve(float k,int id){float i=float(id),h=h1(i),s=1.0+0.6*h1(i+3.0),f=fract(uT*s*0.9+h); vec3 p=vec3((h1(i+5.0)*2.0-1.0)*0.68,0.12-f*1.25,(h1(i+8.0)*2.0-1.0)*0.32); return p-vec3(0.03,0.1,0.0)*k*s;} void look(float k,int id,out vec4 c,out float px){float i=float(id),f=fract(uT*(1.0+0.6*h1(i+3.0))*0.9+h1(i)); c=vec4(vec3(0.62,0.76,1.0)*0.95*uDo*up(0.0,0.1,f)*dn(0.7,1.0,f)*(1.0-k*0.7),0.0); px=2.2;}`, 'rain');
    const bolt = g.ribbons(`vec3 curve(float k,int id){float slot=floor(uT*1.6),s=slot*7.0+float(id)*3.0; float b=float(id); vec3 a=vec3(-0.15+0.4*h1(slot),0.14,0.2); float kk=id==0?k:0.3+0.2*b+k*0.35; vec3 p=a+vec3((h1(slot+3.0)-0.5)*0.5*kk,-1.05*kk,0.0); float st=kk*13.0; vec3 z=mix(vec3(h1(floor(st)+slot*17.0)),vec3(h1(floor(st)+1.0+slot*17.0)),fract(st))-0.5; p.x+=z.x*0.2*up(0.0,0.1,kk); if(id>0) p.x+=(h1(s)-0.5)*1.3*k+0.12*(h1(floor(k*7.0)+s)-0.5); return transpose(uRot)*p;}
      void look(float k,int id,out vec4 c,out float px){float f=fract(uT*1.6),on=step(0.35,h1(floor(uT*1.6)+5.0)); float l=on*uDo*exp(-f*7.0)*(0.7+0.3*sin(uT*120.0))*(id==0?1.0:0.5*(1.0-k)); c=vec4(vec3(0.82,0.9,1.0)*l*3.0,0.0); px=id==0?7.0:3.0;}`, 'lightning');
    return u => { metal(); if (u.uDo > 0.05) { rain(150, 2); bolt(4, 30); } };
  } });
