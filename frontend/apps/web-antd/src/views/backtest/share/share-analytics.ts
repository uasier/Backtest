interface GoatCounterApi {
  count(options: { path: string; title: string }): void;
}

declare global {
  interface Window {
    goatcounter?: GoatCounterApi;
  }
}

const ANALYTICS_ENDPOINT = '/analytics/count';
const ANALYTICS_SCRIPT_PATH = '/analytics/count.js';
const ANALYTICS_SCRIPT_SELECTOR = 'script[data-share-analytics="goatcounter"]';
const SHARE_PAGE_PATH = '/backtest/share';
const SHARE_PAGE_TITLE = '公开回测快照';

let scriptLoading: Promise<boolean> | undefined;

function hasGoatCounterApi() {
  return typeof window.goatcounter?.count === 'function';
}

function loadGoatCounter() {
  if (hasGoatCounterApi()) return Promise.resolve(true);
  if (scriptLoading) return scriptLoading;

  const existingScript = document.querySelector<HTMLScriptElement>(
    ANALYTICS_SCRIPT_SELECTOR,
  );
  if (existingScript?.dataset.analyticsLoaded === 'true') {
    return Promise.resolve(false);
  }

  const script = existingScript ?? document.createElement('script');
  if (!existingScript) {
    script.async = true;
    script.src = ANALYTICS_SCRIPT_PATH;
    script.dataset.goatcounter = ANALYTICS_ENDPOINT;
    script.dataset.goatcounterSettings = JSON.stringify({
      no_events: true,
      no_onload: true,
    });
    script.dataset.shareAnalytics = 'goatcounter';
  }

  scriptLoading = new Promise<boolean>((resolve) => {
    script.addEventListener(
      'load',
      () => {
        script.dataset.analyticsLoaded = 'true';
        resolve(hasGoatCounterApi());
      },
      { once: true },
    );
    script.addEventListener(
      'error',
      () => {
        script.remove();
        scriptLoading = undefined;
        resolve(false);
      },
      { once: true },
    );
    if (!existingScript) document.head.append(script);
  });

  return scriptLoading;
}

async function trackPublicBacktestShareVisit() {
  try {
    if (!(await loadGoatCounter())) return false;
    const counter = window.goatcounter;
    if (!counter) return false;
    counter.count({
      path: SHARE_PAGE_PATH,
      title: SHARE_PAGE_TITLE,
    });
    return true;
  } catch {
    return false;
  }
}

export { trackPublicBacktestShareVisit };
