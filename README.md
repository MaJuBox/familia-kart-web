# Família Kart 🏁 (no navegador)

Jogo de kart da família para abrir pelo link e jogar no navegador, sem
instalar nada. Pilotos: Lunna, Mayra, Júnior, Thaylanna e Thaynna.

Baseado no [SuperTuxKart](https://supertuxkart.net/) (código aberto,
GPLv3), usando o port WebAssembly de
[MatiusRock1/stkwebassembly](https://github.com/MatiusRock1/stkwebassembly).
**Sem afiliação com o projeto SuperTuxKart.** Os créditos originais estão
mantidos no jogo e nos arquivos de licença de cada asset.

## Como este repositório funciona

Aqui ficam só as **nossas modificações**. O build (GitHub Actions,
`.github/workflows/build-web.yml`):

1. Clona o port WebAssembly no commit fixado do port
   (`a0698124…`, que contém `wasm/`; o `BASE_COMMIT.txt` do port é o
   commit-base do stk-code oficial e **não** serve — o workflow tem
   trava que falha se `wasm/` não existir no clone).
2. Aplica `overlay/` (página em pt-BR "Família Kart", assets LQ,
   `package.sh` com poda obrigatória), `patches/perf_defaults.py` e
   `patches/menu_cleanup.py` (menu só com o que funciona: sem
   história/online/addons/tutorial/batalha/futebol/ghost; idioma
   pt-BR, Lunna como kart padrão e tudo desbloqueado).
3. Compila o motor para WebAssembly (Release/-O3, Emscripten fixado
   pelo port, via Docker).
4. Baixa os assets oficiais **low-quality** (texturas 256px) do
   `stk-assets-mobile` 1.5, com SHA-256 conferido
   (`overlay/wasm/assets.json`).
5. Gera a Lunna de teste com `tools/build_lunna.py --no-preview`
   (nenhum binário `.spm`/`.png` fica no git e nenhuma prévia entra
   no pacote; o modelo final virá de image-to-3D aprovado pela
   Mayra). Ganchos tolerantes à ausência para o gato Leonardo:
   `tools/build_leonardo.py`, se existir, roda gerando o modelo em
   `work/extra-assets/models/`; `overlay-extra/`, se existir, é
   copiado pelo `package.sh` sobre o stage de dados (depois do
   extra-assets, antes da poda/empacotamento).
6. Poda o conteúdo com `overlay/trim_assets.py`: 5 pistas, karts da
   família (grupo principal) + 4 clássicos, poucas músicas,
   pt-BR+en, uma skin, "Copa da Família" só com as pistas mantidas
   e nenhum challenge de desbloqueio (nada trancado), com asserts de
   conteúdo que falham o build se algo essencial faltar. Meta:
   ~45 MiB na primeira abertura (depois fica em cache no navegador);
   o workflow falha se a soma gzip do site passar do teto
   configurável (padrão provisório: 70 MiB).

## Desempenho ("não travar")

Padrões leves na primeira abertura (dá para subir nas opções do jogo),
aplicados por `patches/perf_defaults.py`:

- Partículas: só as importantes · Geometria do cenário: nível 1
- Filtro anisotrópico 2 · Texturas HD desligadas (assets já são LQ)
- Luzes dinâmicas desligadas
- Já vêm desligados do original e continuam: sombras, SSAO, MLAA,
  motion blur, glow, bloom, depth of field, speed streaks
- Página: canvas 1280×720 e `devicePixelRatio` limitado a 1.5 no
  celular (`overlay/wasm/browser/application.mjs`)

Funciona em PC e Android com Chrome/Firefox. **Não funciona em
iPhone/iPad/Safari** (limitação do motor do Safari).

## Licenças

Código: GPLv3 (como o SuperTuxKart). Assets do jogo: licenças próprias
de cada pasta (`licenses.txt`), em geral CC-BY-SA. Este repositório
contém as modificações; o código-fonte completo da versão publicada é
este repositório + o commit fixado do port, linkado acima e na página
do jogo.

## Estado

Fase 2: primeiro build no Actions e medição real do tamanho inicial
(ainda não rodado; build WASM não roda na VM local). Este
repositório (`repo/`) é a fonte única das modificações — cópias
soltas fora dele são rascunho antigo. Pendentes: modelos finais dos
5 pilotos (image-to-3D com prévia aprovada), gato Leonardo no
resgate (ganchos prontos no workflow/`package.sh`), seleção
piloto → kart, logo do menu e publicação do link (hospedagem a
decidir: GitHub Pages ou Cloudflare Pages — ver `docs/PLAN.md`).
