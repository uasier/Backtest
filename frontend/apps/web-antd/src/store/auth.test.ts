import { useAccessStore, useUserStore } from '@vben/stores';

import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { useAuthStore } from './auth';

const mocks = vi.hoisted(() => ({
  clearCurrentUser: vi.fn(),
  getAccessCodesApi: vi.fn(),
  loginApi: vi.fn(),
  logoutApi: vi.fn(),
  notificationSuccess: vi.fn(),
  primeCurrentUser: vi.fn(),
  routerPush: vi.fn(),
  routerReplace: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRouter: () => ({
    currentRoute: { value: { fullPath: '/system/users' } },
    push: mocks.routerPush,
    replace: mocks.routerReplace,
  }),
}));
vi.mock('ant-design-vue', () => ({
  notification: { success: mocks.notificationSuccess },
}));
vi.mock('#/api', () => ({
  getAccessCodesApi: mocks.getAccessCodesApi,
  loginApi: mocks.loginApi,
  logoutApi: mocks.logoutApi,
}));
vi.mock('#/api/core/user', () => ({
  mapBackendUserToVbenUserInfo: (user: any) => ({
    avatar: '',
    realName: user.display_name || user.username,
    roles: user.roles || [],
    userId: String(user.id),
    username: user.username,
  }),
}));
vi.mock('#/locales', () => ({ $t: (key: string) => key }));
vi.mock('#/services/current-user', () => ({
  clearCurrentUser: mocks.clearCurrentUser,
  getCurrentBackendUser: vi.fn(),
  primeCurrentUser: mocks.primeCurrentUser,
}));

const loginResult = {
  access: 'access-token',
  refresh: 'refresh-token',
  user: { display_name: '测试用户', id: 7, username: 'tester' },
};

describe('useAuthStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    vi.clearAllMocks();
    mocks.loginApi.mockResolvedValue(loginResult);
    mocks.getAccessCodesApi.mockResolvedValue(['system:user:list']);
  });

  it('权限码加载失败时回滚全部本地登录状态', async () => {
    mocks.getAccessCodesApi.mockRejectedValueOnce(new Error('failed'));
    const authStore = useAuthStore();
    const accessStore = useAccessStore();
    const userStore = useUserStore();
    await expect(
      authStore.authLogin({ password: 'p', username: 'tester' }),
    ).rejects.toThrow('failed');
    expect(accessStore.accessToken).toBeNull();
    expect(accessStore.refreshToken).toBeNull();
    expect(userStore.userInfo).toBeNull();
    expect(mocks.clearCurrentUser).toHaveBeenCalledTimes(1);
  });

  it('账号密码登录成功后写入用户和权限缓存', async () => {
    const authStore = useAuthStore();
    const accessStore = useAccessStore();
    await authStore.authLogin({ password: 'p', username: 'tester' }, vi.fn());
    expect(mocks.loginApi).toHaveBeenCalledWith({
      password: 'p',
      username: 'tester',
    });
    expect(accessStore.accessToken).toBe('access-token');
    expect(accessStore.accessCodes).toEqual(['system:user:list']);
    expect(mocks.primeCurrentUser).toHaveBeenCalledWith(loginResult.user);
  });
});
