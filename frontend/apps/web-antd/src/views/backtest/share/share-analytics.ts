type UmamiPageviewProperties = Record<string, unknown> & {
  title?: string;
  url?: string;
};

interface UmamiApi {
  track(
    callback: (properties: UmamiPageviewProperties) => UmamiPageviewProperties,
  ): Promise<unknown> | unknown;
}

declare global {
  interface Window {
    umami?: UmamiApi;
  }
}

const ANALYTICS_CONFIG_PATH = '/analytics/share-config.json';
const ANALYTICS_SCRIPT_PATH = '/analytics/script.js';
const ANALYTICS_SCRIPT_SELECTOR = 'script[data-share-analytics="umami"]';
const SHARE_PAGE_PATH = '/backtest/share';
const SHARE_PAGE_TITLE = '公开回测快照';
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

let configuredWebsiteId: string | undefined;
let configLoading: Promise<string | undefined> | undefined;
let scriptLoading: Promise<boolean> | undefined;

function hasUmamiApi() {
  return typeof window.umami?.track === 'function';
}

async function loadWebsiteId() {
  if (configuredWebsiteId) return configuredWebsiteId;
  if (configLoading) return configLoading;

  configLoading = fetch(ANALYTICS_CONFIG_PATH, { cache: 'no-store' })
    .then(async (response) => {
      if (!response.ok) return undefined;
      const payload = (await response.json()) as { websiteId?: unknown };
      if (
        typeof payload.websiteId !== 'string' ||
        !UUID_PATTERN.test(payload.websiteId)
      ) {
        return undefined;
      }
      configuredWebsiteId = payload.websiteId;
      return configuredWebsiteId;
    })
    .catch(() => undefined)
    .then((websiteId) => {
      if (!websiteId) configLoading = undefined;
      return websiteId;
    });

  return configLoading;
}

function loadUmami(websiteId: string) {
  if (hasUmamiApi()) return Promise.resolve(true);
  if (scriptLoading) return scriptLoading;

  const existingScript = document.querySelector<HTMLScriptElement>(
    ANALYTICS_SCRIPT_SELECTOR,
  );
  const script = existingScript ?? document.createElement('script');
  if (!existingScript) {
    script.defer = true;
    script.src = ANALYTICS_SCRIPT_PATH;
    script.dataset.websiteId = websiteId;
    script.dataset.autoTrack = 'false';
    script.dataset.shareAnalytics = 'umami';
  }

  scriptLoading = new Promise<boolean>((resolve) => {
    script.addEventListener(
      'load',
      () => {
        const loaded = hasUmamiApi();
        script.dataset.analyticsLoaded = String(loaded);
        if (!loaded) {
          script.remove();
          scriptLoading = undefined;
        }
        resolve(loaded);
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
    const websiteId = await loadWebsiteId();
    if (!websiteId || !(await loadUmami(websiteId))) return false;
    const analytics = window.umami;
    if (!analytics) return false;
    await analytics.track((properties) => ({
      ...properties,
      title: SHARE_PAGE_TITLE,
      url: SHARE_PAGE_PATH,
    }));
    return true;
  } catch {
    return false;
  }
}

export { trackPublicBacktestShareVisit };
