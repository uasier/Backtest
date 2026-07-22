import { beforeEach, describe, expect, it, vi } from 'vitest';

import { getCurrentBackendUser } from '#/services/current-user';

import { getUserInfoApi, mapBackendUserToVbenUserInfo } from './user';

vi.mock('#/services/current-user', () => ({ getCurrentBackendUser: vi.fn() }));

describe('api/core/user', () => {
  beforeEach(() => vi.mocked(getCurrentBackendUser).mockReset());

  it('映射本地姓名、邮箱和多角色', () => {
    const mapped = mapBackendUserToVbenUserInfo({
      display_name: '张三',
      email: 'zhangsan@example.test',
      id: 10,
      role: 'admin',
      roles: ['admin', 'reviewer'],
      username: 'zhangsan',
    });
    expect(mapped.realName).toBe('张三');
    expect(mapped.desc).toBe('zhangsan@example.test');
    expect(mapped.roles).toEqual(['admin', 'reviewer']);
    expect(mapped.avatar).toBe('');
  });

  it('角色缺失时回退 member', () => {
    expect(
      mapBackendUserToVbenUserInfo({ id: 1, username: 'u1' }).roles,
    ).toEqual(['member']);
  });

  it('getUserInfoApi 映射当前本地用户', async () => {
    vi.mocked(getCurrentBackendUser).mockResolvedValue({
      first_name: '王',
      id: 20,
      last_name: '五',
      role: 'qa',
      username: 'wangwu',
    });
    const result = await getUserInfoApi();
    expect(result.realName).toBe('王 五');
    expect(result.roles).toEqual(['qa']);
  });
});
