import type { DrawdownAnalysisBuyPoint } from '#/api';

import { describe, expect, it } from 'vitest';

import {
  analysisMinimumBarSpacing,
  drawdownBuyMarkers,
  TARGET_REACHED_COLOR,
  TARGET_UNREACHED_COLOR,
  targetTradingDayBars,
} from './drawdown-analysis-chart-utils';

function buyPoint(
  time: number,
  overrides: Partial<DrawdownAnalysisBuyPoint> = {},
): DrawdownAnalysisBuyPoint {
  return {
    buy_price: 90,
    drawdown: 0.1,
    observed_trading_days: 3,
    peak_close: 100,
    peak_time: time - 86_400,
    target_close: 100,
    target_price: 99,
    target_reached: true,
    target_time: time + 86_400,
    time,
    trading_days_to_target: 1,
    ...overrides,
  };
}

describe('回撤收益分析图表数据', () => {
  it('按日期生成回撤买点标记，并过滤折线范围之外的数据', () => {
    const markers = drawdownBuyMarkers(
      [buyPoint(2000), buyPoint(1000), buyPoint(3000)],
      new Set([1000, 2000]),
    );

    expect(markers).toHaveLength(2);
    expect(markers.map((marker) => marker.time)).toEqual([1000, 2000]);
    expect(markers[0]).toMatchObject({
      color: '#ea580c',
      position: 'atPriceMiddle',
      price: 10,
      shape: 'circle',
    });
  });

  it('达标柱展示所需交易日，未达标柱展示已观察交易日', () => {
    const bars = targetTradingDayBars([
      buyPoint(2000, {
        observed_trading_days: 12,
        target_close: null,
        target_reached: false,
        target_time: null,
        trading_days_to_target: null,
      }),
      buyPoint(1000, { trading_days_to_target: 5 }),
    ]);

    expect(bars).toEqual([
      {
        color: TARGET_REACHED_COLOR,
        time: 1000,
        value: 5,
      },
      {
        color: TARGET_UNREACHED_COLOR,
        time: 2000,
        value: 12,
      },
    ]);
  });
});

describe('回撤收益分析图表时间轴', () => {
  it('按宽度和点数计算最小柱间距，并处理无效输入', () => {
    expect(analysisMinimumBarSpacing(600, 100)).toBe(6);
    expect(analysisMinimumBarSpacing(200, 1000)).toBe(0.5);
    expect(analysisMinimumBarSpacing(600, 0)).toBe(0.5);
    expect(analysisMinimumBarSpacing(Number.NaN, 10)).toBe(0.5);
  });
});
