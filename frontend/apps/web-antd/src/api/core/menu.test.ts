import { beforeEach, describe, expect, it, vi } from 'vitest';

import { requestClient } from '#/api/request';

import { getAllMenusApi } from './menu';

vi.mock('#/api/request', () => ({
  requestClient: {
    get: vi.fn(),
  },
}));

describe('api/core/menu', () => {
  beforeEach(() => {
    vi.mocked(requestClient.get).mockReset();
  });

  it('getAllMenusApi 调用后端菜单接口', async () => {
    vi.mocked(requestClient.get).mockResolvedValue([
      { meta: { title: '系统管理' }, name: 'System', path: '/system' },
    ]);

    const menus = await getAllMenusApi();

    expect(requestClient.get).toHaveBeenCalledWith('/menu/all');
    expect(menus).toHaveLength(1);
  });
});
