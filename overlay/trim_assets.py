#!/usr/bin/env python3
"""Poda o data/ do SuperTuxKart para o Família Kart (carregamento leve).

Uso: python3 trim_assets.py <pasta-data-staged> [--dry-run]

Roda dentro do wasm/package.sh, depois do overlay extra-assets e antes
do file_packager. Mantém só: 5 pistas, karts da família + 4 AI clássicos,
músicas do menu/temas, traduções pt_BR+en, skin classic+common.
Reescreve o grand prix para uma "Copa da Família" só com pistas mantidas
e remove challenges que referenciam pistas/copas removidas (senão o menu
quebra). NÃO poda textures/ nem library/ (configuração "segura";
poda fina depois, com teste no jogo).
"""
import os, re, shutil, sys

KEEP_TRACKS = ["snowtuxpeak", "sandtrack", "hacienda", "scotland", "lighthouse"]
KEEP_KARTS = {"lunna", "mayra", "junior", "thaylanna", "thaynna",  # família
              "tux", "suzanne", "puffy", "amanda"}                # AI baratos
KEEP_MUSIC_HINTS = ("menu", "win", "lose", "grandprix", "snow", "sand",
                    "hacienda", "scotland", "lighthouse", "credits")
KEEP_LANGS = {"pt_BR", "en"}
KEEP_SKINS = {"classic", "common"}  # classic é o padrão (user_config.hpp)
GP_ID = "1_familia"

def size(path):
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    return total

def prune_dir(base, keep, dry, removed):
    if not os.path.isdir(base):
        return
    for name in sorted(os.listdir(base)):
        path = os.path.join(base, name)
        if os.path.isdir(path) and name not in keep:
            removed.append((path, size(path)))
            if not dry:
                shutil.rmtree(path)

def rewrite_grandprix(data, dry, removed):
    gp_dir = os.path.join(data, "grandprix")
    if not os.path.isdir(gp_dir):
        return
    for name in sorted(os.listdir(gp_dir)):
        if name.endswith(".grandprix"):
            path = os.path.join(gp_dir, name)
            removed.append((path, os.path.getsize(path)))
            if not dry:
                os.remove(path)
    tracks = "\n".join(
        f'    <track id="{t}" laps="3" reverse="false" />' for t in KEEP_TRACKS)
    content = ('<supertuxkart_grand_prix name="Copa da Família">\n\n'
               f"{tracks}\n \n</supertuxkart_grand_prix>\n")
    if not dry:
        with open(os.path.join(gp_dir, GP_ID + ".grandprix"), "w",
                  encoding="utf-8") as f:
            f.write(content)
    print(f"grandprix reescrito: {GP_ID} ({len(KEEP_TRACKS)} pistas)")

def prune_challenges(data, dry, removed):
    ch_dir = os.path.join(data, "challenges")
    if not os.path.isdir(ch_dir):
        return
    kept = 0
    for name in sorted(os.listdir(ch_dir)):
        if not name.endswith(".challenge"):
            continue
        path = os.path.join(ch_dir, name)
        text = open(path, encoding="utf-8", errors="ignore").read()
        track_refs = re.findall(r'<track\s+id="([^"]+)"', text)
        gp_refs = re.findall(r'<grandprix\s+id="([^"]+)"', text)
        ok = (all(t in KEEP_TRACKS for t in track_refs)
              and all(g == GP_ID for g in gp_refs))
        if ok:
            kept += 1
        else:
            removed.append((path, os.path.getsize(path)))
            if not dry:
                os.remove(path)
    print(f"challenges mantidos: {kept} (só referências a conteúdo mantido)")

def main():
    data = sys.argv[1]
    dry = "--dry-run" in sys.argv
    before = size(data)
    removed = []
    prune_dir(os.path.join(data, "tracks"), set(KEEP_TRACKS), dry, removed)
    prune_dir(os.path.join(data, "karts"), KEEP_KARTS, dry, removed)
    prune_dir(os.path.join(data, "skins"), KEEP_SKINS, dry, removed)
    # músicas: mantém menu/vitória/derrota + temas das pistas mantidas
    music = os.path.join(data, "music")
    if os.path.isdir(music):
        for name in sorted(os.listdir(music)):
            if not any(h in name.lower() for h in KEEP_MUSIC_HINTS):
                path = os.path.join(music, name)
                removed.append((path, os.path.getsize(path)))
                if not dry:
                    os.remove(path)
    # traduções (arquivos .po) + replay (15 MiB, inútil no navegador)
    po = os.path.join(data, "po")
    if os.path.isdir(po):
        for name in sorted(os.listdir(po)):
            if os.path.splitext(name)[0] not in KEEP_LANGS:
                path = os.path.join(po, name)
                removed.append((path, os.path.getsize(path)))
                if not dry:
                    os.remove(path)
    replay = os.path.join(data, "replay")
    if os.path.isdir(replay):
        removed.append((replay, size(replay)))
        if not dry:
            shutil.rmtree(replay)
    rewrite_grandprix(data, dry, removed)
    prune_challenges(data, dry, removed)
    saved = sum(s for _, s in removed)
    print(f"antes: {before/1048576:.1f} MiB | removido: {saved/1048576:.1f} MiB "
          f"| depois: {(before-saved)/1048576:.1f} MiB {'(dry-run)' if dry else ''}")
    for path, s in removed:
        print(f"  - {os.path.relpath(path, data)} ({s/1048576:.2f} MiB)")

if __name__ == "__main__":
    main()
