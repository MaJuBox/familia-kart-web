# Pilotos/carros-imagem — implementação (2026-12-12)

Mayra rejeitou IA gerando 3D ("não quero ia 3d ta ficando rum") e
aprovou o caminho das imagens dela: "se no jogo ficar 100% assim
fica bom" (simulações `simulacao-thaylanna-corrida.png` e
`simulacao-selecao-em-pe.png`). Regras: seleção = piloto **em pé**;
corrida = sentado, vista certa por ângulo; depois escolher carro;
Leonardo gato branco adulto de avião; sem travar.

## Rota escolhida: planos cruzados no SPM (sem patch C++)

Avaliação das opções:

- **A. Patch C++ billboard** (sprite sempre de frente para a câmera,
  trocando a vista por ângulo): fidelidade máxima, mas exige mexer
  no render do kart (`KartModel`/nó do piloto separado), compilar
  às cegas contra o port fixado e iterar por builds do GitHub.
  Risco alto de quebrar o build; fica como fase 2 se os planos
  cruzados não convencerem no jogo.
- **B. Planos cruzados texturizados no SPM** ✅ implementada:
  piloto sentado = 4 planos verticais (0/45/90/135°), cada lado com
  a vista da folha (frente, 3/4, perfil, costas), material
  `alphatest` (`materials.xml` da pasta do kart). Largura do plano =
  altura × aspecto real da vista recortada (rosto sem distorção).
  De trás (câmera principal) aparece a vista de costas nítida; nas
  curvas, perfil/3/4; olhando para trás ou para outro jogador, a
  frente. Kart = 2 planos cruzados (frente/costas + laterais) +
  caixa de carroceria/banco + 4 rodas 3D que giram/esterçam.
  Custo: 48 triângulos por combo — desempenho sobra.
- **C. Prisma de 8 facetas**: descartado, comprime cada vista numa
  faceta estreita e distorce o rosto.

Limitação honesta da B: em ângulos intermediários (~22°) dois
planos aparecem ao mesmo tempo (fantasma leve, estilo Mario Kart
64). O depth buffer do motor ordena por pixel, melhor que a prévia
local. Se incomodar no teste, a fase 2 é a opção A.

## O que foi gerado

`tools/build_sprite_karts.py`:

- `--preparar --folhas PASTA [--em-pe pid=folha]`: recorta as 6
  vistas de cada folha (fundo branco removido por componente
  conexo; branco interno de roupa/pelo preservado), monta atlas
  quantizados (piloto 864×960, kart 1152×768) e grava
  `assets-src/*.png.b64` + `*.json` (texto, sem binário no git;
  total ~2,3 MiB em b64). Rodar localmente quando chegar folha
  nova (~1 min).
- `--gerar DESTINO`: decodifica os atlas e gera 25 pastas de kart
  (5 pilotos no próprio carro + 20 combos piloto×carro, grupos
  `standard familia piloto-<id>`), 8,3 MiB crus no total. Roda no
  workflow (substitui o `build_lunna.py` provisório).
- `--self-test`: gera a Thaylanna e relê o SPM.

Todos os 5 pilotos e 5 carros já entram (folhas sentadas completas).
Ícone do kart = piloto em pé quando houver folha em pé (hoje só a
Lunna), senão frente sentado.

## Seleção piloto em pé → carro

Na página (`overlay/wasm/browser/index.html`): passo 1 piloto
(Lunna em pé com a imagem dela; os outros com emoji até chegarem as
folhas/vídeos em pé), passo 2 carro, qualquer combinação. A escolha
fica em `localStorage` e o `application.mjs` passa
`--kart=<combo>` ao motor, que pré-seleciona esse combo na tela de
karts do jogo (dá para trocar lá dentro também). A tela de seleção
interna do STK continua mostrando o combo sentado girando — piloto
em pé lá dentro exigiria patch C++ (fase 2, junto do billboard).

## Leonardo

A folha atual do avião tem layout diferente (vistas laterais
repetidas, sem frente/costas limpas) e o referee exige buffer com
textura `traffic_light.png` para o semáforo. Por enquanto fica o
Leonardo procedural do `build_leonardo.py`. Quando vier folha/vídeo
em 6 vistas no padrão dos pilotos, `gerar_leonardo()` no
`build_sprite_karts.py` é o esqueleto sprite (falta ligar o
semáforo e o `referee.xml`).

## Análise pré-upload (regra da Mayra) — conferir

1. `assets-src/` são 12 atlas b64 + json (~2,3 MiB de texto):
   conferir se o push por texto aceita; senão, subir em lotes.
2. Workflow: passo novo gera 25 pastas e falha se não forem 25;
   `build_lunna.py` não roda mais (Lunna vem do sprite).
3. `trim_assets.py`: combos agora são 20 (`<piloto>_<carro>`,
   próprio carro = pasta `<piloto>`); asserts atualizados.
4. `materials.xml` com `shader="alphatest"` por pasta — conferir
   no primeiro build se o corte de alpha e o brilho (normais dos
   planos) ficam bons; alternativa se escurecer: testar
   `shader="unlit"` mantendo alpha (não confirmado no motor).
5. Texturas resolvem ao lado do SPM (atlas copiado em cada pasta;
   duplicação já contada nos 8,3 MiB).
6. Página: seleção grava `fk-piloto`/`fk-carro`; combo inválido cai
   para Lunna. Conferir `--kart=` pré-selecionando no menu.
7. Tamanho: pacote anterior ~51 MiB gzip + ~8 MiB dos combos =
   ~59 MiB, abaixo do teto de 70 MiB do workflow.
8. Validar no navegador (menu + corrida, costas/perfil/frente,
   controle/TV) antes de pedir teste à Mayra; publicar só manual
   com `publish=true`.
