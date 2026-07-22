import { describe, expect, it } from 'vitest';

import {
  clampDateRange,
  clampTimestampRangeToData,
  klineMinimumBarSpacing,
  logicalRangeToTimestampRange,
  selectKlineInterval,
  shanghaiDateFromTimestamp,
} from './interval';

describe('k线可见范围粒度', () => {
  it('一天、一个月、一年和五年使用约定周期', () => {
    expect(selectKlineInterval('2026-07-20', '2026-07-20')).toBe('1m');
    expect(selectKlineInterval('2026-06-20', '2026-07-20')).toBe('15m');
    expect(selectKlineInterval('2025-07-21', '2026-07-20')).toBe('1d');
    expect(selectKlineInterval('2021-07-20', '2026-07-20')).toBe('1d');
  });

  it('上海时间转换和覆盖范围裁剪保持稳定', () => {
    expect(shanghaiDateFromTimestamp(1_721_427_060)).toBe('2024-07-20');
    expect(
      clampDateRange('2020-01-01', '2030-01-01', '2021-07-20', '2026-07-20'),
    ).toEqual({ end: '2026-07-20', start: '2021-07-20' });
  });

  it('缩放逻辑范围越界时吸附到首末真实数据', () => {
    expect(logicalRangeToTimestampRange([1000, 1060, 1120], -1, 3)).toEqual({
      end: 1120,
      start: 1000,
    });
    expect(logicalRangeToTimestampRange([1000, 1060], -3, -1)).toBeNull();
  });

  it('区间内使用真实时间戳插值避免午休偏移', () => {
    expect(
      logicalRangeToTimestampRange([1000, 1060, 4660, 4720], 0.5, 2.5),
    ).toEqual({
      end: 4690,
      start: 1030,
    });
  });

  it('请求视窗只能落在首末真实K线时间内', () => {
    const timestamps = [1000, 1060, 1120, 1180];

    expect(clampTimestampRangeToData(timestamps, 900, 1300)).toEqual({
      end: 1180,
      start: 1000,
    });
    expect(clampTimestampRangeToData(timestamps, 1030, 1150)).toEqual({
      end: 1120,
      start: 1060,
    });
    expect(clampTimestampRangeToData([], 900, 1300)).toBeNull();
    expect(clampTimestampRangeToData([1000], 900, 1300)).toBeNull();
    expect(clampTimestampRangeToData([1000, 2000], 1100, 1900)).toBeNull();
  });

  it('按图表宽度与K线数量限制缩小范围', () => {
    expect(klineMinimumBarSpacing(800, 100)).toBe(8);
    expect(klineMinimumBarSpacing(240, 3)).toBe(80);
    expect(klineMinimumBarSpacing(800, 0)).toBe(0.5);
    expect(klineMinimumBarSpacing(Number.NaN, 10)).toBe(0.5);
  });
});
