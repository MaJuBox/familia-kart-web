# Publicar o Família Kart (GitHub Pages) — versão de teste

Link de teste esperado: **https://majubox.github.io/familia-kart-web/**

> ⚠️ **O link é público e sem senha.** Qualquer pessoa que tiver o
> link abre o jogo — não há login nem senha. O `noindex` da página só
> pede para os buscadores não listarem; não é proteção. Só mande o
> link para quem deve testar.

O workflow `.github/workflows/build-web.yml` compila o jogo e empacota
o site em `work/web`. **Trava de publicação:** push na `main` só
compila/testa e **não publica nada** (e push que só mexe em `docs/**`
ou `README.md` nem compila). Publicar exige rodar o workflow
manualmente na `main` com `publish=true`; só então o artefato do
Pages é enviado (`actions/upload-pages-artifact`) e o job `deploy`
publica (`actions/deploy-pages`).

## Sequência exata de publicação

1. **Ativar o Pages no repositório** (só na primeira vez, e **antes**
   de tentar publicar):
   `MaJuBox/familia-kart-web` → **Settings → Pages → Build and
   deployment → Source: GitHub Actions**.
   Sem isso o job `deploy` falha — o build em si continua funcionando
   e o site fica disponível como artefato `familia-kart-web` da
   execução.
2. **Subir o código para a `main`** (push). Isso só compila/testa:
   confira na aba **Actions** se o job `build` ficou verde (o job
   `deploy` nem aparece como executado — é pulado de propósito).
   Push só de documentação (`docs/**`, `README.md`) não dispara build.
3. **Publicar de propósito**: **Actions → Build Família Kart
   (navegador) → Run workflow** → branch **`main`** → marcar
   **`publish`** (`publish=true`) → **Run workflow**.
   (`size_budget_mib` pode ficar no padrão; se mudar, precisa ser um
   inteiro positivo — o workflow valida antes de compilar.)
   Rodar sem marcar `publish`, ou em outra branch, só compila/testa.
4. **Esperar os dois jobs** dessa execução manual: `build` (compila e
   empacota, com trava de tamanho) e depois `deploy` (publica). A URL
   publicada aparece no job `deploy`, no ambiente `github-pages`.
5. **Validar antes de mandar o link** (ver "Validação" abaixo).
6. **Só então mandar o link** para a família:
   https://majubox.github.io/familia-kart-web/
   (com a barra no final; sem ela o Pages redireciona para lá).

## Validação (depois do deploy, antes de divulgar)

- Abrir o link num navegador limpo (ou janela anônima): a página
  recarrega sozinha uma vez na primeira visita, mostra o selo
  "🧪 Versão de teste" e, ao tocar **Jogar**, o jogo carrega e abre.
- Conferir o tamanho real transferido: o build mede a soma **gzip**
  do site (build #4: 46,6 MiB gzip), mas isso só é o que baixa se o
  Pages realmente servir com compressão. Depois do deploy, confira o
  `Content-Encoding` real do maior arquivo:
  `curl -sI -H "Accept-Encoding: gzip" https://majubox.github.io/familia-kart-web/stk-data.data | grep -i content-encoding`
  Se não vier `content-encoding: gzip`, a primeira visita baixa o
  arquivo **sem compressão** (bem mais que os ~47 MB anunciados na
  página) — nesse caso, não divulgue o link antes de rever o texto
  da página/tamanho do pacote.
- Testar em PC e num Android com Chrome/Firefox, se possível.

## Primeira visita (o reload automático)

O motor usa threads e a página precisa dos headers COOP/COEP
(cross-origin isolation). O GitHub Pages não deixa configurar headers,
então o `coi-serviceworker.js` (ao lado do `index.html`, sem CDN)
adiciona os headers via service worker. Consequência prática:

- Na **primeira visita** em cada navegador/aparelho, a página
  **recarrega sozinha uma vez** logo ao abrir. É esperado, não é erro.
- Depois disso ela já abre isolada, sem recarregar.
- Se alguém tocar **Jogar** antes do reload, aparece o aviso pedindo
  para tocar em **Tentar de novo** (que recarrega a página).
- Reload forçado (Ctrl+Shift+R) pula o service worker naquela carga;
  a página detecta e recarrega uma vez normalmente sozinha.

### ⚠️ Não remova o coi-serviceworker sem desregistrar

O service worker fica **registrado no navegador de quem já visitou**,
mesmo depois de uma nova publicação. Se um dia o
`coi-serviceworker.js` sair do site (ou mudar de nome/lugar) sem uma
versão intermediária que **desregistre** o service worker antigo
(`registration.unregister()` + recarregar), quem já visitou pode
ficar com o worker velho interceptando a página — inclusive servindo
headers/versão antigos — sem jeito fácil de sair disso. Qualquer
mudança nesse arquivo precisa pensar nos navegadores que já o têm.

## Tamanho e limites (sem promessa de desempenho)

Unidades neste documento: **MiB** para tamanhos medidos do pacote
(1 MiB = 1.048.576 bytes). A página avisa "cerca de 47 MB" para a
família, que é o arredondamento desses 46,6 MiB.

- Build #4 mediu o site em **46,6 MiB gzip** (o pacote de dados
  `stk-data.data` é a maior parte). É aproximadamente o que baixa na
  primeira visita **se** o Pages servir com gzip — confira o
  `Content-Encoding` real como na "Validação" acima. **Wi-Fi
  recomendado.** Depois o pacote fica guardado no aparelho (cache do
  navegador/IndexedDB) e as próximas aberturas baixam bem menos, mas
  o tempo real depende do aparelho e da conexão de cada um; não há
  garantia de fluidez em aparelho fraco.
- GitHub Pages: site publicado até 1 GB e banda com limite brando de
  100 GB/mês — folgado para teste com a família, mas cada primeira
  visita consome cerca de 47 MiB dessa banda (mais, se não houver
  gzip).
- **Não funciona em iPhone/iPad/Safari** (limitação do motor do
  Safari): a página avisa e pede computador ou Android com
  Chrome/Firefox.
- Publicar de novo substitui o site inteiro; quem já tinha o jogo
  guardado baixa o pacote novo na próxima visita (pode demorar como a
  primeira vez). A página avisa isso.

## Rollback (voltar atrás / tirar do ar)

- **Voltar para a versão anterior**: reverta o commit problemático na
  `main` (`git revert <commit>` + push — o push só compila/testa) e
  depois publique de novo pelo passo 3 (`Run workflow` na `main` com
  `publish=true`). Esperar `build` + `deploy` verdes e validar.
  Não existe "republicar artefato antigo" sem rodar o workflow.
- **Tirar do ar na emergência**: **Settings → Pages → Build and
  deployment → Source: None** (desligar o Source). O link para de
  servir o site. Para voltar, reative **Source: GitHub Actions** e
  publique de novo pelo passo 3.
- Quem já visitou continua com o service worker registrado no
  navegador (ver o aviso do coi-serviceworker acima) — tirar o site
  do ar não desregistra o worker de ninguém.

## Testar local a partir do artefato (sem publicar)

Dá para testar o site exato de uma execução do workflow, sem Pages:

1. Na aba **Actions**, abra uma execução verde do **Build Família
   Kart (navegador)** e baixe o artefato **`familia-kart-web`**
   (fica disponível por 14 dias).
2. Descompacte o artefato numa pasta, ex.: `familia-kart-web/`
   (dentro dela ficam `index.html`, `application.mjs`,
   `coi-serviceworker.js`, `supertuxkart.wasm`, `stk-data.data`…).
3. Pegue o `serve.py` do port no commit fixado
   (`wasm/scripts/serve.py` em
   https://github.com/MatiusRock1/stkwebassembly/tree/a06981243a62ea1f134b14741a5b3aa7e83b9e78)
   — ele já manda COOP/COEP de verdade, então localmente o service
   worker nem precisa registrar.
4. Sirva a pasta do artefato e abra no navegador:

   ```sh
   python3 serve.py familia-kart-web --port 8092
   # abrir http://localhost:8092/
   ```

## Se algo der errado

- **Job `deploy` vermelho**: confira o passo 1 (Source = GitHub
  Actions, ativado **antes** de publicar), se a execução é manual
  (`workflow_dispatch`) na `main` e se `publish` foi marcado. O
  ambiente `github-pages` (Settings → Environments) não pode ter
  regra bloqueando a `main`.
- **`deploy` pulado (skipped)**: é a trava funcionando — push na
  `main`, execução manual sem `publish=true` ou branch diferente da
  `main` não publica. Para publicar, siga o passo 3.
- **Página abre mas o jogo não** (aviso de recarregar de novo):
  feche a aba e abra o link outra vez; persistindo, limpe os dados do
  site no navegador (configurações do site → limpar dados) e abra de
  novo — a primeira visita recarrega uma vez e deve funcionar.
- **Site antigo depois de publicar**: o Pages pode levar alguns
  minutos para propagar; confira o horário do job `deploy` na aba
  Actions antes de republicar.
