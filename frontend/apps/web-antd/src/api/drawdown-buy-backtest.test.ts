import { beforeEach, describe, expect, it, vi } from 'vitest';

import { requestClient } from '#/api/request';

import {
  createDrawdownBuyBacktestShareApi,
  getDrawdownBuyBacktestCoverageApi,
  getDrawdownBuyBacktestMarketDataStatusApi,
  prepareDrawdownBuyBacktestMarketDataApi,
  runDrawdownBuyBacktestApi,
} from './drawdown-buy-backtest';

vi.mock('#/api/request', () => ({
  requestClient: { get: vi.fn(), post: vi.fn() },
}));

describe('api/drawdown-buy-backtest', () => {
  beforeEach(() => {
    vi.mocked(requestClient.get).mockReset();
    vi.mocked(requestClient.post).mockReset();
  });

  it('只使用回撤买入页面专属的准备、状态、覆盖、执行与分享接口', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({});
    vi.mocked(requestClient.post).mockResolvedValue({});
    const payload = {
      drawdown_threshold: 0.02,
      end: '2026-07-20',
      initial_cash: 100_000,
      quantity_per_add: 100,
      start: '2025-07-21',
      symbol: ' 600519 ',
      take_profit_threshold: 0.05,
    };

    await prepareDrawdownBuyBacktestMarketDataApi(' 600519 ');
    await getDrawdownBuyBacktestMarketDataStatusApi(' 600519 ');
    await getDrawdownBuyBacktestCoverageApi(' 600519 ');
    await runDrawdownBuyBacktestApi(payload);
    await createDrawdownBuyBacktestShareApi(payload);

    expect(requestClient.post).toHaveBeenNthCalledWith(
      1,
      '/drawdown-buy-backtests/market-data/prepare/',
      { symbol: '600519' },
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(
      1,
      '/drawdown-buy-backtests/market-data/status/600519/',
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(
      2,
      '/drawdown-buy-backtests/coverage/600519/',
    );
    expect(requestClient.post).toHaveBeenNthCalledWith(
      2,
      '/drawdown-buy-backtests/run/',
      { ...payload, symbol: '600519' },
    );
    expect(requestClient.post).toHaveBeenNthCalledWith(
      3,
      '/drawdown-buy-backtests/shares/',
      { ...payload, symbol: '600519' },
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/dip-buy-backtests/'),
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/position-loss-backtests/'),
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/kline/'),
    );
  });
});
