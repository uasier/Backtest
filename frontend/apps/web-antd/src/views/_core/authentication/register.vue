<script lang="ts" setup>
import type { VbenFormSchema } from '@vben/common-ui';
import type { Recordable } from '@vben/types';

import { computed, ref } from 'vue';
import { useRouter } from 'vue-router';

import { AuthenticationRegister, z } from '@vben/common-ui';

import { message } from 'ant-design-vue';

import { registerApi } from '#/api';
import { getErrorMessage } from '#/utils/error';

defineOptions({ name: 'Register' });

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
    label: '用户名',
    rules: z.string().regex(/^[a-zA-Z][a-zA-Z0-9_]{2,19}$/, '用户名格式不正确'),
  },
  {
    component: 'VbenInputPassword',
    componentProps: {
      autocomplete: 'new-password',
      placeholder: '至少 8 位，拒绝常见或纯数字密码',
    },
    fieldName: 'password',
    label: '密码',
    rules: z.string().min(8, '密码至少需要 8 位'),
  },
  {
    component: 'VbenInputPassword',
    componentProps: {
      autocomplete: 'new-password',
      placeholder: '再次输入密码',
    },
    fieldName: 'confirmPassword',
    label: '确认密码',
    rules: z.string().min(1, '请再次输入密码'),
  },
]);

async function handleRegister(values: Recordable<any>) {
  if (values.password !== values.confirmPassword) {
    message.error('两次输入的密码不一致');
    return;
  }
  loading.value = true;
  try {
    await registerApi({
      password: String(values.password || ''),
      username: String(values.username || ''),
    });
    message.success('注册成功，请等待管理员审批');
    await router.replace('/auth/login');
  } catch (error) {
    message.error(getErrorMessage(error, '注册失败'));
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <AuthenticationRegister
    :form-schema="formSchema"
    :loading="loading"
    submit-button-text="提交注册申请"
    sub-title="注册后需要管理员批准，批准前无法登录"
    title="创建本地账号"
    @submit="handleRegister"
  />
</template>
