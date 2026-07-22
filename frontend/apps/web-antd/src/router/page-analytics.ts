import type { RouteLocationNormalizedLoaded, Router } from 'vue-router';

// 拼写检查术语白名单：cspell:ignore umami

type AnalyticsRoute = Pick<
  RouteLocationNormalizedLoaded,
  'meta' | 'name' | 'path'
>;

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

const ANALYTICS_CONFIG_PATH = '/analytics/site-config.json';
const ANALYTICS_SCRIPT_PATH = '/analytics/script.js';
const ANALYTICS_SCRIPT_SELECTOR = 'script[data-site-analytics="umami"]';
const ROUTE_PATH_OVERRIDES: Readonly<Record<string, string>> = {
  FallbackNotFound: '/404',
  PublicBacktestShare: '/backtest/share',
};
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

let configuredWebsiteId: string | undefined;
let configLoading: Promise<string | undefined> | undefined;
let scriptLoading: Promise<boolean> | undefined;

function hasUmamiApi() {
  return typeof window.umami?.track === 'function';
}

function resolveAnalyticsPage(route: AnalyticsRoute) {
  const routeName = typeof route.name === 'string' ? route.name : '';
  const url = ROUTE_PATH_OVERRIDES[routeName] ?? route.path ?? '/';
  const metaTitle = route.meta.title;
  const title =
    (typeof metaTitle === 'string' && metaTitle.trim()) ||
    document.title.trim() ||
    routeName ||
    url;
  return { title, url };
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
    script.dataset.autoTrack = 'false';
    script.dataset.siteAnalytics = 'umami';
    script.dataset.websiteId = websiteId;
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

async function trackRoutePageview(route: AnalyticsRoute) {
  try {
    const websiteId = await loadWebsiteId();
    if (!websiteId || !(await loadUmami(websiteId))) return false;
    const analytics = window.umami;
    if (!analytics) return false;
    const page = resolveAnalyticsPage(route);
    await analytics.track((properties) => ({ ...properties, ...page }));
    return true;
  } catch {
    return false;
  }
}

function setupPageAnalytics(router: Router) {
  router.afterEach((to, _from, failure) => {
    if (!failure) void trackRoutePageview(to);
  });
}

export { resolveAnalyticsPage, setupPageAnalytics, trackRoutePageview };
