import { beforeEach, describe, expect, it, vi } from 'vitest';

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

async function importTracker() {
  return import('./share-analytics');
}

describe('公开分享页访问统计', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.resetModules();
    document.head.innerHTML = '';
    delete window.goatcounter;
  });

  it('通过同源端点加载 GoatCounter 并只上报固定分享页标识', async () => {
    const { appendSpy, scripts } = captureAppendedScripts();
    const { trackPublicBacktestShareVisit } = await importTracker();
    const visit = trackPublicBacktestShareVisit();

    expect(appendSpy).toHaveBeenCalledTimes(1);
    expect(scripts).toHaveLength(1);
    const [script] = scripts;
    expect(script).toBeTruthy();
    expect(script?.getAttribute('src')).toBe('/analytics/count.js');
    expect(script?.dataset.goatcounter).toBe('/analytics/count');
    expect(script?.dataset.goatcounterSettings).toBe(
      '{"no_events":true,"no_onload":true}',
    );
    expect(script?.async).toBe(true);

    const count = vi.fn<(options: { path: string; title: string }) => void>();
    window.goatcounter = { count };
    script?.dispatchEvent(new Event('load'));

    await expect(visit).resolves.toBe(true);
    expect(count).toHaveBeenCalledWith({
      path: '/backtest/share',
      title: '公开回测快照',
    });
    expect(JSON.stringify(count.mock.calls)).not.toContain(
      '123e4567-e89b-12d3-a456-426614174000',
    );
  });

  it('并发访问只加载一个脚本但分别记录页面访问', async () => {
    const { appendSpy, scripts } = captureAppendedScripts();
    const { trackPublicBacktestShareVisit } = await importTracker();
    const firstVisit = trackPublicBacktestShareVisit();
    const secondVisit = trackPublicBacktestShareVisit();

    expect(appendSpy).toHaveBeenCalledTimes(1);
    const count = vi.fn<(options: { path: string; title: string }) => void>();
    window.goatcounter = { count };
    scripts[0]?.dispatchEvent(new Event('load'));

    await expect(Promise.all([firstVisit, secondVisit])).resolves.toEqual([
      true,
      true,
    ]);
    expect(count).toHaveBeenCalledTimes(2);
  });

  it('脚本加载或统计调用失败时静默降级并允许后续重试', async () => {
    const { appendSpy, scripts } = captureAppendedScripts();
    const { trackPublicBacktestShareVisit } = await importTracker();
    const failedVisit = trackPublicBacktestShareVisit();

    scripts[0]?.dispatchEvent(new Event('error'));
    await expect(failedVisit).resolves.toBe(false);

    const retryVisit = trackPublicBacktestShareVisit();
    expect(appendSpy).toHaveBeenCalledTimes(2);
    const count = vi.fn((_options: { path: string; title: string }) => {
      throw new Error('统计服务暂时不可用');
    });
    window.goatcounter = { count };
    scripts[1]?.dispatchEvent(new Event('load'));

    await expect(retryVisit).resolves.toBe(false);
    expect(count).toHaveBeenCalledTimes(1);
  });
});
