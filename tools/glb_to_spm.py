#!/usr/bin/env python3
"""Converte GLB (image-to-3D, ex.: Meshy) para SPM do SuperTuxKart.

Uso:
    python3 tools/glb_to_spm.py MODELO.glb PASTA-SAIDA --nome lunna \
        --tipo piloto [--tris 8000] [--textura 1024]
    python3 tools/glb_to_spm.py MODELO.glb PASTA-SAIDA --nome lunna-kart \
        --tipo kart [--tris 8000] [--textura 1024]
    python3 tools/glb_to_spm.py --self-test [PASTA]   # teste local

Requer só Pillow + NumPy (não há trimesh/pygltflib no ambiente; o
parser GLB abaixo é próprio, via struct/json). Nenhum modelo é
baixado: o GLB vem da Mayra (Meshy, login dela) e só entra no jogo
depois da prévia aprovada por ela.

O que faz:
- Lê o GLB: nós com transform (TRS/matrix), malhas triangulares,
  POSITION/NORMAL/TEXCOORD_0, material PBR (baseColorTexture +
  baseColorFactor) e imagens embutidas (PNG/JPEG). Textura externa
  (uri de arquivo) e acessor esparso: erro alto, não conversão
  silenciosa pela metade.
- Decima por agrupamento de vértices em grade (vertex clustering)
  até o alvo de triângulos (--tris, padrão 8000; 0 = não decimar).
  É simples e previsível, mas pode amolecer detalhe fino — conferir
  na prévia; subir --tris se o rosto/placa sofrer.
- Extrai a textura e reduz para no máximo --textura px no lado maior
  (512 ou 1024; padrão 1024). Sem textura: gera cor chapada do
  baseColorFactor.
- Normaliza escala/origem pelo --tipo (padrão do assento em
  spm_common.py):
  * piloto: origem no quadril/assento, olhando +y (frente). Escala
    para --altura total (padrão 1.00 m, da sola ao topo da cabeça);
    o assento fica --assento-acima-da-base (padrão 0.15 m já
    escalado) acima da base da bbox e a --assento-y-frac (padrão
    0.30) do comprimento a partir da traseira. São heurísticas para
    piloto sentado gerado por image-to-3D: ajustar com
    --deslocamento X,Y,Z olhando a prévia.
  * kart: chão em z=0, centro x/y na origem, escala para
    --comprimento (padrão 1.55 m). O banco do modelo precisa cair
    perto de SEAT_ANCHOR=(0,-0.20,0.45); se não cair, corrigir na
    origem/--deslocamento — é o que garante qualquer piloto em
    qualquer kart.
  * generico: só centra x/y e põe a base em z=0, escala opcional
    com --altura.
- Rodas (--tipo kart): primitivas cujo nome de nó/malha/material
  casa com wheel/roda/tire/pneu (ex.: wheel_front_left, roda-tras-
  direita) saem do corpo e viram wheel-front-left.spm etc., com
  origem no centro da roda; a posição no kart vai para o
  <nome>.json ao lado. Sem nome identificável, a roda fica no corpo
  (aviso alto) e o kart usa as rodas placeholder — image-to-3D
  costuma gerar a malha fundida, então o esperado é NÃO separar.
  --rodas-embutidas força manter tudo no corpo.
- Direção da frente: assume que o modelo olha para +Z no glTF
  (frente para a câmera do preview do Meshy). Se a prévia mostrar
  de costas, usar --frente -z (ou +x/-x conforme o caso).

Saída: <nome>.spm + texturas .png + wheel-*.spm (se separadas) +
<nome>.json (estatísticas, bbox, rodas, avisos). O SPM é o mesmo
formato de build_lunna.py (ver spm_common.py) e é relido para
validação antes de terminar.
"""
import argparse
import io
import json
import math
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spm_common as spm  # noqa: E402

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

# --------------------------------------------------------------- parser GLB
_COMPONENT = {5120: ('b', 1), 5121: ('B', 1), 5122: ('h', 2),
              5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}
_NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def parse_glb(path):
    data = open(path, 'rb').read()
    if len(data) < 20 or data[0:4] != b'glTF':
        raise ValueError(path + ': não é GLB (assinatura glTF ausente)')
    version, length = struct.unpack_from('<II', data, 4)
    if version != 2:
        raise ValueError(f'{path}: GLB versão {version}; esperado 2')
    if length > len(data):
        raise ValueError(f'{path}: GLB truncado ({length} > {len(data)})')
    off = 12
    gltf = None
    bin_chunk = b''
    while off + 8 <= length:
        clen, ctype = struct.unpack_from('<I4s', data, off)
        off += 8
        chunk = data[off:off + clen]
        if ctype == b'JSON':
            gltf = json.loads(chunk.decode('utf-8'))
        elif ctype == b'BIN\x00':
            bin_chunk = chunk
        off += clen
    if gltf is None:
        raise ValueError(path + ': GLB sem chunk JSON')
    return gltf, bin_chunk


def read_accessor(gltf, bin_chunk, index):
    acc = gltf['accessors'][index]
    if 'sparse' in acc:
        raise ValueError('acessor esparso não suportado; reexportar o '
                         'GLB sem sparse (Meshy não usa por padrão)')
    view = gltf['bufferViews'][acc['bufferView']]
    if view.get('buffer', 0) != 0:
        raise ValueError('GLB com buffer externo não suportado; '
                         'exportar .glb embutido (binary)')
    fmt, size = _COMPONENT[acc['componentType']]
    ncomp = _NCOMP[acc['type']]
    count = acc['count']
    start = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
    stride = view.get('byteStride', size * ncomp)
    raw = np.frombuffer(bin_chunk, dtype=np.uint8)
    if stride == size * ncomp:
        arr = np.frombuffer(bin_chunk, dtype=np.dtype('<' + fmt),
                            count=count * ncomp, offset=start)
        arr = arr.reshape(count, ncomp).astype(np.float64) \
            if fmt == 'f' else arr.reshape(count, ncomp)
    else:
        dt = np.dtype({'names': ['v'], 'formats': [('<' + fmt, (ncomp,))],
                       'offsets': [0], 'itemsize': stride})
        arr = np.frombuffer(bin_chunk, dtype=dt, count=count,
                            offset=start)['v']
        if fmt == 'f':
            arr = arr.astype(np.float64)
    if acc.get('normalized'):
        maxv = {'b': 127, 'B': 255, 'h': 32767, 'H': 65535}[fmt]
        arr = arr.astype(np.float64) / maxv
    return arr


def node_matrix(node):
    if 'matrix' in node:
        m = np.array(node['matrix'], dtype=np.float64).reshape(4, 4, order='F')
        return m
    t = node.get('translation', [0, 0, 0])
    r = node.get('rotation', [0, 0, 0, 1])      # quaternion x,y,z,w
    s = node.get('scale', [1, 1, 1])
    x, y, z, w = r
    rot = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = rot @ np.diag(s)
    m[:3, 3] = t
    return m


WHEEL_RE = re.compile(r'wheel|roda|tire|tyre|pneu', re.I)


def wheel_slot(name, center_author):
    """Nome/posição -> 'wheel-front-left' etc. (convenção do kart.xml:
    esquerda = -x, frente = +y nas coords de autoria)."""
    n = (name or '').lower()
    front = any(k in n for k in ('front', 'frente', 'dianteir', '_f', '-f'))
    rear = any(k in n for k in ('rear', 'back', 'tras', 'trás', 'traseir',
                                 '_r', '-r'))
    left = any(k in n for k in ('left', 'esquerd', '_l', '-l', 'fl', 'rl'))
    right = any(k in n for k in ('right', 'direit', '_r', '-r', 'fr', 'rr'))
    # siglas fl/fr/rl/rr decidem os dois eixos
    m = re.search(r'\b(fl|fr|rl|rr)\b|[_-](fl|fr|rl|rr)\b', n)
    if m:
        sig = m.group(1) or m.group(2)
        front, rear = sig[0] == 'f', sig[0] == 'r'
        left, right = sig[1] == 'l', sig[1] == 'r'
    if front == rear:      # nome não decidiu: usa a posição
        front = center_author[1] >= 0
        rear = not front
    if left == right:
        left = center_author[0] < 0
        right = not left
    return 'wheel-{}-{}'.format('front' if front else 'rear',
                                'left' if left else 'right')


def collect_primitives(gltf, bin_chunk, front_axis='+z'):
    """Devolve lista de primitivas já em coords de autoria
    (x direita, y frente, z cima), com material e nome de origem."""
    # glTF: x direita, y cima, z para a câmera. Modelo olhando +Z:
    # autoria = (x, z, y). Outras frentes: gira em torno do eixo y.
    rot_y = {'+z': 0.0, '-z': math.pi, '+x': math.pi / 2,
             '-x': -math.pi / 2}[front_axis]
    c, s = math.cos(rot_y), math.sin(rot_y)
    # primeiro gira no plano glTF (x,z) para a frente virar +Z,
    # depois troca y<->z para coords de autoria
    to_author = np.array([[c, 0, s, 0],
                          [0, 0, 1, 0],
                          [-s, 1, 0, 0],
                          [0, 0, 0, 1]], dtype=np.float64)
    prims = []
    warnings = []

    def visit(node_idx, parent_m, parent_name):
        node = gltf['nodes'][node_idx]
        m = parent_m @ node_matrix(node)
        name = node.get('name', '') or parent_name
        if 'mesh' in node:
            mesh = gltf['meshes'][node['mesh']]
            mesh_name = mesh.get('name', '')
            for prim in mesh['primitives']:
                if prim.get('mode', 4) != 4:
                    warnings.append(f'primitiva mode={prim.get("mode")} '
                                    'ignorada (só triângulos)')
                    continue
                attrs = prim['attributes']
                pos = read_accessor(gltf, bin_chunk,
                                    attrs['POSITION']).astype(np.float64)
                if 'NORMAL' in attrs:
                    nrm = read_accessor(gltf, bin_chunk,
                                        attrs['NORMAL']).astype(np.float64)
                else:
                    nrm = None
                if 'TEXCOORD_0' in attrs:
                    uv = read_accessor(gltf, bin_chunk,
                                       attrs['TEXCOORD_0']).astype(np.float64)
                else:
                    uv = np.zeros((len(pos), 2))
                    warnings.append('primitiva sem TEXCOORD_0: UV zerado')
                if 'indices' in prim:
                    idx = read_accessor(gltf, bin_chunk, prim['indices'])
                    idx = idx.reshape(-1).astype(np.int64)
                else:
                    idx = np.arange(len(pos), dtype=np.int64)
                idx = idx[:len(idx) // 3 * 3].reshape(-1, 3)
                full = to_author @ m
                pos_h = np.hstack([pos, np.ones((len(pos), 1))])
                pos_a = (full @ pos_h.T).T[:, :3]
                if nrm is not None:
                    nmat = np.linalg.inv(full[:3, :3]).T
                    nrm_a = (nmat @ nrm.T).T
                    ln = np.linalg.norm(nrm_a, axis=1, keepdims=True)
                    nrm_a = nrm_a / np.maximum(ln, 1e-12)
                else:
                    nrm_a = None
                mat = {}
                mat_name = ''
                if 'material' in prim:
                    mat = gltf['materials'][prim['material']]
                    mat_name = mat.get('name', '')
                prims.append({
                    'pos': pos_a, 'nrm': nrm_a, 'uv': uv, 'idx': idx,
                    'material': mat, 'names': (name, mesh_name, mat_name),
                })
        for child in node.get('children', []):
            visit(child, m, name)

    scene = gltf['scenes'][gltf.get('scene', 0)]
    for root in scene['nodes']:
        visit(root, np.eye(4), '')
    if not prims:
        raise ValueError('GLB sem malha triangular aproveitável')
    return prims, warnings


# -------------------------------------------------------------- decimação
def decimate(pos, nrm, uv, idx, target_tris):
    """Agrupamento de vértices em grade até caber no alvo.
    Devolve (pos, nrm, uv, idx) novos. Agrupa só por posição e tira
    a média do UV: em costura de atlas isso pode borrar um pouco a
    textura nos triângulos da costura (aceitável no tamanho do kart;
    incluir UV na chave impediria a decimação, porque UV varia
    continuamente pela superfície)."""
    if target_tris <= 0 or len(idx) <= target_tris:
        return pos, nrm, uv, idx
    mn = pos.min(axis=0)
    span = max((pos.max(axis=0) - mn).max(), 1e-9)

    def cluster(cell):
        keys = np.floor((pos - mn) / cell).astype(np.int64)
        _, inverse = np.unique(keys, axis=0, return_inverse=True)
        n_new = inverse.max() + 1
        counts = np.bincount(inverse, minlength=n_new).astype(np.float64)
        new_pos = np.zeros((n_new, 3))
        new_uv = np.zeros((n_new, 2))
        for d in range(3):
            new_pos[:, d] = np.bincount(inverse, weights=pos[:, d],
                                        minlength=n_new) / counts
        for d in range(2):
            new_uv[:, d] = np.bincount(inverse, weights=uv[:, d],
                                       minlength=n_new) / counts
        if nrm is not None:
            new_nrm = np.zeros((n_new, 3))
            for d in range(3):
                new_nrm[:, d] = np.bincount(inverse, weights=nrm[:, d],
                                            minlength=n_new)
            ln = np.linalg.norm(new_nrm, axis=1, keepdims=True)
            new_nrm = new_nrm / np.maximum(ln, 1e-12)
        else:
            new_nrm = None
        new_idx = inverse[idx]
        ok = ((new_idx[:, 0] != new_idx[:, 1]) &
              (new_idx[:, 1] != new_idx[:, 2]) &
              (new_idx[:, 0] != new_idx[:, 2]))
        new_idx = new_idx[ok]
        if len(new_idx):
            new_idx = np.unique(np.sort(new_idx, axis=1), axis=0,
                                return_index=True)[1]
            # unique com sort perde a orientação; refaz pegando as
            # linhas originais nos índices devolvidos
            new_idx = inverse[idx][ok][new_idx]
        return new_pos, new_nrm, new_uv, new_idx

    lo, hi = span / 4000.0, span / 4.0
    best = None
    for _ in range(24):
        cell = math.sqrt(lo * hi)
        cand = cluster(cell)
        if len(cand[3]) <= target_tris:
            best = cand
            hi = cell
            if len(cand[3]) >= 0.85 * target_tris:
                break
        else:
            lo = cell
    if best is None:                       # alvo apertado demais
        best = cluster(hi)
    return best


def face_normals(pos, idx):
    tris = pos[idx]
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    n = n / np.maximum(ln, 1e-12)
    return np.repeat(n, 3, axis=0)


def prim_to_mesh(prim, texture_name):
    pos, nrm, uv, idx = prim['pos'], prim['nrm'], prim['uv'], prim['idx']
    mesh = spm.Mesh()
    # UV: NAO inverter o v. Provado no jogo publicado (2026-12-13,
    # Junior/Mayra camuflados com PNG e JPG): o motor STK amostra a
    # textura com v=0 em CIMA (linha = v*altura), igual ao glTF.
    # Inverter aqui (1-v) dobra o erro e mancha o piloto inteiro;
    # render local amostrando (1-v) mascarava o defeito.
    uv_spm = uv
    if nrm is None:
        flat_pos = pos[idx].reshape(-1, 3)
        flat_nrm = face_normals(pos, idx)
        flat_uv = uv_spm[idx].reshape(-1, 2)
        for k in range(len(idx)):
            p = flat_pos[3 * k:3 * k + 3]
            n = flat_nrm[3 * k:3 * k + 3]
            u = flat_uv[3 * k:3 * k + 3]
            mesh.tri(tuple(p[0]), tuple(p[1]), tuple(p[2]), texture_name,
                     (tuple(n[0]), tuple(n[1]), tuple(n[2])),
                     (tuple(u[0]), tuple(u[1]), tuple(u[2])))
    else:
        for a, b, c in idx:
            mesh.tri(tuple(pos[a]), tuple(pos[b]), tuple(pos[c]),
                     texture_name,
                     (tuple(nrm[a]), tuple(nrm[b]), tuple(nrm[c])),
                     (tuple(uv_spm[a]), tuple(uv_spm[b]),
                      tuple(uv_spm[c])))
    return mesh


# ---------------------------------------------------------------- textura
def extract_texture(gltf, bin_chunk, material, out_dir, base_name,
                    max_px, warnings):
    """Grava a textura do material como PNG <= max_px e devolve o
    nome do arquivo. Sem imagem: cor chapada do baseColorFactor."""
    pbr = material.get('pbrMetallicRoughness', {}) if material else {}
    factor = pbr.get('baseColorFactor', [1, 1, 1, 1])
    tex_info = pbr.get('baseColorTexture')
    img = None
    if tex_info is not None:
        tex = gltf['textures'][tex_info['index']]
        image = gltf['images'][tex['source']]
        if 'bufferView' in image:
            view = gltf['bufferViews'][image['bufferView']]
            start = view.get('byteOffset', 0)
            raw = bin_chunk[start:start + view['byteLength']]
            img = Image.open(io.BytesIO(raw))
            img.load()
        elif image.get('uri', '').startswith('data:'):
            import base64
            img = Image.open(io.BytesIO(
                base64.b64decode(image['uri'].split(',', 1)[1])))
            img.load()
        else:
            raise ValueError('textura externa (' +
                             str(image.get('uri')) + ') não suportada; '
                             'exportar GLB com textura embutida')
    if img is None:
        rgb = tuple(int(round(255 * min(1.0, max(0.0, c))))
                    for c in factor[:3])
        img = Image.new('RGB', (64, 64), rgb)
        warnings.append(f'material sem textura: cor chapada {rgb}')
    else:
        img = img.convert('RGBA' if img.mode in ('RGBA', 'LA', 'P')
                          and 'transparency' in img.info or
                          img.mode == 'RGBA' else 'RGB')
        if factor[:3] != [1, 1, 1]:
            arr = np.asarray(img).astype(np.float64)
            arr[..., :3] *= np.array(factor[:3])
            img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8),
                                  img.mode)
        if max(img.size) > max_px:
            scale = max_px / max(img.size)
            img = img.resize((max(1, round(img.size[0] * scale)),
                              max(1, round(img.size[1] * scale))),
                             Image.LANCZOS)
    fname = base_name + '.png'
    img.save(os.path.join(out_dir, fname), optimize=True)
    return fname, img.size


# --------------------------------------------------------------- conversão
def convert(glb_path, out_dir, name, tipo='generico', target_tris=8000,
            texture_px=1024, altura=1.0, comprimento=1.55,
            assento_acima=0.15, assento_y_frac=0.30,
            deslocamento=(0.0, 0.0, 0.0), frente='+z',
            rodas_embutidas=False):
    os.makedirs(out_dir, exist_ok=True)
    gltf, bin_chunk = parse_glb(glb_path)
    prims, warnings = collect_primitives(gltf, bin_chunk, frente)
    tris_antes = sum(len(p['idx']) for p in prims)

    # --- escala/origem a partir da bbox de tudo (antes de separar rodas)
    all_pos = np.vstack([p['pos'] for p in prims])
    mn, mx = all_pos.min(axis=0), all_pos.max(axis=0)
    size = mx - mn
    if tipo == 'piloto':
        scale = altura / max(size[2], 1e-9)
        anchor = np.array([(mn[0] + mx[0]) / 2,
                           mn[1] + assento_y_frac * size[1],
                           mn[2] + assento_acima / scale])
    elif tipo == 'kart':
        scale = comprimento / max(size[1], 1e-9)
        anchor = np.array([(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]])
    else:
        scale = (altura / max(size[2], 1e-9)) if altura else 1.0
        anchor = np.array([(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]])
    off = np.array(deslocamento, dtype=np.float64)
    for p in prims:
        p['pos'] = (p['pos'] - anchor) * scale + off

    # --- separa rodas (só kart) e decima proporcional ao tamanho
    body, wheels = [], {}
    for p in prims:
        is_wheel = (tipo == 'kart' and not rodas_embutidas and
                    any(WHEEL_RE.search(n or '') for n in p['names']))
        if is_wheel:
            center = (p['pos'].min(axis=0) + p['pos'].max(axis=0)) / 2
            slot = wheel_slot(' '.join(p['names']), center)
            if slot in wheels:
                warnings.append(f'duas rodas para {slot}; a segunda '
                                'ficou no corpo')
                body.append(p)
            else:
                wheels[slot] = p
        else:
            body.append(p)
    if tipo == 'kart' and not rodas_embutidas and len(wheels) < 4:
        warnings.append(
            f'AVISO: só {len(wheels)}/4 rodas identificáveis por nome; '
            'o resto ficou fundido no corpo (esperado em image-to-3D). '
            'Usar rodas placeholder ou nomear wheel_front_left etc. '
            'na origem.')

    def budget(part_prims):
        share = sum(len(p['idx']) for p in part_prims) / max(tris_antes, 1)
        return max(200, int(target_tris * share)) if target_tris else 0

    textures = {}          # id(material) -> arquivo
    tex_sizes = {}

    def texture_for(prim, suffix):
        key = id(prim['material'])
        if key not in textures:
            base = name if not textures else f'{name}-{suffix}'
            fname, sz = extract_texture(gltf, bin_chunk, prim['material'],
                                        out_dir, base, texture_px,
                                        warnings)
            textures[key] = fname
            tex_sizes[fname] = sz
        return textures[key]

    def build(part_prims, tris_alvo):
        mesh = spm.Mesh()
        total = max(sum(len(q['idx']) for q in part_prims), 1)
        # orçamento proporcional ao tamanho, sem passar do alvo total
        # (primitiva pequena não ganha piso que estoure a soma)
        alvos = [min(len(p['idx']),
                     int(tris_alvo * len(p['idx']) / total))
                 if tris_alvo else 0 for p in part_prims]
        for i, p in enumerate(part_prims):
            alvo = alvos[i]
            p2 = dict(p)
            (p2['pos'], p2['nrm'], p2['uv'],
             p2['idx']) = decimate(p['pos'], p['nrm'], p['uv'], p['idx'],
                                   alvo)
            mesh.extend(prim_to_mesh(p2, texture_for(p, str(i))))
        return mesh

    body_mesh = build(body, budget(body))
    stats = spm.write_spm(body_mesh, os.path.join(out_dir, name + '.spm'))
    check = spm.read_spm(os.path.join(out_dir, name + '.spm'))
    assert check['triangles'] == stats['triangles']

    wheel_info = {}
    for slot, p in sorted(wheels.items()):
        center = (p['pos'].min(axis=0) + p['pos'].max(axis=0)) / 2
        p2 = dict(p)
        p2['pos'] = p['pos'] - center
        alvo = max(150, int(target_tris * 0.04)) if target_tris else 0
        (p2['pos'], p2['nrm'], p2['uv'],
         p2['idx']) = decimate(p2['pos'], p2['nrm'], p2['uv'], p2['idx'],
                               alvo)
        wmesh = prim_to_mesh(p2, texture_for(p, slot))
        wstats = spm.write_spm(wmesh, os.path.join(out_dir, slot + '.spm'))
        spm.read_spm(os.path.join(out_dir, slot + '.spm'))
        wheel_info[slot] = {
            'posicao_autoria': [round(float(v), 4) for v in center],
            'posicao_kart_xml': spm.wheel_xml_pos(center),
            'triangulos': wstats['triangles'], 'bytes': wstats['bytes']}

    (bmn, bmx) = stats['bbox_author']
    meta = {
        'origem_glb': os.path.basename(glb_path), 'nome': name,
        'tipo': tipo, 'escala_aplicada': round(float(scale), 5),
        'triangulos_antes': int(tris_antes),
        'triangulos_depois': stats['triangles'],
        'vertices': stats['vertices'], 'bytes_spm': stats['bytes'],
        'bbox_autoria': {'min': [round(v, 4) for v in bmn],
                         'max': [round(v, 4) for v in bmx]},
        'texturas': {k: list(v) for k, v in tex_sizes.items()},
        'rodas': wheel_info, 'avisos': warnings,
        'padrao_assento': ('origem no quadril, frente +y'
                           if tipo == 'piloto' else
                           'chao z=0, banco em SEAT_ANCHOR (0,-0.20,0.45)'
                           if tipo == 'kart' else 'base z=0, centro x/y'),
    }
    with open(os.path.join(out_dir, name + '.json'), 'w',
              encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return meta


# --------------------------------------------------------------- self-test
def _make_test_glb(path):
    """GLB de exemplo gerado aqui mesmo: corpo = esfera UV texturada
    (checker), 4 rodas = cilindros nomeados wheel_*, nós com
    transform. Nada baixado de ninguém."""
    # textura checker 256x256
    img = Image.new('RGB', (256, 256))
    px = img.load()
    for y in range(256):
        for x in range(256):
            px[x, y] = (200, 60, 160) if (x // 32 + y // 32) % 2 else \
                (240, 220, 250)
    tex_buf = io.BytesIO()
    img.save(tex_buf, 'PNG')
    tex_bytes = tex_buf.getvalue()

    buffers = []       # bytes
    views = []
    accessors = []

    def add_buffer(data, target=None):
        off = sum(len(b) for b in buffers)
        pad = (-off) % 4
        if pad:
            buffers.append(b'\x00' * pad)
            off += pad
        buffers.append(data)
        view = {'buffer': 0, 'byteOffset': off, 'byteLength': len(data)}
        if target:
            view['target'] = target
        views.append(view)
        return len(views) - 1

    def add_accessor(view, ctype, typ, count, mn=None, mx=None):
        acc = {'bufferView': view, 'componentType': ctype, 'type': typ,
               'count': count}
        if mn is not None:
            acc['min'] = mn
            acc['max'] = mx
        accessors.append(acc)
        return len(accessors) - 1

    def mesh_prim(pos, nrm, uv, idx, material):
        pos = np.asarray(pos, dtype='<f4')
        nrm = np.asarray(nrm, dtype='<f4')
        uv = np.asarray(uv, dtype='<f4')
        idx = np.asarray(idx, dtype='<I')
        return {'attributes': {
            'POSITION': add_accessor(
                add_buffer(pos.tobytes(), 34962), 5126, 'VEC3', len(pos),
                pos.min(axis=0).tolist(), pos.max(axis=0).tolist()),
            'NORMAL': add_accessor(
                add_buffer(nrm.tobytes(), 34962), 5126, 'VEC3', len(nrm)),
            'TEXCOORD_0': add_accessor(
                add_buffer(uv.tobytes(), 34962), 5126, 'VEC2', len(uv))},
            'indices': add_accessor(
                add_buffer(idx.tobytes(), 34963), 5125, 'SCALAR', len(idx)),
            'material': material}

    # esfera (corpo) raio 1, 48x32 -> ~3000 tris
    seg, rings = 48, 32
    pos, nrm, uv, idx = [], [], [], []
    for i in range(rings + 1):
        phi = math.pi * i / rings
        for j in range(seg + 1):
            th = 2 * math.pi * j / seg
            p = (math.sin(phi) * math.cos(th), math.cos(phi),
                 math.sin(phi) * math.sin(th))
            pos.append(p)
            nrm.append(p)
            uv.append((j / seg, i / rings))
    for i in range(rings):
        for j in range(seg):
            a = i * (seg + 1) + j
            b, c, d = a + 1, a + seg + 1, a + seg + 2
            idx += [a, c, b, b, c, d]
    body_prim = mesh_prim(pos, nrm, uv, idx, 0)

    # roda: cilindro eixo x, raio 0.35, largura 0.25
    def wheel_prim():
        segw = 24
        pos, nrm, uv, idx = [], [], [], []
        for sx in (-0.125, 0.125):
            for j in range(segw + 1):
                t = 2 * math.pi * j / segw
                pos.append((sx, 0.35 * math.cos(t), 0.35 * math.sin(t)))
                nrm.append((0, math.cos(t), math.sin(t)))
                uv.append((j / segw, 0.5))
        for j in range(segw):
            a, b = j, j + 1
            c, d = j + segw + 1, j + segw + 2
            idx += [a, b, c, b, d, c]
        return mesh_prim(pos, nrm, uv, idx, 1)

    wheel_prims = [wheel_prim() for _ in range(4)]
    tex_view = add_buffer(tex_bytes)
    gltf = {
        'asset': {'version': '2.0', 'generator': 'glb_to_spm self-test'},
        'scene': 0,
        'scenes': [{'nodes': [0, 1, 2, 3, 4]}],
        'nodes': [
            {'name': 'corpo', 'mesh': 0, 'translation': [0, 1.0, 0],
             'scale': [1.2, 0.8, 1.6]},
            {'name': 'wheel_front_left', 'mesh': 1,
             'translation': [-1.1, 0.35, 1.2]},
            {'name': 'wheel_front_right', 'mesh': 2,
             'translation': [1.1, 0.35, 1.2]},
            {'name': 'wheel_rear_left', 'mesh': 3,
             'translation': [-1.1, 0.35, -1.2]},
            {'name': 'wheel_rear_right', 'mesh': 4,
             'translation': [1.1, 0.35, -1.2]},
        ],
        'meshes': [{'name': 'corpo', 'primitives': [body_prim]}] +
                  [{'name': 'roda', 'primitives': [p]}
                   for p in wheel_prims],
        'materials': [
            {'name': 'corpo_mat', 'pbrMetallicRoughness': {
                'baseColorTexture': {'index': 0}}},
            {'name': 'pneu', 'pbrMetallicRoughness': {
                'baseColorFactor': [0.1, 0.1, 0.12, 1]}}],
        'textures': [{'source': 0}],
        'images': [{'bufferView': tex_view, 'mimeType': 'image/png'}],
        'bufferViews': views, 'accessors': accessors,
        'buffers': [{'byteLength': sum(len(b) for b in buffers)}],
    }
    json_bytes = json.dumps(gltf).encode()
    json_bytes += b' ' * ((-len(json_bytes)) % 4)
    bin_bytes = b''.join(buffers)
    bin_bytes += b'\x00' * ((-len(bin_bytes)) % 4)
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, total))
        f.write(struct.pack('<I4s', len(json_bytes), b'JSON'))
        f.write(json_bytes)
        f.write(struct.pack('<I4s', len(bin_bytes), b'BIN\x00'))
        f.write(bin_bytes)
    return total


def self_test(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    glb = os.path.join(out_dir, 'exemplo.glb')
    size = _make_test_glb(glb)
    print(f'GLB de exemplo gerado: {glb} ({size} bytes)')
    meta = convert(glb, os.path.join(out_dir, 'kart'), 'exemplo-kart',
                   tipo='kart', target_tris=900, texture_px=512)
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    assert meta['triangulos_antes'] > 3000, meta
    assert meta['triangulos_depois'] <= 900, meta
    assert len(meta['rodas']) == 4, meta['rodas']
    bb = meta['bbox_autoria']
    comprimento = bb['max'][1] - bb['min'][1]
    assert abs(comprimento - 1.55) < 0.35, bb   # corpo sem rodas
    # chão z=0 é definido pelo modelo inteiro (rodas incluídas):
    # centro da roda dianteira - raio escalado ~= 0
    roda = meta['rodas']['wheel-front-left']['posicao_autoria']
    assert abs(roda[2] - 0.35 * meta['escala_aplicada']) < 0.02, roda
    info = spm.read_spm(os.path.join(out_dir, 'kart', 'exemplo-kart.spm'),
                        full=True)
    print('SPM relido ok:', info['vertices'], 'verts,',
          info['triangles'], 'tris, bbox autoria', info['bbox_author'])
    # piloto: mesmo GLB, origem no assento, altura 1.0
    meta_p = convert(glb, os.path.join(out_dir, 'piloto'), 'exemplo-piloto',
                     tipo='piloto', target_tris=700, texture_px=512,
                     rodas_embutidas=True)
    bb = meta_p['bbox_autoria']
    altura = bb['max'][2] - bb['min'][2]
    print('piloto: altura', round(altura, 3), 'base z', bb['min'][2],
          'topo z', bb['max'][2], 'tris', meta_p['triangulos_depois'])
    assert abs(altura - 1.0) < 0.01
    assert abs(bb['min'][2] + 0.15) < 0.01       # assento 0.15 acima da base
    assert meta_p['triangulos_depois'] <= 700
    print('SELF-TEST OK')
    return meta, meta_p


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('glb', nargs='?')
    ap.add_argument('saida', nargs='?')
    ap.add_argument('--nome', default=None)
    ap.add_argument('--tipo', choices=('piloto', 'kart', 'generico'),
                    default='generico')
    ap.add_argument('--tris', type=int, default=8000,
                    help='alvo de triângulos (0 = não decimar)')
    ap.add_argument('--textura', type=int, default=1024,
                    help='lado maior da textura (512 ou 1024)')
    ap.add_argument('--altura', type=float, default=1.0)
    ap.add_argument('--comprimento', type=float, default=1.55)
    ap.add_argument('--assento-acima-da-base', type=float, default=0.15)
    ap.add_argument('--assento-y-frac', type=float, default=0.30)
    ap.add_argument('--deslocamento', default='0,0,0',
                    help='X,Y,Z em metros, aplicado após normalizar')
    ap.add_argument('--frente', choices=('+z', '-z', '+x', '-x'),
                    default='+z')
    ap.add_argument('--rodas-embutidas', action='store_true')
    ap.add_argument('--self-test', action='store_true')
    args = ap.parse_args()
    if args.self_test:
        self_test(args.glb or '/tmp/glb_to_spm_selftest')
        return
    if not args.glb or not args.saida:
        ap.error('uso: glb_to_spm.py MODELO.glb PASTA-SAIDA --nome NOME '
                 '--tipo piloto|kart (ou --self-test)')
    nome = args.nome or os.path.splitext(os.path.basename(args.glb))[0]
    desloc = tuple(float(v) for v in args.deslocamento.split(','))
    meta = convert(args.glb, args.saida, nome, tipo=args.tipo,
                   target_tris=args.tris, texture_px=args.textura,
                   altura=args.altura, comprimento=args.comprimento,
                   assento_acima=args.assento_acima_da_base,
                   assento_y_frac=args.assento_y_frac,
                   deslocamento=desloc, frente=args.frente,
                   rodas_embutidas=args.rodas_embutidas)
    for aviso in meta['avisos']:
        print(aviso, file=sys.stderr)
    print(f"{nome}.spm: {meta['triangulos_antes']} -> "
          f"{meta['triangulos_depois']} tris, {meta['bytes_spm']} bytes, "
          f"rodas separadas: {len(meta['rodas'])}/4, "
          f"texturas: {meta['texturas']}")


if __name__ == '__main__':
    main()
