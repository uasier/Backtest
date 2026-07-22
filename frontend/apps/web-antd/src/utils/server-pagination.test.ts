import { describe, expect, it } from 'vitest';

import { resolveServerPaginationChange } from './server-pagination';

describe('服务端分页状态', () => {
  it('点击页码时保留每页条数并切换当前页', () => {
    expect(
      resolveServerPaginationChange({ current: 1, pageSize: 20 }, 2, 20),
    ).toEqual({ current: 2, pageSize: 20 });
  });

  it('修改每页条数时回到第一页', () => {
    expect(
      resolveServerPaginationChange({ current: 4, pageSize: 20 }, 4, 50),
    ).toEqual({ current: 1, pageSize: 50 });
  });

  it('分页控件返回无效值时保留已有状态', () => {
    expect(
      resolveServerPaginationChange({ current: 3, pageSize: 20 }, 0, 0),
    ).toEqual({ current: 3, pageSize: 20 });
  });
});
