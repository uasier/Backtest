import { beforeEach, describe, expect, it, vi } from 'vitest';

import { requestClient } from '#/api/request';

import {
  getDrawdownAnalysisCoverageApi,
  getDrawdownAnalysisMarketDataStatusApi,
  prepareDrawdownAnalysisMarketDataApi,
  runDrawdownAnalysisApi,
} from './drawdown-analysis';

vi.mock('#/api/request', () => ({
  requestClient: { get: vi.fn(), post: vi.fn() },
}));

describe('api/drawdown-analysis', () => {
  beforeEach(() => {
    vi.mocked(requestClient.get).mockReset();
    vi.mocked(requestClient.post).mockReset();
  });

  it('只使用回撤收益分析页面专属的准备、状态、覆盖与执行接口', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({});
    vi.mocked(requestClient.post).mockResolvedValue({});
    const payload = {
      drawdown_threshold: 0.1,
      end: '2026-07-20',
      start: '2021-07-20',
      symbol: ' 510300 ',
      target_return: 0.1,
    };

    await prepareDrawdownAnalysisMarketDataApi(' 510300 ');
    await getDrawdownAnalysisMarketDataStatusApi(' 510300 ');
    await getDrawdownAnalysisCoverageApi(' 510300 ');
    await runDrawdownAnalysisApi(payload);

    expect(requestClient.post).toHaveBeenNthCalledWith(
      1,
      '/drawdown-analyses/market-data/prepare/',
      { symbol: '510300' },
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(
      1,
      '/drawdown-analyses/market-data/status/510300/',
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(
      2,
      '/drawdown-analyses/coverage/510300/',
    );
    expect(requestClient.post).toHaveBeenNthCalledWith(
      2,
      '/drawdown-analyses/run/',
      { ...payload, symbol: '510300' },
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/drawdown-buy-backtests/'),
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/kline/'),
    );
  });
});
