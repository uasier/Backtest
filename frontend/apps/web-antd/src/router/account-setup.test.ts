import { describe, expect, it } from 'vitest';

import { resolveAccountSetupRedirect } from './account-setup';

describe('账号初始化路由', () => {
  it('空系统将登录、注册和业务页统一引导到管理员向导', () => {
    const status = {
      registration_enabled: false,
      requires_admin_setup: true,
    };
    expect(resolveAccountSetupRedirect('/auth/login', status)).toBe(
      '/auth/setup',
    );
    expect(resolveAccountSetupRedirect('/auth/register', status)).toBe(
      '/auth/setup',
    );
    expect(resolveAccountSetupRedirect('/system/users', status)).toBe(
      '/auth/setup',
    );
    expect(resolveAccountSetupRedirect('/auth/setup', status)).toBeNull();
  });

  it('初始化完成后关闭向导并允许登录和注册', () => {
    const status = {
      registration_enabled: true,
      requires_admin_setup: false,
    };
    expect(resolveAccountSetupRedirect('/auth/setup', status)).toBe(
      '/auth/login',
    );
    expect(resolveAccountSetupRedirect('/auth/login', status)).toBeNull();
    expect(resolveAccountSetupRedirect('/auth/register', status)).toBeNull();
  });
});
