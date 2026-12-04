"""Bake a generated GLB bust into the hologram's point layout (int16 positions, int8 normals, byte kinds) as a .js file.

Usage: python -I bake.py <in.glb> <out.js> [figure_points] [--flip]
Normalised to the stand-in figure's frame: facing +z, standing from y = -1.25 (the floor beam) to the top of the head at
y = 0.90, nose tip at z = 0.49. Where its face sits compared with the stand-in's (nose at y = 0.225) is written as `face`,
so the page moves the jaw, the neck and the rings to match.
Half the points are spread evenly over the surface (kind 0); half lie on slices: level ones 0.03 apart (kind 1),
and upright ones across the face so its features read (kind 5, drawn fainter so the face does not look striped).
"""
import base64
import sys

import numpy as np
import trimesh

src, out = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 30000
rng = np.random.default_rng(20261205)
m = trimesh.load(src, force='mesh')
v = m.vertices.copy()
v[:, 0] -= (v[:, 0].min() + v[:, 0].max()) / 2

top = v[:, 1].max(); h = top - v[:, 1].min()
# Which way the face looks can't be told reliably from the shape, so it is given: pass --flip when the face looks -z
# (check with a side view of the result: the nose and chin must be on the +z side).
if '--flip' in sys.argv:
    v[:, 2] = -v[:, 2]; v[:, 0] = -v[:, 0]
head_mask = v[:, 1] > top - 0.45 * h
centre = (np.abs(v[:, 0]) < 0.03 * h) & head_mask
nose = v[centre][np.argmax(v[centre][:, 2])]
s = 2.15 / (v[:, 1].max() - v[:, 1].min())      # floor beam to crown, as the stand-in stands
v = (v - np.array([0, v[:, 1].min(), nose[2]])) * s + np.array([0, -1.25, 0.49])
nose_y = (nose[1] - m.vertices[:, 1].min()) * s - 1.25
face = round(float(nose_y - 0.225), 4)
print('face', face)
print('scale', round(s, 3), 'x range', v[:, 0].min().round(3), v[:, 0].max().round(3), 'y range', v[:, 1].min().round(3), v[:, 1].max().round(3), 'z range', v[:, 2].min().round(3), v[:, 2].max().round(3))
m.vertices = v
fn = m.face_normals

# kind 0: even surface fill
n0 = N // 2
pts, fi = trimesh.sample.sample_surface_even(m, n0, seed=7)
if len(pts) < n0:
    extra, efi = trimesh.sample.sample_surface(m, n0 - len(pts), seed=8)
    pts = np.vstack([pts, extra]); fi = np.concatenate([fi, efi])
fill = np.hstack([pts, fn[fi]])

# kind 1: contour slices every 0.03
levels = np.arange(np.ceil(v[:, 1].min() / 0.03) * 0.03, v[:, 1].max(), 0.03)
segs = []
for y in levels:
    sec = m.section(plane_origin=[0, y, 0], plane_normal=[0, 1, 0])
    if sec is None:
        continue
    for ent in sec.entities:
        p = sec.vertices[ent.points]
        for a, b in zip(p[:-1], p[1:]):
            segs.append((a, b))
def spread(segs, n):
    segs = np.array(segs)
    lens = np.linalg.norm(segs[:, 1] - segs[:, 0], axis=1)
    pick = rng.choice(len(segs), n, p=lens / lens.sum())
    t = rng.random(n)[:, None]
    return segs[pick, 0] + (segs[pick, 1] - segs[pick, 0]) * t

# Upright slices across the face only (front of the head), so the nose, lips and brow show in profile.
front = []
for x in np.arange(-0.33, 0.331, 0.03):
    sec = m.section(plane_origin=[x, 0, 0], plane_normal=[1, 0, 0])
    if sec is None:
        continue
    for ent in sec.entities:
        p = sec.vertices[ent.points]
        for a, b in zip(p[:-1], p[1:]):
            if min(a[1], b[1]) > nose_y - 0.35 and min(a[2], b[2]) > 0.08:
                front.append((a, b))
n1 = N - n0
nf = int(n1 * 0.28)
cp = np.vstack([spread(segs, n1 - nf), spread(front, nf)])
_, _, tri = trimesh.proximity.closest_point(m, cp)
contour = np.hstack([cp, fn[tri]])
ckind = np.concatenate([np.ones(n1 - nf), np.full(nf, 5.0)])

fill = fill[~((fill[:, 4] < -0.8) & (fill[:, 1] < v[:, 1].min() + 0.05))]   # not the flat cut under the bust
allp = np.vstack([fill, contour])
kind = np.concatenate([np.zeros(len(fill)), ckind])
order = rng.permutation(len(allp)); allp = allp[order]; kind = kind[order]
# Packed small: positions as int16 (1/16000 units), normals as int8, kinds as bytes. Seeds are made again in the page.
pos = np.clip(np.round(allp[:, :3] * 16000), -32767, 32767).astype('<i2')
nrm = np.clip(np.round(allp[:, 3:6] * 127), -127, 127).astype('i1')
packed = pos.tobytes() + nrm.tobytes() + kind.astype('u1').tobytes()
b64 = base64.b64encode(packed).decode()
data = allp
with open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write('/* The hologram\'s figure: points baked from a generated 3D bust (int16 positions, int8 normals, byte kinds).\n'
            '   Made with docs/design/hologram-2300/bake.py. Read by nova-core.js; without this file it draws its own stand-in. */\n')
    f.write('window.NovaFigure = { count: %d, face: %s, packed: "%s" };\n' % (len(data), face, b64))
print('points', len(data), 'bytes', len(b64))
