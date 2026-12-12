# Família Kart 🏁 (no navegador)

Jogo de kart da família para abrir pelo link e jogar no navegador, sem
instalar nada. **Versão de teste:** hoje só a Lunna provisória e os
karts clássicos são jogáveis; os outros pilotos da família (Mayra,
Júnior, Thaylanna e Thaynna), a seleção piloto → carro e o Leonardo
final estão em produção (o Leonardo atual é provisório).

Baseado no [SuperTuxKart](https://supertuxkart.net/) (código aberto,
GPLv3), usando o port WebAssembly de
[MatiusRock1/stkwebassembly](https://github.com/MatiusRock1/stkwebassembly)
no commit exato
[a06981243a62ea1f134b14741a5b3aa7e83b9e78](https://github.com/MatiusRock1/stkwebassembly/tree/a06981243a62ea1f134b14741a5b3aa7e83b9e78).
**Sem afiliação com o projeto SuperTuxKart.** Os créditos originais estão
mantidos no jogo e nos arquivos de licença de cada asset.

## Como este repositório funciona

Aqui ficam só as **nossas modificações**. O build (GitHub Actions,
`.github/workflows/build-web.yml`):

1. Clona o port WebAssembly no commit fixado do port
   ([a06981243a62ea1f134b14741a5b3aa7e83b9e78](https://github.com/MatiusRock1/stkwebassembly/tree/a06981243a62ea1f134b14741a5b3aa7e83b9e78),
   que contém `wasm/`; o `BASE_COMMIT.txt` do port é o commit-base do
   stk-code oficial e **não** serve — o workflow tem trava que falha
   se `wasm/` não existir no clone).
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
   conteúdo que falham o build se algo essencial faltar. Build #4
   mediu 46,6 MiB (soma gzip do site) — a página avisa "cerca de
   47 MB" na primeira vez (Wi-Fi); depois fica guardado no aparelho
   e uma nova versão pode baixar de novo. O workflow falha se a soma
   gzip passar do teto configurável (`size_budget_mib`, inteiro
   positivo validado antes de compilar; padrão provisório: 70 MiB).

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

Código: GPLv3 (como o SuperTuxKart), texto completo em
[`COPYING`](COPYING) na raiz deste repositório (cópia do `COPYING` do
port/upstream). Assets do jogo: licenças próprias
de cada pasta (`licenses.txt`), em geral CC-BY-SA. Exceção:
`overlay/wasm/browser/coi-serviceworker.js` é do projeto
[coi-serviceworker](https://github.com/gzuidhof/coi-serviceworker)
(MIT, licença e atribuição no próprio arquivo), vendorizado para o
GitHub Pages conseguir os headers COOP/COEP que as threads do motor
exigem. Este repositório contém as modificações; o código-fonte
completo da versão publicada é este repositório + o commit fixado do
port
([a06981243a62ea1f134b14741a5b3aa7e83b9e78](https://github.com/MatiusRock1/stkwebassembly/tree/a06981243a62ea1f134b14741a5b3aa7e83b9e78)),
linkado acima e na página do jogo.

## Estado

Build no Actions funcionando (build #4: site de 46,6 MiB gzip).
**Trava de publicação:** push na `main` só compila/testa e **não**
publica (push só de `docs/**`/`README.md` nem compila); publicar a
versão de teste no GitHub Pages
(https://majubox.github.io/familia-kart-web/) exige rodar o workflow
manualmente na `main` com `publish=true` — sequência completa,
validação e rollback em [`docs/PUBLICAR.md`](docs/PUBLICAR.md). A
página de teste leva `noindex` e selo de versão de teste. Este
repositório (`repo/`) é a fonte única das modificações — cópias
soltas fora dele são rascunho antigo. Pendentes: modelos finais dos
5 pilotos (image-to-3D com prévia aprovada), gato Leonardo final no
resgate (ganchos prontos no workflow/`package.sh`), seleção
piloto → kart e logo do menu.
