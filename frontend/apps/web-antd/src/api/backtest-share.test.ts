import { beforeEach, describe, expect, it, vi } from 'vitest';

import { baseRequestClient, requestClient } from '#/api/request';

import { getPublicBacktestShareApi } from './backtest-share';
import { createDipBuyBacktestShareApi } from './dip-buy-backtest';
import { createDrawdownBuyBacktestShareApi } from './drawdown-buy-backtest';
import { createGridBacktestShareApi } from './grid-backtest';
import { createPositionLossBacktestShareApi } from './position-loss-backtest';

vi.mock('#/api/request', () => ({
  baseRequestClient: { get: vi.fn() },
  requestClient: { post: vi.fn() },
}));

const common = {
  end: '2026-07-20',
  initial_cash: 100_000,
  start: '2025-07-21',
  symbol: ' 600519 ',
};

describe('回测快照 API', () => {
  beforeEach(() => {
    vi.mocked(baseRequestClient.get).mockReset();
    vi.mocked(requestClient.post).mockReset();
  });

  it('公开详情使用不触发登录重试的基础客户端', async () => {
    vi.mocked(baseRequestClient.get).mockResolvedValue({ token: 'share-id' });

    await getPublicBacktestShareApi('share-id');

    expect(baseRequestClient.get).toHaveBeenCalledWith(
      '/public/backtest-shares/share-id/',
    );
  });

  it('四个页面分别使用独立分享创建路径', async () => {
    vi.mocked(requestClient.post).mockResolvedValue({ token: 'share-id' });

    await createGridBacktestShareApi({
      ...common,
      grid_mode: 'price',
      initial_position: 0,
      interval: '1d',
      lower_price: 80,
      price_step: 2,
      quantity_per_trade: 100,
      trade_mode: 'quantity',
      upper_price: 120,
    });
    await createDipBuyBacktestShareApi({
      ...common,
      drop_threshold: 0.03,
      quantity_per_add: 100,
      take_profit_threshold: 0.05,
    });
    await createPositionLossBacktestShareApi({
      ...common,
      position_loss_threshold: 0.02,
      quantity_per_add: 100,
      take_profit_threshold: 0.05,
    });
    await createDrawdownBuyBacktestShareApi({
      ...common,
      drawdown_threshold: 0.02,
      quantity_per_add: 100,
      take_profit_threshold: 0.05,
    });

    expect(requestClient.post).toHaveBeenNthCalledWith(
      1,
      '/grid-backtests/shares/',
      expect.objectContaining({ symbol: '600519' }),
    );
    expect(requestClient.post).toHaveBeenNthCalledWith(
      2,
      '/dip-buy-backtests/shares/',
      expect.objectContaining({ symbol: '600519' }),
    );
    expect(requestClient.post).toHaveBeenNthCalledWith(
      3,
      '/position-loss-backtests/shares/',
      expect.objectContaining({ symbol: '600519' }),
    );
    expect(requestClient.post).toHaveBeenNthCalledWith(
      4,
      '/drawdown-buy-backtests/shares/',
      expect.objectContaining({ symbol: '600519' }),
    );
  });
});
