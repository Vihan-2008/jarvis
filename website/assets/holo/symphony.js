/* Symphony: sheets of fine silk thread, tied at both ends. Each thread is shaded as a real fibre, with the light running
   along it as it bends, and those in front hide those behind. Every thread answers one pitch of the voice, and while it
   thinks the skein winds itself into a knot. */
NovaCore.add({ id: 'symphony', tilt: 0.12, turn: 0.4, glow: 0.08, halo: 0, wide: 1.2, scale: 0.96,
  make(g) {
    const COUNT = 1200, threads = g.ribbons(`const float N=${COUNT}.0; const vec3 L=vec3(-0.5016,0.6430,0.5788);
float band(float f){return (0.5+0.5*sin(uT*(3.0+f*11.0)+f*23.0))*(0.6+0.4*sin(uT*1.9+f*9.0));}
/* each thread sits a hair beside its even place, so the weave never shimmers */
vec2 place(float i){ float s=(i+0.5+(h1(i)-0.5)*1.7)/N; return vec2(floor((i+0.5)/N*5.0),clamp(fract((i+0.5)/N*5.0)+(h1(i)-0.5)*0.012,0.0,1.0)); }
vec3 curve(float k,int id){ float i=float(id); vec2 w=place(i); float sh=w.x,u=w.y,t=uT*0.30,x=k*2.0-1.0,e=pow(max(0.0,1.0-x*x),0.9),loose=h1(i+5.0)-0.5;
  /* five sheets, full in the middle, like the lines of a magnet */
  float a=sh*1.2566+x*1.5+t*0.5+(u-0.5)*1.25+0.5*sin(x*2.2-t*1.3+sh*2.0),r=(0.16+0.66*pow(u,0.8))*(1.0+0.22*sin(x*3.0+t*1.7+sh*1.7+u*1.6))*(1.0+0.05*sin(uT*0.75)),speak=uSpeak*uVoice,hear=uListen*uVoice;
  r*=1.0+hear*0.40*cos(a*2.0)+0.10*uListen; r+=loose*0.012; vec3 p=vec3(x*1.42,cos(a)*r*e,sin(a)*r*e); p+=e*vec3(0.0,0.17*sin(x*2.6+t*2.0+u)+0.010*loose*sin(x*9.0+i),0.12*cos(x*2.0-t*1.4));
  /* a voice runs through the cloth as waves: slow and wide in the low threads, quick and small in the high ones */
  p.yz+=vec2(cos(a),sin(a))*e*(speak*band(u)*(0.34-0.16*u)*sin(x*(4.0+u*9.0)-uT*(6.0+6.0*u)+sh*1.7)+hear*0.13*band(u)*sin(x*6.0+uT*7.0+u*3.0));
  /* thinking: wound into a knot that turns */
  float th=(x+1.0)*PI*2.0+uPh*0.35,W=0.06+0.19*u+loose*0.010,q3=th*1.5+sh*1.2566+u*2.2+uPh*0.8; vec3 c=vec3(cos(th)*(0.8+0.3*cos(1.5*th)),sin(th)*(0.8+0.3*cos(1.5*th)),0.42*sin(1.5*th)),rad=vec3(cos(th),sin(th),0.0),kn=c+rad*cos(q3)*W+vec3(0.0,0.0,sin(q3)*W); float tk=uThink*uThink*(3.0-2.0*uThink); return mix(p,kn,tk)*mix(0.4,1.0,uBorn); }
void look(float k,int id,out vec4 c,out float px){ float i=float(id); vec2 w=place(i); float sh=w.x,u=w.y,x=k*2.0-1.0,h=h1(i+2.0); vec3 q=uRot*gP,T=normalize(uRot*(curve(min(k+0.006,1.0),id)-curve(max(k-0.006,0.0),id))),V=normalize(vec3(0.0,0.0,CAM)-q),H=normalize(L+V),H2=normalize(vec3(0.75,-0.45,0.5)+V);
  float hue=mix(x,-cos(PI*x),uThink)+0.30*sin(uT*0.23+sh); vec3 dye=mix(vec3(0.03,0.50,0.36),vec3(0.05,0.26,0.72),up(-0.65,0.25,hue)); dye=mix(dye,vec3(0.40,0.12,0.66),up(0.0,0.85,hue)); dye=mix(dye,vec3(0.74,0.20,0.42),0.55*up(0.55,1.15,hue)*u); dye*=0.72+0.55*h;
  /* silk: bright across the light, with one sharp highlight in white and a second in its own colour */
  float tl=dot(T,L),d=sqrt(max(0.0,1.0-tl*tl)),h0=dot(T,H),h2_=dot(T,H2)+0.08*(h-0.5),s1=pow(max(0.0,1.0-h0*h0),90.0),s2=pow(max(0.0,1.0-h2_*h2_),26.0); float tie=mix(up(0.0,0.16,k)*up(0.0,0.16,1.0-k),1.0,uThink); s1*=tie; s2*=tie; float deep=mix(0.42,1.0,up(-0.75,0.65,q.z))*(0.62+0.38*u);
  float on=uSpeak*uVoice*band(u)+0.5*uListen*uVoice*band(1.0-u),run=pow(0.5+0.5*sin(x*PI-uT*0.8+sh*1.3),6.0); vec3 col=dye*(0.16+0.85*d*d)*deep*(uDay>0.5?1.25:1.45)+mix(dye,vec3(1.0,0.97,0.92),0.75)*s1*0.62*deep+dye*s2*0.95*deep; col+=mix(dye*2.2,vec3(0.8,0.95,1.0),0.25)*(on*0.42+run*(0.05+0.18*uThink)); col=col/(1.0+0.32*max(col.r,max(col.g,col.b)));
  float ends=mix(up(0.0,0.05,k)*up(0.0,0.05,1.0-k),1.0,up(0.6,1.0,uThink)); float al=max(ends*up(0.0,0.4,uBorn),0.02); c=vec4(pow(max(col,0.0),vec3(0.80))*al,al); px=(1.45+0.95*h1(i+9.0))*mix(0.35,1.0,ends); }`, 'threads',
      `in vec4 vC; in float vS; out vec4 o; void main(){ float s=min(abs(vS),1.0); o=vec4(vC.rgb/vC.a*(1.06-0.42*s*s),1.0); }`);
    /* (nothing is thrown away in the thread's fragment stage: a discard there makes a full knot four times as slow to draw) */
    return () => { g.solid(true); threads(COUNT, 150); g.solid(false); };
  } });
