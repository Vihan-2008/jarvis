/* Solid shapes, turned by hand: what "show me a 3D shape" pulls up in Talk (nova-pullup.js).
   Every shape is points and small faces worked out here and drawn on a plain canvas: no library, nothing fetched. */
'use strict';
((root) => {
const TAU = Math.PI * 2, { sin, cos, hypot, max, min } = Math;
const minus = (a, b) => a.map((v, i) => v - b[i]), unit = v => { const l = hypot(...v) || 1; return v.map(x => x / l); };
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

/* A skin over a grid of points: at(i, j) gives [point, outward direction]. */
function skin(n, m, at, closed = [true, true]) {
  const points = [], faces = [], w = m + (closed[1] ? 0 : 1);
  for (let i = 0; i < n + (closed[0] ? 0 : 1); i++) for (let j = 0; j < w; j++) points.push(at(i / n, j / m));
  for (let i = 0; i < n; i++) for (let j = 0; j < m; j++) {
    const a = closed[0] ? (i + 1) % n : i + 1, b = closed[1] ? (j + 1) % m : j + 1;
    faces.push([i * w + j, a * w + j, a * w + b, i * w + b]);
  }
  return { points, faces };
}
/* A round tube along a closed or open curve. */
function tube(curve, thick, n, m, closed = true) {
  return skin(n, m, (s, t) => {
    const p = curve(s), T = unit(minus(curve(s + 1e-3), p)), across = Math.abs(T[2]) > .97 ? [1, 0, 0] : [0, 0, 1];
    const u = unit(cross(T, across)), w = cross(T, u), a = t * TAU, out = u.map((v, k) => cos(a) * v + sin(a) * w[k]);
    return [p.map((v, k) => v + thick * out[k]), out];
  }, [closed, true]);
}
/* A line turned around the upright axis: rows of [radius, height, outward radius, outward height]. */
function turned(rows, m = 44) {
  const at = s => { const x = s * (rows.length - 1), i = min(rows.length - 2, x | 0), f = x - i; return rows[i].map((v, k) => v + (rows[i + 1][k] - v) * f); };
  return skin(rows.length - 1, m, (s, t) => { const [r, h, or, oh] = at(s), a = t * TAU; return [[r * cos(a), h, r * sin(a)], [or * cos(a), oh, or * sin(a)]]; }, [false, true]);
}
/* Flat sides: every face has points of its own, so its edges stay sharp. */
function flat(corners, sides) {
  const points = [], faces = [];
  for (const side of sides) {
    const at = side.map(i => corners[i]), middle = at[0].map((_, k) => at.reduce((sum, p) => sum + p[k], 0) / at.length);
    let out = unit(cross(minus(at[1], at[0]), minus(at[2], at[0]))); if (out[0] * middle[0] + out[1] * middle[1] + out[2] * middle[2] < 0) out = out.map(v => -v);
    faces.push(at.map(p => points.push([p, out]) - 1));
  }
  return { points, faces, sharp: true };
}
const line = (a, b, n) => Array.from({ length: n + 1 }, (_, i) => a.map((v, k) => v + (b[k] - v) * i / n));
const G = (1 + Math.sqrt(5)) / 2;
const ICO = [[-1, G, 0], [1, G, 0], [-1, -G, 0], [1, -G, 0], [0, -1, G], [0, 1, G], [0, -1, -G], [0, 1, -G], [G, 0, -1], [G, 0, 1], [-G, 0, -1], [-G, 0, 1]].map(p => p.map(v => v / 1.9));
const SHAPES = {
  knot: ['Trefoil knot', () => tube(s => { const t = s * TAU; return [(sin(t) + 2 * sin(2 * t)) / 3.4, (cos(t) - 2 * cos(2 * t)) / 3.4, -sin(3 * t) / 3.4]; }, .2, 150, 24)],
  ring: ['Ring', () => tube(s => [.72 * cos(s * TAU), .72 * sin(s * TAU), 0], .3, 96, 40)],
  sphere: ['Sphere', () => skin(44, 80, (s, t) => { const a = s * Math.PI, b = t * TAU, p = [sin(a) * cos(b), cos(a), sin(a) * sin(b)]; return [p, p]; }, [false, true])],
  cube: ['Cube', () => { const c = []; for (const x of [-.66, .66]) for (const y of [-.66, .66]) for (const z of [-.66, .66]) c.push([x, y, z]); return flat(c, [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]]); }],
  cylinder: ['Cylinder', () => turned([[0, -.85, 0, -1], [.6, -.85, 0, -1], ...line([.6, -.85, 1, 0], [.6, .85, 1, 0], 10), [.6, .85, 0, 1], [0, .85, 0, 1]])],
  cone: ['Cone', () => turned([[0, .75, 0, 1], [.75, .75, 0, 1], ...line([.75, .75, .92, -.38], [.01, -.95, .92, -.38], 14)])],
  pyramid: ['Pyramid', () => flat([[-.8, .6, -.8], [.8, .6, -.8], [.8, .6, .8], [-.8, .6, .8], [0, -.85, 0]], [[0, 1, 2, 3], [0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])],
  octahedron: ['Octahedron', () => flat([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], [[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4], [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5]])],
  icosahedron: ['Icosahedron', () => flat(ICO, [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]])],
  spring: ['Spring', () => tube(s => { const t = s * TAU * 4; return [.6 * cos(t), 1.6 * (s - .5), .6 * sin(t)]; }, .13, 190, 16, false)],
  mobius: ['Möbius strip', () => ({ ...skin(110, 8, (s, t) => {
    const at = (a, v) => [(.75 + v * cos(a / 2)) * cos(a), (.75 + v * cos(a / 2)) * sin(a), v * sin(a / 2)], a = s * TAU, v = (t - .5) * .62, p = at(a, v);
    return [p, unit(cross(minus(at(a + .01, v), p), minus(at(a, v + .01), p)))]; }, [false, false]), both: true })],
};
const ALSO = { knot: /knot|trefoil|random|something|anything/, ring: /torus|ring|do(?:ugh)?nut/, sphere: /sphere|ball|globe|orb/, cube: /cube|box|square/, cylinder: /cylinder|tube|can\b/, cone: /cone/,
  pyramid: /pyramid|triang/, octahedron: /octa|diamond/, icosahedron: /icosa|d20|dice/, spring: /spring|helix|coil|spiral/, mobius: /m[oö]bius/ };
const named = words => { const low = String(words || '').toLowerCase(); return SHAPES[low] ? low : Object.keys(ALSO).find(name => ALSO[name].test(low)) || 'knot'; };

/* Draws it, and turns it slowly until it is taken hold of. Returns what stops it. calm: it only moves when turned by hand. */
function draw(canvas, name, calm) {
  const shape = SHAPES[named(name)][1](), ctx = canvas.getContext('2d'), sheen = shape.sharp ? 0 : 1;
  let ry = .5, rx = shape.sharp ? .42 : .5, held = null, live = true, frame = 0;
  function paint() {
    const W = canvas.clientWidth * 1.5 | 0, H = canvas.clientHeight * 1.5 | 0, R = min(W, H) * .37; if (!W || !H) return;
    if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
    ctx.clearRect(0, 0, W, H); ctx.lineWidth = 1.2; ctx.lineJoin = 'round';
    const cy = cos(ry), sy = sin(ry), cx = cos(rx), sx = sin(rx), turn = ([x, y, z]) => { const a = x * cy + z * sy, b = z * cy - x * sy; return [a, y * cx - b * sx, b * cx + y * sx]; };
    const at = shape.points.map(([p, out]) => {
      const [x, y, z] = turn(p); let n = turn(out); if (shape.both && n[2] < 0) n = n.map(v => -v);
      const k = 2.8 / (2.8 - z * .8); return [W / 2 + x * R * k, H / 2 + y * R * k, z, n[2], max(0, -n[0] * .45 - n[1] * .65 + n[2] * .6)];
    });
    const seen = [];
    for (const f of shape.faces) { const q = f.map(i => at[i]), n = q.length; if (shape.both || q.reduce((s, p) => s + p[3], 0) / n > -.12) seen.push([q, q.reduce((s, p) => s + p[2], 0) / n, q.reduce((s, p) => s + p[4], 0) / n]); }
    seen.sort((a, b) => a[1] - b[1]);
    for (const [q, , light] of seen) {
      const shine = light ** 18 * sheen, g = .24 + light * .66 + shine * .25;
      ctx.fillStyle = ctx.strokeStyle = 'rgb(' + [226 * g, 112 * g + shine * 60, 84 * g + shine * 60].map(v => min(255, v) | 0) + ')';
      ctx.beginPath(); q.forEach((p, i) => (i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]))); ctx.closePath(); ctx.fill(); ctx.stroke();
    }
  }
  const spin = () => { if (!live) return; if (!held) ry += .008; paint(); frame = requestAnimationFrame(spin); };
  const by = (x, y) => { ry += x; rx -= y; if (calm) paint(); };
  canvas.onpointerdown = e => { held = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = e => { if (!held) return; by((e.clientX - held[0]) * .01, (e.clientY - held[1]) * .01); held = [e.clientX, e.clientY]; };
  canvas.onpointerup = canvas.onpointercancel = () => { held = null; };
  canvas.onkeydown = e => { const way = { ArrowLeft: [-.15, 0], ArrowRight: [.15, 0], ArrowUp: [0, .15], ArrowDown: [0, -.15] }[e.key]; if (way) { e.preventDefault(); by(...way); } };
  const sized = root.ResizeObserver ? new ResizeObserver(paint) : null; sized?.observe(canvas);
  if (calm) paint(); else spin();
  return () => { live = false; cancelAnimationFrame(frame); sized?.disconnect(); };
}
root.NovaShapes = { SHAPES, named, title: words => SHAPES[named(words)][0], draw };
})(typeof window === 'undefined' ? globalThis : window);
