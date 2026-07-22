import { beforeEach, describe, expect, it, vi } from 'vitest';

import { requestClient } from '#/api/request';

import {
  getPositionLossBacktestCoverageApi,
  getPositionLossBacktestMarketDataStatusApi,
  preparePositionLossBacktestMarketDataApi,
  runPositionLossBacktestApi,
} from './position-loss-backtest';

vi.mock('#/api/request', () => ({
  requestClient: { get: vi.fn(), post: vi.fn() },
}));

describe('api/position-loss-backtest', () => {
  beforeEach(() => {
    vi.mocked(requestClient.get).mockReset();
    vi.mocked(requestClient.post).mockReset();
  });

  it('只使用持仓亏损加仓页面专属的准备、状态、覆盖与执行接口', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({});
    vi.mocked(requestClient.post).mockResolvedValue({});
    const payload = {
      end: '2026-07-20',
      initial_cash: 100_000,
      position_loss_threshold: 0.02,
      quantity_per_add: 100,
      start: '2025-07-21',
      symbol: ' 600519 ',
      take_profit_threshold: 0.05,
    };

    await preparePositionLossBacktestMarketDataApi(' 600519 ');
    await getPositionLossBacktestMarketDataStatusApi(' 600519 ');
    await getPositionLossBacktestCoverageApi(' 600519 ');
    await runPositionLossBacktestApi(payload);

    expect(requestClient.post).toHaveBeenNthCalledWith(
      1,
      '/position-loss-backtests/market-data/prepare/',
      { symbol: '600519' },
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(
      1,
      '/position-loss-backtests/market-data/status/600519/',
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(
      2,
      '/position-loss-backtests/coverage/600519/',
    );
    expect(requestClient.post).toHaveBeenNthCalledWith(
      2,
      '/position-loss-backtests/run/',
      {
        ...payload,
        symbol: '600519',
      },
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/dip-buy-backtests/'),
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/grid-backtests/'),
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/kline/'),
    );
  });
});
