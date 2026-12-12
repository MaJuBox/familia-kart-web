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
function record(line) {
  log.push(line);
  if (log.length > 2000) log.shift();
  if (/^\[fatal/.test(line)) console.error(line);
  else if (/^\[(error|warn)/.test(line)) console.warn(line);
  else console.debug(line);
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
  window.applicationResult = { error: message };
  fullscreenButton.disabled = true;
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

startButton.addEventListener('click', async () => {
  startButton.disabled = true;
  // Phones race in landscape fullscreen; needs this click, so it goes first.
  if (touchScreen) {
    surface.requestFullscreen?.().then(() => screen.orientation?.lock?.('landscape')).catch(() => {});
  }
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
    arguments: ['--screensize=1280x720', '--windowed', '--log=nocolor',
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
      // Esconder o carregamento aqui deixava a família olhando uma
      // tela vazia achando que quebrou (relato da Mayra, 2026-12-12).
      // Só declaramos "rodando" quando o log do motor parar de crescer
      // (menu alcançado); se passar do limite, mostramos o erro com as
      // últimas linhas do log na tela, para dar para fotografar.
      status.textContent = 'Abrindo o jogo… na primeira vez pode levar 1 a 2 minutos 💜';
      showLoading('Abrindo o jogo… na primeira vez pode levar 1 a 2 minutos. Não feche a página 💜');
      fullscreenButton.disabled = false;
      closeButton.disabled = false;
      canvas.focus();
      setInterval(() => saveConfig(module), 5000);
      const startedAt = Date.now();
      let lastLogSize = log.length;
      let quietSince = Date.now();
      const watchdog = setInterval(() => {
        if (log.length !== lastLogSize) {
          lastLogSize = log.length;
          quietSince = Date.now();
        }
        const elapsed = Date.now() - startedAt;
        if (elapsed > 15000 && Date.now() - quietSince > 10000) {
          clearInterval(watchdog);
          hideLoading();
          status.textContent = 'Família Kart rodando. Boa corrida! 🏁💜';
          return;
        }
        if (elapsed > 180000) {
          clearInterval(watchdog);
          const tail = log.slice(-8).join('\n');
          fail('o jogo demorou demais para abrir (3 minutos sem chegar ao menu)',
            'O jogo baixou, mas não conseguiu abrir o menu. Toque em ' +
            'Tentar de novo; se continuar, mande um print desta tela ' +
            'para a Muse. Detalhe técnico: ' + tail);
        }
      }, 2000);
    },
    onAbort: reason => fail(String(reason)),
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

fullscreenButton.addEventListener('click', async () => {
  try {
    await surface.requestFullscreen();
    if (touchScreen) await screen.orientation?.lock?.('landscape').catch(() => {});
    canvas.focus();
  }
  catch (error) { status.textContent = `Não consegui abrir em tela cheia: ${error.message}`; }
});
// The engine cannot be restarted in place; save the settings and reload.
closeButton.addEventListener('click', () => {
  closeButton.disabled = true;
  status.textContent = 'Fechando…';
  const module = window.Module;
  if (!module?.FS) { location.reload(); return; }
  module.FS.syncfs(false, () => location.reload());
});
