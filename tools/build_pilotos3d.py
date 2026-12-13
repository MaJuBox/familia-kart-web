#!/usr/bin/env python3
"""Pilotos 3D da Família Kart sobre o kart padrão do jogo.

Ordem da Mayra (2026-12-12, noite): "já troca os que tem e deixa os
carrinhos do jogo mesmo sem ser os nossos por enquanto". Ou seja:

- Pilotos 3D gerados por ela no MakerWorld Aimia (Tripo H3.5,
  textura 4K) entram AGORA no lugar dos pilotos-imagem de planos
  cruzados (que ficaram ruins no jogo). Prontos: Lunna, Mayra,
  Júnior e Thaylanna. Thaynna e Leonardo ainda não chegaram: a
  Thaynna continua com o piloto-imagem corrigido (planos cruzados,
  flip_v do build #14) sobre o mesmo kart padrão, e o Leonardo
  procedural continua resgatando (build_leonardo.py).
- Os carros da família saem por enquanto (entram amanhã, quando ela
  gerar os modelos): cada piloto vai sentado na carroceria padrão
  do jogo, extraída do kart do Tux dos assets oficiais LQ. O modelo
  do Tux é SPM animado (SPMA) com ossos: a carroceria+volante são
  os vértices dos ossos "Car"/"Steer"; o piloto original (Body,
  Head, Arm*, Leg*, Hand*, Feet*) é descartado triângulo a
  triângulo. Rodas, faróis, texturas e posições do kart.xml vêm do
  próprio Tux. Resultado: SPM estático comum (spm_common), sem
  patch C++ e sem animação de piloto (o piloto 3D já vem sentado
  dirigindo; perde-se o balanço de curva/vitória do Tux).

Fonte dos pilotos (local, NÃO vai para o git): GLBs de ~140 MB em
~/workspace/familia-kart-web/modelos/<pid>-makerworld.glb. O modo
--preparar simplifica (gltf-transform, preserva UV), converte para
SPM+textura 1024 dilatada em PNG quantizado (glb_to_spm.py --tipo piloto
--tris 0; ver dilate_texture) e grava em
assets-src/piloto3d-<pid>.spm.b64 + .png.b64 + .json (texto, sem
binário no git; ~1 MiB gzip por piloto). Rodar localmente quando
chegar modelo novo (Thaynna/Leonardo/carros amanhã é só plugar:
--preparar de novo e o --gerar passa a usar o 3D dela sozinho).

O workflow roda só o --gerar, com o zip de assets oficiais que ele
já baixou (work/stk-assets.zip, sha256 conferido no fetch).

Uso:
  # local, quando chegar GLB novo:
  python3 tools/build_pilotos3d.py --preparar ~/workspace/familia-kart-web/modelos
  # no workflow / teste local:
  python3 tools/build_pilotos3d.py --gerar work/extra-assets/karts \
      --assets-zip work/stk-assets.zip
  python3 tools/build_pilotos3d.py --self-test --assets-zip work/stk-assets.zip
"""
import argparse
import base64
import gzip
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spm_common as spm  # noqa: E402
import build_sprite_karts as sprite  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_SRC = os.path.join(REPO, 'assets-src')
PILOTOS = sprite.PILOTOS

# Encaixe do piloto 3D na carroceria do Tux (coords de autoria:
# x direita, y frente, z cima). O piloto convertido tem origem no
# quadril, altura total 1,00 m, base 0,15 m abaixo da origem e
# mãos esticadas para a frente. No Tux, o piloto original ocupava
# z(frente) -0,14..0,30 e altura 0,11..0,75; o volante fica em
# frente 0,15..0,55 / altura 0,20..0,48. Escala 0,90 + quadril em
# (0, -0,05, 0,28) põe a cabeça a ~0,85 m e as mãos perto do
# volante sem enterrar as pernas no painel. Ajuste fino por piloto
# aqui, conferindo na prévia renderizada.
PILOT_SCALE = 0.90
PILOT_SEAT = (0.0, -0.05, 0.28)
PILOT_FIT = {}   # pid -> (escala, (x, y, z)) se algum destoar
# Thaynna (piloto-imagem temporário): planos cruzados têm origem no
# chão do kart antigo (zb=0,24, altura 1,18); escala/offset para
# sentar na carroceria do Tux sem ficar gigante.
SPRITE_SCALE = 0.62
SPRITE_OFFSET = (0.0, -0.05, 0.0)

# Ossos da carroceria no SPM animado do Tux; todo o resto é o
# piloto original e sai. "Steer" é a coluna+volante.
KEEP_JOINTS = {'Car', 'Steer'}
BASE_KART = 'tux'   # kart padrão do jogo usado como carroceria



# ------------------------------------------------- textura do piloto
# Correção 2026-12-12 (prints da Mayra): textura 512 pontilhada/
# manchada na prévia. Causas: (1) o motor limita textura a
# max_texture_size=512 com HD desligado (patches/perf_defaults.py
# sobe o teto para 1024); (2) o atlas do Tripo é fragmentado em
# ilhas minúsculas e o fundo entre ilhas é ruído (cabelo), então o
# mipmap mistura cor errada nas bordas. Correção: textura 1024 em
# PNG 1024 quantizado (256 cores) com as ilhas DILATADAS: pixels fora
# ATENCAO V: a camuflagem (build #31 JPG e depois PNG) nao era o
# formato: o motor amostra v=0 em CIMA e o glb_to_spm invertia o
# v (1-v). Corrigido na origem 2026-12-13 (ver glb_to_spm.py);
# render de prova: previa-junior-v-prova.png. PNG mantido por
# tamanho/qualidade ja validados.
# da cobertura UV recebem a cor da ilha mais próxima, e o mipmap
# passa a misturar cor parecida em vez de ruído.
TEXTURE_PX = 1024
TEXTURE_PNG_COLORS = 256


def dilate_texture(img, mesh):
    """Preenche fora das ilhas UV com a cor da borda mais próxima."""
    import numpy as np
    from PIL import Image, ImageDraw
    size = img.size[0]
    mask_img = Image.new('L', (size, size), 0)
    draw = ImageDraw.Draw(mask_img)
    for tri in mesh.tris:
        draw.polygon([(tri[6 + i][0] * size, tri[6 + i][1] * size)  # v=0 em cima
                      for i in range(3)], fill=255)
    filled = np.asarray(mask_img) > 0
    arr = np.asarray(img.convert('RGB')).astype(np.float32)
    for _ in range(size):
        if filled.all():
            break
        total = np.zeros_like(arr)
        count = np.zeros(filled.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sh_f = np.roll(filled, (dy, dx), (0, 1))
            sh_a = np.roll(arr, (dy, dx), (0, 1))
            if dy == 1:
                sh_f[0, :] = False
            elif dy == -1:
                sh_f[-1, :] = False
            elif dx == 1:
                sh_f[:, 0] = False
            else:
                sh_f[:, -1] = False
            total += sh_a * sh_f[..., None]
            count += sh_f
        new = (~filled) & (count > 0)
        if not new.any():
            break
        arr[new] = total[new] / count[new][:, None]
        filled |= new
    return Image.fromarray(np.clip(arr, 0, 255).astype('uint8'))


def tint_kart_texture(data, target_rgb):
    """Recolore os pixels vermelhos da carroceria do Tux para a cor
    do piloto, preservando luminosidade (sombras/brilhos ficam).
    Determinístico e sem depender de colorization do motor."""
    import numpy as np
    from PIL import Image
    img = Image.open(io.BytesIO(data)).convert('RGB')
    arr = np.asarray(img).astype(np.float32)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    red = (r > 90) & (r > g * 1.6) & (r > b * 1.6)
    lum = (0.35 * r + 0.5 * g + 0.15 * b) / 255.0
    target = np.array(target_rgb, np.float32)
    # escala para o vermelho original (~210) virar a cor alvo
    scale = np.clip(lum / 0.55, 0, 1.6)
    tinted = np.clip(target[None, None, :] * scale[..., None], 0, 255)
    arr[red] = tinted[red]
    out = io.BytesIO()
    Image.fromarray(arr.astype('uint8')).save(out, 'PNG', optimize=True)
    return out.getvalue()

# ------------------------------------------------------------- preparar
def preparar(modelos_dir):
    """GLB MakerWorld -> SPM+textura decimados em assets-src/*.b64."""
    import glb_to_spm
    total_gz = 0
    for pid, nome, _rgb, _cor in PILOTOS:
        glb = os.path.join(modelos_dir, f'{pid}-makerworld.glb')
        if not os.path.isfile(glb):
            print(f'{pid}: sem {os.path.basename(glb)} ainda, pulando '
                  '(fica o piloto-imagem por enquanto)')
            continue
        with tempfile.TemporaryDirectory() as tmp:
            simpl = os.path.join(tmp, f'{pid}-simpl.glb')
            # Pipeline validado nas prévias aprovadas: simplify
            # preservando UV (a decimação por grade do glb_to_spm
            # destruía o rosto nesses modelos de ~5M tris).
            subprocess.run(
                ['npx', '-y', '@gltf-transform/cli@4.5.1', 'simplify',
                 glb, simpl, '--ratio', '0.005', '--error', '0.02'],
                check=True)
            meta = glb_to_spm.convert(
                simpl, tmp, f'piloto3d-{pid}', tipo='piloto',
                target_tris=0, texture_px=TEXTURE_PX)
            spm_path = os.path.join(tmp, f'piloto3d-{pid}.spm')
            png_path = os.path.join(tmp, f'piloto3d-{pid}.png')
            spm_data = open(spm_path, 'rb').read()
            from PIL import Image
            mesh = spm.read_spm(spm_path, full=True)['mesh']
            tex = dilate_texture(Image.open(png_path), mesh)
            buf = io.BytesIO()
            tex.quantize(TEXTURE_PNG_COLORS, method=Image.MEDIANCUT).save(buf, 'PNG', optimize=True)
            png_data = buf.getvalue()
        os.makedirs(ASSETS_SRC, exist_ok=True)
        stale = os.path.join(ASSETS_SRC, f'piloto3d-{pid}.jpg.b64')
        if os.path.isfile(stale):
            os.remove(stale)   # formato antigo (JPG, V invertido no motor)
        for suffix, data in (('spm', spm_data), ('png', png_data)):
            with open(os.path.join(
                    ASSETS_SRC, f'piloto3d-{pid}.{suffix}.b64'), 'w') as f:
                f.write(base64.encodebytes(data).decode())
        info = {
            'piloto': pid,
            'origem': os.path.basename(glb),
            'triangulos': meta['triangulos_depois'],
            'bbox_autoria': meta['bbox_autoria'],
            'spm_bytes': len(spm_data),
            'png_bytes': len(png_data),
            'gzip_bytes': len(gzip.compress(spm_data)) +
                          len(gzip.compress(png_data)),
        }
        with open(os.path.join(ASSETS_SRC, f'piloto3d-{pid}.json'),
                  'w', encoding='utf-8') as f:
            json.dump(info, f, ensure_ascii=False, indent=1)
        total_gz += info['gzip_bytes']
        print(f"{pid} ({nome}): {info['triangulos']} tris, "
              f"SPM {len(spm_data)//1024} KiB + textura PNG "
              f"{len(png_data)//1024} KiB, gzip "
              f"{info['gzip_bytes']/1048576:.2f} MiB, b64 no git "
              f"{(len(spm_data)+len(png_data))*4//3//1024} KiB")
    print(f'total pilotos 3D preparados: {total_gz/1048576:.2f} MiB gzip')


def load_piloto3d(pid):
    """(Mesh do piloto com origem no quadril, bytes da textura) ou
    None se o modelo 3D desse piloto ainda não chegou."""
    spm_b64 = os.path.join(ASSETS_SRC, f'piloto3d-{pid}.spm.b64')
    png_b64 = os.path.join(ASSETS_SRC, f'piloto3d-{pid}.png.b64')
    if not (os.path.isfile(spm_b64) and os.path.isfile(png_b64)):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, f'piloto3d-{pid}.spm')
        with open(path, 'wb') as f:
            f.write(base64.decodebytes(open(spm_b64, 'rb').read()))
        mesh = spm.read_spm(path, full=True)['mesh']
    png = base64.decodebytes(open(png_b64, 'rb').read())
    return mesh, png


# ------------------------------------------- carroceria padrão (Tux)
class _Reader:
    def __init__(self, data):
        self.d = data
        self.off = 0

    def take(self, fmt):
        vals = struct.unpack_from(fmt, self.d, self.off)
        self.off += struct.calcsize(fmt)
        return vals

    def bytes(self, n):
        vals = self.d[self.off:self.off + n]
        self.off += n
        return vals


def read_animated_spm(data, keep_joints=KEEP_JOINTS):
    """Lê SPM animado (SPMA) e devolve Mesh estática (coords de
    autoria) só com os triângulos dos ossos pedidos.

    Formato conferido no loader do motor (sp_mesh_loader.cpp +
    ge_animation.hpp): vértice = posição f32x3 (coords STK: x,
    cima, frente), normal empacotada, [cor], uv halfx2 por textura,
    [tangente], e no animado 4x joint i16 + 4x peso half. Depois
    dos buffers vem a armature: nomes dos ossos, matrizes, pais e
    poses por frame. As posições gravadas já são a pose reta
    (bind_frame = frame "straight" do kart.xml), que é o que
    queremos para a carroceria parada."""
    r = _Reader(data)
    if r.bytes(2) != b'SP':
        raise ValueError('não é SPM (assinatura ausente)')
    byte = r.take('<B')[0]
    version, typ = byte >> 3, byte & 7
    if (version, typ) != (1, 1):
        raise ValueError(f'esperado SPM animado (1,1), veio '
                         f'({version},{typ})')
    flags = r.take('<B')[0]
    read_normal, read_vcolor, read_tangent = (flags & 1, flags >> 1 & 1,
                                              flags >> 2 & 1)
    r.take('<6f')   # bbox
    mats = []
    for _ in range(r.take('<H')[0]):
        pair = []
        for _ in range(2):
            ln = r.take('<B')[0]
            pair.append(r.bytes(ln).decode('utf-8'))
        mats.append(tuple(pair))
    buffers = []
    for _ in range(r.take('<H')[0]):          # setores
        for _ in range(r.take('<H')[0]):      # buffers
            vc, ic, mid = r.take('<IIH')
            tex1, tex2 = mats[mid]
            verts = []
            for _ in range(vc):
                x, y, z = r.take('<fff')      # STK: x, cima, frente
                if read_normal:
                    nx, ny, nz = spm._unpack_2101010(r.take('<I')[0])
                else:
                    nx, ny, nz = (0.0, 1.0, 0.0)
                if read_vcolor:
                    ci = r.take('<B')[0]
                    if ci != 128:
                        r.take('<BBB')
                uv = (0.5, 0.5)
                if tex1:
                    uv = r.take('<ee')
                    if tex2:
                        r.take('<ee')
                    if read_tangent:
                        r.take('<I')
                joints = r.take('<hhhh')
                weights = r.take('<eeee')
                # autoria: x direita, y frente, z cima
                verts.append(((x, z, y), (nx, nz, ny), uv,
                              joints, weights))
            idx = [r.take('<H' if vc > 255 else '<B')[0]
                   for _ in range(ic)]
            buffers.append((tex1, verts, idx))
    # armature(s): nomes dos ossos na ordem dos joint_idx
    joint_names = []
    armature_size = r.take('<B')[0]
    r.take('<H')                              # bind_frame
    for _ in range(armature_size):
        r.take('<H')                          # joint_used
        total = r.take('<H')[0]
        for _ in range(total):
            ln = r.take('<B')[0]
            joint_names.append(r.bytes(ln).decode('utf-8'))
        for _ in range(total):
            r.take('<10f')                    # matriz do osso
        for _ in range(total):
            r.take('<h')                      # pai
        for _ in range(r.take('<H')[0]):      # frames
            r.take('<H')                      # índice do frame
            for _ in range(total):
                r.take('<10f')                # pose
    if r.off != len(data):
        raise ValueError(f'sobraram {len(data) - r.off} bytes no SPM '
                         'animado (formato mudou?)')
    keep_idx = {i for i, n in enumerate(joint_names)
                if n in keep_joints}
    if not keep_idx:
        raise ValueError(f'ossos {sorted(keep_joints)} não encontrados '
                         f'na armature: {joint_names}')

    def vert_kept(v):
        joints, weights = v[3], v[4]
        k = max(range(4), key=lambda i: weights[i])
        return joints[k] in keep_idx and weights[k] > 0

    mesh = spm.Mesh()
    kept = dropped = 0
    for tex, verts, idx in buffers:
        for k in range(0, len(idx), 3):
            tri = [verts[idx[k]], verts[idx[k + 1]], verts[idx[k + 2]]]
            if all(vert_kept(v) for v in tri):
                # mesma desinversão do read_spm estático
                tri = [tri[2], tri[1], tri[0]]
                mesh.tri(tri[0][0], tri[1][0], tri[2][0], tex,
                         (tri[0][1], tri[1][1], tri[2][1]),
                         (tri[0][2], tri[1][2], tri[2][2]))
                kept += 1
            else:
                dropped += 1
    return mesh, joint_names, kept, dropped


def base_kart_from_zip(assets_zip):
    """Carroceria padrão + arquivos do kart do Tux, do zip oficial.

    Devolve (mesh_carroceria, {nome_arquivo: bytes}) com texturas,
    rodas, farol, sombra e licenças para copiar em cada pasta."""
    with zipfile.ZipFile(assets_zip) as z:
        prefix = f'karts/{BASE_KART}/'
        names = [n for n in z.namelist()
                 if n.startswith(prefix) and not n.endswith('/')]
        if not names:
            raise ValueError(f'{assets_zip}: sem {prefix} '
                             '(zip de assets errado?)')
        files = {os.path.basename(n): z.read(n) for n in names}
    mesh, joints, kept, dropped = read_animated_spm(
        files[f'{BASE_KART}.spm'])
    print(f'carroceria padrão ({BASE_KART}): {kept} tris mantidos '
          f'(ossos {sorted(KEEP_JOINTS)}), {dropped} tris do piloto '
          f'original descartados; ossos: {joints}')
    return mesh, files


def transform(mesh, scale, offset, flip_winding=False):
    """Cópia da malha escalada e transladada.

    flip_winding inverte a ordem dos vértices de cada triângulo.
    Necessário no piloto 3D: a conversão glTF->autoria do
    glb_to_spm troca y<->z (espelho, determinante -1), então o
    winding do piloto fica oposto ao da carroceria extraída do
    SPM do jogo (medido: 23.458/24.056 tris do Júnior com a
    normal geométrica oposta à normal do vértice; carroceria
    3.176/3.176 alinhadas). Sem inverter, o motor descarta as
    faces da frente (backface culling) e mostra o interior do
    modelo: o rosto aparece visto de trás e a textura parece
    girar junto com a câmera (Mayra, 2026-12-13). A direção do
    piloto já estava certa (frente +y, igual ao kart); não é
    rotação de 180°. Mesmo flip aplicado ao Leonardo 3D em
    build_leonardo.py.
    """
    out = spm.Mesh()
    ox, oy, oz = offset
    ordem = (0, 2, 1) if flip_winding else (0, 1, 2)
    for t in mesh.tris:
        ps = [(p[0] * scale + ox, p[1] * scale + oy,
               p[2] * scale + oz) for p in t[0:3]]
        out.tris.append(tuple(ps[i] for i in ordem) +
                        tuple(t[3 + i] for i in ordem) +
                        tuple(t[6 + i] for i in ordem) + (t[9],))
    return out


# ---------------------------------------------------------------- gerar
KART_XML = '''<?xml version="1.0" encoding="utf-8"?>
<!-- {nome} - Familia Kart: piloto 3D (MakerWorld, gerado pela Mayra)
     sentado na carroceria padrao do jogo (kart do Tux sem o piloto
     original; tools/build_pilotos3d.py). Carros da familia entram
     depois; por enquanto o carrinho e o do jogo mesmo. -->
<kart name              = "{nome}"
      version           = "3"
      model-file        = "{pid}.spm"
      icon-file         = "{pid}_icon.png"
      minimap-icon-file = "{pid}_map_icon.png"
      shadow-file       = "{pid}_shadow.png"
      type              = "{tipo_kart}"
      groups            = "standard familia"
      rgb               = "{rgb}" >
  <sounds engine="small">
    <skid name="default"/>
  </sounds>
  <wheels>
    <front-left position = "-0.319630 0.110000 0.410000" model = "wheel-front-left.spm" />
    <front-right position = "0.319625 0.110000 0.410000" model = "wheel-front-right.spm" />
    <rear-left position = "-0.355000 0.140000 -0.340000" model = "wheel-rear-left.spm" />
    <rear-right position = "0.355000 0.140000 -0.340000" model = "wheel-rear-right.spm" />
  </wheels>
  <nitro-emitter>
    <nitro-emitter-a position = "0.200000 0.360000 -0.580000" />
    <nitro-emitter-b position = "-0.200000 0.360000 -0.580000" />
  </nitro-emitter>
  <headlights>
    <object position="-0.258784 0.125951 0.704622" rotation="0 0 0" scale="1 1 1" model="headlight.spm"/>
    <object position="0.259808 0.125951 0.704622" rotation="0 0 0" scale="1 1 1" model="headlight.spm"/>
  </headlights>
  <exhaust file="kart_exhaust.xml"/>
</kart>
'''

# Texturas da carroceria padrão (com gloss, como no kart do Tux) +
# textura do piloto. A do piloto-imagem temporário usa alphatest.
MATERIALS_3D = '''<?xml version="1.0" encoding="utf-8"?>
<materials>
  <material name="engine.png" gloss-map="engine_gloss.png" colorizable="Y" colorization-factor="0.00"/>
  <material name="tuxkart.png" gloss-map="tuxkart_gloss.png" colorizable="Y" colorization-factor="0.00"/>
  <material name="wheel.png" gloss-map="wheel_gloss.png"/>
  <material name="piloto3d-{pid}.png"/>
</materials>
'''
MATERIALS_SPRITE = '''<?xml version="1.0" encoding="utf-8"?>
<materials>
  <material name="engine.png" gloss-map="engine_gloss.png" colorizable="Y" colorization-factor="0.00"/>
  <material name="tuxkart.png" gloss-map="tuxkart_gloss.png" colorizable="Y" colorization-factor="0.00"/>
  <material name="wheel.png" gloss-map="wheel_gloss.png"/>
  <material name="piloto-{pid}.png" shader="alphatest"/>
</materials>
'''
# Arquivos da carroceria copiados para cada pasta (do zip oficial).
BASE_FILES = ['engine.png', 'engine_gloss.png', 'tuxkart.png',
              'tuxkart_gloss.png', 'wheel.png', 'wheel_gloss.png',
              'wheel-front-left.spm', 'wheel-front-right.spm',
              'wheel-rear-left.spm', 'wheel-rear-right.spm',
              'headlight.spm', 'licenses.txt']


def gerar_kart(destino, pid, base_mesh, base_files):
    nome = dict((p[0], p[1]) for p in PILOTOS)[pid]
    rgb = dict((p[0], p[2]) for p in PILOTOS)[pid]
    cor = dict((p[0], p[3]) for p in PILOTOS)[pid]
    pasta = os.path.join(destino, pid)
    os.makedirs(pasta, exist_ok=True)
    mesh = spm.Mesh()
    mesh.extend(base_mesh)
    piloto3d = load_piloto3d(pid)
    if piloto3d is not None:
        pilot_mesh, png = piloto3d
        scale, seat = PILOT_FIT.get(pid, (PILOT_SCALE, PILOT_SEAT))
        pilot_mesh.tris = [t[:9] + (f'piloto3d-{pid}.png',)
                           for t in pilot_mesh.tris]
        mesh.extend(transform(pilot_mesh, scale, seat,
                              flip_winding=True))
        with open(os.path.join(pasta, f'piloto3d-{pid}.png'), 'wb') as f:
            f.write(png)
        materials = MATERIALS_3D.format(pid=pid)
        tipo = '3D MakerWorld'
    else:
        # Modelo 3D ainda não chegou (Thaynna): piloto-imagem
        # corrigido sobre a mesma carroceria padrão.
        _atlas, meta = sprite.load_atlas(f'piloto-{pid}')
        mesh.extend(transform(sprite.pilot_mesh(pid, meta),
                              SPRITE_SCALE, SPRITE_OFFSET))
        with open(os.path.join(ASSETS_SRC, f'piloto-{pid}.png.b64'),
                  'rb') as f:
            data = base64.decodebytes(f.read())
        with open(os.path.join(pasta, f'piloto-{pid}.png'), 'wb') as f:
            f.write(data)
        materials = MATERIALS_SPRITE.format(pid=pid)
        tipo = 'imagem (temporário, aguardando modelo 3D)'
    stats = spm.write_spm(mesh, os.path.join(pasta, pid + '.spm'))
    for name in BASE_FILES:
        data = base_files[name]
        if name in ('tuxkart.png', 'engine.png'):
            data = tint_kart_texture(data, cor)
        with open(os.path.join(pasta, name), 'wb') as f:
            f.write(data)
    with open(os.path.join(pasta, f'{pid}_shadow.png'), 'wb') as f:
        f.write(base_files[f'{BASE_KART}_shadow.png'])
    with open(os.path.join(pasta, 'kart.xml'), 'w', encoding='utf-8') as f:
        tipo_kart = 'familia'
        f.write(KART_XML.format(nome=nome, pid=pid, rgb=rgb,
                                tipo_kart=tipo_kart))
    with open(os.path.join(pasta, 'materials.xml'), 'w') as f:
        f.write(materials)
    sprite.icon_png(pid, 128, cor).save(
        os.path.join(pasta, pid + '_icon.png'))
    sprite.icon_png(pid, 64, cor).save(
        os.path.join(pasta, pid + '_map_icon.png'))
    size = sum(os.path.getsize(os.path.join(pasta, f))
               for f in os.listdir(pasta))
    gz = sum(len(gzip.compress(open(os.path.join(pasta, f), 'rb').read()))
             for f in os.listdir(pasta))
    print(f'{pid} ({nome}, piloto {tipo}): {stats["triangles"]} tris, '
          f'{size/1048576:.2f} MiB na pasta, {gz/1048576:.2f} MiB gzip')
    return pid, stats, gz


def gerar(destino, assets_zip):
    base_mesh, base_files = base_kart_from_zip(assets_zip)
    os.makedirs(destino, exist_ok=True)
    total_gz = 0
    for pid, _n, _r, _c in PILOTOS:
        _pid, _stats, gz = gerar_kart(destino, pid, base_mesh, base_files)
        total_gz += gz
    print(f'5 pilotos no kart padrão do jogo: '
          f'{total_gz/1048576:.2f} MiB gzip no total '
          f'(antes: 25 combos imagem ~8 MiB gzip)')


def self_test(assets_zip=None):
    # Assets preparados decodificam e o SPM do piloto relê.
    prontos = []
    for pid, _n, _r, _c in PILOTOS:
        loaded = load_piloto3d(pid)
        if loaded is not None:
            mesh, png = loaded
            assert mesh.tris, pid
            assert png[:4] == b'\x89PNG', pid   # PNG (JPG inverte V no motor)
            prontos.append(pid)
    print('pilotos 3D preparados em assets-src:', prontos)
    assert len(prontos) >= 4, prontos
    if assets_zip:
        with tempfile.TemporaryDirectory() as tmp:
            gerar(tmp, assets_zip)
            for pid, _n, _r, _c in PILOTOS:
                pasta = os.path.join(tmp, pid)
                info = spm.read_spm(os.path.join(pasta, pid + '.spm'))
                assert info['triangles'] > 3000, (pid, info)
                for f in ('kart.xml', 'materials.xml',
                          'wheel-front-right.spm', 'headlight.spm',
                          pid + '_icon.png', pid + '_shadow.png',
                          'engine.png', 'tuxkart.png', 'wheel.png'):
                    assert os.path.isfile(os.path.join(pasta, f)), (pid, f)
                tex = {m[0] for m in info['materials']}
                assert 'tux_body.png' not in tex, (pid, tex)
                esperado = (f'piloto3d-{pid}.png' if pid in prontos
                            else f'piloto-{pid}.png')
                assert esperado in tex, (pid, tex)
            print('self-test ok: 5 pastas, carroceria padrão sem o '
                  'piloto original, pilotos 3D + temporário')
    else:
        print('self-test parcial (sem --assets-zip): só assets-src')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--preparar', metavar='PASTA_MODELOS',
                    help='pasta com <pid>-makerworld.glb (local)')
    ap.add_argument('--gerar', metavar='DESTINO_KARTS')
    ap.add_argument('--assets-zip',
                    help='stk-assets-lq.zip oficial (carroceria padrão)')
    ap.add_argument('--self-test', action='store_true')
    args = ap.parse_args()
    if args.self_test:
        self_test(args.assets_zip)
    elif args.preparar:
        preparar(args.preparar)
    elif args.gerar:
        if not args.assets_zip:
            sys.exit('--gerar precisa de --assets-zip (carroceria '
                     'padrão vem dos assets oficiais)')
        gerar(args.gerar, args.assets_zip)
    else:
        ap.print_help()
        sys.exit(2)


if __name__ == '__main__':
    main()
