#!/usr/bin/env python3
"""Gera o gato Leonardo, o resgatador do Família Kart (referee do STK).

Uso:
    python3 tools/build_leonardo.py [pasta-de-saida] [--preview-dir PASTA]
                                    [--base-xml referee.xml-original]
                                    [--no-preview]

Saída padrão: ../../extra-assets/models/ (relativo a este script), que o
package.sh copia sobre data/ — ou seja, vira data/models/ no jogo.
Arquivos gerados: leonardo.spm, leonardo.png, traffic_light.png,
referee.xml e licenses.txt. Nenhum binário precisa ir para o git; o
build gera tudo (requer Pillow; numpy só para as prévias).

O Leonardo substitui o pássaro (Thunderbird) que resgata quem cai da
pista e segura o semáforo na largada. Como gato não voa (Mayra,
2026-12-12), ele vai num aviãozinho de resgate lilás/rosa com hélice,
asas com estrela e rodinhas, sentado na cabine segurando o semáforo
na frente. É um modelo ESTÁTICO (SPM tipo 2, sem esqueleto): ele não
bate asa, a hélice não gira nem mexe as patinhas — quem se move é
o jogo, que faz o referee descer/subir inteiro. Pose pensada para os
dois momentos: de frente para o piloto na largada (segurando o
semáforo com as patinhas, acima do nariz do avião) e de costas para
a câmera no resgate (capinha lilás com estrela, rabo para cima, kart
pendurado embaixo do avião).

IMPORTANTE — semáforo: o motor procura no modelo o buffer cuja textura
se chama "traffic_light.png" e troca a luz deslocando a textura na
VERTICAL: Referee::selectReadySetGo(rsg) faz
setTextureMatrix(buffer, {0, rsg*0.333}) (referee.cpp do STK).
Por isso a textura tem 3 painéis EMPILHADOS (256x512 cada: vermelho
aceso, amarelo aceso, verde aceso, de cima para baixo) e o UV da
frente cobre u 0..1, v 0..1/3 — o offset do motor escolhe o painel.
Painéis lado a lado (versão anterior) viravam retângulo liso no jogo:
o offset vertical fatiava os painéis horizontais.

IMPORTANTE — referee.xml: se --base-xml apontar para o referee.xml
original (extraído do zip de assets), todos os atributos dele
(escala, posição/ rotação na largada, frames) são preservados e só o
modelo muda para leonardo.spm. Sem isso, usa-se o modelo padrão
abaixo, com valores estimados a partir do comportamento do referee
original — conferir no primeiro build (screenshot da largada/resgate).

Coordenadas de autoria (como no build_lunna.py): x direita, y frente,
z cima; a escrita SPM converte para as coordenadas do STK do mesmo
jeito que o exportador oficial do stk-blender.
"""
import argparse
import math
import os
import struct
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------- paleta
PALETTE = {
    'orange':      (252, 252, 253),  # Leonardo é branco (Mayra, 2026-12-12)
    'orange_soft': (244, 245, 250),
    'cream':       (255, 243, 226),
    'white':       (255, 255, 255),
    'pink':        (255, 158, 186),
    'pink_dark':   (238, 105, 148),
    'red':         (226, 72, 92),
    'gold':        (255, 205, 92),
    'lilac':       (190, 152, 255),
    'lilac_dark':  (150, 98, 222),
    'purple_deep': (92, 58, 148),
    'dark':        (52, 44, 72),
    'black':       (34, 28, 44),
    'green_eye':   (62, 140, 235),   # olhos azuis grandes (referência)
    'orange_dark': (226, 230, 242),  # sombra suave do pelo, sem sujeira
    'sky':         (178, 222, 250),
}
COLORS = list(PALETTE)
ATLAS = 1024
CELL = 128                      # 8 swatches por linha, linhas 0..1
FACE = (0, 256, 512, 768)       # textura enrolada na cabeça (frente u=0.5)
TAG = (512, 256, 768, 512)      # plaquinha dourada com "L"
CAPE = (768, 256, 1024, 512)    # capinha lilás com estrelas


def swatch_uv(name):
    i = COLORS.index(name)
    cx = (i % 8) * CELL + CELL // 2
    cy = (i // 8) * CELL + CELL // 2
    return (cx / ATLAS, 1.0 - cy / ATLAS)


def region_uv(rect, fx, fy):
    x = rect[0] + fx * (rect[2] - rect[0])
    y = rect[1] + fy * (rect[3] - rect[1])
    return (x / ATLAS, 1.0 - y / ATLAS)


# ---------------------------------------------------------------- malha
class Mesh:
    """Triângulos com normais, UVs e material (0=gato, 1=semáforo)."""

    def __init__(self):
        self.tris = []

    def tri(self, p1, p2, p3, color, normals=None, uvs=None, mat=0):
        if normals is None:
            n = face_normal(p1, p2, p3)
            normals = (n, n, n)
        if uvs is None:
            uv = swatch_uv(color)
            uvs = (uv, uv, uv)
        self.tris.append((p1, p2, p3, normals[0], normals[1], normals[2],
                          uvs[0], uvs[1], uvs[2], mat))

    def quad(self, p1, p2, p3, p4, color, normals=None, uvs=None, mat=0):
        if uvs is not None:
            n = normals or (None,) * 4
            if normals:
                self.tri(p1, p2, p3, color, (n[0], n[1], n[2]),
                         (uvs[0], uvs[1], uvs[2]), mat)
                self.tri(p1, p3, p4, color, (n[0], n[2], n[3]),
                         (uvs[0], uvs[2], uvs[3]), mat)
            else:
                self.tri(p1, p2, p3, color, None, (uvs[0], uvs[1], uvs[2]), mat)
                self.tri(p1, p3, p4, color, None, (uvs[0], uvs[2], uvs[3]), mat)
        elif normals:
            self.tri(p1, p2, p3, color, (normals[0], normals[1], normals[2]),
                     mat=mat)
            self.tri(p1, p3, p4, color, (normals[0], normals[2], normals[3]),
                     mat=mat)
        else:
            self.tri(p1, p2, p3, color, mat=mat)
            self.tri(p1, p3, p4, color, mat=mat)


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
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


def ellipsoid(m, c, r, color, seg=24, rings=16, rx=0.0, ry=0.0, rz=0.0,
              uv_region=None):
    def pt(theta, phi):
        p = (r[0] * math.sin(phi) * math.cos(theta),
             r[1] * math.sin(phi) * math.sin(theta),
             r[2] * math.cos(phi))
        n = norm((p[0] / (r[0] ** 2), p[1] / (r[1] ** 2), p[2] / (r[2] ** 2)))
        uv = None
        if uv_region:
            u = ((theta - math.pi / 2) / (2 * math.pi) + 0.5) % 1.0
            uv = region_uv(uv_region, u, phi / math.pi)
        return add(c, rot(p, rx, ry, rz)), rot(n, rx, ry, rz), uv

    for i in range(rings):
        phi0, phi1 = math.pi * i / rings, math.pi * (i + 1) / rings
        for j in range(seg):
            t0, t1 = 2 * math.pi * j / seg, 2 * math.pi * (j + 1) / seg
            a, na, ua = pt(t0, phi0)
            b, nb, ub = pt(t1, phi0)
            cc, nc, uc = pt(t1, phi1)
            d, nd, ud = pt(t0, phi1)
            if uv_region and abs(ua[0] - ub[0]) > 0.4:
                def raw(theta, phi):
                    u = (theta - math.pi / 2) / (2 * math.pi) + 0.5
                    return region_uv(uv_region, u, phi / math.pi)
                ua, ub, uc, ud = (raw(t0, phi0), raw(t1, phi0),
                                  raw(t1, phi1), raw(t0, phi1))
            uvs = (ua, ub, uc, ud) if uv_region else None
            if i == 0:
                m.tri(a, cc, d, color, (na, nc, nd),
                      (uvs[0], uvs[2], uvs[3]) if uvs else None)
            elif i == rings - 1:
                m.tri(a, b, cc, color, (na, nb, nc),
                      (uvs[0], uvs[1], uvs[2]) if uvs else None)
            else:
                m.quad(a, b, cc, d, color, (na, nb, nc, nd), uvs)


def cylinder(m, p1, p2, r1, r2, color, seg=16, caps=True):
    axis = norm(sub(p2, p1))
    helper = (0, 0, 1) if abs(axis[2]) < 0.9 else (1, 0, 0)
    u = norm(cross(axis, helper))
    v = cross(axis, u)
    length = math.sqrt(sum(c * c for c in sub(p2, p1))) or 1e-6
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
        m.quad(ring1[j], ring1[k], ring2[k], ring2[j], color,
               (ns[j], ns[k], ns[k], ns[j]))
    if caps:
        na = mul(axis, -1)
        for j in range(seg):
            k = (j + 1) % seg
            m.tri(p1, ring1[k], ring1[j], color, (na, na, na))
            m.tri(p2, ring2[j], ring2[k], color, (axis, axis, axis))


def tube(m, points, r, color, seg=12, r_end=None):
    n = len(points)
    for i, (a, b) in enumerate(zip(points, points[1:])):
        ra = r if r_end is None else r + (r_end - r) * i / max(1, n - 2)
        rb = r if r_end is None else r + (r_end - r) * (i + 1) / max(1, n - 2)
        cylinder(m, a, b, ra, rb, color, seg=seg, caps=False)
    for i, p in enumerate(points):
        rr = r if r_end is None else r + (r_end - r) * i / max(1, n - 1)
        ellipsoid(m, p, (rr, rr, rr), color, seg=max(10, seg), rings=8)


def torus(m, c, R, r, color, normal=(0, 1, 0), seg=32, tseg=12):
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
        t0, t1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        for j in range(tseg):
            p0, p1 = 2 * math.pi * j / tseg, 2 * math.pi * (j + 1) / tseg
            a, na = pt(t0, p0)
            b, nb = pt(t1, p0)
            cc, nc = pt(t1, p1)
            d, nd = pt(t0, p1)
            m.quad(a, b, cc, d, color, (na, nb, nc, nd))


def rounded_box(m, c, s, r, color, rx=0.0, rz=0.0, seg=4):
    hx, hy, hz = s[0] / 2, s[1] / 2, s[2] / 2
    r = min(r, hx, hy, hz)

    def outline(ox, oy, rr):
        pts = []
        for (cx, cy, a0) in ((ox - rr, oy - rr, 0), (-(ox - rr), oy - rr, 90),
                             (-(ox - rr), -(oy - rr), 180),
                             (ox - rr, -(oy - rr), 270)):
            for i in range(seg + 1):
                a = math.radians(a0 + 90 * i / seg)
                pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        return pts

    levels = [(-hz, 0.86), (-hz + r * 0.7, 0.995),
              (hz - r * 0.7, 0.995), (hz, 0.86)]
    rings = []
    for z, sc in levels:
        rings.append([add(c, rot((x, y, z), rx=rx, rz=rz))
                      for x, y in outline(hx * sc, hy * sc, r * sc)])
    n = len(rings[0])
    for i in range(len(rings) - 1):
        for j in range(n):
            k = (j + 1) % n
            m.quad(rings[i][j], rings[i][k], rings[i + 1][k],
                   rings[i + 1][j], color)
    for ring, flip in ((rings[0], True), (rings[-1], False)):
        cen = tuple(sum(p[i] for p in ring) / n for i in range(3))
        for j in range(n):
            k = (j + 1) % n
            if flip:
                m.tri(cen, ring[k], ring[j], color)
            else:
                m.tri(cen, ring[j], ring[k], color)


def decal(m, corners, rect, color='white', outward=(0, 1, 0), mat=0,
          uv_override=None):
    """corners: BL, BR, TR, TL vistos de fora do decalque."""
    if uv_override:
        uvs = uv_override
    else:
        uvs = [region_uv(rect, 0, 1), region_uv(rect, 1, 1),
               region_uv(rect, 1, 0), region_uv(rect, 0, 0)]
    n = face_normal(corners[0], corners[1], corners[2])
    if sum(n[k] * outward[k] for k in range(3)) < 0:
        corners = [corners[0], corners[3], corners[2], corners[1]]
        uvs = [uvs[0], uvs[3], uvs[2], uvs[1]]
    m.quad(corners[0], corners[1], corners[2], corners[3], color,
           uvs=uvs, mat=mat)


def star_points(R, r=None):
    r = r or R * 0.46
    return [(R * math.cos(math.pi / 2 + i * math.pi / 5) if i % 2 == 0
             else r * math.cos(math.pi / 2 + i * math.pi / 5),
             R * math.sin(math.pi / 2 + i * math.pi / 5) if i % 2 == 0
             else r * math.sin(math.pi / 2 + i * math.pi / 5))
            for i in range(10)]


def star_prism_xz(m, c, R, thick, color):
    """Estrela no plano XZ (ponta para cima), extrudada em Y."""
    pts = star_points(R)
    front = [(c[0] + x, c[1] + thick / 2, c[2] + y) for x, y in pts]
    back = [(c[0] + x, c[1] - thick / 2, c[2] + y) for x, y in pts]
    cf = (c[0], c[1] + thick / 2, c[2])
    cb = (c[0], c[1] - thick / 2, c[2])
    for j in range(10):
        k = (j + 1) % 10
        m.tri(cf, front[k], front[j], color)
        m.tri(cb, back[j], back[k], color)
        m.quad(back[j], back[k], front[k], front[j], color)


def star_prism_xy(m, c, R, thick, color):
    """Estrela no plano XY (ponta para +Y), extrudada em Z (topo da asa)."""
    pts = star_points(R)
    top = [(c[0] + x, c[1] + y, c[2] + thick / 2) for x, y in pts]
    bot = [(c[0] + x, c[1] + y, c[2] - thick / 2) for x, y in pts]
    ct = (c[0], c[1], c[2] + thick / 2)
    cb = (c[0], c[1], c[2] - thick / 2)
    for j in range(10):
        k = (j + 1) % 10
        m.tri(ct, top[j], top[k], color)
        m.tri(cb, bot[k], bot[j], color)
        m.quad(bot[j], bot[k], top[k], top[j], color)


def star_prism_yz(m, c, R, thick, color):
    """Estrela no plano YZ (ponta para cima), extrudada em X (leme)."""
    pts = star_points(R)
    right = [(c[0] + thick / 2, c[1] + x, c[2] + y) for x, y in pts]
    left = [(c[0] - thick / 2, c[1] + x, c[2] + y) for x, y in pts]
    cr = (c[0] + thick / 2, c[1], c[2])
    cl = (c[0] - thick / 2, c[1], c[2])
    for j in range(10):
        k = (j + 1) % 10
        m.tri(cr, right[k], right[j], color)
        m.tri(cl, left[j], left[k], color)
        m.quad(left[j], left[k], right[k], right[j], color)


def build_plane(m):
    """Aviãozinho de resgate: gato não voa, então o Leonardo pilota.

    Fuselagem lilás sob o gato (a cabine fica na altura da cintura
    dele, origem do modelo), nariz + hélice na frente (y+), asa baixa
    rosa com estrela creme em cada ponta, leme com estrela, rodinhas.
    Envergadura ~2,2 e comprimento ~1,9: grande o bastante para ler
    como avião ao lado de um kart, sem engolir o gato. O fundo das
    rodinhas fica em z~-1,11; no resgate o kart pende abaixo disso.
    """
    # fuselagem gordinha + barriga rosa
    ellipsoid(m, (0, -0.02, -0.50), (0.34, 0.88, 0.30), 'lilac',
              seg=30, rings=20)
    ellipsoid(m, (0, 0.02, -0.66), (0.27, 0.72, 0.20), 'pink',
              seg=26, rings=18)
    # faixa rosa perto do nariz + nariz arredondado
    torus(m, (0, 0.58, -0.50), 0.265, 0.028, 'pink',
          normal=(0, 1, 0), seg=36, tseg=12)
    ellipsoid(m, (0, 0.78, -0.50), (0.24, 0.20, 0.24), 'lilac_dark',
              seg=24, rings=16)
    torus(m, (0, -0.34, -0.50), 0.30, 0.024, 'white',
          normal=(0, 1, 0), seg=36, tseg=10)
    for s in (-1, 1):
        star_prism_yz(m, (s * 0.325, 0.18, -0.46), 0.11, 0.025, 'cream')
    # cabine: aro roxo em volta da cintura do gato + para-brisa creme
    torus(m, (0, -0.04, -0.24), 0.315, 0.055, 'purple_deep',
          normal=(0, 0.22, 1), seg=36, tseg=12)
    ellipsoid(m, (0, 0.30, -0.16), (0.25, 0.035, 0.15), 'sky',
              seg=22, rings=14, rx=-0.45)
    # hélice (estática): duas pás inclinadas + cubo dourado
    # pás bem deitadas p/ não tampar o semáforo visto de frente
    ellipsoid(m, (0, 1.00, -0.50), (0.10, 0.035, 0.50), 'pink_dark',
              seg=20, rings=14, ry=1.15)
    for s in (-1, 1):   # pontinhas creme das pás
        ellipsoid(m, (s * 0.42, 1.00, -0.50 + s * 0.185),
                  (0.11, 0.038, 0.075), 'cream', seg=14, rings=10,
                  ry=1.15)
    cylinder(m, (0, 0.86, -0.50), (0, 1.04, -0.50), 0.075, 0.045,
             'gold', seg=18)
    ellipsoid(m, (0, 1.05, -0.50), (0.05, 0.05, 0.05), 'gold',
              seg=14, rings=10)
    # asa baixa rosa, pontinhas levemente para cima, estrela creme
    for s in (-1, 1):
        ellipsoid(m, (s * 0.58, 0.04, -0.62), (0.58, 0.30, 0.055),
                  'pink', seg=26, rings=16, ry=-s * 0.10)
        star_prism_xy(m, (s * 0.90, 0.04, -0.545), 0.16, 0.03, 'cream')
    # cauda: leme lilás escuro com estrela + estabilizador rosa
    ellipsoid(m, (0, -0.80, -0.30), (0.055, 0.27, 0.34), 'lilac_dark',
              seg=22, rings=16)
    star_prism_yz(m, (0, -0.80, -0.26), 0.16, 0.13, 'gold')
    ellipsoid(m, (0, -0.84, -0.52), (0.52, 0.21, 0.045), 'pink',
              seg=24, rings=14)
    # rodinhas com calota dourada + perninhas do trem de pouso
    for s in (-1, 1):
        tube(m, [(s * 0.20, 0.28, -0.72), (s * 0.40, 0.28, -0.92)],
             0.035, 'purple_deep', seg=10)
        cylinder(m, (s * 0.34, 0.28, -0.95), (s * 0.47, 0.28, -0.95),
                 0.16, 0.16, 'dark', seg=22)
        cylinder(m, (s * 0.455, 0.28, -0.95), (s * 0.49, 0.28, -0.95),
                 0.075, 0.075, 'gold', seg=16)
    tube(m, [(0, -0.78, -0.66), (0, -0.82, -0.86)], 0.028,
         'purple_deep', seg=10)
    cylinder(m, (-0.045, -0.82, -0.92), (0.045, -0.82, -0.92),
             0.09, 0.09, 'dark', seg=18)


# ---------------------------------------------------------------- o gato
def build_cat(traffic_uv='third'):
    m = Mesh()
    build_plane(m)

    # ----- capinha lilás de resgatador (atrás, visível no resgate) -----
    # Folha ondulada dos ombros até embaixo, dupla face, com estrelas.
    rows = []
    for i, (z, half_w, y) in enumerate(((0.34, 0.27, -0.20),
                                        (0.05, 0.40, -0.34),
                                        (-0.28, 0.50, -0.46),
                                        (-0.52, 0.54, -0.52))):
        row = []
        for j in range(9):
            t = j / 8
            x = -half_w + 2 * half_w * t
            wave = 0.045 * math.sin(t * math.pi * 3) * (i / 3)
            row.append((x, y - 0.10 * math.sin(t * math.pi) + wave * 0.4,
                        z + wave))
        rows.append(row)
    for i in range(len(rows) - 1):
        for j in range(8):
            a, b = rows[i][j], rows[i][j + 1]
            c, d = rows[i + 1][j + 1], rows[i + 1][j]
            uvs = [region_uv(CAPE, j / 8, i / 3),
                   region_uv(CAPE, (j + 1) / 8, i / 3),
                   region_uv(CAPE, (j + 1) / 8, (i + 1) / 3),
                   region_uv(CAPE, j / 8, (i + 1) / 3)]
            m.quad(a, b, c, d, 'lilac', uvs=uvs)          # frente
            m.quad(b, a, d, c, 'lilac_dark',
                   uvs=[uvs[1], uvs[0], uvs[3], uvs[2]])  # verso

    # ----- rabo listrado, curvado para cima atrás -----
    tail = [(0.05, -0.24, -0.20), (0.30, -0.44, -0.14),
            (0.47, -0.48, 0.10), (0.50, -0.40, 0.38),
            (0.40, -0.30, 0.62), (0.26, -0.26, 0.74)]
    for i, (a, b) in enumerate(zip(tail, tail[1:])):
        col = 'orange'
        r0 = 0.085 - i * 0.008
        cylinder(m, a, b, r0, r0 - 0.008, col, seg=14, caps=False)
        ellipsoid(m, a, (r0,) * 3, col, seg=14, rings=10)
    ellipsoid(m, tail[-1], (0.055,) * 3, 'lilac', seg=14, rings=10)

    # ----- corpo gordinho + barriga creme -----
    ellipsoid(m, (0, -0.02, 0.0), (0.30, 0.27, 0.34), 'orange',
              seg=28, rings=20)
    ellipsoid(m, (0, 0.15, -0.04), (0.205, 0.16, 0.27), 'cream',
              seg=24, rings=18)
    # listras nas costas/laterais
    for s in (-1, 1):
        for z in (0.16, 0.02, -0.12):
            ellipsoid(m, (s * 0.285, -0.10, z), (0.04, 0.11, 0.026),
                      'orange_dark', seg=14, rings=10, rz=s * 0.5)

    # ----- perninhas saindo da cabine, patinhas apoiadas na asa -----
    for s in (-1, 1):
        tube(m, [(s * 0.18, 0.04, -0.28), (s * 0.34, 0.14, -0.44),
                 (s * 0.40, 0.18, -0.52)], 0.080, 'orange', seg=14)
        ellipsoid(m, (s * 0.42, 0.22, -0.54), (0.10, 0.13, 0.075),
                  'cream', seg=18, rings=13)
        for dx in (-0.05, 0.0, 0.05):     # dedinhos / almofadinhas
            ellipsoid(m, (s * 0.42 + dx, 0.32, -0.56),
                      (0.028, 0.02, 0.030), 'pink', seg=10, rings=8)

    # ----- bracinhos segurando o semáforo (acima do nariz do avião) -
    for s in (-1, 1):
        tube(m, [(s * 0.26, 0.10, 0.16), (s * 0.44, 0.22, 0.02),
                 (s * 0.25, 0.36, -0.10)], 0.075, 'orange', seg=14)
        ellipsoid(m, (s * 0.215, 0.38, -0.14), (0.095, 0.09, 0.10),
                  'cream', seg=18, rings=13)
        for dz in (-0.055, 0.0, 0.055):   # dedinhos na lateral da caixa
            ellipsoid(m, (s * 0.19, 0.465, -0.14 + dz),
                      (0.03, 0.025, 0.03), 'pink', seg=10, rings=8)

    # ----- semáforo (buffer próprio, textura traffic_light.png) -----
    rounded_box(m, (0, 0.38, -0.20), (0.36, 0.15, 0.54), 0.05, 'purple_deep')
    torus(m, (0, 0.38, 0.10), 0.07, 0.022, 'gold', normal=(0, 1, 0),
          seg=20, tseg=10)                # argola de cima
    # UV cobre o painel de cima (v 0..1/3); o motor desloca
    # v += rsg/3 e escolhe vermelho/amarelo/verde. Base v=1/3,
    # topo v=0 (motor amostra row=v*altura).
    v1 = 1.0 / 3.0 if traffic_uv == 'third' else 1.0
    decal(m, [(-0.16, 0.462, -0.45), (0.16, 0.462, -0.45),
              (0.16, 0.462, 0.05), (-0.16, 0.462, 0.05)],
          None, outward=(0, 1, 0), mat=1,
          uv_override=[(0.0, v1), (1.0, v1), (1.0, 0.0), (0.0, 0.0)])

    # ----- coleira vermelha + plaquinha dourada com L -----
    torus(m, (0, 0.04, 0.295), 0.235, 0.045, 'red',
          normal=(0, 0.38, 1), seg=36, tseg=12)
    cylinder(m, (0, 0.265, 0.20), (0, 0.30, 0.20), 0.075, 0.075,
             'gold', seg=24)
    decal(m, [(0.068, 0.303, 0.132), (-0.068, 0.303, 0.132),
              (-0.068, 0.303, 0.268), (0.068, 0.303, 0.268)],
          TAG, outward=(0, 1, 0))

    # ----- cabeça grande com carinha pintada -----
    ellipsoid(m, (0, 0.06, 0.50), (0.34, 0.30, 0.30), 'orange',
              seg=36, rings=26, uv_region=FACE)
    # focinho creme + nariz rosa
    for s in (-1, 1):
        ellipsoid(m, (s * 0.105, 0.29, 0.40), (0.125, 0.10, 0.095),
                  'cream', seg=20, rings=14)
    ellipsoid(m, (0, 0.375, 0.465), (0.048, 0.032, 0.034), 'pink_dark',
              seg=16, rings=12)
    ellipsoid(m, (-0.016, 0.40, 0.485), (0.014, 0.01, 0.012), 'white',
              seg=10, rings=8)
    # olhões verdes brilhantes (3D, por cima da pintura)
    for s in (-1, 1):
        ellipsoid(m, (s * 0.14, 0.30, 0.575), (0.062, 0.04, 0.078),
                  'white', seg=20, rings=14)
        ellipsoid(m, (s * 0.14, 0.335, 0.575), (0.045, 0.025, 0.06),
                  'green_eye', seg=18, rings=13)
        ellipsoid(m, (s * 0.14, 0.355, 0.575), (0.020, 0.014, 0.042),
                  'black', seg=14, rings=10)
        ellipsoid(m, (s * 0.125, 0.365, 0.615), (0.013, 0.008, 0.016),
                  'white', seg=10, rings=8)
    # orelhas pontudas com interior rosa
    for s in (-1, 1):
        ellipsoid(m, (s * 0.23, 0.0, 0.80), (0.105, 0.06, 0.20),
                  'orange', seg=20, rings=14, rz=-s * 0.38)
        ellipsoid(m, (s * 0.24, 0.05, 0.79), (0.052, 0.03, 0.125),
                  'pink', seg=16, rings=12, rz=-s * 0.38)
    # tufinho no topo
    for dx, rz in ((-0.05, 0.5), (0.0, 0.0), (0.05, -0.5)):
        ellipsoid(m, (dx, 0.05, 0.80), (0.028, 0.035, 0.06),
                  'orange_soft', seg=12, rings=9, rz=rz)
    # óculos de aviador levantados na testa
    torus(m, (0, 0.08, 0.72), 0.295, 0.026, 'purple_deep',
          normal=(0, 0.55, 1), seg=36, tseg=10)
    for s in (-1, 1):
        cylinder(m, (s * 0.14, 0.26, 0.76), (s * 0.14, 0.305, 0.76),
                 0.085, 0.085, 'gold', seg=22)
        cylinder(m, (s * 0.14, 0.30, 0.76), (s * 0.14, 0.32, 0.76),
                 0.068, 0.068, 'sky', seg=22)
    cylinder(m, (-0.06, 0.29, 0.76), (0.06, 0.29, 0.76), 0.018, 0.018,
             'gold', seg=10)
    # lenço lilás de piloto voando para trás
    tube(m, [(0.14, -0.12, 0.28), (0.30, -0.36, 0.30),
             (0.44, -0.56, 0.18)], 0.065, 'lilac', seg=12, r_end=0.045)
    # bigodinhos
    for s in (-1, 1):
        for i, dz in enumerate((0.03, 0.0, -0.03)):
            tube(m, [(s * 0.13, 0.36, 0.44 + dz),
                     (s * 0.30, 0.40, 0.45 + dz * 1.6),
                     (s * 0.44, 0.40, 0.44 + dz * 2.2)],
                 0.0075, 'white', seg=6)
    return m


def build_preview_kart():
    """Kartzinho simples SÓ para a prévia do resgate (não entra no SPM)."""
    m = Mesh()
    rounded_box(m, (0, 0, 0.16), (0.78, 1.15, 0.30), 0.10, 'lilac')
    rounded_box(m, (0, -0.28, 0.42), (0.52, 0.16, 0.42), 0.06, 'lilac_dark')
    ellipsoid(m, (0, -0.12, 0.48), (0.20, 0.18, 0.22), 'pink', seg=18, rings=13)
    ellipsoid(m, (0, -0.10, 0.78), (0.17, 0.16, 0.18), 'cream', seg=18, rings=13)
    for sx in (-1, 1):
        for sy, r in ((0.42, 0.20), (-0.42, 0.24)):
            cylinder(m, (sx * 0.36, sy, r), (sx * 0.52, sy, r), r, r,
                     'dark', seg=20)
            cylinder(m, (sx * 0.50, sy, r), (sx * 0.545, sy, r),
                     r * 0.45, r * 0.45, 'gold', seg=16)
    star_prism_xz(m, (0, 0.60, 0.22), 0.11, 0.03, 'cream')
    # cabo do resgate subindo até a barriga do avião (só prévia)
    cylinder(m, (0, 0, 0.80), (0, 0, 1.45), 0.022, 0.022, 'dark', seg=10)
    return m


# ---------------------------------------------------------------- texturas
def draw_face(d, rect):
    x0, y0, x1, y1 = rect
    W, H = x1 - x0, y1 - y0
    cx = x0 + W // 2
    orange, dark = PALETTE['orange'], PALETTE['orange_dark']
    cream, pink = PALETTE['cream'], PALETTE['pink']
    d.rectangle(rect, fill=orange)
    # laterais/trás mais escuros (a emenda fica atrás da cabeça)
    for i in range(70):
        a = i / 70
        col = tuple(int(orange[k] * (1 - 0.30 * a) + dark[k] * 0.30 * a)
                    for k in range(3))
        d.line([(x0 + i, y0), (x0 + i, y1)], fill=col)
        d.line([(x1 - 1 - i, y0), (x1 - 1 - i, y1)], fill=col)
    # focinho creme
    d.ellipse([cx - 118, y0 + 300, cx + 118, y0 + 452], fill=cream)
    d.ellipse([cx - 70, y0 + 268, cx + 70, y0 + 380], fill=cream)
    # (olhos são 3D, por cima da pintura — nada pintado aqui)
    # nariz + boquinha de gato (ω)
    d.polygon([(cx - 26, y0 + 318), (cx + 26, y0 + 318), (cx, y0 + 348)],
              fill=PALETTE['pink_dark'])
    d.arc([cx - 52, y0 + 330, cx, y0 + 386], start=15, end=165,
          fill=(150, 70, 60), width=8)
    d.arc([cx, y0 + 330, cx + 52, y0 + 386], start=15, end=165,
          fill=(150, 70, 60), width=8)
    return (cx, y0)


def make_atlas(path):
    img = Image.new('RGB', (ATLAS, ATLAS), PALETTE['white'])
    d = ImageDraw.Draw(img)
    for i, name in enumerate(COLORS):
        x, y = (i % 8) * CELL, (i // 8) * CELL
        d.rectangle([x, y, x + CELL - 1, y + CELL - 1], fill=PALETTE[name])
    draw_face(d, FACE)
    # bochechas rosadas suaves (compostas por cima)
    cheek = Image.new('RGBA', (FACE[2] - FACE[0], FACE[3] - FACE[1]),
                      (0, 0, 0, 0))
    cd = ImageDraw.Draw(cheek)
    for s in (-1, 1):
        ex = 256 + s * 138
        cd.ellipse([ex - 52, 292, ex + 52, 356], fill=(255, 140, 170, 120))
    cheek = cheek.filter(ImageFilter.GaussianBlur(20))
    region = Image.alpha_composite(
        img.crop(FACE).convert('RGBA'), cheek).convert('RGB')
    img.paste(region, (FACE[0], FACE[1]))
    d = ImageDraw.Draw(img)
    # plaquinha: círculo dourado com L roxo
    d.rectangle([TAG[0], TAG[1], TAG[2] - 1, TAG[3] - 1],
                fill=PALETTE['gold'])
    d.ellipse([TAG[0] + 14, TAG[1] + 14, TAG[2] - 15, TAG[3] - 15],
              outline=(180, 120, 30), width=10)
    font = None
    for fp in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
               '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'):
        if os.path.exists(fp):
            font = ImageFont.truetype(fp, 150)
            break
    if font:
        bb = d.textbbox((0, 0), 'L', font=font)
        d.text(((TAG[0] + TAG[2] - (bb[2] - bb[0])) / 2 - bb[0],
                (TAG[1] + TAG[3] - (bb[3] - bb[1])) / 2 - bb[1]),
               'L', font=font, fill=PALETTE['purple_deep'])
    # capinha: lilás com estrelinhas creme/douradas
    d.rectangle([CAPE[0], CAPE[1], CAPE[2] - 1, CAPE[3] - 1],
                fill=PALETTE['lilac'])
    for yy in range(CAPE[1], CAPE[3]):
        t = (yy - CAPE[1]) / (CAPE[3] - CAPE[1])
        col = tuple(int(PALETTE['lilac'][k] * (1 - t)
                        + PALETTE['lilac_dark'][k] * t) for k in range(3))
        d.line([(CAPE[0], yy), (CAPE[2] - 1, yy)], fill=col)
    for (fx, fy, r, col) in ((0.22, 0.28, 26, PALETTE['cream']),
                             (0.72, 0.20, 20, PALETTE['gold']),
                             (0.48, 0.62, 30, PALETTE['cream']),
                             (0.84, 0.74, 22, PALETTE['pink']),
                             (0.16, 0.80, 20, PALETTE['gold'])):
        cx = CAPE[0] + fx * (CAPE[2] - CAPE[0])
        cy = CAPE[1] + fy * (CAPE[3] - CAPE[1])
        pts = [(cx + x, cy - y) for x, y in star_points(r)]
        d.polygon(pts, fill=col)
    for rect in (FACE, TAG, CAPE):
        reg = img.crop(rect).filter(ImageFilter.GaussianBlur(0.7))
        img.paste(reg, (rect[0], rect[1]))
    img.save(path, optimize=True)
    return img


def make_traffic_light(path):
    """3 paineis 256x512 EMPILHADOS: vermelho / amarelo / verde aceso.

    Caixa preta com moldura dourada/creme, viseiras e 3 luzes
    redondas GRANDES com brilho — legivel de longe na largada.
    O motor (Referee::selectReadySetGo) desloca a textura na
    vertical, v += rsg*0.333, e amostra row=v*altura: painel 0
    (topo da imagem) = ready/vermelho, 1 = set/amarelo,
    2 = go/verde. Em cada painel, vermelho em cima e verde embaixo.
    """
    panel_w, panel_h = 256, 512
    img = Image.new('RGB', (panel_w, panel_h * 3), (18, 16, 28))
    lamps = [((255, 45, 45), (70, 18, 22)),
             ((255, 190, 30), (75, 55, 15)),
             ((45, 230, 110), (16, 65, 38))]
    for panel in range(3):
        x0, y0 = 0, panel * panel_h
        d = ImageDraw.Draw(img, 'RGBA')
        # moldura dourada + caixa preta arredondada
        d.rounded_rectangle([x0 + 4, y0 + 4, x0 + panel_w - 5, y0 + panel_h - 5],
                            radius=46, fill=(255, 205, 80),
                            outline=(120, 75, 10), width=4)
        d.rounded_rectangle([x0 + 16, y0 + 16, x0 + panel_w - 17, y0 + panel_h - 17],
                            radius=38, fill=(22, 20, 34),
                            outline=(255, 244, 214), width=5)
        for i, (lit, dim) in enumerate(lamps):
            cx, cy, r = x0 + panel_w // 2, y0 + 92 + i * 164, 70
            on = (i == panel)
            if on:  # halo de brilho atras da luz acesa
                for gr, ga in ((92, 70), (82, 110)):
                    d.ellipse([cx - gr, cy - gr, cx + gr, cy + gr],
                              fill=lit + (ga,))
            # aro metalico + lente
            d.ellipse([cx - r - 7, cy - r - 7, cx + r + 7, cy + r + 7],
                      fill=(210, 215, 225), outline=(40, 40, 55), width=4)
            if on:
                for rr in range(r, 0, -6):  # gradiente radial
                    t = rr / r
                    col = tuple(int(255 - (255 - c) * t) for c in lit)
                    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                              fill=col)
                d.ellipse([cx - 42, cy - 52, cx - 10, cy - 24],
                          fill=(255, 255, 255, 235))  # reflexo
            else:
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=dim,
                          outline=lit, width=5)
                d.ellipse([cx - 40, cy - 50, cx - 14, cy - 28],
                          fill=(255, 255, 255, 55))
            # viseira (aba) sobre cada luz
            d.pieslice([cx - r - 10, cy - r - 20, cx + r + 10, cy - r + 34],
                       180, 360, fill=(35, 32, 52, 255),
                       outline=(255, 205, 80), width=4)
    img.save(path, optimize=True)
    return img


# ---------------------------------------------------------------- SPM
def pack_2101010(v):
    ret = 0
    for i in range(3):
        x = min(1.0, max(-1.0, v[i]))
        part = int(x * 511.0 + 0.5) if x > 0 else int(x * 512.0 - 0.5)
        ret |= (part & 1023) << (10 * i)
    return struct.pack('<I', ret)


MATERIALS = [('leonardo.png', ''), ('traffic_light.png', '')]


def write_spm(mesh, path):
    """SPM estático (tipo 2, versão 1) com um buffer por material.

    Mesmo formato do escritor do build_lunna.py (que espelha o
    exportador oficial), estendido para 2 materiais/buffers para o
    semáforo ter textura própria.
    """
    buffers = []
    all_pts = []
    for mat in range(len(MATERIALS)):
        verts, index_of, indices = [], {}, []
        for tri in mesh.tris:
            if tri[9] != mat:
                continue
            ps, ns, uvs = tri[0:3], tri[3:6], tri[6:9]
            for i in (2, 1, 0):        # exportador inverte a ordem
                key = (tuple(round(c, 5) for c in ps[i]),
                       tuple(round(c, 4) for c in ns[i]),
                       tuple(round(c, 5) for c in uvs[i]))
                if key not in index_of:
                    index_of[key] = len(verts)
                    verts.append((ps[i], ns[i], uvs[i]))
                    all_pts.append(ps[i])
                indices.append(index_of[key])
        assert 0 < len(verts) < 65536, (mat, len(verts))
        buffers.append((verts, indices))
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    buf = bytearray()
    buf += struct.pack('<H', 20563)            # "SP"
    buf += struct.pack('<B', (1 << 3) | 2)     # versão 1, tipo SPMN
    buf += struct.pack('<B', 1)                # só normais
    for f in (min(xs), min(zs), min(ys), max(xs), max(zs), max(ys)):
        buf += struct.pack('<f', f)            # bbox em coords STK
    buf += struct.pack('<H', len(MATERIALS))
    for tex, _ in MATERIALS:
        for name in (tex, ''):
            enc = name.encode()
            buf += struct.pack('<B', len(enc)) + enc
    buf += struct.pack('<H', 1)                # setores
    buf += struct.pack('<H', len(buffers))     # buffers no setor
    stats = []
    for mat, (verts, indices) in enumerate(buffers):
        buf += struct.pack('<I', len(verts))
        buf += struct.pack('<I', len(indices))
        buf += struct.pack('<H', mat)
        for p, n, uv in verts:
            buf += struct.pack('<fff', p[0], p[2], p[1])
            buf += pack_2101010((n[0], n[2], n[1]))
            buf += struct.pack('<ee', uv[0], uv[1])
        fmt = '<H' if len(verts) > 255 else '<B'
        for idx in indices:
            buf += struct.pack(fmt, idx)
        stats.append((len(verts), len(indices) // 3))
    with open(path, 'wb') as f:
        f.write(buf)
    return stats, len(buf)


def read_spm(path):
    """Relê o SPM seguindo o sp_mesh_loader.cpp (validação)."""
    data = open(path, 'rb').read()
    off = 0

    def take(fmt):
        nonlocal off
        size = struct.calcsize(fmt)
        vals = struct.unpack_from(fmt, data, off)
        off += size
        return vals

    assert data[0:2] == b'SP'
    off = 2
    byte = take('<B')[0]
    assert (byte >> 3, byte & 7) == (1, 2), byte
    assert take('<B')[0] == 1
    bbox = take('<6f')
    mats = []
    for _ in range(take('<H')[0]):
        pair = []
        for _ in range(2):
            ln = take('<B')[0]
            pair.append(data[off:off + ln].decode())
            off += ln
        mats.append(tuple(pair))
    total_v = total_t = 0
    buffers = []
    for _ in range(take('<H')[0]):
        for _ in range(take('<H')[0]):
            vc, ic, mid = take('<IIH')
            assert vc <= 65535 and mid < len(mats)
            off += vc * (12 + 4 + 4)
            off += ic * (2 if vc > 255 else 1)
            total_v += vc
            total_t += ic // 3
            buffers.append((mats[mid][0], vc, ic // 3))
    assert off == len(data), (off, len(data))
    return {'bbox_stk': bbox, 'materials': mats, 'buffers': buffers,
            'vertices': total_v, 'triangles': total_t, 'bytes': len(data)}


# ---------------------------------------------------------------- referee.xml
DEFAULT_REFEREE_XML = '''<?xml version="1.0" encoding="utf-8"?>
<!-- Leonardo, o gato resgatador do Familia Kart.
     Substitui o passaro (Thunderbird) do SuperTuxKart: segura o
     semaforo na largada e resgata quem cai da pista. Como gato nao
     voa, ele pilota um aviaozinho (fuselagem sob a cabine, helice
     na frente); o kart resgatado pende abaixo do aviao.
     Modelo estatico (sem animacao de patinhas/helice); os frames abaixo
     sao 1..1 porque nao ha esqueleto. Se o build tiver o referee.xml
     original, gerar com a opcao base-xml p/ preservar escala/posicao. -->
<referee model              = "leonardo.spm"
         scale              = "1.0"
         start-offset       = "0 1.8 2.6"
         start-rotation     = "0 180 0"
         first-start-frame  = "1"
         last-start-frame   = "1"
         first-rescue-frame = "1"
         last-rescue-frame  = "1" />
'''


def write_referee_xml(path, base_xml=None):
    if base_xml:
        tree = ET.parse(base_xml)
        root = tree.getroot()
        root.set('model', 'leonardo.spm')
        ET.indent(tree, space='  ')
        tree.write(path, encoding='utf-8', xml_declaration=True)
        return 'base preservada: %s' % base_xml
    with open(path, 'w', encoding='utf-8') as f:
        f.write(DEFAULT_REFEREE_XML)
    return 'modelo padrão (valores estimados — conferir no 1º build)'


# ---------------------------------------------------------------- prévia
def render(meshes, textures, path, size=900, azimuth=35, elevation=16):
    """Render simples com z-buffer (adaptado do build_lunna.py)."""
    import numpy as np
    SS = 2
    S = size * SS
    az, el = math.radians(azimuth), math.radians(elevation)
    cam_dir = np.array([math.sin(az) * math.cos(el),
                        math.cos(az) * math.cos(el), math.sin(el)])
    right = np.cross([0, 0, 1], cam_dir)
    right /= np.linalg.norm(right)
    up = np.cross(cam_dir, right)
    tris_p, tris_n, tris_uv, tris_mat = [], [], [], []
    for mesh, off in meshes:
        off = np.array(off, dtype=float)
        for tri in mesh.tris:
            tris_p.append([np.array(tri[i], dtype=float) + off
                           for i in range(3)])
            tris_n.append([tri[3 + i] for i in range(3)])
            tris_uv.append([tri[6 + i] for i in range(3)])
            tris_mat.append(tri[9])
    P = np.array(tris_p)
    N = np.array(tris_n, dtype=float)
    UV = np.array(tris_uv)
    sx, sy, depth = P @ right, P @ up, P @ cam_dir
    scale = S * 0.90 / max(sx.max() - sx.min(), sy.max() - sy.min())
    cx, cy = (sx.max() + sx.min()) / 2, (sy.max() + sy.min()) / 2
    X = S / 2 + (sx - cx) * scale
    Y = S / 2 - (sy - cy) * scale
    tex_arrays = [np.asarray(t).astype(float) for t in textures]
    grad = np.linspace(0, 1, S)[:, None, None]
    img = (np.array((86, 52, 138)) * (1 - grad)
           + np.array((34, 18, 66)) * grad)
    img = np.repeat(img, S, axis=1).copy()
    yy, xx = np.mgrid[0:S, 0:S]
    ell = ((xx - S / 2) / (S * 0.40)) ** 2 + ((yy - S * 0.88) / (S * 0.07)) ** 2
    img *= (1 - 0.42 * np.exp(-ell * 2.2))[..., None]
    zbuf = np.full((S, S), -1e9)
    key = np.array([0.45, 0.65, 0.75])
    key /= np.linalg.norm(key)
    fill = np.array([-0.6, 0.35, 0.3])
    fill /= np.linalg.norm(fill)
    for t in range(len(P)):
        x0, x1 = int(max(0, X[t].min())), int(min(S - 1, X[t].max()) + 1)
        y0, y1 = int(max(0, Y[t].min())), int(min(S - 1, Y[t].max()) + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5,
                             np.arange(y0, y1) + 0.5)
        (ax, ay), (bx, by), (cx2, cy2) = zip(X[t], Y[t])
        den = (by - cy2) * (ax - cx2) + (cx2 - bx) * (ay - cy2)
        if abs(den) < 1e-9:
            continue
        w0 = ((by - cy2) * (gx - cx2) + (cx2 - bx) * (gy - cy2)) / den
        w1 = ((cy2 - ay) * (gx - cx2) + (ax - cx2) * (gy - cy2)) / den
        w2 = 1 - w0 - w1
        inside = (w0 >= -0.001) & (w1 >= -0.001) & (w2 >= -0.001)
        if not inside.any():
            continue
        d = w0 * depth[t, 0] + w1 * depth[t, 1] + w2 * depth[t, 2]
        sub_z = zbuf[y0:y1, x0:x1]
        hit = inside & (d > sub_z)
        if not hit.any():
            continue
        n = (w0[..., None] * N[t, 0] + w1[..., None] * N[t, 1]
             + w2[..., None] * N[t, 2])
        n /= (np.linalg.norm(n, axis=2, keepdims=True) + 1e-12)
        uv = (w0[..., None] * UV[t, 0] + w1[..., None] * UV[t, 1]
              + w2[..., None] * UV[t, 2])
        atlas = tex_arrays[tris_mat[t]]
        AH, AW = atlas.shape[:2]
        u = np.clip(uv[..., 0], 0, 0.9999)
        v = np.clip(uv[..., 1], 0, 0.9999)
        # Motor STK amostra row=v*altura (v=0 em cima, igual ao glTF);
        # usar (1-v) aqui mascarava a inversao de textura no jogo.
        tex = atlas[np.clip((v * AH).astype(int), 0, AH - 1),
                    np.clip((u * AW).astype(int), 0, AW - 1)]
        diff = np.clip(n @ key, 0, 1) * 0.78 + np.clip(n @ fill, 0, 1) * 0.28
        half = key + cam_dir
        half /= np.linalg.norm(half)
        spec = np.clip(n @ half, 0, 1) ** 42 * 0.30
        col = tex * (0.42 + diff)[..., None] + 255 * spec[..., None]
        region = img[y0:y1, x0:x1]
        region[hit] = col[hit]
        sub_z[hit] = d[hit]
    out = Image.fromarray(np.clip(img, 0, 255).astype('uint8'))
    out = out.resize((size, size), Image.LANCZOS)
    out.save(path)
    return out



# ------------------------------------------------- Leonardo 3D (MakerWorld)
# Modelo gerado pela Mayra no MakerWorld Aimia (Gato.glb, chegou
# 2026-12-13): gato branco adulto de olhos azuis pilotando aviao
# lilas/rosa com helice — ja inclui o aviao, nao precisa do
# procedural. Preparado localmente (simplify + glb_to_spm --textura
# 1024 PNG; NUNCA JPG, que sai com V invertido no motor) e guardado
# em assets-src/leonardo3d.spm.b64 + .png.b64 (texto, sem binario no
# git), igual aos piloto3d-*. Se os assets existirem, o referee usa
# o 3D; senao, cai para o procedural acima. O semaforo continua
# sendo o buffer traffic_light.png do motor, montado na frente da
# helice, abaixo do rosto do gato.
LEO3D_SCALE = 1.9          # altura total ~1,9 m (procedural: ~2,1)
LEO3D_OFFSET = (0.0, 0.0, -0.95)   # origem no centro, como o procedural


def build_cat_3d(out, traffic_uv='third'):
    """Referee 3D a partir de assets-src/leonardo3d.* ou None."""
    import base64
    import io
    import tempfile
    here = os.path.dirname(os.path.abspath(__file__))
    assets = os.path.join(here, '..', 'assets-src')
    spm_b64 = os.path.join(assets, 'leonardo3d.spm.b64')
    png_b64 = os.path.join(assets, 'leonardo3d.png.b64')
    if not (os.path.isfile(spm_b64) and os.path.isfile(png_b64)):
        return None
    sys.path.insert(0, here)
    import spm_common as spmc
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'leonardo3d.spm')
        with open(path, 'wb') as f:
            f.write(base64.decodebytes(open(spm_b64, 'rb').read()))
        src = spmc.read_spm(path, full=True)['mesh']
    png = base64.decodebytes(open(png_b64, 'rb').read())
    assert png[:4] == b'\x89PNG', 'textura do Leonardo tem que ser PNG'
    mesh = spmc.Mesh()
    ox, oy, oz = LEO3D_OFFSET
    for t in src.tris:
        ps = [(p[0] * LEO3D_SCALE + ox, p[1] * LEO3D_SCALE + oy,
               p[2] * LEO3D_SCALE + oz) for p in t[0:3]]
        # flip de winding: mesmo espelho glTF->autoria dos pilotos
        # (ver build_pilotos3d.transform); sem ele o motor descarta
        # as faces da frente e mostra o interior do modelo.
        mesh.tris.append((ps[0], ps[2], ps[1], t[3], t[5], t[4],
                          t[6], t[8], t[7], 'leonardo.png'))
    # semaforo: caixa escura + painel traffic_light.png na frente
    # da helice (frente do modelo ~y=1,46). Pequeno e BAIXO (topo
    # em z=-0,08, abaixo do nariz/cabine): a versao anterior
    # (0,38x0,58 centrada em z=0,05) virava um retangulo escuro
    # cobrindo o gato na camera do jogo (validacao 2026-12-13).
    hw, hh, y0, y1, cz = 0.17, 0.255, 1.50, 1.62, -0.36
    # ponto preto da caixa, igual nos 3 paineis (o offset vertical
    # do motor nao pode clarear as laterais da caixa)
    dark_uv = ((0.09, 1.0 / 6.0),) * 4
    c = [(-hw, y0, cz - hh), (hw, y0, cz - hh), (hw, y0, cz + hh),
         (-hw, y0, cz + hh), (-hw, y1, cz - hh), (hw, y1, cz - hh),
         (hw, y1, cz + hh), (-hw, y1, cz + hh)]
    # WINDING (validacao 2026-12-13): a frente do modelo e +y (nariz/
    # helice) e e essa face que os karts veem na largada (referee
    # gira 180). O quad antigo do painel (inf-esq, inf-dir, sup-dir,
    # sup-esq) tem normal -y em coords de autoria: o motor descartava
    # o painel (backface culling) e a caixa (tambem com winding para
    # dentro) mostrava so a face interna do fundo com dark_uv =
    # caixa preta solida sem luzes. O flip_winding acima e so dos
    # tris do GLB; caixa/painel sao autorados aqui e precisam nascer
    # com normal para FORA, igual ao decal() do procedural
    # (outward=(0,1,0)). Caixa: cada quad invertido em relacao a
    # versao anterior. Painel: inf-esq, sup-esq, sup-dir, inf-dir
    # (normal +y), UVs acompanhando cada canto.
    for quad in ((7, 6, 5, 4), (2, 3, 0, 1), (3, 7, 4, 0),
                 (6, 2, 1, 5), (3, 2, 6, 7), (4, 5, 1, 0)):
        mesh.quad(*[c[i] for i in quad], 'traffic_light.png',
                  uvs=dark_uv)
    v1 = 1.0 / 3.0 if traffic_uv == 'third' else 1.0
    mesh.quad((-hw + 0.005, y1 + 0.002, cz - hh + 0.005),
              (-hw + 0.005, y1 + 0.002, cz + hh - 0.005),
              (hw - 0.005, y1 + 0.002, cz + hh - 0.005),
              (hw - 0.005, y1 + 0.002, cz - hh + 0.005),
              'traffic_light.png',
              # painel de cima da textura empilhada: base v=1/3,
              # topo v=0 (motor amostra row=v*altura e desloca
              # v += rsg/3 p/ amarelo/verde; senao fatia o painel)
              uvs=((0.0, v1), (0.0, 0.0), (1.0, 0.0), (1.0, v1)))
    stats = spmc.write_spm(mesh, os.path.join(out, 'leonardo.spm'))
    with open(os.path.join(out, 'leonardo.png'), 'wb') as f:
        f.write(png)
    atlas = Image.open(io.BytesIO(png)).convert('RGB')
    # malha de previa no formato do render() (material = indice)
    cat = Mesh()
    cat.tris = [t[:9] + (0 if t[9] == 'leonardo.png' else 1,)
                for t in mesh.tris]
    print('Leonardo 3D MakerWorld: %d tris, bbox autoria %s'
          % (stats['triangles'],
             tuple(tuple(round(v, 2) for v in b)
                   for b in stats['bbox_author'])))
    return cat, atlas, stats['bytes']

# ---------------------------------------------------------------- main
def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description='Gera o gato Leonardo (referee).')
    ap.add_argument('out', nargs='?',
                    default=os.path.join(here, '..', '..',
                                         'extra-assets', 'models'),
                    help='pasta de saída (vira data/models/ no pacote)')
    ap.add_argument('--preview-dir', default=None,
                    help='onde salvar previa-leonardo-*.png')
    ap.add_argument('--base-xml', default=None,
                    help='referee.xml original para preservar atributos')
    ap.add_argument('--traffic-uv', choices=('third', 'full'),
                    default='third')
    ap.add_argument('--no-preview', action='store_true')
    args = ap.parse_args(argv)

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    traffic = make_traffic_light(os.path.join(out, 'traffic_light.png'))
    got3d = build_cat_3d(out, traffic_uv=args.traffic_uv)
    if got3d is not None:
        cat, atlas, nbytes = got3d
    else:
        cat = build_cat(traffic_uv=args.traffic_uv)
        atlas = make_atlas(os.path.join(out, 'leonardo.png'))
        stats, nbytes = write_spm(cat, os.path.join(out, 'leonardo.spm'))
    how = write_referee_xml(os.path.join(out, 'referee.xml'), args.base_xml)
    with open(os.path.join(out, 'licenses.txt'), 'w', encoding='utf-8') as f:
        f.write('Leonardo, o gato resgatador do Familia Kart.\n'
                'Modelo 3D gerado pela Mayra no MakerWorld Aimia; '
                'semaforo e montagem por script '
                '(tools/build_leonardo.py).\n'
                'Livre para usar e modificar. O jogo e baseado no '
                'SuperTuxKart (GPLv3), sem afiliacao.\n')

    # ---- validação: reler SPM + XML bem-formado + tamanhos ----
    info = read_spm(os.path.join(out, 'leonardo.spm'))
    print('leonardo.spm OK:', info['buffers'], 'bytes=', nbytes)
    bb = info['bbox_stk']
    print('bbox STK (xmin,ymin,zmin,xmax,ymax,zmax)=',
          tuple(round(v, 3) for v in bb),
          'largura=%.2f altura=%.2f profundidade=%.2f'
          % (bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]))
    root = ET.parse(os.path.join(out, 'referee.xml')).getroot()
    assert root.tag == 'referee' and root.get('model') == 'leonardo.spm'
    print('referee.xml bem-formado;', how)
    for fn, want in (('leonardo.png', (1024, 1024)),
                     ('traffic_light.png', (256, 1536))):
        got = Image.open(os.path.join(out, fn)).size
        assert got == want, (fn, got, want)
        print(fn, got, os.path.getsize(os.path.join(out, fn)), 'bytes')
    assert any(b[0] == 'traffic_light.png' and b[2] > 0
               for b in info['buffers']), 'buffer do semáforo sumiu!'

    if not args.no_preview:
        pdir = os.path.abspath(args.preview_dir or
                               os.path.join(here, '..', '..'))
        os.makedirs(pdir, exist_ok=True)
        textures = [atlas, traffic]
        render([(cat, (0, 0, 0))], textures,
               os.path.join(pdir, 'previa-leonardo-frente.png'),
               azimuth=18, elevation=10)
        render([(cat, (0, 0, 0))], textures,
               os.path.join(pdir, 'previa-leonardo-lado.png'),
               azimuth=90, elevation=8)
        render([(cat, (0, 0, 0))], textures,
               os.path.join(pdir, 'previa-leonardo-tras.png'),
               azimuth=198, elevation=12)
        # resgate: kartzinho pendurado embaixo do avião (só prévia)
        kart = build_preview_kart()
        render([(cat, (0, 0, 0.80)),
                (kart, (0, 0, -1.62))], textures,
               os.path.join(pdir, 'previa-leonardo-resgate.png'),
               azimuth=140, elevation=12)
        print('prévias em', pdir)
    for fn in sorted(os.listdir(out)):
        print(' ', fn, os.path.getsize(os.path.join(out, fn)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
