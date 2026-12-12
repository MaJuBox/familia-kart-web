/*! coi-serviceworker - Guido Zuidhof and contributors, licensed under MIT
 * https://github.com/gzuidhof/coi-serviceworker
 *
 * Vendorizado no Família Kart (sem CDN: service worker precisa ser da
 * própria origem) com modificações locais, marcadas com "Família Kart":
 *  - COEP fixo em "require-corp" (sem canal de configuração): todos os
 *    recursos do jogo são same-origin, igual ao wasm/scripts/serve.py
 *    do port; "credentialless" não é suportado no Safari/Firefox antigos.
 *  - Só intercepta requisições same-origin; cross-origin passa intacto
 *    (ex.: um futuro stk-data.data em CDN com CORS continua funcionando).
 *  - CORP "same-origin", igual ao serve.py do port.
 *  - Recarrega no máximo uma vez por sessão da aba (trava anti-loop).
 *    A trava é limpa quando a página abre já isolada: assim um reload
 *    forçado (Ctrl+Shift+R, que pula o service worker) na mesma sessão
 *    ganha um novo reload automático, sem reabrir loop quando o
 *    isolamento nunca acontece (a trava só limpa com isolamento real).
 *  - Só reconhece como "nosso" o controller/registration cujo
 *    scriptURL (e escopo) é o deste arquivo; service worker estranho
 *    não conta como nosso e o fluxo segue para o register().
 *  - Sem contexto seguro (HTTPS/localhost) ou sem suporte a service
 *    worker, não tenta registrar nada.
 *  - Não registra no Safari/WebKit, onde o jogo ainda não roda
 *    (application.mjs mostra o aviso) — evita um reload à toa no iPhone.
 *
 * Por que existe: o motor usa threads (pthreads/SharedArrayBuffer) e a
 * página precisa ser cross-origin isolated (COOP + COEP em toda
 * resposta). O GitHub Pages não deixa configurar headers, então este
 * service worker adiciona os headers nas respostas. Na primeira visita
 * a página ainda não é controlada por ele: registramos e recarregamos
 * uma vez; daí em diante ela já abre isolada.
 *
 * MIT License
 *
 * Copyright (c) Guido Zuidhof and contributors
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */
if (typeof window === "undefined") {
    // ---- Contexto do service worker: adiciona COOP/COEP/CORP ----
    self.addEventListener("install", () => self.skipWaiting());
    self.addEventListener("activate", (event) =>
        event.waitUntil(self.clients.claim())
    );

    self.addEventListener("fetch", (event) => {
        const request = event.request;
        // Bug conhecido do Chrome: only-if-cached fora de same-origin
        // não pode ser respondido pelo service worker.
        if (request.cache === "only-if-cached" && request.mode !== "same-origin") {
            return;
        }
        // Família Kart: só same-origin ganha headers; o resto passa
        // intacto (não respondWith = navegador busca normalmente).
        if (new URL(request.url).origin !== self.location.origin) {
            return;
        }
        event.respondWith(
            fetch(request)
                .then((response) => {
                    // Resposta opaca: devolve como veio.
                    if (response.status === 0) {
                        return response;
                    }
                    const headers = new Headers(response.headers);
                    headers.set("Cross-Origin-Opener-Policy", "same-origin");
                    headers.set("Cross-Origin-Embedder-Policy", "require-corp");
                    headers.set("Cross-Origin-Resource-Policy", "same-origin");
                    // 204/205/304 não podem ter corpo na nova Response.
                    const nullBody = [204, 205, 304].includes(response.status);
                    return new Response(nullBody ? null : response.body, {
                        status: response.status,
                        statusText: response.statusText,
                        headers,
                    });
                })
                .catch((error) => {
                    console.error("coi-serviceworker: fetch falhou", error);
                    return Response.error();
                })
        );
    });
} else {
    // ---- Contexto da página: registra o service worker e recarrega 1x ----
    (() => {
        // Trava anti-loop: no máximo um reload automático por sessão
        // da aba. Se o sessionStorage estiver indisponível, não
        // recarregamos sozinhos (o botão "Tentar de novo" recarrega).
        const RELOAD_KEY = "familia-kart-coi-reloaded";
        let storage = null;
        let alreadyReloaded = false;
        try {
            storage = window.sessionStorage;
            alreadyReloaded = storage.getItem(RELOAD_KEY) === "1";
        } catch (error) {
            storage = null;
        }

        // Já isolada: visita de retorno controlada pelo service worker,
        // ou servidor local com headers de verdade (serve.py). Limpa a
        // trava de reload: o isolamento funcionou, então um futuro
        // reload forçado (Ctrl+Shift+R, que pula o service worker) na
        // mesma sessão pode recarregar automaticamente uma vez de novo.
        // Se o isolamento nunca acontece, a trava nunca é limpa e o
        // loop continua impossível.
        if (window.crossOriginIsolated) {
            try {
                if (storage) {
                    storage.removeItem(RELOAD_KEY);
                }
            } catch (error) {
                // Sem storage acessível não há trava para limpar.
            }
            return;
        }
        // Service worker só existe em contexto seguro (HTTPS ou
        // localhost); fora disso, nem tentar registrar.
        if (!window.isSecureContext || !("serviceWorker" in navigator)) {
            // Sem service worker não há como isolar no GitHub Pages;
            // o application.mjs mostra o erro amigável ao tocar Jogar.
            return;
        }
        // Família Kart: no Safari/WebKit o jogo ainda não roda e o
        // application.mjs avisa; não recarregar a página à toa.
        if (/Apple/.test(navigator.vendor || "")) {
            return;
        }

        const scriptURL = document.currentScript && document.currentScript.src;
        if (!scriptURL) {
            return;
        }
        // Escopo esperado do nosso registro: a pasta deste arquivo
        // (ex.: https://majubox.github.io/familia-kart-web/).
        const expectedScope = new URL(".", scriptURL).href;
        const isOurWorker = (worker) =>
            Boolean(worker) && worker.scriptURL === scriptURL;
        const isOurRegistration = (registration) =>
            Boolean(registration) &&
            registration.scope === expectedScope &&
            [registration.active, registration.installing,
             registration.waiting].some(isOurWorker);

        let reloading = false;
        const reloadOnce = () => {
            // alreadyReloaded: já recarregamos nesta sessão sem a
            // página abrir isolada depois; não recarregar de novo.
            if (reloading || alreadyReloaded || !storage) {
                return;
            }
            reloading = true;
            try {
                storage.setItem(RELOAD_KEY, "1");
            } catch (error) {
                return; // sem trava gravada, não arriscar loop
            }
            alreadyReloaded = true;
            window.location.reload();
        };

        (async () => {
            const existing = await navigator.serviceWorker
                .getRegistration()
                .catch(() => null);
            // Só conta como nosso se scriptURL/escopo conferem; um
            // service worker estranho (de outro app no mesmo domínio,
            // por exemplo) não prova que o coi está instalado.
            const ours = isOurRegistration(existing);
            const ourController =
                isOurWorker(navigator.serviceWorker.controller);
            // Já recarregamos nesta sessão e o NOSSO service worker
            // existe, mas a página continua sem isolamento: não
            // insistir (loop). O erro amigável do application.mjs
            // assume daqui.
            if (alreadyReloaded && (ours || ourController)) {
                return;
            }
            // Controlada pelo NOSSO service worker mas sem isolamento
            // (ex.: página veio do cache HTTP): um reload passa pelo
            // worker e ganha os headers.
            if (ourController) {
                reloadOnce();
                return;
            }
            // Primeira visita — ou só há service worker estranho, que
            // não isola esta página: registra o nosso (escopo = pasta
            // deste arquivo, ex.: /familia-kart-web/ no GitHub Pages)
            // e recarrega quando ele assumir o controle
            // (skipWaiting + claim). Se já recarregamos nesta sessão,
            // o reloadOnce recusa um segundo reload automático; o
            // registro mesmo assim deixa a próxima abertura manual
            // funcionando.
            navigator.serviceWorker.addEventListener(
                "controllerchange",
                reloadOnce,
                { once: true }
            );
            const registration = await navigator.serviceWorker
                .register(scriptURL)
                .catch((error) => {
                    console.error(
                        "coi-serviceworker: registro falhou",
                        error
                    );
                    return null;
                });
            // Nosso worker já ativo mas sem controlar esta página
            // (ex.: reload forçado que pula o service worker):
            // recarregar uma vez normalmente já resolve.
            if (registration && isOurWorker(registration.active) &&
                !navigator.serviceWorker.controller) {
                reloadOnce();
            }
        })();
    })();
}
