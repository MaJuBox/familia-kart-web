#!/usr/bin/env python3
"""Núcleo SPM compartilhado do Família Kart (escritor/leitor/mescla).

Formato: SPM estático tipo 2, versão 1, só normais — exatamente o que
tools/build_lunna.py escreve (que espelha o exportador oficial
io_scene_spm), estendido para vários materiais/buffers como já faz
tools/build_leonardo.py (semáforo). build_lunna.py NÃO é importado
aqui porque ele lê sys.argv na importação; este módulo é a cópia
reutilizável e testável do mesmo formato.

COORDENADAS DE AUTORIA (usadas em todo este módulo e nos scripts que
o importam): x = direita, y = frente, z = cima, metros — as mesmas
do build_lunna.py. Na escrita, a posição vira (x, z, y) [coords STK:
x direita, y cima, z frente], a normal idem (2_10_10_10_rev) e a
ordem dos índices do triângulo é invertida, como no exportador
oficial. UV: v=0 embaixo da imagem (convenção OpenGL/STK).

PADRÃO DO ASSENTO (âncora piloto↔kart, vale para GLB, placeholder e
combos):
- Kart: origem no chão, centro entre os eixos; frente = +y.
  O ponto do assento (topo do banco, centro do quadril do piloto) é
  SEAT_ANCHOR = (0, -0.20, 0.45).
- Piloto: origem NO ponto do assento. Ou seja, o modelo do piloto é
  gravado com o quadril em (0,0,0), olhando para +y; as pernas vão
  para y>0/z<0 e a cabeça para z>0 (cabeça ~z=0.87 no tamanho padrão).
- Combo = piloto transladado de SEAT_ANCHOR sobre o kart. Qualquer
  piloto encaixa em qualquer kart sem ajuste, desde que os dois
  sigam este padrão (conferir na prévia aprovada pela Mayra).
"""
import math
import os
import struct

SEAT_ANCHOR = (0.0, -0.20, 0.45)   # topo do banco, coords do kart
# Posições padrão das rodas (coords de autoria x,y,z), as da Lunna:
DEFAULT_WHEELS = {
    'wheel-front-right': (0.47, 0.44, 0.21),
    'wheel-front-left': (-0.47, 0.44, 0.21),
    'wheel-rear-right': (0.49, -0.43, 0.255),
    'wheel-rear-left': (-0.49, -0.43, 0.255),
}


def wheel_xml_pos(author_xyz):
    """Coords de autoria (x,frente,cima) -> atributo position do
    kart.xml, que é (x, cima, frente) nas coords do STK."""
    x, y, z = author_xyz
    return f"{x:.3f} {z:.3f} {y:.3f}"


# ---------------------------------------------------------------- malha
class Mesh:
    """Triângulos com material (nome da textura) por triângulo.

    tris: lista de (p1,p2,p3, n1,n2,n3, uv1,uv2,uv3, textura)
    Pontos/normais em coords de autoria; uv com v=0 embaixo.
    """

    def __init__(self):
        self.tris = []

    def tri(self, p1, p2, p3, texture, normals=None, uvs=None):
        if normals is None:
            n = face_normal(p1, p2, p3)
            normals = (n, n, n)
        if uvs is None:
            uvs = ((0.5, 0.5),) * 3
        self.tris.append((tuple(p1), tuple(p2), tuple(p3),
                          tuple(normals[0]), tuple(normals[1]),
                          tuple(normals[2]), tuple(uvs[0]), tuple(uvs[1]),
                          tuple(uvs[2]), texture))

    def quad(self, p1, p2, p3, p4, texture, normals=None, uvs=None):
        if uvs is None:
            uvs = ((0.5, 0.5),) * 4
        if normals is None:
            self.tri(p1, p2, p3, texture, uvs=(uvs[0], uvs[1], uvs[2]))
            self.tri(p1, p3, p4, texture, uvs=(uvs[0], uvs[2], uvs[3]))
        else:
            self.tri(p1, p2, p3, texture,
                     (normals[0], normals[1], normals[2]),
                     (uvs[0], uvs[1], uvs[2]))
            self.tri(p1, p3, p4, texture,
                     (normals[0], normals[2], normals[3]),
                     (uvs[0], uvs[2], uvs[3]))

    def extend(self, other, offset=(0.0, 0.0, 0.0), texture_prefix=''):
        ox, oy, oz = offset
        for t in other.tris:
            ps = [(p[0] + ox, p[1] + oy, p[2] + oz) for p in t[0:3]]
            self.tris.append((ps[0], ps[1], ps[2], t[3], t[4], t[5],
                              t[6], t[7], t[8], texture_prefix + t[9]))

    def bbox(self):
        xs = [p[0] for t in self.tris for p in t[0:3]]
        ys = [p[1] for t in self.tris for p in t[0:3]]
        zs = [p[2] for t in self.tris for p in t[0:3]]
        return ((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)))

    def textures(self):
        seen = []
        for t in self.tris:
            if t[9] not in seen:
                seen.append(t[9])
        return seen


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def norm(a):
    l = math.sqrt(sum(c * c for c in a)) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)


def face_normal(p1, p2, p3):
    return norm(cross(sub(p2, p1), sub(p3, p1)))


def rot(p, rx=0.0, ry=0.0, rz=0.0):
    x, y, z = p
    if rx:
        c, s = math.cos(rx), math.sin(rx)
        y, z = y * c - z * s, y * s + z * c
    if ry:
        c, s = math.cos(ry), math.sin(ry)
        x, z = x * c + z * s, -x * s + z * c
    if rz:
        c, s = math.cos(rz), math.sin(rz)
        x, y = x * c - y * s, x * s + y * c
    return (x, y, z)


# ------------------------------------------------------- primitivas simples
def box(m, c, s, texture, uv=(0.5, 0.5), rx=0.0, ry=0.0, rz=0.0):
    hx, hy, hz = s[0] / 2, s[1] / 2, s[2] / 2
    pts = {}
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                pts[(sx, sy, sz)] = add(c, rot((sx * hx, sy * hy, sz * hz),
                                               rx, ry, rz))
    faces = [((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)),
             ((-1, 1, -1), (-1, -1, -1), (-1, -1, 1), (-1, 1, 1)),
             ((-1, 1, -1), (1, 1, -1), (1, 1, 1), (-1, 1, 1)),
             ((1, -1, -1), (-1, -1, -1), (-1, -1, 1), (1, -1, 1)),
             ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)),
             ((-1, 1, -1), (1, 1, -1), (1, -1, -1), (-1, -1, -1))]
    for f in faces:
        m.quad(*[pts[k] for k in f], texture, uvs=(uv,) * 4)


def ellipsoid(m, c, r, texture, uv=(0.5, 0.5), seg=20, rings=14,
              rx=0.0, ry=0.0, rz=0.0, uv_region=None):
    """Elipsoide suave. uv_region=(u0,v0,u1,v1) envolve a região da
    textura ao redor (frente +y no centro u da região, v de cima
    para baixo a partir de v1). Sem uv_region, cor chapada em `uv`."""

    def pt(theta, phi):
        p = (r[0] * math.sin(phi) * math.cos(theta),
             r[1] * math.sin(phi) * math.sin(theta),
             r[2] * math.cos(phi))
        n = norm((p[0] / (r[0] * r[0]), p[1] / (r[1] * r[1]),
                  p[2] / (r[2] * r[2])))
        if uv_region:
            u = ((theta - math.pi / 2) / (2 * math.pi) + 0.5) % 1.0
            uu = uv_region[0] + u * (uv_region[2] - uv_region[0])
            vv = uv_region[3] - (phi / math.pi) * (uv_region[3] - uv_region[1])
            uvp = (uu, vv)
        else:
            uvp = uv
        return add(c, rot(p, rx, ry, rz)), rot(n, rx, ry, rz), uvp

    for i in range(rings):
        phi0 = math.pi * i / rings
        phi1 = math.pi * (i + 1) / rings
        for j in range(seg):
            t0 = 2 * math.pi * j / seg
            t1 = 2 * math.pi * (j + 1) / seg
            a, na, ua = pt(t0, phi0)
            b, nb, ub = pt(t1, phi0)
            cc, nc, uc = pt(t1, phi1)
            d, nd, ud = pt(t0, phi1)
            if uv_region and abs(ua[0] - ub[0]) > 0.4:
                # costura atrás: desembrulha u para não esticar a textura
                def raw(theta, phi):
                    u = (theta - math.pi / 2) / (2 * math.pi) + 0.5
                    return (uv_region[0] + u * (uv_region[2] - uv_region[0]),
                            uv_region[3] - (phi / math.pi) *
                            (uv_region[3] - uv_region[1]))
                ua, ub, uc, ud = (raw(t0, phi0), raw(t1, phi0),
                                  raw(t1, phi1), raw(t0, phi1))
            if i == 0:
                m.tri(a, cc, d, texture, (na, nc, nd), (ua, uc, ud))
            elif i == rings - 1:
                m.tri(a, b, cc, texture, (na, nb, nc), (ua, ub, uc))
            else:
                m.quad(a, b, cc, d, texture, (na, nb, nc, nd),
                       (ua, ub, uc, ud))


def cylinder(m, p1, p2, r1, r2, texture, uv=(0.5, 0.5), seg=16,
             caps=True):
    axis = norm(sub(p2, p1))
    helper = (0, 0, 1) if abs(axis[2]) < 0.9 else (1, 0, 0)
    u = norm(cross(axis, helper))
    v = cross(axis, u)
    length = math.sqrt(sum(c * c for c in sub(p2, p1))) or 1.0
    slope = (r1 - r2) / length
    ring1, ring2, ns = [], [], []
    for j in range(seg):
        t = 2 * math.pi * j / seg
        d = add(mul(u, math.cos(t)), mul(v, math.sin(t)))
        ring1.append(add(p1, mul(d, r1)))
        ring2.append(add(p2, mul(d, r2)))
        ns.append(norm(add(d, mul(axis, slope))))
    for j in range(seg):
        k = (j + 1) % seg
        m.quad(ring1[j], ring1[k], ring2[k], ring2[j], texture,
               (ns[j], ns[k], ns[k], ns[j]), (uv,) * 4)
    if caps:
        na = mul(axis, -1)
        for j in range(seg):
            k = (j + 1) % seg
            m.tri(p1, ring1[k], ring1[j], texture, (na, na, na), (uv,) * 3)
            m.tri(p2, ring2[j], ring2[k], texture,
                  (axis, axis, axis), (uv,) * 3)


def tube(m, points, r, texture, uv=(0.5, 0.5), seg=12):
    for a, b in zip(points, points[1:]):
        cylinder(m, a, b, r, r, texture, uv, seg=seg, caps=False)
    for p in points:
        ellipsoid(m, p, (r, r, r), texture, uv, seg=max(10, seg), rings=8)


def torus(m, c, R, r, texture, uv=(0.5, 0.5), normal=(0, 1, 0), seg=32,
          tseg=12):
    n = norm(normal)
    helper = (0, 0, 1) if abs(n[2]) < 0.9 else (1, 0, 0)
    u = norm(cross(n, helper))
    v = cross(n, u)

    def pt(t, ph):
        center = add(c, add(mul(u, R * math.cos(t)), mul(v, R * math.sin(t))))
        d = add(mul(u, math.cos(t) * math.cos(ph)),
                add(mul(v, math.sin(t) * math.cos(ph)), mul(n, math.sin(ph))))
        return add(center, mul(d, r)), norm(d)

    for i in range(seg):
        t0 = 2 * math.pi * i / seg
        t1 = 2 * math.pi * (i + 1) / seg
        for j in range(tseg):
            p0 = 2 * math.pi * j / tseg
            p1 = 2 * math.pi * (j + 1) / tseg
            a, na = pt(t0, p0)
            b, nb = pt(t1, p0)
            cc, nc = pt(t1, p1)
            d, nd = pt(t0, p1)
            m.quad(a, b, cc, d, texture, (na, nb, nc, nd), (uv,) * 4)


def decal(m, corners, texture, uv_rect, outward=(0, 1, 0)):
    """Retângulo texturizado. corners: inf-esq, inf-dir, sup-dir,
    sup-esq vistos de fora; uv_rect=(u0,v0,u1,v1), v0 embaixo."""
    uvs = [(uv_rect[0], uv_rect[1]), (uv_rect[2], uv_rect[1]),
           (uv_rect[2], uv_rect[3]), (uv_rect[0], uv_rect[3])]
    n = face_normal(corners[0], corners[1], corners[2])
    if sum(n[k] * outward[k] for k in range(3)) < 0:
        corners = [corners[0], corners[3], corners[2], corners[1]]
        uvs = [uvs[0], uvs[3], uvs[2], uvs[1]]
    m.quad(corners[0], corners[1], corners[2], corners[3], texture, uvs=uvs)


# ------------------------------------------------------------------- SPM
def _pack_2101010(v):
    ret = 0
    for i in range(3):
        x = min(1.0, max(-1.0, v[i]))
        part = int(x * 511.0 + 0.5) if x > 0 else int(x * 512.0 - 0.5)
        ret |= (part & 1023) << (10 * i)
    return struct.pack('<I', ret)


def _unpack_2101010(word):
    out = []
    for i in range(3):
        part = (word >> (10 * i)) & 1023
        if part >= 512:
            part -= 1024
        out.append(part / 512.0 if part < 0 else part / 511.0)
    return tuple(out)


def write_spm(mesh, path):
    """Grava SPM estático multi-material (1+ buffers por textura,
    fatiando em buffers de até 65535 vértices). Retorna estatísticas."""
    if not mesh.tris:
        raise ValueError('malha vazia, nada para gravar em ' + path)
    materials = mesh.textures()
    buffers = []          # (material_id, verts, indices)
    all_pts = []
    for mat_id, tex in enumerate(materials):
        verts, index_of, indices = [], {}, []

        def flush():
            if indices:
                buffers.append((mat_id, list(verts), list(indices)))
            verts.clear()
            index_of.clear()
            indices.clear()

        for tri in mesh.tris:
            if tri[9] != tex:
                continue
            ps, ns, uvs = tri[0:3], tri[3:6], tri[6:9]
            keys = []
            new_verts = 0
            for i in (2, 1, 0):        # exportador oficial inverte
                key = (tuple(round(c, 5) for c in ps[i]),
                       tuple(round(c, 4) for c in ns[i]),
                       tuple(round(c, 5) for c in uvs[i]))
                keys.append((key, i))
                if key not in index_of:
                    new_verts += 1
            if len(verts) + new_verts > 65535:
                flush()
            for key, i in keys:
                if key not in index_of:
                    index_of[key] = len(verts)
                    verts.append((ps[i], ns[i], uvs[i]))
                    all_pts.append(ps[i])
                indices.append(index_of[key])
        flush()
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    buf = bytearray()
    buf += struct.pack('<H', 20563)               # "SP"
    buf += struct.pack('<B', (1 << 3) | 2)        # versão 1, tipo SPMN
    buf += struct.pack('<B', 1)                   # só normais
    for f in (min(xs), min(zs), min(ys), max(xs), max(zs), max(ys)):
        buf += struct.pack('<f', f)               # bbox em coords STK
    buf += struct.pack('<H', len(materials))
    for tex in materials:
        for name in (tex, ''):
            enc = name.encode('utf-8')
            if len(enc) > 255:
                raise ValueError('nome de textura longo demais: ' + tex)
            buf += struct.pack('<B', len(enc)) + enc
    buf += struct.pack('<H', 1)                   # setores
    buf += struct.pack('<H', len(buffers))
    total_v = total_t = 0
    for mat_id, verts, indices in buffers:
        buf += struct.pack('<I', len(verts))
        buf += struct.pack('<I', len(indices))
        buf += struct.pack('<H', mat_id)
        for p, n, uv in verts:
            buf += struct.pack('<fff', p[0], p[2], p[1])
            buf += _pack_2101010((n[0], n[2], n[1]))
            buf += struct.pack('<ee', uv[0], uv[1])
        fmt = '<H' if len(verts) > 255 else '<B'
        for idx in indices:
            buf += struct.pack(fmt, idx)
        total_v += len(verts)
        total_t += len(indices) // 3
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(buf)
    (mn, mx) = mesh.bbox()
    return {'vertices': total_v, 'triangles': total_t, 'bytes': len(buf),
            'materials': materials, 'buffers': len(buffers),
            'bbox_author': (mn, mx)}


def read_spm(path, full=False):
    """Relê um SPM seguindo o sp_mesh_loader.cpp. Com full=True,
    devolve também a Mesh em coords de autoria (para mesclar combos);
    a ordem dos índices é desinvertida na leitura."""
    data = open(path, 'rb').read()
    off = 0

    def take(fmt):
        nonlocal off
        size = struct.calcsize(fmt)
        vals = struct.unpack_from(fmt, data, off)
        off += size
        return vals

    if data[0:2] != b'SP':
        raise ValueError(path + ': não é SPM (assinatura ausente)')
    off = 2
    byte = take('<B')[0]
    version, typ = byte >> 3, byte & 7
    if (version, typ) != (1, 2):
        raise ValueError(f'{path}: SPM versão/tipo inesperado '
                         f'({version},{typ}); esperado estático (1,2)')
    flags = take('<B')[0]
    if flags != 1:
        raise ValueError(f'{path}: flags SPM={flags}; este leitor só '
                         'trata normais sem cor/tangente (flags=1)')
    bbox_stk = take('<6f')
    mats = []
    for _ in range(take('<H')[0]):
        pair = []
        for _ in range(2):
            ln = take('<B')[0]
            pair.append(data[off:off + ln].decode('utf-8'))
            off += ln
        mats.append(tuple(pair))
    mesh = Mesh() if full else None
    total_v = total_i = 0
    buffers = []
    for _ in range(take('<H')[0]):                # setores
        for _ in range(take('<H')[0]):            # buffers
            vc, ic, mid = take('<IIH')
            if vc > 65535 or mid >= len(mats):
                raise ValueError(f'{path}: buffer inválido '
                                 f'(verts={vc}, material={mid})')
            verts = []
            for _ in range(vc):
                x, y, z = take('<fff')            # STK: x, cima, frente
                nword = take('<I')[0]
                u, v = take('<ee')
                nx, ny, nz = _unpack_2101010(nword)
                verts.append(((x, z, y), (nx, nz, ny), (u, v)))
            fmt = '<H' if vc > 255 else '<B'
            idx = [take(fmt)[0] for _ in range(ic)]
            if full:
                for k in range(0, ic, 3):
                    a, b, c = idx[k], idx[k + 1], idx[k + 2]
                    # escrita inverteu (2,1,0); leitura desinverte
                    tri = [verts[c], verts[b], verts[a]]
                    mesh.tris.append(
                        (tri[0][0], tri[1][0], tri[2][0],
                         tri[0][1], tri[1][1], tri[2][1],
                         tri[0][2], tri[1][2], tri[2][2], mats[mid][0]))
            buffers.append((mats[mid][0], vc, ic // 3))
            total_v += vc
            total_i += ic
    if off != len(data):
        raise ValueError(f'{path}: sobraram {len(data) - off} bytes '
                         'após o fim do SPM (arquivo corrompido?)')
    info = {'bbox_stk': bbox_stk, 'materials': mats, 'buffers': buffers,
            'vertices': total_v, 'triangles': total_i // 3,
            'bytes': len(data)}
    if full:
        info['mesh'] = mesh
        info['bbox_author'] = mesh.bbox()
    return info
