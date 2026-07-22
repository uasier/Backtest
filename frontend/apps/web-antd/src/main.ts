import { initPreferences, updatePreferences } from '@vben/preferences';
import { unmountGlobalLoading } from '@vben/utils';

import { overridesPreferences, preferencesExtension } from './preferences';
import { applyPersistedTimeThemePreference } from './services/time-theme-mode';

const STALE_RESOURCE_RELOAD_STATE_KEY =
  'grid-backtest-foundation:stale-resource-reload-state';
const STALE_RESOURCE_MAX_AUTO_RELOADS = import.meta.env.DEV ? 0 : 1;
const STALE_RESOURCE_RELOAD_WINDOW_MS = 5 * 60 * 1000;
const STALE_RESOURCE_STABLE_RUNTIME_MS = 30 * 1000;

interface BrowserInfo {
  name: string;
  version: number[];
  versionText: string;
}

interface BrowserSupportResult {
  browser?: BrowserInfo;
  requiredText: string;
  supported: boolean;
}

interface StaleResourceReloadState {
  count: number;
  firstAt: number;
  lastAt: number;
}

const MINIMUM_BROWSER_VERSIONS = [
  { displayName: 'Chrome', minVersion: [110], name: 'Chrome' },
  { displayName: 'Edge', minVersion: [110], name: 'Edge' },
  { displayName: 'Firefox', minVersion: [115], name: 'Firefox' },
  { displayName: 'Safari', minVersion: [16, 4], name: 'Safari' },
];

function isStaleResourceError(error: unknown) {
  const message = error instanceof Error ? error.message : String(error ?? '');
  return /chunk|dynamically imported module|importing a module script|preload/i.test(
    message,
  );
}

function parseVersion(versionText: string): number[] {
  return versionText.split('.').map((part) => Number.parseInt(part, 10) || 0);
}

function compareVersion(current: number[], minimum: number[]): number {
  const length = Math.max(current.length, minimum.length);
  for (let index = 0; index < length; index += 1) {
    const currentPart = current[index] ?? 0;
    const minimumPart = minimum[index] ?? 0;
    if (currentPart > minimumPart) return 1;
    if (currentPart < minimumPart) return -1;
  }
  return 0;
}

function detectBrowser(userAgent: string): BrowserInfo | undefined {
  const edge = userAgent.match(/Edg\/([\d.]+)/);
  if (edge?.[1]) {
    return {
      name: 'Edge',
      version: parseVersion(edge[1]),
      versionText: edge[1],
    };
  }

  const firefox = userAgent.match(/Firefox\/([\d.]+)/);
  if (firefox?.[1]) {
    return {
      name: 'Firefox',
      version: parseVersion(firefox[1]),
      versionText: firefox[1],
    };
  }

  const chrome = userAgent.match(/(?:Chrome|CriOS)\/([\d.]+)/);
  if (chrome?.[1] && !/OPR\//.test(userAgent)) {
    return {
      name: 'Chrome',
      version: parseVersion(chrome[1]),
      versionText: chrome[1],
    };
  }

  const safari = userAgent.match(/Version\/([\d.]+).*Safari\//);
  if (safari?.[1] && !/(Chrome|CriOS|Edg|OPR)\//.test(userAgent)) {
    return {
      name: 'Safari',
      version: parseVersion(safari[1]),
      versionText: safari[1],
    };
  }

  return undefined;
}

function checkBrowserSupport(): BrowserSupportResult {
  const requiredText = MINIMUM_BROWSER_VERSIONS.map(
    (item) => `${item.displayName} ${item.minVersion.join('.')}+`,
  ).join('、');
  const browser = detectBrowser(window.navigator.userAgent);
  const rule = browser
    ? MINIMUM_BROWSER_VERSIONS.find((item) => item.name === browser.name)
    : undefined;
  const supported =
    !browser || !rule || compareVersion(browser.version, rule.minVersion) >= 0;

  return {
    browser,
    requiredText,
    supported,
  };
}

function renderUnsupportedBrowser(result: BrowserSupportResult) {
  const app = document.querySelector('#app');
  if (!app) return;

  const currentBrowser = result.browser
    ? `${result.browser.name} ${result.browser.versionText}`
    : '当前浏览器';

  app.innerHTML = `
    <main class="unsupported-browser-page">
      <section class="unsupported-browser-card">
        <p class="unsupported-browser-kicker">浏览器版本过低</p>
        <h1>请升级浏览器后继续使用回测系统</h1>
        <p class="unsupported-browser-desc">
          当前版本为 <strong></strong>，缺少系统运行所需的现代浏览器能力，可能导致登录后白屏或页面脚本报错。
        </p>
        <div class="unsupported-browser-requirement"></div>
        <div class="unsupported-browser-actions">
          <a href="https://www.google.cn/chrome/" target="_blank" rel="noreferrer">下载 Chrome</a>
          <a href="https://www.microsoft.com/edge" target="_blank" rel="noreferrer">下载 Edge</a>
          <button type="button">我已升级，刷新页面</button>
        </div>
      </section>
    </main>
  `;

  const strong = app.querySelector('strong');
  if (strong) strong.textContent = currentBrowser;

  const requirement = app.querySelector('.unsupported-browser-requirement');
  if (requirement) {
    requirement.textContent = `最低支持版本：${result.requiredText}`;
  }

  const button = app.querySelector('button');
  button?.addEventListener('click', () => window.location.reload());
}

function setupUnsupportedBrowserStyle() {
  const style = document.createElement('style');
  style.textContent = `
    .unsupported-browser-page {
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 32px;
      color: #172033;
      background:
        radial-gradient(circle at 20% 20%, rgba(22, 119, 255, 0.18), transparent 32%),
        linear-gradient(135deg, #f7fbff 0%, #eef4f8 46%, #f8faf5 100%);
      box-sizing: border-box;
      font-family: "PingFang SC", "Microsoft YaHei", sans-serif;
    }

    .unsupported-browser-card {
      width: min(680px, 100%);
      padding: 40px;
      border: 1px solid rgba(23, 32, 51, 0.08);
      border-radius: 28px;
      background: rgba(255, 255, 255, 0.9);
      box-shadow: 0 24px 70px rgba(30, 52, 78, 0.16);
    }

    .unsupported-browser-kicker {
      margin: 0 0 12px;
      color: #d46b08;
      font-size: 14px;
      font-weight: 700;
      letter-spacing: 0.08em;
    }

    .unsupported-browser-card h1 {
      margin: 0;
      font-size: 30px;
      line-height: 1.3;
    }

    .unsupported-browser-desc {
      margin: 18px 0 0;
      color: #516070;
      font-size: 16px;
      line-height: 1.8;
    }

    .unsupported-browser-requirement {
      margin-top: 18px;
      padding: 14px 16px;
      border-radius: 14px;
      color: #26415f;
      background: #eef6ff;
      font-weight: 600;
    }

    .unsupported-browser-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-top: 28px;
    }

    .unsupported-browser-actions a,
    .unsupported-browser-actions button {
      min-height: 42px;
      padding: 0 18px;
      border: 0;
      border-radius: 999px;
      color: #fff;
      background: #1677ff;
      cursor: pointer;
      font: inherit;
      font-weight: 700;
      line-height: 42px;
      text-decoration: none;
    }

    .unsupported-browser-actions button {
      color: #172033;
      background: #edf1f5;
    }
  `;
  document.head.append(style);
}

function renderStaleResourceRecovery(error?: unknown) {
  const app = document.querySelector('#app');
  if (!app) return;

  app.innerHTML = `
    <main class="stale-resource-page">
      <section class="stale-resource-card">
        <p class="stale-resource-kicker">资源加载异常</p>
        <h1>开发服务资源没有稳定加载</h1>
        <p class="stale-resource-desc">
          当前页面检测到动态脚本或样式资源加载失败。为避免开发期间反复刷新静态资源，系统已停止自动重载。
        </p>
        <div class="stale-resource-reason"></div>
        <div class="stale-resource-actions">
          <button class="primary" type="button" data-action="clear">清理缓存并刷新</button>
          <button type="button" data-action="reload">直接刷新</button>
        </div>
      </section>
    </main>
  `;

  const reason = app.querySelector('.stale-resource-reason');
  if (reason) {
    const message =
      error instanceof Error ? error.message : String(error ?? '');
    reason.textContent = message
      ? `错误信息：${message}`
      : '建议确认前端 dev server 已启动完成，再清理缓存刷新。';
  }

  app.querySelector('[data-action="clear"]')?.addEventListener('click', () => {
    sessionStorage.removeItem(STALE_RESOURCE_RELOAD_STATE_KEY);
    void clearRuntimeCaches().finally(() => window.location.reload());
  });
  app.querySelector('[data-action="reload"]')?.addEventListener('click', () => {
    sessionStorage.removeItem(STALE_RESOURCE_RELOAD_STATE_KEY);
    window.location.reload();
  });
}

function setupStaleResourceStyle() {
  const style = document.createElement('style');
  style.textContent = `
    .stale-resource-page {
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 32px;
      color: #162033;
      background:
        radial-gradient(circle at 18% 18%, rgba(250, 173, 20, 0.2), transparent 30%),
        linear-gradient(135deg, #fffaf0 0%, #f6fbff 48%, #f7f8fa 100%);
      box-sizing: border-box;
      font-family: "PingFang SC", "Microsoft YaHei", sans-serif;
    }

    .stale-resource-card {
      width: min(720px, 100%);
      padding: 40px;
      border: 1px solid rgba(22, 32, 51, 0.08);
      border-radius: 28px;
      background: rgba(255, 255, 255, 0.92);
      box-shadow: 0 24px 70px rgba(30, 52, 78, 0.16);
    }

    .stale-resource-kicker {
      margin: 0 0 12px;
      color: #ad6800;
      font-size: 14px;
      font-weight: 800;
      letter-spacing: 0.08em;
    }

    .stale-resource-card h1 {
      margin: 0;
      font-size: 30px;
      line-height: 1.3;
    }

    .stale-resource-desc,
    .stale-resource-reason {
      margin: 18px 0 0;
      color: #536170;
      font-size: 15px;
      line-height: 1.8;
    }

    .stale-resource-reason {
      padding: 14px 16px;
      border-radius: 14px;
      background: #fff7e6;
      word-break: break-word;
    }

    .stale-resource-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-top: 28px;
    }

    .stale-resource-actions button {
      min-height: 42px;
      padding: 0 18px;
      border: 0;
      border-radius: 999px;
      color: #172033;
      background: #edf1f5;
      cursor: pointer;
      font: inherit;
      font-weight: 700;
      line-height: 42px;
    }

    .stale-resource-actions .primary {
      color: #fff;
      background: #1677ff;
    }
  `;
  document.head.append(style);
}

async function clearRuntimeCaches() {
  if ('serviceWorker' in navigator) {
    const registrations = await navigator.serviceWorker.getRegistrations();
    await Promise.all(
      registrations.map((registration) => registration.unregister()),
    );
  }
  if ('caches' in window) {
    const keys = await caches.keys();
    await Promise.all(keys.map((key) => caches.delete(key)));
  }
}

function readStaleResourceReloadState(): StaleResourceReloadState {
  const now = Date.now();
  try {
    const raw = sessionStorage.getItem(STALE_RESOURCE_RELOAD_STATE_KEY);
    if (!raw) return { count: 0, firstAt: now, lastAt: 0 };
    const state = JSON.parse(raw) as StaleResourceReloadState;
    if (now - state.firstAt > STALE_RESOURCE_RELOAD_WINDOW_MS) {
      return { count: 0, firstAt: now, lastAt: 0 };
    }
    return state;
  } catch {
    return { count: 0, firstAt: now, lastAt: 0 };
  }
}

function writeStaleResourceReloadState(state: StaleResourceReloadState) {
  sessionStorage.setItem(
    STALE_RESOURCE_RELOAD_STATE_KEY,
    JSON.stringify(state),
  );
}

function markRuntimeStable() {
  window.setTimeout(() => {
    sessionStorage.removeItem(STALE_RESOURCE_RELOAD_STATE_KEY);
  }, STALE_RESOURCE_STABLE_RUNTIME_MS);
}

function reloadForStaleResources(error?: unknown) {
  const state = readStaleResourceReloadState();
  if (state.count >= STALE_RESOURCE_MAX_AUTO_RELOADS) {
    setupStaleResourceStyle();
    renderStaleResourceRecovery(error);
    return;
  }

  const now = Date.now();
  writeStaleResourceReloadState({
    count: state.count + 1,
    firstAt: state.firstAt || now,
    lastAt: now,
  });
  void clearRuntimeCaches().finally(() => {
    window.location.reload();
  });
}

function setupStaleResourceRecovery() {
  window.addEventListener('vite:preloadError', (event) => {
    event.preventDefault();
    reloadForStaleResources(event);
  });

  window.addEventListener('unhandledrejection', (event) => {
    if (!isStaleResourceError(event.reason)) return;
    event.preventDefault();
    reloadForStaleResources(event.reason);
  });
}

/**
 * 应用初始化完成之后再进行页面加载渲染
 */
async function initApplication() {
  try {
    setupStaleResourceRecovery();

    const browserSupport = checkBrowserSupport();
    if (!browserSupport.supported) {
      setupUnsupportedBrowserStyle();
      renderUnsupportedBrowser(browserSupport);
      return;
    }

    // name用于指定项目唯一标识
    // 用于区分不同项目的偏好设置以及存储数据的key前缀以及其他一些需要隔离的数据
    const env = import.meta.env.PROD ? 'prod' : 'dev';
    const appVersion = import.meta.env.VITE_APP_VERSION;
    const namespace = `${import.meta.env.VITE_APP_NAMESPACE}-${appVersion}-${env}`;

    // app偏好设置初始化
    await initPreferences({
      extension: preferencesExtension,
      namespace,
      overrides: overridesPreferences,
    });
    // 应用名称来自构建环境变量，避免旧偏好缓存继续显示历史标题。
    updatePreferences({ app: { name: import.meta.env.VITE_APP_TITLE } });
    applyPersistedTimeThemePreference((mode) => {
      updatePreferences({ theme: { mode } });
    });
    updatePreferences({
      tabbar: {
        enable: false,
        keepAlive: false,
        persist: false,
      },
    });

    // 启动应用并挂载
    // vue应用主要逻辑及视图
    const { bootstrap } = await import('./bootstrap');
    await bootstrap(namespace);
    markRuntimeStable();
  } catch (error) {
    console.error('应用初始化失败', error);
    if (isStaleResourceError(error)) {
      setupStaleResourceStyle();
      renderStaleResourceRecovery(error);
    }
  } finally {
    // 初始化失败时也要移除首屏 loading，避免用户只能看到无限加载页。
    unmountGlobalLoading();
  }
}

initApplication();
