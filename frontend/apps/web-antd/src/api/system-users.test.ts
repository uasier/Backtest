import { beforeEach, describe, expect, it, vi } from 'vitest';

import { requestClient } from '#/api/request';

import {
  listManagedSystemUsers,
  reviewManagedSystemUserRegistration,
} from './system-users';

vi.mock('#/api/request', () => ({
  requestClient: { get: vi.fn(), put: vi.fn() },
}));

describe('api/system-users', () => {
  beforeEach(() => {
    vi.mocked(requestClient.get).mockReset();
    vi.mocked(requestClient.put).mockReset();
  });

  it('用户管理分页只把当前页和每页条数发给页面专属接口', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({
      count: 45,
      next: null,
      previous: null,
      results: [],
    });

    await listManagedSystemUsers({ page: 2, pageSize: 20, q: '测试' });

    expect(requestClient.get).toHaveBeenCalledWith('/system/users/', {
      params: { page: 2, pageSize: 20, q: '测试' },
    });
  });

  it('注册审批使用用户页面专属接口', async () => {
    vi.mocked(requestClient.put).mockResolvedValue({
      approval_status: 'approved',
      id: 12,
    });

    await reviewManagedSystemUserRegistration(12, 'approved');

    expect(requestClient.put).toHaveBeenCalledWith(
      '/system/users/12/approval/',
      { approval_status: 'approved' },
    );
  });
});
