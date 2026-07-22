<script lang="ts" setup>
import type { VbenFormSchema } from '@vben/common-ui';
import type { Recordable } from '@vben/types';

import { computed, ref } from 'vue';
import { useRouter } from 'vue-router';

import { AuthenticationRegister, z } from '@vben/common-ui';

import { message } from 'ant-design-vue';

import { bootstrapAdminApi } from '#/api';
import { getErrorMessage } from '#/utils/error';

defineOptions({ name: 'SetupAdmin' });

const router = useRouter();
const loading = ref(false);
const formSchema = computed((): VbenFormSchema[] => [
  {
    component: 'VbenInput',
    componentProps: {
      autocomplete: 'username',
      placeholder: '以字母开头，3-20 位字母、数字或下划线',
    },
    fieldName: 'username',
    label: '管理员用户名',
    rules: z.string().regex(/^[a-zA-Z][a-zA-Z0-9_]{2,19}$/, '用户名格式不正确'),
  },
  {
    component: 'VbenInputPassword',
    componentProps: {
      autocomplete: 'new-password',
      placeholder: '至少 8 位，拒绝常见或纯数字密码',
    },
    fieldName: 'password',
    label: '管理员密码',
    rules: z.string().min(8, '密码至少需要 8 位'),
  },
  {
    component: 'VbenInputPassword',
    componentProps: {
      autocomplete: 'new-password',
      placeholder: '再次输入管理员密码',
    },
    fieldName: 'confirmPassword',
    label: '确认管理员密码',
    rules: z.string().min(1, '请再次输入管理员密码'),
  },
]);

async function handleSetup(values: Recordable<any>) {
  if (values.password !== values.confirmPassword) {
    message.error('两次输入的密码不一致');
    return;
  }
  loading.value = true;
  try {
    await bootstrapAdminApi({
      password: String(values.password || ''),
      username: String(values.username || ''),
    });
    message.success('首位管理员创建成功，请登录');
    await router.replace('/auth/login');
  } catch (error) {
    message.error(getErrorMessage(error, '管理员创建失败'));
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <AuthenticationRegister
    :form-schema="formSchema"
    :loading="loading"
    :show-login="false"
    submit-button-text="创建首位管理员"
    sub-title="当前系统没有用户，请先创建拥有全部权限的管理员"
    title="系统初始化"
    @submit="handleSetup"
  />
</template>
