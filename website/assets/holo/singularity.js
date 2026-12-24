/* Singularity: light really is bent here. Each pixel sends a ray past the hole and lets its pull curve it. */
NovaCore.add({ id: 'singularity', tilt: 0.2, turn: 0.45, nod: 0.3, glow: 0.3, scale: 0.8, wide: 1,
  make(g) {
    const hole = g.full(`
float ring(float a,float per){return n3(vec3(a,per,0.0));}
/* noise that joins up with itself going round */
float around(float r,float a,float per,float s){float x=(a/TAU+0.5)*per,i=floor(x),f=x-i;f=f*f*(3.0-2.0*f);float y=floor(r),g=r-y;g=g*g*(3.0-2.0*g);float b=mod(i+1.0,per);i=mod(i,per);
  return mix(mix(h2(vec2(i+s,y)),h2(vec2(b+s,y)),f),mix(h2(vec2(i+s,y+1.0)),h2(vec2(b+s,y+1.0)),f),g);}
vec4 matter(vec3 c,vec3 toward,float seed,float inner,float outer,float fast){
  float r=length(c.xz); if(r<inner||r>outer) return vec4(0.0); float a=atan(c.z,c.x),w=fast*2.6/pow(r,1.5),lum=0.0,grain=0.0;
  for(int i=0;i<2;i++){float ph=fract(uPh*0.07+float(i)*0.5),m=1.0-abs(ph*2.0-1.0),th=mod(a+w*(ph-0.5)*14.3+float(i)*2.1+PI,TAU)-PI; float in_=uT*0.22;
    float n=around(r*5.0+in_*3.0,th,14.0,seed)*0.45+around(r*13.0+in_*6.0,th,34.0,seed+9.0)*0.35+around(r*34.0,th,60.0,seed+23.0)*0.3;
    vec2 cell=vec2(r*13.0+in_*5.0,(th/TAU+0.5)*220.0),id=floor(cell),fr=fract(cell)-0.5; float sp=h2(id+seed);
    grain+=m*step(0.86,sp)*exp(-dot(fr*vec2(3.2,2.4),fr*vec2(3.2,2.4))*2.2)*(0.6+0.9*sin(uT*4.0+sp*90.0)*0.5+0.4); lum+=m*pow(n,2.4)*2.6;}
  float edge=up(inner,inner*1.18,r)*dn(outer*0.5,outer,r),heat=pow(inner/r,1.5);
  /* now and then a stream of matter winds inward */
  float arm=a+log(r)*3.4-uT*0.9+seed,stream=pow(max(0.0,cos(arm*0.5)),42.0)*up(0.0,0.6,sin(uT*0.5+seed));
  vec3 vel=normalize(vec3(-c.z,0.0,c.x)); float d=dot(vel,toward),beam=pow(clamp(1.0+0.34*d,0.4,1.5),2.6);
  vec3 col=mix(vec3(0.42,0.2,1.0),vec3(0.05,0.72,1.0),up(0.16,0.42,heat)); col=mix(col,vec3(0.93,0.98,1.0),up(0.42,0.95,heat));
  float hear=pow(0.5+0.5*sin(r*3.6+uT*7.0),3.0)*uListen*(0.35+1.3*uVoice);
  float i=(lum*(0.1+0.62*heat)+grain*(0.7+0.9*heat)+stream*0.7+hear*0.5)*edge*beam*(1.0-0.45*uListen);
  return vec4(col*i*1.25,clamp(lum*0.7+0.1,0.0,0.85)*edge);}
float stars(vec3 d){vec3 q=d*80.0,i=floor(q); float h=h2(i.xy+i.z*7.31); vec3 f=fract(q)-0.5; return step(0.985,h)*exp(-dot(f,f)*26.0)*(0.4+h1(h*99.0));}
void main(){
  float fall=clamp(uSleep*1.04,0.0,1.0),S=0.2*mix(0.05,1.0,uBorn*uBorn*(3.0-2.0*uBorn))*pow(1.0-fall,1.4); vec2 q=vP/uFit; vec3 col=vec3(0.0); float al=0.0;
  vec2 px=(gl_FragCoord.xy-uRes*0.5); float one=exp(-dot(px,px)/(1.6+260.0*fall*(1.0-fall)*4.0)); 
  if(S>0.0025){
    mat3 inv=transpose(uRot); vec3 ro=inv*vec3(0.0,0.0,CAM)/S,rd=normalize(inv*vec3(q,-1.0));
    /* listening: the disc leans towards you. Swirls faster as it collapses */
    float lean=uListen*0.5+sin(uT*0.23)*0.05; ro.yz*=rot(-lean); rd.yz*=rot(-lean); ro.xy*=rot(0.16); rd.xy*=rot(0.16); float sw=fall*7.0; ro.xz*=rot(sw); rd.xz*=rot(sw);
    float b=dot(ro,rd),R=9.4,disc=b*b-dot(ro,ro)+R*R; vec3 p=ro,v=rd; 
    if(disc>0.0){ p=ro+rd*(-b-sqrt(disc)); vec3 hv=cross(p,v); float hh=dot(hv,hv); p+=v*h2(gl_FragCoord.xy)*0.1;
      vec3 n1=normalize(vec3(0.75,0.62,0.25)),n2=normalize(vec3(-0.6,0.55,0.6)),n3_=normalize(vec3(0.1,0.35,-0.95)); float cl=99.0;
      for(int i=0;i<76;i++){ float r2=dot(p,p),r=sqrt(r2); cl=min(cl,r); if(r<1.0){al=1.0;break;} if(r>R+0.3||al>0.985) break;
        float dt=clamp(r*0.12,0.06,0.75); if(r<3.2) dt*=0.8; vec3 np=p+v*dt; v+=-1.5*hh*np/pow(dot(np,np),2.5)*dt; vec4 m;
        if(p.y*np.y<0.0){m=matter(mix(p,np,p.y/(p.y-np.y)),-v,3.0,2.5,7.4,1.0); m*=1.0-uThink*0.35; col+=(1.0-al)*m.rgb; al+=(1.0-al)*m.a;}
        if(uThink>0.02){ for(int k=0;k<3;k++){ vec3 n=k==0?n1:k==1?n2:n3_; float a0=dot(p,n),a1=dot(np,n); if(a0*a1<0.0){ vec3 c=mix(p,np,a0/(a0-a1)),x=normalize(cross(n,vec3(0.0,0.0,1.0))),y=cross(n,x); float o=k==0?3.6:k==1?4.9:6.2;
            m=matter(vec3(dot(c,x),0.0,dot(c,y)),-v,30.0+float(k)*11.0,o,o+1.15,(k==1?-2.6:3.4)); m*=uThink; m.rgb=(m.rgb*2.2+m.a*(k==1?vec3(0.5,0.25,1.0):vec3(0.1,0.6,1.0))*0.9); col+=(1.0-al)*m.rgb; al+=(1.0-al)*m.a*0.6;}}}
        p=np; }
      if(al<0.98) col+=vec3(0.55,0.9,1.0)*exp(-pow((cl-1.6)/0.07,2.0))*0.4*(1.0-al); if(al<0.98) col+=vec3(0.7,0.85,1.0)*stars(normalize(v))*(1.0-al)*0.9;
    } else col+=vec3(0.7,0.85,1.0)*stars(rd)*0.9;
    col*=uBorn; }
  col+=vec3(1.0)*one*(up(0.55,0.95,fall)*1.6); o=vec4(col,al*step(0.0025,S)*uBorn);}`, 'singularity');
    const beam = g.dots(`void main(){float i=float(gl_VertexID),h=h1(i),r=h1(i+3.3); float k=fract(h+uT*(0.34+0.3*r)); vec3 b=vec3(uAim,0.0),a=normalize(b)*0.5; vec3 d=normalize(b-a),s=vec3(-d.y,d.x,0.0);
      float w=(1.0-k)*(1.0-k)*0.14+0.015,an=h1(i+9.0)*TAU+k*9.0-uT*3.0; vec3 p=mix(a,b,k)+s*sin(an)*w*r+vec3(0.0,0.0,1.0)*cos(an)*w*r+s*sin(k*PI)*0.22; gl_Position=projR(p);
      float on=uDo*up(0.0,0.12,k)*step(k,uDo*1.1); vC=vec4(mix(vec3(0.95,1.0,1.0),vec3(0.1,0.72,1.0),h)*on*(0.16+0.5*r*r),0.0); gl_PointSize=max(1.5,pix(0.009+0.02*r*r*r*r,gl_Position.w));}`, 'beam');
    /* the jets: matter thrown out along both poles, as far as the voice is loud */
    const POLE=`vec3 pole(vec3 p){p.xy*=rot(-0.16);p.yz*=rot(uListen*0.5+sin(uT*0.23)*0.05);return p;} float reach(){return 0.75+0.75*uVoice;}`;
    const jets = g.dots(POLE+`void main(){float i=float(gl_VertexID),h=h1(i),r=h1(i+3.0),s=h1(i+6.0),k=fract(h+uT*(0.9+0.7*r)),d=step(0.5,s)*2.0-1.0; float y=0.42+k*reach(),w=(0.02+0.17*k)*sqrt(r)*1.3,a=h1(i+11.0)*TAU+k*5.0-uT*4.0;
      vec4 c=proj(pole(vec3(cos(a)*w,y*d,sin(a)*w))); gl_Position=c; float l=uSpeak*up(0.0,0.16,k)*pow(1.0-k,1.1)*(0.45+0.8*uVoice)*(0.65+0.35*sin(k*16.0-uT*18.0)); vC=vec4(mix(vec3(0.95,1.0,1.0),vec3(0.15,0.5,1.0),k)*l*0.6,0.0); gl_PointSize=max(1.5,pix(0.011+0.016*r*r*r,c.w));}`,'jets');
    const cores = g.ribbons(POLE+`vec3 curve(float k,int id){float d=id==0?1.0:-1.0;return pole(vec3(0.0,(0.4+k*reach())*d,0.0));} void look(float k,int id,out vec4 c,out float px){float l=uSpeak*(0.4+0.8*uVoice)*pow(1.0-k,1.3)*up(0.0,0.2,k)*(0.7+0.3*sin(k*13.0-uT*16.0)); c=vec4(mix(vec3(0.9,1.0,1.0),vec3(0.2,0.6,1.0),k)*l*1.1,0.0);px=9.0+26.0*k;}`,'jet cores');
    return u => { hole(); if (u.uSpeak > 0.02 && u.uSleep < 0.1) { cores(2, 40); jets(9000); } if (u.uDo > 0.01) beam(5200); };
  } });
