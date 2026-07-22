import { beforeEach, describe, expect, it, vi } from 'vitest';

import { requestClient } from '#/api/request';

import {
  getPermissionMatrix,
  getPermissionUserPermissions,
  listPermissionSubjectOptions,
  listPermissionUserRoles,
  updatePermissionItemRoles,
  updatePermissionItemSubjects,
} from './permissions';

vi.mock('#/api/request', () => ({
  requestClient: {
    get: vi.fn(),
    put: vi.fn(),
  },
}));

describe('api/permissions', () => {
  beforeEach(() => {
    vi.mocked(requestClient.get).mockReset();
    vi.mocked(requestClient.put).mockReset();
  });

  it('权限层级 sheet 使用独立矩阵接口读取和保存角色', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({
      count: 0,
      permissions: [],
      roles: [],
      tree: [],
    });
    vi.mocked(requestClient.put).mockResolvedValue({
      count: 0,
      permissions: [],
      roles: [],
      tree: [],
    });

    await getPermissionMatrix();
    await updatePermissionItemRoles('system:permission-matrix:read', [
      'admin',
      'member',
    ]);

    expect(requestClient.get).toHaveBeenCalledWith('/permissions/matrix/');
    expect(requestClient.put).toHaveBeenCalledWith(
      '/permissions/items/system%3Apermission-matrix%3Aread/roles/',
      { role_codes: ['admin', 'member'] },
    );
  });

  it('权限矩阵使用独立接口搜索和保存本地用户直授权', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({
      count: 0,
      next: null,
      previous: null,
      results: [],
    });
    vi.mocked(requestClient.put).mockResolvedValue({
      count: 0,
      permissions: [],
      roles: [],
      tree: [],
    });

    await listPermissionSubjectOptions({ q: '本地', type: 'user' });
    await updatePermissionItemSubjects('system:user:list', {
      user_keys: ['user-1'],
    });

    expect(requestClient.get).toHaveBeenCalledWith('/permissions/subjects/', {
      params: { q: '本地', type: 'user' },
    });
    expect(requestClient.put).toHaveBeenCalledWith(
      '/permissions/items/system%3Auser%3Alist/subjects/',
      { user_keys: ['user-1'] },
    );
  });

  it('用户授权页可以读取单个用户当前权限明细', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({
      count: 0,
      permission_codes: [],
      permissions: [],
      role_codes: [],
      user: {
        email: '',
        role_codes: [],
        status: '',
        user_key: 'u_member',
        username: '成员',
      },
    });

    await getPermissionUserPermissions('u_member');

    expect(requestClient.get).toHaveBeenCalledWith(
      '/permissions/user-roles/u_member/permissions/',
    );
  });

  it('用户授权分页使用页面专属接口和标准 page_size 参数', async () => {
    vi.mocked(requestClient.get).mockResolvedValue({
      count: 120,
      next: null,
      previous: null,
      results: [],
    });

    await listPermissionUserRoles({ page: 2, page_size: 50, role: 'member' });

    expect(requestClient.get).toHaveBeenCalledWith('/permissions/user-roles/', {
      params: { page: 2, page_size: 50, role: 'member' },
    });
  });
});
