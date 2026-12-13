// SuperTuxKart in the player: loads the Emscripten build (supertuxkart.js,
// .wasm) and its data package (stk-data.js, .data) from the engine directory
// into the shared player surface.
const canvas = document.querySelector('#canvas');
const status = document.querySelector('#status');
const loading = document.querySelector('#loading');
const loadingText = document.querySelector('#loading-text');
const loadingBar = document.querySelector('#loading-bar');
const loadingBarFill = document.querySelector('#loading-bar-fill');
const loadingPercent = document.querySelector('#loading-percent');
const loadingTip = document.querySelector('#loading-tip');
const errorBox = document.querySelector('#error-box');
const errorText = document.querySelector('#error-text');
const retryButton = document.querySelector('#retry');
const surface = document.querySelector('#game-surface');
const startButton = document.querySelector('#start');
const fullscreenButton = document.querySelector('#fullscreen');
const closeButton = document.querySelector('#close');

const query = new URL(location.href).searchParams;
// Parameters that change what the page loads or runs only count on a local
// server, so a shared link cannot reach them on the public site.
const local = ['localhost', '127.0.0.1'].includes(location.hostname);
const devParam = name => local ? query.get(name) : null;
// ?engine= overrides the engine directory a deployment writes into the page.
const engineBase = new URL(devParam('engine') ||
  document.querySelector('meta[name="engine-base"]')?.content || './', location.href).href;
// The data package (stk-data.data) may live elsewhere, for example on a CDN
// that allows this site with CORS: <meta name="stk-data"> or ?data= names it.
const dataSetting = devParam('data') || document.querySelector('meta[name="stk-data"]')?.content;
const dataURL = dataSetting ? new URL(dataSetting, location.href).href : null;
// Network play: the game's sockets reach its server through a WebSocket relay
// (wasm/server/relay.py) named by <meta name="stk-net"> or ?net=. Emscripten
// opens ws://<address>:<port>/ for each destination; those connections go to
// <relay>/<address>/<port>, so the game's own LAN menu finds the server.
// ?online=1 joins it directly.
const netSetting = devParam('net') || document.querySelector('meta[name="stk-net"]')?.content;
const netURL = netSetting ? new URL(netSetting, location.href).href.replace(/^http/, 'ws') : null;
const online = netURL && devParam('online') === '1';
if (netURL) {
  const NativeWebSocket = window.WebSocket;
  const relay = netURL.replace(/\/?$/, '/');
  window.WebSocket = function (url, protocols) {
    const target = /^ws:\/\/([^/:]+):(\d+)\//.exec(url);
    return new NativeWebSocket(target ? `${relay}${target[1]}/${target[2]}` : url, protocols);
  };
  window.WebSocket.prototype = NativeWebSocket.prototype;
  for (const state of ['CONNECTING', 'OPEN', 'CLOSING', 'CLOSED'])
    window.WebSocket[state] = NativeWebSocket[state];
}
// Player profiles, options and progress live here; kept in IndexedDB.
const CONFIG_DIR = '/home/web_user/.config';

// Recent engine output, for diagnosing a failed start from the console. It
// also goes to the console as it happens, which keeps the context of a freeze
// visible: fatal errors as errors, the engine's errors and warnings (mostly
// harmless, as on the desktop) as warnings, the rest at the Verbose level.
const log = [];
window.stkLog = log;
// Contador monotônico de linhas: log.length satura em 2000 (shift),
// então ele NÃO serve para saber se o motor ainda está falando.
let logLineCount = 0;
window.stkLogLineCount = 0;

// ------------------------------------------------------------------
// Watchdog de abertura. Regra de ouro: SILÊNCIO NUNCA É SUCESSO.
// A versão anterior declarava "rodando" quando o log ficava quieto
// por 10s — e foi assim que um motor morto na largada (Log::fatal
// "Not all assets found", antes de criar janela/WebGL) virou
// "Família Kart rodando" sobre uma tela escura (Mayra, 2026-12-12).
//
// Sucesso exige PROVA: o marcador de troca de tela no log do motor
// (precisa do --debug=gui nos arguments; na primeira visita, sem
// jogador criado, a tela é user_screen ou online/register, não
// main_menu), corroborado pelo canvas ou, em último caso, pela
// prova fraca documentada em watchdogTick().
// Falha imediata: linha [fatal, onAbort ou webglcontextlost.
// Sem marcador em 180s: erro com o tail do log na tela (printável).
// Latch: o veredito (sucesso OU falha) é dado uma única vez.
// ------------------------------------------------------------------
const SCREEN_MARKER =
  /Switching to screen (main_menu|user_screen|online\/register)\.stkgui/;
const watchdog = {
  armed: false,        // Jogar foi tocado; linhas do motor contam
  started: false,      // onRuntimeInitialized: relógio dos 180s anda
  settled: false,      // latch: veredito já dado
  startedAt: 0,
  markerAt: 0,
  markerScreen: null,
  fatalLine: null,
  lastErrorLine: null,
  rafFrames: 0,
  rafAtMarker: 0,
  sampleAttempts: 0,
  lastSampleAt: 0,
  timer: null,
  rafId: null,
};
function resetWatchdog() {
  clearInterval(watchdog.timer);
  if (watchdog.rafId !== null) cancelAnimationFrame(watchdog.rafId);
  Object.assign(watchdog, {
    armed: true, started: false, settled: false, startedAt: 0,
    markerAt: 0, markerScreen: null, fatalLine: null,
    lastErrorLine: null, rafFrames: 0, rafAtMarker: 0,
    sampleAttempts: 0, lastSampleAt: 0, timer: null, rafId: null,
  });
}
function record(line) {
  line = String(line);
  logLineCount++;
  window.stkLogLineCount = logLineCount;
  log.push(line);
  if (log.length > 2000) log.shift();
  if (/^\[fatal/.test(line)) console.error(line);
  else if (/^\[(error|warn)/.test(line)) console.warn(line);
  else console.debug(line);
  watchdogLine(line);
}
function watchdogLine(line) {
  if (!watchdog.armed || watchdog.settled) return;
  if (/^\[fatal/.test(line)) {
    watchdog.fatalLine = line;
    watchdogFail('o motor parou com um erro fatal ao abrir');
    return;
  }
  if (/^\[error/.test(line)) watchdog.lastErrorLine = line;
  const marker = SCREEN_MARKER.exec(line);
  if (marker && !watchdog.markerAt) {
    watchdog.markerAt = Date.now();
    watchdog.markerScreen = marker[1];
    watchdog.rafAtMarker = watchdog.rafFrames;
    console.debug(`[Família Kart] marcador de tela: ${marker[1]}`);
  }
}
function watchdogTail() {
  const bad = watchdog.fatalLine || watchdog.lastErrorLine;
  const tail = log.slice(-8).join('\n');
  return (bad ? `Último erro do motor:\n${bad}\n\n` : '') +
    `Últimas linhas do motor:\n${tail}`;
}
function watchdogFail(message) {
  fail(message,
    'O jogo baixou, mas não conseguiu abrir. Toque em Tentar de novo; ' +
    'se continuar, mande um print desta tela para a Muse. 💜\n\n' +
    `Detalhe técnico: ${message}\n\n${watchdogTail()}`);
}
function watchdogSucceed(proof) {
  if (watchdog.settled) return;
  watchdog.settled = true;
  clearInterval(watchdog.timer);
  if (watchdog.rafId !== null) cancelAnimationFrame(watchdog.rafId);
  hideLoading();
  status.textContent = 'Família Kart rodando. Boa corrida! 🏁💜';
  window.applicationResult = {
    ok: true, screen: watchdog.markerScreen, proof, logLines: logLineCount,
  };
  console.debug(`[Família Kart] rodando (prova: ${proof}, ` +
    `tela: ${watchdog.markerScreen})`);
}
// Amostra o canvas numa grade esparsa. Só é chamado DEPOIS do
// marcador de tela (o motor já criou o contexto; sondar antes
// poderia criar um contexto nosso e travar o dele). Retorna true
// só com pixel claramente não-preto. Preto é INCONCLUSIVO, nunca
// prova de falha: com preserveDrawingBuffer=false o buffer já foi
// limpo quando lemos. Contexto null = "não sei", idem.
function sampleCanvas() {
  try {
    const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
    if (!gl) return false;
    const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight;
    if (!w || !h) return false;
    const px = new Uint8Array(4);
    for (let gy = 0; gy < 6; gy++) {
      for (let gx = 0; gx < 8; gx++) {
        const x = Math.floor((gx + 0.5) * w / 8);
        const y = Math.floor((gy + 0.5) * h / 6);
        gl.readPixels(x, y, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
        if (px[0] + px[1] + px[2] > 24) return true;
      }
    }
    return false;
  } catch {
    return false;
  }
}
function watchdogTick() {
  if (watchdog.settled) return;
  const now = Date.now();
  if (watchdog.markerAt) {
    // Corroboração forte: tentar enxergar o frame desenhado, ~10
    // tentativas espaçadas, lendo dentro do rAF (maior chance de o
    // buffer ainda ter o frame do motor).
    if (watchdog.sampleAttempts < 10 && now - watchdog.lastSampleAt >= 700) {
      watchdog.sampleAttempts++;
      watchdog.lastSampleAt = now;
      requestAnimationFrame(() => {
        if (!watchdog.settled && sampleCanvas())
          watchdogSucceed('marcador+canvas');
      });
    }
    // Prova fraca, aceita e documentada: marcador visto + 10
    // tentativas de frame inconclusivas (preto não prova nada, ver
    // sampleCanvas) + nenhum [fatal por 5s + rAF avançando (a
    // página está viva e desenhando) => rodando. Sem o rAF
    // avançando, NÃO declara: espera até o limite dos 180s.
    if (watchdog.sampleAttempts >= 10 && now - watchdog.markerAt >= 5000 &&
        !watchdog.fatalLine &&
        watchdog.rafFrames - watchdog.rafAtMarker >= 10) {
      watchdogSucceed('marcador+raf (frame inconclusivo)');
      return;
    }
  }
  if (now - watchdog.startedAt > 180000) {
    watchdogFail(watchdog.markerAt
      ? 'o jogo chegou à tela inicial, mas a tela não respondeu (3 minutos)'
      : 'o jogo demorou demais para abrir (3 minutos sem chegar ao menu)');
  }
}
function startWatchdog() {
  watchdog.started = true;
  watchdog.startedAt = Date.now();
  if (watchdog.fatalLine) {
    watchdogFail('o motor parou com um erro fatal ao abrir');
    return;
  }
  if (watchdog.markerAt) watchdog.rafAtMarker = watchdog.rafFrames;
  const rafLoop = () => {
    watchdog.rafFrames++;
    watchdog.rafId = requestAnimationFrame(rafLoop);
  };
  watchdog.rafId = requestAnimationFrame(rafLoop);
  watchdog.timer = setInterval(watchdogTick, 500);
}

// Dicas fofas enquanto carrega (só texto, nada pesado).
const TIPS = [
  '💡 Dica: segure o nitro para as retas!',
  '🐱 Se você cair da pista, o gato Leonardo (provisório) tenta te resgatar.',
  '🎁 Passe nas caixinhas de presente para pegar itens.',
  '🏁 Derrape nas curvas fechadas para não perder velocidade.',
  '⭐ Versão de teste: hoje a Lunna provisória já corre; os outros pilotos estão em produção.',
  '📶 Na primeira vez baixa cerca de 47 MB (Wi-Fi); depois fica guardado no aparelho. Nova versão pode baixar de novo.',
];
let tipTimer = null;
function showLoading(message) {
  loading.hidden = false;
  loadingText.textContent = message;
  if (!tipTimer && loadingTip) {
    let tip = 0;
    loadingTip.textContent = TIPS[0];
    tipTimer = setInterval(() => {
      tip = (tip + 1) % TIPS.length;
      loadingTip.textContent = TIPS[tip];
    }, 4000);
  }
}
function hideLoading() {
  loading.hidden = true;
  if (tipTimer) { clearInterval(tipTimer); tipTimer = null; }
}
function showProgress(loadedBytes, totalBytes) {
  if (!totalBytes) return;
  const percent = Math.min(100, Math.round(loadedBytes / totalBytes * 100));
  if (loadingBarFill) loadingBarFill.style.width = `${percent}%`;
  if (loadingBar) loadingBar.setAttribute('aria-valuenow', String(percent));
  if (loadingPercent) loadingPercent.textContent = `${percent}%`;
  const loaded = (loadedBytes / 1048576).toFixed(0);
  const total = (totalBytes / 1048576).toFixed(0);
  showLoading(`Carregando o jogo: ${loaded} de ${total} MB. Na primeira vez baixa cerca de 47 MB (Wi-Fi); depois fica guardado no aparelho — uma nova versão pode baixar de novo. 💜`);
}

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = src;
    script.onload = resolve;
    script.onerror = () => reject(new Error('não consegui baixar uma parte do jogo')); 
    document.body.append(script);
  });
}

function fail(message, userText) {
  // Latch do watchdog: sucesso ou falha, uma única vez. Um erro
  // tardio não derruba um jogo já declarado rodando, e vice-versa.
  if (watchdog.settled) return;
  watchdog.settled = true;
  clearInterval(watchdog.timer);
  if (watchdog.rafId !== null) cancelAnimationFrame(watchdog.rafId);
  hideLoading();
  // Mensagem de gente, sem jargão: o detalhe técnico fica só no console.
  record(`[error] Família Kart não abriu: ${message}`);
  status.textContent = 'Ops! O jogo não conseguiu abrir. 😿';
  if (errorBox && errorText) {
    errorText.textContent = userText ||
      'Pode ser a internet que caiu no meio do carregamento, ou o navegador ' +
      'que não conseguiu preparar o jogo. Confira a conexão (Wi-Fi ajuda!) e ' +
      'toque em Tentar de novo. Se continuar, abra a página no Chrome ou no Firefox.';
    errorBox.hidden = false;
  }
  const idle = surface.querySelector('.game-idle');
  if (idle) idle.hidden = false;
  window.applicationResult = { ok: false, error: message };
  if (fullscreenButton) fullscreenButton.disabled = true;
}
retryButton?.addEventListener('click', () => location.reload());
// Erro de JavaScript fora do motor (worker, WebGL, memória) não pode
// virar tela escura silenciosa: mostra a caixa de erro com o detalhe.
window.addEventListener('error', event => {
  if (window.applicationResult?.error) return;
  fail(`erro na página: ${event.message || 'desconhecido'}`,
    'Aconteceu um erro ao abrir o jogo. Toque em Tentar de novo; se ' +
    'continuar, mande um print desta tela para a Muse. Detalhe: ' +
    (event.message || 'erro desconhecido'));
});
window.addEventListener('unhandledrejection', event => {
  if (window.applicationResult?.error) return;
  fail(`erro na página: ${event.reason}`,
    'Aconteceu um erro ao abrir o jogo. Toque em Tentar de novo; se ' +
    'continuar, mande um print desta tela para a Muse. Detalhe: ' +
    String(event.reason));
});

// Writes the config directory back to IndexedDB, one sync at a time.
let syncing = false;
function saveConfig(module) {
  if (syncing || !module.FS) return;
  syncing = true;
  module.FS.syncfs(false, error => {
    syncing = false;
    if (error) record(`Não consegui salvar as configurações: ${error}`);
  });
}

canvas.addEventListener('contextmenu', event => event.preventDefault());
// Perda do contexto WebGL (GPU resetou, memória estourou): falha
// imediata com o tail do log, nunca tela escura silenciosa.
canvas.addEventListener('webglcontextlost', event => {
  event.preventDefault();
  if (watchdog.armed)
    watchdogFail('o navegador perdeu o contexto gráfico (WebGL) do jogo');
});
// Touches go to the game (steering wheel and buttons), not to page scroll or zoom.
canvas.style.touchAction = 'none';
const touchScreen = navigator.maxTouchPoints > 0 && matchMedia('(pointer: coarse)').matches;
// Phones report 2.5-4 device pixels per CSS pixel and the engine sizes its
// canvas from devicePixelRatio; each pixel costs frame time. Família Kart
// caps it at 1.5 (upstream used 2) so races stay smooth on modest phones;
// the canvas is 1280x720 either way.
if (touchScreen && devicePixelRatio > 1.5) {
  Object.defineProperty(window, 'devicePixelRatio', { value: 1.5, configurable: true });
}
// Safari's engine, WebKit, cannot run the game yet. It is Safari on a Mac and
// every browser on iPhone and iPad (Apple requires it there), so the player
// asks for Chrome or Firefox instead, before anything is downloaded.
if (/Apple/.test(navigator.vendor)) {
  const appleMobile = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent));
  const [title, text] = appleMobile
    ? ['Ainda não funciona no iPhone ou iPad 🍎',
       'No iPhone e no iPad todos os navegadores usam o motor do Safari, que ainda não consegue rodar o jogo. Abra esta página num computador ou num celular Android com Chrome ou Firefox — aí é só tocar em Jogar! 💜']
    : ['Abra no Chrome ou no Firefox 🌐',
       'O jogo ainda não roda no Safari. Abra esta mesma página no Chrome ou no Firefox e toque em Jogar! 💜'];
  const idle = surface.querySelector('.game-idle');
  const badge = idle?.querySelector('.badge');
  const heading = idle?.querySelector('h2');
  const paragraph = idle?.querySelector('p');
  if (badge) badge.textContent = 'Use Chrome ou Firefox 💜';
  if (heading) heading.textContent = title;
  if (paragraph) paragraph.textContent = text;
  status.textContent = appleMobile
    ? 'Neste aparelho o jogo ainda não abre. Tente num computador ou Android. 💜'
    : 'Abra esta página no Chrome ou no Firefox para jogar. 💜';
  startButton.disabled = true;
}
canvas.addEventListener('pointerdown', () => canvas.focus());
window.applicationResult = null;

// Fullscreen no elemento do jogo, chamado SINCRONAMENTE no gesto do
// clique (await antes pode perder a ativação do usuário e o navegador
// nega — foi o que a validação viu). Fallbacks: sem navigationUI,
// prefixo webkit, e o layout body.playing ocupando a tela mesmo sem
// fullscreen de verdade.
function enterFullscreen() {
  try {
    const p = surface.requestFullscreen?.({ navigationUI: 'hide' }) ??
      surface.webkitRequestFullscreen?.();
    p?.catch?.(() => {
      try { surface.requestFullscreen?.()?.catch?.(() => {}); } catch { /* fica no layout tela-cheia */ }
    });
  } catch {
    try { surface.requestFullscreen?.()?.catch?.(() => {}); } catch { /* idem */ }
  }
  if (touchScreen) screen.orientation?.lock?.('landscape').catch(() => {});
}
// Se sair do fullscreen (Esc), tocar/clicar no jogo tenta de novo.
surface.addEventListener('pointerdown', () => {
  if (document.body.classList.contains('playing') && !document.fullscreenElement)
    enterFullscreen();
});

startButton.addEventListener('click', async () => {
  startButton.disabled = true;
  resetWatchdog();
  // Esconde cabeçalho/botão/rodapé e ocupa a tela já no clique,
  // antes de qualquer await; fullscreen logo em seguida, ainda
  // dentro do gesto do usuário.
  surface.hidden = false;
  document.body.classList.add('playing');
  enterFullscreen();
  surface.querySelector('.game-idle').hidden = true;
  if (errorBox) errorBox.hidden = true;
  status.textContent = 'Carregando… já já a corrida começa! 🏁';
  showLoading('Preparando o Família Kart…');
  if (!window.crossOriginIsolated) {
    // Sem jargão para a família; o motivo técnico vai para o console.
    record('[error] Página sem isolamento de origem (COOP/COEP): o motor não pode usar threads.');
    // Na primeira visita o coi-serviceworker recarrega a página sozinho;
    // se a pessoa tocou Jogar antes disso (ou o navegador bloqueou o
    // service worker), recarregar uma vez é o caminho.
    fail('esta página foi aberta de um jeito que o navegador não deixa o jogo funcionar',
      'Na primeira visita a página precisa recarregar uma vez para o jogo ' +
      'funcionar. Toque em Tentar de novo; se continuar, abra a página no ' +
      'Chrome ou no Firefox (no iPhone/iPad ainda não roda).');
    return;
  }
  const module = window.Module = {
    canvas,
    // ?args= appends engine options, e.g. ?args=--race-now --track=lighthouse
    // --debug=gui: faz o motor logar "Switching to screen X.stkgui",
    // o marcador que o watchdog exige como prova de que abriu.
    arguments: ['--screensize=1280x720', '--windowed', '--log=nocolor',
      '--debug=gui',
      // Piloto pré-selecionado na tela de karts do jogo (--kart do
      // motor): o último salvo ou a Lunna. A página não tem mais
      // seleção — troca-se de piloto dentro do jogo.
      // Carros da família entram depois; por enquanto cada piloto
      // corre no carrinho padrão do jogo (pasta = id do piloto).
      ...(() => {
        const ids = ['lunna', 'mayra', 'junior', 'thaylanna', 'thaynna'];
        let piloto = 'lunna';
        try {
          piloto = localStorage.getItem('fk-piloto') || piloto;
        } catch (e) { /* sem localStorage: padrão Lunna */ }
        if (!ids.includes(piloto)) piloto = 'lunna';
        record(`Piloto escolhido: ${piloto}`);
        return [`--kart=${piloto}`];
      })(),
      ...(online ? ['--connect-now=10.0.0.1:2759'] : []),
      ...(devParam('args') || '').split(' ').filter(Boolean)],
    websocket: netURL ? { url: 'ws://', subprotocol: 'binary' } : {},
    locateFile: path => path === 'stk-data.data' && dataURL ? dataURL : new URL(path, engineBase).href,
    print: record,
    printErr: record,
    // The data package reports 'Downloading data... (loaded/total)'.
    setStatus: text => {
      const progress = /\((\d+)\/(\d+)\)/.exec(text);
      if (progress) {
        showProgress(Number(progress[1]), Number(progress[2]));
      } else if (text) {
        record(text);
      }
    },
    preRun: [() => {
      // Path on this site that forwards the official online services
      // (accounts, news, add-ons), which do not allow browsers themselves.
      const onlineProxy = document.querySelector('meta[name="stk-online"]')?.content;
      if (onlineProxy) module.ENV.STK_ONLINE_PROXY = onlineProxy;
      // The relay also starts the rooms that players create (GET rooms/create).
      if (netURL) module.ENV.STK_ROOMS_URL = netURL.replace(/^ws/, 'http').replace(/\/?$/, '/');
      const { FS } = module;
      FS.mkdirTree(CONFIG_DIR);
      FS.mount(FS.filesystems.IDBFS, {}, CONFIG_DIR);
      module.addRunDependency('stk-config');
      FS.syncfs(true, error => {
        if (error) record(`Não consegui restaurar as configurações: ${error}`);
        module.removeRunDependency('stk-config');
      });
    }],
    onRuntimeInitialized: () => {
      if (loadingBarFill) loadingBarFill.style.width = '100%';
      if (loadingPercent) loadingPercent.textContent = '100%';
      // NÃO dizer "rodando" ainda: onRuntimeInitialized só prova que o
      // download terminou e o motor ligou; o main() do jogo ainda vai
      // carregar fontes/skin/karts e compilar shaders, o que na
      // primeira vez pode levar 1-2 minutos com o canvas escuro.
      // Quem decide é o watchdog (ver topo do arquivo): sucesso só
      // com o marcador "Switching to screen ..." corroborado, falha
      // imediata em [fatal/onAbort/contexto perdido, e erro com o
      // tail do log se em 180s não houver marcador. Silêncio do log
      // NUNCA é sucesso — motor morto também fica em silêncio.
      status.textContent = 'Abrindo o jogo… na primeira vez pode levar 1 a 2 minutos 💜';
      showLoading('Abrindo o jogo… na primeira vez pode levar 1 a 2 minutos. Não feche a página 💜');
      if (fullscreenButton) fullscreenButton.disabled = false;
      if (closeButton) closeButton.disabled = false;
      canvas.focus();
      setInterval(() => saveConfig(module), 5000);
      startWatchdog();
    },
    onAbort: reason => watchdogFail(`o motor abortou ao abrir: ${reason}`),
  };
  window.addEventListener('pagehide', () => saveConfig(module));
  try {
    // The data package registers its download in Module.preRun, so it loads
    // before the engine script.
    await loadScript(new URL('stk-data.js', engineBase).href);
    await loadScript(new URL('supertuxkart.js', engineBase).href);
  } catch (error) {
    fail(error.message);
  }
});

fullscreenButton?.addEventListener('click', () => {
  enterFullscreen();
  canvas.focus();
});
// The engine cannot be restarted in place; save the settings and reload.
closeButton?.addEventListener('click', () => {
  closeButton.disabled = true;
  status.textContent = 'Fechando…';
  const module = window.Module;
  if (!module?.FS) { location.reload(); return; }
  module.FS.syncfs(false, () => location.reload());
});
