import { describe, expect, it } from 'vitest';

import {
  compareBoolean,
  compareNullableNumber,
  compareNumber,
} from './drawdown-analysis-table-sorters';

function applyAntTableDirection(
  comparison: number,
  direction: 'ascend' | 'descend',
) {
  return direction === 'descend' ? -comparison : comparison;
}

describe('回撤买点表格排序', () => {
  it('按真实数值和布尔状态比较', () => {
    expect(compareNumber(2, 10)).toBeLessThan(0);
    expect(compareNumber(10, 2)).toBeGreaterThan(0);
    expect(compareBoolean(false, true)).toBeLessThan(0);
    expect(compareBoolean(true, false)).toBeGreaterThan(0);
  });

  it('非空数值按升降序排列', () => {
    const comparison = compareNullableNumber(3, 8, 'ascend');

    expect(applyAntTableDirection(comparison, 'ascend')).toBeLessThan(0);
    expect(applyAntTableDirection(comparison, 'descend')).toBeGreaterThan(0);
  });

  it('空值在升序和降序中都排在非空值之后', () => {
    const ascending = compareNullableNumber(null, 8, 'ascend');
    const descending = compareNullableNumber(null, 8, 'descend');

    expect(applyAntTableDirection(ascending, 'ascend')).toBeGreaterThan(0);
    expect(applyAntTableDirection(descending, 'descend')).toBeGreaterThan(0);
    expect(compareNullableNumber(null, null, 'ascend')).toBe(0);
  });
});
