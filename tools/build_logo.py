#!/usr/bin/env python3
"""Gera a logo 'Família Kart' (menu do jogo) com Pillow + SigmarOne.

Uso: python3 tools/build_logo.py <pasta-de-saida> [--font CAMINHO]

Saídas (dimensões reais dos arquivos originais em data/gui/icons/):
  <pasta-de-saida>/logo.png       512x512
  <pasta-de-saida>/logo_slim.png  512x256

Arte: letras gordinhas coloridas com contorno roxo escuro e sombra,
estrela lilás (Lunna), coração rosa (Mayra), coroa dourada (Thaylanna),
bandeira quadriculada e patinha do Leonardo. Fundo transparente, como a
original. Código de desenho reaproveitado de make_logo.py (equipe,
2026-12-12), que gerou os PNGs de referência em overlay-extra/.

Por que gerar no build: o repositório só guarda texto (o push não aceita
binários), igual à Lunna e ao Leonardo. A fonte SigmarOne vem do próprio
port clonado no workflow (upstream/data/ttf/SigmarOne.otf); sem ela o
script falha alto em vez de gerar logo com fonte errada.
"""
import argparse, math, os, sys
from PIL import Image, ImageDraw, ImageFont

SS = 3  # supersampling

# Onde procurar a SigmarOne, em ordem: --font, variável de ambiente,
# clone do port no CI (cwd = raiz do repo), clone local de desenvolvimento
# (repo/tools/ -> ../../stkwebassembly/) e data/ solto.
FONT_CANDIDATES = [
    os.path.join('upstream', 'data', 'ttf', 'SigmarOne.otf'),
    os.path.join(os.path.dirname(os.path.abspath(__file__)),
                 '..', '..', 'stkwebassembly', 'data', 'ttf',
                 'SigmarOne.otf'),
    os.path.join('data', 'ttf', 'SigmarOne.otf'),
]

FONT = None  # resolvida em main()


def resolve_font(cli_font):
    candidates = []
    if cli_font:
        candidates.append(cli_font)
    env_font = os.environ.get('FAMILIA_KART_LOGO_FONT')
    if env_font:
        candidates.append(env_font)
    candidates += FONT_CANDIDATES
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    sys.exit('ERRO: fonte SigmarOne.otf não encontrada. Procurei em: '
             + ', '.join(candidates)
             + '. No CI ela vem do port clonado '
               '(upstream/data/ttf/SigmarOne.otf); localmente, passe '
               '--font CAMINHO.')


def font(size):
    return ImageFont.truetype(FONT, int(size * SS))


INK = (43, 16, 85, 255)        # #2B1055
COLORS_FAMILIA = [(255, 209, 102), (255, 183, 110), (255, 159, 128),
                  (255, 143, 171), (255, 111, 174), (244, 114, 182),
                  (232, 121, 249)]
COLORS_KART = [(195, 155, 255), (125, 211, 252), (110, 231, 183),
               (138, 255, 193)]



def star_pts(cx, cy, r, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        a = rot + i * math.pi / 5
        rad = r if i % 2 == 0 else r * 0.46
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    return pts


def draw_star(d, cx, cy, r, fill, outline=INK, width=6):
    d.polygon(star_pts(cx, cy, r), fill=fill + (255,),
              outline=outline, width=int(width * SS))


def draw_heart(d, cx, cy, r, fill=(255, 111, 174)):
    pts = []
    for i in range(60):
        t = 2 * math.pi * i / 60
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * r / 17, cy - y * r / 17))
    d.polygon(pts, fill=fill + (255,), outline=INK, width=int(6 * SS))
    d.ellipse([cx - r * .48, cy - r * .55, cx - r * .12, cy - r * .22],
              fill=(255, 255, 255, 200))


def draw_crown(d, cx, cy, w, h):
    pts = [(cx - w/2, cy + h/2), (cx - w/2, cy - h/6),
           (cx - w/4, cy + h/8), (cx, cy - h/2),
           (cx + w/4, cy + h/8), (cx + w/2, cy - h/6),
           (cx + w/2, cy + h/2)]
    d.polygon(pts, fill=(255, 201, 77, 255), outline=INK,
              width=int(6 * SS))
    d.rectangle([cx - w/2, cy + h/2 - 10 * SS, cx + w/2, cy + h/2],
                fill=(255, 170, 60, 255))
    for dx, col in ((-w/4, (255, 111, 174)), (0, (125, 211, 252)),
                    (w/4, (195, 155, 255))):
        r = 9 * SS
        d.ellipse([cx + dx - r, cy + h/6 - r, cx + dx + r, cy + h/6 + r],
                  fill=col + (255,), outline=INK, width=int(3 * SS))


def draw_word(d, word, colors, cx, cy, size, arc=0.0, max_w=440):
    # encolhe até caber na largura pedida
    while size > 30:
        f0 = font(size)
        tot = sum(d.textbbox((0,0), ch, font=f0, stroke_width=int(10*SS))[2] for ch in word)
        if tot <= max_w * SS: break
        size -= 4
    """Letra a letra, colorida, com contorno grosso; leve arco opcional."""
    f = font(size)
    widths = []
    for ch in word:
        bb = d.textbbox((0, 0), ch, font=f, stroke_width=int(10 * SS))
        widths.append(bb[2] - bb[0])
    total = sum(widths) + int(2 * SS) * (len(word) - 1)
    x = cx - total / 2
    for i, (ch, w) in enumerate(zip(word, widths)):
        t = (i / max(1, len(word) - 1)) - 0.5
        y = cy - arc * SS * (1 - (2 * t) ** 2)
        bb = d.textbbox((0, 0), ch, font=f, stroke_width=int(10 * SS))
        ref_top = d.textbbox((0, 0), 'F', font=f, stroke_width=int(10 * SS))[1]
        # sombra
        d.text((x - bb[0] + 5 * SS, y - ref_top + 7 * SS), ch, font=f,
               fill=(20, 6, 45, 160), stroke_width=int(10 * SS),
               stroke_fill=(20, 6, 45, 160))
        d.text((x - bb[0], y - ref_top), ch, font=f,
               fill=colors[i % len(colors)] + (255,),
               stroke_width=int(10 * SS), stroke_fill=INK)
        # brilho no topo da letra
        x += w - int(4 * SS)
    return total


def checkered(d, cx, cy, w, h=26):
    cols = 12
    cw = w / cols
    for i in range(cols):
        for j in range(2):
            col = (255, 255, 255, 255) if (i + j) % 2 == 0 else (244, 63, 142, 255)
            d.rectangle([cx - w/2 + i * cw, cy + j * h * SS / 2,
                         cx - w/2 + (i + 1) * cw, cy + (j + 1) * h * SS / 2],
                        fill=col)
    d.rounded_rectangle([cx - w/2, cy, cx + w/2, cy + h * SS],
                        radius=int(8 * SS), outline=INK, width=int(4 * SS))


def make_logo(w, h, slim=False):
    img = Image.new('RGBA', (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = w * SS / 2
    if slim:
        draw_word(d, 'Família', COLORS_FAMILIA, cx, 8 * SS, 92, arc=7)
        draw_word(d, 'KART', COLORS_KART, cx, 118 * SS, 104, arc=5)
        draw_star(d, 36 * SS, 170 * SS, 24 * SS, (195, 155, 255))
        draw_heart(d, 478 * SS, 42 * SS, 22 * SS)
        checkered(d, cx, 218 * SS, 380 * SS, 28)
    else:
        draw_crown(d, cx, 42 * SS, 104 * SS, 70 * SS)
        draw_word(d, 'Família', COLORS_FAMILIA, cx, 108 * SS, 104, arc=10)
        draw_word(d, 'KART', COLORS_KART, cx, 232 * SS, 148, arc=7)
        draw_star(d, 40 * SS, 330 * SS, 28 * SS, (195, 155, 255))
        draw_heart(d, 476 * SS, 138 * SS, 24 * SS)
        draw_star(d, 476 * SS, 332 * SS, 22 * SS, (255, 209, 102))
        draw_heart(d, 34 * SS, 116 * SS, 20 * SS, fill=(255, 179, 209))
        checkered(d, cx, 402 * SS, 420 * SS, 34)
        # patinha do Leonardo
        px, py = cx, 468 * SS
        d.ellipse([px - 26 * SS, py - 14 * SS, px + 26 * SS, py + 20 * SS],
                  fill=(255, 179, 209, 255), outline=INK, width=int(4 * SS))
        for dx, dy in ((-34, -22), (-12, -32), (12, -32), (34, -22)):
            d.ellipse([px + (dx - 10) * SS, py + (dy - 12) * SS,
                       px + (dx + 10) * SS, py + (dy + 12) * SS],
                      fill=(255, 179, 209, 255), outline=INK,
                      width=int(4 * SS))
    img = img.resize((w, h), Image.LANCZOS)
    return img



def main(argv=None):
    global FONT
    ap = argparse.ArgumentParser(
        description='Gera logo.png e logo_slim.png do Família Kart.')
    ap.add_argument('out_dir', help='pasta de saída dos dois PNGs')
    ap.add_argument('--font', default=None,
                    help='caminho da SigmarOne.otf (opcional)')
    args = ap.parse_args(argv)
    FONT = resolve_font(args.font)
    os.makedirs(args.out_dir, exist_ok=True)
    for name, img in (('logo.png', make_logo(512, 512)),
                      ('logo_slim.png', make_logo(512, 256, slim=True))):
        path = os.path.join(args.out_dir, name)
        img.save(path, optimize=True)
        print(name, img.size, os.path.getsize(path), 'bytes ->', path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
