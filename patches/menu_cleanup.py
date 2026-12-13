#!/usr/bin/env python3
"""Menu limpo do Família Kart: só o que funciona no navegador podado.

Uso: python3 patches/menu_cleanup.py <upstream>

Por que patch no C++ e não overlay do main_menu.stkgui: o código da
tela dereferencia widgets pelo nome sem checar nulo (info_addons,
user-id, e "addons" em init() quando o gerenciador está carregando;
menu_bottomrow precisa de >= 3 filhos). Remover botões do .stkgui
arriscaria crash na abertura. Remover em loadedFromFile() é o padrão
que o próprio upstream usa (story sem overworld, botões de teste).

O que sai / muda, com a evidência no código do port fixado:
- História: overworld/introcutscene foram podados (o upstream já
  esconde o botão nesse caso; removemos explicitamente também).
- Online e Addons: sem relay/servidor nesta versão; internet fica
  desligada por padrão (m_internet_status=2), então nada de notícias
  ou download de addons tentando rede no navegador.
- Tutorial: TutorialUtils::startTutorial() carrega a pista
  "tutorial", podada. Incluir a pista custaria tamanho desconhecido
  do zip de assets; esconder é barato e seguro. Sai também o diálogo
  "quer jogar o tutorial?" da primeira abertura.
- Conquistas online (achievements) e editor de GP: dependem de conta
  online / conteúdo podado.
- Modos batalha, futebol e ghost: arenas foram podadas junto com as
  pistas e o replay/ foi removido; os itens saem da tela de modos.
  Ficam corrida normal, contra o relógio, siga-o-líder, caça aos
  ovos e lap trial, todos nas 5 pistas mantidas.
- Padrões da família: idioma pt_BR, kart padrão Lunna (pré-selecionada
  na tela de karts), última pista snowtuxpeak (o padrão olivermath
  foi podado) e unlock_everything=2 (nada trancado: sem modo
  história não há como desbloquear kart/dificuldade/modo).

Cada troca é ancorada por regex com contagem exata e falha alto se o
upstream mudar, para nunca aplicar pela metade em silêncio.
"""
import os
import re
import sys

def patch(path, changes):
    text = open(path, encoding="utf-8").read()
    for pattern, replacement, label in changes:
        text, n = re.subn(pattern, replacement, text, flags=re.DOTALL)
        if n != 1:
            sys.exit(f"âncora não encontrada ou ambígua em {path}: {label} "
                     f"(ocorrências: {n})")
        print(f"ok: {label}")
    open(path, "w", encoding="utf-8").write(text)

USER_CONFIG = [
    (r'StringUserConfigParam\("system", "language"',
     'StringUserConfigParam("pt_BR", "language"',
     "idioma padrão pt_BR"),
    (r'StringUserConfigParam\("tux", "kart"',
     'StringUserConfigParam("lunna", "kart"',
     "kart padrão Lunna"),
    (r'StringUserConfigParam\("olivermath", "last_track"',
     'StringUserConfigParam("snowtuxpeak", "last_track"',
     "última pista padrão snowtuxpeak (olivermath foi podada)"),
    (r'IntUserConfigParam\(0, "enable_internet"',
     'IntUserConfigParam(2, "enable_internet"',
     "internet desligada por padrão (sem online/addons/notícias)"),
    (r'IntUserConfigParam\(0, "unlock_everything"',
     'IntUserConfigParam(2, "unlock_everything"',
     "tudo desbloqueado (sem modo história para desbloquear)"),
]

MAIN_MENU = [
    # Esconde História/Online/Addons (linha de cima) e
    # Tutorial/Conquistas/Editor de GP (linha de baixo), logo após a
    # remoção dos botões de teste que o upstream já faz.
    (r'(rw->removeChildNamed\("test_outro"\);\s*\n#endif)',
     r'''\1

    // Familia Kart: sem historia (overworld podado), sem online/addons
    // (sem relay), sem tutorial (pista podada), sem conquistas online
    // nem editor de GP. Remover aqui, nao no .stkgui: init()/onUpdate()
    // dereferenciam widgets pelo nome.
    // ("story" o upstream ja remove sozinho sem overworld/intro.)
    rw_top->removeChildNamed("online");
    rw_top->removeChildNamed("addons");
    RibbonWidget* rw_bottom = getWidget<RibbonWidget>("menu_bottomrow");
    rw_bottom->removeChildNamed("startTutorial");
    rw_bottom->removeChildNamed("achievements");
    rw_bottom->removeChildNamed("gpEditor");''',
     "menu principal sem história/online/addons/tutorial/conquistas/editor"),
    # init() dereferencia "addons" sem checar nulo; com o botão
    # removido, getWidget pode devolver NULL.
    (r'(IconButtonWidget\* w = getWidget<IconButtonWidget>\("addons"\);\s*\n\s*)'
     r'w->setActive\(false\);\s*\n\s*w->resetAllBadges\(\);\s*\n\s*'
     r'w->setBadge\(LOADING_BADGE\);',
     r'\1if (w) { w->setActive(false); w->resetAllBadges(); '
     r'w->setBadge(LOADING_BADGE); }',
     "init() tolera botão addons removido"),
    # Sem diálogo de tutorial na primeira abertura (pista podada).
    (r'// Ask if user want to play tutorial when profile is newly created\s*\n\s*if \(player->getUseFrequency\(\) != 0\)\s*\n\s*return;',
     '// Familia Kart: sem dialogo de tutorial (pista podada).\n    return;',
     "sem diálogo de tutorial na primeira abertura"),
]

RACE_SETUP = [
    (r'w2->addItem\(\s*name4, IDENT_STRIKES,[^;]*\);',
     '// Familia Kart: batalha fora (arenas podadas).',
     "modo batalha escondido"),
    (r'w2->addItem\( name5, IDENT_SOCCER,[^;]*\);',
     '// Familia Kart: futebol fora (arenas podadas).',
     "modo futebol escondido"),
    (r'w2->addItem\( name6, IDENT_GHOST,[^;]*\);',
     '// Familia Kart: ghost fora (replay podado).',
     "modo ghost escondido"),
    # Config salva de build anterior pode apontar para modo escondido.
    (r'w2->setSelection\(IDENT_STRIKES, PLAYER_ID_GAME_MASTER, true\);',
     'w2->setSelection(IDENT_STD, PLAYER_ID_GAME_MASTER, true);',
     "modo salvo batalha -> corrida normal"),
    (r'w2->setSelection\(IDENT_SOCCER, PLAYER_ID_GAME_MASTER, true\);',
     'w2->setSelection(IDENT_STD, PLAYER_ID_GAME_MASTER, true);',
     "modo salvo futebol -> corrida normal"),
    (r'w2->setSelection\(IDENT_GHOST, PLAYER_ID_GAME_MASTER, true\);',
     'w2->setSelection(IDENT_STD, PLAYER_ID_GAME_MASTER, true);',
     "modo salvo ghost -> corrida normal"),
    (r'w2->setItemCountHint\(8\);',
     'w2->setItemCountHint(5);',
     "dica de itens dos modos: 8 -> 5"),
]

START_DIRECT = [
    # Mayra (2026-12-13): abrir ja na tela de escolher 1 jogador ou
    # mais de um (menu principal: Um jogador / Multijogador), sem
    # login. enforceCurrentPlayer() cria/usa o jogador local padrao
    # sem senha (addDefaultPlayer se nao houver nenhum) e o menu
    # principal entra direto, mesmo na primeira visita.
    (r'if\(PlayerManager::getCurrentPlayer\(\) && !\s*\n\s*'
     r'UserConfigParams::m_always_show_login_screen\)\s*\n\s*'
     r'\{\s*\n\s*MainMenuScreen::getInstance\(\)->push\(\);\s*\n\s*\}'
     r'\s*\n\s*else\s*\n\s*\{.*?RegisterScreen::getInstance\(\)->'
     r'setParent\(UserScreen::getInstance\(\)\);\s*\n\s*\}\s*\n\s*\}',
     'PlayerManager::get()->enforceCurrentPlayer();\n'
     '            MainMenuScreen::getInstance()->push();',
     "abre direto no menu Um jogador/Multijogador, sem login"),
]

def main():
    if len(sys.argv) != 2:
        sys.exit("uso: menu_cleanup.py <pasta-upstream>")
    root = sys.argv[1]
    patch(os.path.join(root, "src/config/user_config.hpp"), USER_CONFIG)
    patch(os.path.join(root, "src/states_screens/main_menu_screen.cpp"),
          MAIN_MENU)
    patch(os.path.join(root, "src/states_screens/race_setup_screen.cpp"),
          RACE_SETUP)
    patch(os.path.join(root, "src/main.cpp"), START_DIRECT)
    print("menu limpo aplicado em", root)

if __name__ == "__main__":
    main()
