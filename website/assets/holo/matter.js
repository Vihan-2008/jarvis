/* What the realistic holograms are lit and made of, written once: open space around them, metal, glass and shadows.

   Each hologram stands in the same place: a small hard sun high on the left, a blue planet close below whose light fills
   the shadows, and the galaxy glowing behind. By day it stands in a bright white room instead, as the page does.
   A drawing gets it with `const M = HoloMatter(g)` and puts M.LIGHT in front of its fragment shader:

     sky(r, s)                        what is seen in direction r, softened by s (0 a mirror, 1 everything at once)
     sun(r, s)                        the sun in that direction, on its own
     skin(n, v, colour, metal, rough, open, lit)   the light a surface sends to the eye. open: how much sky reaches it, lit: how much sun
     finish(c)                        from light to what the page shows
     shade(p, n)                      how much of the sun reaches that place, past what is in the way (0..1)
   Solid things are drawn with M.solid(vs, fs, name). The vertex shader ends with `put(p, n)`: the place and the normal as the
   viewer sees them; the fragment shader finds them in vW and vN. Each is drawn twice: `cast` as the sun sees it, between
   M.dark() and M.lit(), then `draw`. M.block is a box with its edges taken off.
   All directions are as the viewer sees them: x right, y up, z to you. */
window.HoloMatter = g => {
  const { gl } = g;
  const LIGHT = `
const vec3 SUN=vec3(-0.5016,0.6430,0.5788),EARTH=vec3(0.2425,-0.9701,0.0);
#define ZERO min(0,int(uT))
float fbm(vec3 p){return n3(p)*0.52+n3(p*2.03+7.1)*0.27+n3(p*4.1+3.7)*0.14+n3(p*8.3+1.9)*0.07;}
float sun(vec3 r,float s){float k=2.2/(0.0004+s*s*0.55),d=dot(r,SUN)-1.0; return exp(d*k)*min(k*0.045,26.0)+exp(d*(60.0/(1.0+s*8.0)))*0.13;}
vec3 space(vec3 r,float s){
  /* the galaxy: unresolved stars, brightest behind the hologram, with dust in front */
  float b=dot(r,vec3(0.50,0.83,0.25)),w=0.30+s*0.5,veil=s<0.35?fbm(r*2.3+2.0):0.5,back=dn(-1.0,0.35,r.z); float band=exp(-b*b/(w*w));
  vec3 c=vec3(0.010,0.012,0.018)+vec3(0.30,0.33,0.40)*back*(0.35+0.9*veil)+mix(vec3(0.42,0.47,0.62),vec3(0.98,0.90,0.82),veil)*band*(0.05+0.5*back)*(0.2+1.6*veil*veil);
  if(s<0.35) c*=1.0-0.8*up(0.46,0.70,fbm(r*4.1+9.0))*exp(-b*b*9.0);
  /* the planet close below, as from a low orbit: sea, cloud, and air glowing along its edge */
  float a=acos(clamp(dot(r,EARTH),-1.0,1.0)),R=1.30,soft=0.008+s*0.7; vec3 x=normalize(r-EARTH*dot(r,EARTH)+1e-5); float k=clamp(sin(min(a,R))/sin(R),0.0,1.0),low=k*k*k; vec3 n=normalize(x*k-EARTH*sqrt(1.0-k*k));
  float day=0.35+0.65*up(-0.7,0.7,dot(x,SUN)),cloud=0.40; if(s<0.35){ vec3 m=n*vec3(3.0,3.0,3.0)+vec3(uT*0.006,0.0,4.0); cloud=up(0.42,0.76,fbm(m+1.3*fbm(m*0.7+5.0))); }
  vec3 land=mix(mix(vec3(0.018,0.045,0.10),vec3(0.20,0.32,0.46),low),vec3(0.62,0.66,0.71),cloud*(0.55+0.45*low))+vec3(0.34,0.44,0.56)*pow(k,14.0);
  c=mix(c,land*day,dn(R-soft,R+soft,a)); c+=vec3(0.42,0.66,1.0)*exp(-abs(a-R)/(0.022+s*0.3)-max(a-R,0.0)*4.0)*day*1.1;
  return c;}
vec3 room(vec3 r,float s){
  /* a white studio: a bright ceiling panel, pale walls that darken to the floor line, a floor that catches the light again, two dark curtains */
  float e=0.02+s*0.8,y=r.y+0.10; vec3 wall=mix(vec3(0.34,0.36,0.40),vec3(0.93,0.94,0.96),up(-0.05-s*0.5,0.62+s*0.4,y)),floor_=mix(vec3(0.10,0.11,0.14),vec3(0.74,0.76,0.80),up(0.0,0.95+s*0.4,-y));
  vec3 c=mix(floor_,wall,up(-e,e,y)); float x=r.x*0.94+r.z*0.34; c*=1.0-(0.72*exp(-pow((x-0.72)/(0.10+s*0.4),2.0))+0.60*exp(-pow((x+0.80)/(0.13+s*0.4),2.0)))*(1.0-0.75*s)*up(-0.95,-0.4,y);
  float panel=dn(0.34-e*0.5,0.34+e,max(abs(dot(r,vec3(0.86,0.0,-0.5))+0.24)*0.62,abs(dot(r,vec3(-0.18,0.52,-0.3))-0.02)*1.9))*up(0.1,0.5,r.y); return c+vec3(1.3,1.3,1.27)*panel*(1.0-0.65*s);}
vec3 sky(vec3 r,float s){return uDay>0.5?room(r,s):space(r,s);}
vec3 SUNLIGHT(){return uDay>0.5?vec3(1.6,1.55,1.5):vec3(3.3,3.1,2.85);}
vec3 skin(vec3 n,vec3 v,vec3 base,float metal,float rough,float open,float lit){
  float nv=max(dot(n,v),0.02),nl=max(dot(n,SUN),0.0),a=max(rough*rough,0.012),a2=a*a; vec3 h=normalize(SUN+v),f0=mix(vec3(0.045),base,metal); float nh=max(dot(n,h),0.0),lh=max(dot(SUN,h),0.0);
  float d=a2/(3.1416*pow(nh*nh*(a2-1.0)+1.0,2.0)),vis=0.25/max(mix(nl,1.0,a*0.5)*mix(nv,1.0,a*0.5),0.02); vec3 F=f0+(1.0-f0)*pow(1.0-lh,5.0); float most=mix(6.0,0.26,up(0.07,0.20,rough)),glare=d*vis; glare/=1.0+glare/most; vec3 direct=(base*(1.0-metal)*0.318+F*glare)*nl*lit*SUNLIGHT();
  vec4 q=rough*vec4(-1.0,-0.0275,-0.572,0.022)+vec4(1.0,0.0425,1.04,-0.04); float a4=min(q.x*q.x,exp2(-9.28*nv))*q.x+q.y; vec2 ab=vec2(-1.04,1.04)*a4+q.zw; vec3 r=reflect(-v,n);
  float hide=clamp(pow(nv+open,exp2(-16.0*rough-1.0))-1.0+open,0.0,1.0); return direct+sky(r,rough)*(f0*ab.x+ab.y)*hide*mix(1.0,open,0.5)+base*(1.0-metal)*sky(n,1.0)*open*(uDay>0.5?0.62:1.0);}
/* a film curve that keeps the hue; by night it also undoes the page's own softening of bright light */
vec3 finish(vec3 c){c=max(c,0.0); c=(c*(2.51*c+0.03))/(c*(2.43*c+0.59)+0.14); c=pow(clamp(c,0.0,1.0),vec3(0.4545)); return uDay>0.5?c:c/(1.0-0.3*max(c.r,max(c.g,c.b)));}
`;
  /* ---- solid things, and the shadows they throw on each other ---- */
  const S = 768, FROM = `
const vec3 SX=normalize(cross(vec3(0.0,1.0,0.0),vec3(-0.5016,0.6430,0.5788))),SY=cross(vec3(-0.5016,0.6430,0.5788),SX);
vec3 fromSun(vec3 p){return vec3(dot(p,SX),dot(p,SY),-dot(p,vec3(-0.5016,0.6430,0.5788)))/1.9;}
`, SHADE = FROM + `uniform highp sampler2DShadow uShade;
float shade(vec3 p,vec3 n){ vec3 q=fromSun(p+n*0.012)*0.5+0.5; q.z-=0.0022; float w=h2(gl_FragCoord.xy)*TAU,s=0.0; for(int i=0;i<4;i++){ float a=w+float(i)*2.4,r=0.0012+0.0011*float(i); s+=texture(uShade,vec3(q.xy+vec2(cos(a),sin(a))*r,q.z)); } return s*0.25; }
`;
  const map = gl.createTexture(), hold = gl.createFramebuffer(); let back = null, view = null;
  gl.bindTexture(gl.TEXTURE_2D, map); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, S, S);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  g.made.push(() => { gl.deleteTexture(map); gl.deleteFramebuffer(hold); });
  const M = {
    LIGHT, SHADE,
    solid(vs, fs, name) {
      const draw = g.mesh('out vec3 vW,vN; void put(vec3 p,vec3 n){vW=p;vN=n;gl_Position=projR(p);}' + vs, LIGHT + SHADE + 'in vec3 vW,vN; out vec4 o;' + fs, name);
      const cast = g.mesh(FROM + 'void put(vec3 p,vec3 n){gl_Position=vec4(fromSun(p),1.0);}' + vs, 'void main(){}', name + ' shadow');
      return { draw: (n, inst, v, vao, mode) => draw(n, inst, { uShade: 2, ...v }, vao, mode), cast };
    },
    dark() {
      back = gl.getParameter(gl.DRAW_FRAMEBUFFER_BINDING); view = gl.getParameter(gl.VIEWPORT);
      gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, null); gl.bindFramebuffer(gl.FRAMEBUFFER, hold); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, map, 0);
      gl.viewport(0, 0, S, S); g.solid(true); gl.clear(gl.DEPTH_BUFFER_BIT);
    },
    lit() { gl.bindFramebuffer(gl.FRAMEBUFFER, back); gl.viewport(...view); gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, map); gl.activeTexture(gl.TEXTURE0); },
    /* corners as signs and the face each belongs to: place = sign * (half - bevel * (1 - |face|)). 132 of them. */
    block() {
      const P = [], N = [], at = (s, k) => { P.push(...s); N.push(...[0, 1, 2].map(i => i === k ? s[i] : 0)); }, quad = (a, b, c, d) => { for (const [s, k] of [a, b, c, a, c, d]) at(s, k); };
      for (let k = 0; k < 3; k++) { const i = (k + 1) % 3, j = (k + 2) % 3, v = (a, b, c) => { const s = []; s[k] = a; s[i] = b; s[j] = c; return s; };
        for (const a of [-1, 1]) { quad([v(a, -1, -1), k], [v(a, 1, -1), k], [v(a, 1, 1), k], [v(a, -1, 1), k]);
          for (const b of [-1, 1]) { quad([v(a, b, -1), k], [v(a, b, 1), k], [v(a, b, 1), i], [v(a, b, -1), i]); if (k === 0) for (const c of [-1, 1]) for (const q of [0, 1, 2]) at([a, b, c], q); } } }
      return [new Float32Array(P), new Float32Array(N)];
    },
  };
  /* A mesh made of parts that each move on their own (their places are worked out in the drawing, as rows of a matrix).
     turned(outline, samples): a body turned round z. outline(angle) gives its section there as [radius, z] points, closed.
     ball(r) and bar() (a unit box with bevelled edges) go in as they are. */
  M.parts = () => {
    const P = [], N = [], K = [];
    const tri = (a, b, c, part, kind, n) => {
      if (!n) { const u = [0, 1, 2].map(i => b[i] - a[i]), v = [0, 1, 2].map(i => c[i] - a[i]), w = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], l = Math.hypot(...w); if (l < 1e-12) return; const q = w.map(x => x / l); n = [q, q, q]; }
      [a, b, c].forEach((p, i) => { P.push(...p); N.push(...n[i]); K.push(part, kind); });
    };
    const at = (p, a, m) => { const x = p[0] * Math.cos(a), y = p[0] * Math.sin(a); return m ? m([x, y, p[1]]) : [x, y, p[1]]; };
    return {
      turned(part, kind, outline, samples, smooth, move) {
        for (let i = 0; i < samples; i++) { const a0 = i / samples * 2 * Math.PI, a1 = (i + 1) / samples * 2 * Math.PI, s0 = outline(a0), s1 = outline(a1);
          for (let j = 0; j < s0.length; j++) { const k = (j + 1) % s0.length, A = at(s0[j], a0, move), B = at(s0[k], a0, move), C = at(s1[k], a1, move), D = at(s1[j], a1, move);
            if (!smooth) { tri(A, C, B, part, kind); tri(A, D, C, part, kind); continue; }
            const dr = s0[k][0] - s0[j][0], dz = s0[k][1] - s0[j][1], l = Math.hypot(dr, dz) || 1, turn = a => { const q = [-dz / l * -1, -dr / l]; return move ? (o => move([q[0] * Math.cos(a), q[0] * Math.sin(a), q[1]]).map((x, i) => x - o[i]))(move([0, 0, 0])) : [q[0] * Math.cos(a), q[0] * Math.sin(a), q[1]]; }, n0 = turn(a0), n1 = turn(a1);
            tri(A, B, C, part, kind, [n0, n0, n1]); tri(A, C, D, part, kind, [n0, n1, n1]); } }
      },
      ball(part, kind, r, across = 32, move) {
        const v = (i, j) => { const a = i / across * 2 * Math.PI, b = j / (across / 2) * Math.PI; return [Math.sin(b) * Math.cos(a), Math.sin(b) * Math.sin(a), Math.cos(b)]; };
        for (let i = 0; i < across; i++) for (let j = 0; j < across / 2; j++) { const q = [v(i, j), v(i, j + 1), v(i + 1, j + 1), v(i + 1, j)], p = q.map(x => { const y = x.map(z => z * r); return move ? move(y) : y; }); tri(p[0], p[1], p[2], part, kind, [q[0], q[1], q[2]]); tri(p[0], p[2], p[3], part, kind, [q[0], q[2], q[3]]); }
      },
      bar(part, kind, bevel = 0.16) { const [s, n] = M.block(); for (let i = 0; i < s.length; i += 3) { for (let k = 0; k < 3; k++) { P.push(s[i + k] * (1 - (k === 0 ? 0.004 : bevel) * (1 - Math.abs(n[i + k])))); N.push(n[i + k]); } K.push(part, kind); } },
      done() { return { count: P.length / 3, vao: g.vao([[new Float32Array(P), 3], [new Float32Array(N), 3], [new Float32Array(K), 2]]) }; },
    };
  };
  return M;
};
