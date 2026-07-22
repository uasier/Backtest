import { beforeEach, describe, expect, it, vi } from 'vitest';

import { requestClient } from '#/api/request';

import {
  getKlineBarsApi,
  getKlineCoverageApi,
  getKlineExtractionStatusApi,
  startKlineExtractionApi,
} from './kline';

vi.mock('#/api/request', () => ({
  requestClient: { get: vi.fn(), post: vi.fn() },
}));

describe('api/kline', () => {
  beforeEach(() => {
    vi.mocked(requestClient.get).mockReset();
    vi.mocked(requestClient.post).mockReset();
  });

  it('提取、状态、覆盖和范围查询使用页面内独立接口', async () => {
    vi.mocked(requestClient.post).mockResolvedValue({ id: 1 });
    vi.mocked(requestClient.get).mockResolvedValue({});

    await startKlineExtractionApi(' 600519 ');
    await getKlineExtractionStatusApi('600519');
    await getKlineCoverageApi('600519');
    await getKlineBarsApi('600519', {
      end: '2025-02-01',
      interval: '15m',
      start: '2025-01-01',
    });

    expect(requestClient.post).toHaveBeenCalledWith('/kline/extractions/', {
      symbol: '600519',
    });
    expect(requestClient.get).toHaveBeenNthCalledWith(
      1,
      '/kline/extractions/600519/',
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(
      2,
      '/kline/600519/coverage/',
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(3, '/kline/600519/', {
      params: {
        end: '2025-02-01',
        interval: '15m',
        start: '2025-01-01',
      },
    });
  });
});
