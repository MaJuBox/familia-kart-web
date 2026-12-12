#!/bin/sh
# Packages the browser build with its game data. Runs inside the
# stk-wasm:toolchain image after wasm/build.sh:
#
#   python wasm/scripts/fetch_assets.py <work>
#   docker run --rm -v "$PWD:/src" -v <work>:/work stk-wasm:toolchain sh wasm/package.sh
#
# fetch_assets.py downloads the files of wasm/assets.json: <work>/stk-assets.zip,
# the stk-assets-mobile release matching this code, and <work>/extra-assets/
# (same layout), assets that the code needs but are newer than that release,
# taken from the stk-assets SVN and copied over it.
# Output in <work>/web/:
#   supertuxkart.js, supertuxkart.wasm   the engine (from build-wasm/)
#   stk-data.js, stk-data.data           data/ + assets mounted at /stk/data
#   index.html, application.mjs          a standalone player (wasm/browser/)
#   coi-serviceworker.js                 COOP/COEP via service worker
#                                        (GitHub Pages não tem headers;
#                                        precisa ficar ao lado do index)
#
# Família Kart: depois do extra-assets (Lunna, gato Leonardo), o
# overlay-extra/ do repositório (se o workflow o preparou em
# $WORK/overlay-extra) é copiado sobre o stage, e a poda
# (trim_assets.py) é OBRIGATÓRIA: sem ela o pacote volta a ter
# centenas de MiB e o carregamento inicial quebra a promessa do jogo.
set -eu

WORK=${WORK:-/work}
ASSETS_ZIP=${ASSETS_ZIP:-$WORK/stk-assets.zip}
OUT=${OUT:-$WORK/web}
STAGE=/tmp/stk-stage

# Limpa o OUT antes de empacotar: sem isso, arquivo de uma versão
# anterior (ex.: um .data velho) sobrevive no site novo. Trava de
# segurança: OUT vazio, raiz ou pasta de trabalho/código nunca é
# apagado — nesses casos o empacotamento para com erro, sem rm.
case "$OUT" in
    ""|"/"|"//"|"."|".."|"/.")
        echo "ERRO: OUT='$OUT' é perigoso demais para limpar; abortando." >&2
        exit 1
        ;;
esac
if [ "$OUT" = "$WORK" ] || [ "$OUT" = "/src" ]; then
    echo "ERRO: OUT='$OUT' é a pasta de trabalho/código; abortando." >&2
    exit 1
fi
rm -rf "$OUT"
mkdir -p "$OUT"

rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -r /src/data "$STAGE/data"
python3 -I -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' \
    "$ASSETS_ZIP" "$STAGE/data"
EXTRA_ASSETS=${EXTRA_ASSETS:-$WORK/extra-assets}
if [ ! -d "$EXTRA_ASSETS/karts/lunna" ]; then
    echo "ERRO: $EXTRA_ASSETS/karts/lunna ausente." >&2
    echo "Gere a Lunna antes (tools/build_lunna.py) — sem ela não há pacote." >&2
    exit 1
fi
cp -r "$EXTRA_ASSETS"/. "$STAGE/data/"
# Gancho do Construtor 2 (tolerante à ausência): overlay-extra/ entra
# por cima do stage de dados, antes da poda e do empacotamento.
OVERLAY_EXTRA=${OVERLAY_EXTRA:-$WORK/overlay-extra}
if [ -d "$OVERLAY_EXTRA" ]; then
    echo "aplicando overlay-extra de $OVERLAY_EXTRA"
    cp -r "$OVERLAY_EXTRA"/. "$STAGE/data/"
fi
# Desktop-only files the game never reads in the browser.
rm -rf "$STAGE/data/supertuxkart.icns" "$STAGE/data/supertuxkart_"*.png \
       "$STAGE/data/supertuxkart.desktop" "$STAGE/data/net.supertuxkart.SuperTuxKart.metainfo.xml" \
       "$STAGE/data/SuperTuxKart-Info"*.plist "$STAGE/data/optimize_data.sh"

# Família Kart: trim tracks/karts/music/translations and rewrite the
# grand prix + challenges to only reference kept content, so the first
# download stays small (~45 MiB target). See trim_assets.py.
# Poda obrigatória: falhar alto em vez de empacotar tudo em silêncio.
if [ ! -f /src/trim_assets.py ]; then
    echo "ERRO: /src/trim_assets.py ausente; poda é obrigatória." >&2
    echo "Confira se o overlay (overlay/. -> upstream/) foi aplicado." >&2
    exit 1
fi
python3 /src/trim_assets.py "$STAGE/data"

# Asserts de conteúdo pós-poda (o trim_assets.py já confere os dele;
# estes são a trava final antes do file_packager).
for track in snowtuxpeak sandtrack hacienda scotland lighthouse; do
    test -d "$STAGE/data/tracks/$track" || {
        echo "ERRO: pista mantida ausente no stage: $track" >&2; exit 1; }
done
test -f "$STAGE/data/karts/lunna/kart.xml" || {
    echo "ERRO: karts/lunna/kart.xml ausente no stage" >&2; exit 1; }
test -f "$STAGE/data/grandprix/1_familia.grandprix" || {
    echo "ERRO: Copa da Família ausente no stage" >&2; exit 1; }
# replay/ TEM que existir no pacote (o motor aborta com "Not all
# assets found" sem o diretório), mas sem nenhum *.replay: só o
# placeholder que faz a pasta entrar no file_packager.
test -f "$STAGE/data/replay/LEIA-ME.txt" || {
    echo "ERRO: replay/LEIA-ME.txt ausente no stage (motor aborta sem replay/)" >&2; exit 1; }
if find "$STAGE/data/replay" -name '*.replay' | grep -q .; then
    echo "ERRO: arquivo *.replay sobrou no stage" >&2
    exit 1
fi
if find "$STAGE/data" -name 'previa-*.png' | grep -q .; then
    echo "ERRO: prévia (previa-*.png) dentro do stage" >&2
    exit 1
fi
if ls "$STAGE/data/challenges"/unlock_*.challenge >/dev/null 2>&1; then
    echo "ERRO: challenge de desbloqueio sobrou no stage" >&2
    exit 1
fi

# --use-preload-cache keeps the package in IndexedDB, so later starts skip
# the download.
python3 /emsdk/upstream/emscripten/tools/file_packager.py "$OUT/stk-data.data" \
    --preload "$STAGE/data@/stk/data" \
    --js-output="$OUT/stk-data.js" \
    --use-preload-cache --no-node

cp /src/build-wasm/supertuxkart.js /src/build-wasm/supertuxkart.wasm "$OUT/"
# coi-serviceworker.js vai junto: sem ele o GitHub Pages (sem headers
# COOP/COEP) não isola a página e as threads do motor não abrem.
# set -eu: se o overlay não trouxer o arquivo, o empacotamento falha.
cp /src/wasm/browser/index.html /src/wasm/browser/application.mjs \
   /src/wasm/browser/coi-serviceworker.js "$OUT/"
ls -la "$OUT"
