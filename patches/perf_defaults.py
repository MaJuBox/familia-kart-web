#!/usr/bin/env python3
"""Padrões gráficos leves do Família Kart (desempenho: "não travar").

Uso: python3 patches/perf_defaults.py <upstream>/src/config/user_config.hpp

Troca só os valores PADRÃO (primeira abertura); quem quiser pode subir a
qualidade nas opções do jogo. Cada troca é ancorada no texto exato do
upstream fixado e falha alto se o texto mudar, para nunca aplicar pela
metade em silêncio.

Já vem desligado no upstream e continua assim: sombras, SSAO, MLAA,
motion blur, light scatter, glow, bloom, depth of field, speed streaks.
Assets são LQ (texturas 256px) via overlay/wasm/assets.json, a página
limita devicePixelRatio a 1.5 e o canvas é 1280x720
(overlay/wasm/browser/application.mjs). Build é Release (-O3 do
Emscripten/CMake); LTO fica para depois do primeiro build verde.
"""
import sys

CHANGES = [
    # partículas: 2 (todas) -> 1 (só importantes)
    ("IntUserConfigParam(2, \"particles-effecs\"",
     "IntUserConfigParam(1, \"particles-effecs\""),
    # geometria/detalhes do cenário: 2 -> 1
    ("IntUserConfigParam        m_geometry_level\n"
     "            PARAM_DEFAULT(  IntUserConfigParam(2,",
     "IntUserConfigParam        m_geometry_level\n"
     "            PARAM_DEFAULT(  IntUserConfigParam(1,"),
    # filtro anisotrópico: 4 -> 2
    ("IntUserConfigParam(4, \"anisotropic\"",
     "IntUserConfigParam(2, \"anisotropic\""),
    # texturas HD: ligado -> desligado (assets já são LQ 256px)
    ("IntUserConfigParam(1, \"enable_high_definition_textures\"",
     "IntUserConfigParam(0, \"enable_high_definition_textures\""),
    # teto de textura com HD desligado: 512 -> 1024 (pilotos 3D
    # MakerWorld têm atlas fragmentado; 512 manchava na prévia).
    # Assets LQ do cenário são 256px e não mudam.
    ("IntUserConfigParam(512, \"max_texture_size\"",
     "IntUserConfigParam(1024, \"max_texture_size\""),
    # luzes dinâmicas: ligado -> desligado (custo por pixel no WebGL)
    ("BoolUserConfigParam(true, \"enable_dynamic_lights\"",
     "BoolUserConfigParam(false, \"enable_dynamic_lights\""),
]

def main():
    path = sys.argv[1]
    text = open(path, encoding="utf-8").read()
    for old, new in CHANGES:
        if text.count(old) != 1:
            sys.exit(f"âncora não encontrada ou ambígua: {old!r} "
                     f"(ocorrências: {text.count(old)})")
        text = text.replace(old, new)
        print(f"ok: {old.splitlines()[-1].strip()} -> {new.splitlines()[-1].strip()}")
    open(path, "w", encoding="utf-8").write(text)
    print("padrões leves aplicados em", path)

if __name__ == "__main__":
    main()
