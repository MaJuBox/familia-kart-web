# Pilotos 3D no kart padrão do jogo (2026-12-12, noite)

Ordem da Mayra: "já troca os que tem e deixa os carrinhos do jogo
mesmo sem ser os nossos por enquanto". Os pilotos-imagem de planos
cruzados (docs/PILOTOS-IMAGEM.md) ficaram ruins no jogo; os modelos
3D que ela gerou no MakerWorld Aimia (Tripo H3.5, textura 4K,
sentados dirigindo) entram agora, e os carros da família entram
amanhã quando ela gerar os modelos.

## Estado

- **Lunna, Mayra, Júnior, Thaylanna**: piloto 3D MakerWorld.
- **Thaynna**: modelo ainda não chegou (ela está gerando); continua
  o piloto-imagem corrigido (planos cruzados com flip_v) sobre a
  mesma carroceria padrão. Quando o GLB chegar:
  `build_pilotos3d.py --preparar <pasta-dos-modelos>` e o gerar
  passa a usar o 3D dela sozinho, sem mudar código.
- **Leonardo**: procedural (`build_leonardo.py`), inalterado.
- **Carros da família**: fora por enquanto. Saíram os 25 combos
  piloto×carro, a etapa "escolha o carro" da página e o
  `--kart=<piloto>_<carro>`; agora é `--kart=<piloto>`.

## Como funciona (`tools/build_pilotos3d.py`)

- `--preparar PASTA` (local): para cada `<pid>-makerworld.glb`
  (~140 MB, fora do git), simplifica com
  `npx @gltf-transform/cli simplify --ratio 0.005 --error 0.02`
  (preserva UV; a decimação por grade do glb_to_spm destruía o
  rosto) e converte com `glb_to_spm.py --tipo piloto --tris 0
  --textura 512` (origem no quadril, altura 1,00 m). Grava
  `assets-src/piloto3d-<pid>.spm.b64` + `.png.b64` + `.json`
  (texto, sem binário no git).
- `--gerar DESTINO --assets-zip work/stk-assets.zip` (workflow):
  extrai a carroceria padrão do kart do **Tux** do zip oficial de
  assets LQ (o mesmo que o workflow já baixa com sha256 conferido)
  e monta as 5 pastas de piloto.
  - O modelo do Tux é SPM **animado** (SPMA, com ossos). A
    carroceria+volante são os vértices dos ossos `Car`/`Steer`
    (3.176 tris); o piloto original (Body/Head/Arm*/Leg*/Hand*/
    Feet*, 1.450 tris) é descartado. O leitor de SPMA está no
    próprio gerador, conferido contra `sp_mesh_loader.cpp` +
    `ge_animation.hpp` do motor; as posições gravadas já são a
    pose reta.
  - Rodas (SPM + posições do kart.xml), faróis, nitro, texturas
    com gloss, sombra e licenças vêm do próprio Tux. Resultado é
    SPM estático comum: sem animação de piloto (o 3D já vem
    sentado; perde-se o balanço de curva/vitória).
  - Encaixe: piloto escala 0,90, quadril em (0, -0,05, 0,28)
    (autoria: x direita, y frente, z cima) — cabeça a ~0,85 m,
    mãos perto do volante. Ajuste por piloto em `PILOT_FIT`.
  - Ícone = piloto em pé quando houver folha (hoje só Lunna),
    senão frente sentado (reaproveita `build_sprite_karts`).

## Tamanhos medidos (2026-12-12)

| Piloto | Tris piloto | Pasta gzip |
|---|---:|---:|
| Lunna | 48.758 | 1,54 MiB |
| Thaylanna | 33.046 | 1,22 MiB |
| Mayra | 24.964 | 0,89 MiB |
| Júnior | 24.056 | 0,83 MiB |
| Thaynna (imagem) | 16 (planos) | 0,30 MiB |
| **Total 5 pastas** | | **4,78 MiB gzip** |

Antes eram ~8 MiB gzip dos 25 combos imagem; pacote publicado
estava em ~58,9 MiB gzip (teto 70). Push novo: 12 arquivos
`piloto3d-*` em assets-src, ~6,7 MiB de texto b64 (maior:
`piloto3d-lunna.spm.b64`, ~2,0 MiB) — subir em lotes se o push por
texto reclamar. Os atlas `kart-*.png.b64` antigos continuam no
repo sem uso (push por texto não apaga arquivo; limpar depois).

## O que mudou

- `tools/build_pilotos3d.py` (novo) + `assets-src/piloto3d-*` (12).
- `.github/workflows/build-web.yml`: passo gera 5 pastas com
  `--assets-zip work/stk-assets.zip` (falha se não forem 5);
  `build_sprite_karts.py` não roda mais no workflow (continua no
  repo: ícone, piloto-imagem da Thaynna e folhas em pé).
- `overlay/trim_assets.py`: sem combos; asserts exigem as 5
  pastas da família + 4 clássicos AI; pasta de combo antiga é
  podada. Replay placeholder e coi-serviceworker intactos.
- `overlay/wasm/browser/index.html`: seleção só do piloto (em
  pé), sem etapa de carro; texto avisa que o carrinho é o padrão
  do jogo por enquanto.
- `overlay/wasm/browser/application.mjs`: `--kart=<piloto>`.

## Testado localmente

- `--preparar` nos 4 GLBs (números batem com as prévias já
  aprovadas), `--gerar` + `--self-test` com o zip oficial
  (sha256 conferido): 5 pastas, SPM relido, sem `tux_body.png`.
- Prévias renderizadas frente/costas/lado dos 4 pilotos 3D no
  kart padrão: sentado no banco, mãos perto do volante, costas
  coerentes (`previa-<pid>-3d-kartpadrao.png` fora do repo).
  A Thaynna-imagem aparece invertida no render local por causa do
  flip_v que compensa a inversão do motor — no jogo é o
  comportamento corrigido do build #14.
- Trim simulado com karts/músicas reais do zip + stage mínimo:
  asserts ok, combo antigo podado, replay/LEIA-ME.txt mantido.

## Limitações / análise pré-upload

1. Encaixe conferido só em render local; validar no link
   (seleção + corrida, costas/lado) antes de pedir teste à Mayra.
2. Carroceria igual (vermelha do Tux) para todos; `rgb` do
   kart.xml vai na cor do piloto, mas o `colorization-factor`
   ficou 0.00 como no Tux — se quiser tingir por piloto, testar
   fator > 0 num build e olhar.
3. Sem animação de piloto e sem placa de nome atrás (o kart
   padrão não tem); nome aparece na grade/HUD pelo ícone.
4. Thaynna e Leonardo 3D e os 5 carros: plugar via `--preparar`
   quando os GLBs chegarem; carro 3D próprio vai exigir trocar a
   carroceria padrão pela malha do carro (rodas separadas).
5. Publicar só manual `publish=true`, como sempre.

## Correções 2026-12-12 (noite, prints da Mayra)

- **Textura pontilhada/manchada**: causas — teto
  `max_texture_size=512` do motor com HD desligado + atlas do
  Tripo fragmentado em ilhas minúsculas com fundo ruidoso
  (mipmap mistura cor errada). Correção: textura **1024 JPG q88
  com ilhas dilatadas** (`dilate_texture` em
  `tools/build_pilotos3d.py`: fora da cobertura UV recebe a cor
  da borda mais próxima) e teto de textura **1024** em
  `patches/perf_defaults.py` (cenário LQ 256px não muda).
  Assets viram `piloto3d-<pid>.jpg.b64` (os `.png.b64` saem).
  Texturas dos 5: 1,91 MiB gzip (PNG 512) → **~1,0 MiB** (JPG
  1024 dilatado); pastas dos 5: **4,57 MiB gzip** no total.
- **Cor da carroceria por piloto**: pixels vermelhos de
  `tuxkart.png`/`engine.png` recoloridos na geração para a cor
  de cada piloto (Lunna lilás, Mayra rosa, Júnior vinho,
  Thaylanna roxo, Thaynna rosa/creme), preservando
  luminosidade. Sem depender de colorization do motor.
- **Habilidades iguais e fortes** (`patches/kart_stats.py`,
  tipo `familia` em `data/kart_characteristics.xml`, aplicado
  no workflow): power *1.0 (950), max-speed *1.04 (26 m/s),
  mass *0.72 (252 kg), nitro engine-force *0.9/consumption
  *1.1, curva do medium. Todos os 5 com `type="familia"`.
- **Turbo secreto do Júnior** (`patches/junior_turbo.py`, patch
  C++ mínimo em `Kart::updateEnginePowerAndBrakes`): velocidade
  normal igual às outras; apertar acelerar (seta ↑) 5 vezes em
  janela curta ativa +4 m/s e força extra por ~60 s, renovável,
  **sem nada na tela**. Risco: compila às cegas (âncora exata +
  API pública existente; validar no build e jogando).

## Correção textura Júnior camuflada (build #31)

- Sintoma: Júnior preto/laranja/vermelho camuflado no jogo, mesmo
  com textura 1024 dilatada; render local limpo em qualquer mip
  (1024→128). Render local com **V invertido** reproduz o defeito
  exatamente (`previa-textura-junior-causa-png.png`): o motor
  amostra a textura **JPG** com V invertido em relação ao PNG
  (formato provado nos sprites/kart). UV fora de [0,1]: não
  (min 0, max 1); material/arquivo: conferidos; dilatação: ok.
- Correção: textura **PNG 1024 quantizado 256 cores** dilatada
  para os 5 (`piloto3d-<pid>.png.b64`, material
  `piloto3d-<pid>.png`), repreparada dos GLBs originais.
  Pastas dos 5: 4,57 → **6,05 MiB gzip** (pacote ~57,5 MiB,
  teto 70). Não voltar para JPG sem testar no jogo.

## Correção V (2026-12-13): motor amostra v=0 em cima

A camuflagem persistiu com PNG: não era formato. O motor STK
amostra linha = v*altura (v=0 em cima, igual ao glTF) e o
`glb_to_spm.py` invertia o v (`1-v`); o render local amostrando
`(1-v)` mascarava. Prova: `previa-junior-v-prova.png` (painel
row=v reproduz a camuflagem do jogo). Correção na origem: não
inverter no conversor + máscara de dilatação com row=v; assets
dos 5 pilotos e do Leonardo com v desinvertido no SPM. Render
amostrando como o jogo: `previa-v-corrigido-6.png`, todos limpos.
