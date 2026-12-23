/* Symphony: thousands of fine threads of light. Each thread answers one pitch of the voice. */
NovaCore.add({ id: 'symphony', tilt: 0.12, turn: 0.4, glow: 0.3, wide: 1.25,
  make(g) {
    const threads = g.ribbons(`uniform float uN; 
      float band(float f){return (0.5+0.5*sin(uT*(3.0+f*17.0)+f*41.0))*(0.6+0.4*sin(uT*1.9+f*9.0));}
      vec3 curve(float k,int id){float i=float(id),s=(i+0.5)/uN,sh=floor(s*5.0),u=fract(s*5.0),t=uT*0.35; float x=k*2.0-1.0,e=pow(max(0.0,1.0-x*x),0.9);
        /* five sheets of silk, tied at both ends and full in the middle, like the lines of a magnet */
        float a=sh*1.2566+x*1.5+t*0.5+(u-0.5)*1.25+0.5*sin(x*2.2-t*1.3+sh*2.0),r=(0.2+0.62*pow(u,0.7))*(1.0+0.22*sin(x*3.0+t*1.7+sh*1.7+u*1.6)); float breathe=1.0+0.07*sin(uT*0.75);
        float speak=uSpeak*uVoice,hear=uListen*uVoice,bass=uDo*(0.55+0.45*sin(uT*3.3)),hi=uDo2;
        r*=breathe*(1.0+bass*0.3*cos(x*2.4)+hear*0.5*cos(a*3.0)); 
        vec3 p=vec3(x*1.42+0.1*sin(u*5.0+t+sh),cos(a)*r*e,sin(a)*r*e); p+=e*vec3(0.0,0.17*sin(x*2.6+t*2.0+u),0.12*cos(x*2.0-t*1.4));
        p.y+=e*(bass*0.2*sin(x*2.1-uT*2.2)); 
        float f=u; p.yz+=vec2(cos(a),sin(a))*e*(speak*band(f)*0.42*sin(x*(5.0+f*26.0)-uT*(7.0+9.0*f)+sh)+hear*0.2*band(f)*sin(x*7.0+uT*8.0+f*3.0)+hi*0.13*(0.4+0.6*band(f))*sin(x*(34.0+f*30.0)-uT*17.0+u*9.0+sh));
        /* thinking: wound into a knot that turns */
        float th=(x+1.0)*PI*2.0+uPh*0.35; float w=0.07+0.2*u; float q3=th*1.5+sh*1.2566+u*2.2+uPh*0.8; vec3 c=vec3(cos(th)*(0.8+0.3*cos(1.5*th)),sin(th)*(0.8+0.3*cos(1.5*th)),0.42*sin(1.5*th)); vec3 rad=normalize(vec3(cos(th),sin(th),0.0)); vec3 kn=c+rad*cos(q3)*w+vec3(0.0,0.0,1.0)*sin(q3)*w; float tk=uThink*uThink*(3.0-2.0*uThink); p=mix(p,kn,tk);
        return p*(0.3+0.7*uBorn)*vec3(1.0,1.12-0.16*uDo,1.0);}
      void look(float k,int id,out vec4 c,out float px){float i=float(id),s=(i+0.5)/uN,sh=floor(s*5.0),u=fract(s*5.0),x=k*2.0-1.0,h=h1(i); vec3 q=uRot*gP; vec3 aur=mix(vec3(0.05,0.95,0.68),vec3(0.12,0.6,1.0),up(-0.5,0.35,x+0.35*sin(uT*0.3+sh))); aur=mix(aur,vec3(0.72,0.3,1.0),up(0.1,0.95,x+0.3*sin(uT*0.23+sh*2.0))); aur=mix(aur,vec3(1.0,0.45,0.75),0.35*up(0.55,1.0,x)*u);
        float run=pow(0.5+0.5*sin(x*4.0-uT*(0.9+1.6*uVoice)+h*2.0+sh*1.3),5.0),on=uSpeak*uVoice*band(u)+0.6*uListen*uVoice+uDo2*0.35*band(u)+uDo*0.2; float ends=mix(up(0.0,0.1,k)*up(0.0,0.1,1.0-k),1.0,uThink*0.9); float front=0.4+0.6*up(-0.9,0.9,q.z);
        float edge=0.6+1.6*pow(abs(u*2.0-1.0),9.0); float l=(0.2+0.42*run+0.8*on)*ends*front*edge*(0.5+0.8*h)*uBorn; c=vec4(mix(aur,vec3(1.0),clamp(run*0.2+on*0.35,0.0,0.6))*l*0.85,0.0); px=1.05+0.5*h;}`, 'threads');
    const motes = g.dots(`void main(){float i=float(gl_VertexID),h=h1(i),r=h1(i+4.0); vec3 p=ball(i)*(0.5+1.3*r)*vec3(1.25,0.8,0.7)+flow(vec3(i*0.13,uT*0.12,h*9.0))*0.6; gl_Position=proj(p); vC=vec4(mix(vec3(0.2,0.9,0.85),vec3(0.65,0.45,1.0),up(-1.0,1.0,p.x))*(0.06+0.2*pow(0.5+0.5*sin(uT*(0.5+h)+i),4.0))*uBorn,0.0); gl_PointSize=max(1.5,pix(0.008+0.012*r*r*r,gl_Position.w));}`, 'motes');
    return () => { threads(900, 170, { uN: 900 }); motes(700); };
  } });
