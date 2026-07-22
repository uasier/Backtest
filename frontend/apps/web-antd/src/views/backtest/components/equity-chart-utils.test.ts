import { describe, expect, it } from 'vitest';

import {
  equityMinimumBarSpacing,
  equityTradeMarkers,
} from './equity-chart-utils';

describe('权益图成交标记', () => {
  it('按实际成交时间生成 B/S 标记并保留同时点多笔成交', () => {
    const markers = equityTradeMarkers(
      [
        { side: 'sell', time: 2_000 },
        { side: 'buy', time: 1_000 },
        { side: 'buy', time: 2_000 },
      ],
      new Set([1_000, 2_000]),
    );

    expect(markers).toHaveLength(3);
    expect(markers.map((marker) => marker.text)).toEqual(['B', 'S', 'B']);
    expect(markers.map((marker) => marker.time)).toEqual([1_000, 2_000, 2_000]);
    expect(markers[0]).toMatchObject({
      color: '#16a34a',
      position: 'belowBar',
      shape: 'arrowUp',
    });
    expect(markers[1]).toMatchObject({
      color: '#dc2626',
      position: 'aboveBar',
      shape: 'arrowDown',
    });
  });

  it('不为权益数据之外的成交时间生成标记', () => {
    expect(
      equityTradeMarkers(
        [
          { side: 'buy', time: 1_000 },
          { side: 'sell', time: 3_000 },
        ],
        new Set([1_000, 2_000]),
      ),
    ).toHaveLength(1);
  });
});

describe('权益图时间轴缩放下限', () => {
  it('按可见宽度与数据点数限制缩小范围', () => {
    expect(equityMinimumBarSpacing(800, 100)).toBe(8);
    expect(equityMinimumBarSpacing(240, 3)).toBe(80);
  });

  it('数据或宽度无效时回退到库的安全下限', () => {
    expect(equityMinimumBarSpacing(800, 0)).toBe(0.5);
    expect(equityMinimumBarSpacing(0, 10)).toBe(0.5);
    expect(equityMinimumBarSpacing(Number.NaN, 10)).toBe(0.5);
  });
});
