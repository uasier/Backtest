import { beforeEach, describe, expect, it, vi } from 'vitest';

import { baseRequestClient, requestClient } from '#/api/request';

import {
  bootstrapAdminApi,
  changePasswordApi,
  getAccessCodesApi,
  getAccountSetupStatusApi,
  getMeApi,
  loginApi,
  logoutApi,
  refreshTokenApi,
  registerApi,
} from './auth';

vi.mock('#/api/request', () => ({
  baseRequestClient: { get: vi.fn(), post: vi.fn() },
  requestClient: { get: vi.fn(), post: vi.fn() },
}));

describe('api/core/auth', () => {
  beforeEach(() => {
    vi.mocked(baseRequestClient.get).mockReset();
    vi.mocked(baseRequestClient.post).mockReset();
    vi.mocked(requestClient.get).mockReset();
    vi.mocked(requestClient.post).mockReset();
  });

  it('初始化状态、首管理员和普通注册分别使用独立公开接口', async () => {
    vi.mocked(baseRequestClient.get).mockResolvedValue({
      registration_enabled: false,
      requires_admin_setup: true,
    });
    vi.mocked(baseRequestClient.post).mockResolvedValue({ ok: true });

    await getAccountSetupStatusApi();
    await bootstrapAdminApi({ password: 'admin-password', username: 'admin' });
    await registerApi({ password: 'member-password', username: 'member' });

    expect(baseRequestClient.get).toHaveBeenCalledWith('/auth/setup-status/');
    expect(baseRequestClient.post).toHaveBeenNthCalledWith(
      1,
      '/auth/bootstrap-admin/',
      { password: 'admin-password', username: 'admin' },
    );
    expect(baseRequestClient.post).toHaveBeenNthCalledWith(
      2,
      '/auth/register/',
      { password: 'member-password', username: 'member' },
    );
  });

  it('账号登录、改密和用户信息使用本地认证接口', async () => {
    vi.mocked(requestClient.post)
      .mockResolvedValueOnce({ access: 'a', refresh: 'r', user: { id: 1 } })
      .mockResolvedValueOnce({});
    vi.mocked(requestClient.get)
      .mockResolvedValueOnce({ id: 1, username: 'u1' })
      .mockResolvedValueOnce(['system:read']);

    await loginApi({ password: 'p', username: 'u' });
    await changePasswordApi({ new_password: 'new-pwd' });
    await getMeApi();
    await getAccessCodesApi();

    expect(requestClient.post).toHaveBeenNthCalledWith(1, '/auth/login/', {
      password: 'p',
      username: 'u',
    });
    expect(requestClient.post).toHaveBeenNthCalledWith(
      2,
      '/auth/change-password/',
      { new_password: 'new-pwd' },
    );
    expect(requestClient.get).toHaveBeenNthCalledWith(1, '/auth/me/');
    expect(requestClient.get).toHaveBeenNthCalledWith(2, '/auth/access-codes/');
  });

  it('刷新和登出使用无鉴权请求客户端', async () => {
    vi.mocked(baseRequestClient.post)
      .mockResolvedValueOnce({ access: 'fresh_access' })
      .mockResolvedValueOnce({});
    expect(await refreshTokenApi('refresh_1')).toBe('fresh_access');
    await logoutApi('refresh_1');
    expect(baseRequestClient.post).toHaveBeenNthCalledWith(
      1,
      '/auth/refresh/',
      { refresh: 'refresh_1' },
    );
    expect(baseRequestClient.post).toHaveBeenNthCalledWith(2, '/auth/logout/', {
      refresh: 'refresh_1',
    });
  });
});
