import type { UserInfo } from '@vben/types';

import type { AuthApi } from './auth';

import { getCurrentBackendUser } from '#/services/current-user';

export function mapBackendUserToVbenUserInfo(
  raw: AuthApi.BackendUser,
): UserInfo {
  const roles =
    (raw.roles?.length ?? 0) > 0
      ? raw.roles
      : [raw.role === 'user' ? 'member' : raw.role || 'member'];
  return {
    avatar: '',
    desc: raw.email || '',
    homePath: '/account/profile',
    realName:
      raw.display_name ||
      [raw.first_name, raw.last_name].filter(Boolean).join(' ') ||
      raw.username,
    roles,
    userId: String(raw.id),
    username: raw.username,
  } as UserInfo;
}

export async function getUserInfoApi(): Promise<UserInfo> {
  return mapBackendUserToVbenUserInfo(await getCurrentBackendUser());
}
