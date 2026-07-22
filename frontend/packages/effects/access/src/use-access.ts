import { computed } from 'vue';

import { preferences, updatePreferences } from '@vben/preferences';
import { useAccessStore, useUserStore } from '@vben/stores';

export type AccessMatchMode = 'all' | 'any';

function matchPermissionValues(
  source: string[],
  values: string[],
  mode: AccessMatchMode = 'any',
) {
  if (values.length === 0) return true;

  const sourceSet = new Set(source);
  if (mode === 'all') {
    return values.every((item) => sourceSet.has(item));
  }
  return values.some((item) => sourceSet.has(item));
}

function useAccess() {
  const accessStore = useAccessStore();
  const userStore = useUserStore();
  const accessMode = computed(() => {
    return preferences.app.accessMode;
  });

  /**
   * 基于角色判断是否有权限
   * @param roles 角色标识列表
   * @param mode 命中策略：任意命中(any) 或 全部命中(all)
   */
  function hasAccessByRoles(roles: string[], mode: AccessMatchMode = 'any') {
    return matchPermissionValues(userStore.userRoles, roles, mode);
  }

  /**
   * 基于权限码判断是否有权限
   * @param codes 权限码列表
   * @param mode 命中策略：任意命中(any) 或 全部命中(all)
   */
  function hasAccessByCodes(codes: string[], mode: AccessMatchMode = 'any') {
    return matchPermissionValues(accessStore.accessCodes, codes, mode);
  }

  async function toggleAccessMode() {
    updatePreferences({
      app: {
        accessMode:
          preferences.app.accessMode === 'frontend' ? 'backend' : 'frontend',
      },
    });
  }

  return {
    accessMode,
    hasAccessByCodes,
    hasAccessByRoles,
    toggleAccessMode,
  };
}

export { useAccess };
