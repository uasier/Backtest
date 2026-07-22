import { beforeEach, describe, expect, it, vi } from 'vitest';

import { requestClient } from '#/api/request';

import { getMyTradingFeesApi, updateMyTradingFeesApi } from './trading-fees';

vi.mock('#/api/request', () => ({
  requestClient: { get: vi.fn(), put: vi.fn() },
}));

describe('api/trading-fees', () => {
  beforeEach(() => {
    vi.mocked(requestClient.get).mockReset();
    vi.mocked(requestClient.put).mockReset();
  });

  it('只使用交易费用设置页面专属接口', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({});
    vi.mocked(requestClient.put).mockResolvedValue({});
    const payload = {
      commission_rate: 0.000_18,
      min_commission: 2.5,
      slippage_rate: 0.0002,
      stamp_duty_rate: 0.0005,
    };

    await getMyTradingFeesApi();
    await updateMyTradingFeesApi(payload);

    expect(requestClient.get).toHaveBeenCalledWith('/trading-fees/me/');
    expect(requestClient.put).toHaveBeenCalledWith(
      '/trading-fees/me/',
      payload,
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/grid-backtests/'),
    );
    expect(requestClient.get).not.toHaveBeenCalledWith(
      expect.stringContaining('/dip-buy-backtests/'),
    );
  });
});
