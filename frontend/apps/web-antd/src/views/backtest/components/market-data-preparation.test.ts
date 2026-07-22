import type { MarketDataExtraction } from '#/api';

import { describe, expect, it, vi } from 'vitest';

import {
  MarketDataPreparationCancelledError,
  prepareBacktestMarketData,
} from './market-data-preparation';

function extraction(
  status: MarketDataExtraction['status'],
  overrides: Partial<MarketDataExtraction> = {},
): MarketDataExtraction {
  return {
    completed_days: 0,
    created_at: '2026-07-22T00:00:00+08:00',
    error: '',
    exchange: 'SH',
    id: 1,
    instrument_name: '贵州茅台',
    message: '',
    progress_percent: 0,
    requested_end: '2026-07-22',
    requested_start: '2021-07-22',
    status,
    symbol: '600519',
    total_days: 0,
    updated_at: '2026-07-22T00:00:00+08:00',
    ...overrides,
  };
}

describe('回测行情统一准备状态机', () => {
  it('已有数据已是最新时立即完成且不轮询', async () => {
    const prepare = vi.fn().mockResolvedValue(extraction('succeeded'));
    const status = vi.fn();

    const result = await prepareBacktestMarketData(
      { prepare, status },
      '600519',
    );

    expect(result.degraded).toBe(false);
    expect(status).not.toHaveBeenCalled();
  });

  it('首次提取或增量更新时持续轮询到成功', async () => {
    const statuses = [
      extraction('running', { progress_percent: 50 }),
      extraction('succeeded', { progress_percent: 100 }),
    ];
    const onStatus = vi.fn();
    const status = vi
      .fn()
      .mockResolvedValueOnce(statuses[0])
      .mockResolvedValueOnce(statuses[1]);

    const result = await prepareBacktestMarketData(
      {
        prepare: vi.fn().mockResolvedValue(extraction('queued')),
        status,
      },
      '600519',
      { onStatus, pause: async () => {} },
    );

    expect(result.extraction.status).toBe('succeeded');
    expect(status).toHaveBeenCalledTimes(2);
    expect(onStatus).toHaveBeenCalledTimes(3);
  });

  it('增量更新失败但旧快照可用时返回降级结果', async () => {
    const failed = extraction('failed', {
      available_coverage: {
        actual_end_date: '2026-07-21',
        actual_start_date: '2021-07-21',
        adjustment: '未复权',
        requested_end_date: '2026-07-22',
        requested_start_date: '2021-07-22',
        timezone: 'Asia/Shanghai',
      },
      error: '增量节点不可用',
    });

    const result = await prepareBacktestMarketData(
      { prepare: vi.fn().mockResolvedValue(failed), status: vi.fn() },
      '600519',
    );

    expect(result).toEqual({ degraded: true, extraction: failed });
  });

  it('首次提取失败且没有旧快照时抛出明确错误', async () => {
    await expect(
      prepareBacktestMarketData(
        {
          prepare: vi
            .fn()
            .mockResolvedValue(extraction('failed', { error: '节点不可用' })),
          status: vi.fn(),
        },
        '600519',
      ),
    ).rejects.toThrow('节点不可用');
  });

  it('证券切换后取消旧轮询且不再查询状态', async () => {
    let cancelled = false;
    const status = vi.fn();

    await expect(
      prepareBacktestMarketData(
        { prepare: vi.fn().mockResolvedValue(extraction('queued')), status },
        '600519',
        {
          cancelled: () => cancelled,
          pause: async () => {
            cancelled = true;
          },
        },
      ),
    ).rejects.toBeInstanceOf(MarketDataPreparationCancelledError);
    expect(status).not.toHaveBeenCalled();
  });
});
