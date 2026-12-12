#!/usr/bin/env python3
"""Pilotos/carros-imagem da Família Kart (planos cruzados texturizados).

Decisão (docs/PILOTOS-IMAGEM.md): a Mayra rejeitou IA gerando 3D e
aprovou os pilotos EXATAMENTE como as imagens dela. Sem patch C++ no
motor, a rota fiel e leve é o sprite de planos cruzados dentro do
SPM do kart:

- Piloto sentado: 4 planos verticais cruzados (0/45/90/135 graus),
  cada lado com a vista certa da folha multivista (frente, 3/4,
  perfil, costas), material alphatest. De trás (câmera da corrida)
  aparece a vista de costas nítida; nas curvas, perfil/3/4; de
  frente, o rosto dela. Sem distorção: largura do plano = altura x
  aspecto real da vista recortada.
- Kart: 2 planos cruzados (frente/costas + laterais) com as vistas
  da folha do carro + caixa de carroceria/seat simples na cor do
  kart para tapar vãos + 4 rodas 3D de verdade (giram/esterçam).
- Leonardo: mesmo esquema (avião), gerado como modelo de resgate.

Fonte de arte: folhas multivista (6 vistas em linha, fundo branco)
em referencias/folhas/. Como binário não entra no git (push por
texto), o modo --preparar recorta as vistas, monta atlas PNG
quantizados e grava assets-src/<nome>.png.b64 (texto). O workflow
roda o modo --gerar, que decodifica os atlas e gera as pastas de
kart em work/extra-assets/karts/: 20 combos piloto x carro +
5 pilotos no próprio carro = 25 pastas
(grupos standard familia piloto-<id>).

Uso:
  # local, quando chegar folha nova (precisa das folhas):
  python3 tools/build_sprite_karts.py --preparar \
      --folhas ~/workspace/familia-kart-web/referencias/folhas \
      --em-pe lunna=~/workspace/user/media_library/image/image-b69ccedd.png
  # no workflow / teste local:
  python3 tools/build_sprite_karts.py --gerar work/extra-assets/karts
  python3 tools/build_sprite_karts.py --self-test
"""
import argparse
import base64
import io
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spm_common as spm  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_SRC = os.path.join(REPO, 'assets-src')

PILOTOS = [
    # id, nome, cor rgb (kart.xml/ícone), cor da carroceria (caixa)
    ('lunna', 'Lunna', '0.69 0.45 0.95', (150, 100, 220)),
    ('mayra', 'Mayra', '0.95 0.45 0.65', (235, 120, 160)),
    ('junior', 'Júnior', '0.55 0.15 0.25', (120, 30, 45)),
    ('thaylanna', 'Thaylanna', '0.45 0.20 0.75', (90, 40, 140)),
    ('thaynna', 'Thaynna', '0.98 0.70 0.80', (245, 180, 195)),
]
# células do atlas do piloto: frente, costas, 3/4 esq, 3/4 dir,
# perfil esq (vista da folha 3), perfil dir (folha 5)
PILOT_CELLS = ['frente', 'costas', 'f34e', 'f34d', 'perfile', 'perfild']
KART_CELLS = ['frente', 'costas', 'ladoe', 'ladod']
CELL_PILOT = (288, 480)   # largura x altura da célula
CELL_KART = (384, 384)


# ------------------------------------------------------------ recorte
def _components(binary):
    """Rótulos de componentes conexos (4-vizinhos), union-find em
    duas passadas. Sem scipy: o workflow só tem Pillow+NumPy.
    Devolve (labels int32, n)."""
    H, W = binary.shape
    labels = np.zeros((H, W), np.int32)
    parent = [0]

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    ys, xs = np.where(binary)
    for y, x in zip(ys.tolist(), xs.tolist()):
        neigh = []
        if x > 0 and labels[y, x - 1]:
            neigh.append(int(labels[y, x - 1]))
        if y > 0 and labels[y - 1, x]:
            neigh.append(int(labels[y - 1, x]))
        if not neigh:
            parent.append(len(parent))
            labels[y, x] = len(parent) - 1
        else:
            m = min(find(n) for n in neigh)
            labels[y, x] = m
            for n in neigh:
                parent[find(n)] = m
    roots = np.array([find(i) for i in range(len(parent))], np.int32)
    return roots[labels], len(parent) - 1


def alpha_from_white(im, strict=False):
    """RGBA com fundo branco removido por flood-fill a partir das
    bordas (branco interno de roupa/tênis/pelo fica opaco)."""
    rgb = im.convert('RGB')
    a = np.asarray(rgb).astype(np.int16)
    mx, mn = a.max(2), a.min(2)
    lim = 238 if strict else 205
    bg_like = (mn > lim) & ((mx - mn) < 28)
    lab, _n = _components(bg_like)
    border = set(np.unique(np.concatenate(
        [lab[0], lab[-1], lab[:, 0], lab[:, -1]])).tolist())
    border.discard(0)
    alpha = np.where(np.isin(lab, list(border)), 0, 255).astype(np.uint8)
    # borda suave de 1px (evita halo branco no alphatest)
    from PIL import ImageFilter
    alpha_im = Image.fromarray(alpha, 'L').filter(
        ImageFilter.GaussianBlur(0.7))
    out = rgb.convert('RGBA')
    out.putalpha(alpha_im)
    return out


def isolate(rgba, cx):
    """Mantém só o componente opaco mais próximo do centro cx
    (vistas vizinhas da folha se tocam pelos braços)."""
    a = np.asarray(rgba).copy()
    alpha = a[:, :, 3] > 40
    lab, _n = _components(alpha)
    # componente grande cujo centroide x está mais perto do centro
    best, best_d = 0, None
    for k in np.unique(lab):
        if k == 0:
            continue
        ys, xs = np.where(lab == k)
        if len(xs) < 3000:
            continue
        d = abs(xs.mean() - cx) + 0.3 * abs(ys.mean() - rgba.height * 0.42)
        if best_d is None or d < best_d:
            best, best_d = k, d
    keep = lab == best
    a[:, :, 3] = np.where(keep, a[:, :, 3], 0)
    out = Image.fromarray(a, 'RGBA')
    bbox = out.getbbox()
    return out.crop(bbox) if bbox else out


def sheet_views(path, strict=False):
    """6 vistas da folha (frente, 3/4, perfil, 3/4, perfil/3/4,
    costas) recortadas com alpha."""
    im = Image.open(path)
    rgba = alpha_from_white(im, strict=strict)
    W, H = im.size
    cw = W / 6
    views = []
    for i in range(6):
        x0 = max(0, int((i - 0.35) * cw))
        x1 = min(W, int((i + 1.35) * cw))
        window = rgba.crop((x0, 0, x1, H))
        views.append(isolate(window, (i + 0.5) * cw - x0))
    return views


def fit_cell(view, cell):
    """Vista redimensionada para caber na célula (sem distorcer),
    ancorada embaixo e centrada; devolve (imagem, aspecto real)."""
    cw, ch = cell
    scale = min(cw / view.width, ch / view.height)
    nw, nh = max(1, round(view.width * scale)), max(1, round(view.height * scale))
    resized = view.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new('RGBA', cell, (0, 0, 0, 0))
    canvas.alpha_composite(resized, ((cw - nw) // 2, ch - nh))
    return canvas, view.width / view.height


def make_atlas(views, cells, cell):
    """Atlas em grade 3 colunas; meta com aspecto de cada vista."""
    cols = 3
    rows = math.ceil(len(cells) / cols)
    atlas = Image.new('RGBA', (cols * cell[0], rows * cell[1]), (0, 0, 0, 0))
    meta = {'cell': cell, 'cols': cols, 'aspect': {}}
    for i, (name, view) in enumerate(zip(cells, views)):
        img, aspect = fit_cell(view, cell)
        atlas.alpha_composite(img, ((i % cols) * cell[0],
                                    (i // cols) * cell[1]))
        meta['aspect'][name] = round(aspect, 4)
    return atlas, meta


def save_b64(atlas, meta, name):
    os.makedirs(ASSETS_SRC, exist_ok=True)
    # quantiza para PNG leve (cartoon/foto suave: 256 cores + alpha)
    q = atlas.quantize(colors=224, method=Image.FASTOCTREE)
    buf = io.BytesIO()
    q.save(buf, 'PNG', optimize=True)
    data = buf.getvalue()
    with open(os.path.join(ASSETS_SRC, name + '.png.b64'), 'w') as f:
        f.write(base64.encodebytes(data).decode())
    with open(os.path.join(ASSETS_SRC, name + '.json'), 'w') as f:
        json.dump(meta, f, indent=1)
    print(f'{name}: atlas {atlas.size} png={len(data)//1024} KiB '
          f'b64={len(data)*4//3//1024} KiB')
    return len(data)


_ATLAS_CACHE = {}


def load_atlas(name):
    if name in _ATLAS_CACHE:
        return _ATLAS_CACHE[name]
    with open(os.path.join(ASSETS_SRC, name + '.png.b64'), 'rb') as f:
        data = base64.decodebytes(f.read())
    atlas = Image.open(io.BytesIO(data)).convert('RGBA')
    with open(os.path.join(ASSETS_SRC, name + '.json')) as f:
        meta = json.load(f)
    _ATLAS_CACHE[name] = (atlas, meta)
    return atlas, meta


def preparar(folhas, em_pe):
    total = 0
    for pid, nome, _rgb, _cor in PILOTOS:
        v = sheet_views(os.path.join(folhas, f'{pid}-piloto-folha.png'))
        # folha: [frente, f34, perfil, f34 outro, perfil/3/4, costas]
        views = [v[0], v[5], v[1], v[3], v[2], v[4]]
        atlas, meta = make_atlas(views, PILOT_CELLS, CELL_PILOT)
        total += save_b64(atlas, meta, f'piloto-{pid}')
        kv = sheet_views(os.path.join(folhas, f'{pid}-kart-folha.png'))
        # folha do carro: [frente, f34, lado, costas/seat, lado, costas]
        kviews = [kv[0], kv[5], kv[2], kv[4]]
        katlas, kmeta = make_atlas(kviews, KART_CELLS, CELL_KART)
        total += save_b64(katlas, kmeta, f'kart-{pid}')
    # Leonardo no avião (pelo branco: limiar estrito)
    lv = sheet_views(os.path.join(folhas, 'leonardo-aviao-folha.png'),
                     strict=True)
    latlas, lmeta = make_atlas([lv[0], lv[5], lv[2], lv[4]],
                               KART_CELLS, CELL_KART)
    total += save_b64(latlas, lmeta, 'leonardo-aviao')
    # pilotos em pé (seleção): frente da folha em pé, quando houver
    for pid, path in em_pe.items():
        v = sheet_views(path)
        atlas, meta = make_atlas([v[0], v[5]], ['frente', 'costas'],
                                 CELL_PILOT)
        total += save_b64(atlas, meta, f'em-pe-{pid}')
    print(f'total atlas: {total//1024} KiB png '
          f'({total*4//3//1024} KiB em b64 no git)')


# ------------------------------------------------------------ geometria
def cell_uv(meta, name, mirror=False, flip_v=False):
    cells = PILOT_CELLS if len(meta['aspect']) > 4 else KART_CELLS
    i = cells.index(name)
    cols = meta['cols']
    rows = math.ceil(len(cells) / cols)
    u0, u1 = (i % cols) / cols, (i % cols + 1) / cols
    # v=0 embaixo (OpenGL): linha 0 do atlas é o topo da imagem
    v1 = 1 - (i // cols) / rows
    v0 = 1 - (i // cols + 1) / rows
    if mirror:
        u0, u1 = u1, u0
    if flip_v:
        # Build #14 (publicado): os pilotos-imagem apareceram DE
        # CABEÇA PARA BAIXO no jogo (seleção e corrida, todos os
        # pilotos), com kart/HUD corretos. Atlas, geometria e a
        # convenção acima são os mesmos do kart (que renderiza
        # certo) e do build_lunna.py procedural (placa legível) —
        # ou seja, na prática a textura do piloto chega invertida
        # no motor. Correção empírica e cirúrgica: espelhar o V na
        # textura inteira (v' = 1-v) SÓ nos planos do piloto
        # (pilot_mesh), sem tocar no kart. Espelhar só dentro da
        # célula trocaria a célula amostrada (provado no render
        # local a partir do SPM). Se um dia o motor mudar, é aqui.
        v0, v1 = 1 - v0, 1 - v1
    return (u0, v0, u1, v1)


def plane(mesh, center, angle_deg, width, zbot, ztop, tex, uv_pos, uv_neg):
    """Plano vertical cruzado: lado +normal com uv_pos, lado
    -normal com uv_neg (quad próprio, epsilon para não brigar)."""
    a = math.radians(angle_deg)
    n = (math.sin(a), math.cos(a), 0.0)          # normal (autoria)
    t = (math.cos(a), -math.sin(a), 0.0)         # tangente
    cx, cy = center
    for sign, uv in ((1, uv_pos), (-1, uv_neg)):
        off = 0.004 * sign
        corners = []
        for sx, z in ((-1, zbot), (1, zbot), (1, ztop), (-1, ztop)):
            corners.append((cx + t[0] * sx * width / 2 + n[0] * off,
                            cy + t[1] * sx * width / 2 + n[1] * off, z))
        normal = (n[0] * sign, n[1] * sign, 0.0)
        uvs = [(uv[0], uv[1]), (uv[2], uv[1]), (uv[2], uv[3]), (uv[0], uv[3])]
        if sign < 0:
            corners = [corners[1], corners[0], corners[3], corners[2]]
            uvs = [uvs[1], uvs[0], uvs[3], uvs[2]]
        mesh.quad(*corners, tex, normals=(normal,) * 4, uvs=tuple(uvs))


def pilot_mesh(pid, meta):
    """Piloto sentado: 4 planos cruzados, origem no chão do kart."""
    m = spm.Mesh()
    tex = f'piloto-{pid}.png'
    h, zb = 1.18, 0.24
    asp = meta['aspect']
    # (ângulo, célula lado+, célula lado-, fator largura)
    specs = [(0, 'frente', 'costas', 1.0),
             (45, 'f34d', 'costas', 0.80),
             (90, 'perfile', 'perfild', 0.92),
             (135, 'f34e', 'costas', 0.80)]
    for ang, cp, cn, f in specs:
        w = h * asp[cp] * f
        plane(m, (0, 0.05), ang, w, zb, zb + h, tex,
              cell_uv(meta, cp, flip_v=True),
              cell_uv(meta, cn, flip_v=True))
    return m


def kart_mesh(pid, meta, cor):
    """Kart: 2 planos cruzados + caixa de carroceria/banco.

    Planos normalizados por comprimento/largura-alvo (sem distorcer:
    altura = alvo/aspecto da vista): lateral ~1,15 m de comprimento,
    frontal ~0,95 m de largura, para todos os karts. Caixa/banco usam
    a textura sólida solido-<kid>.png (metade esquerda = cor da
    carroceria; ver solido_png) — o atlas kart-<kid>.png tem
    alphatest e o canto amostrado era transparente (invisível)."""
    m = spm.Mesh()
    tex = f'kart-{pid}.png'
    asp = meta['aspect']
    largura_frontal = 0.95
    comprimento_lateral = 1.15
    plane(m, (0, 0), 0, largura_frontal, 0.0,
          largura_frontal / asp['frente'], tex,
          cell_uv(meta, 'frente'), cell_uv(meta, 'costas'))
    plane(m, (0, 0), 90, comprimento_lateral, 0.0,
          comprimento_lateral / asp['ladoe'], tex,
          cell_uv(meta, 'ladoe'), cell_uv(meta, 'ladod', mirror=True))
    # caixa sólida: uv na metade da cor da carroceria
    uv = (0.25, 0.5)
    solido = f'solido-{pid}.png'
    spm.box(m, (0, 0, 0.26), (0.60, 0.78, 0.36), solido, uv=uv)
    spm.box(m, (0, -0.30, 0.55), (0.52, 0.14, 0.55), solido, uv=uv)  # banco
    return m


def solido_png(cor):
    """Textura sólida 16x16: metade esquerda na cor da carroceria
    (caixa/banco, uv 0.25), metade direita preto (30,30,30) para as
    rodas (uv 0.75). Sem alpha: material sem alphatest, sempre
    visível (o atlas com alphatest deixava caixa/rodas invisíveis)."""
    img = Image.new('RGB', (16, 16), cor)
    img.paste(Image.new('RGB', (8, 16), (30, 30, 30)), (8, 0))
    return img


def wheel_mesh(radius, width, tex):
    m = spm.Mesh()
    # pneu: cilindro ao longo de x; uv na metade preta do sólido
    spm.cylinder(m, (-width / 2, 0, 0), (width / 2, 0, 0),
                 radius, radius, tex, uv=(0.75, 0.5), seg=20)
    return m


WHEELS = [('wheel-front-right', (0.40, 0.34, 0.19), 0.19, 0.16),
          ('wheel-front-left', (-0.40, 0.34, 0.19), 0.19, 0.16),
          ('wheel-rear-right', (0.42, -0.34, 0.21), 0.21, 0.18),
          ('wheel-rear-left', (-0.42, -0.34, 0.21), 0.21, 0.18)]


def icon_png(pid, size, bg):
    """Ícone: piloto em pé se houver atlas, senão frente sentado."""
    try:
        atlas, meta = load_atlas(f'em-pe-{pid}')
        cell = meta['cell']
        view = atlas.crop((0, 0, cell[0], cell[1]))
    except FileNotFoundError:
        atlas, meta = load_atlas(f'piloto-{pid}')
        cell = meta['cell']
        view = atlas.crop((0, 0, cell[0], cell[1]))
    img = Image.new('RGBA', (size, size), bg + (255,))
    view.thumbnail((size, size), Image.LANCZOS)
    img.alpha_composite(view, ((size - view.width) // 2,
                               size - view.height))
    return img


def shadow_png():
    img = Image.new('RGBA', (128, 128), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([8, 30, 120, 98], fill=(0, 0, 0, 110))
    from PIL import ImageFilter
    return img.filter(ImageFilter.GaussianBlur(6))


KART_XML = '''<?xml version="1.0" encoding="utf-8"?>
<!-- {nome} - Familia Kart: piloto/carros-imagem (planos cruzados
     com as vistas da folha da Mayra; tools/build_sprite_karts.py). -->
<kart name              = "{nome}"
      version           = "3"
      model-file        = "{kid}.spm"
      icon-file         = "{kid}_icon.png"
      minimap-icon-file = "{kid}_map_icon.png"
      shadow-file       = "{kid}_shadow.png"
      type              = "medium"
      groups            = "{groups}"
      rgb               = "{rgb}" >
  <sounds engine="small">
    <skid name="default"/>
  </sounds>
  <wheels>
{wheels}
  </wheels>
  <nitro-emitter>
    <nitro-emitter-a position="0.17 0.19 -0.55"/>
    <nitro-emitter-b position="-0.17 0.19 -0.55"/>
  </nitro-emitter>
  <exhaust file="kart_exhaust.xml"/>
</kart>
'''

MATERIALS_XML = '''<?xml version="1.0" encoding="utf-8"?>
<materials>
  <material name="piloto-{pid}.png" shader="alphatest"/>
  <material name="kart-{kid}.png" shader="alphatest"/>
  <material name="solido-{kid}.png"/>
</materials>
'''


def gerar_kart(destino, pid, kid):
    """Combo piloto pid no carro kid (kid==pid: próprio carro)."""
    nome_p = dict((p[0], p[1]) for p in PILOTOS)[pid]
    nome_k = dict((p[0], p[1]) for p in PILOTOS)[kid]
    rgb = dict((p[0], p[2]) for p in PILOTOS)[pid]
    cor = dict((p[0], p[3]) for p in PILOTOS)[kid]
    _pa, pmeta = load_atlas(f'piloto-{pid}')
    _ka, kmeta = load_atlas(f'kart-{kid}')
    mesh = kart_mesh(kid, kmeta, cor)
    mesh.extend(pilot_mesh(pid, pmeta))
    combo = pid if pid == kid else f'{pid}_{kid}'
    pasta = os.path.join(destino, combo)
    os.makedirs(pasta, exist_ok=True)
    stats = spm.write_spm(mesh, os.path.join(pasta, combo + '.spm'))
    # atlas copiados para a pasta (textura resolve ao lado do SPM);
    # bytes originais quantizados, sem re-salvar maior
    for src_name in (f'piloto-{pid}', f'kart-{kid}'):
        with open(os.path.join(ASSETS_SRC, src_name + '.png.b64'),
                  'rb') as f:
            data = base64.decodebytes(f.read())
        with open(os.path.join(pasta, src_name + '.png'), 'wb') as f:
            f.write(data)
    # textura sólida da caixa/banco/rodas (sem alphatest)
    solido_png(cor).save(os.path.join(pasta, f'solido-{kid}.png'))
    for wname, pos, radius, width in WHEELS:
        spm.write_spm(wheel_mesh(radius, width, f'solido-{kid}.png'),
                      os.path.join(pasta, wname + '.spm'))
    wheels_xml = '\n'.join(
        f'    <{wname[6:]} position="{spm.wheel_xml_pos(pos)}" '
        f'model="{wname}.spm"/>' for wname, pos, _r, _w in WHEELS)
    nome = nome_p if pid == kid else f'{nome_p} no kart de {nome_k}'
    groups = 'standard familia' + ('' if pid == kid else f' piloto-{pid}')
    with open(os.path.join(pasta, 'kart.xml'), 'w', encoding='utf-8') as f:
        f.write(KART_XML.format(nome=nome, kid=combo, groups=groups,
                                rgb=rgb, wheels=wheels_xml))
    with open(os.path.join(pasta, 'materials.xml'), 'w') as f:
        f.write(MATERIALS_XML.format(pid=pid, kid=kid))
    icon_png(pid, 128, cor).save(os.path.join(pasta, combo + '_icon.png'))
    icon_png(pid, 64, cor).save(os.path.join(pasta, combo + '_map_icon.png'))
    shadow_png().save(os.path.join(pasta, combo + '_shadow.png'))
    return combo, stats


def gerar(destino):
    os.makedirs(destino, exist_ok=True)
    total = 0
    for pid, _n, _r, _c in PILOTOS:
        for kid, _n2, _r2, _c2 in PILOTOS:
            combo, stats = gerar_kart(destino, pid, kid)
            size = sum(os.path.getsize(os.path.join(destino, combo, f))
                       for f in os.listdir(os.path.join(destino, combo)))
            total += size
            print(f'{combo}: {stats["triangles"]} tris, '
                  f'{size//1024} KiB na pasta')
    print(f'20 combos + 5 proprios (25 pastas): {total/1048576:.1f} MiB crus')
    # Leonardo: folha atual tem layout diferente (vistas laterais
    # repetidas) e o referee precisa do buffer traffic_light; por
    # enquanto fica o procedural build_leonardo.py. gerar_leonardo()
    # abaixo é o esqueleto sprite para quando vier folha/vídeo certo.


def gerar_leonardo(destino_models):
    """Avião do Leonardo em planos cruzados; mesmo nome de arquivo
    que o build_leonardo.py procedural gera (conferir no workflow)."""
    try:
        atlas, meta = load_atlas('leonardo-aviao')
    except FileNotFoundError:
        print('leonardo-aviao: atlas ausente, pulando')
        return
    os.makedirs(destino_models, exist_ok=True)
    m = spm.Mesh()
    h = 0.85
    asp = meta['aspect']
    plane(m, (0, 0), 0, h * asp['frente'], 0, h, 'leonardo-aviao.png',
          cell_uv(meta, 'frente'), cell_uv(meta, 'costas'))
    plane(m, (0, 0), 90, h * asp['ladoe'], 0, h, 'leonardo-aviao.png',
          cell_uv(meta, 'ladoe'), cell_uv(meta, 'ladod', mirror=True))
    spm.write_spm(m, os.path.join(destino_models, 'leonardo-aviao.spm'))
    with open(os.path.join(ASSETS_SRC, 'leonardo-aviao.png.b64'),
              'rb') as f:
        data = base64.decodebytes(f.read())
    with open(os.path.join(destino_models, 'leonardo-aviao.png'),
              'wb') as f:
        f.write(data)
    with open(os.path.join(destino_models, 'materials.xml'), 'w') as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n<materials>\n'
                '  <material name="leonardo-aviao.png" '
                'shader="alphatest"/>\n</materials>\n')
    print('leonardo-aviao sprite gerado em', destino_models)


def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        combo, stats = gerar_kart(tmp, 'thaylanna', 'thaylanna')
        info = spm.read_spm(os.path.join(tmp, combo, combo + '.spm'))
        assert info['triangles'] == stats['triangles'], info
        assert set(m[0] for m in info['materials']) == {
            'piloto-thaylanna.png', 'kart-thaylanna.png',
            'solido-thaylanna.png'}, info['materials']
        for f in ('kart.xml', 'materials.xml', 'wheel-front-right.spm',
                  'thaylanna_icon.png', 'solido-thaylanna.png'):
            assert os.path.isfile(os.path.join(tmp, combo, f)), f
        with open(os.path.join(tmp, combo, 'materials.xml')) as fh:
            mat_xml = fh.read()
        assert '<material name="solido-thaylanna.png"/>' in mat_xml
        # regressão build #14: piloto de cabeça para baixo no jogo.
        # O V do piloto é invertido dentro da célula (vértice de
        # baixo com v MAIOR que o de cima); o do kart NÃO muda.
        full = spm.read_spm(os.path.join(tmp, combo, combo + '.spm'),
                            full=True)['mesh']
        for tex_prefix, invertido in (('piloto-', True),
                                      ('kart-', False)):
            vs_baixo, vs_cima = [], []
            for t in full.tris:
                if not t[9].startswith(tex_prefix):
                    continue
                zs = [p[2] for p in t[0:3]]
                for z, uv in zip(zs, t[6:9]):
                    (vs_baixo if z == min(zs) else vs_cima).append(uv[1])
            if invertido:
                assert sum(vs_baixo) / len(vs_baixo) > \
                    sum(vs_cima) / len(vs_cima), tex_prefix
            else:
                assert sum(vs_baixo) / len(vs_baixo) < \
                    sum(vs_cima) / len(vs_cima), tex_prefix
        # roda usa a textura sólida, não o atlas com alphatest
        winfo = spm.read_spm(os.path.join(tmp, combo,
                                          'wheel-front-right.spm'))
        assert set(m[0] for m in winfo['materials']) == {
            'solido-thaylanna.png'}, winfo['materials']
        print('self-test ok:', combo, info['triangles'], 'tris,',
              info['materials'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--preparar', action='store_true')
    ap.add_argument('--folhas')
    ap.add_argument('--em-pe', action='append', default=[],
                    help='pid=caminho da folha em pé')
    ap.add_argument('--gerar', metavar='DESTINO_KARTS')
    ap.add_argument('--self-test', action='store_true')
    args = ap.parse_args()
    if args.self_test:
        self_test()
    elif args.preparar:
        if not args.folhas:
            sys.exit('--preparar precisa de --folhas PASTA')
        em_pe = dict(s.split('=', 1) for s in args.em_pe)
        preparar(args.folhas, em_pe)
    elif args.gerar:
        gerar(args.gerar)
    else:
        ap.print_help()
        sys.exit(2)


if __name__ == '__main__':
    main()
