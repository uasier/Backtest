import { describe, expect, it } from 'vitest';

import { equityTooltipLeft } from './equity-tooltip';

describe('权益曲线悬停浮层定位', () => {
  it('空间充足时显示在光标右侧', () => {
    expect(equityTooltipLeft(100, 800)).toBe(116);
  });

  it('接近右边缘时切换到光标左侧', () => {
    expect(equityTooltipLeft(700, 800)).toBe(424);
  });

  it('窄容器和越界坐标始终保留安全边距', () => {
    expect(equityTooltipLeft(100, 240)).toBe(12);
    expect(equityTooltipLeft(-100, 800)).toBe(12);
    expect(equityTooltipLeft(2_000, 800)).toBe(528);
  });
});
