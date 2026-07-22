<script lang="ts" setup>
import type { AccessMatchMode } from './use-access';

import { computed } from 'vue';

import { useAccess } from './use-access';

interface AccessCheckContext {
  baseResult: boolean;
  mode: AccessMatchMode;
  type: 'code' | 'role';
  values: string[];
}

interface Props {
  /**
   * 待校验的权限码或角色列表
   * @default []
   */
  codes?: string[];

  /**
   * 权限匹配模式：
   * - any：命中任意一项即可
   * - all：必须命中全部项
   * @default 'any'
   */
  mode?: AccessMatchMode;

  /**
   * 通过什么方式控制组件：
   * - role：传入角色列表
   * - code：传入权限码列表
   * @default 'role'
   */
  type?: 'code' | 'role';

  /**
   * 自定义权限判断，返回 true 时渲染插槽
   */
  validator?: (context: AccessCheckContext) => boolean;
}

defineOptions({
  name: 'AccessControl',
});

const props = withDefaults(defineProps<Props>(), {
  codes: () => [],
  mode: 'any',
  type: 'role',
  validator: undefined,
});

const { hasAccessByCodes, hasAccessByRoles } = useAccess();

const hasAuth = computed(() => {
  const values = (props.codes ?? []).filter(Boolean);
  const baseResult =
    props.type === 'role'
      ? hasAccessByRoles(values, props.mode)
      : hasAccessByCodes(values, props.mode);

  if (!props.validator) {
    return baseResult;
  }

  return props.validator({
    baseResult,
    mode: props.mode,
    type: props.type,
    values,
  });
});
</script>

<template>
  <slot v-if="!codes?.length"></slot>
  <slot v-else-if="hasAuth"></slot>
</template>
