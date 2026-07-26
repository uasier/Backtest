import { beforeEach, describe, expect, it, vi } from 'vitest';

import { requestClient } from '#/api/request';

import {
  getGridBacktestCoverageApi,
  getGridBacktestMarketDataStatusApi,
  prepareGridBacktestMarketDataApi,
  runGridBacktestApi,
} from './grid-backtest';

vi.mock('#/api/request', () => ({
  requestClient: { get: vi.fn(), post: vi.fn() },
}));

describe('api/grid-backtest', () => {
  beforeEach(() => {
    vi.mocked(requestClient.get).mockReset();
    vi.mocked(requestClient.post).mockReset();
  });

  it('只使用网格回测页面专属的准备、状态、覆盖与执行接口', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({});
    vi.mocked(requestClient.post).mockResolvedValue({});
    const payload = {
      end: '2026-07-20',
      grid_mode: 'price' as const,
      initial_cash: 100_000,
      initial_position: 0,
      interval: '1d' as const,
      lower_price: 8,
      price_step: 1,
      quantity_per_trade: 100,
      start: '2025-07-21',
      symbol: ' 600519 ',
      trade_mode: 'quantity' as const,
      upper_price: 12,
    };

    await prepareGridBacktestMarketDataApi(' 600519 ');
    await getGridBacktestMarketDataStatusApi(' 600519 ');
    await getGridBacktestCoverageApi(' 600519 ');
    await runGridBacktestApi(payload);

    expect(requestClient.post).toHaveBeenNthCalledWith(
      1,
      '/grid-backtests/market-data/prepare/',
      { symbol: '600519' },
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(
      1,
      '/grid-backtests/market-data/status/600519/',
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(
      2,
      '/grid-backtests/coverage/600519/',
    );
    expect(requestClient.post).toHaveBeenNthCalledWith(
      2,
      '/grid-backtests/run/',
      {
        ...payload,
        symbol: '600519',
      },
    );
    expect(requestClient.post).not.toHaveBeenCalledWith(
      '/grid-backtests/run/',
      expect.objectContaining({ commission_rate: expect.anything() }),
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/kline/'),
    );
  });
});
