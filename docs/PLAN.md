# Família Kart no navegador — plano (fase 1: pesquisa + preparação)

Data: 2026-12-12. Sem push, sem contas criadas. Fase 2 (GitHub/hospedagem)
só com aprovação da Mayra.

## Requisitos da Mayra
1. Abrir o link e jogar — ninguém baixa/instala nada manualmente.
   Carregamento inicial mínimo é prioridade máxima.
2. Personagens da família: Lunna, Mayra, Júnior, Thaylanna, Thaynna.
3. Gato Leonardo resgatando (não o pássaro do STK). VIÁVEL, esforço S:
   o "referee" é modelo+XML configurável (data/models/referee.xml);
   overlay extra-assets/models/ com leonardo.spm estático + referee.xml,
   zero código C++. Gato aparece também na largada. Ressalvas: incluir
   buffer com textura traffic_light.png p/ manter semáforo; gato rígido
   (sem bater asa) na v1; animação SPMA não recomendada agora.
4. Escolha em duas etapas: piloto, depois kart; qualquer combinação.
   Runtime completo = L (5–10 dias). RECOMENDADO v1: pré-composição
   offline 5×5=25 pastas geradas por script + patch pequeno na tela de
   seleção (2 fases via grupos) = S-M (1–3 dias), qualidade visual igual.
   Custo: ~25–35 MB de combos antes de compressão (modelos image-to-3D
   decimados devem reduzir). Gerar piloto/kart SEPARADOS desde já, com
   âncora de assento padronizada — destrava os dois caminhos.
5. Pilotos "bem parecido ou o mesmo piloto do meu, nada de desenhos
   feios de blocos": modelos finais via image-to-3D (Meshy ou similar)
   a partir das imagens dela. O kart procedural da Lunna é só teste de
   pipeline/encaixe. Prévia para aprovação dela antes de entrar no jogo.

## Port escolhido
**MatiusRock1/stkwebassembly** (código) + estratégia de assets enxutos do
ading2210. Motivos: base atual (pós-1.5.1), WebGL2, build reproduzível
(Docker emscripten/emsdk:4.0.10 fixado), touch/gamepad. ading2210 está
parado desde 2025-02, SDK não fixado, GLES2 — reaproveitar só as ideias
(assets LQ, subconjunto de pistas/karts, pedaços <25 MiB, _headers).
Riscos aceitos: repo jovem (3 commits), sem CI WASM, Safari/iOS não roda
(pede Chrome/Firefox/Android), pacote de dados ingênuo (333 MB) que nós
vamos substituir pela poda.

## Tamanho inicial (no fio, primeira visita; depois cache IndexedDB ≈ 0)
- Ports atuais: ~125 MiB (ading low) a ~350 MB (SourceQuest).
- **Mínimo ~32 MiB** (3 pistas, família, música mínima).
- **Equilibrado ~45 MiB** (5 pistas leves: snowtuxpeak, sandtrack,
  hacienda, scotland, lighthouse; família + 4 AI clássicos; música).
- **Seguro ~56 MiB** (sem poda fina de textures/library) — ponto de
  partida recomendado; descer com teste.
- Motor WASM: só ~4,6 MiB no fio (brotli). O peso é asset, não motor.
- Lazy loading por pista: não vale agora (economia 2–4 MiB, custo alto);
  fase 2 se o catálogo crescer.
- Tempo: ~45 MiB ≈ 4–8 s em banda larga doméstica; ~1% de plano móvel
  de 5 GB. Avisar "Wi-Fi na primeira vez" na página.
Detalhes e fontes: research/REPORT.md + análise de tamanhos (handoff).

## O que já está montado localmente
- `stkwebassembly/` — cópia de trabalho do port (sparse: wasm/, data/,
  docs/, .github/). Página `wasm/browser/index.html` renomeada para
  Família Kart (pt-BR, botão Jogar, créditos GPL/sem afiliação).
- `extra-assets/karts/lunna/` — Lunna injetada pelo overlay que o
  `wasm/package.sh` copia sobre o data/ (kart version 3; STK aceita 2–3).
  Pastas de kart são trocáveis: modelo final image-to-3D entra no lugar.
- `trim_assets.py` — poda pistas/karts/músicas/traduções/replay.
  Dry-run no data/ local: 55,6 → 25,6 MiB crus.
- `build-web.yml` — workflow GitHub Actions pronto para a fase 2
  (toolchain Docker → build → assets LQ → poda → pacote → artefato).
- Logo do menu: trocar `data/gui/icons/logo.png` + `logo_slim.png`
  (arte "Família Kart" a gerar; ainda não feita).
- Build local nesta VM: inviável (7,8 GB RAM quase cheios, sem GPU);
  GitHub Actions (runner público 4 vCPU/16 GB) é o caminho. Tempo de
  build não medido (estimativa 20–60 min frio).

## Pipeline de modelos (image-to-3D)
1. Mayra aprova imagem de referência de cada piloto (e kart, se separado).
2. Gerar GLB detalhado (Meshy free: 100 créditos/mês; login dela).
3. Converter GLB→SPM: redução de polígonos (kart típico STK é leve;
   Lunna procedural já tem 1,0 MB de malha — modelo gerado precisa
   decimar), textura do modelo (atlas ≤2048), rodas separadas ou
   embutidas conforme requisito 4.
4. Piloto/kart separados: ideal gerar em imagens separadas (piloto
   sentado, kart vazio) ou separar a malha depois — decidir com a
   avaliação do requisito 4. Ponto de encaixe (banco) padronizado.
5. Prévia renderizada → aprovação da Mayra → só então entra no pacote.
6. Gato Leonardo: modelo simples (pode ser procedural caprichado ou
   image-to-3D) substituindo o pássaro de resgate. [avaliação em curso]

## Hospedagem (fase 2)
- Precisa HTTPS + COOP same-origin + COEP require-corp (threads WASM).
- **Cloudflare Pages (recomendado)**: _headers nativo, banda ilimitada
  grátis; limite 25 MiB/arquivo → pacote precisa ir em pedaços <25 MiB
  com loader JS (trabalho de fase 2) ou bundles separados.
  Mayra precisaria criar conta grátis e logar ela mesma.
- **GitHub Pages (fallback, conta MaJuBox já existe)**: site ≤1 GB,
  sem headers customizados → coi-serviceworker (recarrega 1ª visita).
  Arquivo único de ~45–56 MiB é aceitável aqui.
- Netlify: evitar (créditos no plano grátis novo ≈ 15 GB/mês).

## Licenças
GPLv3: fork público na MaJuBox linkado na página do jogo; créditos do
SuperTuxKart mantidos; assets CC-BY-SA com licenses.txt de cada pasta;
"Família Kart, baseado no SuperTuxKart, sem afiliação". (Não é parecer
jurídico.)

## Próximos passos (fase 2, com aprovação)
1. Fork público MatiusRock1/stkwebassembly na MaJuBox + subir
   renomeação, extra-assets, trim_assets.py, build-web.yml.
2. Confirmar URL/sha256 do stk-assets-lq.zip e fixar em assets.json.
3. Primeiro build no Actions; medir download real da 1ª visita.
4. Reescrever grandprix/challenges e esconder Story/tutorial/online
   na GUI (referências a conteúdo cortado).
5. Decidir hospedagem (Cloudflare x GitHub Pages) e publicar link.
6. Modelos image-to-3D dos 5 pilotos (+ gato), prévia e aprovação.
   Piloto e kart gerados separados, âncora de assento padronizada.
7. Gato Leonardo (S, só asset) e seleção piloto→kart via
   pré-composição 5×5 + UI 2 fases (S-M). Remover karts oficiais do
   staging no package.sh (overlay não apaga arquivos do zip).
