/**
 * 当前用户缓存服务
 *
 * vben 自带的 useUserStore 只保存 vben UserInfo（avatar/realName/userId/username 等），
 * 因此这里维护一份包含本地账号扩展字段的 backend user 缓存。
 *
 * 通过 GET /api/auth/me/ 拉取，进程内缓存避免重复请求；
 * 注销时调用 clearCurrentUser() 由 authStore 在 logout 时触发即可。
 */
import type { AuthApi } from '#/api/core/auth';

import { getMeApi } from '#/api/core/auth';

let cached: AuthApi.BackendUser | null = null;
let inflight: null | Promise<AuthApi.BackendUser> = null;

/**
 * 获取当前本地用户
 * @param force 是否强制重新拉取
 */
export async function getCurrentBackendUser(
  force = false,
): Promise<AuthApi.BackendUser> {
  if (!force && cached) return cached;
  if (inflight) return inflight;
  inflight = getMeApi()
    .then((u) => {
      cached = u;
      return u;
    })
    .finally(() => {
      inflight = null;
    });
  return inflight;
}

/** 同步取缓存（仅用于已经 resolve 过的展示场景，未命中返回 null） */
export function getCachedBackendUser(): AuthApi.BackendUser | null {
  return cached;
}

/** 主动喂入：登录或 fetchUserInfo 已拿到 user 时直接 prime 缓存，避免重复请求 me */
export function primeCurrentUser(user: AuthApi.BackendUser) {
  cached = user;
}

/** 清空缓存：登出时调用 */
export function clearCurrentUser() {
  cached = null;
  inflight = null;
}
