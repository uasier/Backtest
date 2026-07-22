/** 本地账号密码登录、登出与用户信息刷新。 */
import type { Recordable, UserInfo } from '@vben/types';

import type { AuthApi } from '#/api/core/auth';

import { ref } from 'vue';
import { useRouter } from 'vue-router';

import { LOGIN_PATH } from '@vben/constants';
import { preferences } from '@vben/preferences';
import { resetAllStores, useAccessStore, useUserStore } from '@vben/stores';

import { notification } from 'ant-design-vue';
import { defineStore } from 'pinia';

import { getAccessCodesApi, loginApi, logoutApi } from '#/api';
import { mapBackendUserToVbenUserInfo } from '#/api/core/user';
import { $t } from '#/locales';
import {
  clearCurrentUser,
  getCurrentBackendUser,
  primeCurrentUser,
} from '#/services/current-user';

function accessCodesFromLoginResult(result: AuthApi.LoginResult) {
  if (Array.isArray(result.accessCodes)) return result.accessCodes;
  if (Array.isArray(result.access_codes)) return result.access_codes;
  return undefined;
}

export const useAuthStore = defineStore('auth', () => {
  const accessStore = useAccessStore();
  const userStore = useUserStore();
  const router = useRouter();
  const loginLoading = ref(false);

  async function applyLoginResult(
    result: AuthApi.LoginResult,
    onSuccess?: () => Promise<void> | void,
  ) {
    accessStore.setAccessToken(result.access);
    accessStore.setRefreshToken(result.refresh);

    let accessCodes: string[];
    try {
      accessCodes =
        accessCodesFromLoginResult(result) ?? (await getAccessCodesApi());
    } catch (error) {
      accessStore.setAccessToken(null);
      accessStore.setRefreshToken(null);
      accessStore.setAccessCodes([]);
      userStore.setUserInfo(null);
      clearCurrentUser();
      throw error;
    }

    const userInfo = mapBackendUserToVbenUserInfo(result.user);
    userStore.setUserInfo(userInfo);
    primeCurrentUser(result.user);
    accessStore.setAccessCodes(accessCodes);

    if (accessStore.loginExpired) {
      accessStore.setLoginExpired(false);
    } else if (onSuccess) {
      await onSuccess();
    } else {
      await router.push(userInfo.homePath || preferences.app.defaultHomePath);
    }

    notification.success({
      description: `${$t('authentication.loginSuccessDesc')}:${userInfo.realName}`,
      duration: 3,
      message: $t('authentication.loginSuccess'),
    });
    return userInfo;
  }

  async function authLogin(
    params: Recordable<any>,
    onSuccess?: () => Promise<void> | void,
  ) {
    let userInfo: null | UserInfo = null;
    try {
      loginLoading.value = true;
      const result = await loginApi({
        password: params.password,
        username: params.username,
      });
      if (result?.access && result?.refresh) {
        userInfo = await applyLoginResult(result, onSuccess);
      }
    } finally {
      loginLoading.value = false;
    }
    return { userInfo };
  }

  async function logout(redirect = true) {
    try {
      await logoutApi(accessStore.refreshToken ?? undefined);
    } catch {
      // 后端登出失败不阻塞本地登录态清理。
    }
    clearCurrentUser();
    resetAllStores();
    accessStore.setLoginExpired(false);
    await router.replace({
      path: LOGIN_PATH,
      query: redirect
        ? { redirect: encodeURIComponent(router.currentRoute.value.fullPath) }
        : {},
    });
  }

  async function fetchUserInfo() {
    const raw = await getCurrentBackendUser(true);
    const userInfo = mapBackendUserToVbenUserInfo(raw);
    userStore.setUserInfo(userInfo);
    accessStore.setAccessCodes(await getAccessCodesApi());
    return userInfo;
  }

  function $reset() {
    loginLoading.value = false;
  }

  return { $reset, authLogin, fetchUserInfo, loginLoading, logout };
});
