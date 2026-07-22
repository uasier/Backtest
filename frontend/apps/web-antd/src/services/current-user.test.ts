/**
 * current-user 服务单测
 * 覆盖：prime / cache 命中 / clear / 强制刷新
 *
 * 注意：vitest 的 `vi.mock` 调用会被编译期自动提升到导入之前（hoisting），
 * 所以即便 mock 写在 import 之后也会先于真实模块解析；这里把它放在 import
 * 之后是为了通过 oxlint 的 import-order 规则，行为等价。
 */
import type { AuthApi } from '#/api/core/auth';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { getMeApi } from '#/api/core/auth';

import {
  clearCurrentUser,
  getCachedBackendUser,
  getCurrentBackendUser,
  primeCurrentUser,
} from './current-user';

// 替换 getMeApi 为可控的 mock，避免真实 HTTP
vi.mock('#/api/core/auth', () => {
  return {
    getMeApi: vi.fn(),
  };
});

const sample: AuthApi.BackendUser = {
  email: 'a@b.com',
  display_name: '小明',
  id: 1,
  is_active: true,
  username: 'xiaoming',
};

const sample2: AuthApi.BackendUser = {
  ...sample,
  id: 2,
  username: 'other',
};

describe('services/current-user', () => {
  beforeEach(() => {
    clearCurrentUser();
    vi.mocked(getMeApi).mockReset();
  });

  afterEach(() => {
    clearCurrentUser();
  });

  it('primeCurrentUser seeds cache without HTTP call', async () => {
    primeCurrentUser(sample);
    expect(getCachedBackendUser()).toBe(sample);

    const result = await getCurrentBackendUser();
    expect(result).toBe(sample);
    expect(getMeApi).not.toHaveBeenCalled();
  });

  it('getCurrentBackendUser fetches via getMeApi when cache empty', async () => {
    vi.mocked(getMeApi).mockResolvedValue(sample);
    const result = await getCurrentBackendUser();
    expect(result).toEqual(sample);
    expect(getMeApi).toHaveBeenCalledTimes(1);
  });

  it('subsequent calls reuse cache', async () => {
    vi.mocked(getMeApi).mockResolvedValue(sample);
    await getCurrentBackendUser();
    await getCurrentBackendUser();
    await getCurrentBackendUser();
    expect(getMeApi).toHaveBeenCalledTimes(1);
  });

  it('force=true bypasses cache', async () => {
    vi.mocked(getMeApi)
      .mockResolvedValueOnce(sample)
      .mockResolvedValueOnce(sample2);
    const first = await getCurrentBackendUser();
    const second = await getCurrentBackendUser(true);
    expect(first.username).toBe('xiaoming');
    expect(second.username).toBe('other');
    expect(getMeApi).toHaveBeenCalledTimes(2);
  });

  it('clearCurrentUser drops cache, next call refetches', async () => {
    vi.mocked(getMeApi).mockResolvedValue(sample);
    await getCurrentBackendUser();
    clearCurrentUser();
    expect(getCachedBackendUser()).toBeNull();
    await getCurrentBackendUser();
    expect(getMeApi).toHaveBeenCalledTimes(2);
  });

  it('concurrent calls share single in-flight promise', async () => {
    let resolveFn: (u: AuthApi.BackendUser) => void = () => {};
    vi.mocked(getMeApi).mockImplementation(
      () =>
        new Promise<AuthApi.BackendUser>((resolve) => {
          resolveFn = resolve;
        }),
    );
    const p1 = getCurrentBackendUser();
    const p2 = getCurrentBackendUser();
    const p3 = getCurrentBackendUser();
    resolveFn(sample);
    const [r1, r2, r3] = await Promise.all([p1, p2, p3]);
    expect(r1).toEqual(sample);
    expect(r2).toEqual(sample);
    expect(r3).toEqual(sample);
    expect(getMeApi).toHaveBeenCalledTimes(1);
  });
});
