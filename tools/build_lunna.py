#!/usr/bin/env python3
"""Build Lunna custom kart for SuperTuxKart (v2 visual pass).

Uso: python3 tools/build_lunna.py <pasta-de-saida> [--no-preview]
     [--preview-dir <pasta>]  (requer Pillow + NumPy)
Gerado em tempo de build no CI: nenhum binário (.spm/.png) vai para o git.
--no-preview (CI): não gera as prévias previa-*.png. Sem a flag, as
prévias vão para --preview-dir ou para a pasta atual — nunca para
dentro/junto da pasta do kart, senão vazam para o pacote do jogo.
Modelo de TESTE de encaixe; o modelo final da Lunna virá de image-to-3D
aprovado pela Mayra.

Geometry is authored in Blender-like coordinates (x right, y forward, z up,
right-handed, CCW outward) and written as SPM exactly like the official
stk-blender exporter (io_scene_spm/export_spm.py): position stored as
(x, z, y), normal as 2_10_10_10_rev of (nx, nz, ny), triangle index order
reversed, static mesh type 2, version 1, normals on, no vertex color,
no tangent, one texture material.

v2: cuter proportions (bigger head), painted face in a 2048 atlas,
longer wavy hair, wider/chunkier buggy kart matching Mayra's reference
(lilac, outline star on hood, angular LED headlights, big plate,
purple coil springs, gray bull bar, chunky treaded tires).
"""
import math, os, random, struct, zipfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

import sys
_args = sys.argv[1:]
NO_PREVIEW = '--no-preview' in _args
_args = [a for a in _args if a != '--no-preview']
PREVIEW_DIR = os.getcwd()
if '--preview-dir' in _args:
    _i = _args.index('--preview-dir')
    PREVIEW_DIR = os.path.abspath(_args[_i + 1])
    del _args[_i:_i + 2]
OUT = _args[0] if _args else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'lunna')
ROOT = os.path.dirname(os.path.abspath(OUT))

# ---------- palette / atlas ----------
PALETTE = {
    'lilac':      (166, 102, 238),
    'lilac_light':(198, 150, 252),
    'lilac_dark': (138, 82, 214),
    'purple_deep':(96, 52, 160),
    'dark':       (42, 40, 52),
    'gray':       (96, 100, 114),
    'tire':       (32, 32, 38),
    'tire_band':  (40, 40, 46),
    'metal':      (150, 154, 166),
    'white':      (252, 252, 255),
    'skin':       (228, 174, 132),
    'skin_dark':  (198, 140, 100),
    'hair':       (98, 60, 38),
    'hair_dark':  (64, 38, 24),
    'hair_light': (152, 100, 60),
    'pink':       (246, 150, 168),
    'eye':        (44, 28, 22),
    'gold':       (236, 186, 88),
    'headlight':  (255, 248, 220),
    'seat':       (56, 42, 82),
    'red':        (220, 60, 80),
}
COLORS = list(PALETTE)
ATLAS = 2048
CELL = 256  # 8 per row, rows 0..2 used for swatches

def swatch_uv(name):
    i = COLORS.index(name)
    cx = (i % 8) * CELL + CELL // 2
    cy = (i // 8) * CELL + CELL // 2
    return (cx / ATLAS, 1.0 - cy / ATLAS)

# special atlas regions (image pixel coords, x0,y0,x1,y1)
PLATE = (0, 768, 1024, 1024)
STAR = (1024, 768, 1536, 1280)        # white outline star on lilac (hood)
STAR_DARK = (1536, 768, 2048, 1280)   # white filled star on lilac_dark
FACE = (0, 1024, 1024, 2048)          # head wrap texture, face at u=0.5
SIDE = (1024, 1280, 2048, 1536)       # side pod: stars + swoosh on lilac_dark
HEADLIGHT = (1024, 1536, 1536, 1792)  # angular LED on dark housing
CHEST = (1536, 1536, 2048, 2048)      # outline star on purple_deep
GRAD = (1024, 1792, 1536, 2048)       # vertical lilac gradient (body loft)
def region_uv(rect, fx, fy):
    """fx,fy in 0..1 across region, fy measured from top of image region."""
    x = rect[0] + fx * (rect[2] - rect[0])
    y = rect[1] + fy * (rect[3] - rect[1])
    return (x / ATLAS, 1.0 - y / ATLAS)

# ---------- mesh builder ----------
class Mesh:
    def __init__(self):
        self.tris = []  # (p1,p2,p3, n1,n2,n3, uv1,uv2,uv3, preview_color)
    def tri(self, p1, p2, p3, color, normals=None, uvs=None):
        if normals is None:
            n = face_normal(p1, p2, p3)
            normals = (n, n, n)
        if uvs is None:
            uv = swatch_uv(color)
            uvs = (uv, uv, uv)
        self.tris.append((p1, p2, p3, normals[0], normals[1], normals[2],
                          uvs[0], uvs[1], uvs[2], PALETTE[color]))
    def quad(self, p1, p2, p3, p4, color, normals=None, uvs=None):
        if uvs:
            n = normals or (None, None, None, None)
            if normals:
                self.tri(p1, p2, p3, color, (n[0], n[1], n[2]), (uvs[0], uvs[1], uvs[2]))
                self.tri(p1, p3, p4, color, (n[0], n[2], n[3]), (uvs[0], uvs[2], uvs[3]))
            else:
                self.tri(p1, p2, p3, color, None, (uvs[0], uvs[1], uvs[2]))
                self.tri(p1, p3, p4, color, None, (uvs[0], uvs[2], uvs[3]))
        elif normals:
            self.tri(p1, p2, p3, color, (normals[0], normals[1], normals[2]))
            self.tri(p1, p3, p4, color, (normals[0], normals[2], normals[3]))
        else:
            self.tri(p1, p2, p3, color)
            self.tri(p1, p3, p4, color)

def sub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def add(a, b): return (a[0]+b[0], a[1]+b[1], a[2]+b[2])
def mul(a, s): return (a[0]*s, a[1]*s, a[2]*s)
def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def norm(a):
    l = math.sqrt(sum(c*c for c in a)) or 1.0
    return (a[0]/l, a[1]/l, a[2]/l)
def face_normal(p1, p2, p3):
    return norm(cross(sub(p2, p1), sub(p3, p1)))

def rot(p, rx=0.0, ry=0.0, rz=0.0):
    x, y, z = p
    if rx:
        c, s = math.cos(rx), math.sin(rx); y, z = y*c - z*s, y*s + z*c
    if ry:
        c, s = math.cos(ry), math.sin(ry); x, z = x*c + z*s, -x*s + z*c
    if rz:
        c, s = math.cos(rz), math.sin(rz); x, y = x*c - y*s, x*s + y*c
    return (x, y, z)

def box(m, c, s, color, rx=0.0, ry=0.0, rz=0.0):
    hx, hy, hz = s[0]/2, s[1]/2, s[2]/2
    pts = {}
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                pts[(sx, sy, sz)] = add(c, rot((sx*hx, sy*hy, sz*hz), rx, ry, rz))
    faces = [
        ((1,-1,-1),(1,1,-1),(1,1,1),(1,-1,1)),
        ((-1,1,-1),(-1,-1,-1),(-1,-1,1),(-1,1,1)),
        ((-1,1,-1),(1,1,-1),(1,1,1),(-1,1,1)),
        ((1,-1,-1),(-1,-1,-1),(-1,-1,1),(1,-1,1)),
        ((-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)),
        ((-1,1,-1),(1,1,-1),(1,-1,-1),(-1,-1,-1)),
    ]
    for f in faces:
        m.quad(*[pts[k] for k in f], color)

def ellipsoid(m, c, r, color, seg=20, rings=14, rx=0.0, ry=0.0, rz=0.0,
              uv_region=None):
    """Smooth ellipsoid. With uv_region, wraps that atlas region around it:
    u = theta/2pi (front +Y at u=0.25 in raw theta, remapped so the face
    centre lands at u=0.5), v = phi/pi from the top."""
    def pt(theta, phi):
        p = (r[0]*math.sin(phi)*math.cos(theta),
             r[1]*math.sin(phi)*math.sin(theta),
             r[2]*math.cos(phi))
        n = norm((p[0]/(r[0]*r[0]), p[1]/(r[1]*r[1]), p[2]/(r[2]*r[2])))
        uv = None
        if uv_region:
            # theta=pi/2 is +Y (front); shift so front maps to u=0.5
            u = ((theta - math.pi/2) / (2*math.pi) + 0.5) % 1.0
            uv = region_uv(uv_region, u, phi/math.pi)
        return add(c, rot(p, rx, ry, rz)), rot(n, rx, ry, rz), uv
    for i in range(rings):
        phi0 = math.pi * i / rings
        phi1 = math.pi * (i + 1) / rings
        for j in range(seg):
            t0 = 2*math.pi*j/seg; t1 = 2*math.pi*(j+1)/seg
            a, na, ua = pt(t0, phi0); b, nb, ub = pt(t1, phi0)
            cc, nc, uc = pt(t1, phi1); d, nd, ud = pt(t0, phi1)
            if uv_region and abs(ua[0] - ub[0]) > 0.4:
                # seam quad: push u past 1.0 side by using raw (unwrapped) u
                def raw(theta, phi):
                    u = (theta - math.pi/2) / (2*math.pi) + 0.5
                    return region_uv(uv_region, u, phi/math.pi)
                ua, ub, uc, ud = raw(t0, phi0), raw(t1, phi0), raw(t1, phi1), raw(t0, phi1)
            uvs = (ua, ub, uc, ud) if uv_region else None
            if i == 0:
                m.tri(a, cc, d, color, (na, nc, nd),
                      (uvs[0], uvs[2], uvs[3]) if uvs else None)
            elif i == rings - 1:
                m.tri(a, b, cc, color, (na, nb, nc),
                      (uvs[0], uvs[1], uvs[2]) if uvs else None)
            else:
                m.quad(a, b, cc, d, color, (na, nb, nc, nd), uvs)

def cylinder(m, p1, p2, r1, r2, color, seg=16, caps=True, smooth=True):
    axis = norm(sub(p2, p1))
    helper = (0, 0, 1) if abs(axis[2]) < 0.9 else (1, 0, 0)
    u = norm(cross(axis, helper)); v = cross(axis, u)
    ring1, ring2, n1s, n2s = [], [], [], []
    # slope-corrected normals for cones
    slope = (r1 - r2) / max(1e-6, math.sqrt(sum(c*c for c in sub(p2, p1))))
    for j in range(seg):
        t = 2*math.pi*j/seg
        d = add(mul(u, math.cos(t)), mul(v, math.sin(t)))
        ring1.append(add(p1, mul(d, r1))); ring2.append(add(p2, mul(d, r2)))
        nn = norm(add(d, mul(axis, slope)))
        n1s.append(nn); n2s.append(nn)
    for j in range(seg):
        k = (j + 1) % seg
        if smooth:
            m.quad(ring1[j], ring1[k], ring2[k], ring2[j], color,
                   (n1s[j], n1s[k], n2s[k], n2s[j]))
        else:
            m.quad(ring1[j], ring1[k], ring2[k], ring2[j], color)
    if caps:
        na = mul(axis, -1)
        for j in range(seg):
            k = (j + 1) % seg
            m.tri(p1, ring1[k], ring1[j], color, (na, na, na))
            m.tri(p2, ring2[j], ring2[k], color, (axis, axis, axis))

def tube(m, points, r, color, seg=12):
    for a, b in zip(points, points[1:]):
        cylinder(m, a, b, r, r, color, seg=seg, caps=False)
    for p in points:
        ellipsoid(m, p, (r, r, r), color, seg=max(10, seg), rings=8)

def helix(m, c, axis, length, coil_r, wire_r, turns, color, seg=8):
    """Coil spring around `axis` starting at c."""
    ax = norm(axis)
    helper = (0, 0, 1) if abs(ax[2]) < 0.9 else (1, 0, 0)
    u = norm(cross(ax, helper)); v = cross(ax, u)
    steps = int(turns * 14)
    pts = []
    for i in range(steps + 1):
        t = i / steps
        a = 2*math.pi*turns*t
        pts.append(add(add(c, mul(ax, length*t)),
                       add(mul(u, coil_r*math.cos(a)), mul(v, coil_r*math.sin(a)))))
    for a, b in zip(pts, pts[1:]):
        cylinder(m, a, b, wire_r, wire_r, color, seg=seg, caps=False)

def torus(m, c, R, r, color, normal=(0, 1, 0), seg=32, tseg=12,
          arc=(0.0, 2*math.pi)):
    n = norm(normal)
    helper = (0, 0, 1) if abs(n[2]) < 0.9 else (1, 0, 0)
    u = norm(cross(n, helper)); v = cross(n, u)
    def pt(t, ph):
        center = add(c, add(mul(u, R*math.cos(t)), mul(v, R*math.sin(t))))
        d = add(mul(u, math.cos(t)*math.cos(ph)),
                add(mul(v, math.sin(t)*math.cos(ph)), mul(n, math.sin(ph))))
        return add(center, mul(d, r)), norm(d)
    steps = max(3, int(seg * (arc[1]-arc[0]) / (2*math.pi)))
    for i in range(steps):
        t0 = arc[0] + (arc[1]-arc[0])*i/steps
        t1 = arc[0] + (arc[1]-arc[0])*(i+1)/steps
        for j in range(tseg):
            p0 = 2*math.pi*j/tseg; p1 = 2*math.pi*(j+1)/tseg
            a, na = pt(t0, p0); b, nb = pt(t1, p0)
            cc, nc = pt(t1, p1); d, nd = pt(t0, p1)
            m.quad(a, b, cc, d, color, (na, nb, nc, nd))

def loft(m, rings, color, smooth=False, cap_start=True, cap_end=True,
         uv_v_rect=None):
    """rings: list of equal-length point lists, CCW seen from +axis of travel.
    uv_v_rect: map ring index to vertical gradient region (u centred)."""
    n = len(rings[0])
    normals = None
    if smooth:
        normals = [[(0.0, 0.0, 0.0)]*n for _ in rings]
        for i in range(len(rings)-1):
            for j in range(n):
                k = (j+1) % n
                fn = face_normal(rings[i][j], rings[i][k], rings[i+1][k])
                for (ri, rj) in ((i, j), (i, k), (i+1, k), (i+1, j)):
                    normals[ri][rj] = add(normals[ri][rj], fn)
        normals = [[norm(v) for v in ring] for ring in normals]
    def ring_uv(i):
        if not uv_v_rect:
            return None
        fy = 1.0 - i / max(1, len(rings)-1)  # bottom ring -> region bottom
        return region_uv(uv_v_rect, 0.5, fy)
    for i in range(len(rings)-1):
        for j in range(n):
            k = (j+1) % n
            uvs = None
            if uv_v_rect:
                uvs = (ring_uv(i), ring_uv(i), ring_uv(i+1), ring_uv(i+1))
            if smooth:
                m.quad(rings[i][j], rings[i][k], rings[i+1][k], rings[i+1][j],
                       color, (normals[i][j], normals[i][k],
                               normals[i+1][k], normals[i+1][j]), uvs)
            else:
                m.quad(rings[i][j], rings[i][k], rings[i+1][k], rings[i+1][j],
                       color, None, uvs)
    def cap(ring, flip):
        c = tuple(sum(p[i] for p in ring)/n for i in range(3))
        for j in range(n):
            k = (j+1) % n
            if flip:
                m.tri(c, ring[k], ring[j], color)
            else:
                m.tri(c, ring[j], ring[k], color)
    if cap_start: cap(rings[0], True)
    if cap_end: cap(rings[-1], False)

def rounded_rect_outline(hx, hy, r, seg=4):
    pts = []
    for (cx, cy, a0) in ((hx-r, hy-r, 0), (-(hx-r), hy-r, 90),
                         (-(hx-r), -(hy-r), 180), (hx-r, -(hy-r), 270)):
        for i in range(seg+1):
            a = math.radians(a0 + 90*i/seg)
            pts.append((cx + r*math.cos(a), cy + r*math.sin(a)))
    return pts

def smooth_closed(pts, subdiv=3):
    """Catmull-Rom subdivision of a closed 2D outline."""
    out = []
    n = len(pts)
    for i in range(n):
        p0, p1, p2, p3 = pts[i-1], pts[i], pts[(i+1) % n], pts[(i+2) % n]
        for k in range(subdiv):
            t = k / subdiv
            out.append(tuple(
                0.5*((2*p1[d]) + (-p0[d]+p2[d])*t +
                     (2*p0[d]-5*p1[d]+4*p2[d]-p3[d])*t*t +
                     (-p0[d]+3*p1[d]-3*p2[d]+p3[d])*t*t*t)
                for d in range(2)))
    return out

def rounded_box(m, c, s, r, color, rx=0.0, ry=0.0, rz=0.0, seg=4):
    """Box with rounded vertical edges and bevelled top/bottom, lofted."""
    hx, hy, hz = s[0]/2, s[1]/2, s[2]/2
    r = min(r, hx, hy, hz)
    levels = [(-hz, 1 - r/max(hx, hy)*0.9), (-hz + r*0.7, 0.995),
              (hz - r*0.7, 0.995), (hz, 1 - r/max(hx, hy)*0.9)]
    rings = []
    for z, sc in levels:
        ring = []
        for x, y in rounded_rect_outline(hx*sc, hy*sc, r*sc, seg):
            ring.append(add(c, rot((x, y, z), rx, ry, rz)))
        rings.append(ring)
    loft(m, rings, color, smooth=True)

def star_points(R, r=None):
    r = r or R*0.45
    pts = []
    for i in range(10):
        a = math.pi/2 + i*math.pi/5
        rad = R if i % 2 == 0 else r
        pts.append((rad*math.cos(a), rad*math.sin(a)))
    return pts

def star_prism(m, c, R, thick, color, rx=0.0, ry=0.0, rz=0.0):
    pts = star_points(R)
    front = [add(c, rot((x, y, thick/2), rx, ry, rz)) for x, y in pts]
    back = [add(c, rot((x, y, -thick/2), rx, ry, rz)) for x, y in pts]
    cf = add(c, rot((0, 0, thick/2), rx, ry, rz))
    cb = add(c, rot((0, 0, -thick/2), rx, ry, rz))
    for j in range(10):
        k = (j+1) % 10
        m.tri(cf, front[j], front[k], color)
        m.tri(cb, back[k], back[j], color)
        m.quad(back[j], back[k], front[k], front[j], color)

def decal(m, corners, rect, color='white', outward=(0, 1, 0)):
    """corners: BL, BR, TR, TL as seen looking at the decal from outside."""
    uvs = [region_uv(rect, 0, 1), region_uv(rect, 1, 1),
           region_uv(rect, 1, 0), region_uv(rect, 0, 0)]
    n = face_normal(corners[0], corners[1], corners[2])
    if sum(n[k]*outward[k] for k in range(3)) < 0:
        corners = [corners[0], corners[3], corners[2], corners[1]]
        uvs = [uvs[0], uvs[3], uvs[2], uvs[1]]
    m.quad(corners[0], corners[1], corners[2], corners[3], color, uvs=uvs)

def star_prism_xz(m, c, R, thick, color, tilt_rz=0.0):
    """Star in the XZ plane (point up), extruded along Y. Front face +Y."""
    pts = star_points(R)
    front = [add(c, rot((x, thick/2, y), rz=tilt_rz)) for x, y in pts]
    back = [add(c, rot((x, -thick/2, y), rz=tilt_rz)) for x, y in pts]
    cf = add(c, rot((0, thick/2, 0), rz=tilt_rz))
    cb = add(c, rot((0, -thick/2, 0), rz=tilt_rz))
    for j in range(10):
        k = (j+1) % 10
        if face_normal(cf, front[j], front[k])[1] > 0:
            m.tri(cf, front[j], front[k], color)
            m.tri(cb, back[k], back[j], color)
        else:
            m.tri(cf, front[k], front[j], color)
            m.tri(cb, back[j], back[k], color)
        m.quad(back[j], back[k], front[k], front[j], color)

# ---------- kart + driver (blender coords: x right, y forward, z up) ----------
def build_kart():
    m = Mesh()
    # ----- main body: smooth lofted outline, lilac vertical gradient -----
    outline = smooth_closed(
        [(0.00,0.70),(0.24,0.67),(0.38,0.52),(0.44,0.24),(0.45,-0.12),
         (0.45,-0.44),(0.38,-0.62),(0.20,-0.68),(0.00,-0.69),
         (-0.20,-0.68),(-0.38,-0.62),(-0.45,-0.44),(-0.45,-0.12),
         (-0.44,0.24),(-0.38,0.52),(-0.24,0.67)], subdiv=3)
    def ring(z, sx, sy, oy=0.0):
        return [(x*sx, y*sy+oy, z) for x, y in outline]
    loft(m, [ring(0.08,0.88,0.92), ring(0.16,0.99,0.99), ring(0.26,1.0,1.0),
             ring(0.34,0.96,0.98,-0.01), ring(0.39,0.85,0.93,-0.03)],
         'lilac', smooth=True, uv_v_rect=GRAD)
    # hood: rounded wedge + centre ridge + big outline star (reference)
    ellipsoid(m, (0,0.42,0.345), (0.30,0.29,0.10), 'lilac_light', seg=26, rings=16)
    box(m, (0,0.44,0.40), (0.06,0.40,0.025), 'lilac', rx=0.10)
    decal(m, [(-0.12,0.58,0.418),(0.12,0.58,0.418),
              (0.12,0.345,0.46),(-0.12,0.345,0.46)], STAR, 'lilac_light',
          outward=(0,0.25,1))
    # side pods with dark intake + stars/swoosh decal
    for s in (-1, 1):
        rounded_box(m, (s*0.425,-0.20,0.30), (0.13,0.56,0.24), 0.05,
                    'lilac_dark', rz=s*0.0)
        box(m, (s*0.492,0.02,0.345), (0.012,0.10,0.09), 'dark')
        x = s*0.494
        if s > 0:
            decal(m, [(x,-0.30,0.215),(x,0.06,0.215),(x,0.06,0.385),
                      (x,-0.30,0.385)], SIDE, 'lilac_dark', outward=(s,0,0))
        else:
            decal(m, [(x,0.06,0.215),(x,-0.30,0.215),(x,-0.30,0.385),
                      (x,0.06,0.385)], SIDE, 'lilac_dark', outward=(s,0,0))
    # front: grille, big plate, angular LED headlights, gray bull bar
    rounded_box(m, (0,0.665,0.24), (0.52,0.09,0.24), 0.04, 'dark')
    decal(m, [(0.20,0.715,0.20),(-0.20,0.715,0.20),
              (-0.20,0.715,0.33),(0.20,0.715,0.33)], PLATE, outward=(0,1,0))
    for s in (-1, 1):
        # slanted dark housing + LED decal on its front face
        box(m, (s*0.315,0.585,0.375), (0.23,0.06,0.105), 'dark',
            rz=-s*0.38, rx=-0.15)
        cx, cz = s*0.315, 0.38
        # decal plane roughly parallel to housing front, tilted like the LED
        dx, dz = 0.095, 0.044
        tilt = -s*0.38
        corners = []
        for (lx, lz) in ((-dx,-dz),(dx,-dz),(dx,dz),(-dx,dz)):
            px = cx + lx*math.cos(tilt) - lz*math.sin(tilt)
            pz = cz + lx*math.sin(tilt) + lz*math.cos(tilt)
            corners.append((px, 0.622, pz))
        if s < 0:
            corners = [corners[1], corners[0], corners[3], corners[2]]
        decal(m, corners, HEADLIGHT, 'dark', outward=(0,1,0))
        # purple coil spring + shock, visible by the front wheel
        cylinder(m, (s*0.365,0.52,0.15), (s*0.34,0.48,0.41), 0.026, 0.026,
                 'dark', seg=12)
        helix(m, (s*0.365,0.52,0.16), (-s*0.10,-0.16,1.0), 0.23,
              0.055, 0.015, 5, 'purple_deep')
    tube(m, [(-0.42,0.70,0.10),(-0.44,0.76,0.15),(-0.30,0.79,0.17),
             (0.30,0.79,0.17),(0.44,0.76,0.15),(0.42,0.70,0.10)],
         0.034, 'gray', seg=12)
    tube(m, [(-0.30,0.79,0.17),(-0.30,0.72,0.07)], 0.030, 'gray', seg=12)
    tube(m, [(0.30,0.79,0.17),(0.30,0.72,0.07)], 0.030, 'gray', seg=12)
    # cockpit tub, dashboard, seat (purple/black), headrest
    tub = rounded_rect_outline(0.28, 0.35, 0.11, seg=5)
    loft(m, [[(x,y-0.16,0.35) for x,y in tub],
             [(x*0.95,y*0.95-0.16,0.44) for x,y in tub]], 'seat', smooth=True)
    rounded_box(m, (0,0.22,0.425), (0.44,0.11,0.07), 0.03, 'dark', rx=-0.25)
    rounded_box(m, (0,-0.45,0.62), (0.52,0.13,0.56), 0.06, 'lilac_dark', rx=0.15)
    rounded_box(m, (0,-0.415,0.62), (0.40,0.07,0.48), 0.05, 'seat', rx=0.15)
    ellipsoid(m, (0,-0.47,0.93), (0.18,0.075,0.115), 'seat', seg=18, rings=12)
    # roll bar (gray, chunky)
    tube(m, [(-0.33,-0.50,0.36),(-0.345,-0.545,0.74),(-0.26,-0.565,0.97),
             (0,-0.575,1.03),(0.26,-0.565,0.97),(0.345,-0.545,0.74),
             (0.33,-0.50,0.36)], 0.040, 'gray', seg=14)
    # spoiler: big lilac wing + endplates + star on top
    for s in (-1, 1):
        box(m, (s*0.28,-0.61,0.58), (0.06,0.08,0.38), 'dark')
        rounded_box(m, (s*0.48,-0.66,0.83), (0.035,0.30,0.20), 0.03,
                    'lilac_dark', rx=-0.18)
    rounded_box(m, (0,-0.66,0.83), (0.96,0.27,0.045), 0.02, 'lilac', rx=-0.18)
    star_prism(m, (0,-0.66,0.862), 0.085, 0.014, 'white', rx=-0.18)
    # rear plate, taillights, exhausts
    decal(m, [(-0.18,-0.705,0.19),(0.18,-0.705,0.19),
              (0.18,-0.705,0.315),(-0.18,-0.705,0.315)], PLATE, outward=(0,-1,0))
    for s in (-1, 1):
        box(m, (s*0.30,-0.685,0.34), (0.16,0.04,0.055), 'red', rz=s*0.25)
        cylinder(m, (s*0.17,-0.60,0.19), (s*0.17,-0.76,0.19), 0.050, 0.055,
                 'metal', seg=16)
        cylinder(m, (s*0.17,-0.75,0.19), (s*0.17,-0.762,0.19), 0.040, 0.040,
                 'dark', seg=16)
    # fender flares over wheels
    for (x, y, z, R) in ((0.47,0.44,0.21,0.255),(-0.47,0.44,0.21,0.255),
                         (0.49,-0.43,0.255,0.30),(-0.49,-0.43,0.255,0.30)):
        torus(m, (x,y,z), R, 0.050, 'lilac_dark', normal=(1,0,0),
              seg=28, tseg=10, arc=(math.radians(192), math.radians(348)))
    # steering column + wheel with lilac spokes and star hub
    tube(m, [(0,0.20,0.43),(0,0.07,0.58)], 0.032, 'dark', seg=12)
    torus(m, (0,0.04,0.62), 0.16, 0.030, 'dark',
          normal=(0,-0.82,0.57), seg=36, tseg=12)
    box(m, (0,0.04,0.62), (0.29,0.038,0.05), 'lilac_dark', rx=0.60)
    ellipsoid(m, (0,0.035,0.62), (0.06,0.045,0.06), 'lilac', seg=16, rings=11)
    star_prism(m, (0,0.005,0.62), 0.032, 0.02, 'white', rx=math.pi/2 - 0.60)

    # ----- driver Lunna (bigger head, cuter proportions) -----
    for s in (-1, 1):
        tube(m, [(s*0.11,-0.18,0.48),(s*0.175,0.06,0.46),(s*0.165,0.28,0.33)],
             0.078, 'purple_deep', seg=14)
        rounded_box(m, (s*0.165,0.355,0.30), (0.12,0.20,0.09), 0.035,
                    'lilac_dark', rx=-0.35)
        box(m, (s*0.165,0.425,0.275), (0.125,0.065,0.055), 'white', rx=-0.35)
    ellipsoid(m, (0,-0.20,0.49), (0.215,0.18,0.14), 'purple_deep', seg=20, rings=14)
    def ellipse_ring(cy, z, rx_, ry_, seg=26):
        return [(rx_*math.cos(2*math.pi*j/seg),
                 cy + ry_*math.sin(2*math.pi*j/seg), z) for j in range(seg)]
    loft(m, [ellipse_ring(-0.20,0.50,0.205,0.16),
             ellipse_ring(-0.19,0.64,0.23,0.175),
             ellipse_ring(-0.17,0.79,0.215,0.155),
             ellipse_ring(-0.16,0.89,0.16,0.12)], 'lilac', smooth=True)
    # jacket: purple chest panel, silver zipper, outline star, collar
    ellipsoid(m, (0,-0.045,0.71), (0.145,0.06,0.20), 'purple_deep', seg=22, rings=16)
    box(m, (0,0.012,0.71), (0.024,0.022,0.36), 'metal')
    decal(m, [(0.055,0.016,0.765),(0.135,0.006,0.765),
              (0.135,0.0,0.845),(0.055,0.008,0.845)], CHEST,
          'purple_deep', outward=(0.3,1,0))
    torus(m, (0,-0.155,0.905), 0.095, 0.032, 'purple_deep',
          normal=(0,0.25,1), seg=24, tseg=10)
    # arms with white sleeve stripe, hands gripping the wheel (+ fingers)
    for s in (-1, 1):
        arm = [(s*0.21,-0.16,0.84),(s*0.30,-0.02,0.68),(s*0.155,0.05,0.635)]
        tube(m, arm, 0.064, 'lilac', seg=14)
        stripe = [(s*0.255,-0.16,0.85),(s*0.345,-0.02,0.69),
                  (s*0.205,0.04,0.645)]
        tube(m, stripe, 0.014, 'white', seg=8)
        ellipsoid(m, (s*0.155,0.075,0.65), (0.06,0.06,0.06), 'skin',
                  seg=16, rings=12)
    # neck + head with painted face texture
    cylinder(m, (0,-0.155,0.87), (0,-0.15,0.97), 0.058, 0.058, 'skin', seg=14)
    ellipsoid(m, (0,-0.13,1.06), (0.175,0.16,0.185), 'skin',
              seg=36, rings=26, uv_region=FACE)
    for s in (-1, 1):
        ellipsoid(m, (s*0.172,-0.13,1.05), (0.032,0.038,0.05), 'skin',
                  seg=12, rings=9)
    # ----- hair: big mass, back fall, fringe, long wavy locks, curls -----
    ellipsoid(m, (0,-0.285,1.10), (0.21,0.155,0.22), 'hair', seg=26, rings=18)
    ellipsoid(m, (0,-0.37,0.82), (0.21,0.10,0.34), 'hair', seg=22, rings=16)
    ellipsoid(m, (0,-0.22,1.25), (0.185,0.125,0.085), 'hair', seg=22, rings=14)
    rng = random.Random(7)
    shades = ('hair', 'hair_dark', 'hair_light', 'hair', 'hair_light')
    # shell curls around the head (face kept clear)
    for i in range(150):
        theta = rng.uniform(0, 2*math.pi)
        phi = rng.uniform(0.10, 2.80)
        x = 0.205*math.sin(phi)*math.cos(theta)
        y = -0.225 + 0.16*math.sin(phi)*math.sin(theta)
        z = 1.07 + 0.205*math.cos(phi)
        if y > -0.11 and abs(x) < 0.175 and z < 1.26:
            continue
        r = rng.uniform(0.038, 0.058)
        ellipsoid(m, (x, y, z), (r, r*0.92, r), shades[i % len(shades)],
                  seg=12, rings=9)
    # long wavy locks over the shoulders (front) and down the back
    for s in (-1, 1):
        for k in range(9):
            t = k / 8
            z = 1.14 - t*0.46
            x = s*(0.225 + 0.026*math.sin(k*1.9) - t*0.02)
            y = -0.13 + 0.04*math.cos(k*1.55) + t*0.04
            r = 0.068 - t*0.014
            ellipsoid(m, (x, y, z), (r, r, r*1.08), shades[k % len(shades)],
                      seg=13, rings=10)
        for k in range(8):  # back locks
            t = k / 7
            z = 1.10 - t*0.52
            x = s*(0.16 + 0.03*math.sin(k*2.1))
            y = -0.40 + 0.02*math.cos(k*1.7)
            r = 0.066 - t*0.012
            ellipsoid(m, (x, y, z), (r, r, r*1.08), shades[(k+2) % len(shades)],
                      seg=13, rings=10)
    # fringe curls across the forehead (above the eyes)
    frng = random.Random(11)
    for k in range(8):
        x = -0.14 + k*0.04 + frng.uniform(-0.006, 0.006)
        z = 1.27 - 0.02*abs(k-3.5)/3.5 + frng.uniform(-0.008, 0.008)
        r = frng.uniform(0.038, 0.052)
        ellipsoid(m, (x, -0.06 - 0.012*abs(k-3.5)/3.5, z), (r, r, r),
                  shades[k % len(shades)], seg=12, rings=9)
    # lilac star hair clip
    star_prism_xz(m, (0.185,-0.06,1.22), 0.045, 0.02, 'lilac_light', tilt_rz=0.3)
    return m

def build_wheel(radius, width):
    m = Mesh()
    seg = 40
    profile = [(-0.50,0.78),(-0.47,0.92),(-0.34,0.99),(0.0,1.015),
               (0.34,0.99),(0.47,0.92),(0.50,0.78)]
    rings = []
    for fx, fr in profile:
        ring = []
        for j in range(seg):
            t = 2*math.pi*j/seg
            ring.append((fx*width, radius*fr*math.sin(t), radius*fr*math.cos(t)))
        rings.append(ring)
    loft(m, rings, 'tire', smooth=True, cap_start=False, cap_end=False)
    # chunky tread blocks, two staggered rows
    for row, fx in enumerate((-0.26, 0.26)):
        for k in range(18):
            a = 2*math.pi*(k + 0.5*row)/18
            cy, cz = radius*0.975*math.sin(a), radius*0.975*math.cos(a)
            box(m, (fx*width, cy, cz),
                (width*0.40, radius*0.27, radius*0.075), 'tire_band', rx=a)
    # sidewalls + recessed rim + 5 spokes + gold hub (both faces)
    for s in (-1, 1):
        xo = s*width*0.50
        xi = s*width*0.28
        r_out = [(xo, radius*0.78*math.sin(2*math.pi*j/seg),
                  radius*0.78*math.cos(2*math.pi*j/seg)) for j in range(seg)]
        r_in = [(xi, radius*0.58*math.sin(2*math.pi*j/seg),
                 radius*0.58*math.cos(2*math.pi*j/seg)) for j in range(seg)]
        if s > 0:
            loft(m, [r_out, r_in], 'tire', smooth=True, cap_start=False, cap_end=False)
        else:
            loft(m, [r_in, r_out], 'tire', smooth=True, cap_start=False, cap_end=False)
        cylinder(m, (xi,0,0), (s*width*0.44,0,0), radius*0.58, radius*0.58,
                 'purple_deep', seg=seg)
        torus(m, (s*width*0.47,0,0), radius*0.55, radius*0.055, 'lilac',
              normal=(1,0,0), seg=36, tseg=10)
        for k in range(5):
            a = k*2*math.pi/5 + 0.3
            cy, cz = radius*0.30*math.sin(a), radius*0.30*math.cos(a)
            box(m, (s*width*0.45, cy, cz), (width*0.15, radius*0.64, radius*0.21),
                'lilac', rx=a)
        cylinder(m, (s*width*0.38,0,0), (s*width*0.55,0,0),
                 radius*0.17, radius*0.17, 'gold', seg=18)
    return m

# ---------- SPM writer (mirrors official stk-blender exporter) ----------
def pack_2101010(v):
    ret = 0
    for i in range(3):
        x = min(1.0, max(-1.0, v[i]))
        part = int(x*511.0 + 0.5) if x > 0 else int(x*512.0 - 0.5)
        ret |= (part & 1023) << (10*i)
    return struct.pack('<I', ret)

def write_spm(mesh, path, texture='lunna.png'):
    verts, index_of, indices = [], {}, []
    for tri in mesh.tris:
        ps, ns, uvs = tri[0:3], tri[3:6], tri[6:9]
        for i in (2, 1, 0):  # exporter reverses triangle order
            key = (tuple(round(c, 5) for c in ps[i]),
                   tuple(round(c, 4) for c in ns[i]),
                   tuple(round(c, 5) for c in uvs[i]))
            if key not in index_of:
                index_of[key] = len(verts)
                verts.append((ps[i], ns[i], uvs[i]))
            indices.append(index_of[key])
    assert len(verts) < 65536, len(verts)
    xs = [v[0][0] for v in verts]; ys = [v[0][1] for v in verts]
    zs = [v[0][2] for v in verts]
    buf = bytearray()
    buf += struct.pack('<H', 20563)          # "SP"
    buf += struct.pack('<B', (1 << 3) | 2)   # version 1, type SPMN (static)
    buf += struct.pack('<B', 1)              # normals only
    for f in (min(xs), min(zs), min(ys), max(xs), max(zs), max(ys)):
        buf += struct.pack('<f', f)          # bbox in STK coords
    buf += struct.pack('<H', 1)              # material count
    for name in (texture, ''):
        enc = name.encode()
        buf += struct.pack('<B', len(enc)) + enc
    buf += struct.pack('<H', 1)              # sector count
    buf += struct.pack('<H', 1)              # mesh buffer count
    buf += struct.pack('<I', len(verts))
    buf += struct.pack('<I', len(indices))
    buf += struct.pack('<H', 0)              # material id
    for p, n, uv in verts:
        buf += struct.pack('<fff', p[0], p[2], p[1])
        buf += pack_2101010((n[0], n[2], n[1]))
        buf += struct.pack('<ee', uv[0], uv[1])
    fmt = '<H' if len(verts) > 255 else '<B'
    for idx in indices:
        buf += struct.pack(fmt, idx)
    with open(path, 'wb') as f:
        f.write(buf)
    return len(verts), len(indices)//3, len(buf)

def read_spm(path):
    """Parse SPM back following stk-code sp_mesh_loader.cpp createMesh."""
    data = open(path, 'rb').read()
    off = 0
    def take(fmt):
        nonlocal off
        size = struct.calcsize(fmt)
        vals = struct.unpack_from(fmt, data, off); off += size
        return vals
    assert data[0:2] == b'SP'; off = 2
    byte = take('<B')[0]
    version, typ = byte >> 3, byte & 7
    assert version == 1 and typ == 2, (version, typ)
    flags = take('<B')[0]
    assert flags == 1
    bbox = take('<6f')
    mats = []
    for _ in range(take('<H')[0]):
        pair = []
        for _ in range(2):
            ln = take('<B')[0]
            pair.append(data[off:off+ln].decode()); off += ln
        mats.append(tuple(pair))
    sectors = take('<H')[0]
    total_v = total_i = 0
    for _ in range(sectors):
        for _ in range(take('<H')[0]):
            vc, ic, mid = take('<IIH')
            assert vc <= 65535 and mid < len(mats)
            off += vc * (12 + 4 + 4)  # pos + normal + uv(2 half)
            off += ic * (2 if vc > 255 else 1)
            total_v += vc; total_i += ic
    assert off == len(data), (off, len(data))
    return {'bbox_stk': bbox, 'materials': mats,
            'vertices': total_v, 'triangles': total_i//3, 'bytes': len(data)}

# ---------- atlas / icon / shadow ----------
def star_polygon(cx, cy, R, r=None):
    return [(cx + x, cy - y) for x, y in star_points(R, r)]

def draw_face(d, rect):
    """Paint Lunna's face into the head-wrap region. Face centre x = middle
    (u=0.5 is +Y/front); region edges meet at the back of the head."""
    x0, y0, x1, y1 = rect
    W, H = x1-x0, y1-y0
    cx = x0 + W//2
    skin, skin_d = PALETTE['skin'], PALETTE['skin_dark']
    hair, hair_d, hair_l = PALETTE['hair'], PALETTE['hair_dark'], PALETTE['hair_light']
    d.rectangle(rect, fill=skin)
    # soft side/back shading
    for i in range(90):
        a = i/90
        col = tuple(int(skin[k]*(1-0.22*a) + hair_d[k]*0.22*a) for k in range(3))
        d.line([(x0+i, y0), (x0+i, y1)], fill=col)
        d.line([(x1-1-i, y0), (x1-1-i, y1)], fill=col)
    # hair covering back + sides of the wrap
    d.rectangle([x0, y0, x0+150, y1], fill=hair)
    d.rectangle([x1-150, y0, x1, y1], fill=hair)
    for sx in (x0+150, x1-150):
        for k in range(9):  # wavy side edge
            yy = y0 + 90 + k*105
            d.ellipse([sx-52, yy-58, sx+52, yy+58], fill=hair)
    # top hairline with scalloped fringe edge
    d.rectangle([x0, y0, x1, y0+185], fill=hair)
    for k in range(9):
        xx = x0 + 70 + k*110
        d.ellipse([xx-72, y0+95, xx+72, y0+275], fill=hair)
    # caramel highlight strands in the painted hair
    rng = random.Random(3)
    for _ in range(46):
        xx = rng.choice([rng.uniform(x0+15, x0+185), rng.uniform(x1-185, x1-15),
                         rng.uniform(x0+120, x1-120)])
        yy = rng.uniform(y0+15, y0+190) if x0+185 < xx < x1-185 \
            else rng.uniform(y0+15, y1-160)
        ln = rng.uniform(60, 150)
        d.arc([xx-26, yy, xx+26, yy+ln], start=300, end=115,
              fill=hair_l, width=7)
    # rosy cheeks (soft)
    cheek = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cheek)
    for s in (-1, 1):
        ex = cx + s*158
        cd.ellipse([ex-78, y0+500, ex+78, y0+612], fill=(246, 115, 140, 205))
    cheek = cheek.filter(ImageFilter.GaussianBlur(16))
    # brows
    for s in (-1, 1):
        ex = cx + s*96
        d.arc([ex-62, y0+318, ex+62, y0+392], start=195, end=345,
              fill=hair_d, width=15)
    # big expressive eyes: white, iris, pupil, highlights, lashes
    for s in (-1, 1):
        ex, ey = cx + s*96, y0+452
        d.ellipse([ex-54, ey-66, ex+54, ey+66], fill=(255, 255, 255))
        d.ellipse([ex-37, ey-52, ex+37, ey+58], fill=(112, 64, 34))
        d.ellipse([ex-37, ey-52, ex+37, ey+58], outline=(70, 38, 20), width=5)
        d.ellipse([ex-19, ey-34, ex+19, ey+40], fill=(26, 16, 14))
        d.ellipse([ex-24, ey-46, ex-2, ey-22], fill=(255, 255, 255))
        d.ellipse([ex+8, ey+16, ex+24, ey+32], fill=(255, 240, 230))
        # upper lash line + flicks
        d.arc([ex-58, ey-72, ex+58, ey+60], start=180, end=360,
              fill=(38, 24, 20), width=13)
        for k in range(3):
            lx = ex + s*(44 + k*10)
            d.line([(lx, ey-44-k*7), (lx + s*20, ey-66-k*9)],
                   fill=(38, 24, 20), width=8)
        d.arc([ex-50, ey-52, ex+50, ey+70], start=25, end=155,
              fill=(150, 96, 70), width=5)
    # nose + smiling mouth
    d.arc([cx-17, y0+520, cx+20, y0+568], start=15, end=150,
          fill=skin_d, width=8)
    d.ellipse([cx-7, y0+548, cx+9, y0+560], fill=skin_d)
    d.arc([cx-58, y0+578, cx+58, y0+672], start=18, end=162,
          fill=(176, 74, 92), width=13)
    d.ellipse([cx-34, y0+638, cx+34, y0+664], fill=(244, 140, 158))
    d.arc([cx-58, y0+578, cx+58, y0+672], start=30, end=150,
          fill=(120, 44, 60), width=6)
    return cheek

def make_atlas(path):
    img = Image.new('RGB', (ATLAS, ATLAS), PALETTE['lilac'])
    d = ImageDraw.Draw(img)
    for i, name in enumerate(COLORS):
        x, y = (i % 8)*CELL, (i // 8)*CELL
        d.rectangle([x, y, x+CELL-1, y+CELL-1], fill=PALETTE[name])
    # plate (bigger, higher contrast)
    d.rounded_rectangle([PLATE[0]+8, PLATE[1]+8, PLATE[2]-9, PLATE[3]-9],
                        radius=42, fill=(252,252,255),
                        outline=PALETTE['purple_deep'], width=16)
    font = None
    font_paths = ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
                  '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
                  '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf',
                  '/usr/share/fonts/truetype/freefont/FreeSansBold.ttf')
    for fp in font_paths:
        if os.path.exists(fp):
            font = ImageFont.truetype(fp, 124); break
    if font is None:
        # Placa sem texto em silêncio é pior que build quebrado:
        # falha alto para instalarem a fonte (CI: fonts-dejavu-core).
        raise SystemExit(
            'ERRO: nenhuma fonte Bold encontrada para a placa LUNNA; '
            'instale fonts-dejavu-core (procurado em: '
            + ', '.join(font_paths) + ')')
    text = '★ LUNNA ★'
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
    d.text(((PLATE[0]+PLATE[2]-tw)/2 - bbox[0],
            (PLATE[1]+PLATE[3]-th)/2 - bbox[1]),
           text, font=font, fill=PALETTE['purple_deep'])
    # hood outline star / filled star
    d.rectangle([STAR[0], STAR[1], STAR[2]-1, STAR[3]-1], fill=PALETTE['lilac_light'])
    pts = star_polygon((STAR[0]+STAR[2])/2, (STAR[1]+STAR[3])/2, 218, 98)
    d.polygon(pts, outline=(255,255,255), width=30)
    d.rectangle([STAR_DARK[0], STAR_DARK[1], STAR_DARK[2]-1, STAR_DARK[3]-1],
                fill=PALETTE['lilac_dark'])
    d.polygon(star_polygon((STAR_DARK[0]+STAR_DARK[2])/2,
                           (STAR_DARK[1]+STAR_DARK[3])/2, 205, 92),
              fill=(255,255,255))
    # face (cheeks composited after)
    cheek = draw_face(d, FACE)
    img.paste(Image.alpha_composite(
        img.crop(FACE).convert('RGBA'), cheek).convert('RGB'), (FACE[0], FACE[1]))
    d = ImageDraw.Draw(img)
    # side pod: swoosh + three stars
    d.rectangle([SIDE[0], SIDE[1], SIDE[2]-1, SIDE[3]-1], fill=PALETTE['lilac_dark'])
    d.polygon([(SIDE[0], SIDE[3]-40), (SIDE[2], SIDE[1]+70),
               (SIDE[2], SIDE[1]+150), (SIDE[0], SIDE[3]+30)],
              fill=PALETTE['lilac_light'])
    for (fx, fy, R) in ((0.30,0.36,52),(0.44,0.28,38),(0.56,0.22,30)):
        d.polygon(star_polygon(SIDE[0]+fx*(SIDE[2]-SIDE[0]),
                               SIDE[1]+fy*(SIDE[3]-SIDE[1]), R),
                  fill=(255,255,255))
    # angular LED headlight
    d.rectangle([HEADLIGHT[0], HEADLIGHT[1], HEADLIGHT[2]-1, HEADLIGHT[3]-1],
                fill=PALETTE['dark'])
    hx, hy = HEADLIGHT[0], HEADLIGHT[1]
    d.polygon([(hx+40,hy+170),(hx+330,hy+70),(hx+470,hy+70),(hx+180,hy+190),
               (hx+60,hy+190)], fill=(255,255,255))
    d.polygon([(hx+70,hy+205),(hx+300,hy+125),(hx+420,hy+125),(hx+190,hy+215)],
              fill=PALETTE['lilac_light'])
    # chest outline star on purple
    d.rectangle([CHEST[0], CHEST[1], CHEST[2]-1, CHEST[3]-1],
                fill=PALETTE['purple_deep'])
    d.polygon(star_polygon((CHEST[0]+CHEST[2])/2, (CHEST[1]+CHEST[3])/2, 170, 76),
              outline=(255,255,255), width=16)
    # vertical lilac gradient (image top = light)
    top, mid, bot = PALETTE['lilac_light'], PALETTE['lilac'], PALETTE['lilac_dark']
    for yy in range(GRAD[1], GRAD[3]):
        t = (yy-GRAD[1])/(GRAD[3]-GRAD[1])
        if t < 0.5:
            col = tuple(int(top[k]+(mid[k]-top[k])*t*2) for k in range(3))
        else:
            col = tuple(int(mid[k]+(bot[k]-mid[k])*(t-0.5)*2) for k in range(3))
        d.line([(GRAD[0], yy), (GRAD[2]-1, yy)], fill=col)
    img.save(path)
    return img

def make_shadow(path):
    img = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i in range(24, 0, -1):
        a = int(150 * (1 - i/25))
        d.ellipse([128-118*i/24, 128-104*i/24, 128+118*i/24, 128+104*i/24],
                  fill=(0, 0, 0, a))
    img.save(path)

# ---------- preview renderer (numpy z-buffer, textured, warm light) ----------
def render(meshes, atlas_img, path, size=900, azimuth=35, elevation=18,
           bg_top=(74, 48, 96), bg_bot=(26, 18, 40)):
    import numpy as np
    SS = 2
    S = size * SS
    az, el = math.radians(azimuth), math.radians(elevation)
    cam_dir = np.array([math.sin(az)*math.cos(el), math.cos(az)*math.cos(el),
                        math.sin(el)])
    right = np.cross([0, 0, 1], cam_dir); right /= np.linalg.norm(right)
    up = np.cross(cam_dir, right)
    tris_p, tris_n, tris_uv = [], [], []
    for mesh, off in meshes:
        off = np.array(off, dtype=float)
        for tri in mesh.tris:
            tris_p.append([np.array(tri[i], dtype=float) + off for i in range(3)])
            tris_n.append([tri[3+i] for i in range(3)])
            tris_uv.append([tri[6+i] for i in range(3)])
    P = np.array(tris_p); N = np.array(tris_n, dtype=float); UV = np.array(tris_uv)
    # backface cull
    # no backface culling: authored winding is inward (exporter reverses)
    sx = P @ right; sy = P @ up; depth = P @ cam_dir
    scale = S*0.90 / max(sx.max()-sx.min(), sy.max()-sy.min())
    cx, cy = (sx.max()+sx.min())/2, (sy.max()+sy.min())/2
    X = S/2 + (sx-cx)*scale; Y = S/2 - (sy-cy)*scale
    atlas = np.asarray(atlas_img).astype(float)
    AH, AW = atlas.shape[:2]
    # background: warm vertical gradient + ground shadow
    grad = np.linspace(0, 1, S)[:, None, None]
    img = (np.array(bg_top)*(1-grad) + np.array(bg_bot)*grad)
    img = np.repeat(img, S, axis=1).copy()
    gy = int(S*0.86)
    yy, xx = np.mgrid[0:S, 0:S]
    ell = ((xx-S/2)/(S*0.40))**2 + ((yy-gy)/(S*0.075))**2
    img *= (1 - 0.45*np.exp(-ell*2.2))[..., None]
    zbuf = np.full((S, S), -1e9)
    key = np.array([0.45, 0.65, 0.75]); key /= np.linalg.norm(key)
    fill = np.array([-0.6, 0.35, 0.3]); fill /= np.linalg.norm(fill)
    for t in range(len(P)):
        x0, x1 = int(max(0, X[t].min())), int(min(S-1, X[t].max())+1)
        y0, y1 = int(max(0, Y[t].min())), int(min(S-1, Y[t].max())+1)
        if x1 <= x0 or y1 <= y0:
            continue
        gx, gy_ = np.meshgrid(np.arange(x0, x1)+0.5, np.arange(y0, y1)+0.5)
        (ax, ay), (bx, by), (cx2, cy2) = zip(X[t], Y[t])
        den = (by-cy2)*(ax-cx2) + (cx2-bx)*(ay-cy2)
        if abs(den) < 1e-9:
            continue
        w0 = ((by-cy2)*(gx-cx2) + (cx2-bx)*(gy_-cy2)) / den
        w1 = ((cy2-ay)*(gx-cx2) + (ax-cx2)*(gy_-cy2)) / den
        w2 = 1 - w0 - w1
        inside = (w0 >= -0.001) & (w1 >= -0.001) & (w2 >= -0.001)
        if not inside.any():
            continue
        d = w0*depth[t,0] + w1*depth[t,1] + w2*depth[t,2]
        sub_z = zbuf[y0:y1, x0:x1]
        hit = inside & (d > sub_z)
        if not hit.any():
            continue
        n = (w0[...,None]*N[t,0] + w1[...,None]*N[t,1] + w2[...,None]*N[t,2])
        n /= (np.linalg.norm(n, axis=2, keepdims=True) + 1e-12)
        uv = w0[...,None]*UV[t,0] + w1[...,None]*UV[t,1] + w2[...,None]*UV[t,2]
        u = np.clip(uv[...,0], 0, 0.9999); v = np.clip(uv[...,1], 0, 0.9999)
        tex = atlas[np.clip(((1-v)*AH).astype(int), 0, AH-1),
                    np.clip((u*AW).astype(int), 0, AW-1)]
        diff = np.clip(n @ key, 0, 1)*0.78 + np.clip(n @ fill, 0, 1)*0.28
        half = key + cam_dir; half /= np.linalg.norm(half)
        spec = np.clip(n @ half, 0, 1)**42 * 0.30
        light = 0.40 + diff
        col = tex*light[...,None] + 255*spec[...,None]
        region = img[y0:y1, x0:x1]
        region[hit] = col[hit]
        sub_z[hit] = d[hit]
    out = Image.fromarray(np.clip(img, 0, 255).astype('uint8'))
    out = out.resize((size, size), Image.LANCZOS)
    if path:
        out.save(path)
    return out

KART_XML = '''<?xml version="1.0" encoding="utf-8"?>
<!-- Lunna - piloto da Familia Kart, kart customizado para SuperTuxKart.
     Modelo 3D gerado por script (low-poly), sem animacoes de piloto. -->
<kart name              = "Lunna"
      version           = "3"
      model-file        = "lunna.spm"
      icon-file         = "lunna_icon.png"
      minimap-icon-file = "lunna_map_icon.png"
      shadow-file       = "lunna_shadow.png"
      type              = "medium"
      groups            = "standard"
      rgb               = "0.69 0.45 0.95" >
  <sounds engine="small">
    <skid name="default"/>
  </sounds>
  <wheels>
    <front-right position="0.47 0.21 0.44" model="wheel-front-right.spm"/>
    <front-left  position="-0.47 0.21 0.44" model="wheel-front-left.spm"/>
    <rear-right  position="0.49 0.255 -0.43" model="wheel-rear-right.spm"/>
    <rear-left   position="-0.49 0.255 -0.43" model="wheel-rear-left.spm"/>
  </wheels>
  <nitro-emitter>
    <nitro-emitter-a position="0.17 0.19 -0.78"/>
    <nitro-emitter-b position="-0.17 0.19 -0.78"/>
  </nitro-emitter>
  <exhaust file="kart_exhaust.xml"/>
</kart>
'''

MATERIALS_XML = '''<?xml version="1.0" encoding="utf-8"?>
<materials>
</materials>
'''

LEIA_ME = '''LUNNA NO SUPERTUXKART - KART DE TESTE
=====================================

O que e: a Lunna (kart lilas com estrela e placa LUNNA) como piloto
jogavel no SuperTuxKart, o jogo de kart 3D gratis. Este e o teste:
se ela aparecer e correr direitinho, fazemos Mayra, Junior,
Thaylanna e Thaynna do mesmo jeito.

COMO INSTALAR
1. Instale o SuperTuxKart no PC pelo site oficial:
   https://supertuxkart.net  (botao Download, versao Windows)
2. Abra o jogo uma vez e feche. Isso cria as pastas dele.
3. Aperte Windows+R, cole o caminho abaixo e aperte Enter:
   %APPDATA%\\supertuxkart\\addons\\karts
   (Se a pasta karts nao existir, crie uma pasta chamada karts
   dentro de addons.)
4. Copie a pasta "lunna" inteira (a que veio neste ZIP) para
   dentro dessa pasta karts.
5. Abra o SuperTuxKart de novo, entre em uma corrida e, na tela
   de escolha do piloto, procure a Lunna (grupo Standard/Todos).

SE NAO APARECER
- Confira se ficou assim: ...\\addons\\karts\\lunna\\kart.xml
  (a pasta lunna dentro de karts, sem pasta repetida no meio).
- Feche e abra o jogo de novo depois de copiar.

OBSERVACAO
Neste primeiro teste a Lunna ainda nao tem animacoes (ela nao vira
a cabeca nas curvas nem comemora no final), mas o kart corre,
vira, usa nitro e itens normalmente. As animacoes entram depois
que o teste passar.
'''

def main():
    os.makedirs(OUT, exist_ok=True)
    kart = build_kart()
    wheel_f = build_wheel(0.21, 0.24)
    wheel_r = build_wheel(0.255, 0.28)
    atlas = make_atlas(os.path.join(OUT, 'lunna.png'))
    make_shadow(os.path.join(OUT, 'lunna_shadow.png'))
    stats = {}
    stats['lunna.spm'] = write_spm(kart, os.path.join(OUT, 'lunna.spm'))
    for name, w in (('wheel-front-right.spm', wheel_f),
                    ('wheel-front-left.spm', wheel_f),
                    ('wheel-rear-right.spm', wheel_r),
                    ('wheel-rear-left.spm', wheel_r)):
        stats[name] = write_spm(w, os.path.join(OUT, name))
    meshes = [(kart, (0, 0, 0)),
              (wheel_f, (0.47, 0.44, 0.21)), (wheel_f, (-0.47, 0.44, 0.21)),
              (wheel_r, (0.49, -0.43, 0.255)), (wheel_r, (-0.49, -0.43, 0.255))]
    if not NO_PREVIEW:
        os.makedirs(PREVIEW_DIR, exist_ok=True)
        render(meshes, atlas,
               os.path.join(PREVIEW_DIR, 'previa-lunna2-frente.png'),
               azimuth=32, elevation=16)
        render(meshes, atlas,
               os.path.join(PREVIEW_DIR, 'previa-lunna2-tras.png'),
               azimuth=212, elevation=16)
        render(meshes, atlas,
               os.path.join(PREVIEW_DIR, 'previa-lunna2-lado.png'),
               azimuth=90, elevation=9)
        print('prévias em', PREVIEW_DIR)
    # Ícone renderizado só em memória: nenhum previa-*.png sobra
    # junto da pasta do kart (vazaria para o pacote via extra-assets).
    icon = render(meshes, atlas, None,
                  size=512, azimuth=24, elevation=13,
                  bg_top=(96, 58, 140), bg_bot=(52, 30, 84))
    icon.resize((128, 128), Image.LANCZOS).save(os.path.join(OUT, 'lunna_icon.png'))
    icon.resize((64, 64), Image.LANCZOS).save(os.path.join(OUT, 'lunna_map_icon.png'))
    open(os.path.join(OUT, 'kart.xml'), 'w').write(KART_XML)
    open(os.path.join(OUT, 'materials.xml'), 'w').write(MATERIALS_XML)
    open(os.path.join(OUT, 'licenses.txt'), 'w').write(
        'Lunna kart for SuperTuxKart.\n'
        'Model, texture and icons generated by script for Mayra (Familia Kart).\n'
        'Free to use and modify.\n')
    # ---- verification ----
    import xml.etree.ElementTree as ET
    for name in stats:
        info = read_spm(os.path.join(OUT, name))
        print(name, 'verts/tris/bytes=', stats[name], 'parsed ok, mats=',
              info['materials'])
    bb = read_spm(os.path.join(OUT, 'lunna.spm'))['bbox_stk']
    print('kart bbox STK (xmin,ymin,zmin,xmax,ymax,zmax)=',
          tuple(round(v, 3) for v in bb),
          'width=%.2f height=%.2f length=%.2f' %
          (bb[3]-bb[0], bb[4]-bb[1], bb[5]-bb[2]))
    for fn in ('kart.xml', 'materials.xml'):
        ET.parse(os.path.join(OUT, fn)); print(fn, 'well-formed')
    for fn, want in (('lunna_icon.png', (128, 128)),
                     ('lunna_map_icon.png', (64, 64)),
                     ('lunna_shadow.png', (256, 256)),
                     ('lunna.png', (2048, 2048))):
        got = Image.open(os.path.join(OUT, fn)).size
        assert got == want, (fn, got, want)
        print(fn, got, 'ok')
    for fn in sorted(os.listdir(OUT)):
        print(' ', fn, os.path.getsize(os.path.join(OUT, fn)))

if __name__ == '__main__':
    main()
