import type { RouteLocationNormalizedLoaded, Router } from 'vue-router';

import { beforeEach, describe, expect, it, vi } from 'vitest';

const WEBSITE_ID = '123e4567-e89b-42d3-a456-426614174000';
const SHARE_TOKEN = '987e6543-e21b-42d3-a456-426614174999';

function route(
  path: string,
  name: string,
  title: string,
): RouteLocationNormalizedLoaded {
  return { meta: { title }, name, path } as RouteLocationNormalizedLoaded;
}

function captureAppendedScripts() {
  const scripts: HTMLScriptElement[] = [];
  const appendSpy = vi
    .spyOn(document.head, 'append')
    .mockImplementation((...nodes) => {
      for (const node of nodes) {
        if (node instanceof HTMLScriptElement) scripts.push(node);
      }
    });
  return { appendSpy, scripts };
}

function mockConfig(websiteId: unknown = WEBSITE_ID) {
  const fetchMock = vi.fn().mockResolvedValue({
    json: async () => ({ websiteId }),
    ok: true,
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

async function importAnalytics() {
  return import('./page-analytics');
}

describe('全站页面访问统计', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.resetModules();
    document.head.innerHTML = '';
    document.title = '';
    delete window.umami;
  });

  it('读取运行时配置并记录普通页面的路径和标题', async () => {
    const fetchMock = mockConfig();
    const { appendSpy, scripts } = captureAppendedScripts();
    const { trackRoutePageview } = await importAnalytics();
    const visit = trackRoutePageview(
      route('/market/kline', 'KlineMarket', 'K线行情'),
    );

    await vi.waitFor(() => expect(appendSpy).toHaveBeenCalledTimes(1));
    expect(fetchMock).toHaveBeenCalledWith('/analytics/site-config.json', {
      cache: 'no-store',
    });
    const [script] = scripts;
    expect(script?.getAttribute('src')).toBe('/analytics/script.js');
    expect(script?.dataset.websiteId).toBe(WEBSITE_ID);
    expect(script?.dataset.autoTrack).toBe('false');
    expect(script?.dataset.siteAnalytics).toBe('umami');
    expect(script?.defer).toBe(true);

    let sentPayload: Record<string, unknown> | undefined;
    const track = vi.fn((callback) => {
      sentPayload = callback({
        language: 'zh-CN',
        url: '/market/kline?symbol=510300#latest',
        website: WEBSITE_ID,
      });
    });
    window.umami = { track };
    script?.dispatchEvent(new Event('load'));

    await expect(visit).resolves.toBe(true);
    expect(sentPayload).toEqual({
      language: 'zh-CN',
      title: 'K线行情',
      url: '/market/kline',
      website: WEBSITE_ID,
    });
  });

  it('分享页和 404 使用固定路径且不发送动态地址', async () => {
    mockConfig();
    const { scripts } = captureAppendedScripts();
    const { trackRoutePageview } = await importAnalytics();
    const shareVisit = trackRoutePageview(
      route(
        `/backtest/share/${SHARE_TOKEN}`,
        'PublicBacktestShare',
        '公开回测快照',
      ),
    );

    await vi.waitFor(() => expect(scripts).toHaveLength(1));
    const payloads: Record<string, unknown>[] = [];
    window.umami = {
      track: vi.fn((callback) => {
        const payload = callback({ website: WEBSITE_ID });
        payloads.push(payload);
        return payload;
      }),
    };
    scripts[0]?.dispatchEvent(new Event('load'));

    await expect(shareVisit).resolves.toBe(true);
    await expect(
      trackRoutePageview(route('/secret/missing', 'FallbackNotFound', '404')),
    ).resolves.toBe(true);
    expect(payloads).toEqual([
      {
        title: '公开回测快照',
        url: '/backtest/share',
        website: WEBSITE_ID,
      },
      { title: '404', url: '/404', website: WEBSITE_ID },
    ]);
    expect(JSON.stringify(payloads)).not.toContain(SHARE_TOKEN);
    expect(JSON.stringify(payloads)).not.toContain('/secret/missing');
  });

  it('只对成功导航触发统计并覆盖动态权限路由', async () => {
    mockConfig();
    const { scripts } = captureAppendedScripts();
    const { setupPageAnalytics } = await importAnalytics();
    let afterEachHook: Parameters<Router['afterEach']>[0] | undefined;
    const router = {
      afterEach: vi.fn((hook) => {
        afterEachHook = hook;
        return vi.fn();
      }),
    } as unknown as Router;

    setupPageAnalytics(router);
    expect(router.afterEach).toHaveBeenCalledTimes(1);
    const from = route('/auth/login', 'Login', '登录');
    const target = route('/system/users', 'UserManage', '用户管理');
    afterEachHook?.(target, from, new Error('导航已取消') as never);
    await Promise.resolve();
    expect(scripts).toHaveLength(0);

    afterEachHook?.(target, from, undefined);
    await vi.waitFor(() => expect(scripts).toHaveLength(1));
  });

  it('快速连续导航只加载一次配置和脚本但分别记录访问', async () => {
    const fetchMock = mockConfig();
    const { appendSpy, scripts } = captureAppendedScripts();
    const { trackRoutePageview } = await importAnalytics();
    const firstVisit = trackRoutePageview(
      route('/account/profile', 'AccountProfile', '个人资料'),
    );
    const secondVisit = trackRoutePageview(
      route('/backtest/grid', 'GridBacktest', '网格回测'),
    );

    await vi.waitFor(() => expect(appendSpy).toHaveBeenCalledTimes(1));
    const track = vi.fn((callback) => callback({ website: WEBSITE_ID }));
    window.umami = { track };
    scripts[0]?.dispatchEvent(new Event('load'));

    await expect(Promise.all([firstVisit, secondVisit])).resolves.toEqual([
      true,
      true,
    ]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(track).toHaveBeenCalledTimes(2);
  });

  it('配置、脚本或统计调用失败时静默降级并允许重试', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        json: async () => ({ websiteId: 'invalid' }),
        ok: true,
      })
      .mockRejectedValueOnce(new Error('配置接口暂时不可用'))
      .mockResolvedValue({
        json: async () => ({ websiteId: WEBSITE_ID }),
        ok: true,
      });
    vi.stubGlobal('fetch', fetchMock);
    const { appendSpy, scripts } = captureAppendedScripts();
    const { trackRoutePageview } = await importAnalytics();
    const target = route('/auth/login', 'Login', '登录');

    await expect(trackRoutePageview(target)).resolves.toBe(false);
    await expect(trackRoutePageview(target)).resolves.toBe(false);
    const scriptFailure = trackRoutePageview(target);
    await vi.waitFor(() => expect(scripts).toHaveLength(1));
    scripts[0]?.dispatchEvent(new Event('error'));
    await expect(scriptFailure).resolves.toBe(false);

    const trackFailure = trackRoutePageview(target);
    await vi.waitFor(() => expect(appendSpy).toHaveBeenCalledTimes(2));
    window.umami = {
      track: vi.fn(() => {
        throw new Error('统计服务暂时不可用');
      }),
    };
    scripts[1]?.dispatchEvent(new Event('load'));
    await expect(trackFailure).resolves.toBe(false);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });
});
