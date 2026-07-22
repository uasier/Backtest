import { beforeEach, describe, expect, it, vi } from 'vitest';

const WEBSITE_ID = '123e4567-e89b-42d3-a456-426614174000';
const SHARE_TOKEN = '987e6543-e21b-42d3-a456-426614174999';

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

async function importTracker() {
  return import('./share-analytics');
}

describe('公开分享页访问统计', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.resetModules();
    document.head.innerHTML = '';
    delete window.umami;
  });

  it('读取运行时配置并通过 Umami 只上报固定分享页标识', async () => {
    const fetchMock = mockConfig();
    const { appendSpy, scripts } = captureAppendedScripts();
    const { trackPublicBacktestShareVisit } = await importTracker();
    const visit = trackPublicBacktestShareVisit();

    await vi.waitFor(() => expect(appendSpy).toHaveBeenCalledTimes(1));
    expect(fetchMock).toHaveBeenCalledWith('/analytics/share-config.json', {
      cache: 'no-store',
    });
    const [script] = scripts;
    expect(script?.getAttribute('src')).toBe('/analytics/script.js');
    expect(script?.dataset.websiteId).toBe(WEBSITE_ID);
    expect(script?.dataset.autoTrack).toBe('false');
    expect(script?.dataset.shareAnalytics).toBe('umami');
    expect(script?.defer).toBe(true);

    let sentPayload: Record<string, unknown> | undefined;
    const track = vi.fn((callback) => {
      sentPayload = callback({
        title: '包含令牌的原始页面',
        url: `/backtest/share/${SHARE_TOKEN}`,
        website: WEBSITE_ID,
      });
    });
    window.umami = { track };
    script?.dispatchEvent(new Event('load'));

    await expect(visit).resolves.toBe(true);
    expect(sentPayload).toEqual({
      title: '公开回测快照',
      url: '/backtest/share',
      website: WEBSITE_ID,
    });
    expect(JSON.stringify(sentPayload)).not.toContain(SHARE_TOKEN);
  });

  it('并发访问只请求一次配置和脚本但分别记录页面访问', async () => {
    const fetchMock = mockConfig();
    const { appendSpy, scripts } = captureAppendedScripts();
    const { trackPublicBacktestShareVisit } = await importTracker();
    const firstVisit = trackPublicBacktestShareVisit();
    const secondVisit = trackPublicBacktestShareVisit();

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

  it('配置无效或读取失败时静默降级并允许后续重试', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        json: async () => ({ websiteId: 'invalid' }),
        ok: true,
      })
      .mockRejectedValueOnce(new Error('配置接口暂时不可用'))
      .mockResolvedValueOnce({
        json: async () => ({ websiteId: WEBSITE_ID }),
        ok: true,
      });
    vi.stubGlobal('fetch', fetchMock);
    const { scripts } = captureAppendedScripts();
    const { trackPublicBacktestShareVisit } = await importTracker();

    await expect(trackPublicBacktestShareVisit()).resolves.toBe(false);
    await expect(trackPublicBacktestShareVisit()).resolves.toBe(false);
    const recoveredVisit = trackPublicBacktestShareVisit();
    await vi.waitFor(() => expect(scripts).toHaveLength(1));
    window.umami = { track: vi.fn() };
    scripts[0]?.dispatchEvent(new Event('load'));

    await expect(recoveredVisit).resolves.toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('脚本加载或统计调用失败时静默降级并允许后续重试', async () => {
    mockConfig();
    const { appendSpy, scripts } = captureAppendedScripts();
    const { trackPublicBacktestShareVisit } = await importTracker();
    const failedVisit = trackPublicBacktestShareVisit();

    await vi.waitFor(() => expect(scripts).toHaveLength(1));
    scripts[0]?.dispatchEvent(new Event('error'));
    await expect(failedVisit).resolves.toBe(false);

    const retryVisit = trackPublicBacktestShareVisit();
    await vi.waitFor(() => expect(appendSpy).toHaveBeenCalledTimes(2));
    const track = vi.fn(() => {
      throw new Error('统计服务暂时不可用');
    });
    window.umami = { track };
    scripts[1]?.dispatchEvent(new Event('load'));

    await expect(retryVisit).resolves.toBe(false);
    expect(track).toHaveBeenCalledTimes(1);
  });
});
