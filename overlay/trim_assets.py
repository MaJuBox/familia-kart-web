#!/usr/bin/env python3
"""Poda o data/ do SuperTuxKart para o Família Kart (carregamento leve).

Uso: python3 trim_assets.py <pasta-data-staged> [--dry-run]

Roda dentro do wasm/package.sh, depois do overlay extra-assets (e do
overlay-extra) e antes do file_packager. Mantém só: 5 pistas, karts da
família + 25 combos piloto×kart (se gerados) + 4 AI clássicos,
músicas do menu/temas, traduções pt_BR+en,
skin classic+common. Reescreve o grand prix para uma "Copa da Família"
só com pistas mantidas.

Challenges: só ficam os que referenciam pista mantida ou a Copa da
Família. Challenges de desbloqueio (unlock_*) são removidos sempre:
eles não referenciam pista/copa (all([]) == True mantinha todos) e
exigem centenas de troféus do modo história, que não existe nesta
versão — manter travaria kart/dificuldade para sempre. Nada fica
trancado: além desta poda, o patch de menu liga unlock_everything.

replay/: apaga só os *.replay e mantém a pasta com LEIA-ME.txt — o
motor aborta ("Not all assets found") se o diretório não existir.

No fim, asserts de conteúdo conferem o resultado e falham alto se
algo essencial faltar ou algo podado tiver sobrado. NÃO poda
textures/ nem library/ (configuração "segura"; poda fina depois,
com teste no jogo).
"""
import os, re, shutil, sys

KEEP_TRACKS = ["snowtuxpeak", "sandtrack", "hacienda", "scotland", "lighthouse"]
FAMILY_KARTS = ["lunna", "mayra", "junior", "thaylanna", "thaynna"]
# Combos piloto×kart pré-compostos (tools/build_combos.py): a seleção
# em 2 fases filtra por grupo piloto-<id> (docs/SELECAO-PILOTO-CARRO.md).
FAMILY_COMBOS = [f"{p}_{k}" for p in FAMILY_KARTS for k in FAMILY_KARTS if p != k]  # proprio carro = pasta <piloto>
CLASSIC_KARTS = ["tux", "suzanne", "puffy", "amanda"]  # AI baratos
KEEP_KARTS = set(FAMILY_KARTS + FAMILY_COMBOS + CLASSIC_KARTS)
# Músicas mantidas, lista explícita (conferida no stk_config.xml local
# e nas pistas mantidas). A poda antiga era só por "hint" no nome e
# apagava main_theme/kart_grand_prix/race_summary (menu, padrão e
# resumo da corrida!) e os temas de lighthouse/sandtrack/scotland,
# cujos arquivos não contêm o nome da pista. Hints restantes cobrem
# só os temas cujo nome exato varia (snowtuxpeak, hacienda, créditos).
KEEP_MUSIC = {
    # stk_config.xml: title/default/race-win/race-neutral/race-lose/
    # gp-win/gp-lose/unlock
    "main_theme", "kart_grand_prix", "race_win_theme", "race_summary",
    "lose_theme", "win_theme",
    # temas das pistas mantidas sem o nome da pista no arquivo:
    "klabauter_dance",  # lighthouse
    "egypt",            # sandtrack
    "celtic",           # scotland
}
KEEP_MUSIC_HINTS = ("menu", "snow", "hacienda", "credits")
KEEP_LANGS = {"pt_BR", "en"}
KEEP_SKINS = {"classic", "common"}  # classic é o padrão (user_config.hpp)
GP_ID = "1_familia"

def size(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    return total

def remove(path, dry, removed):
    removed.append((path, size(path)))
    if not dry:
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)

def prune_dir(base, keep, dry, removed):
    if not os.path.isdir(base):
        return
    for name in sorted(os.listdir(base)):
        path = os.path.join(base, name)
        if os.path.isdir(path) and name not in keep:
            remove(path, dry, removed)

def rewrite_grandprix(data, dry, removed):
    gp_dir = os.path.join(data, "grandprix")
    if not os.path.isdir(gp_dir):
        if not dry:
            os.makedirs(gp_dir)
        else:
            print("grandprix/: pasta ausente (dry-run)")
            return
    for name in sorted(os.listdir(gp_dir)):
        if name.endswith(".grandprix"):
            remove(os.path.join(gp_dir, name), dry, removed)
    tracks = "\n".join(
        f'    <track id="{t}" laps="3" reverse="false" />' for t in KEEP_TRACKS)
    content = ('<supertuxkart_grand_prix name="Copa da Família">\n\n'
               f"{tracks}\n \n</supertuxkart_grand_prix>\n")
    if not dry:
        with open(os.path.join(gp_dir, GP_ID + ".grandprix"), "w",
                  encoding="utf-8") as f:
            f.write(content)
    print(f"grandprix reescrito: {GP_ID} ({len(KEEP_TRACKS)} pistas)")

def challenge_problem(text):
    """None se o challenge pode ficar; senão o motivo da remoção."""
    track_refs = re.findall(r'<track\s+id="([^"]+)"', text)
    gp_refs = re.findall(r'<grandprix\s+id="([^"]+)"', text)
    # <unlock kart="..."/> / <unlock difficulty="..."/> (não unlock_list)
    unlocks = re.findall(r'<unlock\s+([^>]*?)/?>', text)
    unlock_karts = [k for attrs in unlocks
                    for k in re.findall(r'kart="([^"]+)"', attrs)]
    pruned_unlock = [k for k in unlock_karts if k not in KEEP_KARTS]
    if pruned_unlock:
        return f"desbloqueia kart podado: {', '.join(pruned_unlock)}"
    if unlocks:
        # Exige troféus do modo história (inexistente aqui): inalcançável.
        return "challenge de desbloqueio (troféus do modo história)"
    if not track_refs and not gp_refs:
        return "sem referência a pista/copa mantida"
    bad_tracks = [t for t in track_refs if t not in KEEP_TRACKS]
    if bad_tracks:
        return f"pista podada: {', '.join(bad_tracks)}"
    bad_gps = [g for g in gp_refs if g != GP_ID]
    if bad_gps:
        return f"copa podada: {', '.join(bad_gps)}"
    return None

def prune_challenges(data, dry, removed):
    ch_dir = os.path.join(data, "challenges")
    if not os.path.isdir(ch_dir):
        print("challenges/: pasta ausente, nada a podar")
        return
    kept = []
    for name in sorted(os.listdir(ch_dir)):
        if not name.endswith(".challenge"):
            continue
        path = os.path.join(ch_dir, name)
        text = open(path, encoding="utf-8", errors="ignore").read()
        problem = challenge_problem(text)
        if problem is None:
            kept.append(name)
        else:
            print(f"  challenge removido: {name} ({problem})")
            remove(path, dry, removed)
    print(f"challenges mantidos: {len(kept)} {kept}")

def family_karts_in_main_group(data, dry):
    """Família no grupo principal ("standard", junto dos clássicos),
    não escondida só na aba Add-Ons, E na aba própria "familia"
    (destaque). Combos ganham também "piloto-<id>", que é o filtro
    da fase 2 da seleção piloto→kart. A aba "All" já vem primeiro e
    o kart padrão é a Lunna (patch de menu), isto é o reforço."""
    grupos = {kart: "standard familia" for kart in FAMILY_KARTS}
    for combo in FAMILY_COMBOS:
        grupos[combo] = f"standard familia piloto-{combo.split('_')[0]}"
    for kart, grupo in grupos.items():
        xml = os.path.join(data, "karts", kart, "kart.xml")
        if not os.path.isfile(xml):
            continue
        text = open(xml, encoding="utf-8", errors="ignore").read()
        # kart.xml gerado tem espaços antes do '=' (groups   = "...")
        new, n = re.subn(r'groups\s*=\s*"[^"]*"', f'groups="{grupo}"',
                         text, count=1)
        if n == 0:
            print(f"  aviso: {kart}/kart.xml sem atributo groups; mantido")
        elif new != text:
            print(f"  {kart}: groups -> {grupo}")
            if not dry:
                open(xml, "w", encoding="utf-8").write(new)

def keep_music(name):
    stem = os.path.splitext(name)[0].lower()
    return stem in KEEP_MUSIC or any(h in name.lower()
                                     for h in KEEP_MUSIC_HINTS)

def prune_replay(data, dry, removed):
    """Apaga os *.replay (15 MiB, inúteis no navegador) mas MANTÉM a
    pasta replay/ com um placeholder. O motor exige o diretório:
    FileManager::discoverPaths() chama Log::fatal "Not all assets
    found - aborting." se qualquer diretório de asset faltar — foi
    isso que deixou o jogo publicado em tela escura (2026-12-12).
    Pasta vazia não entra no file_packager, daí o LEIA-ME.txt."""
    replay = os.path.join(data, "replay")
    if not os.path.isdir(replay):
        if not dry:
            os.makedirs(replay)
        print("replay/: pasta ausente na origem; será criada com placeholder")
    else:
        for name in sorted(os.listdir(replay)):
            if name.endswith(".replay"):
                remove(os.path.join(replay, name), dry, removed)
    placeholder = os.path.join(replay, "LEIA-ME.txt")
    if not dry:
        with open(placeholder, "w", encoding="utf-8") as f:
            f.write("Pasta mantida de propósito: o motor do jogo exige "
                    "que o diretório replay/ exista para abrir, mesmo "
                    "sem nenhum arquivo .replay dentro. Não apague.\n")
    print("replay/: *.replay podados, pasta mantida com LEIA-ME.txt")

def prune_previews(data, dry, removed):
    """Prévias de gerador (previa-*.png) nunca entram no pacote."""
    for root, _, files in os.walk(data):
        for name in files:
            if name.startswith("previa-") and name.endswith(".png"):
                remove(os.path.join(root, name), dry, removed)

def verify(data):
    """Asserts de conteúdo da poda: falha alto, nunca pacote quebrado."""
    errors = []
    for track in KEEP_TRACKS:
        if not os.path.isdir(os.path.join(data, "tracks", track)):
            errors.append(f"pista mantida ausente: tracks/{track}")
    tracks_dir = os.path.join(data, "tracks")
    if os.path.isdir(tracks_dir):
        extra = sorted(set(os.listdir(tracks_dir)) - set(KEEP_TRACKS))
        # só pastas contam (arquivos soltos do zip não são pistas)
        extra = [e for e in extra
                 if os.path.isdir(os.path.join(tracks_dir, e))]
        if extra:
            errors.append(f"pistas não podadas sobraram: {extra}")
    for kart in ["lunna"] + CLASSIC_KARTS:
        if not os.path.isfile(os.path.join(data, "karts", kart, "kart.xml")):
            errors.append(f"kart essencial ausente: karts/{kart}/kart.xml")
    karts_dir = os.path.join(data, "karts")
    if os.path.isdir(karts_dir):
        extra = [e for e in sorted(set(os.listdir(karts_dir)) - KEEP_KARTS)
                 if os.path.isdir(os.path.join(karts_dir, e))]
        if extra:
            errors.append(f"karts não podados sobraram: {extra}")
        # Combo parcial é pior que combo nenhum: a fase 2 da seleção
        # mostraria buraco. Ou os 20 combos + 5 próprios, ou nenhum.
        presentes = [c for c in FAMILY_COMBOS
                     if os.path.isfile(os.path.join(
                         karts_dir, c, "kart.xml"))]
        if presentes and len(presentes) != len(FAMILY_COMBOS):
            faltando = [c for c in FAMILY_COMBOS if c not in presentes]
            errors.append(f"combos piloto×kart incompletos: "
                          f"{len(presentes)}/20, faltam {faltando}")
    gp = os.path.join(data, "grandprix", GP_ID + ".grandprix")
    if not os.path.isfile(gp):
        errors.append(f"Copa da Família ausente: grandprix/{GP_ID}.grandprix")
    ch_dir = os.path.join(data, "challenges")
    if os.path.isdir(ch_dir):
        for name in sorted(os.listdir(ch_dir)):
            if name.endswith(".challenge"):
                text = open(os.path.join(ch_dir, name),
                            encoding="utf-8", errors="ignore").read()
                problem = challenge_problem(text)
                if problem:
                    errors.append(f"challenge inválido sobrou: {name} ({problem})")
    # replay/ TEM que existir (o motor aborta sem o diretório), mas
    # sem nenhum *.replay dentro e com o placeholder que faz a pasta
    # entrar no file_packager.
    replay = os.path.join(data, "replay")
    if not os.path.isdir(replay):
        errors.append("replay/ ausente: o motor aborta sem esse diretório")
    else:
        leftovers = [n for n in sorted(os.listdir(replay))
                     if n.endswith(".replay")]
        if leftovers:
            errors.append(f"*.replay não podados sobraram: {leftovers}")
        if not os.path.isfile(os.path.join(replay, "LEIA-ME.txt")):
            errors.append("replay/LEIA-ME.txt ausente: pasta vazia não "
                          "entra no pacote e o motor aborta")
    music = os.path.join(data, "music")
    if not os.path.isdir(music):
        errors.append("music/ ausente")
    else:
        stems = {os.path.splitext(n)[0].lower()
                 for n in os.listdir(music)}
        missing = sorted(KEEP_MUSIC - stems)
        if missing:
            errors.append(f"músicas essenciais ausentes: {missing}")
    po = os.path.join(data, "po")
    if os.path.isdir(po):
        extra = [n for n in sorted(os.listdir(po))
                 if os.path.splitext(n)[0] not in KEEP_LANGS]
        if extra:
            errors.append(f"traduções não podadas sobraram: {extra}")
        if not os.path.isfile(os.path.join(po, "pt_BR.po")):
            errors.append("tradução pt_BR.po ausente")
    for root, _, files in os.walk(data):
        for name in files:
            if name.startswith("previa-") and name.endswith(".png"):
                errors.append(f"prévia no pacote: {os.path.join(root, name)}")
    if errors:
        for e in errors:
            print(f"ERRO poda: {e}", file=sys.stderr)
        sys.exit(1)
    print("asserts da poda: ok (pistas, karts, copa, challenges, "
          "replay/, músicas, pt_BR)")

def main():
    if len(sys.argv) < 2 or not os.path.isdir(sys.argv[1]):
        sys.exit("uso: trim_assets.py <pasta-data-staged> [--dry-run]")
    data = sys.argv[1]
    dry = "--dry-run" in sys.argv
    before = size(data)
    removed = []
    prune_dir(os.path.join(data, "tracks"), set(KEEP_TRACKS), dry, removed)
    prune_dir(os.path.join(data, "karts"), KEEP_KARTS, dry, removed)
    prune_dir(os.path.join(data, "skins"), KEEP_SKINS, dry, removed)
    # músicas: lista explícita KEEP_MUSIC + hints restantes (ver topo)
    music = os.path.join(data, "music")
    if os.path.isdir(music):
        for name in sorted(os.listdir(music)):
            if not keep_music(name):
                remove(os.path.join(music, name), dry, removed)
    # traduções (arquivos .po); replay: só os *.replay, pasta fica
    po = os.path.join(data, "po")
    if os.path.isdir(po):
        for name in sorted(os.listdir(po)):
            if os.path.splitext(name)[0] not in KEEP_LANGS:
                remove(os.path.join(po, name), dry, removed)
    prune_replay(data, dry, removed)
    prune_previews(data, dry, removed)
    rewrite_grandprix(data, dry, removed)
    prune_challenges(data, dry, removed)
    family_karts_in_main_group(data, dry)
    saved = sum(s for _, s in removed)
    print(f"antes: {before/1048576:.1f} MiB | removido: {saved/1048576:.1f} MiB "
          f"| depois: {(before-saved)/1048576:.1f} MiB {'(dry-run)' if dry else ''}")
    for path, s in removed:
        print(f"  - {os.path.relpath(path, data)} ({s/1048576:.2f} MiB)")
    if not dry:
        verify(data)

if __name__ == "__main__":
    main()
